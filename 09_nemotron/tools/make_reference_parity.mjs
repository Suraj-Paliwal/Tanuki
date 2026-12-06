// Cross-language fixture for the offline reference cuts (M5-002).
//
// analyse_reference.py claims to place each cut where the iPad's own trial controller
// would have committed an encouragement. This drives that controller
// (src/experiment/trial.js TrialController) as a dialogue trial over fixed synthetic
// speech-event streams, at each threshold, and records the deadline it committed
// (or none) in tests/fixtures/reference_parity.json. tests/test_analyse_reference.py
// requires analyse_reference.cut() to reproduce every case; tests/test_reference_parity.mjs
// regenerates the cases and fails if the fixture is stale, so neither side drifts alone.
//
//   node tools/make_reference_parity.mjs           # rewrite the fixture
//   node tools/make_reference_parity.mjs --check   # exit 1 if it is stale
//
// Streams avoid exact ties (an onset received within 20 ms of a deadline): there the
// controller's tick granularity, not the rule, decides.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { TrialController } from '../src/experiment/trial.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
export const FIXTURE = join(ROOT, 'tests', 'fixtures', 'reference_parity.json');
const ZERO = 100, CAP_S = 60, TICK = 0.005, THRESHOLDS = [0.5, 1.0, 2.0], BUDGET = 0.05;

function lcg(seed) {
  let s = Math.imul(seed, 2654435761) >>> 0;       // spread small seeds (R47-F03)
  const next = () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 2 ** 32; };
  for (let k = 0; k < 4; k++) next();
  return next;
}

/** One stream: alternating speech runs and pauses from shortly before recall zero. The
 *  detector reports in order, so an offset is always confirmed before the next onset. */
function stream(seed) {
  const r = lcg(seed);
  const ev = [];
  const strong = r() < 0.3;                       // some streams carry a last-strong time on offsets
  let t = ZERO - 3 + r() * 9;                     // usually after recall zero, sometimes during the instruction
  const runs = 2 + Math.floor(r() * 6);
  let lagOn = 0.05 + r() * 0.3;
  for (let k = 0; k < runs; k++) {
    ev.push({ kind: 'speech_onset', event_time: +t.toFixed(4), confirmed_time: +(t + lagOn).toFixed(4) });
    t += 0.3 + r() * 3;
    const pause = 0.2 + r() * 2.8;
    const nextLagOn = 0.05 + r() * 0.3;
    let lagOff = 0.1 + r() * (r() < 0.2 ? 2.0 : 0.4);                 // sometimes a very late offset
    if (k < runs - 1) lagOff = Math.min(lagOff, pause + nextLagOn - 0.01);
    const off = { kind: 'speech_offset', event_time: +t.toFixed(4), confirmed_time: +(t + lagOff).toFixed(4) };
    if (strong) off.strong_event_time = +(t - r() * 0.3).toFixed(4);
    ev.push(off);
    t += pause;
    lagOn = nextLagOn;
  }
  // How the recall ends: the cap, or a completion mark / stop part-way through.
  const last = ev[ev.length - 1].confirmed_time;
  const u = r();
  const end = u < 0.3 ? { type: 'completion_mark', t: +(ZERO + 0.5 + r() * (last - ZERO)).toFixed(4) }
    : u < 0.4 ? { type: 'stop', t: +(ZERO + 0.5 + r() * (last - ZERO)).toFixed(4) } : null;
  return { events: ev, end, origin: strong ? 'last_strong' : 'run_end' };
}

function tied({ events, end, origin }, th) {
  for (const e of events) {
    if (e.kind !== 'speech_offset') continue;
    const d = (origin === 'last_strong' && e.strong_event_time != null ? e.strong_event_time : e.event_time) + th;
    if (end && Math.abs(end.t - d) < 0.02) return true;
    if (events.some((o) => o.kind === 'speech_onset' && Math.abs(o.confirmed_time - d) < 0.02)) return true;
    if (Math.abs(e.confirmed_time - d - BUDGET) < 0.02) return true;
  }
  return false;
}

/** The controller's committed deadline for this stream at this threshold, or null. */
function live({ events, end, origin }, th) {
  const c = new TrialController({ trial_id: 't', story_id: 's', type: 'dialogue', threshold_s: th, cap_s: CAP_S,
    lateness_budget_s: BUDGET, origin });
  c.handle([{ type: 'start', t: ZERO - 12 }]);
  c.handle([{ type: 'story_ended', t: ZERO - 5 }]);
  const inputs = events.map((e) => ({ type: 'speech', t: e.confirmed_time, event: e }));
  inputs.push({ type: 'instruction_ended', t: ZERO, audible_end: ZERO });
  if (end) inputs.push({ ...end });
  for (let t = ZERO; t <= ZERO + CAP_S + 1; t += TICK) inputs.push({ type: 'tick', t: +t.toFixed(4) });
  inputs.sort((a, b) => a.t - b.t);
  for (const e of inputs) {
    const acts = c.handle([e]);
    const commit = acts.find((a) => a.action === 'commit_prompt');
    if (commit) return commit.deadline;
    if (c.terminal) break;
  }
  return null;
}

export function cases() {
  const out = [];
  for (let seed = 1; out.length < 60 * 3 && seed < 2000; seed++) {
    const st = stream(seed);
    if (THRESHOLDS.some((th) => tied(st, th))) continue;
    for (const th of THRESHOLDS) out.push({ seed, threshold_s: th, recall_zero: ZERO, cap_at: ZERO + CAP_S,
      end: st.end ? st.end.t : ZERO + CAP_S, end_kind: st.end ? st.end.type : 'cap', origin: st.origin,
      lateness_budget_s: BUDGET, events: st.events, committed_deadline: live(st, th) });
  }
  return out;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const text = JSON.stringify({ note: 'generated by tools/make_reference_parity.mjs; do not edit', cases: cases() }, null, 1) + '\n';
  if (process.argv.includes('--check')) {
    const same = readFileSync(FIXTURE, 'utf8') === text;
    console.log(same ? 'fixture up to date' : 'fixture is stale: run node tools/make_reference_parity.mjs');
    process.exit(same ? 0 : 1);
  }
  writeFileSync(FIXTURE, text);
  const n = JSON.parse(text).cases;
  console.log(`${n.length} cases, ${n.filter((c) => c.committed_deadline !== null).length} with a committed encouragement`);
}
