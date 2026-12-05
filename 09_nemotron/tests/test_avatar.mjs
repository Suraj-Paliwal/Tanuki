// M4: the Tanuki's mouth binding for both models (src/experiment/avatar.js).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { AVATARS, BOY_MAP, CHANNELS, MorphBinding, MappedLipSync, FrameStats, avatarProfile, identityMap, displayRefusal }
  from '../src/experiment/avatar.js';
import * as AVATARS_MODULE from '../src/experiment/avatar.js';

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

test("Boy's mouth gap: faces edge-on while closed and facing the viewer when open are found", () => {
  const { uncoveredFaces } = AVATARS_MODULE;
  // Face 0: an ordinary skin triangle that only slides. Face 1: a lip-gap triangle that is
  // flat (edge-on) while closed and opens to face +z. Face 2: a skin face that turns away.
  const pos = new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0,
    0, 0, 0, 1, 0, 0, 0.5, 0, 0.2,
    0, 0, 0, 1, 0, 0, 0, 1, 0]);
  const delta = new Float32Array(27);
  for (const i of [0, 3, 6]) delta[i] = 0.1;          // face 0 slides right
  delta[16] = 1;                                       // face 1: its third vertex moves to y = 1, so it faces +z
  delta[25] = -1;                                      // face 2 collapses to zero area
  const sel = uncoveredFaces(pos, null, delta);
  assert.deepEqual([...sel], [0, 1, 0]);
  const idx = new Uint32Array([0, 1, 2, 3, 4, 5, 6, 7, 8]);
  assert.deepEqual([...uncoveredFaces(pos, idx, delta)], [0, 1, 0], 'indexed geometry gives the same');
  assert.deepEqual([...uncoveredFaces(pos, null, new Float32Array(27))], [0, 0, 0], 'a closed mouth uncovers nothing');
});

test("only Boy's model asks for a mouth interior, and every vowel that opens a mask shape darkens it", () => {
  assert.equal(AVATARS.existing.mouthInterior, undefined);
  const mi = AVATARS.boy.mouthInterior;
  for (const shape of Object.keys(mi.targets)) assert.ok(BOY_KEYS.includes(shape), shape);
  // Any channel that BOY_MAP routes into a masked shape must darken that shape's mask,
  // or the mouth opens on that vowel with its grey, hollow inside showing (R39-F01: い).
  for (const [channel, parts] of Object.entries(BOY_MAP)) {
    for (const [shape, w] of Object.entries(parts)) {
      if (w > 0 && mi.targets[shape]) assert.ok(mi.targets[shape].includes(channel), `${channel} opens ${shape}`);
    }
  }
  for (const v of ['A', 'I', 'U', 'E', 'O']) {
    assert.ok(Object.values(mi.targets).some((chans) => chans.includes(v)), `${v} darkens some mask`);
  }
});

test("Boy's teeth and tongue: each gap vertex gets its place across (u) and up (v) the opening", () => {
  const { mouthCoords } = AVATARS_MODULE;
  // Two gap faces sharing an edge, in one slice: lower lip at y = 0 dropping by 0.2 when
  // open, upper lip at y = 0.1 staying put; a third face is not in the gap.
  const pos = new Float32Array([-1, 0, 0, 1, 0, 0, -1, 0.1, 0, 1, 0.1, 0, 5, 5, 0]);
  const index = new Uint32Array([0, 1, 2, 1, 3, 2, 2, 3, 4]);
  const delta = new Float32Array(15);
  delta[1] = delta[4] = -0.2;
  const uv = mouthCoords(pos, index, new Set([0, 1]), delta, { slices: 1 });
  const at = (i) => [uv[2 * i], uv[2 * i + 1]].map((x) => +x.toFixed(3));
  assert.deepEqual(at(0), [-1, 0], 'lower left: the far side, the bottom');
  assert.deepEqual(at(1), [1, 0]);
  assert.deepEqual(at(2), [-1, 1], 'upper lip: the top');
  assert.deepEqual(at(3), [1, 1]);
  assert.deepEqual(at(4), [0, 0], 'a vertex outside the gap is left at zero');
  assert.deepEqual([...mouthCoords(pos, index, new Set(), delta)], new Array(10).fill(0), 'no gap, nothing placed');
});

test("Boy's teeth and tongue: colours set, the tongue moves only with vowels he has, rounded vowels cover the teeth", () => {
  const t = AVATARS.boy.mouthInterior.teeth;
  assert.ok(Number.isInteger(t.teeth) && Number.isInteger(t.tongue));
  for (const [c, w] of Object.entries(t.lift)) { assert.ok(CHANNELS.includes(c), c); assert.ok(w > 0 && w <= 1, c); }
  assert.ok(t.lift.I > (t.lift.A ?? 0) && t.lift.I > (t.lift.O ?? 0), 'い lifts the tongue more than あ or お');
  assert.deepEqual(t.round, ['O', 'U']);
});
