// Simulation of the iPad bench detector (src/bench/onset.js). Not a
// measurement: white Gaussian noise and idealised sounds, to see where the
// detector works and where it does not. Deterministic (fixed seeds).
//
//   node tools/bench_sim.mjs
//
// Prints tables used in validation/ipad_bench.md "Matched-filter detector".
import { makeClick, CaptureBuffer, analyseTrials, verdict, PASS } from '../src/bench/onset.js';

const SR = 48000, Q = 128, FIRST = 4800, N_TRIALS = 20;

function gauss(seed) {
  let s = seed >>> 0;
  const u = () => ((s = (s * 1664525 + 1013904223) >>> 0) + 0.5) / 2 ** 32;
  return () => Math.sqrt(-2 * Math.log(u())) * Math.cos(2 * Math.PI * u());
}

function trialsFor(n) {
  return Array.from({ length: n }, (_, i) => {
    const d = 0.6 + i * 1.0 + FIRST / SR;
    return { trial: i, deadline: d, calledAt: d - 0.1, startAt: d };
  });
}

/** One run: `place(x, at, i)` adds whatever trial i should contain at
 * sample `at` (the true onset of the click body). */
function run({ seed, noiseRms, place, delay = 0.040, noiseOf = null }) {
  const seconds = N_TRIALS + 2, total = seconds * SR;
  const x = new Float32Array(total), g = gauss(seed);
  for (let i = 0; i < total; i++) x[i] = g() * noiseRms;
  const trials = trialsFor(N_TRIALS);
  trials.forEach((t, i) => {
    const at = Math.round((t.startAt + delay + 0.010) * SR) - FIRST;   // body start
    place(x, at, i);
    if (noiseOf) noiseOf(x, at, i, g);
  });
  const cap = new CaptureBuffer(SR, seconds + 1);
  for (let off = 0; off < total; off += Q) {
    cap.noteBasis('currentFrame');
    cap.push(FIRST + off, x.subarray(off, Math.min(total, off + Q)));
  }
  cap.finish();
  const res = analyseTrials({ capture: cap, trials,
    expect: { from: FIRST / SR, to: (FIRST + total) / SR },
    clock: { contextS: seconds, wallS: seconds } });
  // "found" is what the analysis keeps: a trial set aside as a suspect (for
  // example because the detectors disagree) is not a figure.
  const pass = verdict(res.checks) === PASS;
  return res.rows.map((r) => ({
    runPass: pass,
    found: r.onset !== null && !r.suspect,
    errMs: r.onset === null ? null : (r.onset - r.startAt - delay - 0.010) * 1000,
    method: r.onset_method || null, disagree: !!r.methods_disagree,
    rejected: r.matched && r.matched.rejected,
    coherence: r.matched ? r.matched.coherence : null,
  }));
}

const body = makeClick(SR).subarray(Math.round(0.010 * SR));
const addClick = (amp, echoes = []) => (x, at) => {
  for (let j = 0; j < body.length; j++) x[at + j] += body[j] / 0.3 * amp;
  for (const [delayMs, gain] of echoes) {
    const e = at + Math.round(delayMs / 1000 * SR);
    for (let j = 0; j < body.length; j++) x[e + j] += body[j] / 0.3 * amp * gain;
  }
};
const SEEDS = [1, 2, 3, 4, 5];
function many(opts, seeds = SEEDS) {
  return seeds.flatMap((seed) => run({ ...opts, seed }));
}
/** Shape-test coherence over every trial the matched filter scored, found or
 * not: the figures quoted for MIN_COHERENCE come from here (R20-F02). */
function coh(rows) {
  const c = rows.map((r) => r.coherence).filter((v) => v !== null);
  return c.length ? `${Math.min(...c).toFixed(3)}..${Math.max(...c).toFixed(3)}` : '-';
}
function summary(rows) {
  const f = rows.filter((r) => r.found);
  const errs = f.map((r) => Math.abs(r.errMs)).sort((a, b) => a - b);
  const p95 = errs.length ? errs[Math.min(errs.length - 1, Math.round(0.95 * (errs.length - 1)))] : null;
  const signed = f.map((r) => r.errMs);
  return {
    found: `${f.length}/${rows.length}`,
    err_p95_ms: p95 === null ? '-' : p95.toFixed(2),
    err_range_ms: signed.length ? `${Math.min(...signed).toFixed(2)}..${Math.max(...signed).toFixed(2)}` : '-',
    leading_edge: f.filter((r) => r.method === 'threshold_leading_edge').length,
    matched_only: f.filter((r) => r.method === 'matched_filter').length,
    disagree: rows.filter((r) => r.disagree).length,
  };
}
const dbfs = (a) => (20 * Math.log10(a)).toFixed(1);

console.log('## Sensitivity: click peak vs Gaussian noise RMS (100 trials each, 5 seeds x 20)');
console.log('| click peak dBFS | noise RMS (dBFS) | found | \\|err\\| p95 ms | err range ms | leading edge | matched only | coherence |');
console.log('|---|---|---|---|---|---|---|---|');
for (const noiseRms of [0.0003, 0.001, 0.003]) {
  for (const peak of [0.03, 0.01, 0.003, 0.001]) {
    const rows = many({ noiseRms, place: addClick(peak) }), s = summary(rows);
    console.log(`| ${dbfs(peak)} | ${noiseRms} (${dbfs(noiseRms)}) | ${s.found} | ${s.err_p95_ms} | ${s.err_range_ms} | ${s.leading_edge} | ${s.matched_only} | ${coh(rows)} |`);
  }
}

console.log('\n## False detections (100 trials each)');
console.log('| case | detections | coherence |');
console.log('|---|---|---|');
const louder = (factor) => (x, at, i, g) => {
  for (let j = at - 2000; j < at + 20000; j++) x[j] += g() * 0.001 * Math.sqrt(factor * factor - 1);
};
const knock = (x, at, i) => {
  let v = 0.05; const g = gauss(100 + i);
  for (let j = 0; j < 2400; j++) { x[at + j] += g() * v; v *= 0.995; }
};
// A near-pitch tone: the in-band shape test (R19-F01) is what rejects it.
const tone = (amp) => (x, at) => {
  for (let j = 0; j < 960; j++) x[at + j] += amp * Math.cos(2 * Math.PI * 2100 * j / SR);
};
const hum = (x, at) => {
  for (let j = at - 6000; j < at + 30000; j++) {
    x[j] += 0.003 * Math.sin(2 * Math.PI * 50 * j / SR) + 0.002 * Math.sin(2 * Math.PI * 150 * j / SR);
  }
};
const falseRow = (label, opts) => {
  const rows = many(opts);
  console.log(`| ${label} | ${summary(rows).found} | ${coh(rows)} |`);
};
for (const noiseRms of [0.0003, 0.001, 0.003, 0.01]) {
  falseRow(`Gaussian noise only, RMS ${noiseRms}`, { noiseRms, place: () => {} });
}
for (const factor of [1.5, 2, 3]) {
  falseRow(`noise ${factor}x louder in the search window`, { noiseRms: 0.001, place: () => {}, noiseOf: louder(factor) });
}
falseRow('knock: broadband burst, 0.05 peak, 4 ms decay', { noiseRms: 0.001, place: knock });
for (const amp of [0.01, 0.003]) {
  falseRow(`2.1 kHz tone burst, 20 ms, ${amp} peak (${dbfs(amp)} dBFS)`, { noiseRms: 0.001, place: tone(amp) });
}

console.log('\n## Real clicks under other conditions (100 trials each)');
console.log('| case | found | \\|err\\| p95 ms | err range ms | leading edge | matched only | coherence |');
console.log('|---|---|---|---|---|---|---|');
{
  // Mains hum and a harmonic, louder than the click (R19-F01).
  const rows = many({ noiseRms: 0.001, place: addClick(0.001), noiseOf: hum }), s = summary(rows);
  console.log(`| click -60.0 dBFS under hum (50 Hz -50.5 dBFS + 150 Hz -54 dBFS) | ${s.found} | ${s.err_p95_ms} | ${s.err_range_ms} | ${s.leading_edge} | ${s.matched_only} | ${coh(rows)} |`);
}
for (const peak of [0.012, 0.03]) {
  // A click whose body rises over 4 ms, near and above the threshold floor
  // (R19-F02). Error is against the start of the ramp.
  const ramp = Math.round(0.004 * SR);
  const rows = many({ noiseRms: 0.0003, place: (x, at) => {
    for (let j = 0; j < body.length; j++) x[at + j] += body[j] / 0.3 * peak * Math.min(1, j / ramp);
  } }), s = summary(rows);
  console.log(`| click ${dbfs(peak)} dBFS rising over 4 ms | ${s.found} | ${s.err_p95_ms} | ${s.err_range_ms} | ${s.leading_edge} | ${s.matched_only} | ${coh(rows)} |`);
}

console.log('\n## Reflections (100 trials each, noise RMS 0.001)');
console.log('| click peak | reflection | kept | \\|err\\| p95 ms | err range ms | leading edge | matched only | set aside (disagree) | coherence |');
console.log('|---|---|---|---|---|---|---|---|---|');
for (const peak of [0.03, 0.003]) {
  for (const echo of [[5, 0.5], [5, 1.0], [5, -1.0], [5.25, 0.85], [12.1, 1.0], [12.1, -1.0]]) {
    const rows = many({ noiseRms: 0.001, place: addClick(peak, [echo]) }), s = summary(rows);
    console.log(`| ${dbfs(peak)} dBFS | ${echo[0]} ms x ${echo[1]} | ${s.found} | ${s.err_p95_ms} | ${s.err_range_ms} | ${s.leading_edge} | ${s.matched_only} | ${s.disagree} | ${coh(rows)} |`);
  }
}

// R20-F01: a reflection at any delay, not only 5 and 12.1 ms. At 2 kHz a
// delay ending in a quarter period puts the reflection's carrier in
// anti-phase whatever its sign. One seed per delay, 20 trials.
// The -39.0 dBFS click is within 6 dB of the threshold floor, where the
// late rule still applies (R21-F01). "Early PASS runs": delays whose
// 20-trial run passes with an onset more than 0.25 ms early, and the most
// negative error among them.
console.log('\n## Reflection delay sweep (1-12 ms in 0.25 ms steps, 20 trials per delay, noise RMS 0.001)');
console.log('| click peak | reflection gain | delays | kept | most negative err ms (at delay) | most positive err ms (at delay) | leading edge | matched only | set aside (disagree) | early PASS runs (worst err ms) |');
console.log('|---|---|---|---|---|---|---|---|---|---|');
for (const peak of [0.03, 0.0112, 0.003]) {
  for (const gain of [0.6, 0.7, 0.85]) {
    let kept = 0, total = 0, edge = 0, mfo = 0, dis = 0, n = 0, earlyPass = 0, earlyWorst = 0;
    let lo = [Infinity, null], hi = [-Infinity, null];
    for (let d = 1.0; d <= 12.0; d += 0.25) {
      n++;
      const rows = run({ seed: 1, noiseRms: 0.001, place: addClick(peak, [[d, gain]]) });
      const early = rows.filter((r) => r.found && r.errMs < -0.25);
      if (rows[0].runPass && early.length) {
        earlyPass++;
        earlyWorst = Math.min(earlyWorst, ...early.map((r) => r.errMs));
      }
      for (const r of rows) {
        total++;
        if (r.disagree) dis++;
        if (!r.found) continue;
        kept++;
        if (r.method === 'threshold_leading_edge') edge++; else mfo++;
        if (r.errMs < lo[0]) lo = [r.errMs, d];
        if (r.errMs > hi[0]) hi = [r.errMs, d];
      }
    }
    const f = (v) => (v[1] === null ? '-' : `${v[0].toFixed(2)} (${v[1]} ms)`);
    console.log(`| ${dbfs(peak)} dBFS | ${gain} | ${n} | ${kept}/${total} | ${f(lo)} | ${f(hi)} | ${edge} | ${mfo} | ${dis} | ${earlyPass}${earlyPass ? ` (${earlyWorst.toFixed(2)})` : ''} |`);
  }
}

// How early a passing run can be under a strong reflection, over more seeds
// than the sweep (R22-F01). Near the threshold AGREE_MS (3 ms) bounds it;
// for the matched filter alone nothing does.
console.log('\n## Early onsets in passing runs (delays 1-12 ms in 0.25 ms steps, seeds 1-4, 20 trials each, noise RMS 0.001)');
console.log('| click peak | reflection gain | runs | passing runs with an onset > 0.25 ms early | most negative err ms in a passing run (delay, seed) |');
console.log('|---|---|---|---|---|');
for (const peak of [0.0112, 0.003]) {
  for (const gain of [0.85, 1.0]) {
    let runs = 0, early = 0, worst = [0, null, null];
    for (const seed of [1, 2, 3, 4]) {
      for (let d = 1.0; d <= 12.0; d += 0.25) {
        runs++;
        const rows = run({ seed, noiseRms: 0.001, place: addClick(peak, [[d, gain]]) });
        if (!rows[0].runPass) continue;
        const e = rows.filter((r) => r.found && r.errMs < -0.25);
        if (!e.length) continue;
        early++;
        const m = Math.min(...e.map((r) => r.errMs));
        if (m < worst[0]) worst = [m, d, seed];
      }
    }
    console.log(`| ${dbfs(peak)} dBFS | ${gain} | ${runs} | ${early} | ${worst[1] === null ? '-' : `${worst[0].toFixed(2)} (${worst[1]} ms, seed ${worst[2]})`} |`);
  }
}

// The shape test's threshold (MIN_COHERENCE 0.7) against more seeds: the
// figures quoted in onset.js and the record (R20-F02).
const SEEDS40 = Array.from({ length: 40 }, (_, i) => i + 1);
console.log('\n## Shape-test coherence, 40 seeds x 20 trials (noise RMS 0.001)');
console.log('| case | coherence min | median | max | found |');
console.log('|---|---|---|---|---|');
for (const [label, opts] of [
  ['click -60.0 dBFS (at the noise RMS)', { place: addClick(0.001) }],
  ['click -60.0 dBFS under hum', { place: addClick(0.001), noiseOf: hum }],
  ['noise 3x louder in the search window', { place: () => {}, noiseOf: louder(3) }],
  ['knock', { place: knock }],
  ['2.1 kHz tone, -40.0 dBFS', { place: tone(0.01) }],
  ['2.1 kHz tone, -50.5 dBFS', { place: tone(0.003) }],
]) {
  const rows = many({ noiseRms: 0.001, ...opts }, SEEDS40);
  const c = rows.map((r) => r.coherence).filter((v) => v !== null).sort((a, b) => a - b);
  console.log(`| ${label} | ${c[0].toFixed(3)} | ${c[c.length >> 1].toFixed(3)} | ${c[c.length - 1].toFixed(3)} | ${summary(rows).found} |`);
}
