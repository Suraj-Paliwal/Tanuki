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
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { MappedLipSync, avatarProfile, FrameStats, uncoveredFaces, mouthCoords } from '../src/experiment/avatar.js';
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

// Teeth along the top and bottom of the gap, a tongue low in the middle that rises
// for tongue-tip sounds (tongueLift), dark mouth elsewhere: a flat, cartoon mouth in
// the style of Boy's chart (Tanukiimplemetationboy.pdf, page 2).
const MOUTH_INSIDE_GLSL = `
varying vec2 vMouthUV;
uniform vec3 teethColor;
uniform vec3 tongueColor;
uniform float tongueLift;
uniform float mouthRound;
float mouthRough = 1.0;
vec3 mouthInside(vec2 uv) {
  float u = uv.x, v = uv.y, side = 1.0 - smoothstep(0.70, 0.92, abs(u));
  float ty = mix(0.24, 0.62, tongueLift);
  float tongue = 1.0 - smoothstep(0.82, 1.0, length(vec2(u / 0.62, (v - ty) / 0.26)));
  // Rounded lips (O, U) cover most of the teeth.
  float top = mix(0.74, 0.86, mouthRound), bottom = mix(0.17, 0.10, mouthRound);
  float upper = smoothstep(top - 0.04, top, v + 0.10 * u * u) * (1.0 - smoothstep(0.90, 0.93, v)) * side;
  float lower = (1.0 - smoothstep(bottom - 0.04, bottom, v - 0.08 * u * u)) * smoothstep(0.05, 0.08, v) * side;
  vec3 c = mix(mouthTint, tongueColor * mix(0.75, 1.0, smoothstep(0.0, 0.6, 1.0 - abs(u))), tongue);
  float t = max(upper, lower);
  mouthRough = mix(1.0, 0.5, t);
  // Teeth darken a little towards the inside of the mouth, so they read as rows, not stripes.
  vec3 tooth = teethColor * mix(0.8, 1.0, upper > lower ? smoothstep(0.70, 0.9, v) : 1.0 - smoothstep(0.0, 0.17, v));
  // A dark-red lip edge around the opening separates the teeth from the white fur.
  float rim = max(smoothstep(0.90, 0.93, v), 1.0 - smoothstep(0.05, 0.08, v));
  c = mix(c, vec3(0.16, 0.03, 0.035), rim);
  return mix(c, tooth, t);
}`;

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
 * teeth (optional): { teeth, tongue: colours; lift: { channel: weight } raising the tongue;
 * round: [channels whose rounded lips cover the teeth] } paints teeth and a tongue into the
 * first shape's gap (mouthCoords, MOUTH_INSIDE_GLSL).
 * Returns { faces, open (vec3 uniform), tongueLift, mouthRound, update(current channels) }.
 */
export function markMouthInterior(model, { targets, color, growth = 3, fullAt = 0.4, teeth = null }) {
  const shapes = Object.entries(targets).slice(0, 3);
  let marked = 0;
  const open = { value: new THREE.Vector3() };
  const tongueLift = { value: 0 }, mouthRound = { value: 0 };
  model.traverse((m) => {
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
    if (teeth) g.setAttribute('mouthUV', new THREE.BufferAttribute(mouthCoords(pos, idx, picked, morphs[m.morphTargetDictionary[shapes[0][0]]].array), 2));
    const tint = new THREE.Color(color);
    const mats = Array.isArray(m.material) ? m.material : [m.material];
    for (const mat of mats) {
      mat.onBeforeCompile = (sh) => {
        sh.uniforms.mouthTint = { value: tint };
        sh.uniforms.mouthOpen = open;
        if (teeth) {
          sh.uniforms.teethColor = { value: new THREE.Color(teeth.teeth) };
          sh.uniforms.tongueColor = { value: new THREE.Color(teeth.tongue) };
          sh.uniforms.tongueLift = tongueLift;
          sh.uniforms.mouthRound = mouthRound;
        }
        sh.vertexShader = sh.vertexShader
          .replace('#include <common>', `#include <common>
attribute vec3 mouthMask;
varying vec3 vMouthMask;${teeth ? `
attribute vec2 mouthUV;
varying vec2 vMouthUV;` : ''}`)
          .replace('#include <begin_vertex>', `#include <begin_vertex>
vMouthMask = mouthMask;${teeth ? `
vMouthUV = mouthUV;` : ''}`);
        sh.fragmentShader = sh.fragmentShader
          .replace('#include <common>', `#include <common>
uniform vec3 mouthTint;
uniform vec3 mouthOpen;
varying vec3 vMouthMask;${teeth ? MOUTH_INSIDE_GLSL : ''}`)
          .replace('#include <map_fragment>', `#include <map_fragment>
float mouthDark = clamp(dot(smoothstep(vec3(0.6), vec3(1.0), vMouthMask), mouthOpen), 0.0, 1.0);
diffuseColor.rgb = mix(diffuseColor.rgb, ${teeth ? 'mouthInside(vMouthUV)' : 'mouthTint'}, mouthDark);`)
          .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
roughnessFactor = mix(roughnessFactor, ${teeth ? 'mouthRough' : '1.0'}, mouthDark);`)
          // The gap's faces are stretched lip skin with creased normals; light the painted
          // mouth as if it faced the viewer, so it does not show streaks.
          .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
normal = normalize(mix(normal, vec3(0.0, 0.0, 1.0), mouthDark));`);
      };
      mat.customProgramCacheKey = () => (teeth ? 'tanuki-mouth-mask-teeth' : 'tanuki-mouth-mask');
      mat.needsUpdate = true;
    }
  });
  const update = (current) => {
    const v = shapes.map(([, chans]) => Math.min(1, Math.max(0, ...chans.map((c) => current[c] ?? 0)) / fullAt));
    open.value.set(v[0] ?? 0, v[1] ?? 0, v[2] ?? 0);
    if (teeth) {
      tongueLift.value = Math.min(1, Math.max(0, ...Object.entries(teeth.lift ?? {}).map(([c, w]) => (current[c] ?? 0) * w)));
      const round = Math.max(0, ...(teeth.round ?? []).map((c) => current[c] ?? 0));
      const all = Math.max(1e-6, ...shapes[0][1].map((c) => current[c] ?? 0), round);
      mouthRound.value = Math.min(1, round / all);
    }
  };
  return { faces: marked, open, tongueLift, mouthRound, update };
}

/**
 * onContextLost / onContextRestored: the page must know when the Tanuki stops
 * being drawn, since the display has to be the same in every trial (R34-F01).
 * timeoutMs bounds the model load (R34-F04).
 */
export async function createAvatarView(canvas, avatarId, { maxFps = 30, maxPixelRatio = 2, timeoutMs = 30000,
  onContextLost = () => {}, onContextRestored = () => {} } = {}) {
  const profile = avatarProfile(avatarId);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'default' });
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
