// Renders demo/out/tanuki_demo.mp4 from demo/out/timeline.json and demo.wav (build_audio.py first).
//   node demo/render.mjs            the video        node demo/render.mjs --stills   one picture per line
// Headless, muted Edge on this PC; frames are drawn in virtual time, so the result does not depend on speed.
import { spawn, spawnSync } from 'node:child_process';
import { createServer } from 'node:http';
import { readFile, mkdtemp, rm, mkdir, writeFile } from 'node:fs/promises';
import { existsSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname, extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = resolve(HERE, '..'), OUT = join(HERE, 'out');
const EDGE = ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].find(existsSync);
const T = JSON.parse(readFileSync(join(OUT, 'timeline.json'), 'utf8')), FPS = 30, WORKERS = 6;
const frames = Math.floor(T.duration * FPS), stills = process.argv.includes('--stills');
const MIME = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html', '.json': 'application/json', '.gltf': 'application/json', '.webp': 'image/webp', '.png': 'image/png' };
const srv = createServer(async (q, r) => { const p = resolve(ROOT, '.' + decodeURIComponent(new URL(q.url, 'http://x').pathname));
  if (!p.startsWith(ROOT + sep)) { r.writeHead(403); return r.end(); }
  try { const b = await readFile(p); r.writeHead(200, { 'Content-Type': MIME[extname(p)] ?? 'application/octet-stream' }); r.end(b); } catch { r.writeHead(404); r.end(); } });
await new Promise((ok) => srv.listen(0, '127.0.0.1', ok));
const work = await mkdtemp(join(tmpdir(), 'tanuki-demo-')), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const kids = [];
async function worker(w, want) {
  const port = 9360 + w;
  const b = spawn(EDGE, ['--headless=new', '--mute-audio', '--no-first-run', '--window-size=1920,1080', `--user-data-dir=${join(work, 'p' + w)}`, `--remote-debugging-port=${port}`, 'about:blank'], { stdio: 'ignore' });
  kids.push(b);
  let t; for (let i = 0; i < 100 && !t; i++) { try { t = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((x) => x.type === 'page'); } catch { await sleep(200); } }
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((r) => ws.addEventListener('open', r));
  let id = 0; const pend = new Map();
  ws.addEventListener('message', (m) => { const d = JSON.parse(m.data); if (d.id) { pend.get(d.id)?.(d); pend.delete(d.id); } if (d.method === 'Runtime.exceptionThrown') console.error(JSON.stringify(d.params.exceptionDetails).slice(0, 400)); });
  const cdp = (method, params = {}) => new Promise((r) => { pend.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
  await cdp('Runtime.enable'); await cdp('Page.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
  await cdp('Page.navigate', { url: `http://127.0.0.1:${srv.address().port}/demo/scene.html` });
  for (let i = 0; ; i++) { if ((await cdp('Runtime.evaluate', { expression: 'window.ready===true', returnByValue: true })).result?.result?.value) break; if (i > 200) throw new Error('scene did not load'); await sleep(150); }
  let n = 0;
  for (const f of want) {
    await cdp('Runtime.evaluate', { expression: `for(let i=${n};i<=${f};i++)step(i,${FPS})` }); n = f + 1;
    const s = await cdp('Page.captureScreenshot', { format: 'jpeg', quality: 93 });
    await writeFile(join(stills ? join(OUT, 'stills') : work, stills ? `${String(T.items.findLastIndex((x) => x.start <= f / FPS) + 1).padStart(2, '0')}.jpg` : `${String(f).padStart(6, '0')}.jpg`), Buffer.from(s.result.data, 'base64'));
  }
  ws.close(); b.kill();
}
try {
  if (stills) { await mkdir(join(OUT, 'stills'), { recursive: true }); await worker(0, T.items.map((i) => Math.floor((i.start + i.end) / 2 * FPS))); }
  else {
    const size = Math.ceil(frames / WORKERS), t0 = Date.now();
    await Promise.all(Array.from({ length: WORKERS }, (_, w) => worker(w, Array.from({ length: Math.min(size, frames - w * size) }, (_, i) => w * size + i))));
    const f = spawnSync('ffmpeg', ['-y', '-v', 'error', '-framerate', String(FPS), '-i', join(work, '%06d.jpg'), '-i', join(OUT, 'demo.wav'), '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', '-shortest', join(OUT, 'tanuki_demo.mp4')], { stdio: 'inherit' });
    if (f.status !== 0) throw new Error('ffmpeg failed');
    console.log(`${frames} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
  }
} finally { for (const b of kids) b.kill(); srv.close(); await sleep(800); await rm(work, { recursive: true, force: true, maxRetries: 5, retryDelay: 400 }).catch(() => console.error(`left ${work}`)); }
process.exit(0);
