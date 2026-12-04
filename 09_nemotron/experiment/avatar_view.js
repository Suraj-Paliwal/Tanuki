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
import { MappedLipSync, avatarProfile, FrameStats } from '../src/experiment/avatar.js';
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
    morphs: { bound: [...lips.binding.channels], missing: lips.binding.missing(), blinks: lips.idleBlink },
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
