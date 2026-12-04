// M4: the Tanuki's mouth binding for both models (src/experiment/avatar.js).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { AVATARS, BOY_MAP, CHANNELS, MorphBinding, MappedLipSync, FrameStats, avatarProfile, identityMap, displayRefusal }
  from '../src/experiment/avatar.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const BOY_KEYS = ['A,E,I', 'CDGKNSTXYZ', 'L', 'FV', 'O', 'U', 'R', 'SH,J', 'BMP', 'H'];
const EXISTING_KEYS = ['A', 'I', 'U', 'E', 'O', 'Blink', 'BlinkL', 'BlinkR'];

/** A stand-in for a three.js object tree: meshes carrying morph targets. */
function mesh(names) {
  return { morphTargetDictionary: Object.fromEntries(names.map((n, i) => [n, i])),
    morphTargetInfluences: names.map(() => 0) };
}
function tree(...meshes) {
  return { children: meshes, traverse(fn) { fn(this); for (const m of meshes) fn(m); } };
}
const val = (m, name) => m.morphTargetInfluences[m.morphTargetDictionary[name]];

test('the existing model binds every channel one to one, on all three of its meshes', () => {
  const face = mesh(EXISTING_KEYS), cavity = mesh(EXISTING_KEYS), tongue = mesh(EXISTING_KEYS);
  const b = new MorphBinding(tree(face, cavity, tongue), identityMap());
  assert.deepEqual(b.missing(), []);
  b.apply({ O: 0.7, Blink: 1 });
  for (const m of [face, cavity, tongue]) {
    assert.equal(val(m, 'O'), 0.7);
    assert.equal(val(m, 'Blink'), 1);
    assert.equal(val(m, 'A'), 0);
  }
});

test("Boy's model: あ, い, う and お reach his shapes, え mixes two, and it has no blink", () => {
  const face = mesh(BOY_KEYS);
  const b = new MorphBinding(tree(face), BOY_MAP);
  assert.deepEqual(b.missing(), ['Blink', 'BlinkL', 'BlinkR']);
  b.apply({ A: 1 });
  assert.equal(val(face, 'A,E,I'), 1);
  b.apply({ I: 1 });
  assert.equal(val(face, 'A,E,I'), 0, 'a released channel returns to zero');
  assert.equal(val(face, 'CDGKNSTXYZ'), 1);
  b.apply({ E: 1 });
  assert.equal(val(face, 'A,E,I'), 0.55);
  assert.equal(val(face, 'CDGKNSTXYZ'), 0.45);
  b.apply({ U: 0.5, O: 0.5 });
  assert.equal(val(face, 'U'), 0.5);
  assert.equal(val(face, 'O'), 0.5);
  for (const k of ['L', 'FV', 'R', 'SH,J', 'BMP', 'H']) assert.equal(val(face, k), 0, `${k} is not driven`);
});

test('two channels on one shape key add up and are clamped to 1', () => {
  const face = mesh(BOY_KEYS);
  const b = new MorphBinding(tree(face), BOY_MAP);
  b.apply({ A: 0.5, E: 0.5 });
  assert.equal(val(face, 'A,E,I'), 0.5 + 0.5 * 0.55);
  b.apply({ A: 1, E: 1 });
  assert.equal(val(face, 'A,E,I'), 1);
});

test('the mouth follows a track on the given clock and rests after Stop', () => {
  const face = mesh(BOY_KEYS);
  const lips = new MappedLipSync(tree(face), BOY_MAP, { useBands: false, lead: 0 });
  assert.equal(lips.idleBlink, false, 'no blink shape, no blink');
  let t = 0;
  const track = { duration: 1, tracks: { A: [[0, 0], [0.1, 1], [0.9, 1], [1, 0]], I: [[0, 0]], U: [[0, 0]], E: [[0, 0]], O: [[0, 0]] } };
  lips.playTrack(track, () => t);
  t = 0.5;
  for (let i = 0; i < 30; i++) lips.update(1 / 30);
  assert.ok(val(face, 'A,E,I') > 0.95, `open at 0.5 s: ${val(face, 'A,E,I')}`);
  lips.stop();
  for (let i = 0; i < 30; i++) lips.update(1 / 30);
  assert.ok(val(face, 'A,E,I') < 0.01, 'closed after stop');
});

test('the existing model still blinks through the mapped driver', () => {
  const face = mesh(EXISTING_KEYS);
  const lips = new MappedLipSync(tree(face), identityMap(), { useBands: false });
  assert.equal(lips.idleBlink, true);
  let maxBlink = 0;
  for (let i = 0; i < 60 * 8; i++) { lips.update(1 / 60); maxBlink = Math.max(maxBlink, val(face, 'Blink')); }
  assert.ok(maxBlink > 0.9, 'blinked within 8 s');
});

test('avatar ids: both models are known, an unknown one is refused', () => {
  assert.equal(avatarProfile().id, 'existing');
  assert.equal(avatarProfile('boy').morphMap, BOY_MAP);
  assert.throws(() => avatarProfile('fox'), /unknown avatar/);
  assert.deepEqual(Object.keys(AVATARS), ['existing', 'boy']);
});

// The exported files are not in Git (model/ is ignored); check them when present.
for (const [id, keys] of [['existing', EXISTING_KEYS], ['boy', BOY_KEYS]]) {
  const file = join(ROOT, AVATARS[id].url.replace('./', ''));
  test(`the ${id} model file has the shape keys its map expects`, { skip: !existsSync(file) && 'model not exported here' }, () => {
    const g = JSON.parse(readFileSync(file, 'utf8'));
    const names = g.meshes.flatMap((m) => m.extras?.targetNames ?? []);
    for (const k of keys) assert.ok(names.includes(k), `${k} in ${file}`);
    const used = new Set(Object.values(AVATARS[id].morphMap).flatMap((s) => Object.keys(s)));
    const mouth = [...used].filter((k) => !k.startsWith('Blink'));
    for (const k of mouth) assert.ok(names.includes(k), `mapped shape ${k} exists`);
  });
}

test('frame statistics: intervals, long frames and draw time', () => {
  const s = new FrameStats();
  for (const [t, w] of [[0, 2], [33, 3], [83, 2], [183, 9], [216, 2]]) s.frame(t, w);
  const r = s.summary();
  assert.equal(r.frames, 5);
  assert.equal(r.interval_max_ms, 100);
  assert.equal(r.long_intervals, 1, 'a 50 ms interval (one missed refresh) is not long; 100 ms is');
  assert.equal(r.submit_max_ms, 9);
  s.reset();
  assert.equal(s.summary().frames, 0);
});

test('a trial needs the Tanuki loaded, drawn, and never lost since load (R34-F01, R35-F01)', () => {
  assert.match(displayRefusal(null), /not loaded/);
  assert.equal(displayRefusal({ lost: false, losses: 0 }), null);
  assert.match(displayRefusal({ lost: true, losses: 1 }), /not being displayed; reload/);
  assert.match(displayRefusal({ lost: false, losses: 1 }), /reload/, 'a restored context still needs a reload');
});

test('CHANNELS are the driver\'s channels', () => {
  assert.deepEqual(CHANNELS, EXISTING_KEYS);
});
