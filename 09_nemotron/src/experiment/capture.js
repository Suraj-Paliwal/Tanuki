/**
 * capture - the microphone side of the iPad controller (goal.md sections 6-7).
 *
 * The capture worklet (tools/ipad_bench/capture-processor.js, reused here)
 * posts each render quantum with the AudioContext frame of its first sample.
 * This module turns those messages into:
 *
 *  - a capture timeline: every quantum placed on the AudioContext clock, and
 *    every gap or rewind reported, never papered over (a gap during a trial is
 *    a recording fault, goal.md section 6);
 *  - the detector stream: 48 kHz -> 16 kHz (src/bench/vad_core.js), framed
 *    for Silero, each frame's probability fed to the SpeechSegmenter with the
 *    controller time of that frame and its index in the preserved recording.
 *
 * No browser API: the detector is an injected async function, so Node tests
 * drive it with a fake. The original samples are never modified; the
 * detector works on its own resampled copy.
 */

import { Downsampler, Framer, SILERO_FRAME, SILERO_CONTEXT } from '../bench/vad_core.js';
import { SpeechSegmenter } from './pause.js';

export const QUANTUM = 128;

/**
 * Places capture quanta on the AudioContext clock.
 * `ingest(msg)` takes the worklet's {frame, samples} and returns
 * {time, end, samples, fault} where `fault` is null or
 * {kind: 'capture_gap' | 'capture_rewind' | 'capture_no_input', ...}.
 */
export class CaptureTimeline {
  constructor(sampleRate) {
    if (!(sampleRate > 0)) throw new RangeError('sampleRate must be positive');
    this.rate = sampleRate;
    this.startFrame = null;     // context frame of the first captured sample
    this.expected = null;       // context frame the next quantum should start at
    this.samples = 0;           // captured samples kept
    this.gaps = [];             // every discontinuity, in context frames
    this.basis = null;          // 'currentFrame' or 'counted' (worklet's report)
  }

  timeOf(frame) { return frame / this.rate; }

  ingest(msg) {
    const frame = msg.frame;
    if (!Number.isInteger(frame) || frame < 0) throw new TypeError('quantum without a frame');
    if (this.basis === null) this.basis = msg.basis ?? 'unknown';
    const n = msg.samples ? msg.samples.length : QUANTUM;
    let fault = null;
    if (this.expected === null) {
      this.startFrame = frame;
    } else if (frame > this.expected) {
      fault = { kind: 'capture_gap', from_frame: this.expected, to_frame: frame,
        missing_samples: frame - this.expected };
    } else if (frame < this.expected) {
      fault = { kind: 'capture_rewind', expected_frame: this.expected, frame };
    }
    if (!msg.samples) {
      fault = fault ?? { kind: 'capture_no_input', from_frame: frame, to_frame: frame + n,
        missing_samples: n };
    }
    if (fault) this.gaps.push({ ...fault, at_time: this.timeOf(frame) });
    this.expected = frame + n;
    if (msg.samples) this.samples += n;
    return { frame, time: this.timeOf(frame), end: this.timeOf(frame + n),
      samples: msg.samples ?? null, fault };
  }

  record() {
    return { sample_rate: this.rate, start_frame: this.startFrame, next_frame: this.expected,
      samples: this.samples, frame_basis: this.basis, gaps: this.gaps };
  }
}

/**
 * Capture samples in, speech events out.
 *
 * `infer(frame: Float32Array) -> Promise<number>` is the detector (Silero v6
 * through ONNX Runtime Web on the page). Frames are inferred strictly in
 * order; `feed` may be called again before a previous call settles.
 *
 * Mapping (goal.md section 6, "log the mapping back to original audio"):
 * detector frame i holds 16 kHz samples [512 i, 512 i + 512), which represent
 * capture samples from 3 * 512 i - 31 (the FIR's group delay) on. Its start
 * time is that capture index on the AudioContext clock.
 *
 * `onEvents(events, frameInfo)` receives the segmenter's events after each
 * frame. `frameInfo` includes `decided_at` from `now()` (the AudioContext
 * clock): the end-to-end delay from a frame's end to its decision, which is
 * what the lateness budget has to absorb. The 1 ms page clock is not used
 * for this.
 */
export class DetectorFeed {
  constructor({ profile, startFrame, sampleRate, infer, now, onEvents = () => {},
    downsampler = new Downsampler({ mode: 'fir' }), maxLagS = 0.25 }) {
    this.maxLagS = maxLagS;
    if (sampleRate !== 48000) throw new RangeError(`detector feed expects 48 kHz capture, got ${sampleRate}`);
    if (Math.abs(profile.frame_s - SILERO_FRAME / 16000) > 1e-12) {
      throw new RangeError('profile frame_ms must match the Silero frame (32 ms)');
    }
    this.profile = profile;
    this.startFrame = startFrame;
    this.rate = sampleRate;
    this.infer = infer;
    this.now = now;
    this.onEvents = onEvents;
    this.ds = downsampler;
    this.framer = new Framer(SILERO_FRAME, SILERO_CONTEXT);
    this.segmenter = new SpeechSegmenter(profile,
      (i) => this.frameTime(i), (i) => this.captureIndex(i));
    this.chain = Promise.resolve();
    this.frames = 0;
    this.lags = [];        // decided_at - frame end, seconds, per frame
    this.failed = null;
  }

  /** Capture-sample index (from the first captured sample) of detector frame i. */
  captureIndex(i) { return this.ds.inputIndexOf(i * SILERO_FRAME); }

  /** AudioContext time of detector frame i's start. */
  frameTime(i) { return (this.startFrame + this.captureIndex(i)) / this.rate; }

  /** Queue capture samples; resolves when every frame they completed is decided. */
  feed(samples) {
    const frames = this.framer.push(this.ds.push(samples));
    this.chain = this.chain.then(() => this.run(frames));
    return this.chain;
  }

  async run(frames) {
    for (const f of frames) {
      if (this.failed) return;
      const i = this.frames;
      let p;
      try {
        p = await this.infer(f.data);
      } catch (err) {
        this.failed = { kind: 'detector_error', message: String(err?.message ?? err), frame_index: i };
        this.onEvents([], { frame_index: i, fault: this.failed });
        return;
      }
      if (!Number.isFinite(p)) {
        this.failed = { kind: 'detector_error', message: `non-finite probability ${p}`, frame_index: i };
        this.onEvents([], { frame_index: i, fault: this.failed });
        return;
      }
      this.frames++;
      const events = this.segmenter.push(p);
      const decided = this.now();
      const lag = decided - (this.frameTime(i) + this.profile.frame_s);
      this.lags.push(lag);
      this.onEvents(events, { frame_index: i, probability: p, decided_at: decided, lag_s: lag });
      // A detector this far behind cannot serve the deadlines (R32-F04): a
      // fault, not a slow trial.
      if (lag > this.maxLagS) {
        this.failed = { kind: 'detector_backlog', lag_s: lag, frame_index: i, max_lag_s: this.maxLagS };
        this.onEvents([], { frame_index: i, fault: this.failed });
        return;
      }
    }
  }

  record() {
    const lags = [...this.lags].sort((a, b) => a - b);
    const q = (x) => (lags.length ? lags[Math.min(lags.length - 1, Math.floor(x * lags.length))] : null);
    return { frames: this.frames, downsampler: this.ds.mode, failed: this.failed,
      decision_lag_s: { n: lags.length, median: q(0.5), p95: q(0.95), max: lags.at(-1) ?? null },
      events: this.segmenter.events };
  }
}

/**
 * Notices capture or the audio clock stopping (R32-F03). Without quanta there
 * are no ticks, so neither the cap nor any other decision would ever run.
 * `quantum(perfMs)` on every capture message; `check(perfMs, ctxTime)` from a
 * timer returns a fault or null. The limits allow for main-thread jank.
 */
export class CaptureWatchdog {
  constructor({ maxQuantumGapMs = 500, maxClockStallMs = 1000 } = {}) {
    this.maxQuantumGapMs = maxQuantumGapMs;
    this.maxClockStallMs = maxClockStallMs;
    this.lastQuantum = null;
    this.startedAt = null;
    this.lastCtx = null;
    this.ctxChangedAt = null;
  }

  quantum(perfMs) { this.lastQuantum = perfMs; }

  check(perfMs, ctxTime) {
    if (this.startedAt === null) this.startedAt = perfMs;
    if (this.lastCtx === null || ctxTime !== this.lastCtx) { this.lastCtx = ctxTime; this.ctxChangedAt = perfMs; }
    if (perfMs - this.ctxChangedAt > this.maxClockStallMs) {
      return { kind: 'audio_clock_stalled', stalled_ms: perfMs - this.ctxChangedAt, ctx_time: ctxTime };
    }
    const since = this.lastQuantum ?? this.startedAt;
    if (perfMs - since > this.maxQuantumGapMs) {
      return { kind: 'capture_stalled', since_last_quantum_ms: perfMs - since, ctx_time: ctxTime };
    }
    return null;
  }
}

/**
 * Splits the preserved recording into upload chunks of `chunkSamples`
 * (default 2 s at 48 kHz). Each chunk carries the context frame of its first
 * sample, so the server can check continuity (goal.md section 10). A capture
 * gap closes the current chunk early; the next one starts at the new frame,
 * and the server sees the missing range.
 */
export class Chunker {
  constructor({ chunkSamples = 96000 } = {}) {
    this.size = chunkSamples;
    this.buf = new Float32Array(chunkSamples);
    this.fill = 0;
    this.startFrame = null;
    this.seq = 0;
  }

  /** Add a quantum at context frame `frame`; returns completed chunks. */
  push(frame, samples) {
    const out = [];
    if (this.startFrame !== null && frame !== this.startFrame + this.fill) out.push(...this.flush());
    let off = 0;
    while (off < samples.length) {
      if (this.fill === 0) this.startFrame = frame + off;
      const take = Math.min(samples.length - off, this.size - this.fill);
      this.buf.set(samples.subarray(off, off + take), this.fill);
      this.fill += take; off += take;
      if (this.fill === this.size) out.push(...this.flush());
    }
    return out;
  }

  /** Close the partial chunk, if any. */
  flush() {
    if (!this.fill) { this.startFrame = null; return []; }
    const chunk = { seq: this.seq++, start_frame: this.startFrame, samples: this.buf.slice(0, this.fill) };
    this.fill = 0;
    this.startFrame = null;
    return [chunk];
  }
}
