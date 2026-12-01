// iPad audio bench (goal.md 0.4, M1). Runs in Safari on the participant iPad,
// served by tools/bench_server.py over local HTTPS.
//
// The microphone opens only when the operator taps "Start audio and
// microphone", and closes on "Stop". No audio leaves the iPad: only the
// analysis below is posted to the server, never samples.
import {
  makeClick, CaptureBuffer, analyseTrials, verdict, eventProblems, CLICK_DEFAULTS,
} from './onset.js';

const $ = (id) => document.getElementById(id);
const token = new URLSearchParams(location.search).get('t') || '';

let ctx = null, stream = null, node = null, capture = null, basis = null;
let busy = false;
const events = [];

function log(text) {
  const line = `${new Date().toISOString().slice(11, 23)} ${text}`;
  $('log').textContent = line + '\n' + $('log').textContent;
}

function note(type, extra = {}) {
  events.push({ type, context_time: ctx ? ctx.currentTime : null,
    perf_ms: performance.now(), state: ctx ? ctx.state : null, ...extra });
  log(`${type}${ctx ? ` (context ${ctx.state}, t=${ctx.currentTime.toFixed(3)})` : ''}`);
}

document.addEventListener('visibilitychange', () => note('visibility_' + document.visibilityState));
window.addEventListener('pagehide', () => note('pagehide'));
window.addEventListener('pageshow', () => note('pageshow'));

function setMic(on) {
  $('mic').textContent = on ? 'MICROPHONE ON' : 'microphone off';
  $('mic').className = on ? 'on' : 'off';
  for (const id of ['clicksScheduled', 'clicksAtDeadline', 'capture', 'stop']) $(id).disabled = !on;
  $('start').disabled = on;
}

function environment() {
  const track = stream && stream.getAudioTracks()[0];
  return {
    user_agent: navigator.userAgent,
    page_time_iso: new Date().toISOString(),
    context: ctx && { sample_rate: ctx.sampleRate, base_latency_s: ctx.baseLatency ?? null,
      output_latency_s: ctx.outputLatency ?? null, state: ctx.state },
    track_settings: track ? track.getSettings() : null,
    track_state: track ? { ready_state: track.readyState, muted: track.muted } : null,
    supported_constraints: navigator.mediaDevices.getSupportedConstraints(),
    frame_basis: basis,
  };
}

async function startAudio() {
  // This tap is the user gesture Safari needs to start audio (goal.md 5).
  try {
    const c = new AudioContext({ latencyHint: 'interactive' });
    ctx = c;
    // Name the event from this context, not the global one, which Stop may
    // already have cleared; a close after Stop is then logged too (R16-F01).
    c.onstatechange = () => note('context_' + c.state);
    await ctx.resume();
    stream = await navigator.mediaDevices.getUserMedia({ audio: {
      echoCancellation: false, noiseSuppression: false, autoGainControl: false,
      channelCount: 1 } });
    const track = stream.getAudioTracks()[0];
    for (const ev of ['mute', 'unmute', 'ended']) track.addEventListener(ev, () => note('track_' + ev));
    await ctx.audioWorklet.addModule('capture-processor.js');
    const src = ctx.createMediaStreamSource(stream);
    node = new AudioWorkletNode(ctx, 'capture-processor',
      { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
    const sink = ctx.createGain();
    sink.gain.value = 0;                          // pull the worklet, play nothing
    src.connect(node).connect(sink).connect(ctx.destination);
    node.port.onmessage = (e) => {
      const { frame, samples } = e.data;
      basis = e.data.basis;
      if (!capture) return;
      capture.noteBasis(e.data.basis);
      // A quantum with no input is a hole on the timeline, never skipped
      // silently (R14-F01).
      if (samples) capture.push(frame, samples);
      else capture.markMissing(frame, 128);
    };
    note('audio_started');
    setMic(true);
    $('env').textContent = JSON.stringify(environment(), null, 1);
  } catch (err) {
    note('start_failed', { error: String(err) });
    await stopAudio();
  }
}

async function stopAudio() {
  // Allowed during a run: the run sees the context close and ends as a fault
  // with what it has (R14-F04). It never touches `capture` here.
  if (node) node.port.postMessage('stop');
  if (stream) stream.getTracks().forEach((t) => t.stop());
  const closing = ctx;
  ctx = stream = node = null;
  if (closing) await closing.close().catch(() => {});
  note('audio_stopped');
  setMic(false);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function running(c) {
  if (!c || ctx !== c || c.state !== 'running') {
    throw new Error(`audio context ${c && ctx === c ? c.state : 'stopped'}`);
  }
}

async function waitUntil(c, t) {
  for (;;) {
    running(c);
    const rem = t - c.currentTime;
    if (rem <= 0) return;
    await sleep(rem > 0.03 ? (rem - 0.02) * 1000 : 0);
  }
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

async function withWakeLock(fn) {
  let lock = null;
  try { lock = await navigator.wakeLock?.request('screen'); } catch { /* recorded below */ }
  note(lock ? 'wake_lock_held' : 'wake_lock_unavailable');
  try { return await fn(); } finally { lock?.release().catch(() => {}); }
}

/** Start a run: its own capture buffer and its own reference to the context,
 * so Stop mid-run cannot pull either out from under it. */
function beginRun(seconds) {
  const c = ctx;
  const cap = new CaptureBuffer(c.sampleRate, seconds);
  capture = cap;
  return { c, cap, t0: c.currentTime, p0: performance.now(), d0: Date.now(),
    firstEvent: events.length };
}

/** End a run: let the last worklet messages arrive, then measure coverage. */
async function endRun(run) {
  const { c, cap } = run;
  const endCtx = c.state === 'closed' ? null : c.currentTime;
  const endWall = performance.now(), endEpoch = Date.now();
  await sleep(150);                    // messages in flight from the audio thread
  if (capture === cap) capture = null;
  cap.finish();
  const contextS = (endCtx ?? run.t0) - run.t0;
  const wallS = (endWall - run.p0) / 1000;
  const epochS = (endEpoch - run.d0) / 1000;
  return {
    expect: { from: run.t0, to: endCtx ?? run.t0 },
    clock: { contextS, wallS, epochS },
    contextClosed: endCtx === null,
  };
}

/** What the operator typed for this run. The page cannot read the iPad's
 * volume, and on 2026-12-01 runs at different volumes could not be told
 * apart afterwards. A click run needs the volume; a capture records it. */
function operatorNote() {
  return { volume: $('volume').value.trim(), notes: $('notes').value.trim() };
}

async function runClicks(mode) {
  if (busy || !ctx) return;
  const operator = operatorNote();
  if (!operator.volume) {
    log('type the iPad volume first (for example 16/16); the run did not start');
    $('volume').focus();
    return;
  }
  busy = true;
  try {
    const n = Number($('trials').value) || 20;
    const run = beginRun(n * 1.0 + 6);
    const { c } = run;
    const sr = c.sampleRate;
    const trials = [];
    let fault = null;
    const clip = makeClick(sr);
    const buffer = c.createBuffer(1, clip.length, sr);
    buffer.copyToChannel(clip, 0);
    log(`clicks (${mode}): ${n} trials, about ${n + 2} s - keep the room quiet`);
    try {
      await withWakeLock(async () => {
        const base = c.currentTime + 0.8;
        for (let i = 0; i < n; i++) {
          const deadline = base + i * 1.0;
          const s = c.createBufferSource();
          s.buffer = buffer;
          s.connect(c.destination);
          // `when` is the argument actually passed to start(); the analysis
          // judges an early trigger from it (R14-F07). 0 means "now".
          let when;
          if (mode === 'scheduled') {
            await waitUntil(c, deadline - 0.1);
            when = deadline;
          } else {
            await waitUntil(c, deadline);
            when = 0;
          }
          running(c);
          const calledAt = c.currentTime;
          s.start(when);
          // A `when` already in the past (or 0) starts at the next quantum.
          const startAt = Math.max(when, calledAt);
          const ts = c.getOutputTimestamp ? c.getOutputTimestamp() : null;
          trials.push({ trial: i, deadline, calledAt, startAt, start_arg: when,
            output_timestamp: ts && { context_time: ts.contextTime, performance_time: ts.performanceTime } });
        }
        await waitUntil(c, base + (n - 1) * 1.0 + 0.8);
      });
    } catch (err) {
      fault = String(err);
      note('run_fault', { error: fault });
    }
    const cov = await endRun(run);
    const analysis = analyseTrials({ capture: run.cap, trials, requested: n,
      leadS: CLICK_DEFAULTS.lead, expect: cov.expect, clock: cov.clock });
    const problems = eventProblems(events.slice(run.firstEvent));
    const result = { kind: `ipad_clicks_${mode}`, operator,
      verdict: fault || problems.length ? 'FAIL' : verdict(analysis.checks), fault, problems,
      requested_trials: n,
      click: CLICK_DEFAULTS, environment: environment(), checks: analysis.checks,
      capture_integrity: analysis.integrity, coverage: cov, trials: analysis.rows,
      events: events.slice(run.firstEvent) };
    show(result);
    await post(result);
    clearVolume();
  } finally {
    busy = false;
  }
}

async function runCapture() {
  if (busy || !ctx) return;
  busy = true;
  try {
    const seconds = Number($('seconds').value) || 30;
    const run = beginRun(seconds + 5);
    log(`capture ${seconds} s: lock the screen or switch apps during it to test interruptions`);
    // Wall-clock wait on purpose: the context may stop advancing if Safari
    // suspends it, and that is what this run is looking for.
    await sleep(seconds * 1000);
    const cov = await endRun(run);
    const integ = run.cap.integrity({ expect: cov.expect, clock: cov.clock });
    const trackEnded = stream ? stream.getAudioTracks()[0].readyState === 'ended' : true;
    const problems = [...integ.problems, ...eventProblems(events.slice(run.firstEvent))];
    if (cov.contextClosed) problems.push('audio stopped during the run');
    if (trackEnded) problems.push('microphone track ended');
    if (run.cap.basis !== 'currentFrame') problems.push(`frame basis ${run.cap.basis}`);
    const result = {
      kind: 'ipad_capture', requested_s: seconds, operator: operatorNote(),
      verdict: problems.length ? 'FAIL' : 'PASS', problems,
      capture_integrity: integ, coverage: cov,
      note: 'the clock lag compares the audio clock with the page wall clock to '
        + 'detect suspension; it is not a calibrated drift measurement',
      environment: environment(), events: events.slice(run.firstEvent) };
    show(result);
    await post(result);
    clearVolume();                       // R19-F04: after every run
  } finally {
    busy = false;
  }
}

/** After each run the volume box is cleared, so the next run cannot reuse a
 * stale value by accident (R18-F07). */
function clearVolume() { $('volume').value = ''; }

function show(result) {
  const lines = [`${result.kind}: ${result.verdict}`];
  if (result.operator) lines.push(`volume noted: ${result.operator.volume || '(none)'}`
    + (result.operator.notes ? `; notes: ${result.operator.notes}` : ''));
  if (result.fault) lines.push(`fault: ${result.fault}`);
  if (result.problems?.length) lines.push(`problems: ${result.problems.join('; ')}`);
  for (const c of result.checks || []) lines.push(`- ${c.check}: ${c.status} - ${c.detail}`);
  lines.push(`capture: ${JSON.stringify(result.capture_integrity)}`);
  $('result').textContent = lines.join('\n');
}

$('start').onclick = startAudio;
$('stop').onclick = stopAudio;
$('clicksScheduled').onclick = () => runClicks('scheduled');
$('clicksAtDeadline').onclick = () => runClicks('at_deadline');
$('capture').onclick = runCapture;
setMic(false);
if (!token) log('no token in the address: results cannot be saved. Use the URL the server printed.');
if (!window.isSecureContext) log('not a secure context: the microphone will be refused. Use the https URL.');
