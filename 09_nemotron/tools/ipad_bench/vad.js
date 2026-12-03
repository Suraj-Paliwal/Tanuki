// Speech-detector probe (M1-ipad-010): can each detector load and run in
// Safari on the iPad, and how long does each call take? No microphone: a
// deterministic synthetic 16 kHz signal (vad_core.probeSignal) is fed through
// the same framing the live bench will use. Results, including failures, are
// posted to the bench server.
//
// Each run has two parts:
//  - burst: every call back to back over the 30 s signal (cost per call);
//  - paced: one call per frame of audio, at the live pace, for 30 s (or
//    5 min in the soak run), recording how late each call starts. A leak or
//    throttling that builds up shows here, and a crash is caught by the
//    breadcrumb below.
// Outputs are compared with src/bench/vad_reference.json, computed under
// Node with the same pinned assets (tools/vad_reference.mjs).
import { Framer, toInt16, timingSummary, probeSignal, compareReference, VAD_RATE,
  SILERO_FRAME, SILERO_CONTEXT, TEN_HOP, PROBE_SECONDS } from './vad_core.js';

const params = new URLSearchParams(location.search);
const token = params.get('t') || '';
const ORT_VERSIONS = ['1.31.1', '1.22.0'];
const ortVersion = ORT_VERSIONS.includes(params.get('ort')) ? params.get('ort') : ORT_VERSIONS[0];
const WARMUP = 5;                 // first calls, reported separately
const CRUMB = 'vadProbeInProgress';

const $ = (id) => document.getElementById(id);
const log = (s) => { $('log').textContent += `${new Date().toISOString().slice(11, 23)} ${s}\n`; };
$('ortv').textContent = ortVersion;
const other = ORT_VERSIONS.find((v) => v !== ortVersion);
$('other').textContent = `Reload with ${other}`;
$('other').href = `?t=${encodeURIComponent(token)}&ort=${other}`;

const pageErrors = [];
addEventListener('error', (e) => pageErrors.push(`error: ${e.message}`));
addEventListener('unhandledrejection', (e) => pageErrors.push(`unhandled: ${e.reason}`));

// --- environment ------------------------------------------------------------

/** Smallest step performance.now() takes: below it, a single call's time
 * reads as 0 (R26-F06). */
function clockGranularityMs() {
  // Read until several ticks have been seen or 50 ms have passed, so a
  // coarse (1 ms) clock is measured rather than reported as null (R27-F03).
  // The read count is capped too: a frozen clock (as under a headless
  // browser's virtual time) must not hang the page.
  const t0 = performance.now();
  let min = Infinity, last = t0, ticks = 0;
  for (let reads = 0; ticks < 5 && performance.now() - t0 < 50 && reads < 5e6; reads++) {
    const t = performance.now();
    if (t > last) { min = Math.min(min, t - last); last = t; ticks++; }
  }
  return min === Infinity ? null : min;
}

/** WebAssembly SIMD, tested with a module that uses a v128 instruction. */
function simdSupported() {
  try {
    return WebAssembly.validate(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123,
      3, 2, 1, 0, 10, 10, 1, 8, 0, 65, 0, 253, 15, 253, 98, 11]));
  } catch { return false; }
}

function environment() {
  return {
    user_agent: navigator.userAgent, cross_origin_isolated: !!self.crossOriginIsolated,
    hardware_concurrency: navigator.hardwareConcurrency ?? null,
    wasm: typeof WebAssembly === 'object', wasm_simd: simdSupported(),
    clock_granularity_ms: clockGranularityMs(),
    page_time_iso: new Date().toISOString(), visibility: document.visibilityState,
  };
}

// --- screen and visibility (R27-F01) ------------------------------------------
// A locked screen or a hidden page throttles timers and can suspend the page,
// which would read as slow calls or a crash. The page holds a wake lock
// during a run and records every visibility change; a run during which the
// page was hidden does not PASS.

const events = [];
const noteEvent = (type, extra = {}) => events.push({ type, perf_ms: performance.now(),
  iso: new Date().toISOString(), visibility: document.visibilityState, ...extra });
// A page killed after being hidden leaves only its breadcrumb, so the
// breadcrumb records that the page was hidden, and when (R28-F01). A reload,
// a closed tab or a navigation also hides the page first and then fires
// `pagehide`, which is marked `unloaded` (R29-F03). Hidden without
// `unloaded`: the page was hidden (screen lock, app switch) and then killed.
// With `unloaded`: it was left or reloaded.
function markCrumb(extra) {
  try {
    const v = localStorage.getItem(CRUMB);
    if (v) localStorage.setItem(CRUMB, JSON.stringify({ ...JSON.parse(v), ...extra }));
  } catch { /* private mode */ }
}
document.addEventListener('visibilitychange', () => {
  noteEvent('visibilitychange');
  if (document.visibilityState === 'hidden') {
    markCrumb({ hidden_during_run: true, visibility: 'hidden', hidden_at_iso: new Date().toISOString() });
  }
});
addEventListener('pagehide', () => {
  noteEvent('pagehide');
  markCrumb({ unloaded: true, unloaded_at_iso: new Date().toISOString() });
});
addEventListener('pageshow', () => noteEvent('pageshow'));

async function withWakeLock(fn) {
  let lock = null;
  try { lock = await navigator.wakeLock?.request('screen'); } catch { /* recorded below */ }
  noteEvent(lock ? 'wake_lock_held' : 'wake_lock_unavailable');
  // The release this page asks for at the end is marked end_of_run; any other
  // release (Safari dropping the lock mid-run) fails the run (R28-F01).
  let ending = false;
  lock?.addEventListener?.('release', () => noteEvent('wake_lock_released', { end_of_run: ending }));
  try { return await fn(); } finally {
    ending = true;
    // Awaited, so the release event is in `events` before the run reads them.
    await lock?.release().catch(() => {});
  }
}

// --- crash breadcrumb (R26-F05) ---------------------------------------------
// If Safari kills the page (for example out of memory), nothing can be posted
// at the time. The stage reached is kept in localStorage and reported on the
// next load.

// Each stage rewrites the breadcrumb; the hidden and unloaded marks written
// by the event handlers below are carried over, so they survive later stages
// (R30-F02).
const CARRIED = ['hidden_during_run', 'hidden_at_iso', 'unloaded', 'unloaded_at_iso'];
function setCrumb(v) {
  try {
    const prev = JSON.parse(localStorage.getItem(CRUMB) || 'null');
    const keep = {};
    if (prev && typeof prev === 'object') for (const k of CARRIED) if (prev[k]) keep[k] = prev[k];
    localStorage.setItem(CRUMB, JSON.stringify({ ...v, ...keep }));
  } catch { /* private mode */ }
}
function clearCrumb() { try { localStorage.removeItem(CRUMB); } catch { /* ignore */ } }
function takeCrumb() {
  try { const v = localStorage.getItem(CRUMB); localStorage.removeItem(CRUMB); return v ? JSON.parse(v) : null; } catch { return null; }
}

async function post(result) {
  try {
    const r = await fetch(`/api/result?t=${encodeURIComponent(token)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(result) });
    log(r.ok ? `saved on the server as ${(await r.json()).saved}` : `server refused: ${r.status}`);
  } catch (err) {
    log(`could not reach the server: ${err}`);
  }
}

async function fetchOk(url, what) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${what}: HTTP ${r.status} for ${url}`);
  return r;
}

const yieldToPage = () => new Promise((r) => setTimeout(r, 0));
const sleepUntil = (tMs) => new Promise((r) => setTimeout(r, Math.max(0, tMs - performance.now())));

// --- timing and checks --------------------------------------------------------

function summarise(times, wallMs, budgetMs) {
  const steady = times.slice(WARMUP);
  return {
    warmup_calls_ms: times.slice(0, WARMUP),
    steady: timingSummary(steady, budgetMs),
    // Mean over the steady calls. Back to back (burst) it is accurate even
    // when the clock is too coarse to time a single call, because each call
    // starts at a random point in a clock tick and the rounding averages
    // out. Paced calls start from a timer, perhaps at the same point in the
    // tick each time, so their mean is only known to within one clock step
    // (R29-F01, R30-F01).
    steady_mean_ms: steady.length ? steady.reduce((a, b) => a + b, 0) / steady.length : null,
    all_calls: timingSummary(times, budgetMs),
    wall_ms: wallMs,
  };
}

function lateness(lates, budgetMs) {
  const s = timingSummary(lates, budgetMs);
  return { ...s, note: 'ms each call started after its scheduled time; over_budget = calls that started more than one frame late' };
}

let reference = null;
async function loadReference() {
  if (reference) return reference;
  reference = await (await fetchOk('./vad_reference.json', 'reference')).json();
  return reference;
}

// --- detectors ----------------------------------------------------------------
// Each loader returns { size, context, budgetMs, reset(), run(frame) -> prob,
// refKey }; `res.stage` is kept current for the breadcrumb and the result.

async function loadSilero(res) {
  res.stage = 'import'; setCrumb(res.crumb());
  let t0 = performance.now();
  const ort = await import(`./vendor/vad/ort-${ortVersion}/ort.wasm.min.mjs`);
  res.import_ms = performance.now() - t0;
  ort.env.wasm.numThreads = 1;                       // no SharedArrayBuffer needed
  ort.env.wasm.wasmPaths = new URL(`./vendor/vad/ort-${ortVersion}/`, location.href).href;
  res.stage = 'model fetch'; setCrumb(res.crumb());
  t0 = performance.now();
  const model = new Uint8Array(await (await fetchOk('./vendor/vad/silero-v6.2.3/silero_vad.onnx', 'model')).arrayBuffer());
  res.model_fetch_ms = performance.now() - t0;
  res.model_bytes = model.length;
  res.stage = 'session create'; setCrumb(res.crumb());
  t0 = performance.now();
  const session = await ort.InferenceSession.create(model, { executionProviders: ['wasm'] });
  res.session_create_ms = performance.now() - t0;
  res.io = { inputs: session.inputNames, outputs: session.outputNames };
  let state;
  const sr = new ort.Tensor('int64', BigInt64Array.from([BigInt(VAD_RATE)]), []);
  return {
    size: SILERO_FRAME, context: SILERO_CONTEXT, budgetMs: SILERO_FRAME / VAD_RATE * 1000,
    reset() { state = new ort.Tensor('float32', new Float32Array(2 * 128), [2, 1, 128]); },
    async run(data) {
      const out = await session.run({ input: new ort.Tensor('float32', data, [1, SILERO_CONTEXT + SILERO_FRAME]), state, sr });
      state = out.stateN;
      return out.output.data[0];
    },
    refKey: 'silero_v6_2_3',
  };
}

function cString(heap, ptr) {
  let s = '';
  for (let i = ptr; heap[i] && i < ptr + 64; i++) s += String.fromCharCode(heap[i]);
  return s;
}

async function loadTen(res) {
  res.stage = 'import'; setCrumb(res.crumb());
  let t0 = performance.now();
  const create = (await import('./vendor/vad/ten-vad-877d9cf/ten_vad.js')).default;
  res.import_ms = performance.now() - t0;
  res.stage = 'module create'; setCrumb(res.crumb());
  t0 = performance.now();
  const m = await create();
  res.module_create_ms = performance.now() - t0;
  // This build exports only the raw heap views (no getValue or
  // UTF8ToString, despite ten_vad.d.ts), so memory is read directly.
  const handlePtr = m._malloc(4), audioPtr = m._malloc(TEN_HOP * 2);
  const probPtr = m._malloc(4), flagPtr = m._malloc(4);
  res.version = cString(m.HEAPU8, m._ten_vad_get_version());
  let created = false;
  return {
    size: TEN_HOP, context: 0, budgetMs: TEN_HOP / VAD_RATE * 1000,
    reset() {
      if (created) m._ten_vad_destroy(handlePtr);
      if (m._ten_vad_create(handlePtr, TEN_HOP, 0.5) !== 0) throw new Error('ten_vad_create failed');
      created = true;
    },
    async run(data) {
      m.HEAP16.set(toInt16(data), audioPtr >> 1);
      const rc = m._ten_vad_process(m.HEAP32[handlePtr >> 2], audioPtr, TEN_HOP, probPtr, flagPtr);
      if (rc !== 0) throw new Error(`ten_vad_process returned ${rc}`);
      return m.HEAPF32[probPtr >> 2];
    },
    refKey: 'ten_vad_877d9cf',
  };
}

// --- one probe run ---------------------------------------------------------------

async function probe(name, load, pacedSeconds) {
  const res = { kind: 'ipad_vad_probe', detector: name,
    ort_version: name.startsWith('silero') ? ortVersion : null,
    paced_seconds: pacedSeconds, environment: environment(),
    status: 'FAIL', stage: 'start', errors: [] };
  Object.defineProperty(res, 'firstEvent', { enumerable: false, value: events.length });
  Object.defineProperty(res, 'crumb', { enumerable: false,
    value: () => ({ detector: res.detector, ort_version: res.ort_version, stage: res.stage,
      paced_seconds: pacedSeconds, at_iso: new Date().toISOString(),
      visibility: document.visibilityState,
      hidden_during_run: events.slice(res.firstEvent).some((e) => e.visibility === 'hidden') }) });
  setCrumb(res.crumb());
  try {
    res.stage = 'reference fetch';
    const ref = await loadReference();
    const det = await load(res);
    const refProbs = ref[det.refKey]?.probs || null;

    // Burst: back to back over the reference signal.
    res.stage = 'burst'; setCrumb(res.crumb());
    det.reset();
    const frames = new Framer(det.size, det.context).push(probeSignal(PROBE_SECONDS));
    const times = [], probs = [];
    const wall0 = performance.now();
    for (let i = 0; i < frames.length; i++) {
      const t0 = performance.now();
      probs.push(await det.run(frames[i].data));
      times.push(performance.now() - t0);
      if (i % 100 === 99) await yieldToPage();
    }
    res.burst = summarise(times, performance.now() - wall0, det.budgetMs);
    res.reference_check = compareReference(probs, refProbs);

    // Paced: one call per frame of audio, at the live pace.
    res.stage = 'paced'; setCrumb(res.crumb());
    det.reset();
    const pf = new Framer(det.size, det.context).push(probeSignal(pacedSeconds));
    const ptimes = [], lates = [], pprobs = [], perMinute = [];
    const start = performance.now() + 50;
    for (let i = 0; i < pf.length; i++) {
      const due = start + i * det.budgetMs;
      await sleepUntil(due);
      const t0 = performance.now();
      lates.push(t0 - due);
      pprobs.push(await det.run(pf[i].data));
      const dt = performance.now() - t0;
      ptimes.push(dt);
      const minute = Math.floor((i * det.budgetMs) / 60000);
      (perMinute[minute] ||= []).push(dt);
      if (i % 500 === 499) { res.stage = `paced ${Math.round(i * det.budgetMs / 1000)} s`; setCrumb(res.crumb()); }
    }
    res.paced = summarise(ptimes, performance.now() - start, det.budgetMs);
    res.paced.start_lateness = lateness(lates, det.budgetMs);
    res.paced.per_minute_mean_ms = perMinute.map((v) => v.reduce((a, b) => a + b, 0) / v.length);
    // The paced signal begins with the reference signal (same generator).
    res.paced_reference_check = compareReference(pprobs, refProbs);

    const ok = res.reference_check.status === 'PASS' && res.paced_reference_check.status === 'PASS';
    res.status = ok ? 'PASS' : 'FAIL';
    if (!ok) res.errors.push('outputs differ from the Node reference');
    res.stage = 'done';
  } catch (err) {
    res.errors.push(String(err && err.stack ? err.stack : err));
  }
  res.page_errors = [...pageErrors];
  clearCrumb();
  return res;
}

function show(res) {
  const f = (v) => (v === null || v === undefined ? '-' : v.toFixed(3));
  const lines = [`${res.detector}${res.ort_version ? ` (ONNX Runtime ${res.ort_version})` : ''}: ${res.status}${res.status === 'PASS' ? '' : ` at "${res.stage}"`}`];
  lines.push(`clock step ${f(res.environment.clock_granularity_ms)} ms; SIMD ${res.environment.wasm_simd}`);
  for (const part of ['burst', 'paced']) {
    const p = res[part];
    if (!p || !p.steady.n) continue;
    lines.push(`${part}: ${p.steady.n} calls of ${p.steady.budget_ms} ms audio: mean ${f(p.steady_mean_ms)} ms, median ${f(p.steady.median_ms)}, p95 ${f(p.steady.p95_ms)}, max ${f(p.steady.max_ms)}; over budget ${p.steady.over_budget}; first ${WARMUP} calls ${p.warmup_calls_ms.map(f).join(', ')} ms`);
  }
  if (res.paced) lines.push(`paced start lateness: median ${f(res.paced.start_lateness.median_ms)} ms, max ${f(res.paced.start_lateness.max_ms)} ms`);
  if (res.reference_check) lines.push(`outputs vs reference: ${res.reference_check.status} (max difference ${res.reference_check.max_abs_diff?.toExponential(1)})`);
  for (const e of res.errors) lines.push(`error: ${e}`);
  for (const w of res.warnings || []) lines.push(`warning: ${w}`);
  $('out').textContent = lines.join('\n');
  $('out').className = res.status === 'PASS' ? '' : 'bad';
}

async function run(name, load, pacedSeconds) {
  for (const b of document.querySelectorAll('button')) b.disabled = true;
  log(`${name}: running (${pacedSeconds} s paced)`);
  $('out').textContent = 'running...';
  const firstEvent = events.length;
  const res = await withWakeLock(() => probe(name, load, pacedSeconds));
  // Everything from the wake-lock request to the end of the run. Safari
  // releases the lock when the page is hidden, so a hidden page is the test.
  res.events = events.slice(firstEvent);
  if (res.events.some((e) => e.type === 'pagehide' || e.visibility === 'hidden')) {
    if (res.status === 'PASS') res.status = 'FAIL';
    res.errors.push('the page was hidden during the run');
  }
  if (res.events.some((e) => e.type === 'wake_lock_released' && !e.end_of_run)) {
    if (res.status === 'PASS') res.status = 'FAIL';
    res.errors.push('the screen wake lock was released before the run ended');
  }
  // Without a wake lock the run can still be valid: a screen lock hides the
  // page, which fails it above. So this is a visible warning, not a failure
  // (R29-F02).
  res.warnings = res.events.some((e) => e.type === 'wake_lock_unavailable')
    ? ['no screen wake lock: the screen could lock during the run; check Auto-Lock is Never'] : [];
  show(res);
  log(`${name}: ${res.status}`);
  await post(res);
  for (const b of document.querySelectorAll('button')) b.disabled = false;
}

$('silero').onclick = () => run('silero_vad_v6.2.3', loadSilero, PROBE_SECONDS);
$('ten').onclick = () => run('ten_vad_877d9cf', loadTen, PROBE_SECONDS);
$('soak').onclick = () => run('silero_vad_v6.2.3', loadSilero, 300);

const crumb = takeCrumb();
if (crumb) {
  log(`the previous run did not finish: ${crumb.detector} at "${crumb.stage}"; reporting it`);
  post({ kind: 'ipad_vad_probe', status: 'INTERRUPTED', detector: crumb.detector,
    ort_version: crumb.ort_version, previous_run: crumb, environment: environment() });
}
log(`page ready; ONNX Runtime ${ortVersion}; crossOriginIsolated ${!!self.crossOriginIsolated}`);
// ?auto=1 runs both probes after load: fewer taps on the iPad, and lets a
// headless browser check the page end to end.
if (params.get('auto') === '1') {
  (async () => {
    await run('silero_vad_v6.2.3', loadSilero, PROBE_SECONDS);
    await run('ten_vad_877d9cf', loadTen, PROBE_SECONDS);
    log('auto: done');
  })();
}
