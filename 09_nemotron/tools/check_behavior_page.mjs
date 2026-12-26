// The behaviour, scoring and replay pages on a recorded synthetic attempt, in headless Edge.
//
//   KEEP=1 node tools/check_question_flow.mjs --speech <synthetic wav>    # prints "kept: <folder>"
//   node tools/check_behavior_page.mjs <folder>/data [screenshot folder]
//
// Serves that data on 127.0.0.1 and works the pages as a reviewer would: mark speech from the
// player, set the encouragement, save, reopen, adjudicate, then export. Writes sheets and an export
// into the given folder: synthetic data only. Muted; no microphone or camera. Exits 1 on a failure.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DATA = resolve(process.argv[2] ?? ''), SHOTS = process.argv[3];
if (!process.argv[2] || !existsSync(DATA)) { console.error('usage: node tools/check_behavior_page.mjs <data root> [screenshots]'); process.exit(2); }
const EDGE = [process.env.BROWSER, 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].filter(Boolean).find((p) => existsSync(p));
if (!EDGE) { console.error('no Edge found; set BROWSER'); process.exit(2); }
const PORT = Number(process.env.PORT || 8103), DEVTOOLS = Number(process.env.DEVTOOLS_PORT || 9345);
const work = mkdtempSync(join(tmpdir(), 'tanuki-behavior-'));
const PY = `import sys, threading
from pathlib import Path
R = Path(sys.argv[1]); sys.path[:0] = [str(R), str(R / 'tools')]
import experiment_server as es, make_dev_stimuli
tmp = Path(sys.argv[2]); (tmp / 'stim').mkdir(); make_dev_stimuli.build(tmp / 'stim')
h = es.make_server(bind='127.0.0.1', port=int(sys.argv[3]), hosts=['127.0.0.1:' + sys.argv[3]], data_root=Path(sys.argv[4]),
                   op_token='OPTOKEN', quiet=True, stimuli_dir=tmp / 'stim')
threading.Thread(target=h.serve_forever, daemon=True).start()
print('ready', flush=True)
sys.stdin.read()
h.shutdown()`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const server = spawn('python', ['-c', PY, ROOT, work, String(PORT), DATA], { stdio: ['pipe', 'pipe', 'inherit'] });
await new Promise((ok, bad) => { server.stdout.on('data', (d) => { if (String(d).includes('ready')) ok(); }); server.on('exit', () => bad(new Error('server did not start'))); });
const b = spawn(EDGE, ['--headless=new', '--mute-audio', '--no-first-run', '--disable-sync', '--disable-features=msImplicitSignin', '--window-size=1280,1500', '--autoplay-policy=no-user-gesture-required',
  `--user-data-dir=${join(work, 'profile')}`, `--remote-debugging-port=${DEVTOOLS}`, 'about:blank'], { stdio: 'ignore' });
let failed = false;
const check = (ok, what) => { console.log(`${ok ? 'PASS' : 'FAIL'} ${what}`); if (!ok) failed = true; };
try {
  let t; for (let i = 0; i < 50 && !t; i++) { try { t = await (await fetch(`http://127.0.0.1:${DEVTOOLS}/json`)).json(); } catch { await sleep(200); } }
  const ws = new WebSocket(t.find((x) => x.type === 'page').webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener('open', r));
  let id = 0; const pend = new Map(), errors = [], dialogs = []; let loaded = null;
  ws.addEventListener('message', (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); }
    if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception?.description ?? d.params.exceptionDetails.text);
    if (d.method === 'Page.loadEventFired') loaded?.();
    if (d.method === 'Page.javascriptDialogOpening') { dialogs.push(d.params.message || d.params.type); cdp('Page.handleJavaScriptDialog', { accept: true }).catch(() => {}); } });
  const cdp = (method, params = {}) => new Promise((ok, no) => {
    const i = ++id, timer = setTimeout(() => { pend.delete(i); no(new Error(`no answer from the browser to ${method}`)); }, 15000);
    pend.set(i, (d) => { clearTimeout(timer); ok(d); });
    ws.send(JSON.stringify({ id: i, method, params }));
  });
  const ev = async (e) => { const r = (await cdp('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true })).result;
    if (r?.exceptionDetails) throw new Error(`${e.slice(0, 80)}: ${r.exceptionDetails.exception?.description}`); return r?.result?.value; };
  const until = async (what, e, ms = 20000) => { const t0 = Date.now(); while (!(await ev(e))) { if (Date.now() - t0 > ms) throw new Error(`timeout: ${what}`); await sleep(100); } };
  const shot = async (n) => { if (SHOTS) writeFileSync(join(SHOTS, `${n}.png`), Buffer.from((await cdp('Page.captureScreenshot', { captureBeyondViewport: false })).result.data, 'base64')); };
  /** Opens a page and waits until it has loaded: each navigation finishes before the next step. */
  const open = async (url) => { const done = new Promise((ok, no) => { loaded = ok; setTimeout(() => no(new Error(`${url} did not load`)), 15000).unref(); });
    await cdp('Page.navigate', { url }); await done; };
  const goto = async (page) => { await open('about:blank'); await open(`http://127.0.0.1:${PORT}/experiment/${page}.html#op=OPTOKEN`); };
  const HELP = `window.btn = (q, text) => [...document.querySelectorAll('.answer')[q - 1].querySelectorAll('button')].find((b) => b.textContent.startsWith(text)).click();
    window.pick = (q, label, value) => { const s = [...document.querySelectorAll('.answer')[q - 1].querySelectorAll('label')].find((l) => l.textContent.startsWith(label)).querySelector('select'); s.value = value; s.dispatchEvent(new Event('change')); };
    window.at = async (t) => { const a = document.querySelector('audio'); a.currentTime = t; await new Promise((r) => a.addEventListener('seeked', r, { once: true })); }; 1`;
  await cdp('Runtime.enable'); await cdp('Page.enable');

  await goto('behavior');
  await until('the list', `document.querySelectorAll('#list tr').length > 0`);
  await ev(`(() => { const r = document.getElementById('reviewer'); r.value = 'S1'; r.dispatchEvent(new Event('change')); document.querySelector('#list tr').click(); return 1; })()`);
  await until('three answers', `document.querySelectorAll('.answer').length === 3`);
  await until('the audio', `document.querySelector('audio').readyState >= 1`);
  await ev(HELP);
  check(await ev(`/Encouragement, from the record: audible at/.test(document.querySelector('.answer').textContent)`), 'the record\'s own status is shown');
  check(!(await ev(`/pause 1|threshold|1\\.0 s/.test(document.body.textContent)`)), 'the pause condition is not shown');
  // Q1 by hand: speech from 1.2 to 2.4 s into the answer's part of the file.
  const base = await ev(`(async () => { const h = document.querySelector('.answer h3 a'); h.click(); await new Promise((r) => document.querySelector('audio').addEventListener('seeked', r, { once: true })); return document.querySelector('audio').currentTime; })()`);
  await ev(`(async () => { await at(${base} + 1.2); btn(1, 'Speech starts'); await at(${base} + 2.4); btn(1, 'Speech ends'); return 1; })()`);
  check(await ev(`document.querySelectorAll('.answer')[0].querySelectorAll('.t').length === 1`), 'an interval is marked from the player');
  await ev(`btn(2, 'Copy the detector'); 1`);
  check(await ev(`document.querySelectorAll('.answer')[1].querySelectorAll('.t').length > 0 && !document.querySelectorAll('.answer')[1].querySelector('input[type=checkbox]').checked`), 'copied detections are not marked as checked');
  await ev(`(() => { document.querySelectorAll('.answer')[1].querySelector('input[type=checkbox]').click(); pick(2, 'On the recording', 'audible'); pick(2, 'Heard by', 'yes'); pick(2, 'How it went', 'answered'); return 1; })()`);
  await ev(`(async () => { await at(${base} + 2); btn(1, 'Add at this position'); return 1; })()`);
  await shot('behavior');
  // A half-marked interval is unsaved work and never moves to another reviewer's sheet (R70-F10).
  await ev(`btn(3, 'Speech starts'); 1`);
  await ev(`(() => { const r = document.getElementById('reviewer'); r.value = 'S2'; r.dispatchEvent(new Event('change')); return 1; })()`);
  check(await ev(`/unsaved entries are kept/.test(document.getElementById('msg').textContent)`), 'a half-marked interval counts as unsaved');
  await ev(`(() => { btn(3, 'Cancel'); const r = document.getElementById('reviewer'); r.value = 'S1'; r.dispatchEvent(new Event('change')); return 1; })()`);
  await ev(`document.getElementById('save').click()`);
  await until('saved', `/^Saved S1/.test(document.getElementById('msg').textContent)`);
  // The adjudicator starts from the saved sheet.
  await ev(`document.getElementById('adjudicate').click()`);
  check(await ev(`/Started from your sheet "S1"/.test(document.getElementById('msg').textContent)`), 'the adjudicator starts from their own sheet');
  await ev(`document.getElementById('save').click()`);
  await until('adjudicated', `/^Saved adjudicated/.test(document.getElementById('msg').textContent)`);
  await goto('behavior');
  check(!dialogs.length, `leaving after a save asks nothing${dialogs.length ? `: ${dialogs.join(', ')}` : ''}`);
  await until('the list again', `document.querySelectorAll('#list tr').length > 0`);
  await ev(`document.querySelector('#list tr').click()`);
  await until('reloaded', `/Loaded the saved sheet "S1"/.test(document.getElementById('msg').textContent)`);
  check(await ev(`document.querySelectorAll('.answer')[0].querySelectorAll('.t').length === 1`), 'a saved sheet opens as it was');

  await goto('score');
  await until('the scoring list', `document.querySelectorAll('#list tr').length > 0`);
  await ev(`document.querySelector('#list tr').click()`);
  await until('seven units', `document.querySelectorAll('#units tr').length === 7`);
  await ev(`[...document.querySelector('#units tr').querySelectorAll('button')].find((x) => x.textContent === 'Add detail').click()`);
  check(await ev(`document.querySelectorAll('#units tr')[0].textContent.match(/detail \\d: not marked/g).length === 2`), 'a compound unit starts with two details to mark');
  await ev(`document.getElementById('save').click()`);
  check(await ev(`/every detail needs/.test(document.getElementById('saveMsg').textContent)`), 'an unmarked detail is not saved');
  await shot('score');

  await goto('replay');
  await until('the replay', `/encouragement: audible/.test(document.getElementById('info').textContent)`, 60000);
  check(true, 'the replay shows each answer\'s encouragement status');
  const r = await (await fetch(`http://127.0.0.1:${PORT}/api/op/export`, { method: 'POST', body: '{}',
    headers: { Origin: `http://127.0.0.1:${PORT}`, Authorization: 'Bearer OPTOKEN', 'Content-Type': 'application/json' } })).json();
  const csv = r.folder ? readFileSync(join(r.folder, 'speech_behavior.csv'), 'utf8').trim().split(/\r?\n/) : [];
  check(csv.length >= 4 && r.files.includes('behavior_events.csv') && r.files.includes('behavior_summary.csv'), `the export has the behaviour tables (${r.folder ?? r.error})`);
  check(!errors.length, `no page exceptions${errors.length ? `: ${errors.join(' | ').slice(0, 400)}` : ''}`);
} catch (e) { check(false, e.message); }
b.kill(); server.stdin.end();
await sleep(1000);
try { rmSync(work, { recursive: true, force: true }); } catch { /* the browser may still hold a file */ }
process.exit(failed ? 1 : 0);
