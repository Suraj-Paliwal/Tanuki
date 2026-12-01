// Re-apply the current onset choice (src/bench/onset.js chooseOnset) to saved
// iPad bench results, without the audio: each trial saves both detectors'
// onsets and the click's margin over the threshold (R20-F01).
//
//   node tools/bench_recheck.mjs [validation/ipad_runs]
//
// What it is and is not (R21-F03). It re-applies only the choice between
// the two detectors' onsets. It does not re-run the rest of analyseTrials:
// the suspect rules (at_window_start, before_clip_body, early_outlier) and
// the damaged-window exclusion. So:
//  - the "saved" figure is the file's own distribution check;
//  - a file whose figure this cannot reproduce exactly is flagged
//    "re-analysis needed" and gets no "now" figure. That is any file with
//    a suspect or damaged trial, or with an onset that would move.
// Runs saved before the matched filter existed are "not applicable".
import { readFileSync, readdirSync, realpathSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chooseOnset, median, p95 } from '../src/bench/onset.js';

/** Re-check one saved result (parsed JSON). Returns null for a non-click
 * file, else { volume, trials, status, applicable, changed, saved, now,
 * notes }; saved/now are { median, p95 } in ms from the deadline or null. */
export function recheckRun(d) {
  if (!Array.isArray(d.trials) || !d.kind || !d.kind.includes('clicks')) return null;
  const out = { volume: (d.operator && d.operator.volume) || '-', trials: d.trials.length,
    status: 'ok', applicable: 0, changed: 0, saved: null, now: null, notes: [] };
  const dist = (d.checks || []).find((c) => c.check === 'acoustic_onset_distribution');
  const savedMs = dist && Array.isArray(dist.round_trip_ms) ? dist.round_trip_ms : null;
  if (savedMs && savedMs.length) out.saved = { median: median(savedMs), p95: p95(savedMs) };
  const withMatched = d.trials.filter((t) => t.matched && t.matched.onset !== null
    && t.matched.onset !== undefined && t.levels);
  if (!withMatched.length) {
    out.status = 'not applicable';
    out.notes.push('no matched-filter onsets saved');
    return out;
  }
  const sr = (d.environment && d.environment.context && d.environment.context.sample_rate) || 48000;
  const suspect = d.trials.filter((t) => t.suspect).length;
  const damaged = d.trials.filter((t) => t.window_damaged).length;
  if (suspect) out.notes.push(`${suspect} suspect trial(s)`);
  if (damaged) out.notes.push(`${damaged} damaged window(s)`);
  const nowMs = [];
  for (const t of withMatched) {
    if (t.suspect || t.window_damaged) continue;
    out.applicable++;
    const idx = (v) => Math.round(v * sr);
    const pick = chooseOnset({ thresholdIndex: t.threshold_onset === null ? null : idx(t.threshold_onset),
      matchedIndex: idx(t.matched.onset), sampleRate: sr, peakMarginDb: t.levels.peak_margin_db });
    if (pick.disagree) { out.changed++; out.notes.push(`trial ${t.trial} would be set aside`); continue; }
    const now = pick.index / sr;
    if (Math.abs(now - t.onset) > 0.5 / sr) { out.changed++; out.notes.push(`trial ${t.trial} onset moves`); }
    nowMs.push((now - t.deadline) * 1000);
  }
  if (suspect || damaged || out.changed) {
    out.status = 're-analysis needed';
    return out;
  }
  out.now = { median: median(nowMs), p95: p95(nowMs) };
  return out;
}

function main(dir) {
  const ms = (v) => (v === null ? '-' : `${v.median.toFixed(2)} / ${v.p95.toFixed(2)}`);
  console.log('| file | volume (typed) | trials | status | trials re-checked | onsets changed | gross median / p95 saved ms | gross median / p95 now ms | notes |');
  console.log('|---|---|---|---|---|---|---|---|---|');
  for (const name of readdirSync(dir).filter((f) => f.endsWith('.json')).sort()) {
    const r = recheckRun(JSON.parse(readFileSync(join(dir, name), 'utf-8')));
    if (!r) continue;
    const na = r.status === 'not applicable';
    console.log(`| ${name} | ${r.volume} | ${r.trials} | ${r.status} | ${na ? '-' : r.applicable} | ${na ? '-' : r.changed} | ${ms(r.saved)} | ${ms(r.now)} | ${r.notes.join('; ') || '-'} |`);
  }
}

// Run as a command, also through a junction or symlink (R22-F04).
const isMain = () => {
  try {
    return !!process.argv[1]
      && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url));
  } catch { return false; }
};
if (isMain()) {
  main(process.argv[2] || 'validation/ipad_runs');
}
