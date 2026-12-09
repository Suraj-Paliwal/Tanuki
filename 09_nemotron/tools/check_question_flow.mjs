// Synthetic end-to-end check of the question-based study (DEVELOPMENT_PLAN.md, 2026-12-09).
//
//   node tools/check_question_flow.mjs                  # practice, d1 (Stop in Q2), r1, Stop outside a story
//   node tools/check_question_flow.mjs --speech <wav>   # one dialogue story with speech on the fake microphone
//
// Starts a throwaway experiment server on 127.0.0.1 (plain HTTP, development tone clips, a temporary
// data root that is deleted afterwards) and drives the iPad page in headless Microsoft Edge with
// --mute-audio and Edge's fake media devices only: never a real microphone or camera. With --speech,
// the fake microphone plays the given WAV file in a loop (use synthesized speech with pauses, never a
// participant recording). Researcher actions go through the operator API. Prints what it saw and
// exits 1 on an error. Evidence for validation/question_flow_synthetic.md (R61-F06).
import { spawn } from 'node:child_process';
import { readFileSync, readdirSync, mkdtempSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const speechArg = process.argv.indexOf('--speech');
const SPEECH = speechArg > 0 ? process.argv[speechArg + 1] : null;
if (SPEECH && !existsSync(SPEECH)) { console.error(`no such file: ${SPEECH}`); process.exit(2); }
const EDGE = [process.env.BROWSER, 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].filter(Boolean).find((p) => existsSync(p));
if (!EDGE) { console.error('no Edge found; set BROWSER'); process.exit(2); }
const PORT = Number(process.env.PORT || 8099), DEVTOOLS = Number(process.env.DEVTOOLS_PORT || 9341);
const work = mkdtempSync(join(tmpdir(), 'tanuki-qflow-'));
const dataDir = join(work, 'data'), prof = join(work, 'profile');
const PY = `import sys, threading, time
from pathlib import Path
R = Path(sys.argv[1]); sys.path[:0] = [str(R), str(R / 'tools')]
import experiment_server as es, make_dev_stimuli
tmp = Path(sys.argv[2]); (tmp / 'stim').mkdir(parents=True, exist_ok=True); make_dev_stimuli.build(tmp / 'stim')
h = es.make_server(bind='127.0.0.1', port=int(sys.argv[3]), hosts=['127.0.0.1:' + sys.argv[3]], data_root=tmp / 'data',
                   op_token='OPTOKEN', quiet=True, stimuli_dir=tmp / 'stim')
threading.Thread(target=h.serve_forever, daemon=True).start()
print('ready', flush=True)
sys.stdin.read()
h.shutdown()`;
const server = spawn('python', ['-c', PY, ROOT, work, String(PORT)], { stdio: ['pipe', 'pipe', 'inherit'] });
await new Promise((ok, bad) => { server.stdout.on('data', (d) => { if (String(d).includes('ready')) ok(); }); server.on('exit', () => bad(new Error('server did not start'))); });
const BASE = `http://127.0.0.1:${PORT}`;
const H = { Host: `127.0.0.1:${PORT}`, Origin: BASE };
const raw = async (path, body) => {
  const r = await fetch(BASE + path, { method: body ? 'POST' : 'GET', headers: { ...H, Authorization: 'Bearer OPTOKEN', ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : undefined });
  return [r.status, await r.json()];
};
const op = async (path, body) => { const [s, j] = await raw(path, body); if (s !== 200) throw new Error(`${path}: ${s} ${j.error}`); return j; };
const SID = SPEECH ? 'Q02-S1' : 'Q01-S1';
const plan = SPEECH ? [{ trial_id: 'd1', story_id: 'S01', type: 'dialogue', threshold_s: 1.0 }] : [
  { trial_id: 'practice', story_id: 'P00', type: 'reference', practice: true },
  { trial_id: 'd1', story_id: 'S01', type: 'dialogue', threshold_s: 1.0 },
  { trial_id: 'r1', story_id: 'S07', type: 'reference' },
];
const out = [];
const say = (...a) => { const l = a.join(' '); out.push(l); console.log(l); };
let failed = false;
const setup = { participant_id: 'Q01', language: 'ja', consent: { confirmed: true, version: 'dev', audio: true, secondary_use: { analysis_data: true } } };
let [cs, cj] = await raw('/api/op/session', { session_id: 'Q-CAM', plan, setup: { ...setup, camera: { mode: 'record', failure_policy: 'stop_trial' } } });
say('camera record setup refused:', cs, cj.error);
[cs, cj] = await raw('/api/op/session', { session_id: 'Q-EN', plan, setup: { ...setup, language: 'en' } });
say('English setup refused:', cs, cj.error);
const s = await op('/api/op/session', { session_id: SID, plan, setup, avatar: 'existing' });
const b = spawn(EDGE, ['--headless=new', '--mute-audio', '--no-first-run',
  '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required',
  ...(SPEECH ? [`--use-file-for-fake-audio-capture=${SPEECH}`] : []),
  `--user-data-dir=${prof}`, `--remote-debugging-port=${DEVTOOLS}`, 'about:blank'], { stdio: 'ignore' });
let t; for (let i = 0; i < 50; i++) { try { t = await (await fetch(`http://127.0.0.1:${DEVTOOLS}/json`)).json(); break; } catch { await sleep(200); } }
const ws = new WebSocket(t.find((x) => x.type === 'page').webSocketDebuggerUrl); await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const pend = new Map(); const logs = [];
ws.addEventListener('message', (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); }
  if (d.method === 'Runtime.exceptionThrown') logs.push(JSON.stringify(d.params.exceptionDetails).slice(0, 300)); });
const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (e) => (await cdp('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true })).result?.result?.value;
const st = () => op(`/api/op/state?session_id=${SID}&after=-1`);
const until = async (what, fn, ms = 60000) => { const t0 = Date.now(); for (;;) { const v = await fn(); if (v) return v; if (Date.now() - t0 > ms) throw new Error(`timeout: ${what}`); await sleep(250); } };
const ui = () => ev(`JSON.stringify({ phase: document.getElementById('phase').textContent, btn: document.getElementById('endAnswer').textContent,
  shown: document.getElementById('answerBox').classList.contains('shown'), disabled: document.getElementById('endAnswer').disabled,
  stop: document.getElementById('stop').textContent + (document.getElementById('stop').disabled ? ' (disabled)' : ''),
  mic: document.getElementById('mic').textContent })`);
const answerOpen = (q) => until(`Q${q} open`, async () => (await st()).active?.answer?.question === q, 60000);
try {
  await cdp('Runtime.enable');
  await cdp('Page.enable');
  // Every getUserMedia call is logged: the camera must never be requested.
  await cdp('Page.addScriptToEvaluateOnNewDocument', { source: `window.__gum = []; const o = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = (c) => { window.__gum.push(JSON.stringify(c)); return o(c); };` });
  await cdp('Page.navigate', { url: s.ipad_url.replace('https:', 'http:') });
  await until('enable button', async () => ev(`!document.getElementById('enable').disabled`), 40000);
  say('camera elements on the page:', await ev(`['cam','preview','cameraBtn'].filter((x) => document.getElementById(x)).join(',') || 'none'`));
  await ev(`document.getElementById('enable').click(); 1`);
  await until('ipad ready', async () => (await st()).ipad_ready, 90000);
  say('ready UI:', await ui());
  if (!SPEECH) {
  // --- practice: instruction, then Q1 ended by the button before any speech (double tap), Q2 by the
  // researcher mark, a mark refused during question playback, Q3 by the button.
  await op('/api/op/action', { session_id: SID, kind: 'start_trial', trial_id: 'practice' });
  await until('practice started', async () => (await st()).active?.started);
  await sleep(1500);
  say('practice, story playing:', await ui());
  const [ms0, mj0] = await raw('/api/op/action', { session_id: SID, kind: 'completion_mark' });
  say('mark during the story:', ms0, mj0.error);
  await answerOpen(1);
  await sleep(300);
  say('practice Q1 open:', await ui());
  await ev(`document.getElementById('endAnswer').click(); document.getElementById('endAnswer').click(); 1`);
  await sleep(200);
  say('after double tap:', await ui());
  await answerOpen(2);
  say('Q2 open:', await ui());
  await op('/api/op/action', { session_id: SID, kind: 'completion_mark' });
  await sleep(400);
  const [ms1, mj1] = await raw('/api/op/action', { session_id: SID, kind: 'completion_mark' });
  say('second mark after Q2 closed:', ms1, mj1.error);
  await answerOpen(3);
  await sleep(1500);
  await ev(`document.getElementById('endAnswer').click(); 1`);
  await until('practice done', async () => (await st()).done.practice);
  await sleep(300);
  say('practice end UI:', await ui());
  let x = await st();
  say('practice:', x.done.practice.reason, '| questions', JSON.stringify(x.questions.practice));

  // --- d1: the participant's Stop during Q2.
  await until('practice saved', async () => { const y = await st(); return y.uploads[`practice/${y.done.practice.attempt_id}`]; }, 60000);
  await op('/api/op/action', { session_id: SID, kind: 'start_trial', trial_id: 'd1' });
  await answerOpen(1);
  await sleep(2500);
  await ev(`document.getElementById('endAnswer').click(); 1`);
  await answerOpen(2);
  await sleep(1000);
  say('d1 Q2 before Stop:', await ui());
  await ev(`document.getElementById('stop').click(); 1`);
  await until('d1 done', async () => (await st()).done.d1);
  x = await st();
  say('d1:', x.done.d1.reason, '| questions', JSON.stringify(x.questions.d1));
  await until('d1 capture closed', async () => !(await st()).mic_open, 30000);
  say('after the participant Stop:', await ui(), '| mic_open', (await st()).mic_open);

  // --- re-enable, r1 through three button taps.
  await until('enable again', async () => ev(`!document.getElementById('enable').disabled`), 30000);
  await ev(`document.getElementById('enable').click(); 1`);
  await until('ready again', async () => (await st()).ipad_ready, 90000);
  await op('/api/op/action', { session_id: SID, kind: 'start_trial', trial_id: 'r1' });
  for (let q = 1; q <= 3; q++) { await answerOpen(q); await sleep(1200); await ev(`document.getElementById('endAnswer').click(); 1`); }
  await until('r1 done', async () => (await st()).done.r1);
  x = await st();
  say('r1:', x.done.r1.reason, '| questions', JSON.stringify(x.questions.r1));
  await until('r1 saved', async () => { const y = await st(); return y.uploads[`r1/${y.done.r1.attempt_id}`]; }, 60000);

  // --- Stop outside a trial (researcher), then end the session.
  await op('/api/op/action', { session_id: SID, kind: 'stop' });
  await until('mic closed after the researcher Stop', async () => !(await st()).mic_open, 30000);
  say('researcher Stop outside a trial: mic_open', (await st()).mic_open, '| iPad status:', await ev(`document.getElementById('status').textContent`));
  await op('/api/op/action', { session_id: SID, kind: 'end_session' });
  await until('finished', async () => (await st()).finished, 30000);
  say('getUserMedia calls:', await ev(`window.__gum.join(' | ')`));

  } else {
  // --- d1 with speech on the fake microphone: every answer runs ~9 s, then End answer.
  await op('/api/op/action', { session_id: SID, kind: 'start_trial', trial_id: 'd1' });
  for (let q = 1; q <= 3; q++) {
    await answerOpen(q);
    await sleep(9000);
    say(`Q${q} after 9 s:`, await ui());
    await ev(`document.getElementById('endAnswer').click(); 1`);
  }
  await until('d1 done', async () => (await st()).done.d1);
  const x = await st();
  say('d1:', x.done.d1.reason, '| questions', JSON.stringify(x.questions.d1));
  await until('d1 saved', async () => { const y = await st(); return y.uploads[`d1/${y.done.d1.attempt_id}`]; }, 60000);
  await op('/api/op/action', { session_id: SID, kind: 'end_session' });
  await until('finished', async () => (await st()).finished, 30000);
  say('getUserMedia calls:', await ev(`window.__gum.join(' | ')`));
  }
  // --- the stored records
  const vdir = join(dataDir, SID, 'trials');
  for (const tr of readdirSync(vdir)) for (const at of readdirSync(`${vdir}/${tr}`)) {
    const f = `${vdir}/${tr}/${at}`;
    const rec = JSON.parse(readFileSync(`${f}/trial.json`, 'utf-8'));
    const tt = rec.trial;
    say(`  ${tr}/${at}: files ${readdirSync(f).join(',')}; protocol ${tt.protocol}; terminal ${tt.terminal?.reason}; upload complete ${rec.upload.upload_complete} continuous ${rec.upload.recording_continuous}`);
    for (const q of tt.questions) say(`     Q${q.index} ${q.question_id}: ${q.status} route=${q.end_route} first_speech=${q.first_speech?.toFixed?.(2)} answer_zero=${q.answer_zero?.toFixed?.(2)} candidates=${q.candidates.length} prompt=${q.prompt ? JSON.stringify(q.prompt) : 'no'}`);
    say(`     flags: ${[...new Set(tt.flags.map((f) => f.name + (f.question ? '@Q' + f.question : '')))].join(', ')}`);
    say(`     encouragement plays: ${tt.plays.filter((p) => p.clip === 'encouragement').map((p) => `${p.question_id} stopped=${p.stopped_at}`).join('; ')}`);
    say(`     plays: ${tt.plays.map((p) => p.clip + (p.question ? p.question : '')).join(' ')}; flags ${tt.flags.length}; faults ${JSON.stringify(tt.faults)}; camera ${JSON.stringify(tt.camera)}`);
  }
} catch (e) {
  say('ERROR', e.message); failed = true;
  try { const x = await st(); say('server notes:', x.notes.slice(-5).join(' / '), '| active', JSON.stringify(x.active), '| done', JSON.stringify(x.done)); } catch { /* ignore */ }
  try {
    const evs = readFileSync(join(dataDir, SID, 'events.jsonl'), 'utf-8').trim().split(String.fromCharCode(10)).map((l) => JSON.parse(l));
    say('last server events:', evs.slice(-8).map((e) => `${e.kind}:${e.event?.kind ?? e.action?.kind ?? ''}${e.event?.reason ? '/' + e.event.reason : ''}${e.event?.kind === 'trial_terminal' ? '' : ''}`).join(' '));
  } catch { /* ignore */ }
  say('iPad log tail:', (await ev(`document.getElementById('log').textContent.split('\n').slice(-14).join(' / ')`)) ?? '');
}
say('page exceptions:', logs.join(' | ').slice(0, 500) || 'none');
if (logs.length) failed = true;
b.kill();
server.stdin.end();
await sleep(1500);
if (process.env.KEEP) console.log(`kept: ${work}`);
else try { rmSync(work, { recursive: true, force: true }); } catch { /* the browser may still hold a file */ }
process.exit(failed ? 1 : 0);
