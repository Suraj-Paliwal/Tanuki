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
  { trial_id: 't1', story_id: 'dev-a', type: 'dialogue', threshold_s: 1.0 },
  { trial_id: 't2', story_id: 'dev-b', type: 'reference' },
  { trial_id: 't3', story_id: 'dev-c', type: 'dialogue', threshold_s: 1.5 },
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
  renderAnswer();
  // The completion mark only while an answer is open (the server and the iPad check it too).
  $('markBtn').disabled = busy || !active?.answer;
  $('markBtn').textContent = active?.answer ? `Completion mark 「以上です」 · Q${active.answer.question}` : 'Completion mark 「以上です」';
  // Stop is available outside trials too: it closes the iPad microphone.
  $('stopBtn').disabled = busy || !state.claimed || state.finished;
  $('stopBtn').textContent = active ? 'Stop this story' : 'Stop (close the iPad microphone)';
  // Breaks are between trials only; Start is disabled during a break.
  $('breakBtn').disabled = busy || !!active || !state.claimed || (state.on_break && !state.break_confirmed) || state.finished;
  $('endBtn').disabled = busy || !!active || !state.claimed || state.finished;
  $('breakBtn').textContent = state.on_break ? 'End break' : 'Start break';
  $('breakBtn').classList.toggle('on', state.on_break);
  if (state.on_break && !active) {
    $('ipadState').textContent = state.break_confirmed
      ? 'On a break: the iPad shows the rest screen and its microphone is off.'
      : 'Starting the break: waiting for the iPad to close its microphone…';
  } else if (!active && state.claimed && !state.ipad_ready && state.actions > 0) {
    $('ipadState').textContent = 'On the iPad, tap "Turn on microphone and sound" before the next trial (this turns the microphone on).';
  }
  if (state.finished) $('ipadState').textContent = 'Session ended: the iPad has closed its microphone and camera.';
  renderHealth();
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
      t.practice ? 'Practice (unscored)' : t.type === 'dialogue' ? `Dialogue · ${t.threshold_s} s` : 'Reference',
      running ? badge('running', 'running')
        : done ? badge(`${done.reason ?? 'ended'}${done.fault ? ` · ${done.fault}` : ''}`,
          done.reason === 'FAULT' ? 'fault' : 'done')
        : badge('not run'),
      questionSummary(state.questions?.[t.trial_id]),
      !done ? '' : !up ? (state.finalize_failed?.includes(done.attempt_id)
        ? badge('not saved yet: keep the iPad page open', 'fault') : badge('uploading…', 'warn'))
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
  $('opNotes').textContent = '';
  for (const n of state.operator_notes ?? []) {
    $('opNotes').append(el('li', { textContent: `${n.t.slice(11, 19)}${n.trial_id ? ` · ${n.trial_id}` : ''} · ${n.text}` }));
  }
  $('notes').textContent = '';
  if (!state.notes.length) { const li = document.createElement('li'); li.textContent = 'None.'; $('notes').append(li); }
  for (const n of state.notes) { const li = document.createElement('li'); li.textContent = n; $('notes').append(li); }
}

const ROUTE = { participant_button: 'button', researcher_mark: 'mark', answer_cap: 'time', stopped: 'stopped', fault: 'fault' };
/** "button · time · –" for Q1-Q3: how each answer ended, as the iPad reported. */
function questionSummary(qs) {
  if (!qs) return '';
  return [1, 2, 3].map((k) => {
    const q = qs[String(k)];
    if (!q) return '–';
    if (q.status === 'not_reached') return 'not reached';
    return `${ROUTE[q.route] ?? q.route ?? '?'}${q.no_speech ? ' (no speech)' : ''}`;
  }).join(' · ');
}

// The open answer's time, counted up here between polls (server clock; display only, never a measure).
let answerSeenAt = null;
function renderAnswer() {
  const ans = state?.active?.answer;
  const box = $('answerState');
  box.hidden = !state?.active;
  if (!state?.active) { answerSeenAt = null; return; }
  if (!ans) {
    const used = state.active.budget_used_s;
    box.textContent = `No answer open (story or question playing, or between questions).${used != null ? ` Answer time used in this story: ${Math.round(used)} of 180 s.` : ''}`;
    answerSeenAt = null;
    return;
  }
  answerSeenAt ??= { at: performance.now(), elapsed: state.answer_elapsed_s ?? 0, key: `${ans.question_id}/${ans.version}` };
  const secs = answerSeenAt.elapsed + (performance.now() - answerSeenAt.at) / 1000;
  const used = (ans.budget_used_s ?? 0) + secs;
  box.textContent = `Q${ans.question} of 3 answering: ${Math.floor(secs)} s of ${Math.round(ans.cap_s ?? 90)} s · `
    + `story answer time ${Math.floor(used)} of 180 s (approximate; the iPad keeps the real time).`;
}
setInterval(() => { if (state?.active?.answer) renderAnswer(); }, 1000);

async function watch() {
  let after = -1;
  for (;;) {
    try {
      state = await api(`/api/op/state?session_id=${encodeURIComponent(sid)}&after=${after}`);
      after = state.version;
      const ans = state.active?.answer;
      if (answerSeenAt && (!ans || answerSeenAt.key !== `${ans.question_id}/${ans.version}`)) answerSeenAt = null;
      if (answerSeenAt && ans) answerSeenAt = { at: performance.now(), elapsed: state.answer_elapsed_s ?? 0, key: answerSeenAt.key };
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
$('endBtn').onclick = () => {
  if (confirm('End the session? The iPad closes its microphone and shows the thank-you screen. No further trial can run in this session.')) act('end_session');
};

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
    if (unknown) wrap.append(el('p', { className: 'muted', textContent: 'The record cannot tell whether the encouragement was audible (a recovered attempt, or stopped at its first word): choose n/a if it was not heard.' }));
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
/** Camera and video, only when the session saves video (optional, separate consent; D15). */
function cameraBadges() {
  const mode = state.setup?.camera?.mode ?? 'off';
  if (mode !== 'record') return [badge('Camera: off (no video consent or not chosen)')];
  const cam = state.camera ?? {};
  const vids = Object.values(state.videos ?? {});
  return [
    badge(cam.fault ? `Camera: fault (${cam.fault})` : `Camera: ${cam.on ? 'on' : 'off'} · saves video`, cam.fault ? 'fault' : cam.on ? 'done' : 'warn'),
    badge(cam.recording ? 'Video: recording this story' : 'Video: not recording', cam.recording ? 'running' : ''),
    badge(`Videos complete: ${vids.filter((v) => v.complete).length}/${vids.length}`, vids.some((v) => !v.complete) ? 'warn' : ''),
  ];
}

/** Separate states, never one green badge for everything (ui/ux.md 5 Session). */
function renderHealth() {
  const h = $('health');
  h.replaceChildren();
  const ups = Object.values(state.uploads ?? {});
  h.append(
    // As the iPad reports it, not "ready" (R57-F05).
    badge(state.mic_open ? 'Microphone: open' : 'Microphone: off', state.mic_open ? 'done' : ''),
    badge(state.active ? 'Audio: recording this story' : 'Audio: not recording', state.active ? 'running' : ''),
    ...cameraBadges(),
    // The iPad's microphone check (levels only): a voice too close to the room noise is hard to
    // hear and to detect (2026-12-09).
    state.mic_check ? badge(`Mic check: ${{ good: 'good', quiet: 'quiet: move closer', too_quiet: 'too quiet', no_input: 'no sound from the microphone' }[state.mic_check.verdict] ?? state.mic_check.verdict}`
      + (state.mic_check.speech_dbfs != null && state.mic_check.snr_db != null ? ` (voice ${state.mic_check.speech_dbfs} dBFS, ${state.mic_check.snr_db} dB above the room)` : ''),
    state.mic_check.verdict === 'good' ? 'done' : 'warn')
      : badge(state.mic_open ? 'Mic check: not done since the microphone was turned on' : 'Mic check: not done', 'warn'),
    badge(`Audio uploads verified: ${ups.filter((u) => u.upload_complete).length}/${ups.length}`,
      ups.some((u) => !u.upload_complete) ? 'fault' : ''),
  );
  if (state.protocol !== 'question-v1') h.append(badge('Earlier design (free recall): not this study', 'warn'));
  const pk = state.plan_kind;
  if (pk && pk !== 'allocation') h.append(badge(pk === 'development' ? 'Development plan: not study data' : 'Candidate allocation: not study data', 'warn'));
}

$('noteBtn').onclick = async () => {
  const text = $('noteText').value.trim();
  if (!text || !sid) return;
  try { await api('/api/op/note', { session_id: sid, text }); $('noteText').value = ''; } catch (e) { $('actMsg').textContent = `Note not saved: ${e.message}`; }
};
$('exportBtn').onclick = async () => {
  $('exportBtn').disabled = true;
  $('exportMsg').textContent = 'Exporting…';
  try {
    const r = await api('/api/op/export', {});
    $('exportMsg').textContent = `Written: ${r.folder} (${r.files.join(', ')}). ${r.sessions} session(s); `
      + `${r.participants.study} study participant(s), ${r.participants.other} other; ${r.problems} problem(s) listed in summary.json.`;
  } catch (e) { $('exportMsg').textContent = `Export failed: ${e.message}`; }
  finally { $('exportBtn').disabled = false; }
};
$('scoreLink').href = `./score.html#op=${encodeURIComponent(OP)}`;
$('behaviorLink').href = `./behavior.html#op=${encodeURIComponent(OP)}`;
$('replayLink').href = `./replay.html#op=${encodeURIComponent(OP)}`;
for (const r of document.querySelectorAll('input[name="planSrc"]')) {
  r.onchange = () => { $('plan').hidden = planSource() !== 'dev'; };
}
function planSource() { return document.querySelector('input[name="planSrc"]:checked').value; }

/** The setup as the server validates it (experiment_server.validate_setup). */
function setupFromForm() {
  const mode = $('camMode').value;
  return {
    participant_id: $('pid').value.trim(), language: $('lang').value,
    consent: { confirmed: $('cDoc').checked, version: $('cVer').value.trim() || null, audio: $('cAudio').checked,
      video: $('cVideo').checked,
      // Not ticked = not permitted (consent form, secondary use).
      secondary_use: { analysis_data: $('suData').checked, audio: $('suAudio').checked } },
    camera: mode === 'record' ? { mode, failure_policy: $('camPolicy').value } : { mode: 'off' },
  };
}
$('camMode').onchange = () => { $('policyBox').hidden = $('camMode').value !== 'record'; };

$('createBtn').onclick = async () => {
  $('createBtn').disabled = true;
  try {
    const setup = setupFromForm();
    const body = { session_id: $('sid').value.trim(), avatar: $('avatar').value, setup, voice_set: $('voiceSet').value || undefined };
    if (planSource() === 'dev') body.plan = JSON.parse($('plan').value);
    else body.use_allocation = true;
    const out = await api('/api/op/session', body);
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
let defaultProblems = [];
$('voiceSet').addEventListener('change', () => {
  if (!$('create').hidden) {
    $('createBtn').disabled = defaultProblems.length > 0 && !$('voiceSet').value;
    if (!$('createBtn').disabled) $('createMsg').textContent = $('voiceSet').value ? 'Using the chosen voice set.' : '';
  }
});
async function stimulusStatus() {
  if (!OP || $('create').hidden) return;
  try {
    const r = await api('/api/op/sessions');
    const st = r.stimuli || {};
    // Materials and allocation status, as the files say (draft materials say so; R55-F12).
    $('materials').textContent = `Story texts: ${r.texts_status ?? 'unknown'}. Rating questions: ${r.ratings?.version} (${r.ratings?.status}).`;
    const va = r.video_approval || {};
    $('videoGate').textContent = va.approved
      ? `Video approved for study sessions with consent version(s): ${(va.consent_versions || []).join(', ') || 'none listed'}.`
      : `Video is not yet approved for study sessions${va.problem ? ` (${va.problem})` : ' (amended protocol pending)'}: only a development plan can record video.`;
    // Every rendered voice is an option, at its rate-matched speed (researcher, 2026-12-07).
    const sel = $('voiceSet');
    const have = new Set([...sel.options].map((o) => o.value));
    for (const v of r.voice_sets ?? []) {
      if (have.has(v.key)) continue;
      const o = el('option', { value: v.key,
        textContent: `${v.voice} · ${v.style} · ${v.speed}× (${v.engine}${v.kind === 'study' ? '' : ', draft clips'})`
          + (v.problems.length ? ' — files need attention' : '') });
      o.disabled = v.problems.length > 0;
      sel.append(o);
    }
    const al = r.allocation || {};
    $('allocInfo').textContent = al.missing ? `No allocation table: ${al.missing}. Use a development plan.`
      : `Allocation ${al.version} (${al.status}${al.status === 'frozen' ? '' : ': sessions from it are not study data'}), `
        + `${al.participants.length} participant(s), sha256 ${al.sha256}.`
        + (al.errors.length ? ` ERRORS: ${al.errors.join('; ')}` : '')
        + (al.warnings.length ? ` Warnings: ${al.warnings.join('; ')}` : '');
    // The default clips matter only when no voice set is chosen (R59-F04).
    defaultProblems = st.problems ?? [];
    if (st.problems?.length && !$('voiceSet').value) {
      $('createMsg').textContent = `Stimulus files need attention before a session can start: ${st.problems.join('; ')}. Choose a voice instead, or fix the default clips.`;
      $('createBtn').disabled = true;
    } else if (st.problems?.length) {
      $('createBtn').disabled = false;
      $('createMsg').textContent = 'Using the chosen voice set (the default clips need attention).';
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

// A new link pasted into an open tab changes only the #fragment, which does not reload the
// page: reload so the new operator credential is read (2026-12-07).
addEventListener('hashchange', () => { if (new URLSearchParams(location.hash.slice(1)).get('op')) location.reload(); });
