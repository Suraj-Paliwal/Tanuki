// Tests for src/bench/onset.js: the iPad bench's click, detector, capture
// buffer and trial analysis, on simulated captures. No browser, no device.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  makeClick, detectOnset, p95, median, CaptureBuffer, analyseTrials, verdict,
  eventProblems, clickTemplates, matchedOnset, MIN_COHERENCE, CRITERION_FLOOR,
  PASS, FAIL, INCONCLUSIVE, FLOOR, chooseOnset, bandEnergy, AGREE_MS, LEADING_EDGE_LATE_MS,
  LATE_RULE_MAX_MARGIN_DB,
} from '../src/bench/onset.js';
import { recheckRun } from '../tools/bench_recheck.mjs';

const SR = 48000;
const Q = 128;

// Deterministic noise.
function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32) * 2 - 1;
}

/**
 * Build a capture of `seconds` whose context frames start at `firstFrame`.
 * Each trial's click appears `delay(i)` seconds after its startAt.
 */
function simulate({ trials, delay = () => 0.040, seconds, firstFrame = 4800,
  noise = 0.001, gain = 0.5, mutate = null }) {
  const total = Math.round(seconds * SR);
  const x = new Float32Array(total);
  const r = rng(7);
  for (let i = 0; i < total; i++) x[i] = r() * noise;
  const click = makeClick(SR);
  trials.forEach((t, i) => {
    const at = Math.round((t.startAt + delay(i)) * SR) - firstFrame;
    for (let j = 0; j < click.length && at + j < total; j++) x[at + j] += click[j] * gain;
  });
  if (mutate) mutate(x, firstFrame);
  const cap = new CaptureBuffer(SR, seconds + 1);
  // What the page knows about the run: where it began and ended on the
  // context clock, and how far each clock advanced.
  cap.run = { expect: { from: firstFrame / SR, to: (firstFrame + total) / SR },
    clock: { contextS: seconds, wallS: seconds } };
  return { x, cap, push: (skip = () => false, basis = 'currentFrame') => {
    for (let off = 0; off < total; off += Q) {
      if (skip(off + firstFrame)) continue;
      cap.noteBasis(basis);
      cap.push(firstFrame + off, x.subarray(off, Math.min(total, off + Q)));
    }
    cap.finish();
    return cap;
  } };
}

function schedule(n, { first = 0.5, every = 1.0, ahead = 0.1, late = 0 } = {}) {
  // ahead > 0: start(when = deadline) called `ahead` early (scheduled mode).
  // ahead = 0: start() called `late` after the deadline (at-deadline mode).
  return Array.from({ length: n }, (_, i) => {
    const deadline = first + i * every + 4800 / SR;
    return ahead > 0
      ? { trial: i, deadline, calledAt: deadline - ahead, startAt: deadline }
      : { trial: i, deadline, calledAt: deadline + late, startAt: deadline + late };
  });
}

const check = (res, name) => res.checks.find((c) => c.check === name);
const analyse = (o) => analyseTrials({ ...o.capture.run, ...o });

test('the click starts at full level after its lead and fades at the end', () => {
  const c = makeClick(SR);
  const lead = Math.round(0.010 * SR);
  assert.equal(c.length, lead + Math.round(0.020 * SR));
  for (let i = 0; i < lead; i++) assert.equal(c[i], 0);
  assert.ok(Math.abs(c[lead] - 0.3) < 1e-6, 'cosine phase: first body sample is the amplitude');
  assert.ok(Math.abs(c[c.length - 1]) < 1e-6, 'faded to zero');
});

test('detection finds a click in noise and rejects a short tap', () => {
  const x = new Float32Array(SR);
  const r = rng(1);
  for (let i = 0; i < x.length; i++) x[i] = r() * 0.001;
  x[20000] = 0.9;                                // a 1-sample tap first
  const click = makeClick(SR, { lead: 0 });
  x.set(click.map((v, j) => v + x[30000 + j]), 30000);
  const { index } = detectOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(index, 30000);
});

test('the floor keeps a silent room from setting the threshold at its noise', () => {
  const x = new Float32Array(SR);                // digital silence
  x[30000] = FLOOR * 0.9;
  const { index, threshold } = detectOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(threshold, FLOOR);
  assert.equal(index, null);
});

test('p95 and median follow check_audio rules', () => {
  const v = Array.from({ length: 20 }, (_, i) => i + 1);  // 1..20
  assert.equal(p95(v), 19);                      // round(0.95*19)=18 -> 19
  assert.equal(median(v), 10.5);
  assert.equal(p95([5]), 5);
  // n = 31: 0.95 * 30 = 28.5; Python's round gives rank 28, Math.round 29.
  const v31 = Array.from({ length: 31 }, (_, i) => i);
  assert.equal(p95(v31), 28);
  // n = 11: 9.5 rounds to the even 10 either way.
  assert.equal(p95(Array.from({ length: 11 }, (_, i) => i)), 10);
});

test('a clean run measures the round trip and passes the target', () => {
  const trials = schedule(5);
  const sim = simulate({ trials, seconds: 6, delay: () => 0.040 });
  const res = analyse({ capture: sim.push(), trials });
  assert.equal(check(res, 'acoustic_onset_detection').status, PASS);
  const dist = check(res, 'acoustic_onset_distribution');
  assert.equal(dist.status, PASS, dist.detail);
  for (const v of dist.round_trip_ms) assert.ok(Math.abs(v - 50) < 0.1, v);  // 40 + 10 ms lead
  for (const v of dist.round_trip_net_ms) assert.ok(Math.abs(v - 40) < 0.1, v);
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, PASS);
  assert.equal(verdict(res.checks), PASS);
});

test('a slow path fails the target', () => {
  const trials = schedule(4);
  const sim = simulate({ trials, seconds: 5, delay: () => 0.150 });
  const res = analyse({ capture: sim.push(), trials });
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, FAIL);
});

test('a late start() call in at-deadline mode is included from the deadline', () => {
  const trials = schedule(4, { ahead: 0, late: 0.012 });
  const sim = simulate({ trials, seconds: 5, delay: () => 0.040 });
  const dist = check(analyse({ capture: sim.push(), trials }), 'acoustic_onset_distribution');
  for (const v of dist.round_trip_net_ms) assert.ok(Math.abs(v - 52) < 0.1, v);
  for (const v of dist.call_delay_ms) assert.ok(Math.abs(v - 12) < 0.01, v);
});

test('a start scheduled before the deadline fails the target', () => {
  const trials = schedule(4);
  trials[1] = { ...trials[1], startAt: trials[1].deadline - 0.020 };
  const sim = simulate({ trials, seconds: 5 });
  const res = analyse({ capture: sim.push(), trials });
  const target = check(res, 'meets_candidate_onset_target_acoustic');
  assert.equal(target.status, FAIL);
  assert.match(target.detail, /early trigger: 1/);
});

test('calling start() ahead with a start at the deadline is not early', () => {
  const trials = schedule(3, { ahead: 0.2 });
  const res = analyse({ capture: simulate({ trials, seconds: 4 }).push(), trials });
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').early_commits, 0);
});

test('an early start fails the target even when nothing is heard', () => {
  const trials = schedule(3);
  trials[0] = { ...trials[0], startAt: trials[0].deadline - 0.020 };
  const sim = simulate({ trials, seconds: 4, gain: 0 });
  const res = analyse({ capture: sim.push(), trials });
  assert.equal(check(res, 'acoustic_onset_detection').status, FAIL);
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, FAIL);
});

test('a microphone that hears nothing fails detection and leaves the target unjudged', () => {
  const trials = schedule(3);
  const res = analyse({ capture: simulate({ trials, seconds: 4, gain: 0 }).push(), trials });
  assert.equal(check(res, 'acoustic_onset_detection').status, FAIL);
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, INCONCLUSIVE);
});

test('fewer trials than requested fails detection', () => {
  const trials = schedule(3);
  const res = analyse({ capture: simulate({ trials, seconds: 4 }).push(), trials, requested: 5 });
  assert.equal(check(res, 'acoustic_onset_detection').status, FAIL);
  assert.notEqual(verdict(res.checks), PASS);
});

test('a detection before the click body is a suspect, not a figure', () => {
  // Sound 5 ms after the scheduled start is inside the 10 ms lead: impossible.
  const trials = schedule(3);
  const sim = simulate({ trials, seconds: 4, delay: () => -0.005 });
  const res = analyse({ capture: sim.push(), trials });
  assert.ok(res.rows.every((r) => r.suspect_reason === 'before_clip_body'));
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, INCONCLUSIVE);
});

test('an early transient is an early outlier', () => {
  const trials = schedule(5);
  const sim = simulate({ trials, seconds: 6, delay: (i) => (i === 2 ? 0.040 : 0.090) });
  const res = analyse({ capture: sim.push(), trials });
  assert.equal(res.rows[2].suspect_reason, 'early_outlier');
  assert.equal(check(res, 'acoustic_onset_distribution').status, INCONCLUSIVE);
});

test('a frame gap is listed, kept as a hole, and makes the run inconclusive', () => {
  const trials = schedule(4);
  const sim = simulate({ trials, seconds: 5 });
  const gapAt = Math.round(trials[2].startAt * SR) - 2000;     // inside trial 2's noise window
  const cap = sim.push((f) => f >= gapAt && f < gapAt + 4 * Q);
  const integ = cap.integrity(cap.run);
  assert.equal(integ.continuous, false);
  assert.equal(integ.gaps, 1);
  assert.ok(integ.gap_frames >= 4 * Q - Q && integ.gap_frames <= 5 * Q);
  const res = analyse({ capture: cap, trials });
  assert.equal(res.rows[2].window_damaged, true);
  assert.equal(check(res, 'acoustic_onset_distribution').status, INCONCLUSIVE);
  // The damaged trial is left out of the figures.
  assert.equal(check(res, 'acoustic_onset_distribution').round_trip_ms.length, 3);
  // Positions after the gap are not shifted: trial 3 still measures 50 ms.
  const dist = check(res, 'acoustic_onset_distribution');
  for (const v of dist.round_trip_ms) assert.ok(Math.abs(v - 50) < 0.1, v);
});

test('a run of exact zeros mid-capture counts as a possible dropout', () => {
  const trials = schedule(3);
  // At 3.5 s: after every trial window, so only the integrity rule can see it.
  const sim = simulate({ trials, seconds: 4, mutate: (x) => x.fill(0, SR * 3.5, SR * 3.5 + 2400) });
  const cap = sim.push();
  const integ = cap.integrity(cap.run);
  assert.equal(integ.zero_runs, 1);
  assert.equal(integ.continuous, false);
  const res = analyse({ capture: cap, trials });
  assert.ok(res.rows.every((r) => !r.window_damaged));
  const dist = check(res, 'acoustic_onset_distribution');
  assert.equal(dist.status, INCONCLUSIVE);
  assert.match(dist.detail, /capture not continuous/);
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, INCONCLUSIVE);
});

test('zeros in the first 200 ms of a stream are start-up, not a dropout', () => {
  const trials = schedule(2);
  const sim = simulate({ trials, seconds: 3, mutate: (x) => x.fill(0, 0, 4800) });
  const cap = sim.push();
  assert.equal(cap.integrity(cap.run).continuous, true);
});

// --- R14 round-1 fixes ---------------------------------------------------------

test('a stream that stops and never resumes is not continuous (R14-F01)', () => {
  const trials = schedule(3);
  const sim = simulate({ trials, seconds: 4 });
  const stopAt = 4800 + 2 * SR;
  const cap = sim.push((f) => f >= stopAt);
  const integ = cap.integrity(cap.run);
  assert.equal(integ.gaps, 0, 'no gap inside the stream');
  assert.equal(integ.continuous, false);
  assert.ok(integ.missing_tail_s > 1.9, integ.missing_tail_s);
  assert.match(integ.problems.join(), /stopped .* early/);
});

test('a stream that starts late is not continuous (R14-F01)', () => {
  const trials = schedule(2);
  const sim = simulate({ trials, seconds: 3 });
  const cap = sim.push((f) => f < 4800 + SR);
  assert.match(cap.integrity(cap.run).problems.join(), /started .* late/);
});

test('no input at all is not continuous (R14-F01)', () => {
  const cap = new CaptureBuffer(SR, 5);
  const integ = cap.integrity({ expect: { from: 0, to: 3 }, clock: { contextS: 3, wallS: 3 } });
  assert.equal(integ.continuous, false);
  assert.ok(integ.problems.includes('no input received'));
});

test('an audio clock that stops while the wall clock runs is a suspension (R14-F01)', () => {
  const sim = simulate({ trials: schedule(2), seconds: 3 });
  const cap = sim.push();
  const integ = cap.integrity({ ...cap.run, clock: { contextS: 3, wallS: 8 } });
  assert.equal(integ.continuous, false);
  assert.match(integ.problems.join(), /fell 5\.000 s behind/);
});

test('quanta with no input are holes, listed as gaps (R14-F01)', () => {
  const cap = new CaptureBuffer(SR, 2);
  const x = new Float32Array(Q).fill(0.01);
  cap.noteBasis('currentFrame');
  cap.push(0, x);
  cap.markMissing(Q, Q);
  cap.push(2 * Q, x);
  cap.finish();
  const integ = cap.integrity({ expect: { from: 0, to: 3 * Q / SR }, clock: { contextS: 1, wallS: 1 } });
  assert.equal(integ.no_input_quanta, 1);
  assert.equal(integ.continuous, false);
  assert.equal(cap.indexOf(2 * Q / SR), 2 * Q, 'later samples not shifted');
});

test('without coverage information a capture is never called continuous (R14-F01)', () => {
  const sim = simulate({ trials: schedule(1), seconds: 2 });
  const integ = sim.push().integrity();
  assert.equal(integ.continuous, false);
  assert.ok(integ.problems.includes('coverage not checked'));
});

test('counted frame numbers do not support a PASS (R14-F02)', () => {
  const trials = schedule(3);
  const sim = simulate({ trials, seconds: 4 });
  const res = analyse({ capture: sim.push(undefined, 'counted'), trials });
  const dist = check(res, 'acoustic_onset_distribution');
  assert.equal(dist.status, INCONCLUSIVE);
  assert.match(dist.detail, /frame basis counted/);
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, INCONCLUSIVE);
});

test('the target is judged net of the click lead, and both figures are given (R14-F03)', () => {
  // Gross 105 ms, net 95 ms: PASS here; check_audio.py would judge 105.
  const trials = schedule(4);
  const sim = simulate({ trials, seconds: 5, delay: () => 0.095 });
  const target = check(analyse({ capture: sim.push(), trials }), 'meets_candidate_onset_target_acoustic');
  assert.equal(target.status, PASS);
  assert.equal(target.judged_on, 'net_of_lead');
  assert.ok(Math.abs(target.p95_gross_ms - 105) < 0.1, target.p95_gross_ms);
  assert.match(target.detail, /gross 105\.0 ms/);
});

// --- R15 round-2 fixes ---------------------------------------------------------

function cleanCapture() {
  const sim = simulate({ trials: schedule(1), seconds: 3 });
  return sim.push();
}

test('edge tolerance is 0.1 s: 0.09 s missing passes, 0.11 s fails (R15-F03)', () => {
  const cap = cleanCapture();
  const { from, to } = cap.run.expect;
  const ok = cap.integrity({ ...cap.run, expect: { from: from - 0.09, to: to + 0.09 } });
  assert.equal(ok.continuous, true, ok.problems.join());
  const head = cap.integrity({ ...cap.run, expect: { from: from - 0.11, to } });
  assert.match(head.problems.join(), /started/);
  const tail = cap.integrity({ ...cap.run, expect: { from, to: to + 0.11 } });
  assert.match(tail.problems.join(), /stopped/);
});

test('clock-lag tolerance is 0.25 s: 0.2 s passes, 0.3 s fails (R15-F03)', () => {
  const cap = cleanCapture();
  const at = (lag) => cap.integrity({ ...cap.run, clock: { contextS: 3, wallS: 3 + lag } });
  assert.equal(at(0.2).continuous, true);
  assert.equal(at(0.3).continuous, false);
});

test('a sleep that stops performance.now() is caught by Date.now() (R15-F01)', () => {
  const cap = cleanCapture();
  const integ = cap.integrity({ ...cap.run, clock: { contextS: 3, wallS: 3, epochS: 8 } });
  assert.equal(integ.continuous, false);
  assert.ok(Math.abs(integ.clock_lag_s - 5) < 1e-9);
});

test('a mixed frame basis does not support a PASS (R15-F03)', () => {
  const trials = schedule(3);
  const sim = simulate({ trials, seconds: 4 });
  const cap = sim.push();
  cap.noteBasis('counted');
  assert.equal(cap.basis, 'mixed');
  const dist = check(analyse({ capture: cap, trials }), 'acoustic_onset_distribution');
  assert.equal(dist.status, INCONCLUSIVE);
  assert.match(dist.detail, /frame basis mixed/);
});

test('events that say audio or the microphone stopped are problems (R15-F01)', () => {
  const ev = (type) => ({ type });
  assert.deepEqual(eventProblems([ev('visibility_hidden'), ev('visibility_visible'), ev('wake_lock_held')]), []);
  for (const t of ['context_suspended', 'context_interrupted', 'track_mute', 'track_ended',
    'pagehide', 'audio_stopped', 'run_fault', 'context_closed']) {
    assert.equal(eventProblems([ev(t)]).length, 1, t);
  }
  assert.match(eventProblems([ev('track_mute'), ev('track_mute')])[0], /^2 track_mute/);
});

test('any context state change during a run is a problem, even one reading running (R16-F01)', () => {
  // A change delivered late, after a lock, can already read "running".
  assert.equal(eventProblems([{ type: 'context_running' }]).length, 1);
  assert.equal(eventProblems([{ type: 'context_whatever_safari_adds' }]).length, 1);
});

// --- M1-ipad-007: matched filter and levels -------------------------------------

test('a click below the old floor is found by the matched filter (M1-ipad-007)', () => {
  // Captured peak 0.3 * 0.02 = 0.006, below the 0.0092 floor that missed the
  // 3/4- and 1/2-volume clicks on 2026-12-01.
  const trials = schedule(5);
  const sim = simulate({ trials, seconds: 6, gain: 0.02, noise: 0.0005 });
  const res = analyse({ capture: sim.push(), trials });
  const det = check(res, 'acoustic_onset_detection');
  assert.equal(det.status, PASS, det.detail);
  assert.equal(det.cross_check.threshold_detector_found, 0);
  for (const r of res.rows) {
    assert.ok(Math.abs((r.onset - r.startAt) * 1000 - 50) < 0.1, r.onset - r.startAt);
    assert.ok(r.levels.peak_margin_db < 0, 'below the threshold detector');
    assert.ok(r.matched.margin_db > 0);
  }
  assert.equal(check(res, 'meets_candidate_onset_target_acoustic').status, PASS);
});

test('the matched filter finds nothing in noise alone', () => {
  for (const noise of [0.001, 0.02]) {
    const trials = schedule(10);
    const sim = simulate({ trials, seconds: 11, gain: 0, noise });
    const res = analyse({ capture: sim.push(), trials });
    assert.equal(res.rows.filter((r) => r.onset !== null).length, 0, `noise ${noise}`);
    assert.equal(check(res, 'acoustic_onset_detection').status, FAIL);
  }
});

test('at a high level both detectors agree to within 0.1 ms', () => {
  const trials = schedule(4);
  const det = check(analyse({ capture: simulate({ trials, seconds: 5 }).push(), trials }),
    'acoustic_onset_detection');
  const cc = det.cross_check;
  assert.equal(cc.trials_with_both, 4);
  assert.equal(cc.threshold_detector_found, 4);
  assert.equal(det.status, PASS);
  assert.ok(Math.abs(cc.threshold_minus_matched_ms.median) < 0.1, cc.threshold_minus_matched_ms);
});

test('levels are recorded for a trial that is not found', () => {
  const trials = schedule(2);
  const res = analyse({ capture: simulate({ trials, seconds: 3, gain: 0 }).push(), trials });
  for (const r of res.rows) {
    assert.equal(r.onset, null);
    assert.ok(r.levels.noise_rms > 0);
    assert.ok(typeof r.levels.peak_margin_db === 'number');
    assert.ok(typeof r.matched.margin_db === 'number' && r.matched.margin_db < 0);
  }
});

test('an echo does not move the onset off the direct sound', () => {
  // A copy at half level 5 ms later, as from a nearby surface.
  const trials = schedule(4);
  const sim = simulate({ trials, seconds: 5, mutate: (x, first) => {
    const echo = Math.round(0.005 * SR);
    const copy = Float32Array.from(x);
    for (let i = echo; i < x.length; i++) x[i] += 0.5 * copy[i - echo];
  } });
  const dist = check(analyse({ capture: sim.push(), trials }), 'acoustic_onset_distribution');
  for (const v of dist.round_trip_ms) assert.ok(Math.abs(v - 50) < 0.5, v);
});

test('the matched filter is phase-independent: a sine-phase arrival is placed exactly', () => {
  // A speaker shifts the click's phase. A cosine-only correlation puts the
  // peak about a quarter cycle (6 samples) off; the quadrature pair does not.
  const tpl = clickTemplates(SR);
  const x = new Float32Array(SR);
  const r = rng(3);
  for (let i = 0; i < x.length; i++) x[i] = r() * 0.0005;
  for (let j = 0; j < tpl.sin.length; j++) x[30000 + j] += tpl.sin[j] * 0.01;
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.ok(mf.index !== null);
  // Within 3 samples (0.06 ms): the quadrature pair is not perfectly
  // orthogonal over a short faded burst, which leaves a small ripple.
  assert.ok(Math.abs(mf.index - 30000) <= 3, mf.index);
});

// --- M1-ipad-007 round 2 (R18) -----------------------------------------------------

function gaussNoise(n, rms, seed) {
  let s = seed >>> 0;
  const u = () => ((s = (s * 1664525 + 1013904223) >>> 0) + 0.5) / 2 ** 32;
  const x = new Float32Array(n);
  for (let i = 0; i < n; i++) x[i] = Math.sqrt(-2 * Math.log(u())) * Math.cos(2 * Math.PI * u()) * rms;
  return x;
}

test('louder noise in the search window is not a click (R18-F02)', () => {
  const x = gaussNoise(SR, 0.001, 9);
  for (let i = 15000; i < 40000; i++) x[i] *= 3;
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(mf.index, null);
  assert.equal(mf.rejected, 'not_click_shaped');
  assert.ok(mf.coherence < MIN_COHERENCE, mf.coherence);
});

test('a knock is not a click (R18-F02)', () => {
  const x = gaussNoise(SR, 0.001, 4);
  const g = gaussNoise(2400, 1, 5);
  let v = 0.05;
  for (let j = 0; j < 2400; j++) { x[30000 + j] += g[j] * v; v *= 0.995; }
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(mf.index, null);
});

test('a digitally silent noise window does not give a zero criterion (R18-F02)', () => {
  const x = new Float32Array(SR);
  x[30000] = 1e-7;                                 // a single tiny sample
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(mf.criterion, CRITERION_FLOOR);
  assert.equal(mf.index, null);
});

test('the 1.5x noise-maximum term guards against a loud event in the noise window (R18-F08)', () => {
  // A click-shaped burst in the noise window raises its maximum but barely its
  // RMS; a weaker click in the search window must not pass on RMS alone.
  // A long noise window, so the burst lifts its maximum far more than its RMS.
  const tpl = clickTemplates(SR);
  const x = gaussNoise(2 * SR, 0.0005, 6);
  for (let j = 0; j < tpl.cos.length; j++) x[3000 + j] += tpl.cos[j] * 0.02;
  for (let j = 0; j < tpl.cos.length; j++) x[60000 + j] += tpl.cos[j] * 0.022;
  const mf = matchedOnset(x, { noise: [0, 40000], search: [50000, 80000], sampleRate: SR });
  assert.ok(mf.peak > 6 * mf.noiseRms, 'passes the RMS term');
  assert.ok(mf.peak < 1.5 * mf.noiseMax, 'fails the maximum term');
  assert.equal(mf.index, null);
});

test('at a high level the onset is the leading edge, even with a strong reflection (R18-F03)', () => {
  // (An equal reflection at 12.1 ms can pull the matched filter onto the
  // reflection; that is a disagreement, set aside, tested below.)
  for (const echo of [[0.005, 1.0], [0.005, 0.5], [0.0121, 0.5]]) {
    const trials = schedule(4);
    const sim = simulate({ trials, seconds: 5, mutate: (x) => {
      const d = Math.round(echo[0] * SR), copy = Float32Array.from(x);
      for (let i = d; i < x.length; i++) x[i] += echo[1] * copy[i - d];
    } });
    const res = analyse({ capture: sim.push(), trials });
    const dist = check(res, 'acoustic_onset_distribution');
    assert.deepEqual(dist.onset_methods, { threshold_leading_edge: 4, matched_filter: 0 }, String(echo));
    for (const v of dist.round_trip_ms) assert.ok(Math.abs(v - 50) < 0.1, `${echo}: ${v}`);
  }
});

test('when the detectors disagree the trial is set aside, not used (R18-F03)', () => {
  // An equal, opposite-phase reflection 5 ms later moves the matched filter's
  // point far from the threshold detector's leading edge.
  const trials = schedule(4);
  const sim = simulate({ trials, seconds: 5, mutate: (x) => {
    const d = Math.round(0.005 * SR), copy = Float32Array.from(x);
    for (let i = d; i < x.length; i++) x[i] -= copy[i - d];
  } });
  const res = analyse({ capture: sim.push(), trials });
  // Each trial is either set aside as a disagreement or, where the echo
  // spoils the shape, not accepted at all; none is used as a figure.
  assert.ok(res.rows.every((r) => r.suspect_reason === 'methods_disagree'
    || (r.onset === null && r.matched.rejected === 'not_click_shaped')));
  assert.notEqual(check(res, 'acoustic_onset_distribution').status, PASS);
});

test('detectors finding different events more than 3 ms apart: set aside (R18-F03)', () => {
  // A weak click-shaped precursor 10 ms early trips the threshold detector;
  // the matched filter locks onto the strong click.
  const trials = schedule(4);
  const tpl = clickTemplates(SR);
  const sim = simulate({ trials, seconds: 5, mutate: (x, first) => {
    for (const t of trials) {
      const at = Math.round((t.startAt + 0.050 - 0.010) * SR) - first;
      for (let j = 0; j < tpl.cos.length; j++) x[at + j] += tpl.cos[j] * 0.012;
    }
  } });
  const res = analyse({ capture: sim.push(), trials });
  assert.ok(res.rows.every((r) => r.suspect_reason === 'methods_disagree'), res.rows.map((r) => r.suspect_reason));
  assert.equal(check(res, 'acoustic_onset_distribution').status, INCONCLUSIVE);
  assert.notEqual(check(res, 'meets_candidate_onset_target_acoustic').status, PASS);
  assert.notEqual(check(res, 'meets_candidate_onset_target_acoustic').status, PASS);
});

test('a weak click is timed by the matched filter alone, and says so', () => {
  const trials = schedule(3);
  const res = analyse({ capture: simulate({ trials, seconds: 4, gain: 0.02, noise: 0.0005 }).push(), trials });
  const dist = check(res, 'acoustic_onset_distribution');
  assert.deepEqual(dist.onset_methods, { threshold_leading_edge: 0, matched_filter: 3 });
  assert.match(dist.detail, /matched filter alone: 3 \(a matched-filter onset can be moved/);
});

test('low-frequency hum does not get a real click rejected (R19-F01)', () => {
  const trials = schedule(4);
  const sim = simulate({ trials, seconds: 5, gain: 0.0033, noise: 0.0005, mutate: (x) => {
    for (let i = 0; i < x.length; i++) {
      x[i] += 0.003 * Math.sin(2 * Math.PI * 50 * i / SR) + 0.002 * Math.sin(2 * Math.PI * 150 * i / SR);
    }
  } });
  const res = analyse({ capture: sim.push(), trials });
  for (const r of res.rows) {
    assert.ok(r.onset !== null, `${r.matched.rejected} coherence ${r.matched.coherence}`);
    assert.ok(r.matched.coherence >= MIN_COHERENCE);
  }
});

test('a near-pitch tone is not a click (R19-F01 band, R18-F02)', () => {
  const x = gaussNoise(SR, 0.001, 8);
  for (let j = 0; j < 960; j++) x[30000 + j] += 0.003 * Math.cos(2 * Math.PI * 2100 * j / SR);
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(mf.index, null);
});

test('a late threshold crossing on a slowly rising click is not the onset (R19-F02)', () => {
  // The click's body rises over 4 ms, so a level just above the threshold
  // floor crosses it late; the matched filter's point stands.
  const trials = schedule(4);
  const ramp = Math.round(0.004 * SR);
  const body = makeClick(SR).subarray(Math.round(0.010 * SR));
  const sim = simulate({ trials, seconds: 5, gain: 0, noise: 0.0003, mutate: (x, first) => {
    for (const t of trials) {
      const at = Math.round((t.startAt + 0.050) * SR) - first;
      for (let j = 0; j < body.length; j++) x[at + j] += body[j] / 0.3 * 0.012 * Math.min(1, j / ramp);
    }
  } });
  const res = analyse({ capture: sim.push(), trials });
  // The late-crossing trials are kept and the run can pass (R20-F03).
  const dist = check(res, 'acoustic_onset_distribution');
  assert.equal(dist.status, PASS, dist.detail);
  assert.equal(dist.round_trip_ms.length, 4);
  for (const r of res.rows) {
    assert.ok(r.onset !== null);
    assert.equal(r.suspect, false);
    assert.ok(r.levels.peak_margin_db < LATE_RULE_MAX_MARGIN_DB, r.levels.peak_margin_db);
    assert.equal(r.onset_method, 'matched_filter');
    assert.ok(r.threshold_late_ms > 0.5, r.threshold_late_ms);
    assert.ok(r.threshold_onset > r.onset, 'the late crossing is later than the onset used');
    // A ramped arrival has no sharp start; against a full-level template the
    // matched filter lands about a quarter of the ramp in.
    assert.ok(Math.abs((r.onset - r.startAt) * 1000 - 50) < 1.5, (r.onset - r.startAt) * 1000);
  }
});

test('the criterion floor is a real floor: a vanishing click in silence is not found (R19-F05)', () => {
  const tpl = clickTemplates(SR);
  const x = new Float32Array(SR);
  for (let j = 0; j < tpl.cos.length; j++) x[30000 + j] = tpl.cos[j] * 1e-8;
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(mf.index, null);
  assert.equal(mf.rejected, 'below_criterion');
  assert.ok(CRITERION_FLOOR >= 1e-6);
});

// --- M1-ipad-008: R20-F01 and R20-F03 ---

test("which onset is used: the rule's limits (R19-F02, R20-F01, R20-F03)", () => {
  const ms = (v) => Math.round(v / 1000 * SR);
  const at = (diffMs, margin) => chooseOnset({ thresholdIndex: 10000 + ms(diffMs),
    matchedIndex: 10000, sampleRate: SR, peakMarginDb: margin });
  assert.equal(AGREE_MS, 3.0);
  assert.equal(LEADING_EDGE_LATE_MS, 0.5);
  assert.equal(LATE_RULE_MAX_MARGIN_DB, 6);
  // Threshold detector found nothing: the matched filter.
  assert.deepEqual(chooseOnset({ thresholdIndex: null, matchedIndex: 5, sampleRate: SR, peakMarginDb: -3 }),
    { index: 5, method: 'matched_filter' });
  // Earlier than, equal to, or slightly after the matched filter's point:
  // the leading edge, at any margin.
  for (const d of [-2.9, -1.1, 0, 0.25, 0.5]) {
    for (const m of [0, 3, 13]) {
      const p = at(d, m);
      assert.equal(p.method, 'threshold_leading_edge', `${d} ms, ${m} dB`);
      assert.equal(p.index, 10000 + ms(d));
      assert.equal(p.thresholdLateMs, undefined);
      assert.equal(p.matchedEarlyMs, undefined);
    }
  }
  // Later than 0.5 ms near the threshold: crossed late, the matched filter.
  for (const d of [0.52, 1.4, 2.3, 3.0]) {
    for (const m of [-1, 2, 5.9]) {
      const p = at(d, m);
      assert.equal(p.method, 'matched_filter', `${d} ms, ${m} dB`);
      assert.equal(p.index, 10000);
      assert.ok(Math.abs(p.thresholdLateMs - ms(d) / SR * 1000) < 1e-9);
    }
  }
  // Later than 0.5 ms well above the threshold: the matched filter's point
  // is early (a reflection), the leading edge stands (R20-F01).
  for (const d of [0.52, 1.4, 2.5]) {
    for (const m of [6, 11, 14]) {
      const p = at(d, m);
      assert.equal(p.method, 'threshold_leading_edge', `${d} ms, ${m} dB`);
      assert.equal(p.index, 10000 + ms(d));
      assert.ok(p.matchedEarlyMs > 0.5);
    }
  }
  // More than 3 ms apart: set aside.
  for (const d of [-3.1, 3.1, 12]) assert.equal(at(d, 10).disagree, true, String(d));
  assert.equal(at(3.0, 10).disagree, undefined);
});

test('a loud click with a strong reflection keeps its exact leading edge (R20-F01)', () => {
  // The reflection's carrier is in anti-phase at 5.25 ms (2 kHz: 10.5
  // periods), cancelling the later part of the body: the matched filter's
  // point moves early, and the threshold crossing looks "late" against it.
  for (const [delay, gain] of [[0.00525, 0.85], [0.00275, 0.7], [0.00425, 0.6]]) {
    const trials = schedule(4);
    const sim = simulate({ trials, seconds: 5, gain: 0.1, mutate: (x) => {
      const d = Math.round(delay * SR), copy = Float32Array.from(x);
      for (let i = d; i < x.length; i++) x[i] += gain * copy[i - d];
    } });
    const res = analyse({ capture: sim.push(), trials });
    const dist = check(res, 'acoustic_onset_distribution');
    assert.deepEqual(dist.onset_methods, { threshold_leading_edge: 4, matched_filter: 0 }, `${delay} x ${gain}`);
    for (const v of dist.round_trip_ms) assert.ok(Math.abs(v - 50) < 0.1, `${delay} x ${gain}: ${v}`);
    for (const r of res.rows) assert.ok(r.levels.peak_margin_db >= LATE_RULE_MAX_MARGIN_DB);
    assert.ok(res.rows.some((r) => r.matched_early_ms > 0.5),
      `${delay} x ${gain}: the matched filter was early in at least one trial`);
  }
});

test('the shape threshold: a click at the noise level is kept, louder noise is not (R20-F03)', () => {
  const tpl = clickTemplates(SR);
  // A click at the noise RMS, a seed at the low end of its coherence.
  const x = gaussNoise(SR, 0.001, 14);
  for (let j = 0; j < tpl.cos.length; j++) x[30000 + j] += tpl.cos[j] * 0.001;
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(mf.rejected, null);
  assert.ok(Math.abs(mf.index - 30000) <= 2, String(mf.index));
  // Pins the band too: a wider or detuned band, or no lead-in, moves this.
  assert.ok(mf.coherence > 0.90 && mf.coherence < 0.93, String(mf.coherence));
  // Noise 3x louder from just before the search window, at a seed where it
  // scores above 0.5: rejected on shape, not on level.
  const y = gaussNoise(SR, 0.001, 204), g = gaussNoise(SR, 0.001 * Math.sqrt(8), 1204);
  for (let j = 13000; j < SR; j++) y[j] += g[j];
  const nf = matchedOnset(y, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.equal(nf.rejected, 'not_click_shaped');
  assert.ok(nf.coherence > 0.55 && nf.coherence < MIN_COHERENCE, String(nf.coherence));
  assert.equal(MIN_COHERENCE, 0.7);
});

test("a clean click's in-band ratio is about 1: the band is on the click (R20-F03)", () => {
  const tpl = clickTemplates(SR);
  const x = new Float32Array(SR);
  for (let j = 0; j < tpl.cos.length; j++) x[30000 + j] = tpl.cos[j] * 0.01;
  const mf = matchedOnset(x, { noise: [0, 10000], search: [15000, 40000], sampleRate: SR });
  assert.ok(mf.bandRatio > 0.95 && mf.bandRatio < 1.05, String(mf.bandRatio));
  assert.equal(mf.index, 30000);
  // The ratio is reported uncapped (here just above 1); coherence is capped.
  assert.ok(mf.bandRatio > 1, String(mf.bandRatio));
  assert.equal(mf.coherence, 1);
});

test('the shape band: unity gain at 2 kHz once settled, strongly cut an octave away (R20-F03)', () => {
  const A = 0.01, n = 960;
  const tone = (f) => Float32Array.from({ length: SR }, (_, i) => A * Math.cos(2 * Math.PI * f * i / SR));
  const rel = (f) => bandEnergy(tone(f), 5000, n, { sampleRate: SR }) / (n * A * A / 2);
  // Without the lead-in the filter is still rising at the window's start
  // and this reads about 0.976.
  assert.ok(Math.abs(rel(2000) - 1) < 0.005, String(rel(2000)));
  assert.ok(rel(1000) < 0.15, String(rel(1000)));
  assert.ok(rel(3000) < 0.35, String(rel(3000)));
});

test('bench_recheck re-applies the onset choice and flags what it cannot redo (R21-F03)', () => {
  // A synthetic saved run: onsets on a 48 kHz grid, deadline = startAt.
  const f = (n) => n / SR;
  const trial = (i, { thr, mf, onset, margin, suspect = false, damaged = false }) => ({
    trial: i, deadline: f(10000 * (i + 1)), startAt: f(10000 * (i + 1)),
    threshold_onset: thr === null ? null : f(thr), onset: f(onset),
    matched: { onset: f(mf) }, levels: { peak_margin_db: margin },
    suspect, window_damaged: damaged,
  });
  const run = (trials) => ({ kind: 'ipad_clicks_scheduled', operator: { volume: '12/16' },
    environment: { context: { sample_rate: SR } }, trials,
    checks: [{ check: 'acoustic_onset_distribution',
      round_trip_ms: trials.filter((t) => !t.suspect && !t.window_damaged)
        .map((t) => (t.onset - t.deadline) * 1000) }] });
  // 0: leading edge. 1: near threshold, crossed 2 ms late: matched filter.
  const good = [
    trial(0, { thr: 10000 + 4200, mf: 10000 + 4250, onset: 10000 + 4200, margin: 13 }),
    trial(1, { thr: 20000 + 4346, mf: 20000 + 4250, onset: 20000 + 4250, margin: 0.5 }),
  ];
  const ok = recheckRun(run(good));
  assert.equal(ok.status, 'ok');
  assert.equal(ok.applicable, 2);
  assert.equal(ok.changed, 0);
  assert.deepEqual(ok.now, ok.saved);
  // The same late crossing on a loud click, saved under the old rule as the
  // matched filter's point: now the leading edge, so the onset moves.
  const moved = recheckRun(run([good[0],
    trial(1, { thr: 20000 + 4346, mf: 20000 + 4250, onset: 20000 + 4250, margin: 11 })]));
  assert.equal(moved.status, 're-analysis needed');
  assert.equal(moved.changed, 1);
  assert.equal(moved.now, null);
  // More than 3 ms apart: would be set aside.
  const apart = recheckRun(run([good[0],
    trial(1, { thr: 20000 + 4250 + 200, mf: 20000 + 4250, onset: 20000 + 4250, margin: 11 })]));
  assert.equal(apart.changed, 1);
  assert.match(apart.notes.join(), /set aside/);
  // A suspect or damaged trial: the other rules are not re-run, so flagged.
  for (const extra of [{ suspect: true }, { damaged: true }]) {
    const r = recheckRun(run([...good, trial(2, { thr: 30000 + 4200, mf: 30000 + 4250,
      onset: 30000 + 4200, margin: 13, ...extra })]));
    assert.equal(r.status, 're-analysis needed', JSON.stringify(extra));
    assert.equal(r.applicable, 2);
  }
  // Rounding: an onset saved a fraction of a sample off still matches.
  const off = run(good.map((t) => ({ ...t, onset: t.onset + 0.2 / SR })));
  assert.equal(recheckRun(off).changed, 0);
  // Saved times a fraction of a sample off the grid: on the grid the
  // crossing is exactly 0.5 ms (24 samples) after the matched filter's
  // point, so the leading edge stands; unrounded it would be 24.8.
  const edge = run([trial(0, { thr: 10000 + 4274, mf: 10000 + 4250, onset: 10000 + 4274, margin: 0.5 })]);
  edge.trials[0].threshold_onset += 0.4 / SR;
  edge.trials[0].onset += 0.4 / SR;
  edge.trials[0].matched.onset -= 0.4 / SR;
  assert.equal(recheckRun(edge).changed, 0);
  // The saved figure is the file's own check, not recomputed from trials,
  // including on a flagged run (R22-F03).
  for (const extra of [{}, { damaged: true }]) {
    const d = run([...good, trial(2, { thr: 30000 + 4200, mf: 30000 + 4250,
      onset: 30000 + 4200, margin: 13, ...extra })]);
    d.checks[0].round_trip_ms = [80, 90, 100];
    const r = recheckRun(d);
    assert.deepEqual(r.saved, { median: 90, p95: 100 }, JSON.stringify(extra));
  }
  // Not a click run, or saved before the matched filter.
  assert.equal(recheckRun({ kind: 'ipad_capture', trials: [] }), null);
  assert.equal(recheckRun(run([{ ...good[0], matched: null }])).status, 'not applicable');
});
