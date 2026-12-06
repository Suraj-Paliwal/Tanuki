// Boy's mouth inside (experiment/avatar_view.js markMouthInterior + addMouthInside), on a
// small synthetic head: a lip strip that is edge-on while closed and opens under 'A,E,I'.
// Geometry and state only; whether the teeth stay inside the lips on screen is checked
// headless by tools/check_mouth_inside.mjs (R43-F01, R43-F04).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const VENDOR = pathToFileURL(join(ROOT, 'vendor', 'three')).href + '/';
// The page maps 'three' with an import map; Node gets the same files.
registerHooks({
  resolve(spec, ctx, next) {
    if (spec === 'three') return next(VENDOR + 'three.module.js', ctx);
    if (spec.startsWith('three/addons/')) return next(VENDOR + 'addons/' + spec.slice('three/addons/'.length), ctx);
    return next(spec, ctx);
  },
});
const THREE = await import('three');
const { markMouthInterior } = await import('../experiment/avatar_view.js');
const { MorphBinding, BOY_MAP, AVATARS } = await import('../src/experiment/avatar.js');

const N = 10;                     // segments across the mouth
const DROP = 0.3;                 // how far the lower lip and chin drop under 'A,E,I'

/** Rows of vertices across x in [-1, 1]: skin above, the lip strip (upper edge at z 0,
 *  lower edge rolled in at z -0.05, both at y 0), skin below. 'A,E,I' drops the lower edge
 *  and the skin below it. */
function head() {
  const rows = [[0.5, 0, 1], [0, 0, 1], [0, -0.05, 0], [-0.5, 0, 0]];   // [y, z, upper?]
  const pos = [], delta = [];
  for (const [y, z, upper] of rows) for (let i = 0; i <= N; i++) {
    pos.push(-1 + (2 * i) / N, y, z);
    delta.push(0, upper ? 0 : -DROP, 0);
  }
  const at = (r, i) => r * (N + 1) + i;
  const index = [];
  for (let r = 0; r < rows.length - 1; r++) for (let i = 0; i < N; i++) {
    index.push(at(r, i), at(r + 1, i), at(r, i + 1), at(r, i + 1), at(r + 1, i), at(r + 1, i + 1));
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(index);
  g.morphAttributes.position = [new THREE.Float32BufferAttribute(delta, 3)];
  g.morphTargetsRelative = true;
  const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial());
  mesh.morphTargetDictionary = { 'A,E,I': 0 };
  mesh.morphTargetInfluences = [0];
  const model = new THREE.Group();
  model.add(mesh);
  return { model, mesh };
}

const PROFILE = { targets: { 'A,E,I': ['A', 'I'] }, color: 0x2a1012, inside: AVATARS.boy.mouthInterior.inside };

test('the lip strip is found, and the inside is built behind it', () => {
  const { model, mesh } = head();
  const it = markMouthInterior(model, PROFILE);
  assert.equal(it.faces, 2 * N, 'the strip faces, not the sliding skin');
  assert.ok(it.inside, 'teeth, gums and tongue are built');
  assert.equal(it.inside.stencil.parent, mesh);
  assert.equal(it.inside.stencil.geometry.index.count / 3, 2 * N);
  assert.equal(it.inside.stencil.morphTargetInfluences, mesh.morphTargetInfluences, 'moves with the head');
});

test('the gap marks the stencil only where it is in view; the inside draws only there (R43-F01)', () => {
  const { model } = head();
  const { inside } = markMouthInterior(model, PROFILE);
  const st = inside.stencil.material;
  assert.equal(st.depthTest, true, 'a gap face hidden behind the lip must not mark the stencil');
  assert.equal(st.colorWrite, false);
  assert.equal(st.stencilZPass, THREE.ReplaceStencilOp);
  const meshes = [];
  for (const o of [inside.cavity, inside.upper, inside.lower]) o.traverse((m) => { if (m.isMesh) meshes.push(m); });
  assert.equal(meshes.length, 2, "back wall and tongue (Boy's profile has no teeth)");
  for (const m of meshes) {
    assert.equal(m.material.stencilFunc, THREE.EqualStencilFunc, 'only inside the marked gap');
    assert.ok(m.renderOrder > inside.stencil.renderOrder, 'after the gap is marked');
  }
});

test('a MorphBinding made after the inside drives each shape once (R43-F02)', () => {
  const { model, mesh } = head();
  markMouthInterior(model, PROFILE);
  const b = new MorphBinding(model, BOY_MAP);
  b.apply({ A: 0.4 });
  assert.ok(Math.abs(mesh.morphTargetInfluences[0] - 0.4) < 1e-6, `got ${mesh.morphTargetInfluences[0]}`);
});

test('closed: nothing shows; open: the jaw parts follow the lower lip and the tongue rises for い', () => {
  const { model, mesh } = head();
  const it = markMouthInterior(model, PROFILE);
  const { inside } = it;
  const show = () => [inside.stencil, inside.cavity, inside.upper, inside.lower].map((o) => o.visible);
  const set = (ch) => { mesh.morphTargetInfluences[0] = Math.max(ch.A ?? 0, ch.I ?? 0); it.update({ A: 0, I: 0, U: 0, E: 0, O: 0, ...ch }); };
  set({});
  assert.deepEqual(show(), [false, false, false, false], 'a closed mouth shows no teeth');
  set({ A: 0.02 });
  assert.deepEqual(show(), [false, false, false, false], 'nor does a barely open one');
  set({ A: 0.5 });
  assert.deepEqual(show(), [true, true, true, true]);
  assert.ok(Math.abs(inside.lower.position.y - -DROP * 0.5) < 1e-6, 'lower jaw follows the lower lip');
  assert.equal(inside.upper.position.y, 0, 'upper teeth stay with the upper lip');
  const restY = inside.tongue.position.y;
  set({ I: 0.5 });
  assert.ok(inside.tongue.position.y > restY, 'the tongue rises for い');
  set({ A: 0.5 });
  assert.equal(inside.tongue.position.y, restY, 'and lies low for あ');
});

test('a model with no shape keys gets no inside', () => {
  const g = new THREE.BoxGeometry();
  const model = new THREE.Group();
  model.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial()));
  const it = markMouthInterior(model, PROFILE);
  assert.equal(it.faces, 0);
  assert.equal(it.inside, null);
});

test('teeth and gums are drawn only when given colours', () => {
  const { model } = head();
  const withTeeth = { ...PROFILE, inside: { ...PROFILE.inside, teeth: 0xd3c9b5, gum: 0x8f3a42 } };
  const { inside } = markMouthInterior(model, withTeeth);
  const meshes = [];
  for (const o of [inside.cavity, inside.upper, inside.lower]) o.traverse((m) => { if (m.isMesh) meshes.push(m); });
  assert.equal(meshes.length, 6, 'back wall, two rows of teeth, two gums, tongue');
  for (const m of meshes) assert.equal(m.material.stencilFunc, THREE.EqualStencilFunc);
});
