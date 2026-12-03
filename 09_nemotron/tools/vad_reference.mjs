// Reference outputs for the speech-detector probe (M1-ipad-010, R26-F07/F09).
//
//   node tools/vad_reference.mjs            # print the Node evidence
//   node tools/vad_reference.mjs --write    # also write src/bench/vad_reference.json
//
// Runs the same pinned assets the iPad loads (vendor/, see
// tools/vad_assets.json) under Node on the probe signal, and records every
// call's output. The probe page compares its own outputs with these: a page
// that resets Silero's state, misaligns frames or mis-reads TEN's heap gives
// different numbers, which a "quiet vs active" mean cannot show.
// Timings printed here are for this PC only.
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';
import { Framer, toInt16, probeSignal, VAD_RATE, SILERO_FRAME, SILERO_CONTEXT,
  TEN_HOP, PROBE_SECONDS } from '../src/bench/vad_core.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const vendor = join(root, 'vendor', 'vad');
const round = (v) => Math.round(v * 1e5) / 1e5;

async function silero(version) {
  const dir = join(vendor, `ort-${version}`);
  const ort = await import(pathToFileURL(join(dir, 'ort.wasm.min.mjs')).href);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = pathToFileURL(dir).href + '/';
  let t0 = performance.now();
  const session = await ort.InferenceSession.create(
    readFileSync(join(vendor, 'silero-v6.2.3', 'silero_vad.onnx')), { executionProviders: ['wasm'] });
  const loadMs = performance.now() - t0;
  const frames = new Framer(SILERO_FRAME, SILERO_CONTEXT).push(probeSignal(PROBE_SECONDS));
  let state = new ort.Tensor('float32', new Float32Array(256), [2, 1, 128]);
  const sr = new ort.Tensor('int64', BigInt64Array.from([BigInt(VAD_RATE)]), []);
  const probs = [];
  t0 = performance.now();
  for (const f of frames) {
    const out = await session.run({ input: new ort.Tensor('float32', f.data, [1, SILERO_CONTEXT + SILERO_FRAME]), state, sr });
    probs.push(out.output.data[0]); state = out.stateN;
  }
  const perCall = (performance.now() - t0) / frames.length;
  return { probs, loadMs, perCall };
}

async function ten() {
  const dir = join(vendor, 'ten-vad-877d9cf');
  const create = (await import(pathToFileURL(join(dir, 'ten_vad.js')).href)).default;
  const m = await create({ wasmBinary: readFileSync(join(dir, 'ten_vad.wasm')) });
  const hp = m._malloc(4), ap = m._malloc(TEN_HOP * 2), pp = m._malloc(4), fp = m._malloc(4);
  if (m._ten_vad_create(hp, TEN_HOP, 0.5) !== 0) throw new Error('ten_vad_create failed');
  const h = m.HEAP32[hp >> 2];
  const frames = new Framer(TEN_HOP).push(probeSignal(PROBE_SECONDS));
  const probs = [];
  const t0 = performance.now();
  for (const f of frames) {
    m.HEAP16.set(toInt16(f.data), ap >> 1);
    if (m._ten_vad_process(h, ap, TEN_HOP, pp, fp) !== 0) throw new Error('ten_vad_process failed');
    probs.push(m.HEAPF32[pp >> 2]);
  }
  return { probs, perCall: (performance.now() - t0) / frames.length };
}

const a = await silero('1.31.1');
const b = await silero('1.22.0');
const t = await ten();
const maxDiff = Math.max(...a.probs.map((v, i) => Math.abs(v - b.probs[i])));
console.log(`node ${process.version}; probe signal ${PROBE_SECONDS} s`);
console.log(`silero, ONNX Runtime 1.31.1: session ${a.loadMs.toFixed(0)} ms, ${a.perCall.toFixed(3)} ms per call (mean), ${a.probs.length} calls`);
console.log(`silero, ONNX Runtime 1.22.0: session ${b.loadMs.toFixed(0)} ms, ${b.perCall.toFixed(3)} ms per call (mean)`);
console.log(`silero outputs, 1.31.1 vs 1.22.0: max difference ${maxDiff.toExponential(2)}`);
console.log(`ten vad: ${t.perCall.toFixed(3)} ms per hop (mean), ${t.probs.length} hops`);

if (process.argv.includes('--write')) {
  const ref = {
    note: 'Outputs on vad_core.probeSignal(PROBE_SECONDS) from tools/vad_reference.mjs under Node with the pinned vendor assets. Rounded to 1e-5.',
    probe_seconds: PROBE_SECONDS,
    silero_v6_2_3: { ort_version: '1.31.1', max_diff_vs_1_22_0: maxDiff, probs: a.probs.map(round) },
    ten_vad_877d9cf: { probs: t.probs.map(round) },
  };
  writeFileSync(join(root, 'src', 'bench', 'vad_reference.json'), JSON.stringify(ref) + '\n');
  console.log('wrote src/bench/vad_reference.json');
}
