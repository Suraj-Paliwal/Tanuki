// Acoustic onset measurement for the iPad bench (goal.md 0.4, M1).
//
// Pure functions and one buffer class, with no browser API, so Node's test
// runner can check them (tests/test_bench_onset.mjs). The page that opens the
// microphone is tools/ipad_bench/; this module only analyses samples.
//
// It ports tools/check_audio.py's click and detector so iPad and PC figures
// are made the same way: a cosine-phase 2 kHz click with 10 ms of leading
// silence, a threshold of 8x the noise RMS with a floor, and a crossing that
// counts only if the signal stays up (R08-F03, R09-F01 rules included).
//
// What the measured figure means on the iPad. Playback and capture run on one
// AudioContext clock. A click scheduled at context time `start` is heard
// `outLat` later and reaches the capture stream `inLat` after that, so the
// detected onset sits at about start + outLat + inLat (+ travel). The pause
// timer sees the participant's speech through the same capture path, so their
// speech end is also seen `inLat` late. The figure is therefore the extra
// silence a participant gets beyond the threshold, not an output delay alone
// (decisions.md D11). It assumes the click and speech share the capture path.

export const CLICK_DEFAULTS = Object.freeze({
  duration: 0.020, freq: 2000, amplitude: 0.3, lead: 0.010,
});

// Same windows as check_audio.py, relative to the scheduled start.
export const NOISE_WINDOW_S = Object.freeze([-0.120, -0.055]);
export const SEARCH_FROM_S = -0.050;
export const SEARCH_TO_S = 0.600;
export const SUSPECT_RESIDUAL_MS = 15.0;
// int16 300 in float units.
export const FLOOR = 300 / 32768;

export const PASS = 'PASS', FAIL = 'FAIL', INCONCLUSIVE = 'INCONCLUSIVE';

/** The click as Float32 samples: `lead` s of silence, then a cosine-phase
 * burst at full amplitude from its first sample, faded over its last 5 ms. */
export function makeClick(sampleRate, opts = {}) {
  const { duration, freq, amplitude, lead } = { ...CLICK_DEFAULTS, ...opts };
  const nLead = Math.round(lead * sampleRate);
  const nBody = Math.round(duration * sampleRate);
  const out = new Float32Array(nLead + nBody);
  const fade = Math.min(Math.round(0.005 * sampleRate), Math.floor(nBody / 2));
  for (let i = 0; i < nBody; i++) {
    let v = Math.cos(2 * Math.PI * freq * i / sampleRate) * amplitude;
    const fromEnd = nBody - 1 - i;
    if (fade > 1 && fromEnd < fade) v *= fromEnd / (fade - 1);
    out[nLead + i] = v;
  }
  return out;
}

/** First index in `search` where the click starts and keeps going.
 * Returns { index (or null), threshold }. See check_audio.detect_onset. */
export function detectOnset(x, { noise, search, sampleRate, k = 8,
  floor = FLOOR, sustainS = 0.002 }) {
  const sustain = Math.max(1, Math.round(sustainS * sampleRate));
  const n0 = Math.max(0, noise[0]), n1 = Math.max(0, Math.min(noise[1], x.length));
  let sum = 0;
  for (let i = n0; i < n1; i++) sum += x[i] * x[i];
  const rms = n1 > n0 ? Math.sqrt(sum / (n1 - n0)) : 0;
  const threshold = Math.max(k * rms, floor);
  const s0 = Math.max(0, search[0]), s1 = Math.min(search[1], x.length);
  for (let i = s0; i < s1; i++) {
    if (Math.abs(x[i]) <= threshold) continue;
    if (i + sustain > x.length) break;
    let above = 0;
    for (let j = i; j < i + sustain; j++) if (Math.abs(x[j]) > 0.5 * threshold) above++;
    if (above / sustain >= 0.25) return { index: i, threshold };
  }
  return { index: null, threshold };
}

export function median(values) {
  const v = [...values].sort((a, b) => a - b);
  const m = Math.floor(v.length / 2);
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
}

/** Python's round(): halves go to the even neighbour (Math.round goes up). */
export function roundHalfEven(x) {
  const f = Math.floor(x), d = x - f;
  if (d > 0.5) return f + 1;
  if (d < 0.5) return f;
  return f % 2 === 0 ? f : f + 1;
}

/** Same rule as check_audio._p95: nearest rank on round(0.95 * (n - 1)),
 * with Python's rounding, so n = 31, 71, ... pick the same rank. */
export function p95(values) {
  const v = [...values].sort((a, b) => a - b);
  return v[Math.min(v.length - 1, Math.max(0, roundHalfEven(0.95 * (v.length - 1))))];
}

/**
 * Captured samples placed by AudioContext frame. Each push carries the frame
 * the worklet reported for its first sample. A frame later than expected is a
 * gap: its samples stay zero and the range is listed, never filled in or
 * shifted (decisions.md D3). A quantum the worklet received with no input is
 * a gap too (markMissing). Runs of exact digital zeros are counted as a
 * heuristic: if the worklet keeps running while the microphone delivers
 * nothing, a dropout might show only as zeros. Whether Safari does that is
 * unverified.
 *
 * Continuity also needs coverage (R14-F01): the capture must start and end
 * where the run did, and the audio clock must have kept pace with the wall
 * clock. A stream that stops, never starts, or is suspended by a screen lock
 * has no gap inside it, so only those checks can see it.
 */
export class CaptureBuffer {
  constructor(sampleRate, maxSeconds = 120) {
    this.sampleRate = sampleRate;
    this.data = new Float32Array(Math.round(sampleRate * maxSeconds));
    this.firstFrame = null;
    this.nextFrame = null;
    this.written = 0;
    this.gaps = [];          // [{ at, frames }] in context frames
    this.overlaps = 0;       // pushes that went backwards
    this.overflow = false;
    this.zeroRunFrames = 0;  // current run of exact zeros
    this.zeroRuns = [];      // [{ at, frames }] of >= 10 ms
    this.basis = null;       // 'currentFrame', 'counted' or 'mixed'
  }

  /** Record where the worklet's frame numbers came from. Only frames it was
   * given by the audio thread ('currentFrame') place samples on the clock;
   * counted frames can place them early (R14-F02). */
  noteBasis(basis) {
    if (this.basis === null) this.basis = basis;
    else if (this.basis !== basis) this.basis = 'mixed';
  }

  /** A quantum with no input: a hole, listed like a gap. */
  markMissing(frame, frames) {
    if (this.firstFrame === null) { this.firstFrame = frame; this.nextFrame = frame; }
    if (frame < this.nextFrame) { this.overlaps++; return; }
    if (frame > this.nextFrame) this.gaps.push({ at: this.nextFrame, frames: frame - this.nextFrame });
    this.gaps.push({ at: frame, frames, kind: 'no_input' });
    this._closeZeroRun(frame);
    this.nextFrame = frame + frames;
  }

  push(frame, samples) {
    if (this.firstFrame === null) { this.firstFrame = frame; this.nextFrame = frame; }
    if (frame > this.nextFrame) this.gaps.push({ at: this.nextFrame, frames: frame - this.nextFrame });
    else if (frame < this.nextFrame) { this.overlaps++; return; }
    const off = frame - this.firstFrame;
    if (off + samples.length > this.data.length) { this.overflow = true; return; }
    this.data.set(samples, off);
    this.written += samples.length;
    this.nextFrame = frame + samples.length;
    for (let i = 0; i < samples.length; i++) {
      if (samples[i] === 0) { this.zeroRunFrames++; continue; }
      this._closeZeroRun(frame + i);
    }
  }

  _closeZeroRun(atFrame) {
    if (this.zeroRunFrames >= 0.010 * this.sampleRate) {
      this.zeroRuns.push({ at: atFrame - this.zeroRunFrames, frames: this.zeroRunFrames });
    }
    this.zeroRunFrames = 0;
  }

  finish() { if (this.nextFrame !== null) this._closeZeroRun(this.nextFrame); }

  /** Index into `data` for a context time in seconds (may be out of range). */
  indexOf(t) { return Math.round(t * this.sampleRate) - this.firstFrame; }
  timeOf(index) { return (index + this.firstFrame) / this.sampleRate; }

  /** True if [t0, t1) touches a frame gap or a long zero run. */
  damaged(t0, t1) {
    const a = Math.round(t0 * this.sampleRate), b = Math.round(t1 * this.sampleRate);
    const hit = (r) => r.at < b && r.at + r.frames > a;
    return this.gaps.some(hit) || this.zeroRuns.some(hit);
  }

  /**
   * expect: { from, to } context seconds the run covered. Missing more than
   *   `edgeToleranceS` at either end is a coverage failure.
   * clock: { contextS, wallS, epochS } elapsed over the run. wallS is from
   *   performance.now(), epochS from Date.now(). performance.now() can stop
   *   while an Apple device sleeps, together with the audio clock, so the
   *   lag is taken against whichever of the two advanced more (R15-F01). If
   *   the audio clock fell behind by more than `suspendToleranceS`, the
   *   context was suspended or starved. A Date.now() jump from a clock
   *   change would fail the run the same way: that errs towards FAIL.
   * Without `expect` and `clock` the result cannot be continuous: coverage
   * was not checked.
   */
  integrity({ ignoreFirstS = 0.2, expect = null, clock = null,
    edgeToleranceS = 0.1, suspendToleranceS = 0.25 } = {}) {
    const sr = this.sampleRate;
    // The first moments of a microphone stream are often zeros while it starts.
    const from = this.firstFrame === null ? 0 : this.firstFrame + ignoreFirstS * sr;
    const runs = this.zeroRuns.filter((r) => r.at + r.frames > from);
    const span = this.nextFrame === null ? 0 : this.nextFrame - this.firstFrame;
    const out = {
      frames_written: this.written, frames_spanned: span,
      gaps: this.gaps.length, gap_frames: this.gaps.reduce((s, g) => s + g.frames, 0),
      no_input_quanta: this.gaps.filter((g) => g.kind === 'no_input').length,
      overlaps: this.overlaps, overflow: this.overflow,
      zero_runs: runs.length, zero_run_frames: runs.reduce((s, r) => s + r.frames, 0),
      frame_basis: this.basis,
      missing_head_s: null, missing_tail_s: null, clock_lag_s: null,
      coverage_checked: expect !== null && clock !== null,
    };
    const problems = [];
    if (!this.written) problems.push('no input received');
    if (expect) {
      out.missing_head_s = this.firstFrame === null ? expect.to - expect.from
        : Math.max(0, this.firstFrame / sr - expect.from);
      out.missing_tail_s = this.nextFrame === null ? expect.to - expect.from
        : Math.max(0, expect.to - this.nextFrame / sr);
      if (out.missing_head_s > edgeToleranceS) problems.push(`started ${out.missing_head_s.toFixed(3)} s late`);
      if (out.missing_tail_s > edgeToleranceS) problems.push(`stopped ${out.missing_tail_s.toFixed(3)} s early`);
    }
    if (clock) {
      const wall = Math.max(clock.wallS, clock.epochS ?? -Infinity);
      out.clock_lag_s = wall - clock.contextS;
      if (out.clock_lag_s > suspendToleranceS) {
        problems.push(`audio clock fell ${out.clock_lag_s.toFixed(3)} s behind the wall clock (suspended?)`);
      }
    }
    if (!out.coverage_checked) problems.push('coverage not checked');
    if (this.gaps.length) problems.push(`${this.gaps.length} gap(s)`);
    if (this.overlaps) problems.push(`${this.overlaps} overlap(s)`);
    if (this.overflow) problems.push('buffer overflow');
    if (runs.length) problems.push(`${runs.length} zero run(s)`);
    out.problems = problems;
    out.continuous = problems.length === 0;
    return out;
  }
}

/**
 * Analyse click trials against a capture.
 * Each trial: { trial, deadline, calledAt, startAt } in context seconds.
 *   deadline: when the prompt became eligible.
 *   calledAt: when start() was called.
 *   startAt:  the time passed to start() (the scheduled start), or calledAt
 *             when the clip was started "now".
 * Returns { rows, checks } with checks shaped like check_audio's results.
 */
export function analyseTrials({ capture, trials, leadS = CLICK_DEFAULTS.lead,
  targetMs = 100, requested = trials.length, expect = null, clock = null }) {
  const sr = capture.sampleRate;
  const rows = trials.map((t) => ({ ...t, onset: null, threshold: null,
    suspect: false, suspect_reason: null, window_damaged: false }));
  for (const r of rows) {
    const s = r.startAt;
    r.window_damaged = capture.damaged(s + NOISE_WINDOW_S[0], s + SEARCH_TO_S);
    const noise = [capture.indexOf(s + NOISE_WINDOW_S[0]), capture.indexOf(s + NOISE_WINDOW_S[1])];
    const search = [capture.indexOf(s + SEARCH_FROM_S), capture.indexOf(s + SEARCH_TO_S)];
    if (search[1] <= 0 || noise[0] < 0) continue;
    const { index, threshold } = detectOnset(capture.data, { noise, search, sampleRate: sr });
    r.threshold = threshold;
    if (index === null) continue;
    r.onset = capture.timeOf(index);
    if (index <= search[0]) r.suspect_reason = 'at_window_start';
    // The click body cannot sound before its scheduled start plus its lead.
    else if (r.onset < r.startAt + leadS) r.suspect_reason = 'before_clip_body';
    r.suspect = r.suspect_reason !== null;
  }
  const ms = (s) => s * 1000;
  const checks = [];
  // A clip may be scheduled ahead (start(when) called early, when = deadline);
  // it is an early trigger only if it was set to sound before the deadline.
  const earlyCommits = rows.filter((r) => r.startAt < r.deadline - 1e-9).length;
  const found = rows.filter((r) => r.onset !== null);
  const shortfall = rows.length < requested;
  const detectStatus = !shortfall && rows.length > 0 && found.length === rows.length ? PASS : FAIL;
  checks.push({ check: 'acoustic_onset_detection', status: detectStatus,
    detail: `click found in ${found.length} of ${rows.length} trials; ${requested} requested` });

  // Early outliers relative to the plausible detections.
  const plausible = found.filter((r) => !r.suspect).map((r) => ms(r.onset - r.startAt));
  if (plausible.length) {
    const centre = median(plausible);
    for (const r of found) {
      if (!r.suspect && ms(r.onset - r.startAt) < centre - SUSPECT_RESIDUAL_MS) {
        r.suspect = true; r.suspect_reason = 'early_outlier';
      }
    }
  }
  const kept = found.filter((r) => !r.suspect && !r.window_damaged);
  const suspects = found.filter((r) => r.suspect);
  const damaged = rows.filter((r) => r.window_damaged).length;
  const integ = capture.integrity({ expect, clock });
  // Only frames reported by the audio thread place samples on the clock.
  const basisOk = capture.basis === 'currentFrame';
  const earlyText = earlyCommits ? `; early trigger: ${earlyCommits} start(s) scheduled before the deadline` : '';

  if (!kept.length) {
    checks.push({ check: 'acoustic_onset_distribution', status: INCONCLUSIVE,
      detail: `no plausible detection (${suspects.length} suspect, ${damaged} in a damaged window)` });
    checks.push({ check: 'meets_candidate_onset_target_acoustic',
      status: earlyCommits ? FAIL : INCONCLUSIVE,
      detail: (earlyCommits ? earlyText.slice(2) + '; ' : '') + 'no measured onset to compare with the target',
      early_commits: earlyCommits });
    return { rows, checks, integrity: integ };
  }
  const fromDeadline = kept.map((r) => ms(r.onset - r.deadline));
  const commitDelay = kept.map((r) => ms(r.calledAt - r.deadline));
  const leadMs = ms(leadS);
  const med = median(fromDeadline), q = p95(fromDeadline);
  const distStatus = detectStatus === PASS && integ.continuous && basisOk
    && !suspects.length && !damaged ? PASS : INCONCLUSIVE;
  checks.push({ check: 'acoustic_onset_distribution', status: distStatus,
    detail: `n=${kept.length} round trip from the deadline to the click heard in the capture: `
      + `median ${med.toFixed(1)} ms, p95 ${q.toFixed(1)} ms, min ${Math.min(...fromDeadline).toFixed(1)} ms, `
      + `max ${Math.max(...fromDeadline).toFixed(1)} ms (the click has ${leadMs.toFixed(0)} ms of leading silence; `
      + `net of it, median ${(med - leadMs).toFixed(1)} ms, p95 ${(q - leadMs).toFixed(1)} ms). `
      + `Median start() call relative to the deadline ${median(commitDelay).toFixed(1)} ms; `
      + `median scheduled start after it ${median(kept.map((r) => ms(r.startAt - r.deadline))).toFixed(1)} ms. `
      + `Output plus capture delay, on the shared AudioContext clock`
      + (suspects.length ? `; ${suspects.length} suspect detection(s) left out` : '')
      + (damaged ? `; ${damaged} trial window(s) touch a capture gap or zero run` : '')
      + (integ.continuous ? '' : `; capture not continuous (${integ.problems.join(', ')})`)
      + (basisOk ? '' : `; frame basis ${capture.basis}, so sample placement is not trusted`),
    round_trip_ms: fromDeadline, round_trip_net_ms: fromDeadline.map((v) => v - leadMs),
    call_delay_ms: commitDelay, clip_lead_ms: leadMs, suspect_detections: suspects.length,
    early_commits: earlyCommits });
  // The target is judged on the p95 *net* of the click's lead: the lead is a
  // property of this test clip, and the study's prompt brings its own (an M2
  // asset property). tools/check_audio.py judges its gross p95, which is
  // stricter by the lead (R14-F03). Both figures are in the detail.
  let target;
  if (earlyCommits) target = FAIL;
  else if (distStatus !== PASS) target = INCONCLUSIVE;
  else target = q - leadMs <= targetMs ? PASS : FAIL;
  checks.push({ check: 'meets_candidate_onset_target_acoustic', status: target,
    detail: `p95 ${(q - leadMs).toFixed(1)} ms net of the click's ${leadMs.toFixed(0)} ms lead `
      + `(gross ${q.toFixed(1)} ms) vs the ${targetMs} ms candidate `
      + `target (a proposal, not a research-approved tolerance)` + earlyText
      + (distStatus === PASS || earlyCommits ? '' : '; not judged, the distribution is inconclusive'),
    early_commits: earlyCommits, p95_net_ms: q - leadMs, p95_gross_ms: q, judged_on: 'net_of_lead' });
  return { rows, checks, integrity: integ };
}

/** Page events that mean the audio or the microphone stopped during a run,
 * whatever the capture looks like afterwards (R15-F01). */
export const STOPPING_EVENTS = Object.freeze([
  'context_suspended', 'context_interrupted', 'context_closed',
  'track_mute', 'track_ended', 'pagehide', 'audio_stopped', 'run_fault',
]);

export function eventProblems(events) {
  const seen = {};
  for (const e of events) if (STOPPING_EVENTS.includes(e.type)) seen[e.type] = (seen[e.type] || 0) + 1;
  return Object.entries(seen).map(([type, n]) => `${n} ${type} event(s) during the run`);
}

export function verdict(checks) {
  if (checks.some((c) => c.status === FAIL)) return FAIL;
  if (checks.some((c) => c.status !== PASS)) return 'INCOMPLETE';
  return PASS;
}
