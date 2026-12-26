// Does the Tanuki's own question, heard by the microphone, ever invite the participant?
// (review.md "Speech detection with playback alone"; decisions.md D16.)
//
//   node tools/check_playback_trigger.mjs [--sets name,name] [--db -47] [--jobs 4]
//
// Every question clip of every rendered voice set is fed to the real Silero detector at a given
// level, alone, with silence on each side; its detections then go to the live controller with no
// participant, at each wait and at several acoustic delays. Any commitment is a failure (exit 1).
// A participant's answer after the question is run as a control and must still be invited.
// Synthetic injection, no room: it cannot give a physical false-trigger rate.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { DetectorFeed } from '../src/experiment/capture.js';
import { detectorProfile } from '../src/experiment/pause.js';
import { QuestionTrialController } from '../src/experiment/questions.js';
import { SILERO_CONTEXT, SILERO_FRAME, VAD_RATE } from '../src/bench/vad_core.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const VOICES = join(ROOT, 'stimuli', 'voices');
const ORT = '1.31.1';
const RATE = 48000, TICK = 128 / RATE, LEAD = 1;
const WAITS = [1.0, 1.5, 2.0];
const DELAYS = [0, 0.05, 0.1];          // unaccounted output + capture delay (bench: up to ~0.083 s)
const profile = detectorProfile({ detector: `silero_vad_v6.2.3/ort-${ORT}` });

async function detector() {
  const dir = pathToFileURL(join(ROOT, 'vendor', 'vad', `ort-${ORT}`)).href + '/';
  const ort = await import(`${dir}ort.wasm.min.mjs`);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = dir;
  const s = await ort.InferenceSession.create(readFileSync(join(ROOT, 'vendor/vad/silero-v6.2.3/silero_vad.onnx')), { executionProviders: ['wasm'] });
  const sr = new ort.Tensor('int64', BigInt64Array.from([BigInt(VAD_RATE)]), []);
  return async (y) => {
    let state = new ort.Tensor('float32', new Float32Array(256), [2, 1, 128]);
    const feed = new DetectorFeed({ profile, startFrame: 0, sampleRate: RATE, now: () => feed.frameTime(feed.frames),
      infer: async (f) => {
        const o = await s.run({ input: new ort.Tensor('float32', f, [1, SILERO_CONTEXT + SILERO_FRAME]), state, sr });
        state = o.stateN;
        return o.output.data[0];
      } });
    await feed.feed(y);
    if (feed.failed) throw new Error(JSON.stringify(feed.failed));
    return feed.segmenter.events;
  };
}

function samples(file) {
  const raw = readFileSync(file), at = raw.indexOf('data') + 8;
  if (raw.readUInt32LE(24) !== RATE || raw.readUInt16LE(22) !== 1 || raw.readUInt16LE(34) !== 16) throw new Error(`${file}: not 48 kHz mono 16-bit`);
  return Float32Array.from(new Int16Array(raw.buffer.slice(raw.byteOffset + at, raw.byteOffset + at + raw.readUInt32LE(at - 4))));
}

/** The events through the controller; true if it committed an encouragement. */
function commits(events, zero, wait, delay, answer = []) {
  const c = new QuestionTrialController({ trial_id: 'd1', story_id: 'S01', type: 'dialogue', threshold_s: wait,
    questions: ['Q1', 'Q2', 'Q3'], profile });
  const speech = [...events, ...answer].map((e) => ({ type: 'speech', t: e.confirmed_time + delay,
    event: { ...e, event_time: e.event_time + delay, confirmed_time: e.confirmed_time + delay } }));
  const end = zero + (answer.length ? 6 : 3.5);
  const batch = [{ type: 'start', t: 0 }, { type: 'story_ended', t: 0.5 }, ...speech, { type: 'question_ended', question: 1, t: zero, audible_end: zero }];
  for (let t = zero; t < end; t += TICK) batch.push({ type: 'tick', t });
  let yes = false;
  for (const e of batch.sort((a, b) => a.t - b.t)) if (c.handle([e]).some((a) => a.action === 'commit_prompt')) yes = true;
  return yes;
}

async function runSets(sets, db) {
  const detect = await detector(), out = [];
  for (const set of sets) {
    const { clips } = JSON.parse(readFileSync(join(VOICES, set, 'manifest.json'), 'utf8'));
    const r = { set, clips: 0, detected: 0, tail_max: -Infinity, false_invites: 0, control_missed: 0, runs: 0, examples: [] };
    for (const key of Object.keys(clips).filter((k) => /_Q[123]$/.test(k))) {
      const x = samples(join(VOICES, set, clips[key].file));
      const g = (10 ** (db / 20)) / Math.sqrt(x.reduce((s, a) => s + a * a, 0) / x.length);
      const y = new Float32Array(x.length + 2 * LEAD * RATE);
      for (let i = 0; i < x.length; i++) y[LEAD * RATE + i] = g * x[i];
      const events = await detect(y);
      const zero = LEAD + (clips[key].speech_span_s?.[1] ?? x.length / RATE);        // as runner.js
      r.clips++;
      if (events.length) r.detected++;
      const last = events.filter((e) => e.kind === 'speech_offset').at(-1);
      if (last) r.tail_max = Math.max(r.tail_max, last.event_time - zero);
      const answer = [{ kind: 'speech_onset', event_time: zero + 1, confirmed_time: zero + 1.1 },
        { kind: 'speech_offset', event_time: zero + 2.5, confirmed_time: zero + 2.66 }];
      for (const w of WAITS) for (const d of DELAYS) {
        r.runs++;
        if (commits(events, zero, w, d)) { r.false_invites++; if (r.examples.length < 3) r.examples.push(`${key}@${w}s+${d}`); }
        if (!commits(events, zero, w, d, answer)) r.control_missed++;
      }
    }
    out.push(r);
  }
  return out;
}

if (!isMainThread) {
  parentPort.postMessage(await runSets(workerData.sets, workerData.db));
  process.exit(0);
}
const arg = (n, d) => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : d; };
const db = Number(arg('--db', '-47'));
const all = arg('--sets', '')?.split(',').filter(Boolean);
const sets = all.length ? all : readdirSync(VOICES, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name).sort();
const jobs = Math.max(1, Math.min(Number(arg('--jobs', '4')), sets.length));
const parts = await Promise.all(Array.from({ length: jobs }, (_, j) => new Promise((ok, no) => {
  const w = new Worker(fileURLToPath(import.meta.url), { workerData: { sets: sets.filter((_, i) => i % jobs === j), db } });
  w.once('message', ok); w.once('error', no);
})));
const rows = parts.flat().sort((a, b) => a.set.localeCompare(b.set));
const sum = (k) => rows.reduce((s, r) => s + r[k], 0);
for (const r of rows) console.log(`${r.set}: ${r.clips} clips, detected ${r.detected}, longest tail ${r.tail_max.toFixed(3)} s, false invitations ${r.false_invites}/${r.runs}, control missed ${r.control_missed}${r.examples.length ? `  ${r.examples.join(' ')}` : ''}`);
const bad = sum('false_invites') + sum('control_missed');
console.log(`${db} dBFS, ${sum('clips')} clips: false invitations ${sum('false_invites')}/${sum('runs')}, control missed ${sum('control_missed')}: ${bad || !sum('clips') ? 'FAIL' : 'PASS'}`);
process.exit(bad || !sum('clips') ? 1 : 0);
