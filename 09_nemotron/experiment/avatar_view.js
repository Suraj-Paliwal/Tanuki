// The Tanuki on the participant iPad (M4; goal.md section 9).
//
// One WebGL view of the session's model (src/experiment/avatar.js), with the
// 08_avisspeech mouth driver and body motion. The mouth follows each clip's
// lip-sync track on the page's AudioContext clock: the page passes a getTime()
// that returns seconds into the clip as heard (current time minus the clip's
// scheduled start and the reported output latency), so mouth and sound share
// one clock. A clip without a track leaves the mouth at rest.
//
// The view looks and moves the same in every condition. It shows no text.
//
// Cost on the iPad matters: the page also runs the speech detector and the
// pause timer. Rendering is capped (frame rate and pixel ratio), stops while
// the page is hidden, and keeps frame-time statistics that the page stores
// with each attempt, so an iPad run shows whether drawing competed with the
// detector (whose lag is recorded alongside).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { MappedLipSync, avatarProfile, FrameStats, uncoveredFaces } from '../src/experiment/avatar.js';
import { BodyMotion } from '../src/body.js';
import { applyTextureQuality } from '../src/quality.js';

/** Frames the head and chest: the upper part of the model's bounding box. */
function frame(camera, box, aspect) {
  const size = box.getSize(new THREE.Vector3());
  const top = box.max.y;
  const viewH = size.y * 0.58;                       // hat to chest
  const centreY = top - viewH * 0.5 + size.y * 0.015;
  const fov = THREE.MathUtils.degToRad(camera.fov);
  const fitH = (viewH / 2) / Math.tan(fov / 2);
  const fitW = ((size.x * 1.02) / 2) / (Math.tan(fov / 2) * aspect);
  // Fitted at the model's centre plane; the face sits a little in front of it.
  camera.position.set(0, centreY, Math.max(fitH, fitW));
  camera.lookAt(0, centreY, 0);
  camera.aspect = aspect;
  camera.updateProjectionMatrix();
}

/**
 * A model with no mouth interior (Boy's Tanuki is one head shell) opens its mouth
 * by pulling lip skin apart, so the gap shows grey, stretched texture and looks
 * hollow. The gap's faces are the ones that sit edge-on to the viewer while the
 * mouth is closed and turn to face it when the mouth opens: their front-view area
 * (x-y plane, model space; the model faces +z) grows well beyond its closed size
 * under an opening shape (src/experiment/avatar.js uncoveredFaces). Each listed
 * shape (up to three) gives one mask, darkened by how far its channels are open now
 * (the returned uniform, set each frame), so a closed mouth is unchanged.
 *
 * targets: { shapeKey: [lip-sync channels that open it] }, e.g. { 'A,E,I': ['A', 'E'] }.
 * inside (optional): 3D teeth, gums and tongue seen through the gap (addMouthInside).
 * Returns { faces, open (vec3 uniform), inside, update(current channels) }.
 */
export function markMouthInterior(model, { targets, color, growth = 3, fullAt = 0.4, inside = null }) {
  const shapes = Object.entries(targets).slice(0, 3);
  let marked = 0, built = null;
  const open = { value: new THREE.Vector3() };
  // Meshes collected first: the inside added below is attached to the head and must not
  // itself be treated as a head.
  const meshes = [];
  model.traverse((m) => { meshes.push(m); });
  meshes.forEach((m) => {
    const g = m.isMesh && m.geometry;
    const morphs = g?.morphAttributes?.position;
    if (!g || !morphs || !m.morphTargetDictionary) return;
    const pos = g.attributes.position.array;
    const idx = g.index ? g.index.array : null;
    const vert = (f, k) => (idx ? idx[3 * f + k] : 3 * f + k);
    const mask = new Float32Array(pos.length);          // vec3 per vertex: one channel per shape
    const picked = new Set();
    shapes.forEach(([name], ch) => {
      const i = m.morphTargetDictionary[name];
      if (i === undefined) return;
      const sel = uncoveredFaces(pos, idx, morphs[i].array, { growth });   // relative offsets (glTF)
      for (let f = 0; f < sel.length; f++) {
        if (!sel[f]) continue;
        picked.add(f);
        for (let k = 0; k < 3; k++) mask[3 * vert(f, k) + ch] = 1;
      }
    });
    marked += picked.size;
    g.setAttribute('mouthMask', new THREE.BufferAttribute(mask, 3));
    if (inside && picked.size && !built) {
      // The teeth show through the gap, and also through thin slivers of skin that span it
      // when open (two corners on the gap, long and nearly flat in the front view): Boy's
      // model has one, which otherwise cuts a line through the teeth.
      const D = morphs[m.morphTargetDictionary[shapes[0][0]]].array;
      const through = new Set(picked);
      const faces = idx ? idx.length / 3 : pos.length / 9;
      const P = (v, k) => pos[3 * v + k] + D[3 * v + k];
      for (let f = 0; f < faces; f++) {
        if (picked.has(f)) continue;
        const t = [vert(f, 0), vert(f, 1), vert(f, 2)];
        if (t.filter((v) => mask[3 * v]).length !== 2) continue;
        const xs = t.map((v) => P(v, 0)), ys = t.map((v) => P(v, 1));
        const ext = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
        const area = Math.abs(0.5 * ((xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0])));
        if (ext > 0 && area < 0.1 * ext * ext) through.add(f);
      }
      built = addMouthInside(m, through, shapes[0][0], inside);
    }
    const tint = new THREE.Color(color);
    const mats = Array.isArray(m.material) ? m.material : [m.material];
    for (const mat of mats) {
      mat.onBeforeCompile = (sh) => {
        sh.uniforms.mouthTint = { value: tint };
        sh.uniforms.mouthOpen = open;
        sh.vertexShader = sh.vertexShader
          .replace('#include <common>', `#include <common>
attribute vec3 mouthMask;
varying vec3 vMouthMask;`)
          .replace('#include <begin_vertex>', `#include <begin_vertex>
vMouthMask = mouthMask;`);
        sh.fragmentShader = sh.fragmentShader
          .replace('#include <common>', `#include <common>
uniform vec3 mouthTint;
uniform vec3 mouthOpen;
varying vec3 vMouthMask;`)
          .replace('#include <map_fragment>', `#include <map_fragment>
float mouthDark = clamp(dot(smoothstep(vec3(0.6), vec3(1.0), vMouthMask), mouthOpen), 0.0, 1.0);
diffuseColor.rgb = mix(diffuseColor.rgb, mouthTint, mouthDark);`)
          .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
roughnessFactor = mix(roughnessFactor, 1.0, mouthDark);`)
          // The gap's faces are stretched lip skin with creased normals; light the dark
          // mouth as if it faced the viewer, so it does not show streaks.
          .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
normal = normalize(mix(normal, vec3(0.0, 0.0, 1.0), mouthDark));`);
      };
      mat.customProgramCacheKey = () => 'tanuki-mouth-mask';
      mat.needsUpdate = true;
    }
  });
  const update = (current) => {
    const v = shapes.map(([, chans]) => Math.min(1, Math.max(0, ...chans.map((c) => current[c] ?? 0)) / fullAt));
    open.value.set(v[0] ?? 0, v[1] ?? 0, v[2] ?? 0);
    built?.update(current, v[0] ?? 0);
  };
  return { faces: marked, open, inside: built, update };
}

/** A tooth: a superellipsoid (a box with well-rounded edges), w x h x d, centred. */
function toothGeometry(w, h, d, edge = 0.45) {
  const g = new THREE.SphereGeometry(1, 14, 10);
  const p = g.attributes.position;
  const f = (x) => Math.sign(x) * Math.abs(x) ** edge;
  for (let i = 0; i < p.count; i++) p.setXYZ(i, (f(p.getX(i)) * w) / 2, (f(p.getY(i)) * h) / 2, (f(p.getZ(i)) * d) / 2);
  g.computeVertexNormals();
  return g;
}

/** One row of teeth along an arch in x-z: biggest at the front, smaller and further back
 * towards the corners. y0 is the row's biting edge; up = +1 for the upper row. */
function toothRow({ cx, front, halfWidth, depth, y0, up, sizes, shade = 0.5 }) {
  const parts = [];
  let x = 0;                                             // distance along the arch from the middle
  const ordered = [];
  for (const [w, h] of sizes) {
    for (const side of [-1, 1]) {
      const u = (x + w / 2) / halfWidth;                 // 0 at the middle, 1 at the corner
      const geo = toothGeometry(w * 0.94, h, w * 0.7);
      // Less light reaches the teeth towards the corners of the mouth: darker there.
      const k = 1 - shade * Math.min(1, u) ** 1.5;
      geo.setAttribute('color', new THREE.Float32BufferAttribute(new Array(geo.attributes.position.count * 3).fill(k), 3));
      const px = cx + side * (x + w / 2);
      const pz = front - depth * u * u;
      geo.rotateY(-side * Math.atan(2 * depth * u / halfWidth));   // follow the arch
      geo.translate(px, y0 + (up * h) / 2, pz);
      ordered.push([u, geo]);
    }
    x += w;
  }
  // Drawn without depth testing: corner teeth first, so the front teeth overlap them.
  ordered.sort((p, q) => q[0] - p[0]);
  for (const [, geo] of ordered) parts.push(geo);
  return mergeGeometries(parts);
}

/**
 * Teeth, gums and a tongue behind the mouth gap of a head-shell model (Boy's Tanuki),
 * drawn only where the gap is: the gap's faces, as a small copy of the head's geometry
 * that shares its shape-key weights, mark the stencil buffer, and the inside is drawn
 * only there. The gap mesh is depth-tested, so only the part of the gap in view counts:
 * the lips frame the teeth at partial openings too (R43-F01; tools/check_mouth_inside.mjs
 * checks 54 poses), and a closed mouth shows nothing. The upper teeth follow the middle of the upper lip and the
 * lower teeth and tongue the middle of the lower lip (the jaw), as the shape keys
 * move them; the tongue also rises for the channels in `lift`.
 *
 * head: the head mesh; faces: the gap's face indices; shape: the opening shape the gap
 * was found with; opts: { teeth, gum (both null for no teeth), tongue, back colours,
 * lift: { channel: weight } }.
 */
export function addMouthInside(head, faces, shape, opts) {
  const g = head.geometry;
  const pos = g.attributes.position.array;
  const idx = g.index ? g.index.array : null;
  const morphs = g.morphAttributes.position;
  const vert = (f, k) => (idx ? idx[3 * f + k] : 3 * f + k);

  // The gap as its own small mesh, sharing the head's shape-key weights.
  const remap = new Map(), order = [];
  const tri = [];
  for (const f of faces) for (let k = 0; k < 3; k++) {
    const v = vert(f, k);
    if (!remap.has(v)) { remap.set(v, order.length); order.push(v); }
    tri.push(remap.get(v));
  }
  const gap = new THREE.BufferGeometry();
  const take = (arr) => { const out = new Float32Array(order.length * 3); order.forEach((v, i) => out.set(arr.subarray(3 * v, 3 * v + 3), 3 * i)); return out; };
  gap.setAttribute('position', new THREE.BufferAttribute(take(pos), 3));
  gap.setIndex(tri);
  gap.morphAttributes.position = morphs.map((m) => new THREE.BufferAttribute(take(m.array), 3));
  gap.morphTargetsRelative = g.morphTargetsRelative;
  // Depth-tested, so only the part of the gap that is actually in view marks the stencil:
  // while the mouth is partly open, much of the gap is still tucked behind the upper lip,
  // and the teeth must not be drawn over the lip there (R43-F01). Pulled slightly towards
  // the viewer, so it wins depth ties with the head's own copy of these faces.
  const stencil = new THREE.Mesh(gap, new THREE.MeshBasicMaterial({
    colorWrite: false, depthWrite: false, side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4,
    stencilWrite: true, stencilRef: 1, stencilFunc: THREE.AlwaysStencilFunc, stencilZPass: THREE.ReplaceStencilOp }));
  // The same weights array, so it moves with the head. No name dictionary: a MorphBinding
  // made later must not find these helpers and drive the shapes twice more (R43-F02).
  stencil.morphTargetInfluences = head.morphTargetInfluences;
  stencil.morphTargetDictionary = undefined;
  stencil.renderOrder = 1;
  stencil.frustumCulled = false;
  head.add(stencil);

  // Where the mouth is: the gap's closed x extent; the middle of the lips under the shape.
  const D = morphs[head.morphTargetDictionary[shape]].array;
  let x0 = Infinity, x1 = -Infinity, zMax = -Infinity;
  for (const v of order) { x0 = Math.min(x0, pos[3 * v]); x1 = Math.max(x1, pos[3 * v]); }
  const cx = (x0 + x1) / 2, hw = (x1 - x0) / 2;
  let lo = null, hi = null;
  for (const v of order) {
    zMax = Math.max(zMax, pos[3 * v + 2] + Math.max(0, D[3 * v + 2]));
    if (Math.abs(pos[3 * v] - cx) > 0.15 * hw) continue;
    const y = pos[3 * v + 1] + D[3 * v + 1];
    if (lo === null || y < pos[3 * lo + 1] + D[3 * lo + 1]) lo = v;
    if (hi === null || y > pos[3 * hi + 1] + D[3 * hi + 1]) hi = v;
  }
  const yLo = pos[3 * lo + 1], yHi = pos[3 * hi + 1];
  const S = hw / 0.13;                                    // sizes below are for Boy's mouth (half-width 0.13)

  // The inside ignores the head's depth (the gap's own faces lie at many depths, and would
  // cut into the tongue); the stencil keeps it inside the gap, and draw order alone puts
  // it back to front: tongue, lower gum and teeth, upper gum and teeth.
  const inStencil = (mat) => Object.assign(mat, {
    depthTest: false, depthWrite: false, stencilWrite: true, stencilRef: 1, stencilFunc: THREE.EqualStencilFunc,
    stencilFail: THREE.KeepStencilOp, stencilZFail: THREE.KeepStencilOp, stencilZPass: THREE.KeepStencilOp });
  // Inside a mouth the light is dimmer and softer than on the face: low reflections.
  // Teeth and gums are optional (opts.teeth null): the researcher kept only the tongue after
  // the iPad look on 2026-12-06 (validation/mouth_live.md).
  const withTeeth = opts.teeth !== null && opts.teeth !== undefined;
  const toothMat = withTeeth ? inStencil(new THREE.MeshStandardMaterial({ color: opts.teeth, vertexColors: true, roughness: 0.5, metalness: 0, envMapIntensity: 0.3 })) : null;
  const gumMat = withTeeth ? inStencil(new THREE.MeshStandardMaterial({ color: opts.gum, vertexColors: true, roughness: 0.75, metalness: 0, envMapIntensity: 0.2 })) : null;
  const tongueMat = inStencil(new THREE.MeshStandardMaterial({ color: opts.tongue, roughness: 0.7, metalness: 0, envMapIntensity: 0.2 }));
  const front = zMax + 0.004 * S;                         // just in front of the gap's own faces
  const arch = { cx, front, halfWidth: 0.115 * S, depth: 0.05 * S };
  const upperSizes = [[0.027, 0.036], [0.022, 0.033], [0.02, 0.033], [0.019, 0.03]].map(([w, h]) => [w * S, h * S]);
  const lowerSizes = [[0.018, 0.026], [0.018, 0.026], [0.018, 0.026], [0.018, 0.024]].map(([w, h]) => [w * S, h * S]);

  // Upper jaw: teeth hang from just under the upper lip line, gum above them.
  const upper = new THREE.Group();
  const upperEdge = yHi - 0.024 * S;
  if (withTeeth) {
    const teethU = new THREE.Mesh(toothRow({ ...arch, y0: upperEdge, up: 1, sizes: upperSizes }), toothMat);
    const gumU = new THREE.Mesh(toothRow({ ...arch, front: front - 0.004 * S, y0: upperEdge + 0.028 * S, up: 1,
      sizes: upperSizes.map(([w]) => [w * 1.05, 0.03 * S]) }), gumMat);
    gumU.renderOrder = 6; teethU.renderOrder = 7;
    upper.add(teethU, gumU);
  }
  // Lower jaw: smaller teeth set a little back, tongue behind them.
  const lower = new THREE.Group();
  const lowerEdge = yLo + 0.009 * S;
  const archLo = { ...arch, front: front - 0.008 * S, halfWidth: 0.105 * S };
  if (withTeeth) {
    const teethL = new THREE.Mesh(toothRow({ ...archLo, y0: lowerEdge, up: -1, sizes: lowerSizes }), toothMat);
    const gumL = new THREE.Mesh(toothRow({ ...archLo, front: archLo.front - 0.004 * S, y0: lowerEdge - 0.02 * S, up: -1,
      sizes: lowerSizes.map(([w]) => [w * 1.05, 0.03 * S]) }), gumMat);
    gumL.renderOrder = 4; teethL.renderOrder = 5;
    lower.add(teethL, gumL);
  }
  const tongueGeo = new THREE.SphereGeometry(1, 24, 16);
  tongueGeo.scale(0.085 * S, 0.028 * S, 0.06 * S);
  const tongue = new THREE.Mesh(tongueGeo, tongueMat);
  const tongueRest = new THREE.Vector3(cx, lowerEdge - 0.011 * S, front - 0.085 * S);
  tongue.position.copy(tongueRest);
  lower.add(tongue);
  // Back to front among themselves (the stencil decides where they show); after the gap.
  // The back of the mouth: lighter in the middle, darkening towards the corners and the
  // roof, so the opening reads as a hollow, not a flat colour.
  const back = new THREE.PlaneGeometry(2.4 * hw, 0.16 * S, 24, 8);
  const bp = back.attributes.position, cols = [];
  const tint = new THREE.Color(opts.back);
  for (let i = 0; i < bp.count; i++) {
    const r = Math.hypot(bp.getX(i) / (1.2 * hw), (bp.getY(i) + 0.02 * S) / (0.08 * S));
    const k = 1.25 - 0.95 * Math.min(1, r) ** 1.5;
    cols.push(tint.r * k, tint.g * k, tint.b * k);
  }
  back.setAttribute('color', new THREE.Float32BufferAttribute(cols, 3));
  const cavity = new THREE.Mesh(back, inStencil(new THREE.MeshBasicMaterial({ vertexColors: true })));
  cavity.position.set(cx, (yHi + yLo) / 2 - 0.02 * S, front - 0.1 * S);
  cavity.renderOrder = 2;
  cavity.frustumCulled = false;
  head.add(cavity);
  tongue.renderOrder = 3;
  for (const grp of [upper, lower]) { grp.traverse((o) => { o.frustumCulled = false; }); head.add(grp); }

  const inf = head.morphTargetInfluences;
  const parts = [stencil, cavity, upper, lower];
  const update = (current, open) => {
    // A barely open mouth is a sliver of gap faces: show nothing until it is open enough
    // to see in, or white specks appear along the closed lips.
    const show = open > 0.08;
    for (const o of parts) o.visible = show;
    let dHi = 0, dLo = 0;
    for (let i = 0; i < inf.length; i++) {
      const w = inf[i];
      if (!w) continue;
      dHi += w * morphs[i].array[3 * hi + 1];
      dLo += w * morphs[i].array[3 * lo + 1];
    }
    upper.position.y = dHi;
    lower.position.y = dLo;
    const lift = Math.min(1, Math.max(0, ...Object.entries(opts.lift ?? {}).map(([c, w]) => (current[c] ?? 0) * w)));
    tongue.position.y = tongueRest.y + lift * 0.022 * S;
    tongue.position.z = tongueRest.z + lift * 0.02 * S;
  };
  return { stencil, cavity, upper, lower, tongue, update, lips: { lo, hi } };
}

/**
 * onContextLost / onContextRestored: the page must know when the Tanuki stops
 * being drawn, since the display has to be the same in every trial (R34-F01).
 * timeoutMs bounds the model load (R34-F04).
 */
export async function createAvatarView(canvas, avatarId, { maxFps = 30, maxPixelRatio = 2, timeoutMs = 30000,
  onContextLost = () => {}, onContextRestored = () => {} } = {}) {
  const profile = avatarProfile(avatarId);
  // stencil: Boy's teeth show only through the mouth gap (addMouthInside).
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, stencil: true, powerPreference: 'default' });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, maxPixelRatio));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.setClearColor(0x000000, 0);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  pmrem.dispose();
  scene.add(new THREE.HemisphereLight(0xffffff, 0x33384a, 0.9));
  for (const [x, y, z, i] of [[-1.6, 2.2, 2.6, 2.2], [2.2, 0.6, 1.6, 0.7], [0.6, 1.8, -2.4, 1.1]]) {
    const l = new THREE.DirectionalLight(0xffffff, i); l.position.set(x, y, z); scene.add(l);
  }
  const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 100);

  // A loss is counted and never forgotten: a restored context may draw the
  // Tanuki differently (R35-F01), so the page needs a reload (displayRefusal).
  let lost = false, losses = 0, disposed = false;
  // A disposed view does not keep its context restorable (R37-F01).
  canvas.addEventListener('webglcontextlost', (e) => { if (disposed) return; e.preventDefault(); lost = true; losses++; onContextLost(); });
  canvas.addEventListener('webglcontextrestored', () => { if (disposed) return; lost = false; onContextRestored(); });

  let timer, gltf;
  try {
    gltf = await Promise.race([
      new GLTFLoader().loadAsync(profile.url),
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(`the model did not load within ${timeoutMs / 1000} s`)), timeoutMs); }),
    ]);
  } catch (e) {
    // A failed load leaves nothing behind that could still report (R35-F03).
    disposed = true;
    renderer.dispose();
    renderer.forceContextLoss();          // release the GL context itself (R37-F01)
    throw e;
  } finally { clearTimeout(timer); }
  const model = gltf.scene || gltf.scenes[0];
  const lips = new MappedLipSync(model, profile.morphMap, { useBands: true });
  const interior = profile.mouthInterior ? markMouthInterior(model, profile.mouthInterior) : null;
  const rig = new THREE.Group();
  rig.add(model);
  scene.add(rig);
  const body = new BodyMotion(rig);
  applyTextureQuality(model, renderer);
  const box = new THREE.Box3().setFromObject(model);

  const resize = () => {
    const r = canvas.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width)), h = Math.max(1, Math.round(r.height));
    renderer.setSize(w, h, false);
    frame(camera, box, w / h);
  };
  resize();
  new ResizeObserver(resize).observe(canvas);

  const minGap = 1000 / maxFps;
  // A frame later than two target intervals is a long one (R34-F02).
  const stats = new FrameStats({ longMs: 2 * minGap });
  let last = null, lastDraw = -Infinity, raf = null;
  // One loop at a time: hiding cancels the pending frame, showing starts one (R34-F03).
  const loop = (now) => {
    raf = requestAnimationFrame(loop);
    if (lost || now - lastDraw < minGap - 1) return;
    const dt = last === null ? 0.016 : (now - last) / 1000;
    last = now; lastDraw = now;
    const t0 = performance.now();
    lips.update(dt);
    interior?.update(lips.current);
    body.update(dt, lips);
    renderer.render(scene, camera);
    stats.frame(now, performance.now() - t0);
  };
  raf = requestAnimationFrame(loop);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') { cancelAnimationFrame(raf); raf = null; }
    else if (raf === null) { last = null; raf = requestAnimationFrame(loop); }
  });

  // First frame drawn before the page reports ready.
  renderer.render(scene, camera);

  return {
    profile: { id: profile.id, url: profile.url },
    morphs: { bound: [...lips.binding.channels], missing: lips.binding.missing(), blinks: lips.idleBlink, mouth_interior_faces: interior ? interior.faces : 0 },
    /** Play a clip's track; getTime() returns seconds into the clip as heard. */
    speak(track, getTime) { if (track) lips.playTrack(track, getTime); else lips.stop(); },
    /** Output stopped: mouth to rest. */
    quiet() { lips.stop(); },
    /** Current mouth channel values (read-only; for development checks). */
    mouth: () => ({ ...lips.current }),
    stats,
    /** True while the WebGL context is lost: nothing is being drawn. */
    get lost() { return lost; },
    get losses() { return losses; },
    renderInfo: () => ({ pixel_ratio: renderer.getPixelRatio(), max_fps: maxFps, context_lost: lost, context_losses: losses,
      triangles: renderer.info.render.triangles, gl: lost ? null : renderer.getContext().getParameter(renderer.getContext().VERSION) }),
  };
}
