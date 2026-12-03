// Acoustic onset measurement for the iPad bench (goal.md 0.4, M1).
//
// Pure functions and one buffer class, with no browser API, so Node's test
// runner can check them (tests/test_bench_onset.mjs). The page that opens the
// microphone is tools/ipad_bench/; this module only analyses samples.
//
// It ports tools/check_audio.py's click and threshold detector so iPad and
// PC figures can be made the same way: a cosine-phase 2 kHz click with 10 ms
// of leading silence, a threshold of 8x the noise RMS with a floor, and a
// crossing that counts only if the signal stays up (R08-F03, R09-F01 rules).
//
// Since M1-ipad-007 a matched filter decides whether the click is there, and
// the two detectors together decide where it starts. On 2026-12-01 the
// threshold detector found no click in runs the developer reported as below
// full volume: its floor (300/32768, about -41 dBFS) was above the captured
// click. The matched filter correlates the capture with the known click body
// in quadrature (phase-independent), so a much weaker click is still found.
// Its best-match point is moved by strong reflections, though, while the
// threshold detector's leading edge is not; so when both find the click
// within AGREE_MS of each other the leading edge is the onset, and the
// matched filter's point is used when the click is too weak for the
// threshold detector (R18-F03), or near the threshold and crossing it late
// (R19-F02, R20-F01). Each trial records which.
//
// What the measured figure is. Playback and capture run on one AudioContext
// clock. A click scheduled at context time `start` is heard `outLat` later and
// reaches the capture stream `inLat` after that, so the detected onset sits at
// about start + outLat + inLat (+ travel). The figure is output plus capture
// delay: an upper bound on the playback-onset delay that the candidate target
// is about. It is also the participant's extra silence beyond the threshold
// only if the pause timer reads speech end from the same capture labels, and
// even then excluding the speech detector's own delay (R17-F01, D11).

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

/** The matched filter's match must also be click-shaped: the correlation
 * coefficient between the click body and the window's in-band content
 * (R18-F02, R19-F01). Measured by tools/bench_sim.mjs (40 seeds x 20
 * trials each, R20-F02): a click at -60 dBFS in -60 dBFS noise, with or
 * without hum, scores 0.912 or more; noise 3x louder, a knock and a 2.1 kHz
 * tone score at most 0.584. */
export const MIN_COHERENCE = 0.7;
/** Never a zero criterion, even over a digitally silent noise window. */
export const CRITERION_FLOOR = 1e-5;
/** Both detectors within this of each other: they found the same click. */
export const AGREE_MS = 3.0;
/** The threshold detector's leading edge is the onset only if it is not
 * later than the matched filter's point by more than this. Near its floor a
 * slowly rising click crosses the threshold late, and that late crossing is
 * not the first arrival (R19-F02). */
export const LEADING_EDGE_LATE_MS = 0.5;
/** ...but only for a click near the threshold. A late crossing is only
 * plausible there: the click barely clears the threshold, so its rising part
 * is below it. A loud click crosses within its first samples, so a crossing
 * "late" against the matched filter means the matched filter's point is
 * early. A strong reflection cancelling the body's later part does that, and
 * the leading edge stands (R20-F01). Peak over threshold, in dB. In
 * simulation the rule should fire at 1.2-3.0 dB and the reflection cases sit
 * at 10.6-11.1 dB; on the iPad the late crossings were at 0.06-0.63 dB and
 * full-volume clicks (kept runs) at 12.25-13.89 dB.
 * Residual (R21-F01, R23-F02): below this margin the rule still cannot tell
 * a late crossing from an early matched-filter point. With a strong
 * reflection a near-threshold click can be timed early in a run that
 * passes: at most AGREE_MS (3 ms), 2.98 ms seen in simulation. A click the
 * threshold detector misses is timed by the matched filter alone, and no
 * rule bounds that: 4.5 ms early at gain 0.85 and 7.1 ms at gain 1.0 were
 * the worst seen (tools/bench_sim.mjs, "Early onsets in passing runs";
 * simulation maxima over 4 seeds, not ceilings). */
export const LATE_RULE_MAX_MARGIN_DB = 6;
/** The shape test compares the match with the window's energy near the
 * click's frequency only, so low-frequency hum or rumble does not count
 * against a real click (R19-F01). Band: a 2nd-order band-pass at the click
 * frequency with this Q. */
export const SHAPE_BAND_Q = 2;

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

/** The click body alone (no lead) and its quadrature partner: the same burst
 * with sine phase and the same fade. Correlating with both gives a
 * phase-independent envelope. */
export function clickTemplates(sampleRate, opts = {}) {
  const { duration, freq, lead } = { ...CLICK_DEFAULTS, ...opts };
  const c = makeClick(sampleRate, { ...opts, amplitude: 1 }).subarray(Math.round(lead * sampleRate));
  const nBody = Math.round(duration * sampleRate);
  const fade = Math.min(Math.round(0.005 * sampleRate), Math.floor(nBody / 2));
  const q = new Float32Array(nBody);
  for (let i = 0; i < nBody; i++) {
    let v = Math.sin(2 * Math.PI * freq * i / sampleRate);
    const fromEnd = nBody - 1 - i;
    if (fade > 1 && fromEnd < fade) v *= fromEnd / (fade - 1);
    q[i] = v;
  }
  let energy = 0;
  for (let i = 0; i < nBody; i++) energy += c[i] * c[i];
  return { cos: Float32Array.from(c), sin: q, norm: Math.sqrt(energy) };
}

/** Energy of x[i0, i0+n) after a 2nd-order band-pass (RBJ, 0 dB peak) at
 * `freq`, with `pad` samples of lead-in so the filter has settled. */
export function bandEnergy(x, i0, n, { sampleRate, freq = CLICK_DEFAULTS.freq,
  q = SHAPE_BAND_Q, pad = 480 }) {
  const w0 = 2 * Math.PI * freq / sampleRate, alpha = Math.sin(w0) / (2 * q);
  const a0 = 1 + alpha;
  const b0 = alpha / a0, b2 = -alpha / a0, a1 = -2 * Math.cos(w0) / a0, a2 = (1 - alpha) / a0;
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0, e = 0;
  const start = Math.max(0, i0 - pad), end = Math.min(x.length, i0 + n);
  for (let i = start; i < end; i++) {
    const y = b0 * x[i] + b2 * x2 - a1 * y1 - a2 * y2;
    x2 = x1; x1 = x[i]; y2 = y1; y1 = y;
    if (i >= i0) e += y * y;
  }
  return e;
}

function envelopeAt(x, i, tpl) {
  let a = 0, b = 0;
  const n = tpl.cos.length;
  for (let j = 0; j < n; j++) { a += x[i + j] * tpl.cos[j]; b += x[i + j] * tpl.sin[j]; }
  return Math.sqrt(a * a + b * b) / tpl.norm;
}

/**
 * Matched-filter onset: the lag in `search` where the capture best matches
 * the click body, if that match stands clearly above what the noise window
 * produces. The criterion is the larger of `k` times the RMS of the noise
 * window's envelope and `noiseMaxFactor` times its maximum. Lags are scanned
 * at `stride` and the best is refined at every sample around it.
 * Returns { index, peak, noiseRms, noiseMax, criterion, snrDb, coherence,
 * bandRatio, rejected }.
 */
export function matchedOnset(x, { noise, search, sampleRate, templates = null,
  k = 6, noiseMaxFactor = 1.5, stride = 4 }) {
  const tpl = templates || clickTemplates(sampleRate);
  const n = tpl.cos.length;
  const out = { index: null, peak: 0, noiseRms: null, noiseMax: null, criterion: null,
    snrDb: null, coherence: null, bandRatio: null, rejected: null };
  const n0 = Math.max(0, noise[0]), n1 = Math.min(noise[1], x.length) - n;
  if (n1 <= n0) return out;
  let sq = 0, cnt = 0, nmax = 0;
  for (let i = n0; i < n1; i += stride) {
    const e = envelopeAt(x, i, tpl);
    sq += e * e; cnt++; if (e > nmax) nmax = e;
  }
  out.noiseRms = Math.sqrt(sq / cnt);
  out.noiseMax = nmax;
  out.criterion = Math.max(k * out.noiseRms, noiseMaxFactor * nmax, CRITERION_FLOOR);
  const s0 = Math.max(0, search[0]), s1 = Math.min(search[1], x.length) - n;
  if (s1 <= s0) return out;
  let best = -1, bestE = 0;
  for (let i = s0; i < s1; i += stride) {
    const e = envelopeAt(x, i, tpl);
    if (e > bestE) { bestE = e; best = i; }
  }
  for (let i = Math.max(s0, best - stride); i <= Math.min(s1 - 1, best + stride); i++) {
    const e = envelopeAt(x, i, tpl);
    if (e > bestE) { bestE = e; best = i; }
  }
  out.peak = bestE;
  out.snrDb = out.noiseRms > 0 ? 20 * Math.log10(bestE / out.noiseRms) : null;
  if (best < 0) return out;
  // Coherence against the in-band energy of the window (R19-F01). The
  // band-pass passes the click almost whole, so a clean click still scores
  // near 1; broadband or off-frequency energy scores low.
  const w = bandEnergy(x, best, n, { sampleRate });
  // The uncapped ratio is kept too: a clean click scores about 1, and a
  // band detuned from the click would show as a ratio well above 1.
  out.bandRatio = w > 0 ? bestE / Math.sqrt(w) : 0;
  out.coherence = Math.min(1, out.bandRatio);
  if (bestE <= out.criterion) out.rejected = 'below_criterion';
  else if (out.coherence < MIN_COHERENCE) out.rejected = 'not_click_shaped';
  else out.index = best;
  return out;
}

/** Level figures for a window, found or not: noise RMS and search peak, so
 * a miss shows its margin. */
export function windowLevels(x, { noise, search }) {
  const n0 = Math.max(0, noise[0]), n1 = Math.max(0, Math.min(noise[1], x.length));
  let sum = 0;
  for (let i = n0; i < n1; i++) sum += x[i] * x[i];
  const noiseRms = n1 > n0 ? Math.sqrt(sum / (n1 - n0)) : 0;
  let peak = 0;
  for (let i = Math.max(0, search[0]); i < Math.min(search[1], x.length); i++) {
    const a = Math.abs(x[i]); if (a > peak) peak = a;
  }
  const db = (v) => (v > 0 ? 20 * Math.log10(v) : null);
  return { noise_rms: noiseRms, noise_dbfs: db(noiseRms), peak: peak, peak_dbfs: db(peak) };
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
 * Which onset a trial uses, given both detectors' indices (threshold null if
 * it found nothing) and the click's peak margin over the threshold in dB.
 * Returns { index, method, disagree?, thresholdLateMs?, matchedEarlyMs? }.
 *  - threshold detector found nothing: the matched filter's point;
 *  - more than AGREE_MS apart: the matched filter's point, `disagree`
 *    (a reflection can move the matched filter's point, a transient the
 *    threshold crossing; which is right is unknown, so not a figure);
 *  - threshold crossing at most LEADING_EDGE_LATE_MS after the matched
 *    filter's point: the leading edge, since reflections cannot make a first
 *    arrival early (R18-F03);
 *  - later than that, near the threshold (margin below
 *    LATE_RULE_MAX_MARGIN_DB): a weak, slowly rising click crossed late, so
 *    the matched filter's point (R19-F02), with `thresholdLateMs`;
 *  - later than that, well above the threshold: the matched filter's point
 *    is early, so the leading edge, with `matchedEarlyMs` (R20-F01).
 */
export function chooseOnset({ thresholdIndex, matchedIndex, sampleRate, peakMarginDb }) {
  const mf = { index: matchedIndex, method: 'matched_filter' };
  if (thresholdIndex === null) return mf;
  const diff = thresholdIndex - matchedIndex;          // + : threshold later
  const ms = diff / sampleRate * 1000;
  if (Math.abs(diff) > AGREE_MS / 1000 * sampleRate) return { ...mf, disagree: true };
  const edge = { index: thresholdIndex, method: 'threshold_leading_edge' };
  if (diff <= LEADING_EDGE_LATE_MS / 1000 * sampleRate) return edge;
  const nearThreshold = peakMarginDb !== null && peakMarginDb !== undefined
    && peakMarginDb < LATE_RULE_MAX_MARGIN_DB;
  return nearThreshold ? { ...mf, thresholdLateMs: ms } : { ...edge, matchedEarlyMs: ms };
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
  const templates = clickTemplates(sr);
  const rows = trials.map((t) => ({ ...t, onset: null, threshold: null,
    threshold_onset: null, levels: null, matched: null,
    suspect: false, suspect_reason: null, window_damaged: false }));
  for (const r of rows) {
    const s = r.startAt;
    r.window_damaged = capture.damaged(s + NOISE_WINDOW_S[0], s + SEARCH_TO_S);
    const noise = [capture.indexOf(s + NOISE_WINDOW_S[0]), capture.indexOf(s + NOISE_WINDOW_S[1])];
    const search = [capture.indexOf(s + SEARCH_FROM_S), capture.indexOf(s + SEARCH_TO_S)];
    if (search[1] <= 0 || noise[0] < 0) continue;
    // Cross-check: the threshold detector ported from check_audio.py.
    const th = detectOnset(capture.data, { noise, search, sampleRate: sr });
    r.threshold = th.threshold;
    r.threshold_onset = th.index === null ? null : capture.timeOf(th.index);
    r.levels = { ...windowLevels(capture.data, { noise, search }),
      threshold_dbfs: 20 * Math.log10(th.threshold) };
    r.levels.peak_margin_db = r.levels.peak > 0 ? 20 * Math.log10(r.levels.peak / th.threshold) : null;
    // The onset: matched filter.
    const mf = matchedOnset(capture.data, { noise, search, sampleRate: sr, templates });
    r.matched = { peak: mf.peak, noise_rms: mf.noiseRms, noise_max: mf.noiseMax,
      criterion: mf.criterion, snr_db: mf.snrDb, coherence: mf.coherence,
      band_ratio: mf.bandRatio,
      rejected: mf.rejected, onset: mf.index === null ? null : capture.timeOf(mf.index),
      margin_db: mf.criterion ? 20 * Math.log10(Math.max(mf.peak, 1e-12) / mf.criterion) : null };
    // The matched filter decides whether the click is there. Where it
    // starts: the threshold detector's leading edge if the two agree, since
    // reflections cannot make a first arrival early, unless a near-threshold
    // click crossed late; otherwise the matched filter's point, flagged if
    // the two disagree (R18-F03, R19-F02, R20-F01).
    if (mf.index === null) continue;
    const pick = chooseOnset({ thresholdIndex: th.index, matchedIndex: mf.index,
      sampleRate: sr, peakMarginDb: r.levels.peak_margin_db });
    const index = pick.index;
    r.onset_method = pick.method;
    if (pick.thresholdLateMs !== undefined) r.threshold_late_ms = pick.thresholdLateMs;
    if (pick.matchedEarlyMs !== undefined) r.matched_early_ms = pick.matchedEarlyMs;
    if (pick.disagree) r.methods_disagree = true;
    r.onset = capture.timeOf(index);
    if (r.methods_disagree) { r.suspect = true; r.suspect_reason = 'methods_disagree'; continue; }
    if (index <= search[0]) r.suspect_reason = 'at_window_start';
    // The click body cannot sound before its scheduled start plus its lead.
    else if (r.onset < r.startAt + leadS) r.suspect_reason = 'before_clip_body';
    r.suspect = r.suspect_reason !== null;
  }
  const ms = (s) => s * 1000;
  const checks = [];
  const both = rows.filter((r) => r.onset !== null && r.threshold_onset !== null)
    .map((r) => ms(r.threshold_onset - r.onset));
  const crossCheck = { trials_with_both: both.length,
    threshold_minus_matched_ms: both.length ? { median: median(both),
      min: Math.min(...both), max: Math.max(...both) } : null,
    threshold_detector_found: rows.filter((r) => r.threshold_onset !== null).length };
  // A clip may be scheduled ahead (start(when) called early, when = deadline);
  // it is an early trigger only if it was set to sound before the deadline.
  const earlyCommits = rows.filter((r) => r.startAt < r.deadline - 1e-9).length;
  const found = rows.filter((r) => r.onset !== null);
  const shortfall = rows.length < requested;
  const detectStatus = !shortfall && rows.length > 0 && found.length === rows.length ? PASS : FAIL;
  const margins = rows.map((r) => r.matched && r.matched.margin_db).filter((v) => v !== null && v !== undefined);
  checks.push({ check: 'acoustic_onset_detection', status: detectStatus,
    detail: `click found in ${found.length} of ${rows.length} trials by the matched filter; `
      + `${requested} requested; the threshold detector found ${crossCheck.threshold_detector_found}`
      + (margins.length ? `; matched-filter margin over its criterion: min ${Math.min(...margins).toFixed(1)} dB, `
        + `median ${median(margins).toFixed(1)} dB` : ''),
    method: 'matched_filter', cross_check: crossCheck });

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
  const disagree = found.filter((r) => r.methods_disagree).length;
  const byMethod = { threshold_leading_edge: kept.filter((r) => r.onset_method === 'threshold_leading_edge').length,
    matched_filter: kept.filter((r) => r.onset_method === 'matched_filter').length };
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
    && !suspects.length && !damaged && !disagree ? PASS : INCONCLUSIVE;
  checks.push({ check: 'acoustic_onset_distribution', status: distStatus,
    detail: `n=${kept.length} round trip from the deadline to the click heard in the capture: `
      + `median ${med.toFixed(1)} ms, p95 ${q.toFixed(1)} ms, min ${Math.min(...fromDeadline).toFixed(1)} ms, `
      + `max ${Math.max(...fromDeadline).toFixed(1)} ms (the click has ${leadMs.toFixed(0)} ms of leading silence; `
      + `net of it, median ${(med - leadMs).toFixed(1)} ms, p95 ${(q - leadMs).toFixed(1)} ms). `
      + `Median start() call relative to the deadline ${median(commitDelay).toFixed(1)} ms; `
      + `median scheduled start after it ${median(kept.map((r) => ms(r.startAt - r.deadline))).toFixed(1)} ms. `
      + `Output plus capture delay, on the shared AudioContext clock: an upper bound `
      + `on playback-onset delay`
      + (crossCheck.threshold_minus_matched_ms
        ? `; threshold detector minus matched filter, median `
          + `${crossCheck.threshold_minus_matched_ms.median.toFixed(2)} ms over ${both.length} trial(s)` : '')
      + `; onsets from the threshold detector's leading edge: ${byMethod.threshold_leading_edge}, `
      + `from the matched filter alone: ${byMethod.matched_filter}`
      + (byMethod.matched_filter ? ' (a matched-filter onset can be moved by strong reflections; '
        + 'see validation/ipad_bench.md)' : '')
      + (disagree ? `; ${disagree} trial(s) where the detectors disagree by more than ${AGREE_MS} ms` : '')
      + (suspects.length ? `; ${suspects.length} suspect detection(s) left out` : '')
      + (damaged ? `; ${damaged} trial window(s) touch a capture gap or zero run` : '')
      + (integ.continuous ? '' : `; capture not continuous (${integ.problems.join(', ')})`)
      + (basisOk ? '' : `; frame basis ${capture.basis}, so sample placement is not trusted`),
    round_trip_ms: fromDeadline, round_trip_net_ms: fromDeadline.map((v) => v - leadMs),
    call_delay_ms: commitDelay, clip_lead_ms: leadMs, suspect_detections: suspects.length,
    onset_methods: byMethod, methods_disagree: disagree,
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
  'track_mute', 'track_ended', 'pagehide', 'audio_stopped', 'run_fault',
]);

/** Any AudioContext state change during a run is a problem, whatever state
 * it names. The context is running when a run starts, so a change means it
 * left that state; and a change delivered late, for example after a screen
 * lock, may already read `running` (R16-F01). */
export function isStoppingEvent(type) {
  return type.startsWith('context_') || STOPPING_EVENTS.includes(type);
}

export function eventProblems(events) {
  const seen = {};
  for (const e of events) if (isStoppingEvent(e.type)) seen[e.type] = (seen[e.type] || 0) + 1;
  return Object.entries(seen).map(([type, n]) => `${n} ${type} event(s) during the run`);
}

export function verdict(checks) {
  if (checks.some((c) => c.status === FAIL)) return FAIL;
  if (checks.some((c) => c.status !== PASS)) return 'INCOMPLETE';
  return PASS;
}
