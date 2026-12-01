// Tests for src/bench/onset.js: the iPad bench's click, detector, capture
// buffer and trial analysis, on simulated captures. No browser, no device.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  makeClick, detectOnset, p95, median, CaptureBuffer, analyseTrials, verdict,
  eventProblems, PASS, FAIL, INCONCLUSIVE, FLOOR,
} from '../src/bench/onset.js';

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
  assert.deepEqual(eventProblems([ev('visibility_hidden'), ev('wake_lock_held'), ev('context_running')]), []);
  for (const t of ['context_suspended', 'context_interrupted', 'track_mute', 'track_ended',
    'pagehide', 'audio_stopped', 'run_fault', 'context_closed']) {
    assert.equal(eventProblems([ev(t)]).length, 1, t);
  }
  assert.match(eventProblems([ev('track_mute'), ev('track_mute')])[0], /^2 track_mute/);
});
