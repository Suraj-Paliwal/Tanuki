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
async function act(kind, trialId, reason) {
  if (busy) return;
  busy = true; render();
  try {
    const a = await api('/api/op/action', { session_id: sid, kind, trial_id: trialId, reason });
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
  // Breaks are between trials only; Start is disabled during a break.
  $('breakBtn').disabled = busy || !!active || !state.claimed || (state.on_break && !state.break_confirmed);
  $('breakBtn').textContent = state.on_break ? 'End break' : 'Start break';
  $('breakBtn').classList.toggle('on', state.on_break);
  if (state.on_break && !active) {
    $('ipadState').textContent = state.break_confirmed
      ? 'On a break: the iPad shows the rest screen and its microphone is off.'
      : 'Starting the break: waiting for the iPad to close its microphone…';
  } else if (!active && state.claimed && !state.ipad_ready && state.actions > 0) {
    $('ipadState').textContent = 'On the iPad, tap "Turn on microphone and sound" before the next trial (this turns the microphone on).';
  }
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
      b.disabled = busy || !!active || !state.claimed || !state.ipad_ready || state.on_break;
      b.onclick = () => act('start_trial', t.trial_id);
      td.append(b);
    }
    tr.append(td); tb.append(tr);
  }
  // Refresh the ratings when an attempt is saved on the server (its record exists only then), not
  // just when it ends (R53-F01).
  const doneKey = [...Object.values(state.done).map((d) => d.attempt_id), ...Object.keys(state.uploads)].join(',');
  if (doneKey !== ratingsKey) { ratingsKey = doneKey; loadRatings(); }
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
$('stopBtn').onclick = async () => {
  const reason = $('stopReason').value;
  $('stopReason').value = 'researcher';        // never carried over to the next Stop (R53-F04)
  await act('stop', undefined, reason);
};
$('breakBtn').onclick = () => act(state?.on_break ? 'break_end' : 'break_start');

// --- ratings (goal.md 3: two five-point ratings after each trial) ----------------------------
// Asked aloud after the trial; typed here. "Skipped" (asked, not answered) and "n/a" (no
// encouragement played: the interruption question does not apply) are never numbers.
let ratingsKey = null;
const ratingDrafts = new Map();          // attempt key -> { values, note } not yet saved

function el(tag, props = {}, ...kids) { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; }

async function loadRatings() {
  if (!sid) return;
  let r;
  try { r = await api(`/api/op/ratings?session_id=${encodeURIComponent(sid)}`); } catch (e) { $('ratingsStatus').textContent = `Ratings: ${e.message}`; return; }
  $('ratingsCard').hidden = r.attempts.length === 0;
  $('ratingsStatus').replaceChildren(r.status === 'placeholder'
    ? el('span', { className: 'placeholder-warn', textContent: `Placeholder question wording (${r.version}): not approved for participants. The researcher supplies the final wording in config/ratings.json.` })
    : r.status === 'draft'
      ? el('span', { className: 'placeholder-warn', textContent: `Draft question wording (${r.version}): not yet reviewed by native speakers or approved.` })
      : `Questions ${r.version}.`);
  const box = $('ratings');
  box.replaceChildren();
  for (const a of r.attempts) box.append(ratingForm(a, r.questions));
}

function ratingForm(a, questions) {
  const key = `${a.trial_id}/${a.attempt_id}`;
  const saved = a.rating?.values ?? null;
  const draft = ratingDrafts.get(key) ?? { values: { ...(saved ?? {}) }, note: a.rating?.note ?? '' };
  ratingDrafts.set(key, draft);
  const wrap = el('div', { className: 'rating' },
    el('div', {}, el('strong', { textContent: `${a.trial_id} (${a.attempt_id})` }), ' ',
      badge(a.terminal ?? 'ended', a.terminal === 'FAULT' ? 'fault' : 'done'), ' ',
      saved ? badge('rated', 'done') : badge('not rated', 'warn')));
  for (const q of questions) {
    // encouragement_played: true, false, or null when the record cannot tell (recovered attempt).
    const unknown = q.applies !== 'always' && a.encouragement_played === null;
    const applies = q.applies === 'always' || a.encouragement_played !== false;
    if (!applies) draft.values[q.id] = 'n/a';
    wrap.append(el('p', { className: 'q', textContent: `${q.label_ja}  ${q.label_en}` }));
    const scale = el('div', { className: 'scale' });
    const choices = applies ? [1, 2, 3, 4, 5, 'skipped', ...(unknown ? ['n/a'] : [])] : ['n/a'];
    if (unknown) wrap.append(el('p', { className: 'muted', textContent: 'The record cannot tell whether the encouragement played (recovered attempt): choose n/a if it did not.' }));
    for (const c of choices) {
      const id = `r-${key}-${q.id}-${c}`.replace(/[^A-Za-z0-9_-]/g, '_');
      const input = el('input', { type: 'radio', name: `r-${key}-${q.id}`, id, checked: draft.values[q.id] === c, disabled: !applies });
      input.onchange = () => { draft.values[q.id] = c; };
      const text = typeof c === 'number' ? `${c}${q.anchors_ja?.[c - 1] ? ` ${q.anchors_ja[c - 1]}` : ''}`
        : c === 'skipped' ? 'skipped (asked, not answered)' : unknown ? 'n/a' : 'n/a: no encouragement played';
      scale.append(el('label', { htmlFor: id }, input, text));
    }
    wrap.append(scale);
  }
  const note = el('input', { value: draft.note, placeholder: 'Note (optional)' });
  note.oninput = () => { draft.note = note.value; };
  const msg = el('span', { className: 'muted' });
  const save = el('button', { textContent: saved ? 'Save changes' : 'Save rating' });
  save.onclick = async () => {
    if (!questions.every((q) => draft.values[q.id] !== undefined)) { msg.textContent = 'Answer both, or mark them skipped.'; return; }
    save.disabled = true;
    try {
      await api('/api/op/rating', { session_id: sid, trial_id: a.trial_id, attempt_id: a.attempt_id,
        values: draft.values, note: draft.note, replaces: a.rating_version });
      ratingDrafts.delete(key);
      msg.textContent = 'Saved.';
      loadRatings();
    } catch (e) { msg.textContent = `Not saved: ${e.message}`; save.disabled = false; }
  };
  wrap.append(el('div', { style: 'display:flex; gap:8px; align-items:center; margin-top:6px' }, note, save, msg));
  return wrap;
}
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
