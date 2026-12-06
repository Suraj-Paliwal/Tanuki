// Replays each recorded attempt's observed inputs (trial.json ledger: speech at its real
// receive time, ticks, completion, stop, faults) through the live trial controller as a
// dialogue trial at 0.5, 1.0 and 2.0 s, and prints the deadline each would have committed
// (null for none) as JSON. Method from reviewer R47. Used by tools/check_reference_cuts.py.
//
//   node tools/replay_reference.mjs <data-root>
//
// Reads only.
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { TrialController } from '../src/experiment/trial.js';

const root = process.argv[2];
if (!root) { console.error('usage: node tools/replay_reference.mjs <data-root>'); process.exit(2); }
const out = [];
for (const s of readdirSync(root)) {
  const td = join(root, s, 'trials');
  if (!existsSync(td)) continue;
  for (const t of readdirSync(td)) for (const a of readdirSync(join(td, t))) {
    const f = join(td, t, a, 'trial.json');
    if (!existsSync(f)) continue;
    let tr;
    try { const rec = JSON.parse(readFileSync(f, 'utf8')); tr = rec.trial ?? rec; } catch { continue; }
    if (tr.recall_zero == null || !Array.isArray(tr.ledger)) continue;
    const inputs = [];
    for (const l of tr.ledger) {
      if (l.kind !== 'observed' || !l.event) continue;
      const { type, ...ev } = l.event;
      inputs.push(type === 'speech' ? { type: 'speech', t: l.t, event: ev } : { ...l.event, t: l.t });
    }
    const replay = {};
    for (const th of [0.5, 1, 2]) {
      const c = new TrialController({ trial_id: 'replay', story_id: tr.story_id, type: 'dialogue', threshold_s: th,
        cap_s: tr.cap_s, lateness_budget_s: tr.timer?.lateness_budget_s, origin: tr.timer?.origin, profile: tr.timer?.profile });
      let committed = null;
      for (const e of inputs) {
        const k = c.handle([e]).find((x) => x.action === 'commit_prompt');
        if (k && committed === null) committed = k.deadline;
      }
      replay[th] = committed;
    }
    out.push({ attempt: `${s}/trials/${t}/${a}`, type: tr.type, replay });
  }
}
console.log(JSON.stringify(out));
