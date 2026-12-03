// Tests for src/bench/vad_core.js: resampling, framing and timing summaries
// for the iPad speech-detector bench. No browser, no detector, no device.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';
import {
  lowpassTaps, Downsampler, Framer, toInt16, timingSummary, probeSignal,
  compareReference, REF_TOLERANCE, SILERO_FRAME, SILERO_CONTEXT, TEN_HOP, VAD_RATE,
  PROBE_SECONDS,
} from '../src/bench/vad_core.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const VENDOR = join(ROOT, 'vendor', 'vad');
const haveVendor = existsSync(join(VENDOR, 'silero-v6.2.3', 'silero_vad.onnx'))
  && existsSync(join(VENDOR, 'ten-vad-877d9cf', 'ten_vad.wasm'));
const noVendor = haveVendor ? false : 'vendor/ not fetched (python tools/fetch_vad_assets.py)';

const tone = (f, n, rate = 48000, a = 0.5) => Float32Array.from({ length: n }, (_, i) => a * Math.sin(2 * Math.PI * f * i / rate));
const rms = (x, from = 0) => { let s = 0; for (let i = from; i < x.length; i++) s += x[i] * x[i]; return Math.sqrt(s / (x.length - from)); };

test('the low-pass has unity DC gain and is symmetric (linear phase)', () => {
  const h = lowpassTaps();
  assert.equal(h.length, 63);
  assert.ok(Math.abs(h.reduce((a, b) => a + b, 0) - 1) < 1e-12);
  for (let i = 0; i < h.length; i++) assert.ok(Math.abs(h[i] - h[h.length - 1 - i]) < 1e-15);
  assert.throws(() => lowpassTaps({ taps: 64 }));
});

test('48 -> 16 kHz keeps speech-band tones and removes what would alias', () => {
  for (const [f, lo, hi] of [[300, 0.98, 1.02], [1000, 0.98, 1.02], [3000, 0.97, 1.02]]) {
    const y = new Downsampler().push(tone(f, 48000));
    const g = rms(y, 200) / (0.5 / Math.SQRT2);
    assert.ok(g > lo && g < hi, `${f} Hz gain ${g}`);
  }
  // 12 kHz would fold to 4 kHz without the filter.
  // The cutoff (7.2 kHz) is where it should be: 5 kHz passes, 10 kHz is gone
  // (a 10 kHz cutoff would pass about half of it).
  assert.ok(rms(new Downsampler().push(tone(5000, 48000)), 200) / (0.5 / Math.SQRT2) > 0.99);
  assert.ok(rms(new Downsampler().push(tone(10000, 48000)), 200) < 0.005);
  const fir = rms(new Downsampler().push(tone(12000, 48000)), 200);
  const dec = rms(new Downsampler({ mode: 'decimate' }).push(tone(12000, 48000)), 200);
  assert.ok(fir < 0.005, `fir ${fir}`);
  assert.ok(dec > 0.2, `decimation aliases: ${dec}`);
});

test('the output count and index mapping do not depend on chunk sizes', () => {
  const x = tone(440, 9600);
  const whole = new Downsampler().push(x);
  const d = new Downsampler();
  const parts = [];
  for (const n of [1, 2, 127, 128, 333, 3000]) {
    let off = 0; const out = [];
    const dd = new Downsampler();
    while (off < x.length) { out.push(...dd.push(x.subarray(off, off + n))); off += n; }
    assert.equal(out.length, whole.length, `chunk ${n}`);
    for (let i = 0; i < out.length; i++) assert.ok(Math.abs(out[i] - whole[i]) < 1e-6, `chunk ${n} at ${i}`);
    parts.push(dd);
  }
  assert.equal(whole.length, 3200);
  // Plain decimation too: the phase must carry across chunks, or a 128-frame
  // capture block would drift (R26-F08).
  const dwhole = new Downsampler({ mode: 'decimate' }).push(x);
  for (const n of [1, 128, 333]) {
    const dd = new Downsampler({ mode: 'decimate' }); const out = []; let off = 0;
    while (off < x.length) { out.push(...dd.push(x.subarray(off, off + n))); off += n; }
    assert.deepEqual(out, [...dwhole], `decimate chunk ${n}`);
    assert.equal(dd.outCount, 3200);
  }
  assert.equal(d.inputIndexOf(10), 30 - 31);
  assert.equal(new Downsampler({ mode: 'decimate' }).inputIndexOf(10), 30);
});

test('the FIR delay is its group delay: an impulse lands at inputIndexOf', () => {
  // The FIR delay (31) is not a multiple of 3, so only inputs at 3k - 31
  // land exactly on an output sample: put the impulse on one.
  const x = new Float32Array(4800); x[3 * 510 - 31] = 1;
  const d = new Downsampler();
  const y = d.push(x);
  let best = 0;
  for (let k = 0; k < y.length; k++) if (Math.abs(y[k]) > Math.abs(y[best])) best = k;
  // Exact: a one-sample phase error would move every speech boundary.
  assert.equal(d.inputIndexOf(best), 3 * 510 - 31);
});

test('on a ramp, every output sample equals its mapped input index (R27-F02)', () => {
  // A linear-phase FIR with unity DC gain passes a ramp delayed by exactly
  // its group delay, so a one-sample phase error in either mode shows here.
  const x = Float32Array.from({ length: 6000 }, (_, i) => i);
  for (const mode of ['fir', 'decimate']) {
    for (const n of [128, 1000]) {
      const d = new Downsampler({ mode }); const out = []; let off = 0;
      while (off < x.length) { out.push(...d.push(x.subarray(off, off + n))); off += n; }
      for (let k = 40; k < out.length; k++) {            // after the FIR fills
        assert.ok(Math.abs(out[k] - d.inputIndexOf(k)) < 1e-2, `${mode} chunk ${n} k ${k}: ${out[k]} vs ${d.inputIndexOf(k)}`);
      }
    }
  }
});

test('Silero frames: 64 context + 512 new samples, contiguous, with start indices', () => {
  const f = new Framer(SILERO_FRAME, SILERO_CONTEXT);
  const x = Float32Array.from({ length: 2000 }, (_, i) => i);
  const frames = [...f.push(x.subarray(0, 700)), ...f.push(x.subarray(700))];
  assert.equal(frames.length, 3);
  assert.deepEqual(frames.map((fr) => fr.start), [0, 512, 1024]);
  for (const fr of frames) assert.equal(fr.data.length, 576);
  for (let j = 0; j < 64; j++) assert.equal(frames[0].data[j], 0);         // no history yet
  for (let j = 0; j < 576; j++) assert.equal(frames[1].data[j], 512 - 64 + j);
  assert.equal(f.pending.length, 2000 - 3 * 512);
});

test('TEN hops: 256 samples, no context', () => {
  const f = new Framer(TEN_HOP);
  const frames = f.push(new Float32Array(1000));
  assert.equal(frames.length, 3);
  assert.equal(frames[2].start, 512);
  assert.equal(frames[0].data.length, 256);
});

test('int16 conversion clips and rounds', () => {
  assert.deepEqual([...toInt16(Float32Array.from([0, 1, -1, 2, -2, 0.5]))], [0, 32767, -32767, 32767, -32767, 16384]);
});

test('timing summary: budget, overruns and real-time factor', () => {
  const s = timingSummary([1, 2, 3, 40, 2], 32);
  assert.equal(s.n, 5);
  assert.equal(s.median_ms, 2);
  assert.equal(s.max_ms, 40);
  assert.equal(s.over_budget, 1);
  assert.ok(Math.abs(s.real_time_factor - 48 / 160) < 1e-12);
  assert.deepEqual(timingSummary([], 32), { n: 0 });
});

test('the probe signal is deterministic and alternates quiet and active seconds', () => {
  const a = probeSignal(4), b = probeSignal(4);
  assert.deepEqual(a, b);
  assert.equal(a.length, 4 * VAD_RATE);
  const sec = (k) => rms(a.subarray(k * VAD_RATE, (k + 1) * VAD_RATE));
  assert.ok(sec(0) < 0.003 && sec(2) < 0.003);
  assert.ok(sec(1) > 0.03 && sec(3) > 0.03);
});

test('reference comparison: within tolerance, length, NaN (R26-F07)', () => {
  const ref = [0.1, 0.5, 0.9];
  assert.equal(compareReference([0.1, 0.5, 0.9], ref).status, 'PASS');
  assert.equal(compareReference([0.1, 0.5 + REF_TOLERANCE * 0.9, 0.9], ref).status, 'PASS');
  const off = compareReference([0.1, 0.5 + REF_TOLERANCE * 2, 0.9], ref);
  assert.equal(off.status, 'FAIL');
  assert.equal(off.at_call, 1);
  assert.equal(compareReference([0.1, 0.5], ref).status, 'FAIL');            // too short
  assert.equal(compareReference([0.1, NaN, 0.9], ref).status, 'FAIL');      // NaN not overwritten later
  assert.equal(compareReference([NaN, 0.5, 0.9], ref).non_finite, 1);
  assert.equal(compareReference([0.1, 0.5, 0.9, 0.2], ref).status, 'PASS');  // longer run, reference prefix
  assert.equal(compareReference([1], null).status, 'NOT_RUN');
});

test('the stored reference matches the pinned assets, and broken Silero wiring fails it (R26-F07)', { skip: noVendor }, async () => {
  const ref = JSON.parse(readFileSync(join(ROOT, 'src', 'bench', 'vad_reference.json'), 'utf-8'));
  assert.equal(ref.probe_seconds, PROBE_SECONDS);
  const dir = join(VENDOR, 'ort-1.31.1');
  const ort = await import(pathToFileURL(join(dir, 'ort.wasm.min.mjs')).href);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = pathToFileURL(dir).href + '/';
  const session = await ort.InferenceSession.create(readFileSync(join(VENDOR, 'silero-v6.2.3', 'silero_vad.onnx')));
  const frames = new Framer(SILERO_FRAME, SILERO_CONTEXT).push(probeSignal(PROBE_SECONDS));
  const sr = new ort.Tensor('int64', BigInt64Array.from([BigInt(VAD_RATE)]), []);
  const zero = () => new ort.Tensor('float32', new Float32Array(256), [2, 1, 128]);
  const runAll = async (carryState) => {
    let state = zero(); const out = [];
    for (const f of frames) {
      const r = await session.run({ input: new ort.Tensor('float32', f.data, [1, 576]), state, sr });
      out.push(r.output.data[0]);
      state = carryState ? r.stateN : zero();
    }
    return out;
  };
  assert.equal(compareReference(await runAll(true), ref.silero_v6_2_3.probs).status, 'PASS');
  assert.equal(compareReference(await runAll(false), ref.silero_v6_2_3.probs).status, 'FAIL');
  // TEN VAD reproduces too.
  const tdir = join(VENDOR, 'ten-vad-877d9cf');
  const m = await (await import(pathToFileURL(join(tdir, 'ten_vad.js')).href)).default(
    { wasmBinary: readFileSync(join(tdir, 'ten_vad.wasm')) });
  const hp = m._malloc(4), ap = m._malloc(TEN_HOP * 2), pp = m._malloc(4), fp = m._malloc(4);
  assert.equal(m._ten_vad_create(hp, TEN_HOP, 0.5), 0);
  const tprobs = [];
  for (const f of new Framer(TEN_HOP).push(probeSignal(PROBE_SECONDS))) {
    m.HEAP16.set(toInt16(f.data), ap >> 1);
    m._ten_vad_process(m.HEAP32[hp >> 2], ap, TEN_HOP, pp, fp);
    tprobs.push(m.HEAPF32[pp >> 2]);
  }
  assert.equal(compareReference(tprobs, ref.ten_vad_877d9cf.probs).status, 'PASS');
});
