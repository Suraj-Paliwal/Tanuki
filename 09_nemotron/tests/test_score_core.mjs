// The scoring page's pure helpers (experiment/score_core.js; M5-003 R48-F01, F03, F07).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clockAt, formFrom, hasEntries, buildSheet, onNameChange, replacing, UNITS } from '../experiment/score_core.js';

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
  assert.deepEqual(s.units[0], { unit: 1, credited: true, evidence: [90.6] });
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
