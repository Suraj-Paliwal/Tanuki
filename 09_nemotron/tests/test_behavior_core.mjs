import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formFrom, hasEntries, detectedIn, addInterval, setCompletion, buildSheet } from '../experiment/behavior_core.js';
import { formFrom as scoreForm, buildSheet as scoreSheet, partProblems } from '../experiment/score_core.js';

test('an untouched form has no entries; only touched answers are saved', () => {
  const f = formFrom(null, [1, 2]);
  assert.equal(hasEntries(f), false);
  f.answers[1].speech = addInterval([], [5, 6]);
  const s = buildSheet(f, { reviewer: 'S1', adjudicate: false, storyId: 'S01' });
  assert.deepEqual(s.answers.map((a) => a.question), [2]);
  assert.deepEqual(formFrom(s, [1, 2]), f, 'a saved sheet opens as it was');
});

test('intervals join when they touch; detections are clipped to the answer', () => {
  assert.deepEqual(addInterval([[1, 2], [5, 6]], [1.5, 3]), [[1, 3], [5, 6]]);
  assert.deepEqual(detectedIn([[8, 11], [12, 13], [19, null], [30, 31]], { start: 10, end: 20 }), [[10, 11], [12, 13], [19, 20]]);
});

test('compound details are kept in the score sheet and checked before saving', () => {
  const f = scoreForm(null);
  f.parts[0] = [[18], []];
  assert.equal(partProblems(f).length, 1);
  f.parts[0][1].push(43); f.partsReviewed = true;
  assert.deepEqual(partProblems(f), []);
  const s = scoreSheet(f, { scorer: 'S1', adjudicate: false, storyId: 'S01', timeBasis: 'audio_clock' });
  assert.deepEqual([s.units[0].parts, s.units[1].parts, s.parts_reviewed], [[[18], [43]], undefined, true]);
  assert.deepEqual(scoreForm(s), f);
});

test('the closing phrase follows its start, and goes with it (R70-F04)', () => {
  const a = { completion_onset: 60, closing: [60, 61] };
  setCompletion(a, 60.5); assert.deepEqual(a, { completion_onset: 60.5, closing: [60.5, 61] });
  setCompletion(a, null); assert.deepEqual(a, { completion_onset: null, closing: null });
});
