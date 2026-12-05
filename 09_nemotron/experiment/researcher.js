// Researcher page: create a session, then Start, Completion mark and Stop.
// Actions go to the server, which relays them to the iPad; the iPad decides
// all timing. The completion mark therefore arrives late by the network
// delay (goal.md section 9), which the completion-suppression test measures.
const $ = (id) => document.getElementById(id);

const opFromHash = new URLSearchParams(location.hash.slice(1)).get('op');
const sidFromHash = new URLSearchParams(location.hash.slice(1)).get('sid');   // reopen an existing session
if (sidFromHash) sessionStorage.setItem('sessionId', sidFromHash);
if (opFromHash || sidFromHash) { if (opFromHash) sessionStorage.setItem('opToken', opFromHash); history.replaceState(null, '', location.pathname); }
const OP = sessionStorage.getItem('opToken') || '';

const DEV_PLAN = [
  { trial_id: 'practice', story_id: 'dev-practice', type: 'reference' },
  { trial_id: 't1', story_id: 'dev-a', type: 'dialogue', threshold_s: 0.5 },
  { trial_id: 't2', story_id: 'dev-b', type: 'reference' },
  { trial_id: 't3', story_id: 'dev-c', type: 'dialogue', threshold_s: 2.0 },
];
$('plan').value = JSON.stringify(DEV_PLAN, null, 1);

async function api(path, json) {
  const res = await fetch(path, {
    method: json ? 'POST' : 'GET', cache: 'no-store',
    headers: { Authorization: `Bearer ${OP}`, ...(json ? { 'Content-Type': 'application/json' } : {}) },
    body: json ? JSON.stringify(json) : undefined,
  });
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { data = { error: text }; }
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

let sid = sessionStorage.getItem('sessionId');
let busy = false;
let state = null;

/** One action at a time: buttons stay disabled until the server answers
 * (no double clicks, goal.md section 9). */
async function act(kind, trialId) {
  if (busy) return;
  busy = true; render();
  try {
    const a = await api('/api/op/action', { session_id: sid, kind, trial_id: trialId });
    $('actMsg').textContent = `${kind} sent (action ${a.id})`;
  } catch (e) {
    $('actMsg').textContent = `${kind} refused: ${e.message}`;
  } finally { busy = false; render(); }
}

function badge(text, kind = '') {
  const b = document.createElement('span');
  b.className = `badge ${kind}`;
  b.textContent = text;
  return b;
}

function setConn(kind, text) {
  const c = $('conn');
  c.hidden = false;
  c.className = `pill ${kind}`;
  c.textContent = text;
}

function render() {
  if (!state) return;
  $('live').hidden = false;
  $('liveSid').textContent = `· ${state.session_id} · ${state.avatar === 'boy' ? "Boy's Tanuki" : 'existing Tanuki'}`;
  const silent = state.ipad_silent_s;
  const active = state.active;
  if (!state.claimed) setConn('wait', 'iPad not connected');
  else if (silent > 20) setConn('bad', `iPad silent ${silent} s`);
  else if (!state.ipad_ready) setConn('wait', 'iPad connected · audio not enabled');
  else setConn('ok', 'iPad ready');
  $('ipadState').textContent = active ? `Running ${active.trial_id} (${active.attempt_id}).`
    : state.claimed ? 'No trial running. Start the next trial from the list.' : 'Open the iPad link on the participant iPad.';
  $('markBtn').disabled = busy || !active;
  $('stopBtn').disabled = busy || !active;
  const tb = $('trials');
  tb.textContent = '';
  for (const t of state.plan) {
    const done = state.done[t.trial_id];
    const up = done ? state.uploads[`${t.trial_id}/${done.attempt_id}`] : null;
    const running = active?.trial_id === t.trial_id;
    const tr = document.createElement('tr');
    if (running) tr.className = 'running';
    const cells = [
      t.trial_id,
      t.type === 'dialogue' ? `Dialogue · ${t.threshold_s} s` : 'Reference',
      running ? badge('running', 'running')
        : done ? badge(`${done.reason ?? 'ended'}${done.fault ? ` · ${done.fault}` : ''}`,
          done.reason === 'FAULT' ? 'fault' : 'done')
        : badge('not run'),
      !done ? '' : !up ? badge('uploading…', 'warn')
        : up.upload_complete ? (up.recording_continuous ? badge('saved', 'done') : badge('saved · gaps', 'warn'))
        : badge(`problem: ${up.problems.join('; ')}`, 'fault'),
    ];
    for (const v of cells) {
      const td = document.createElement('td');
      if (typeof v === 'string') td.textContent = v; else td.append(v);
      tr.append(td);
    }
    const td = document.createElement('td');
    if (!done && !running) {
      const b = document.createElement('button');
      b.textContent = 'Start';
      b.disabled = busy || !!active || !state.claimed || !state.ipad_ready;
      b.onclick = () => act('start_trial', t.trial_id);
      td.append(b);
    }
    tr.append(td); tb.append(tr);
  }
  $('notes').textContent = '';
  if (!state.notes.length) { const li = document.createElement('li'); li.textContent = 'None.'; $('notes').append(li); }
  for (const n of state.notes) { const li = document.createElement('li'); li.textContent = n; $('notes').append(li); }
}

async function watch() {
  let after = -1;
  for (;;) {
    try {
      state = await api(`/api/op/state?session_id=${encodeURIComponent(sid)}&after=${after}`);
      after = state.version;
      render();
    } catch (e) {
      setConn('bad', 'Server unreachable');
      $('ipadState').textContent = `Server unreachable: ${e.message}`;
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
}

$('markBtn').onclick = () => act('completion_mark');
$('stopBtn').onclick = () => act('stop');
$('createBtn').onclick = async () => {
  $('createBtn').disabled = true;
  try {
    const plan = JSON.parse($('plan').value);
    const out = await api('/api/op/session', { session_id: $('sid').value.trim(), plan, avatar: $('avatar').value });
    sid = out.session_id;
    sessionStorage.setItem('sessionId', sid);
    $('ipadUrl').textContent = out.ipad_url;
    if (out.ipad_qr?.startsWith('data:image/svg+xml')) {
      $('ipadQr').src = out.ipad_qr; $('ipadQr').hidden = false; $('ipadQrHint').hidden = false;
    }
    $('link').hidden = false;
    $('create').hidden = true;
    watch();
  } catch (e) {
    $('createMsg').textContent = e.message;
    $('createBtn').disabled = false;
  }
};

// Offer only the models this server can serve; show any stimulus file that
// needs attention. Re-read every 10 s while the form is shown, so a re-render
// in the Voice Preview shows here (R38-F04).
let avatarsMarked = false;
async function stimulusStatus() {
  if (!OP || $('create').hidden) return;
  try {
    const r = await api('/api/op/sessions');
    const st = r.stimuli || {};
    if (st.problems?.length) {
      $('createMsg').textContent = `Stimulus files need attention before a session can start: ${st.problems.join('; ')}`;
      $('createBtn').disabled = true;
    } else {
      $('createBtn').disabled = false;
      if (st.kind) $('createMsg').textContent = `Stimuli: ${st.kind}, ${st.clips} clips${st.voice ? ` · ${st.voice.voice} · ${st.voice.style} ${st.voice.speed}×` : ''}`;
    }
    if (!avatarsMarked && r.avatars) {
      avatarsMarked = true;
      for (const o of [...$('avatar').options]) if (!r.avatars.includes(o.value)) { o.disabled = true; o.textContent += ' (not available)'; }
    }
  } catch { /* the create call reports errors */ }
}
stimulusStatus();
setInterval(stimulusStatus, 10000);
if (!OP) $('createMsg').textContent = 'Open this page with the link the server printed.';
if (sid) { $('create').hidden = true; watch(); }
