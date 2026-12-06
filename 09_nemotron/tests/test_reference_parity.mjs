// The reference-cut parity fixture must be what the live trial controller produces now
// (tools/make_reference_parity.mjs); tests/test_analyse_reference.py checks the Python side.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { cases, FIXTURE } from '../tools/make_reference_parity.mjs';

test('the reference-cut fixture matches the trial controller', () => {
  const fixture = JSON.parse(readFileSync(FIXTURE, 'utf8')).cases;
  assert.deepEqual(fixture, cases(), 'stale: run node tools/make_reference_parity.mjs');
  assert.ok(fixture.length >= 150);
  assert.ok(fixture.some((c) => c.committed_deadline === null), 'includes cases with no commitment');
  for (const th of [0.5, 1.0, 2.0]) assert.ok(fixture.some((c) => c.threshold_s === th && c.committed_deadline !== null), `${th} s`);
  // Coverage the parity needs (R47-F03): the usual arming path, the other origin, and recalls
  // ended early by a completion mark or a stop, some of them before any pause qualified.
  assert.ok(fixture.filter((c) => c.events[0].confirmed_time > c.recall_zero).length >= 30, 'speech starting after recall zero');
  assert.ok(fixture.filter((c) => c.events[0].confirmed_time <= c.recall_zero).length >= 10, 'speech already under way');
  assert.ok(fixture.filter((c) => c.origin === 'last_strong').length >= 20, 'last_strong origin');
  for (const k of ['completion_mark', 'stop']) {
    assert.ok(fixture.some((c) => c.end_kind === k && c.committed_deadline === null), `${k} before any qualifying pause`);
    assert.ok(fixture.some((c) => c.end_kind === k && c.committed_deadline !== null), `${k} after a cut`);
  }
});
