// Replay page: one attempt rebuilt from the saved data (replay_api.py). The Tanuki, its
// clips and lip-sync tracks are played again at the audio-clock times the iPad logged,
// beside the saved camera video and microphone recording. A reconstruction, not a screen
// recording: clip times are scheduled time + reported output latency, and the video is
// placed at the time recording was requested (its offset from the audio is not measured).
// Read-only: nothing is written to the data folder.
import { createAvatarView } from './avatar_view.js';

const $ = (id) => document.getElementById(id);

const fromHash = new URLSearchParams(location.hash.slice(1)).get('op');
if (fromHash) { sessionStorage.setItem('opToken', fromHash); history.replaceState(null, '', location.pathname); }
const OP = sessionStorage.getItem('opToken') || '';
addEventListener('hashchange', () => { if (new URLSearchParams(location.hash.slice(1)).get('op')) location.reload(); });

async function api(path) {
  const res = await fetch(path, { cache: 'no-store', headers: { Authorization: `Bearer ${OP}` } });
  if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`);
  return res;
}
const q = (o) => new URLSearchParams(o).toString();
const fmt = (t) => (t === null || t === undefined ? '–' : Number(t).toFixed(1));
const CLIP_NAME = { story: 'Story', instruction: 'Instruction', encouragement: 'Encouragement', question: 'Question' };
const clipLabel = (p) => `${CLIP_NAME[p.clip] || p.clip}${p.question ? ` ${p.question}` : ''}`;

let ctx = null;                 // AudioContext, created at the first Play (autoplay rules)
let decodeCtx = null;           // for decoding before the first Play
let voiceGain, micGain, micComp;
let view = null, viewAvatar = null;
let A = null;                   // the open attempt: replay_view + decoded buffers
let T0 = 0, T1 = 1;             // timeline span, audio-clock seconds
let playing = false, pos = 0, posAt = 0, ctxAt = 0, sources = [];
let speaking = undefined;       // the play whose track the mouth follows
let loadSeq = 0;

const now = () => (playing ? posAt + Math.max(0, ctx.currentTime - ctxAt) : pos);

function setStatus(s) { $('status').textContent = s; }
function setErr(s) { $('err').textContent = s || ''; }

// --- audio --------------------------------------------------------------------------

function ensureCtx() {
  if (ctx) return ctx;
  ctx = new AudioContext();
  voiceGain = ctx.createGain();
  voiceGain.connect(ctx.destination);
  micComp = ctx.createDynamicsCompressor();          // the boost must not clip the leaked clip
  micComp.threshold.value = -12; micComp.ratio.value = 8;
  micComp.connect(ctx.destination);
  micGain = ctx.createGain();
  micGain.connect(micComp);
  applyGains();
  return ctx;
}

function applyGains() {
  const db = Number($('boost').value);
  $('boostVal').textContent = `+${db} dB`;
  if (!ctx) return;
  voiceGain.gain.value = $('voiceOn').checked ? 1 : 0;
  micGain.gain.value = $('micOn').checked ? 10 ** (db / 20) : 0;
}
for (const id of ['voiceOn', 'micOn', 'boost']) $(id).addEventListener('input', applyGains);

async function decode(bytes) {
  decodeCtx ??= new (window.OfflineAudioContext)(1, 1, 48000);
  return decodeCtx.decodeAudioData(bytes);
}

function schedule() {
  const items = [];
  for (const p of A.plays) if (p.buffer) items.push({ buffer: p.buffer, start: p.start, end: p.end ?? p.start + p.buffer.duration, out: voiceGain });
  for (const m of A.mic) if (m.buffer) items.push({ buffer: m.buffer, start: m.start, end: m.start + m.buffer.duration, out: micGain });
  for (const it of items) {
    if (it.end <= pos) continue;
    const src = ctx.createBufferSource();
    src.buffer = it.buffer;
    src.connect(it.out);
    const from = Math.max(it.start, pos);
    src.start(ctxAt + (from - pos), from - it.start, Math.max(0, it.end - from));
    sources.push(src);
  }
}

function stopSources() {
  for (const s of sources) { try { s.stop(); } catch { /* not started */ } }
  sources = [];
}

async function play() {
  if (!A || playing) return;
  ensureCtx();
  await ctx.resume();
  if (pos >= T1 - 0.05) pos = T0;
  posAt = pos;
  ctxAt = ctx.currentTime + 0.08;
  schedule();
  playing = true;
  syncVideo(true);
  $('playBtn').textContent = 'Pause';
}

function pause() {
  if (!playing) return;
  pos = now();
  playing = false;
  stopSources();
  $('cam').pause();
  syncVideo(true);                 // the paused frame is the one at the paused time
  $('playBtn').textContent = 'Play';
}

function seek(t) {
  const was = playing;
  pause();
  pos = Math.min(T1, Math.max(T0, t));
  speaking = undefined;
  syncVideo(true);
  if (was) play();
}

$('playBtn').addEventListener('click', () => (playing ? pause() : play()));

// --- video --------------------------------------------------------------------------

function syncVideo(force) {
  const v = $('cam');
  if (!A?.video || v.hidden || !Number.isFinite(v.duration)) return;
  const vt = now() - A.video.clock_start;
  if (vt < 0 || vt > v.duration) {
    if (!v.paused) v.pause();
    if (force) v.currentTime = Math.min(Math.max(vt, 0), v.duration);
    return;
  }
  if (force || Math.abs(v.currentTime - vt) > 0.25) v.currentTime = vt;
  if (playing && v.paused) v.play().catch(() => {});
  if (!playing && !v.paused) v.pause();
}

// --- Tanuki -------------------------------------------------------------------------

async function ensureView(avatarId) {
  if (view && viewAvatar === avatarId) return;
  const old = $('tanuki');
  const canvas = old.cloneNode();
  old.replaceWith(canvas);
  view = null;
  view = await createAvatarView(canvas, avatarId);
  viewAvatar = avatarId;
  window.replayMouth = () => view?.mouth();     // read-only: lets a headless check read the mouth
}

function activePlay(t) {
  return A.plays.find((p) => t >= p.start && t < (p.end ?? p.start + (p.buffer?.duration ?? 0))) || null;
}

function phaseAt(t) {
  const m = A.markers;
  if (m.terminal !== null && t >= m.terminal) return `Ended (${(m.terminal_reason || '').toLowerCase().replace(/_/g, ' ')})`;
  const p = activePlay(t);
  if (p) return clipLabel(p);
  const ans = (A.answers ?? []).find((w) => w.start !== null && t >= w.start && t <= w.end);
  if (ans) return `Answering Q${ans.index}`;
  if ((A.answers ?? []).length) return A.answers.some((w) => w.start !== null && t > w.end) ? 'Between questions' : 'Waiting';
  if (m.recall_zero !== null && t >= m.recall_zero) return 'Recall';
  return 'Waiting';
}

function updateMouth(t) {
  if (!view) return;
  const p = activePlay(t);
  if (p === speaking) return;
  speaking = p;
  if (p && p.trackData) view.speak(p.trackData, () => now() - p.start);
  else view.quiet();
}

// --- timeline -----------------------------------------------------------------------

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
let peaks = null;          // [{start, step, values: dB per bin}]

function computePeaks() {
  peaks = A.mic.filter((m) => m.buffer).map((m) => {
    const x = m.buffer.getChannelData(0), sr = m.buffer.sampleRate, step = 0.02, n = Math.ceil(m.buffer.duration / step);
    const values = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      let s = 0, k = 0;
      for (let j = Math.floor(i * step * sr); j < Math.min(x.length, Math.floor((i + 1) * step * sr)); j++) { s += x[j] * x[j]; k++; }
      values[i] = k ? 10 * Math.log10(s / k + 1e-12) : -120;
    }
    return { start: m.start, step, values };
  });
}

/** Mic boost from the recording itself: the participant's speech (inside the answers, or the
 *  recall) brought to about -12 dBFS, at most +36 dB. The iPad records with no automatic gain,
 *  so a voice from a metre away can be 50-60 dB below full scale (2026-12-09). */
function autoBoost() {
  const wins = (A.answers ?? []).filter((w) => w.start !== null).map((w) => [w.start, w.end]);
  if (!wins.length && A.markers.recall_zero !== null) wins.push([A.markers.recall_zero, A.markers.terminal ?? T1]);
  let peak = 0;
  for (const m of A.mic) {
    if (!m.buffer) continue;
    const x = m.buffer.getChannelData(0), sr = m.buffer.sampleRate;
    const vals = [];
    // The Tanuki's clips inside the answers (the encouragement) are louder than the voice: left out (R66-F05).
    // A clip with no recorded end lasts to its own length, or to the end of the replay (R67-F02).
    const tanuki = A.plays.map((p) => [p.start, (p.end ?? (p.buffer ? p.start + p.buffer.duration : T1)) + 0.3]);
    for (const [s0, e0] of wins.length ? wins : [[m.start, m.start + m.buffer.duration]]) {
      for (let i = Math.max(0, Math.floor((s0 - m.start) * sr)); i < Math.min(x.length, Math.floor((e0 - m.start) * sr)); i += 4) {
        const t = m.start + i / sr;
        if (!tanuki.some(([a, b]) => t >= a && t <= b)) vals.push(Math.abs(x[i]));
      }
    }
    if (vals.length) { vals.sort((p, q) => p - q); peak = Math.max(peak, vals[Math.floor(vals.length * 0.999)] ?? 0); }
  }
  const db = peak > 0 ? Math.round(Math.min(36, Math.max(0, -12 - 20 * Math.log10(peak)))) : 24;
  $('boost').value = String(db);
  applyGains();
}

function drawTimeline() {
  const c = $('timeline');
  const dpr = devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const g = c.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  if (!A) return;
  const pad = 8, x = (t) => pad + ((t - T0) / (T1 - T0)) * (w - 2 * pad);
  const m = A.markers;
  // answer periods (question-based story), or the recall period (free recall)
  g.fillStyle = css('--recall');
  for (const w of A.answers ?? []) if (w.start !== null) g.fillRect(x(w.start), 0, x(w.end) - x(w.start), h - 18);
  if (m.recall_zero !== null && !(A.answers ?? []).length) {
    g.fillStyle = css('--recall');
    g.fillRect(x(m.recall_zero), 0, x(m.terminal ?? T1) - x(m.recall_zero), h - 18);
  }
  // clips
  const colour = { story: css('--story'), instruction: css('--instr'), encouragement: css('--enc'), question: css('--instr') };
  g.font = '11px system-ui, sans-serif';
  for (const p of A.plays) {
    const e = p.end ?? p.start + (p.buffer?.duration ?? 0);
    g.fillStyle = colour[p.clip] || css('--muted');
    g.fillRect(x(p.start), 8, Math.max(1, x(e) - x(p.start)), 18);
    g.fillStyle = '#fff';
    if (x(e) - x(p.start) > 60) g.fillText(clipLabel(p), x(p.start) + 5, 21);
    else if (p.question && x(e) - x(p.start) > 16) g.fillText(`Q${p.question}`, x(p.start) + 3, 21);
  }
  // microphone level: -70 dB at the lane floor, -20 dB at its top
  const top = 34, bot = 106, mid = (top + bot) / 2;
  g.fillStyle = css('--level');
  for (const pk of peaks || []) {
    for (let i = 0; i < pk.values.length; i++) {
      const a = Math.min(1, Math.max(0, (pk.values[i] + 70) / 50)) * (bot - top) / 2;
      if (a < 0.5) continue;
      const t = pk.start + i * pk.step;
      g.fillRect(x(t), mid - a, Math.max(1, x(t + pk.step) - x(t)), 2 * a);
    }
  }
  // speech detected by the live detector
  g.fillStyle = css('--speech');
  for (const [s, e] of A.speech) g.fillRect(x(s), 110, Math.max(2, x(e ?? s + 0.3) - x(s)), 8);
  // markers
  const marks = [[m.recall_zero, 'recall start'], [m.prompt_committed, 'pause reached'],
    [m.completion_mark, 'completion mark'], [m.terminal, 'end']];
  g.strokeStyle = css('--muted'); g.fillStyle = css('--muted');
  let row = 0;
  for (const [t, label] of marks) {
    if (t === null || t === undefined) continue;
    g.beginPath(); g.moveTo(x(t) + 0.5, 0); g.lineTo(x(t) + 0.5, h - 18); g.stroke();
    g.fillText(label, Math.min(x(t) + 3, w - 90), 132 + 12 * (row++ % 2));   // staggered: close marks stay readable
  }
  // time axis (seconds from the start of the recording)
  const span = T1 - T0, stepS = span > 120 ? 20 : span > 50 ? 10 : 5;
  g.fillStyle = css('--muted');
  for (let s = 0; s <= span; s += stepS) g.fillText(`${s}s`, x(T0 + s) - 6, h - 4);
  // cursor
  g.fillStyle = css('--speech');
  g.fillRect(x(now()) - 1, 0, 2, h - 18);
}

let dragging = false;
function seekFromEvent(e) {
  const r = $('timeline').getBoundingClientRect();
  const f = Math.min(1, Math.max(0, (e.clientX - r.left - 8) / (r.width - 16)));
  seek(T0 + f * (T1 - T0));
}
$('timeline').addEventListener('pointerdown', (e) => { if (!A) return; dragging = true; try { $('timeline').setPointerCapture(e.pointerId); } catch { /* not a live pointer */ } seekFromEvent(e); });
$('timeline').addEventListener('pointermove', (e) => { if (dragging) seekFromEvent(e); });
$('timeline').addEventListener('pointerup', () => { dragging = false; });

// --- frame loop -----------------------------------------------------------------------

function tick() {
  requestAnimationFrame(tick);
  if (!A) return;
  let t = now();
  if (playing && t >= T1) { pause(); pos = T1; t = T1; }
  updateMouth(t);
  if (playing) syncVideo(false);
  $('phase').textContent = phaseAt(t);
  $('clock').textContent = `${fmt(t - T0)} / ${fmt(T1 - T0)} s`;
  drawTimeline();
}
requestAnimationFrame(tick);

// --- loading ----------------------------------------------------------------------------

function showInfo() {
  const m = A.markers, rel = (t) => (t === null || t === undefined ? '–' : `${fmt(t - T0)} s`);
  const voice = A.voice ? `${A.voice.voice ?? ''} / ${A.voice.style ?? ''}${A.voice.speed ? ` at ${A.voice.speed}×` : ''}` : '–';
  const rows = [
    ['Attempt', `${A.session_id} · ${A.trial_id}${A.practice ? ' (practice)' : ''} · ${A.attempt_id}`],
    ['Story', `${A.story_id} (${A.type}${A.threshold_s ? `, pause ${A.threshold_s} s` : ''})`],
    ['Voice', voice], ['Tanuki', A.avatar || '–'],
    ...((A.answers ?? []).length ? A.answers.map((w) => [`Q${w.index}`, w.start === null ? `not reached (${w.status})`
      : `answer ${rel(w.start)}–${rel(w.end)} · ended by ${w.route ?? '?'} · encouragement: ${(w.prompt_status ?? '–').replace(/_/g, ' ')}`]) : [['Recall start', rel(m.recall_zero)]]),
    ['Ended', `${rel(m.terminal)} · ${m.terminal_reason || '–'}${m.stop_reason ? ` (${m.stop_reason})` : ''}`],
    ['Speech detected', (A.answers ?? []).length
      ? `${A.speech.length} spans (${A.speech.filter(([s]) => A.answers.some((w) => w.start !== null && s >= w.start && s <= w.end)).length} in an answer)`
      : `${A.speech.length} spans (${A.speech.filter(([s]) => m.recall_zero !== null && s >= m.recall_zero).length} after recall start)`],
    ['Flags', A.flags.length ? `${A.flags.length} (${[...new Set(A.flags.map((f) => f.name))].join(', ')})` : 'none'],
    ['Faults', A.faults.length ? JSON.stringify(A.faults) : 'none'],
    ['Video', A.video ? `${A.video.mime || ''}${A.video.complete ? '' : ' (incomplete)'}` : 'not saved'],
  ];
  $('info').replaceChildren(...rows.flatMap(([k, v]) => [Object.assign(document.createElement('dt'), { textContent: k }),
    Object.assign(document.createElement('dd'), { textContent: v })]));
  $('note').textContent = A.note;
  $('alignment').textContent = 'Times are seconds from the start of the recording. Speech detections are the live '
    + 'detector\'s and lag the sound by the (unmeasured) input latency. The microphone also picked up the Tanuki '
    + 'from the loudspeaker, so the Tanuki is heard twice when both are on.'
    + (A.video?.alignment ? ` Video: ${A.video.alignment}.` : '');
}

let videoUrl = null;
async function loadAttempt(ids) {
  const my = ++loadSeq;
  pause();
  A = null; speaking = undefined; peaks = null;
  setErr(''); $('playBtn').disabled = true;
  try {
    setStatus('loading the record…');
    const a = await (await api(`/api/op/replay/attempt?${q(ids)}`)).json();
    setStatus('loading the Tanuki…');
    if (a.avatar) await ensureView(a.avatar);
    setStatus('loading the clips…');
    // A clip this server does not have never stops the replay: the microphone and video still
    // play, and the page says which clips are missing (2026-12-09).
    // Each file is fetched once; a play whose voice is missing gets no mouth either, so every
    // play of the same clip behaves the same (R64-F04). Voice and mouth are reported apart.
    const tracks = {}, buffers = {}, missingVoice = new Set(), missingMouth = new Set();
    for (const p of a.plays) {
      if (!(p.file in buffers)) {
        try { buffers[p.file] = await decode(await (await api(`/api/op/replay/clip?${q({ session_id: a.session_id, name: p.file })}`)).arrayBuffer()); }
        catch (e) { buffers[p.file] = null; missingVoice.add(`${p.file}: ${e.message}`); }
      }
      p.buffer = buffers[p.file];
      if (!p.buffer || !p.track) continue;
      if (!(p.track in tracks)) {
        try { tracks[p.track] = await (await api(`/api/op/replay/clip?${q({ session_id: a.session_id, name: p.track })}`)).json(); }
        catch (e) { tracks[p.track] = null; missingMouth.add(`${p.track}: ${e.message}`); }
      }
      p.trackData = tracks[p.track];
    }
    setStatus('loading the microphone recording…');
    for (const m of a.mic) m.buffer = await decode(await (await api(`/api/op/score/audio?${q({ ...ids, file: m.index })}`)).arrayBuffer());
    const v = $('cam');
    if (videoUrl) { URL.revokeObjectURL(videoUrl); videoUrl = null; }
    v.hidden = true; $('camEmpty').hidden = false; v.removeAttribute('src');
    if (a.video) {
      setStatus('loading the video…');
      videoUrl = URL.createObjectURL(await (await api(`/api/op/replay/video?${q(ids)}`)).blob());
      v.src = videoUrl;
      await new Promise((ok) => { v.onloadedmetadata = ok; v.onerror = ok; });
      if (Number.isFinite(v.duration)) { v.hidden = false; $('camEmpty').hidden = true; }
      else $('camEmpty').textContent = 'The saved video could not be played in this browser.';
    }
    if (my !== loadSeq) return;
    const ends = [...a.mic.map((m) => m.start + m.buffer.duration), ...a.plays.map((p) => p.end ?? p.start + (p.buffer?.duration ?? 0))];
    const starts = [...a.mic.map((m) => m.start), ...a.plays.map((p) => p.start)];
    if (a.video?.clock_start !== null && a.video?.clock_start !== undefined && Number.isFinite(v.duration)) {
      starts.push(a.video.clock_start); ends.push(a.video.clock_start + v.duration);
    }
    if (a.markers.terminal !== null) ends.push(a.markers.terminal);
    T0 = Math.min(...starts); T1 = Math.max(...ends);
    A = a; pos = T0;
    computePeaks();
    autoBoost();
    showInfo();
    syncVideo(true);
    $('playBtn').disabled = false;
    setStatus('');
    const notes = [];
    if (missingVoice.size) notes.push(`The Tanuki's voice (and its mouth) is missing for part of this replay; the microphone and video still play: ${[...missingVoice].join('; ')}`);
    if (missingMouth.size) notes.push(`The Tanuki's mouth movement is missing for part of this replay (its voice plays): ${[...missingMouth].join('; ')}`);
    setErr(notes.join(' '));
  } catch (e) {
    if (my === loadSeq) { setStatus(''); setErr(`Could not load this attempt: ${e.message}`); }
  }
}

async function init() {
  if (!OP) { setErr('Open this page with the replay link the server printed (…/replay.html#op=…).'); return; }
  try {
    const list = (await (await api('/api/op/replay/attempts')).json()).attempts;      // newest session first
    const pick = $('pick');
    pick.replaceChildren(...list.map((a) => Object.assign(document.createElement('option'), {
      value: JSON.stringify({ session_id: a.session_id, trial_id: a.trial_id, attempt_id: a.attempt_id }),
      textContent: `${a.session_id} · ${a.trial_id} · ${a.story_id ?? '–'} ${a.type ?? ''} · ${a.attempt_id} · ${(a.terminal || '').toLowerCase().replace(/_/g, ' ')}`,
    })));
    if (!list.length) { pick.replaceChildren(Object.assign(document.createElement('option'), { textContent: 'No attempts saved' })); return; }
    pick.addEventListener('change', () => loadAttempt(JSON.parse(pick.value)));
    loadAttempt(JSON.parse(pick.value));
  } catch (e) { setErr(e.message); }
}
init();
addEventListener('resize', drawTimeline);
