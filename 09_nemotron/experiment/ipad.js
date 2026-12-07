// Participant iPad page: the trial controller (goal.md sections 5-7, 9-10).
//
// Wiring, all on the page's one AudioContext clock:
//   microphone -> capture worklet -> CaptureTimeline -> Chunker -> upload queue
//                                  -> DetectorFeed (Silero) -> TrialRunner
//   TrialRunner actions -> AudioBufferSource playback (story, instruction,
//                          encouragement) and Stop
//   researcher actions (server long-poll) -> TrialRunner
//
//   the same playback -> the Tanuki's mouth (avatar_view.js), on that clock
//
// The microphone opens only when someone taps "Turn on microphone and sound"
// on this iPad; the page then shows "Microphone on" for as long as it is
// open. Capture runs from then on, but audio is kept and uploaded only during
// a trial attempt.
//
// Every timing decision is the runner's, on the audio clock. The network
// carries researcher actions and uploads only, and its loss during a trial is
// a fault (goal.md section 9).
import { detectorProfile, validateDetectorProfile } from '../src/experiment/pause.js';
import { CaptureTimeline, DetectorFeed, Chunker, CaptureWatchdog } from '../src/experiment/capture.js';
import { TrialRunner } from '../src/experiment/runner.js';
import { UploadQueue, float32Bytes } from '../src/experiment/upload.js';
import { SILERO_FRAME, SILERO_CONTEXT, VAD_RATE } from '../src/bench/vad_core.js';
import { createAvatarView } from './avatar_view.js';
import { displayRefusal } from '../src/experiment/avatar.js';
import { AttemptVideo, pickType, cameraLabel } from '../src/experiment/video.js';

const ORT_VERSION = '1.31.1';
const DETECTOR = `silero_vad_v6.2.3/ort-${ORT_VERSION}`;
const PROFILE = detectorProfile({ detector: DETECTOR });
const THRESHOLDS = [0.5, 1.0, 2.0];            // goal.md: the study's candidate thresholds
validateDetectorProfile(PROFILE, THRESHOLDS, { decisionBudgetS: 0.05 });
const TAIL_S = 0.5;                            // recording kept after the terminal event
const POLL_TIMEOUT_MS = 25000;                 // server long-poll is 15 s
const CONNECTION_FAULT_AFTER_MS = 4000;        // a failed poll this long into an attempt is a fault
const HEARTBEAT_MS = 2000;                     // during an attempt (goal.md section 9: no unsupervised trial)
const HEARTBEAT_TIMEOUT_MS = 4000;             // a heartbeat not answered in this time is a connection fault

const $ = (id) => document.getElementById(id);
const log = (s) => { $('log').textContent += `${new Date().toISOString().slice(11, 23)} ${s}\n`; };
const setStatus = (s) => { $('status').textContent = s; $('quiet').textContent = s; };

// The capability travels in the URL fragment (never sent to a server or a
// Referer); it is kept for this tab so a reload can reconnect, then removed
// from the address bar.
const capFromHash = new URLSearchParams(location.hash.slice(1)).get('cap');
if (capFromHash) { sessionStorage.setItem('ipadCap', capFromHash); history.replaceState(null, '', location.pathname); }
const CAP = sessionStorage.getItem('ipadCap') || '';
const INSTANCE = 'p' + Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, '0')).join('');

async function api(path, { method = 'GET', json, body, headers = {}, timeoutMs = 15000 } = {}) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const res = await fetch(path, {
      method, signal: ctl.signal, cache: 'no-store',
      headers: { 'X-Ipad-Capability': CAP, ...(json ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: json ? JSON.stringify(json) : body,
    });
    const text = await res.text();
    let data; try { data = JSON.parse(text); } catch { data = { error: text }; }
    if (!res.ok) throw Object.assign(new Error(data.error || `HTTP ${res.status}`), { status: res.status });
    return data;
  } finally { clearTimeout(timer); }
}

// --- page storage for chunks (IndexedDB) -------------------------------------------

function openDb(name = 'tanuki-chunks') {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(name, 1);
    r.onupgradeneeded = () => r.result.createObjectStore('chunks');
    // A fixed version-1 open is never "blocked"; a stuck open is bounded instead (R39-F03).
    let late = false;
    const timer = setTimeout(() => { late = true; reject(new Error('the iPad storage did not open within 10 s; close the other Tanuki tabs and reload')); }, 10000);
    r.onsuccess = () => { clearTimeout(timer); if (late) r.result.close(); else resolve(r.result); };
    r.onerror = () => { clearTimeout(timer); reject(r.error); };
  });
}

class IdbStore {
  constructor(db) { this.db = db; }
  tx(mode, fn) {
    return new Promise((resolve, reject) => {
      const t = this.db.transaction('chunks', mode);
      const out = fn(t.objectStore('chunks'));
      t.oncomplete = () => resolve(out?.result);
      t.onerror = () => reject(t.error);
      t.onabort = () => reject(t.error);
    });
  }
  put(k, v) { return this.tx('readwrite', (s) => s.put(v, k)); }
  delete(k) { return this.tx('readwrite', (s) => s.delete(k)); }
  async list() {
    const keys = await this.tx('readonly', (s) => s.getAllKeys());
    const vals = await this.tx('readonly', (s) => s.getAll());
    return keys.map((key, i) => ({ key, value: vals[i] }));   // keys come sorted
  }
}

async function sendChunk(c) {
  const q = new URLSearchParams({ trial_id: c.trial_id, attempt_id: c.attempt_id, seq: c.seq,
    start_frame: c.start_frame, sample_rate: c.sample_rate, instance: INSTANCE });
  try {
    await api(`/api/ipad/chunk?${q}`, { method: 'PUT', body: float32Bytes(c.samples),
      headers: { 'Content-Type': 'application/octet-stream' } });
    return { ok: true };
  } catch (e) {
    // A 4xx other than a timeout, rate limit or a lost claim will not change
    // on retry: the queue marks the chunk refused and moves on (R32-F08).
    const permanent = e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429
      && !/does not control/.test(e.message);
    return { ok: false, error: e.message, permanent };
  }
}

/** One piece of an attempt's camera recording (saved-video mode only). */
async function sendVideo(c) {
  const q = new URLSearchParams({ trial_id: c.trial_id, attempt_id: c.attempt_id, seq: c.seq,
    t_clock: c.t_clock ?? '', instance: INSTANCE });
  try {
    await api(`/api/ipad/video?${q}`, { method: 'PUT', body: c.bytes, headers: { 'Content-Type': c.mime } });
    return { ok: true };
  } catch (e) {
    const permanent = e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429
      && !/does not control/.test(e.message);
    return { ok: false, error: e.message, permanent };
  }
}

// --- state ------------------------------------------------------------------------

let session = null;
let manifest = null;
let queue = null;
let ctx = null, stream = null, workletNode = null;
let detector = null;            // { reset(), run(frame) }
const buffers = {};             // clip key -> AudioBuffer
const tracks = {};              // clip key -> lip-sync track (absent: the mouth stays at rest)
let view = null;                // the Tanuki (avatar_view.js)
let avatarLoading = null;       // its load, started at boot; audio is ready only once it has loaded
let audioInfo = null;
let attempt = null;             // the current trial attempt
let ready = false;              // audio, detector and every clip loaded (R32-F02)
let lastAction = 0;
const playing = new Set();
// The camera (ui/ux.md 3; decisions.md D13): its own tap, its own label. mode from the
// session setup: off, preview (on this iPad only, never sent or stored) or record.
const cam = { mode: 'off', stream: null, fault: null, policy: null };
let videoQueue = null;
let claimed = false;            // this page controls the session: its reports are accepted

/** Recording video is true only while the current attempt's recorder runs (R57-F03). */
function videoRecording() {
  return Boolean(attempt?.video && !attempt.videoStopped && attempt.video.rec?.state === 'recording' && cam.stream);
}

function showCamera() {
  const el = $('cam');
  const recording = videoRecording();
  el.hidden = cam.mode === 'off';
  el.textContent = cameraLabel(cam.mode, { on: Boolean(cam.stream), recording, fault: cam.fault });
  el.className = recording ? 'pill rec' : cam.fault ? 'pill bad' : 'pill';
  $('cameraBtn').hidden = cam.mode === 'off' || Boolean(cam.stream);
  $('preview').hidden = !cam.stream;
}

function closeCamera(reason = 'closed') {
  const was = Boolean(cam.stream);
  cam.stream?.getTracks().forEach((t) => t.stop());
  cam.stream = null;
  $('preview').srcObject = null;
  showCamera();
  if (was && claimed) reportReliably({ kind: 'camera_off', reason });   // the researcher page follows (R57-F05)
}

/** The microphone pill says what is true: off, open, or keeping audio for a trial. */
function showMic() {
  const m = $('mic');
  m.classList.toggle('on', Boolean(stream));
  const rec = Boolean(attempt && !attempt.closing && stream);
  m.classList.toggle('rec', rec);
  m.textContent = rec ? '● 録音中 · Recording' : 'マイク オン · Microphone on';
}

// Every report carries this page's own sequence number, so the server applies state reports
// (microphone, camera) in the order they happened, however they arrive (R58-F02).
let reportSeq = 0;
const report = (event) => api('/api/ipad/event', { method: 'POST', json: { instance: INSTANCE, event: { ...event, seq: ++reportSeq } } })
  .catch((e) => log(`report ${event.kind} failed: ${e.message}`));

/** A state report the researcher page depends on (capture closed, a Stop, the end): retried
 * until the server has it, so an offline moment never leaves the page showing a microphone
 * as open (R57-F01, F05). Gives up only when another page controls the session. */
async function reportReliably(event) {
  event = { ...event, seq: ++reportSeq };
  for (let i = 0; i < 120; i++) {
    try { return await api('/api/ipad/event', { method: 'POST', json: { instance: INSTANCE, event } }); } catch (e) {
      if (/does not control/.test(e.message) || e.status === 400) { log(`report ${event.kind} refused: ${e.message}`); return null; }
      await new Promise((r) => setTimeout(r, Math.min(5000, 500 * (i + 1))));
    }
  }
  log(`report ${event.kind} given up after 120 tries`);
  return null;
}

// --- detector -----------------------------------------------------------------------

async function loadDetector() {
  const ort = await import(`./vendor/vad/ort-${ORT_VERSION}/ort.wasm.min.mjs`);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = new URL(`./vendor/vad/ort-${ORT_VERSION}/`, location.href).href;
  const res = await fetch('./vendor/vad/silero-v6.2.3/silero_vad.onnx');
  if (!res.ok) throw new Error(`model: HTTP ${res.status}`);
  const model = new Uint8Array(await res.arrayBuffer());
  const s = await ort.InferenceSession.create(model, { executionProviders: ['wasm'] });
  const sr = new ort.Tensor('int64', BigInt64Array.from([BigInt(VAD_RATE)]), []);
  let state;
  return {
    reset() { state = new ort.Tensor('float32', new Float32Array(2 * 128), [2, 1, 128]); },
    async run(data) {
      const out = await s.run({ input: new ort.Tensor('float32', data, [1, SILERO_CONTEXT + SILERO_FRAME]), state, sr });
      state = out.stateN;
      return out.output.data[0];
    },
  };
}

// --- stimuli ----------------------------------------------------------------------------

async function sha256Hex(buf) {
  const d = await crypto.subtle.digest('SHA-256', buf);
  return Array.from(new Uint8Array(d), (b) => b.toString(16).padStart(2, '0')).join('');
}

async function loadClips() {
  for (const [key, clip] of Object.entries(manifest.clips)) {
    const res = await fetch(`/stimuli/${encodeURIComponent(clip.file)}`, { headers: { 'X-Ipad-Capability': CAP } });
    if (!res.ok) throw new Error(`${clip.file}: HTTP ${res.status}`);
    const bytes = await res.arrayBuffer();
    // Hash-checked on the iPad (goal.md section 5), before decoding.
    if (await sha256Hex(bytes) !== clip.sha256) throw new Error(`${clip.file}: SHA-256 does not match the manifest`);
    buffers[key] = await ctx.decodeAudioData(bytes);
    if (clip.track) {
      const tr = await fetch(`/stimuli/${encodeURIComponent(clip.track)}`, { headers: { 'X-Ipad-Capability': CAP } });
      if (!tr.ok) throw new Error(`${clip.track}: HTTP ${tr.status}`);
      const tb = await tr.arrayBuffer();
      if (await sha256Hex(tb) !== clip.track_sha256) throw new Error(`${clip.track}: SHA-256 does not match the manifest`);
      tracks[key] = JSON.parse(new TextDecoder().decode(tb));
    }
  }
}

function clipKey(clip, storyId) {
  if (clip === 'story') return manifest.stories[storyId] ?? manifest.stories['*'];
  return manifest[clip];
}

// --- audio port for the runner ------------------------------------------------------

function outputDelay() {
  if (typeof ctx.outputLatency === 'number' && ctx.outputLatency > 0) return ctx.outputLatency;
  return typeof ctx.baseLatency === 'number' ? ctx.baseLatency : 0;
}

function audioPort(storyId) {
  return {
    now: () => ctx.currentTime,
    outputDelay,
    inputLatency: () => audioInfo?.track_settings?.latency ?? null,
    play(clip, when) {
      const key = clipKey(clip, storyId);
      const buf = buffers[key];
      if (!buf) throw new Error(`no clip for ${clip}`);
      const src = ctx.createBufferSource();
      src.buffer = buf;
      src.connect(ctx.destination);
      src.onended = () => playing.delete(src);
      src.start(when);
      playing.add(src);
      // The mouth reads the same clock: seconds into the clip as heard.
      const heardAt = when + outputDelay();
      view?.speak(tracks[key] ?? null, () => ctx.currentTime - heardAt);
      return { start: when, end: when + buf.duration };
    },
    stopAll(t) {
      for (const s of playing) { try { s.stop(); } catch { /* already stopped */ } }
      playing.clear();
      view?.quiet();
      log(`output stopped at ${t.toFixed(3)}`);
    },
    clipInfo(clip) {
      const key = clipKey(clip, storyId);
      return { key, ...manifest.clips[key], buffer_duration_s: buffers[key]?.duration ?? null,
        mouth_track: tracks[key] ? 'played' : 'none' };
    },
  };
}

// --- attempts ---------------------------------------------------------------------------

let onBreak = false;            // a break between trials (researcher's Start/End break)
let finished = false;           // the researcher ended the session: capture closed, nothing restarts
let enablingAudio = false;
const BREAK_TEXT = '休憩中です。ゆっくりお休みください';
const PHASE_TEXT = { STORY: 'お話を聞いてください', INSTRUCTION: 'お話を聞いてください',
  AWAITING_SPEECH: 'どうぞ、お話しください', RECALL: 'どうぞ、お話しください',
  FINALIZING: 'ありがとうございました', REVIEW: 'ありがとうございました' };

/** Phase text and a `data-phase` hook for the layout. The same in every
 * condition: no timer, no condition label (goal.md section 9). */
function showPhase() {
  const st = attempt ? attempt.runner.state : null;
  if (finished) {
    document.body.dataset.phase = 'FINISHED';
    $('phase').textContent = 'ありがとうございました';
    return;
  }
  if (onBreak && (!attempt || attempt.runner.ctl.terminal)) {
    document.body.dataset.phase = 'BREAK';
    $('phase').textContent = BREAK_TEXT;
    return;
  }
  document.body.dataset.phase = st ?? 'IDLE';
  $('phase').textContent = st ? (PHASE_TEXT[st] ?? '') : (ctx ? 'しばらくお待ちください' : '');
}

function startAttempt(action) {
  if (!ready) { report({ kind: 'start_refused', action_id: action.id, reason: 'audio not enabled' }); return; }
  if (onBreak) { report({ kind: 'start_refused', action_id: action.id, reason: 'on a break' }); return; }
  // The Tanuki is part of the display of every trial (R34-F01).
  const refusal = displayRefusal(view);
  if (refusal) { report({ kind: 'start_refused', action_id: action.id, reason: refusal }); return; }
  if (attempt && !attempt.runner.ctl.terminal) { report({ kind: 'start_refused', action_id: action.id, reason: 'attempt in progress' }); return; }
  // The previous attempt is still recording its tail, or its detector may
  // still be running: start once that has finished, so the tail is kept in
  // full and the detector state is reset only when idle (R33-F01).
  if (attempt && !attempt.tailDone) {
    attempt.pendingStart = action;
    attempt.afterTail = () => { attempt.pendingStart = null; startAttempt(action); };
    return;
  }
  const t = action.trial;
  detector.reset();
  view.stats.reset();
  const a = {
    trial_id: t.trial_id, attempt_id: action.attempt_id, story_id: t.story_id,
    timeline: new CaptureTimeline(ctx.sampleRate), chunker: new Chunker(),
    feed: null, closing: false, done: false, firstFrame: null, nextFrame: null, chunks: 0,
    startedAt: ctx.currentTime, terminalAt: null,
  };
  a.runner = new TrialRunner({
    trial: { trial_id: t.trial_id, story_id: t.story_id, type: t.type, threshold_s: t.threshold_s, profile: PROFILE },
    audio: audioPort(t.story_id),
    onAction: (x) => { log(`${x.action}${x.clip ? ' ' + x.clip : ''} at ${x.t.toFixed(3)}`); showPhase(); },
    onTerminal: (term) => onTerminal(a, term),
  });
  if (cam.mode === 'record') {
    // Saved video was chosen for this session: no trial without it, unless the camera fails
    // during the trial, when the failure policy chosen in the setup applies.
    if (!cam.stream || cam.stream.getVideoTracks()[0]?.readyState !== 'live') {
      report({ kind: 'start_refused', action_id: action.id, reason: 'camera not on (this session saves video)' });
      return;
    }
    const type = pickType((t) => window.MediaRecorder?.isTypeSupported(t));
    a.video = new AttemptVideo({ stream: cam.stream, Recorder: window.MediaRecorder, mimeType: type,
      clock: () => ctx.currentTime,
      onPiece: (pc) => storeVideo(a, pc),
      onFault: (kind) => videoFault(a, kind) });
  }
  attempt = a;
  $('stop').disabled = false;
  // The recorder starts before the controller, as it always has (starting it after the controller
  // coincided with capture faults at trial start); a fault before the controller runs is held
  // and applied as soon as it does (R57-F04).
  a.video?.start();
  showMic();
  startHeartbeat(a);
  a.watchdog = new CaptureWatchdog();
  a.watchTimer = setInterval(() => {
    if (a.runner.ctl.terminal) return;
    const f = a.watchdog.check(performance.now(), ctx.currentTime);
    if (f) a.runner.fault(f.kind, f, ctx.currentTime);
  }, 250);
  a.runner.start(ctx.currentTime);
  a.runnerStarted = true;
  if (a.heldVideoFault) applyVideoPolicy(a, a.heldVideoFault);
  showCamera();
  showPhase();
  report({ kind: 'trial_started', action_id: action.id, trial_id: a.trial_id, attempt_id: a.attempt_id,
    t: a.startedAt, video_recording: videoRecording() });
}

function onQuantum(e) {
  const a = attempt;
  if (!a || a.closing) return;
  a.watchdog?.quantum(performance.now());
  const q = a.timeline.ingest(e.data);
  if (!a.feed) {
    a.feed = new DetectorFeed({ profile: PROFILE, startFrame: q.frame, sampleRate: ctx.sampleRate,
      infer: (f) => detector.run(f), now: () => ctx.currentTime,
      onEvents: (events, info) => {
        if (info.fault) { a.runner.fault(info.fault.kind, info.fault); return; }
        for (const ev of events) a.runner.speech(ev, info.decided_at);
      } });
  }
  if (q.fault) a.runner.fault(q.fault.kind, q.fault, q.time);
  if (q.samples) {
    for (const c of a.chunker.push(q.frame, q.samples)) storeChunk(a, c);
    a.feed.feed(q.samples);
  }
  a.runner.tick(q.end);
}

function storeChunk(a, c) {
  if (a.firstFrame === null) a.firstFrame = c.start_frame;
  a.nextFrame = c.start_frame + c.samples.length;
  a.chunks++;
  queue.add({ session_id: session.session_id, trial_id: a.trial_id, attempt_id: a.attempt_id,
    seq: c.seq, start_frame: c.start_frame, sample_rate: ctx.sampleRate, samples: c.samples })
    .catch((e) => {
      // The chunk is not in page storage: the recording is broken (R32-F06).
      log(`chunk ${c.seq} not stored: ${e?.message ?? e}`);
      if (!a.runner.ctl.terminal) a.runner.fault('storage_write_failed', { seq: c.seq, message: String(e?.message ?? e) }, ctx.currentTime);
      else report({ kind: 'storage_write_failed', attempt_id: a.attempt_id, seq: c.seq });
    });
}

function storeVideo(a, pc) {
  pc.blob.arrayBuffer().then((bytes) => videoQueue.add({ session_id: session.session_id, trial_id: a.trial_id,
    attempt_id: a.attempt_id, seq: pc.seq, t_clock: pc.t_clock, mime: pc.mime, bytes }))
    .catch((e) => { log(`video piece ${pc.seq} not stored: ${e?.message ?? e}`); videoFault(a, 'video_storage_write_failed'); });
}

function videoFault(a, kind) {
  cam.fault = kind;
  a.videoStopped = true;
  showCamera();
  log(`video fault ${kind}`);
  // Always reported; the policy chosen in the setup then applies, never a silent fallback (ui/ux.md 3).
  report({ kind: 'video_fault', attempt_id: a.attempt_id, fault: kind, policy: cam.policy });
  if (!a.runnerStarted) { a.heldVideoFault = kind; return; }
  applyVideoPolicy(a, kind);
}

function applyVideoPolicy(a, kind) {
  if (cam.policy === 'stop_trial' && attempt === a && !a.runner.ctl.terminal && ctx) a.runner.fault(`video_${kind.split(':')[0]}`, { kind }, ctx.currentTime);
}

/** After the attempt's audio: the video's last piece, its upload and the server's check. */
async function finalizeVideo(a, { background = false } = {}) {
  const pendingHere = async () => (await videoQueue.pending()).some((c) => c.attempt_id === a.attempt_id);
  for (let i = 0; background || i < 30; i++) {
    await videoQueue.pump();
    if (!(await pendingHere())) break;
    await new Promise((r) => setTimeout(r, Math.min(5000, 1000 * (i + 1))));
  }
  if (await pendingHere()) {
    // Not finalised while pieces still wait: the server would refuse them afterwards (R57-F06).
    // The queue keeps retrying; the check follows once everything has arrived.
    report({ kind: 'video_upload_pending', attempt_id: a.attempt_id });
    log(`video of ${a.attempt_id}: pieces still waiting to upload; it is checked once they arrive`);
    finalizeVideo(a, { background: true });
    return;
  }
  try {
    const v = await api('/api/ipad/video_finalize', { method: 'POST', json: {
      instance: INSTANCE, trial_id: a.trial_id, attempt_id: a.attempt_id, declared: a.video.record() } });
    log(`video: complete=${v.complete} ${v.bytes} bytes ${v.problems.join('; ')}`);
    await videoQueue.release(session.session_id, a.attempt_id);
  } catch (e) {
    log(`video finalise failed: ${e.message}; the pieces stay on this iPad`);
    report({ kind: 'video_finalize_failed', attempt_id: a.attempt_id, error: e.message });
  }
}

function onTerminal(a, term) {
  clearInterval(a.heartbeat);
  clearInterval(a.watchTimer);
  a.terminalAt = ctx.currentTime;
  log(`terminal ${term.reason}`);
  showPhase();
  $('stop').disabled = true;
  report({ kind: 'trial_terminal', trial_id: a.trial_id, attempt_id: a.attempt_id, reason: term.reason, t: term.t });
  setTimeout(() => finalize(a), TAIL_S * 1000);
}

async function finalize(a) {
  a.closing = true;
  a.videoStopped = true;
  showMic();
  showCamera();
  const videoDone = a.video ? a.video.stop() : null;
  const rate = ctx.sampleRate;
  for (const c of a.chunker.flush()) storeChunk(a, c);
  await Promise.race([a.feed?.chain, new Promise((r) => setTimeout(r, 2000))]);
  a.tailDone = true;
  if (a.afterTail) { const go = a.afterTail; a.afterTail = null; go(); }
  const integrity = { capture: a.timeline.record(), detector: a.feed ? { ...a.feed.record(), events: undefined } : null,
    chunks: a.chunks, tail_s: TAIL_S };
  a.runner.finalized(integrity);
  if (videoDone) await Promise.race([videoDone, new Promise((r) => setTimeout(r, 3000))]);
  const record = { ...a.runner.record(), attempt_id: a.attempt_id, session_id: session.session_id,
    detector: DETECTOR, detector_events: a.feed?.segmenter.events ?? [], audio: audioInfo,
    avatar: avatarRecord(), camera: { mode: cam.mode, policy: cam.policy, video: a.video ? a.video.record() : null } };
  // Everything the attempt captured is now in page storage: capture can close (R57-F01).
  a.released = true;
  if (a.stoppedBy) await closeAfterStop(a);
  // All chunks must be acknowledged before the server can check the attempt.
  for (let i = 0; ; i++) {
    await queue.pump();
    if (!(await queue.pending()).some((c) => c.attempt_id === a.attempt_id)) break;
    // A Stop's, a break's or the end's own message stays on screen (R58-F04).
    if (!a.stoppedBy && !onBreak && !finished && stream) setStatus(`Waiting for the server to receive the recording (try ${i + 1})…`);
    else log(`waiting for the server to receive the recording (try ${i + 1})`);
    await new Promise((r) => setTimeout(r, Math.min(10000, 1000 * (i + 1))));
  }
  let up = null;
  for (let i = 0; i < 10 && !up; i++) {
    try {
      up = await api('/api/ipad/finalize', { method: 'POST', json: {
        instance: INSTANCE, trial_id: a.trial_id, attempt_id: a.attempt_id, record,
        declared: { chunks: a.chunks, first_frame: a.firstFrame, next_frame: a.nextFrame, sample_rate: rate } } });
    } catch (e) {
      log(`finalise failed: ${e.message}`);
      await new Promise((r) => setTimeout(r, 2000 * (i + 1)));
    }
  }
  if (a.video) await finalizeVideo(a);
  a.done = true;
  if (!up) {
    setStatus('The server could not check this recording. It stays on this iPad; tell the researcher.');
    report({ kind: 'finalize_failed', attempt_id: a.attempt_id });
    return;
  }
  log(`upload: complete=${up.upload_complete} continuous=${up.recording_continuous} ${up.problems.join('; ')}`);
  // The server has checked the attempt and recorded any problem; what it
  // acknowledged can go. Refused chunks stay (R32-F08).
  try { await queue.release(session.session_id, a.attempt_id); } catch (e) { log(`release: ${e.message}`); }
  // The Stop / break / Finished message stays, and so does any closed-capture message (R58-F04).
  if (a.stoppedBy || finished || onBreak || !stream) return;
  readyStatus(up.upload_complete ? 'Recording saved on the server. Waiting for the researcher.'
    : 'The server found a problem with this recording; the researcher has been told.');
}

/** A status that never says "Ready" while every start would be refused (R37-F02). */
function readyStatus(text) {
  const refusal = displayRefusal(view);
  setStatus(refusal ? `${text} The next trial cannot start: ${refusal}.` : text);
}

function avatarRecord() {
  if (!view) return null;
  return { ...view.profile, morphs: view.morphs, render: view.renderInfo(), frames: view.stats.summary(),
    frames_note: 'requestAnimationFrame intervals and CPU submit time on this page during the attempt; not display timing' };
}

// --- breaks (ui/ux.md 2, 7) -------------------------------------------------------------------
// A break closes capture: after the previous attempt has recorded its tail and been handed to
// the server, the microphone, the capture worklet and the audio context are closed, and only
// then is the rest screen shown and reported (R53-F02). Ending the break needs the labelled
// "Turn on microphone and sound" tap again; until then no trial can start.

async function closeAudio() {
  ready = false;
  closeCamera();
  const track = stream?.getAudioTracks()[0];
  if (track) { track.onended = null; track.onmute = null; }      // a deliberate close is not a fault
  if (ctx) ctx.onstatechange = null;
  try { workletNode?.port.close(); workletNode?.disconnect(); } catch { /* ignore */ }
  stream?.getTracks().forEach((t) => t.stop());
  try { await ctx?.close(); } catch { /* ignore */ }
  workletNode = null; stream = null; ctx = null; detector = null;
  showMic();
}

/** A Stop (participant or researcher) closes every capture track once the attempt is saved;
 * nothing restarts by itself (ui/ux.md 2, 7). Continuing needs the labelled tap again. */
/** A Stop with no running trial: close capture once the last attempt is in page storage. */
async function stopCapture(a, attemptId) {
  while (a && !a.released && !a.done) await new Promise((r) => setTimeout(r, 200));
  if (!stream && !cam.stream) return;
  await closeAfterStop(a ?? { attempt_id: attemptId });
}

async function closeAfterStop(a) {
  await closeAudio();
  document.body.dataset.stage = '';
  showPhase();
  $('enable').disabled = onBreak;
  reportReliably({ kind: 'capture_closed_after_stop', attempt_id: a.attempt_id });
  setStatus('Stopped. The microphone and camera are off. To continue, tap "Turn on microphone and sound" (this turns the microphone on).');
}

async function startBreak(act) {
  if (attempt && !attempt.runner.ctl.terminal) return report({ kind: 'break_start_ignored', action_id: act.id, reason: 'attempt in progress' });
  onBreak = true;
  $('cameraBtn').disabled = true;
  setStatus('Starting the break…');
  // The previous attempt must finish recording its tail into page storage first; its upload
  // continues during the break (R57-F01: capture never waits for the network).
  while (attempt && !attempt.released && !attempt.done) await new Promise((r) => setTimeout(r, 200));
  await closeAudio();
  document.body.dataset.stage = '';
  showPhase();
  reportReliably({ kind: 'break_shown', action_id: act.id, capture_closed: true });
  if (onBreak) {
    $('enable').disabled = true;
    setStatus('Break. The microphone is off.');
  } else {
    // End break arrived while capture was closing (R54-F01): offer the labelled re-enable now.
    $('enable').disabled = false;
    $('cameraBtn').disabled = false;
    setStatus('The break is over. Tap "Turn on microphone and sound" to continue (this turns the microphone on).');
  }
}

/** End of the session (ui/ux.md 4 "Finished"; R57-F11): once the last attempt is in page
 * storage, the microphone and camera close; nothing restarts on this page. */
async function finishSession(act) {
  if (attempt && !attempt.runner.ctl.terminal) return report({ kind: 'end_session_ignored', action_id: act.id, reason: 'attempt in progress' });
  finished = true;
  ready = false;
  $('enable').disabled = true;
  $('cameraBtn').disabled = true;
  while (attempt && !attempt.released && !attempt.done) await new Promise((r) => setTimeout(r, 200));
  await closeAudio();
  document.body.dataset.stage = 'ready';
  showPhase();
  reportReliably({ kind: 'session_finished', action_id: act.id, capture_closed: true });
  setStatus('Session finished. The microphone and camera are off.');
}

function endBreak(act) {
  onBreak = false;
  $('cameraBtn').disabled = !claimed;
  showPhase();
  $('enable').disabled = false;
  setStatus('The break is over. Tap "Turn on microphone and sound" to continue (this turns the microphone on).');
  report({ kind: 'break_ended', action_id: act.id });
}

// --- researcher actions ---------------------------------------------------------------------

function applyAction(act) {
  lastAction = Math.max(lastAction, act.id);
  log(`action ${act.id} ${act.kind}`);
  if (act.kind === 'start_trial') return startAttempt(act);
  if (act.kind === 'break_start') return startBreak(act);
  if (act.kind === 'break_end') return endBreak(act);
  if (act.kind === 'end_session') return finishSession(act);
  const a = attempt;
  if (act.kind === 'stop' && (!a || a.attempt_id !== act.attempt_id || a.runner.ctl.terminal)) {
    // Every Stop is a Stop (R58-F01): it may meet a start that is still waiting for the last
    // trial's tail, or an attempt that has just ended. No trial starts and capture closes.
    ready = false;
    if (a?.afterTail) { a.afterTail = null; }
    if (a?.pendingStart) {
      reportReliably({ kind: 'start_refused', action_id: a.pendingStart.id, reason: 'a Stop arrived before it began' });
      a.pendingStart = null;
    }
    if (a && !a.stoppedBy) a.stoppedBy = 'stop_without_running_trial';     // its messages give way (R59-F02)
    reportReliably({ kind: 'stop_without_running_trial', action_id: act.id, attempt_id: act.attempt_id });
    stopCapture(a, act.attempt_id);
    return;
  }
  if (!a || a.attempt_id !== act.attempt_id || a.runner.ctl.terminal) {
    return report({ kind: `${act.kind}_ignored`, action_id: act.id, reason: 'no matching active attempt' });
  }
  if (act.kind === 'completion_mark') {
    a.runner.completion(ctx.currentTime, { action_id: act.id });
    report({ kind: 'completion_applied', action_id: act.id, attempt_id: a.attempt_id, t: ctx.currentTime });
  } else if (act.kind === 'stop') {
    // The researcher's reason (rest, withdrawal, distress, other) goes into the trial record.
    const reason = act.reason && act.reason !== 'researcher' ? `researcher_${act.reason}` : 'researcher';
    a.stoppedBy = reason;
    ready = false;                 // no trial starts until the labelled re-enable (R57-F02)
    a.runner.stop(reason, ctx.currentTime);
    report({ kind: 'stop_applied', action_id: act.id, attempt_id: a.attempt_id, t: ctx.currentTime, reason });
  }
}

async function pollLoop() {
  let failingSince = null;
  for (;;) {
    try {
      const r = await api(`/api/ipad/actions?after=${lastAction}&instance=${INSTANCE}`, { timeoutMs: POLL_TIMEOUT_MS });
      failingSince = null;
      for (const act of r.actions) applyAction(act);
    } catch (e) {
      if (e.status === 409) { setStatus('Another page now controls this session. Close this tab.'); connectionFault('controller_replaced'); return; }
      failingSince ??= performance.now();
      log(`poll failed: ${e.message}`);
      if (performance.now() - failingSince >= CONNECTION_FAULT_AFTER_MS) connectionFault('control_connection_lost');
      await new Promise((r) => setTimeout(r, 1000));
    }
  }
}

/** The long-poll alone would notice a silent network drop only when it
 * times out; a heartbeat during the attempt bounds that to a few seconds. */
function startHeartbeat(a) {
  let inFlight = false;
  a.heartbeat = setInterval(async () => {
    if (inFlight || a.runner.ctl.terminal) return;
    inFlight = true;
    try {
      await api('/api/ipad/heartbeat', { method: 'POST', json: { instance: INSTANCE }, timeoutMs: HEARTBEAT_TIMEOUT_MS });
    } catch (e) {
      log(`heartbeat failed: ${e.message}`);
      if (attempt === a) connectionFault(e.status === 409 ? 'controller_replaced' : 'control_connection_lost');
    } finally { inFlight = false; }
  }, HEARTBEAT_MS);
}

function connectionFault(kind) {
  const a = attempt;
  if (a && !a.runner.ctl.terminal) a.runner.fault(kind, null, ctx.currentTime);
}

// --- faults from the page and the audio system -------------------------------------------------

function pageFault(kind, detail = null) {
  const a = attempt;
  if (a && !a.runner.ctl.terminal && ctx) a.runner.fault(kind, detail, ctx.currentTime);
  log(`fault ${kind}`);
}

document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') pageFault('page_hidden'); });
addEventListener('pagehide', () => pageFault('page_unloaded'));

$('stop').onclick = () => {
  const a = attempt;
  if (!a || a.runner.ctl.terminal) return;
  a.stoppedBy = 'participant_ipad';
  ready = false;                   // R57-F02
  a.runner.stop('participant_ipad', ctx.currentTime);
  reportReliably({ kind: 'participant_stop', attempt_id: a.attempt_id, t: ctx.currentTime });
};

// --- setup -----------------------------------------------------------------------------------

$('enable').onclick = async () => {
  if (onBreak || finished) return;
  if (cam.mode === 'record' && !cam.stream) {
    // This session saves video: the camera first, by its own tap (R57-F10).
    setStatus('This session saves video: turn on the camera first (カメラをオンにする).');
    return;
  }
  $('enable').disabled = true;
  enablingAudio = true;
  if (cam.mode === 'preview') $('cameraBtn').disabled = true;     // preview is a check before the session
  try {
    report({ kind: 'enable_tapped' });
    // Safari mutes Web Audio while the iPad is in Silent mode unless the page declares itself
    // a playback-and-recording page (Safari 16.4+). Without this the stimuli can be silent.
    if (navigator.audioSession) { try { navigator.audioSession.type = 'play-and-record'; } catch { /* older Safari */ } }
    ctx = new AudioContext({ sampleRate: 48000, latencyHint: 'interactive' });
    await ctx.resume();
    stream = await navigator.mediaDevices.getUserMedia({ audio: {
      echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 } });
    showMic();
    const track = stream.getAudioTracks()[0];
    track.onended = () => pageFault('microphone_ended');
    track.onmute = () => pageFault('microphone_muted');
    ctx.onstatechange = () => { log(`audio context ${ctx.state}`); if (ctx.state !== 'running') pageFault(`audio_context_${ctx.state}`); };
    await ctx.audioWorklet.addModule('./capture-processor.js');
    workletNode = new AudioWorkletNode(ctx, 'capture-processor', { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
    ctx.createMediaStreamSource(stream).connect(workletNode);
    workletNode.connect(ctx.destination);           // outputs silence; keeps the worklet pulled
    workletNode.port.onmessage = onQuantum;
    // Requested off; what Safari actually applied is recorded (goal.md section 5).
    audioInfo = { sample_rate: ctx.sampleRate, base_latency: ctx.baseLatency ?? null,
      output_latency: ctx.outputLatency ?? null,
      output_delay_source: typeof ctx.outputLatency === 'number' && ctx.outputLatency > 0 ? 'outputLatency' : 'baseLatency',
      track_settings: track.getSettings?.() ?? null, user_agent: navigator.userAgent,
      audio_session_type: navigator.audioSession?.type ?? null };
    if (ctx.sampleRate !== 48000) throw new Error(`audio runs at ${ctx.sampleRate} Hz; the detector feed needs 48000`);
    setStatus('Loading the speech detector and sounds…');
    detector = await loadDetector();
    await loadClips();
    // The same Tanuki in every trial: no start without it (goal.md section 9).
    setStatus('Loading the Tanuki…');
    await avatarLoading;
    if (!view) { avatarLoading = loadAvatar(); await avatarLoading; }      // one retry (R34-F04)
    if (!view) throw new Error('the Tanuki did not load; tap again to retry, or reload this page');
    ready = true;
    // Preview only is a framing check before the session: it ends here, never kept open (below).
    enablingAudio = false;
    if (cam.mode === 'preview') closeCamera('preview_ends_at_session_start');
    reportReliably({ kind: 'audio_enabled', audio: audioInfo, detector: DETECTOR, profile: PROFILE,
      avatar: { ...view.profile, morphs: view.morphs, render: view.renderInfo() } });
    readyStatus('Ready. Waiting for the researcher to start a trial.');
    document.body.dataset.stage = 'ready';
    showPhase();
    log(`audio ${JSON.stringify(audioInfo)}`);
  } catch (e) {
    // Close everything this attempt opened, so a retry does not open a second
    // microphone stream or a second capture worklet (R32-F11).
    ready = false;
    try { workletNode?.port.close(); workletNode?.disconnect(); } catch { /* ignore */ }
    stream?.getTracks().forEach((t) => t.stop());
    try { await ctx?.close(); } catch { /* ignore */ }
    workletNode = null; stream = null; ctx = null; detector = null;
    showMic();
    enablingAudio = false;
    setStatus(`Could not enable audio: ${e.message}`);
    report({ kind: 'enable_failed', error: String(e.message) });
    $('enable').disabled = false;
    if (cam.mode === 'preview') $('cameraBtn').disabled = !claimed;
  }
};

$('cameraBtn').onclick = async () => {
  if (cam.mode === 'off' || cam.stream || finished || onBreak) return;
  if (cam.mode === 'preview' && (ready || enablingAudio)) return;
  $('cameraBtn').disabled = true;
  try {
    report({ kind: 'camera_tapped', mode: cam.mode });
    cam.stream = await navigator.mediaDevices.getUserMedia({ audio: false,
      video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } } });
    cam.fault = null;
    const t = cam.stream.getVideoTracks()[0];
    t.addEventListener('ended', () => {
      cam.stream = null; cam.fault = cam.fault ?? 'camera_ended'; showCamera();
      report({ kind: 'camera_failed', error: 'camera_ended' });            // R57-F05
      // Saved video: show the setup card again so the camera can be turned back on between trials.
      if (cam.mode === 'record' && !(attempt && !attempt.runner.ctl.terminal)) document.body.dataset.stage = '';
    });
    $('preview').srcObject = cam.stream;
    reportReliably({ kind: 'camera_on', mode: cam.mode, settings: t.getSettings?.() ?? null });
    // A preview tap that completed while the session was starting is closed at once (R57-F10).
    if (cam.mode === 'preview' && (ready || enablingAudio)) closeCamera('preview_ends_at_session_start');
    if (ready && !onBreak) document.body.dataset.stage = 'ready';
  } catch (e) {
    cam.stream = null;
    setStatus(`The camera could not start: ${e.message}. ${cam.mode === 'record'
      ? 'This session saves video: no trial can start without it. Ask the researcher.' : ''}`);
    report({ kind: 'camera_failed', error: String(e.message) });
  } finally { $('cameraBtn').disabled = !claimed || onBreak; showCamera(); }
};

/** Video pieces left by an earlier page of this session: sent and checked as recovered. */
async function recoverVideo(held) {
  const by = new Map();
  for (const c of held) { const k = `${c.trial_id}/${c.attempt_id}`; if (!by.has(k)) by.set(k, []); by.get(k).push(c); }
  while ((await videoQueue.pending()).length) { if (!(await videoQueue.pump())) await new Promise((r) => setTimeout(r, 2000)); }
  for (const cs of by.values()) {
    const top = Math.max(...cs.map((c) => c.seq));
    try {
      await api('/api/ipad/video_finalize', { method: 'POST', json: { instance: INSTANCE, trial_id: cs[0].trial_id,
        attempt_id: cs[0].attempt_id, declared: { chunks: top + 1, mime: cs[0].mime, recovered_after_reload: true } } });
      await videoQueue.release(cs[0].session_id, cs[0].attempt_id);
    } catch (e) { log(`video recovery of ${cs[0].attempt_id} failed: ${e.message}`); }
  }
}

/** Chunks left by an earlier page of this session (a reload or a crash):
 * send them, then finalise each attempt as recovered, so the server records
 * what arrived and any gap. The attempt itself already ended as a fault. */
async function recoverHeld(held) {
  log(`${held.length} chunks from this session still held; sending`);
  const attempts = new Map();
  for (const c of held) {
    const k = `${c.trial_id}/${c.attempt_id}`;
    if (!attempts.has(k)) attempts.set(k, []);
    attempts.get(k).push(c);
  }
  while ((await queue.pending()).length) {
    if (!(await queue.pump())) await new Promise((r) => setTimeout(r, 2000));
  }
  for (const cs of attempts.values()) {
    cs.sort((x, y) => x.seq - y.seq);
    const first = cs[0], last = cs[cs.length - 1];
    try {
      const up = await api('/api/ipad/finalize', { method: 'POST', json: {
        instance: INSTANCE, trial_id: first.trial_id, attempt_id: first.attempt_id,
        record: { recovered_after_reload: true, chunks_held: cs.length },
        declared: { chunks: last.seq + 1, first_frame: first.start_frame,
          next_frame: last.start_frame + last.samples.length, sample_rate: first.sample_rate } } });
      await queue.release(first.session_id, first.attempt_id);
      log(`recovered ${first.attempt_id}: complete=${up.upload_complete} ${up.problems.join('; ')}`);
    } catch (e) { log(`recovery of ${first.attempt_id} failed: ${e.message}`); }
  }
}

/** Loads the session's Tanuki on a fresh canvas (a retry after a failure must
 * not reuse the failed one's context); bounded in time (R34-F04). */
function loadAvatar() {
  const old = $('tanuki');
  const canvas = old.cloneNode();
  old.replaceWith(canvas);
  document.body.dataset.avatar = 'loading';
  return createAvatarView(canvas, session.avatar, {
    timeoutMs: 30000,
    onContextLost: () => {
      if (canvas !== $('tanuki')) return;          // a replaced canvas (R35-F03)
      document.body.dataset.avatar = 'failed';
      setStatus('The Tanuki display was lost. Reload this page before the next trial.');   // R37-F02
      log('tanuki: WebGL context lost');
      // A trial whose display changed mid-way is not the same condition (R34-F01).
      if (attempt && !attempt.runner.ctl.terminal) pageFault('avatar_context_lost');
      else report({ kind: 'avatar_context_lost' });
    },
    onContextRestored: () => {
      if (canvas !== $('tanuki')) return;
      // Drawn again, but perhaps not as before (R35-F01): no trial until a reload.
      document.body.dataset.avatar = 'loaded';
      log('tanuki: WebGL context restored; reload needed before the next trial');
      setStatus('The Tanuki display was reset. Reload this page before the next trial.');
      report({ kind: 'avatar_context_restored', needs_reload: true });
    },
  })
    .then((v) => { view = v; document.body.dataset.avatar = 'loaded';
      // Development clips only: lets a headless check read the mouth.
      if (manifest.kind === 'development-synthetic') window.tanukiMouth = () => v.mouth(); log(`tanuki ${v.profile.id}: ${JSON.stringify(v.morphs)}`); })
    .catch((e) => { document.body.dataset.avatar = 'failed'; log(`tanuki failed: ${e.message}`);
      report({ kind: 'avatar_failed', avatar: session.avatar, error: String(e.message) }); });
}

async function boot() {
  if (!CAP) { setStatus('Open this page with the link the researcher page shows.'); return; }
  setStatus('Opening local storage…');
  let db;
  try { db = await openDb(); } catch (e) { setStatus(`Cannot start: ${e.message}`); return; }
  queue = new UploadQueue({ store: new IdbStore(db), send: sendChunk });
  try { videoQueue = new UploadQueue({ store: new IdbStore(await openDb('tanuki-video')), send: sendVideo }); }
  catch (e) { setStatus(`Cannot start: ${e.message}`); return; }
  setStatus('Connecting to the server…');
  queue.onChange((s) => { if (s.last_error && s.failures) log(`upload retry: ${s.last_error}`); });
  try {
    session = await api('/api/ipad/session');
  } catch (e) { setStatus(`Cannot reach the server: ${e.message}`); return; }
  manifest = session.stimuli;
  cam.mode = session.camera?.mode ?? 'off';
  cam.policy = session.camera?.failure_policy ?? null;
  showCamera();
  if (!manifest) { setStatus('The server has no stimuli configured.'); return; }
  if (manifest.kind === 'development-synthetic') $('devbanner').style.display = 'block';
  avatarLoading = loadAvatar();
  // No participant audio carries into another session (goal.md section 10).
  setStatus('Checking for recordings kept on this iPad…');
  const held = await queue.held();
  const heldVideo = await videoQueue.held();
  if ([...held, ...heldVideo].some((c) => c.session_id !== session.session_id)) {
    setStatus('Audio from an earlier session is still on this iPad and has not been verified by the server. Open that session\'s link to upload it before starting this one.');
    return;
  }
  // After a reload the old page's last poll can hold the claim for up to
  // ~16 s; keep trying for a bounded time (R32-F10).
  for (let i = 0; ; i++) {
    try {
      const c = await api('/api/ipad/claim', { method: 'POST', json: { instance: INSTANCE } });
      lastAction = c.after;
      claimed = true;
      session.on_break = c.on_break;            // as of the claim, not the earlier session read (R54-F02)
      session.break_action = c.break_action;
      break;
    } catch (e) {
      if (e.status !== 409 || i >= 15) { setStatus(`Cannot take control of this session: ${e.message}`); return; }
      setStatus('Another page still holds this session; waiting for it to time out…');
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
  if (held.length) recoverHeld(held);
  if (heldVideo.length) recoverVideo(heldVideo);
  if (session.on_break) {
    // Reloaded during a break: show the rest screen and say so (R53-F03); the End break action
    // arrives through the poll and enables the button.
    onBreak = true;
    showPhase();
    setStatus('Break. The microphone is off.');
    report({ kind: 'break_shown', action_id: session.break_action, capture_closed: true, after_reload: true });
  } else {
    setStatus(`Session ${session.session_id}. Tap the button to turn on the microphone and sound.`);
    $('enable').disabled = false;
    $('cameraBtn').disabled = false;
  }
  pollLoop();
}

boot().catch((e) => setStatus(`Cannot start: ${e.message}`));
