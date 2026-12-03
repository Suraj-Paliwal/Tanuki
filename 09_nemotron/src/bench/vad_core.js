// Speech-detector plumbing for the iPad bench (goal.md 0.5, M1-ipad-010).
//
// Pure functions and small classes with no browser API, so Node's test runner
// can check them (tests/test_vad_core.mjs). The page that loads a detector is
// tools/ipad_bench/vad.html; this module only shapes audio and summarises
// timings.
//
// Both detectors expect 16 kHz mono:
//  - Silero VAD v6 takes 512 new samples (32 ms) per call, preceded by the
//    previous call's last 64 samples as context, plus a recurrent state;
//  - TEN VAD takes int16 hops of 256 samples (16 ms).
// The iPad captures at 48 kHz. goal.md section 7 asks for a separate,
// resampled stream for the detector, mapped back to original sample indices,
// with the original audio kept. Silero's own Python wrapper reaches 16 kHz by
// keeping every third sample with no anti-alias filter; here a low-pass FIR
// runs first, so energy above 8 kHz does not fold into the band the detector
// hears. Both are kept selectable, so their effect can be compared.

import { p95, median } from './onset.js';

export const VAD_RATE = 16000;
export const SILERO_FRAME = 512;
export const SILERO_CONTEXT = 64;
export const TEN_HOP = 256;
/** Length of the probe signal, in seconds (the page and the reference use it). */
export const PROBE_SECONDS = 30;

/** A linear-phase low-pass FIR for 48 -> 16 kHz: windowed sinc, cutoff
 * `cutoff` Hz at 48 kHz, `taps` odd, Blackman window, unity DC gain. */
export function lowpassTaps({ taps = 63, cutoff = 7200, rate = 48000 } = {}) {
  if (taps % 2 !== 1) throw new Error('taps must be odd');
  const h = new Float64Array(taps), m = (taps - 1) / 2, fc = cutoff / rate;
  let sum = 0;
  for (let i = 0; i < taps; i++) {
    const n = i - m;
    const sinc = n === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * n) / (Math.PI * n);
    const w = 0.42 - 0.5 * Math.cos(2 * Math.PI * i / (taps - 1)) + 0.08 * Math.cos(4 * Math.PI * i / (taps - 1));
    h[i] = sinc * w; sum += h[i];
  }
  for (let i = 0; i < taps; i++) h[i] /= sum;
  return h;
}

/**
 * Streaming 48 kHz -> 16 kHz converter. push(chunk) returns the 16 kHz
 * samples completed by this chunk; chunks may be any length. Output sample k
 * is computed at input sample 3k; filtered, it represents input 3k minus the
 * filter's group delay (31 samples). `inputIndexOf(k)` maps a detector
 * sample back to the capture.
 *  - mode 'fir': low-pass, then keep every third sample;
 *  - mode 'decimate': keep every third sample (Silero's Python wrapper).
 */
export class Downsampler {
  constructor({ mode = 'fir', taps = 63 } = {}) {
    if (mode !== 'fir' && mode !== 'decimate') throw new Error(`mode ${mode}`);
    this.mode = mode;
    this.h = mode === 'fir' ? lowpassTaps({ taps }) : null;
    this.delay = mode === 'fir' ? (taps - 1) / 2 : 0;   // input samples
    this.hist = new Float64Array(mode === 'fir' ? taps - 1 : 0);
    this.inCount = 0;       // input samples consumed
    this.outCount = 0;      // output samples produced
  }

  /** The input-sample index an output sample k represents. */
  inputIndexOf(k) { return 3 * k - this.delay; }

  push(chunk) {
    const out = [];
    if (this.mode === 'decimate') {
      for (let i = 0; i < chunk.length; i++) {
        if ((this.inCount + i) % 3 === 0) out.push(chunk[i]);
      }
      this.inCount += chunk.length;
      this.outCount += out.length;
      return Float32Array.from(out);
    }
    const h = this.h, L = h.length, hist = this.hist;
    // Work on history + chunk; output at input positions n with n % 3 == 0,
    // using x[n - L + 1 .. n].
    const buf = new Float64Array(hist.length + chunk.length);
    buf.set(hist, 0);
    for (let i = 0; i < chunk.length; i++) buf[hist.length + i] = chunk[i];
    for (let i = 0; i < chunk.length; i++) {
      const n = this.inCount + i;
      if (n % 3 !== 0) continue;
      const end = hist.length + i;           // index of x[n] in buf
      let acc = 0;
      for (let j = 0; j < L; j++) {
        const idx = end - j;
        if (idx >= 0) acc += h[j] * buf[idx];
      }
      out.push(acc);
    }
    this.hist = buf.slice(buf.length - hist.length);
    this.inCount += chunk.length;
    this.outCount += out.length;
    return Float32Array.from(out);
  }
}

/**
 * Collects a 16 kHz stream into fixed frames. Each frame carries the index of
 * its first new sample in the 16 kHz stream, so a decision can be mapped back.
 * With `context` > 0 a frame is `context + size` samples long: the previous
 * frame's last `context` samples, then `size` new ones (Silero v6).
 */
export class Framer {
  constructor(size, context = 0) {
    this.size = size; this.context = context;
    this.pending = new Float32Array(0);
    this.ctx = new Float32Array(context);
    this.next = 0;                         // stream index of the next new sample
  }

  push(samples) {
    const all = new Float32Array(this.pending.length + samples.length);
    all.set(this.pending, 0); all.set(samples, this.pending.length);
    const frames = [];
    let off = 0;
    while (all.length - off >= this.size) {
      const body = all.subarray(off, off + this.size);
      const f = new Float32Array(this.context + this.size);
      f.set(this.ctx, 0); f.set(body, this.context);
      if (this.context) this.ctx = Float32Array.from(body.subarray(this.size - this.context));
      frames.push({ start: this.next, data: f });
      this.next += this.size; off += this.size;
    }
    this.pending = Float32Array.from(all.subarray(off));
    return frames;
  }
}

/** Float [-1, 1] to int16, clipped, as TEN VAD takes it. */
export function toInt16(x) {
  const out = new Int16Array(x.length);
  for (let i = 0; i < x.length; i++) {
    const v = Math.max(-1, Math.min(1, x[i]));
    out[i] = Math.round(v * 32767);
  }
  return out;
}

/** Summary of per-call times in ms against the audio each call covers.
 * `budgetMs` is the audio duration of one call (32 ms for Silero, 16 ms for
 * TEN). The real-time factor is total compute over total audio. */
export function timingSummary(times, budgetMs) {
  if (!times.length) return { n: 0 };
  const sorted = [...times].sort((a, b) => a - b);
  const total = times.reduce((a, b) => a + b, 0);
  return {
    n: times.length,
    median_ms: median(times), p95_ms: p95(times), max_ms: sorted[sorted.length - 1],
    over_budget: times.filter((t) => t > budgetMs).length,
    budget_ms: budgetMs,
    real_time_factor: total / (times.length * budgetMs),
  };
}

/** Deterministic test signal at 16 kHz: low noise with bursts of a
 * harmonic, amplitude-modulated tone every other second, so a detector sees
 * both quiet and active input. Not speech; for timing only. */
export function probeSignal(seconds, { rate = VAD_RATE, seed = 1 } = {}) {
  let s = seed >>> 0;
  const rnd = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32) * 2 - 1;
  const n = Math.round(seconds * rate), x = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const t = i / rate;
    let v = rnd() * 0.003;
    if (Math.floor(t) % 2 === 1) {
      const env = 0.5 * (1 + Math.sin(2 * Math.PI * 4 * t));
      for (const [f, a] of [[180, 0.1], [360, 0.06], [720, 0.04], [1440, 0.02]]) {
        v += env * a * Math.sin(2 * Math.PI * f * t);
      }
    }
    x[i] = v;
  }
  return x;
}

/** Max |page - reference| allowed per output (R26-F07). */
export const REF_TOLERANCE = 1e-3;

/** Compare a detector's outputs with the Node reference
 * (src/bench/vad_reference.json). PASS needs every reference output present
 * and within REF_TOLERANCE; NaN counts as a mismatch. */
export function compareReference(probs, ref) {
  if (!ref) return { status: 'NOT_RUN', reason: 'no reference' };
  const n = Math.min(probs.length, ref.length);
  let max = 0, at = -1, nonFinite = 0;
  for (let i = 0; i < n; i++) {
    const d = Math.abs(probs[i] - ref[i]);
    if (!Number.isFinite(d)) { nonFinite++; if (at < 0 || Number.isFinite(max)) { max = Infinity; at = i; } continue; }
    if (d > max) { max = d; at = i; }
  }
  return { status: n === ref.length && nonFinite === 0 && max <= REF_TOLERANCE ? 'PASS' : 'FAIL',
    compared: n, reference_length: ref.length, max_abs_diff: max, at_call: at,
    non_finite: nonFinite, tolerance: REF_TOLERANCE };
}
