// Voice Preview (researcher setup, M2). Auditions each installed voice on the
// three comparison clips with the Tanuki speaking, records the chosen voice,
// and asks the server to render the 42 study clips. Clips come from
// tools/voice_lab.py already at a common loudness; they are played at one
// fixed gain, so the comparison is at equal volume.
import { createAvatarView } from './avatar_view.js';

const $ = (id) => document.getElementById(id);
const opFromHash = new URLSearchParams(location.hash.slice(1)).get('op');
if (opFromHash) { sessionStorage.setItem('labOp', opFromHash); history.replaceState(null, '', location.pathname); }
const OP = sessionStorage.getItem('labOp') || '';
const CLIP_LABEL = { P00: 'Practice story (P00)', instruction: 'Recall instruction', encouragement: 'Encouragement' };

async function api(path, body) {
  const res = await fetch(path, { method: body ? 'POST' : 'GET', cache: 'no-store',
    headers: { Authorization: `Bearer ${OP}`, ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined });
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { data = { error: text }; }
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

let state = null, ctx = null, view = null, source = null, busy = false;
const speeds = {};                // row key -> speed chosen here
const rowKey = (r) => `${r.engine}:${r.style_id ?? r.voice + '/' + r.style}`;

async function loadView(model) {
  const old = $('tanuki');
  const fresh = old.cloneNode();  // a new WebGL context for the other model
  old.replaceWith(fresh);
  view = await createAvatarView(fresh, model, { maxFps: 30 });
}

function stopPlayback() {
  try { source?.stop(); } catch { /* already ended */ }
  source = null;
  view?.quiet();
}

async function play(row, clip) {
  if (busy) return;
  busy = true; render();
  $('msg').textContent = `Preparing ${CLIP_LABEL[clip]} — ${row.voice} · ${row.style}…`;
  try {
    ctx ??= new AudioContext({ latencyHint: 'interactive' });
    await ctx.resume();
    const speed = speeds[rowKey(row)] ?? row.speed;
    const meta = await api('/api/preview', { engine: row.engine, style_id: row.style_id, clip, speed });
    const res = await fetch(meta.audio, { headers: { Authorization: `Bearer ${OP}` } });
    if (!res.ok) throw new Error(`audio: HTTP ${res.status}`);
    const buf = await ctx.decodeAudioData(await res.arrayBuffer());
    stopPlayback();
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);           // gain 1: the clips are already level-matched
    const when = ctx.currentTime + 0.05;
    src.start(when);
    source = src;
    const heardAt = when + (ctx.outputLatency || ctx.baseLatency || 0);
    view?.speak(meta.track, () => ctx.currentTime - heardAt);
    src.onended = () => { if (source === src) { source = null; view?.quiet(); } };
    $('last').innerHTML = '';
    for (const [k, v] of [['Clip', CLIP_LABEL[clip]], ['Engine', `${meta.engine} ${meta.engine_version ?? ''}`],
      ['Voice', meta.voice], ['Style', `${meta.style} (id ${meta.style_id})`], ['Speed', `${meta.speed.toFixed(2)}×`],
      ['Duration', `${meta.duration_s.toFixed(2)} s`], ['Lead silence', `${(meta.leading_silence_s * 1000).toFixed(0)} ms`],
      ['Loudness', `${meta.loudness_dbfs} dBFS`], ['Mouth track', meta.verify.ok ? `checked (r = ${meta.verify.mouth_voice_correlation})` : meta.verify.problems.join('; ')]]) {
      const dt = document.createElement('dt'); dt.textContent = k;
      const dd = document.createElement('dd'); dd.textContent = v;
      $('last').append(dt, dd);
    }
    $('msg').textContent = '';
  } catch (e) {
    $('msg').textContent = e.message;
  } finally { busy = false; render(); }
}

async function choose(row) {
  const speed = speeds[rowKey(row)] ?? row.speed;
  if (!confirm(`Use ${row.voice} · ${row.style} at ${speed.toFixed(2)}× for the study recordings?`)) return;
  try { await api('/api/select', { engine: row.engine, style_id: row.style_id, speed }); await refresh(); }
  catch (e) { $('msg').textContent = e.message; }
}

async function renderStudy() {
  busy = true; render();
  $('msg').textContent = 'Rendering the 42 study clips and checking each lip-sync track… this takes a minute or two.';
  try { await api('/api/render', {}); $('msg').textContent = 'Study recordings rendered and checked.'; await refresh(); }
  catch (e) { $('msg').textContent = e.message; }
  finally { busy = false; render(); }
}

function render() {
  if (!state) return;
  $('engines').innerHTML = '';
  for (const e of Object.values(state.engines)) {
    const s = document.createElement('span');
    s.className = `pill ${e.available ? 'ok' : 'no'}`;
    s.textContent = e.available ? `${e.label} ${e.version}` : `${e.label}: not running`;
    $('engines').append(s);
  }
  const sel = state.selection;
  $('rows').innerHTML = '';
  for (const r of state.voices) {
    const tr = document.createElement('tr');
    const chosen = sel && sel.engine === r.engine && sel.style_id === r.style_id;
    tr.className = (r.installed ? '' : 'off') + (chosen ? ' chosen' : '');
    const cell = (x) => { const td = document.createElement('td'); if (x instanceof Node) td.append(x); else td.textContent = x; tr.append(td); return td; };
    cell(r.engine_label);
    const name = cell(r.voice);
    if (!r.installed) { const w = document.createElement('div'); w.className = 'muted warn'; w.textContent = r.reason; name.append(w); }
    cell(r.style);
    if (r.installed) {
      const inp = document.createElement('input');
      inp.type = 'number'; inp.min = '0.5'; inp.max = '1.5'; inp.step = '0.05';
      inp.value = (speeds[rowKey(r)] ?? r.speed).toFixed(2);
      // Out of range: put the box back to the speed actually used (R36-F05).
      inp.onchange = () => { const v = Number(inp.value);
        if (Number.isFinite(v) && v >= 0.5 && v <= 1.5) speeds[rowKey(r)] = v;
        else { inp.value = (speeds[rowKey(r)] ?? r.speed).toFixed(2); $('msg').textContent = 'Speed must be between 0.50 and 1.50.'; } };
      cell(inp);
      const btns = document.createElement('div'); btns.className = 'btns';
      for (const c of ['P00', 'instruction', 'encouragement']) {
        const b = document.createElement('button');
        b.textContent = CLIP_LABEL[c];
        b.disabled = busy || !state.clips[c];
        if (!state.clips[c]) b.title = 'No text for this clip yet';
        b.onclick = () => play(r, c);
        btns.append(b);
      }
      cell(btns);
      const use = document.createElement('button');
      use.textContent = chosen ? 'Chosen' : 'Use this voice';
      use.disabled = busy || chosen;
      use.onclick = () => choose(r);
      cell(use);
    } else { cell('—'); cell(''); cell(''); }
    $('rows').append(tr);
  }
  const st = $('study');
  st.innerHTML = '';
  const p = (t, cls = '') => { const e = document.createElement('p'); e.textContent = t; if (cls) e.className = cls; st.append(e); return e; };
  p(sel ? `Chosen voice: ${sel.voice} · ${sel.style}, ${sel.speed.toFixed(2)}× (${sel.engine}).` : 'No voice chosen yet.');
  if (state.missing_texts.length) p(`Story text still needed before rendering: ${state.missing_texts.join(', ')}.`, 'warn');
  const b = document.createElement('button');
  b.className = 'primary'; b.textContent = 'Render the 42 study clips';
  b.disabled = busy || !sel || state.missing_texts.length > 0;
  b.onclick = renderStudy;
  st.append(b);
  if (state.study) {
    const v = state.study.voice;
    p(`Current study set (${state.study.rendered_at}): ${v.voice} · ${v.style}, ${v.speed}×, ${v.engine_label} ${v.engine_version}.`, 'muted');
    const t = document.createElement('table');
    t.innerHTML = '<thead><tr><th>Clip</th><th>File</th><th>Duration</th><th>Track</th></tr></thead>';
    const tb = document.createElement('tbody');
    for (const [k, c] of Object.entries(state.study.clips)) {
      const tr = document.createElement('tr');
      for (const x of [k, c.file, `${c.duration_s.toFixed(2)} s`, c.track_verify.ok ? 'checked' : 'problem']) {
        const td = document.createElement('td'); td.textContent = x; tr.append(td);
      }
      tb.append(tr);
    }
    t.append(tb);
    st.append(t);
  }
}

async function refresh() {
  state = await api('/api/state');
  render();
}

// Read-only mouth values for automated checks of this setup page.
window.voiceLabMouth = () => view?.mouth() ?? null;
$('stopBtn').onclick = stopPlayback;
$('model').onchange = async () => { stopPlayback(); await loadView($('model').value); };
if (!OP) { $('msg').textContent = 'Open this page with the link tools/voice_lab.py printed.'; }
else {
  loadView('existing').catch((e) => { $('msg').textContent = `Tanuki: ${e.message}`; });
  refresh().catch((e) => { $('msg').textContent = e.message; });
}
