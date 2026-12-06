// Checks that Boy's teeth, gums and tongue show only through the open mouth, never over
// the lips, across openings, vowels, mixes and small head turns (R43-F01). Renders
// tools/check_mouth_inside.html in a headless, muted Edge or Chrome on this PC and fails
// (exit 1) if any pose draws more than LEAK_PX pixels of the inside over skin, leaves more
// than LEAK_PX pixels of the open mouth without it, a closed mouth shows any inside, or a
// wide-open mouth shows almost none. The reference is the head's own gap faces (R44-F01).
// The view is a 3.2x close-up of the mouth (about 150 px wide), so LEAK_PX = 12 is about
// 1 px at the iPad's framing; small head turns reach up to 11 px (R44), and the defect
// this guards against (R43-F01) drew 451-1,799 px.
//
//   node tools/check_mouth_inside.mjs            (needs model/boy/, see SETUP.md)
//   BROWSER=<path to msedge.exe or chrome.exe> node tools/check_mouth_inside.mjs
//
// Local only: a static server on 127.0.0.1 (random port) and a browser with a temporary
// profile, both stopped at the end. No audio is played (--mute-audio); no microphone.
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const LEAK_PX = 12;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.gltf': 'model/gltf+json',
  '.bin': 'application/octet-stream', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
const BROWSERS = [process.env.BROWSER,
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'].filter(Boolean);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const exe = BROWSERS.find((p) => existsSync(p));
if (!exe) { console.error('no Edge or Chrome found; set BROWSER'); process.exit(2); }
if (!existsSync(join(ROOT, 'model', 'boy', 'tanuki_boy.gltf'))) { console.error("model/boy/ is missing (see SETUP.md)"); process.exit(2); }

const server = createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const file = normalize(join(ROOT, path === '/' ? 'tools/check_mouth_inside.html' : path));
  if (!file.startsWith(ROOT) || !existsSync(file)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream' });
  res.end(readFileSync(file));
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const url = `http://127.0.0.1:${server.address().port}/tools/check_mouth_inside.html`;

const profile = mkdtempSync(join(tmpdir(), 'tanuki-mouth-check-'));
const browser = spawn(exe, ['--headless=new', '--mute-audio', '--enable-unsafe-swiftshader', '--use-angle=swiftshader',
  '--no-first-run', '--no-default-browser-check', `--user-data-dir=${profile}`, '--remote-debugging-port=0', 'about:blank'],
{ stdio: 'ignore' });
let code = 1;
try {
  let port;
  for (let i = 0; i < 100 && !port; i++) {
    try { port = readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0].trim(); } catch { await sleep(100); }
  }
  if (!port) throw new Error('the browser did not start');
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const ws = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener('open', r));
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } });
  const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await cdp('Page.navigate', { url });
  const evaluate = async (expr) => (await cdp('Runtime.evaluate', { expression: expr, returnByValue: true })).result?.result?.value;
  for (let i = 0; i < 1500 && (await evaluate('document.title')) !== 'done'; i++) await sleep(200);
  const R = JSON.parse(await evaluate('JSON.stringify(window.R ?? null)') ?? 'null');
  ws.close();
  if (!R) throw new Error('the check page did not finish');
  const problems = [...R.errors];
  for (const row of R.rows) {
    const tag = `${row.pose}${row.rot.some(Boolean) ? ` turned ${row.rot.join(',')}` : ''}`;
    console.log(`${tag.padEnd(40)} inside ${String(row.inside_px).padStart(6)} px   over skin ${row.leak_px} px   missing ${row.missing_px} px`);
    if (row.leak_px > LEAK_PX) problems.push(`${tag}: ${row.leak_px} px of the inside over skin (limit ${LEAK_PX})`);
    if (row.missing_px > LEAK_PX) problems.push(`${tag}: ${row.missing_px} px of open mouth without the inside (limit ${LEAK_PX})`);
    if (row.pose === 'closed' && row.inside_px > 0) problems.push('closed: the inside shows');
    if (row.pose === 'A1' && row.inside_px < 1000) problems.push(`${tag}: wide open but only ${row.inside_px} px of the inside`);
  }
  if (!R.rows.length) problems.push('no poses were checked');
  console.log(problems.length ? `FAIL\n- ${problems.join('\n- ')}` : `PASS: ${R.rows.length} poses, none with over ${LEAK_PX} px over skin or missing`);
  code = problems.length ? 1 : 0;
} catch (e) {
  console.error(`FAIL: ${e.message}`);
} finally {
  browser.kill();
  server.close();
  await sleep(800);
  try { rmSync(profile, { recursive: true, force: true }); } catch { /* the browser may still hold a file */ }
}
process.exit(code);
