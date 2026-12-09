// The scoring page's pure helpers (experiment/score_core.js; M5-003 R48-F01, F03, F07).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clockAt, formFrom, hasEntries, buildSheet, onNameChange, replacing, ruleFourProblems, pageInterval, UNITS } from '../experiment/score_core.js';

test('a mark is the file start plus the position, to the millisecond, kept inside the file', () => {
  const f = { start: 72.6719375, duration: 2.0 };
  assert.equal(clockAt(f, 1.0), 73.672);
  assert.equal(clockAt(f, 0), 72.672, 'the very start rounds inward, never before the recording');
  assert.ok(clockAt(f, 0) >= f.start);
  assert.ok(clockAt(f, 2.0) <= f.start + f.duration, 'the very end rounds inward');
  assert.ok(clockAt(f, 5) <= f.start + f.duration);
  assert.equal(clockAt(f, -1), 72.672);
});

test('an empty form has no entries; any entry counts', () => {
  const empty = formFrom(null);
  assert.equal(empty.credited.length, UNITS);
  assert.equal(hasEntries(empty), false);
  for (const change of [(f) => { f.credited[2] = true; }, (f) => { f.evidence[0].push(91); }, (f) => { f.onset = 95; },
    (f) => { f.note = 'x'; }, (f) => { f.outcome = 'TIMEOUT'; }, (f) => { f.deviations.push('d'); }]) {
    const f = formFrom(null); change(f); assert.equal(hasEntries(f), true);
  }
});

test('a saved sheet loads back into the same form, and an adjudicator sheet carries the outcome', () => {
  const form = formFrom(null);
  form.credited[0] = true; form.evidence[0] = [90.6]; form.onset = 91.5; form.outcome = 'COMPLETE';
  const s = buildSheet(form, { scorer: 'A1', adjudicate: true, storyId: 'S01', timeBasis: 'audio_clock' });
  assert.equal(s.role, 'adjudicator');
  assert.equal(s.outcome, 'COMPLETE');
  assert.deepEqual(s.units[0], { unit: 1, credited: true, evidence: [90.6], wrong: [], unscorable: false, boundary_uncertain: false, unresolved: false });
  assert.deepEqual(formFrom(s), form);
  const plain = buildSheet(form, { scorer: 'S1', adjudicate: false, storyId: 'S01', timeBasis: 'audio_clock' });
  assert.equal(plain.outcome, undefined);
  assert.equal(plain.time_basis, 'audio_clock');
});

test('changing the name keeps unsaved entries and otherwise loads the saved sheet (R48-F01)', () => {
  const s1 = buildSheet(Object.assign(formFrom(null), { credited: [true, false, false, true, false, false, false] }),
    { scorer: 'S1', adjudicate: false, storyId: 'S01', timeBasis: 'audio_clock' });
  const sheets = { S1: s1 };
  const marked = formFrom(null); marked.credited[5] = true; marked.evidence[5] = [91.5];
  assert.deepEqual(onNameChange({ form: marked, savedState: null, sheets, name: 'S1', scorer: 'S1' }), { action: 'keep' });
  const loaded = formFrom(s1);
  assert.deepEqual(onNameChange({ form: loaded, savedState: JSON.stringify(loaded), sheets, name: 'S2', scorer: 'S2' }),
    { action: 'load', source: null }, 'saved entries do not block loading another name');
  assert.deepEqual(onNameChange({ form: formFrom(null), savedState: null, sheets, name: 'S1', scorer: 'S1' }), { action: 'load', source: 'S1' });
  assert.deepEqual(onNameChange({ form: formFrom(null), savedState: null, sheets, name: 'adjudicated', scorer: 'S1' }),
    { action: 'load', source: 'S1' }, 'an adjudicator starts from their own sheet');
});

test('saving over a saved sheet not opened here asks first and sends its version (R49-F01)', () => {
  const versions = { S1: 'abc' };
  assert.deepEqual(replacing({ name: 'S1', loadedFrom: null, versions }), { replaces: 'abc', ask: true });
  assert.deepEqual(replacing({ name: 'S1', loadedFrom: 'S1', versions }), { replaces: 'abc', ask: false });
  assert.deepEqual(replacing({ name: 'S2', loadedFrom: 'S1', versions }), { replaces: null, ask: false });
  assert.deepEqual(replacing({ name: 'adjudicated', loadedFrom: 'S1', versions }), { replaces: null, ask: false });
});

test('an adjudicator who started from a scorer sheet is asked before saving over it (R50-F01)', () => {
  // The page sets loadedFrom only for a sheet loaded under its own name; a start from S1
  // under "adjudicated" leaves it null, so saving back as S1 asks.
  assert.deepEqual(replacing({ name: 'S1', loadedFrom: null, versions: { S1: 'v' } }), { replaces: 'v', ask: true });
});

test('inherited object names are not taken for saved sheets', () => {
  assert.deepEqual(onNameChange({ form: formFrom(null), savedState: null, sheets: {}, name: 'constructor', scorer: 'constructor' }),
    { action: 'load', source: null });
  assert.deepEqual(replacing({ name: 'constructor', loadedFrom: null, versions: {} }), { replaces: null, ask: false });
});

test('the sheet carries wrong versions, unscorable units and unsure boundaries', () => {
  const form = formFrom({ units: [{ unit: 2, credited: true, evidence: [12], wrong: [10], boundary_uncertain: true },
    { unit: 3, credited: false, evidence: [], unscorable: true }] });
  assert.deepEqual(form.wrong[1], [10]);
  assert.equal(form.unscorable[2], true);
  assert.ok(hasEntries({ ...formFrom(null), wrong: [[], [5], [], [], [], [], []] }), 'a wrong mark alone is an entry');
  form.credited[2] = true;                     // unscorable wins: never credited
  const s = buildSheet(form, { scorer: 'A', adjudicate: false, storyId: 'S07', timeBasis: 'audio_clock' });
  assert.deepEqual(s.units[1], { unit: 2, credited: true, evidence: [12], wrong: [10], unscorable: false, boundary_uncertain: true, unresolved: false });
  assert.equal(s.units[2].credited, false);
  assert.equal(s.units[2].unscorable, true);
});

test('rule 4 problems are shown before saving (R55-F03)', () => {
  const f = formFrom(null);
  f.evidence[0] = [10]; f.wrong[0] = [12]; f.credited[0] = true;           // credited, last wrong
  f.evidence[1] = [12]; f.wrong[1] = [10]; f.credited[1] = false;          // corrected, not credited
  f.evidence[2] = [12]; f.wrong[2] = [10]; f.unresolved[2] = true;         // fine: unresolved earns 0
  f.unresolved[3] = true;                                                  // unresolved with nothing marked
  const p = ruleFourProblems(f);
  assert.equal(p.length, 3);
  assert.match(p[0], /unit 1: credited/);
  assert.match(p[1], /unit 2: corrected/);
  assert.match(p[2], /unit 4: unresolved/);
  f.credited[2] = true;
  assert.equal(buildSheet(f, { scorer: 'A', adjudicate: false, storyId: 'S', timeBasis: 'audio_clock' }).units[2].credited, false,
    'an unresolved unit is never saved as credited');
});

test('rule 4 on the page looks inside the scored interval only, as the analysis does (R56-F02)', () => {
  const iv = pageInterval({ recall_zero: 100, cap_at: 280, terminal: 'COMPLETION_CANDIDATE', terminal_at: 160 }, 150);
  assert.deepEqual(iv, { start: 100, end: 150 }, 'a completion mark is not the end; the annotated onset is');
  assert.equal(pageInterval({ recall_zero: 100, cap_at: 280, terminal: 'ABORTED', terminal_at: 130 }, null).end, 130);
  const f = formFrom(null);
  f.evidence[0] = [120]; f.wrong[0] = [155]; f.credited[0] = true;        // wrong after the onset: not counted
  f.evidence[1] = [120]; f.wrong[1] = [155]; f.unresolved[1] = true;      // unresolved, one version outside
  f.evidence[2] = [120]; f.wrong[2] = [120]; f.credited[2] = false;       // same ms: wrong sorts first, as in Python
  const p = ruleFourProblems(f, iv);
  assert.deepEqual(p.map((x) => x.slice(0, 6)), ['unit 2', 'unit 3']);
});

// --- question-based stories (question-v1) ---------------------------------------------------

import { pageWindows } from '../experiment/score_core.js';

test('question story: answer windows end at the earlier of the live end and the spoken onset', () => {
  const view = { answers: [{ index: 1, start: 10, end: 30 }, { index: 2, start: 40, end: 70 }, { index: 3, start: null, end: null }] };
  const form = formFrom(null);
  assert.deepEqual(pageWindows(view, form).map((w) => [w.start, w.end]), [[10, 30], [40, 70]], 'not reached: no window');
  form.answerOnsets['2'] = 50;
  assert.deepEqual(pageWindows(view, form).map((w) => [w.start, w.end]), [[10, 30], [40, 50]]);
  assert.equal(pageWindows({ markers: { recall_zero: 5, cap_at: 9 } }, form).length, 1, 'free recall: one window');
});

test('question story: per-answer onsets round-trip through the sheet and count as entries', () => {
  const form = formFrom(null);
  assert.equal(hasEntries(form), false);
  form.answerOnsets['1'] = 22.5;
  assert.equal(hasEntries(form), true);
  const sheet = buildSheet(form, { scorer: 'S1', adjudicate: false, storyId: 'S01', timeBasis: 'audio_clock' });
  assert.deepEqual(sheet.answer_completion_onsets, { 1: 22.5 });
  assert.deepEqual(formFrom(sheet).answerOnsets, { 1: 22.5 });
  assert.equal('answer_completion_onsets' in buildSheet(formFrom(null), { scorer: 'S1' }), false, 'free recall sheets unchanged');
});

test('question story: rule 4 looks at versions inside any answer, not between them', () => {
  const form = formFrom(null);
  form.credited[0] = true;
  form.evidence[0] = [12];
  form.wrong[0] = [35];                                   // between Q1 and Q2: not inside an answer
  const wins = [{ start: 10, end: 30 }, { start: 40, end: 70 }];
  assert.deepEqual(ruleFourProblems(form, wins), []);
  form.wrong[0] = [45];                                   // inside Q2, after the correct version
  assert.equal(ruleFourProblems(form, wins).length, 1);
});
