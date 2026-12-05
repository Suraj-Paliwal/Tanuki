/**
 * avatar - which Tanuki the participant sees, and how the mouth channels
 * reach its shape keys (M4; goal.md section 9).
 *
 * Two models of the same character, chosen per session by the researcher
 * and fixed for the whole session, so the display is the same in every
 * condition:
 *
 *   existing  the 08_avisspeech model (model/tanuki.gltf). Its morph
 *             targets are the Japanese vowels A I U E O plus Blink,
 *             BlinkL, BlinkR: the channels map one to one.
 *   boy       Boy's model (model/boy/, exported from ../Boy/Suraj_Tanuki.blend
 *             by tools/export_boy_model.py). Its ten shape keys are
 *             English-style mouth shapes: "A,E,I", "CDGKNSTXYZ", "L", "FV",
 *             "O", "U", "R", "SH,J", "BMP", "H". There is no blink.
 *
 * The lip-sync track (src/tanuki-lipsync.js) always speaks in the five
 * Japanese vowel channels. For Boy's model they are mapped onto his shapes:
 * あ is his open "A,E,I"; い uses "CDGKNSTXYZ" (teeth showing, lips spread);
 * え mixes the two, so that あ, い and え do not all look the same although
 * he has one shape for all three; う and お use "U" and "O". Closed lips are
 * the rest pose. The weights are a visual choice, open to Boy's view.
 *
 * Several channels can drive one shape key (あ and え both use "A,E,I"), so
 * the binding sums their contributions per shape key and clamps to 1.
 */
import { TanukiLipSync } from '../tanuki-lipsync.js';

export const CHANNELS = ['A', 'I', 'U', 'E', 'O', 'Blink', 'BlinkL', 'BlinkR'];

/** Channel -> { shape key name: weight }. */
export const BOY_MAP = Object.freeze({
  A: { 'A,E,I': 1 },
  I: { CDGKNSTXYZ: 1 },
  U: { U: 1 },
  E: { 'A,E,I': 0.55, CDGKNSTXYZ: 0.45 },
  O: { O: 1 },
  // Not in the current file; used if a "Blink" shape key is added later.
  Blink: { Blink: 1 }, BlinkL: { BlinkL: 1 }, BlinkR: { BlinkR: 1 },
});

export function identityMap(channels = CHANNELS) {
  return Object.fromEntries(channels.map((c) => [c, { [c]: 1 }]));
}

export const AVATARS = Object.freeze({
  existing: { id: 'existing', label: 'Existing Tanuki (08_avisspeech)', url: './model/tanuki.gltf', morphMap: identityMap() },
  boy: { id: 'boy', label: "Boy's Tanuki", url: './model/boy/tanuki_boy.gltf', morphMap: BOY_MAP,
    // No inner mouth in this model: darken the gap that the wide-open shape uncovers, by how far
    // any vowel is open (avatar_view.js markMouthInterior). The A,E,I mask also covers the gap of
    // い (CDGKNSTXYZ in BOY_MAP; R39-F01), お and う. Those shapes' own masks catch cheek faces
    // turning towards the viewer, so they are not used (R40-F01; headless pose checks 2026-12-04).
    mouthInterior: { targets: { 'A,E,I': ['A', 'I', 'U', 'E', 'O'] }, color: 0x2a1012,
      // Teeth and a tongue painted into that gap (mouthCoords below; avatar_view.js), as in Boy's chart.
      // The tongue rises for the front vowels (い high, え and う less) and lies low for あ and お;
      // rounded lips (お, う) cover most of the teeth.
      teeth: { teeth: 0xf2eee4, tongue: 0xc2545f, lift: { I: 0.8, E: 0.45, U: 0.3 }, round: ['O', 'U'] } } },
});
export const DEFAULT_AVATAR = 'existing';

export function avatarProfile(id) {
  const p = AVATARS[id ?? DEFAULT_AVATAR];
  if (!p) throw new Error(`unknown avatar "${id}"`);
  return p;
}

/**
 * Binds channels to the morph targets of every mesh under `object` (a model
 * can be split into several meshes - the existing one has face, mouth cavity
 * and tongue - and all of them must move together).
 */
export class MorphBinding {
  constructor(object, morphMap) {
    this.slots = [];                     // { channel, mesh, index, weight }
    this.touched = new Map();            // mesh -> Set(index)
    const visit = (o) => {
      const dict = o.morphTargetDictionary;
      if (dict && o.morphTargetInfluences) {
        for (const [channel, shapes] of Object.entries(morphMap)) {
          for (const [shape, weight] of Object.entries(shapes)) {
            if (!(shape in dict)) continue;
            this.slots.push({ channel, mesh: o, index: dict[shape], weight });
            if (!this.touched.has(o)) this.touched.set(o, new Set());
            this.touched.get(o).add(dict[shape]);
          }
        }
      }
    };
    if (typeof object.traverse === 'function') object.traverse(visit); else visit(object);
    this.channels = new Set(this.slots.map((s) => s.channel));
  }

  has(channel) { return this.channels.has(channel); }

  /** Channels in the map that found no shape key in this model. */
  missing(channels = CHANNELS) { return channels.filter((c) => !this.channels.has(c)); }

  /** Writes channel values (0..1) to the shape keys. */
  apply(values) {
    for (const [mesh, idx] of this.touched) for (const i of idx) mesh.morphTargetInfluences[i] = 0;
    for (const { channel, mesh, index, weight } of this.slots) {
      mesh.morphTargetInfluences[index] += (values[channel] ?? 0) * weight;
    }
    for (const [mesh, idx] of this.touched) {
      for (const i of idx) mesh.morphTargetInfluences[i] = Math.min(1, Math.max(0, mesh.morphTargetInfluences[i]));
    }
  }
}

/**
 * TanukiLipSync (the 08_avisspeech driver, unchanged) with its output routed
 * through a MorphBinding. A model without a blink shape key does not blink.
 */
export class MappedLipSync extends TanukiLipSync {
  constructor(object, morphMap, opts = {}) {
    super(object, opts);
    this.binding = new MorphBinding(object, morphMap);
    this.byName = new Map([...this.binding.channels].map((c) => [c, []]));
    if (!this.binding.has('Blink')) this.idleBlink = false;
  }

  _bind() { /* the binding is made in the constructor, after the base class */ }

  _apply() { this.binding?.apply(this.current); }
}

/**
 * Why a trial may not start with this Tanuki display, or null. The display
 * is part of every condition, so a trial needs the session's model, drawn
 * as it was at load: after a lost WebGL context it may come back changed
 * (R35-F01: about 28% darker after a restore), so only a page reload clears
 * a loss.
 */
export function displayRefusal(view) {
  if (!view) return 'the Tanuki has not loaded';
  if (view.lost) return 'the Tanuki is not being displayed; reload this page';
  if (view.losses > 0) return 'the Tanuki display was reset; reload this page';
  return null;
}

/**
 * Frame intervals on the page and the CPU time of each frame's update and draw
 * call, stored with each attempt. The draw call only submits work: GPU time is
 * not in it, so a slow GPU shows up in the intervals, not in `submit_*`
 * (R34-F02). A long interval is one over `longMs` (default 2 × 33.3 ms, two
 * frames at the 30 fps cap), well clear of the 16.7 ms display steps.
 */
export class FrameStats {
  constructor({ longMs = 66.7 } = {}) { this.longMs = longMs; this.reset(); }
  reset() { this.gaps = []; this.work = []; this.last = null; }
  frame(nowMs, workMs) {
    if (this.last !== null) this.gaps.push(nowMs - this.last);
    this.last = nowMs;
    this.work.push(workMs);
    if (this.gaps.length > 20000) { this.gaps.splice(0, 10000); this.work.splice(0, 10000); }
  }
  summary() {
    const q = (xs, p) => { if (!xs.length) return null; const s = [...xs].sort((a, b) => a - b); return +s[Math.min(s.length - 1, Math.floor(p * s.length))].toFixed(1); };
    return { frames: this.work.length, interval_p50_ms: q(this.gaps, 0.5), interval_p95_ms: q(this.gaps, 0.95),
      interval_max_ms: this.gaps.length ? +Math.max(...this.gaps).toFixed(1) : null,
      long_interval_ms: +this.longMs.toFixed(1), long_intervals: this.gaps.filter((g) => g > this.longMs).length,
      submit_p95_ms: q(this.work, 0.95), submit_max_ms: this.work.length ? +Math.max(...this.work).toFixed(1) : null,
      submit_note: 'CPU time to update and submit a frame; excludes GPU time' };
  }
}

/**
 * Faces uncovered when a mouth shape opens, for a model with no mouth interior:
 * faces whose signed front-view area (x-y plane, + facing the viewer at +z) under
 * the shape exceeds `growth` times their closed area plus a small floor (half the
 * median closed face size), i.e. faces that are edge-on or hidden while closed and
 * face the viewer when open. positions: flat xyz; index: flat triangle indices (or
 * null); delta: the shape's relative offsets. Returns a Uint8Array, 1 per face picked.
 */
export function uncoveredFaces(positions, index, delta, { growth = 3 } = {}) {
  const faces = index ? index.length / 3 : positions.length / 9;
  const v = (f, k) => (index ? index[3 * f + k] : 3 * f + k);
  const area = (d, f) => {
    const a = v(f, 0), b = v(f, 1), c = v(f, 2);
    const x = (i) => positions[3 * i] + (d ? d[3 * i] : 0);
    const y = (i) => positions[3 * i + 1] + (d ? d[3 * i + 1] : 0);
    return 0.5 * ((x(b) - x(a)) * (y(c) - y(a)) - (x(c) - x(a)) * (y(b) - y(a)));
  };
  const closed = new Float64Array(faces);
  for (let f = 0; f < faces; f++) closed[f] = area(null, f);
  const step = Math.max(1, Math.floor(faces / 5000));
  const sample = [];
  for (let f = 0; f < faces; f += step) sample.push(Math.abs(closed[f]));
  sample.sort((p, q) => p - q);
  const floor = 0.5 * (sample[sample.length >> 1] ?? 0);
  const out = new Uint8Array(faces);
  for (let f = 0; f < faces; f++) if (area(delta, f) > growth * Math.max(closed[f], 0) + floor) out[f] = 1;
  return out;
}

/**
 * Where each vertex of the mouth gap sits in the opening, for painting teeth and a
 * tongue into it (Boy's model has neither). u: across the mouth, -1..1 over the gap's
 * closed-pose x extent. v: 0 at the bottom of the opening to 1 at its top, measured
 * in the front view of the open shape within the vertex's own slice across the mouth
 * (the opening is a curved smile, so one height for all of it would not fit). Other
 * shapes carry the same coordinates. Computed once at load.
 */
export function mouthCoords(positions, index, faces, delta, { slices = 16 } = {}) {
  const vert = (f, k) => (index ? index[3 * f + k] : 3 * f + k);
  const vs = new Set();
  for (const f of faces) for (let k = 0; k < 3; k++) vs.add(vert(f, k));
  const out = new Float32Array((positions.length / 3) * 2);
  if (!vs.size) return out;
  let x0 = Infinity, x1 = -Infinity;
  for (const i of vs) { x0 = Math.min(x0, positions[3 * i]); x1 = Math.max(x1, positions[3 * i]); }
  const cx = (x0 + x1) / 2, hw = Math.max(1e-6, (x1 - x0) / 2);
  const slice = (i) => Math.min(slices - 1, Math.floor(((positions[3 * i] - x0) / (2 * hw)) * slices));
  const y = (i) => positions[3 * i + 1] + delta[3 * i + 1];
  const lo = new Array(slices).fill(Infinity), hi = new Array(slices).fill(-Infinity);
  for (const i of vs) { const s = slice(i); lo[s] = Math.min(lo[s], y(i)); hi[s] = Math.max(hi[s], y(i)); }
  for (const i of vs) {
    const s = slice(i);
    // Each slice with its neighbours, so a sparse slice does not give a false edge.
    let l = Infinity, h = -Infinity;
    for (let k = Math.max(0, s - 1); k <= Math.min(slices - 1, s + 1); k++) { l = Math.min(l, lo[k]); h = Math.max(h, hi[k]); }
    out[2 * i] = (positions[3 * i] - cx) / hw;
    out[2 * i + 1] = Math.min(1, Math.max(0, (y(i) - l) / Math.max(1e-6, h - l)));
  }
  return out;
}
