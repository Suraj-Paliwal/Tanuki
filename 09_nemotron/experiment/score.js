// Scoring page (M5-003): listen to an attempt's recording and record, per story unit,
// whether it was recalled and where it was said. The server (score_api.py) checks and
// stores the sheet; scoring.py does every calculation. Times are taken from the player's
// position and saved on the session's audio clock (file start + position), so a position
// in a file is never stored as a time (M5-001 R45-F01, R46-F01).
//
// Entries are never thrown away by changing the scorer ID or the Adjudicate box: a form
// holding entries keeps them, and saving stores them under the name now shown (R48-F01).
import { clockAt, formFrom, hasEntries, buildSheet, onNameChange, replacing, ruleFourProblems, pageWindows, partProblems } from './score_core.js';

const $ = (id) => document.getElementById(id);

const fromHash = new URLSearchParams(location.hash.slice(1)).get('op');
if (fromHash) { sessionStorage.setItem('opToken', fromHash); history.replaceState(null, '', location.pathname); }
const OP = sessionStorage.getItem('opToken') || '';

async function api(path, json) {
  const res = await fetch(path, {
    method: json ? 'POST' : 'GET', cache: 'no-store',
    headers: { Authorization: `Bearer ${OP}`, ...(json ? { 'Content-Type': 'application/json' } : {}) },
    body: json ? JSON.stringify(json) : undefined,
  });
  if (!res.ok) {
    const text = await res.text();
    let msg = text; try { msg = JSON.parse(text).error || text; } catch { /* plain text */ }
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return res;
}
const getJSON = async (path) => (await api(path)).json();
const fmt = (t) => (t === null || t === undefined ? '–' : Number(t).toFixed(3));
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

let view = null;          // the open attempt
let form = null;          // see score_core.formFrom
let loadedFrom = null;    // the sheet name the form was loaded from, or null
let savedState = null;    // the form as last loaded or saved: entries differing from it are unsaved
const unsaved = () => form !== null && hasEntries(form) && JSON.stringify(form) !== savedState;
let active = null;        // { audio, file } of the player last used
const urls = [];

$('scorer').value = sessionStorage.getItem('scorer') || '';
$('scorer').addEventListener('change', () => { sessionStorage.setItem('scorer', $('scorer').value.trim()); nameChanged(); });
$('adjudicate').addEventListener('change', () => { $('adjFields').hidden = !$('adjudicate').checked; nameChanged(); });

function badge(text, cls = '') { return el('span', { className: `badge ${cls}`, textContent: text }); }

function stateBadge(a) {
  const main = a.scored ? badge(`scored ${a.full_units}`, 'ok')
    : a.needs_review ? badge('needs review', 'bad')
      : a.outcome ? badge(a.outcome.toLowerCase(), 'warn')
        : a.scorers.length ? badge(`${a.scorers.length} sheet(s)`) : badge('not scored');
  // The preselected double-scored subset stays marked whatever the scoring state (R55-F06).
  return a.double_score ? el('span', {}, main, ' ', badge('double-score')) : main;
}

async function loadList(select) {
  try {
    const { attempts, problems } = await getJSON('/api/op/score/attempts');
    const body = $('list');
    body.replaceChildren();
    for (const a of attempts) {
      // How it ended, whether the recording arrived whole, and the scoring state: separate (ui/ux.md 5).
      const ended = badge((a.terminal ?? 'unfinished').toLowerCase(), a.terminal === 'FAULT' || a.terminal === 'ABORTED' ? 'warn' : '');
      const upload = a.upload_ok ? badge('recording ok', 'ok') : badge('recording incomplete', 'bad');
      const tr = el('tr', {}, el('td', { textContent: `${a.session_id} / ${a.trial_id} / ${a.attempt_id}` }),
        el('td', { textContent: a.story_id ?? '' }), el('td', {}, ended, ' ', upload, ' ', stateBadge(a)));
      tr.dataset.key = `${a.session_id}/${a.trial_id}/${a.attempt_id}`;
      if (select === tr.dataset.key) tr.className = 'sel';
      tr.addEventListener('click', () => open(a));
      body.append(tr);
    }
    $('listMsg').textContent = attempts.length ? (problems.length ? `${problems.length} record(s) could not be read; see the export's problems.` : '')
      : 'No recorded attempts in this data root.';
  } catch (e) { $('listMsg').textContent = `Cannot list attempts: ${e.message}`; }
}

function fileAt(t) {
  return view.files.find((f) => t >= f.start && t <= f.start + f.duration) ?? null;
}

function seek(t) {
  const f = fileAt(t);
  if (!f) { $('saveMsg').textContent = `${fmt(t)} is not in the recording`; return; }
  const audio = document.querySelector(`audio[data-file="${f.index}"]`);
  audio.currentTime = Math.max(0, t - f.start);
  active = { audio, file: f };
  showClock();
}

function now() { return active ? clockAt(active.file, active.audio.currentTime) : null; }
function showClock() { $('clock').textContent = fmt(now()); }

async function open(a) {
  if (unsaved() && !confirm('Leave this attempt? Unsaved entries will be lost.')) return;
  for (const u of urls.splice(0)) URL.revokeObjectURL(u);
  active = null;
  const q = `session_id=${encodeURIComponent(a.session_id)}&trial_id=${encodeURIComponent(a.trial_id)}&attempt_id=${encodeURIComponent(a.attempt_id)}`;
  try { view = await getJSON(`/api/op/score/attempt?${q}`); } catch (e) { $('listMsg').textContent = e.message; return; }
  view.q = q;
  for (const tr of $('list').children) tr.className = tr.dataset.key === `${a.session_id}/${a.trial_id}/${a.attempt_id}` ? 'sel' : '';
  $('work').hidden = false;
  $('title').textContent = `${view.session_id} / ${view.trial_id} / ${view.attempt_id} · story ${view.story_id ?? '?'}`;
  // Draft materials say so where they are used (R55-F12).
  $('storyReview').textContent = view.story_review ? `Story key: ${view.story_review}` : '';
  const players = $('players');
  players.replaceChildren();
  if (!view.files.length) players.append(el('p', { className: 'muted', textContent: 'This attempt has no recording file.' }));
  if (view.recording_continuous === false) players.append(el('p', { className: 'muted', textContent: 'The recording has gaps: one player per continuous part.' }));
  if (view.upload_complete === false) players.append(el('p', { className: 'muted', textContent: 'The upload is incomplete: some audio never reached the server.' }));
  // The iPad records with no automatic gain, so a voice from a metre away can be 50-60 dB below
  // full scale (2026-12-09). The players get an amplified listening copy; the saved recording
  // and every time are unchanged.
  const vol = el('select', {}, ...[['auto', 'Automatic'], ['0', 'As recorded (+0 dB)'], ['12', '+12 dB'], ['24', '+24 dB'], ['36', '+36 dB'], ['48', '+48 dB']]
    .map(([v, t]) => el('option', { value: v, textContent: t, selected: v === (sessionStorage.getItem('listenGain') || 'auto') })));
  vol.style.width = 'auto';
  players.append(el('div', { className: 'row' }, el('span', { className: 'muted', textContent: 'Listening volume' }), vol,
    el('span', { className: 'muted', textContent: 'an amplified listening copy; the recording itself is unchanged' })));
  const loadAudio = (audio, f) => {
    const volMsg = audio.volMsg;
    const pos = audio.currentTime || 0;
    api(`/api/op/score/audio?${view.q}&file=${f.index}&gain=${vol.value}`).then(async (r) => {
      const g = r.headers.get('X-Listening-Gain-dB');
      const b = await r.blob();
      const u = URL.createObjectURL(b); urls.push(u); audio.src = u;
      if (pos) audio.addEventListener('loadedmetadata', () => { audio.currentTime = pos; }, { once: true });
      if (g !== null) volMsg.textContent = Number(g) > 0 ? ` · amplified +${Number(g).toFixed(0)} dB` : ' · as recorded';
    }).catch((e) => players.append(el('p', { className: 'muted', textContent: `Audio part ${f.index + 1}: ${e.message}` })));
  };
  const loaded = [];
  for (const f of view.files) {
    const audio = el('audio', { controls: true, preload: 'metadata' });
    audio.dataset.file = f.index;
    for (const ev of ['play', 'seeked', 'timeupdate']) audio.addEventListener(ev, () => { active = { audio, file: f }; showClock(); });
    audio.volMsg = el('span');                  // this part's own gain (R66-F06)
    players.append(el('div', { className: 'muted' }, `Part ${f.index + 1}: session clock ${fmt(f.start)} to ${fmt(f.start + f.duration)}`, audio.volMsg), audio);
    loadAudio(audio, f);
    loaded.push([audio, f]);
  }
  vol.addEventListener('change', () => { sessionStorage.setItem('listenGain', vol.value); for (const [au, f] of loaded) loadAudio(au, f); });
  const m = view.markers;
  const markers = $('markers');
  markers.replaceChildren();
  const ROUTE = { participant_button: 'End answer button', researcher_mark: 'researcher mark', answer_cap: 'time limit',
    stopped: 'stopped', fault: 'fault' };
  // A question-based story: one answer per question, each with its own start, end and encouragement.
  for (const w of view.answers ?? []) {
    if (typeof w.start !== 'number') { markers.append(badge(`Q${w.index}: not reached`, 'warn')); continue; }
    markers.append(el('button', { className: 'secondary', textContent: `Q${w.index} answer ${fmt(w.start)}–${fmt(w.end)} (${ROUTE[w.route] ?? w.route ?? '?'})`,
      onclick: () => seek(w.start) }));
    if (typeof w.encouragement === 'number') markers.append(el('button', { className: 'secondary', textContent: `Q${w.index} encouragement ${fmt(w.encouragement)}`, onclick: () => seek(w.encouragement) }));
  }
  const legacy = !(view.answers ?? []).length;
  for (const [label, t] of [['Recall start', legacy ? m.recall_zero : null], ['Encouragement', legacy ? m.encouragement_audible_start : null],
    ['Completion mark (researcher)', legacy ? m.completion_mark_at : null], [`End: ${m.terminal ?? '?'}`, m.terminal_at]]) {
    if (t === null || t === undefined) continue;
    markers.append(el('button', { className: 'secondary', textContent: `${label} ${fmt(t)}`, onclick: () => seek(t) }));
  }
  if (m.no_speech) markers.append(badge('no speech detected before the cap', 'warn'));
  const tx = view.transcript;
  $('transcriptBox').hidden = !tx;
  if (tx) {
    $('transcriptTitle').textContent = `Transcript (${tx.status === 'machine-draft' ? 'machine draft' : tx.status}, ${tx.segments.length} line(s))`;
    $('transcript').replaceChildren(...tx.segments.map((sg) => el('div', {},
      el('a', { href: '#', className: 't', textContent: fmt(sg.start), onclick: (e) => { e.preventDefault(); seek(sg.start); } }),
      ' ', el('span', { textContent: sg.text }))));
  }
  form = null;
  nameChanged();
}

function sheetName() { return $('adjudicate').checked ? 'adjudicated' : $('scorer').value.trim(); }

/** The scorer ID or the Adjudicate box changed (or an attempt opened). A form holding entries
 *  is kept; an empty one loads the saved sheet for the new name. An adjudicator with no
 *  adjudicated sheet yet starts from their own scorer sheet, if they saved one. */
function nameChanged() {
  if (!view) return;
  const name = sheetName();
  const d = onNameChange({ form, savedState, sheets: view.sheets, name, scorer: $('scorer').value.trim() });
  if (d.action === 'keep') {
    // The message says what Save will do (R50-F01).
    const ask = replacing({ name, loadedFrom, versions: view.sheet_versions }).ask;
    $('saveMsg').textContent = `Your unsaved entries are kept and will be saved as "${name || '?'}".`
      + (ask ? ` A saved sheet "${name}" exists: you will be asked before it is replaced.` : '');
    return;
  }
  const source = d.source;
  form = formFrom(source ? view.sheets[source] : null);
  // Only a sheet loaded under its own name counts as opened here: an adjudicator who started
  // from their scorer sheet has not opened it for replacing (R50-F01).
  loadedFrom = source === name ? source : null;
  savedState = source === name ? JSON.stringify(form) : null;
  $('saveMsg').textContent = source === name ? `Loaded the saved sheet "${name}".`
    : source ? `Started from your sheet "${source}": the adjudicated sheet must hold every final decision.` : '';
  $('result').textContent = '';
  render();
}

function render() {
  const body = $('units');
  body.replaceChildren();
  view.units.forEach((text, i) => {
    const box = el('input', { type: 'checkbox', checked: form.credited[i] });
    box.style.width = 'auto';
    box.addEventListener('change', () => { form.credited[i] = box.checked; render(); });   // R56-F03
    const times = el('div', { className: 'times' });
    for (const t of form.evidence[i]) {
      times.append(el('span', { className: 't' },
        el('a', { href: '#', textContent: fmt(t), onclick: (e) => { e.preventDefault(); seek(t); } }),
        el('button', { textContent: '×', title: 'remove', onclick: () => { form.evidence[i] = form.evidence[i].filter((x) => x !== t); render(); } })));
    }
    const mark = el('button', { className: 'secondary', textContent: 'Mark now', onclick: () => {
      const t = now();
      if (t === null) { $('saveMsg').textContent = 'Play the recording first.'; return; }
      form.evidence[i] = [...new Set([...form.evidence[i], t])].sort((a, b) => a - b);
      form.credited[i] = true;
      render();
    } });
    // A wrong or contradicting version: where it was said. Final credit stays the scorer's call
    // (the last clearly intended version counts; an unresolved contradiction is 0).
    for (const t of form.wrong[i]) {
      times.append(el('span', { className: 't wrong', title: 'wrong version' },
        el('a', { href: '#', textContent: `✗ ${fmt(t)}`, onclick: (e) => { e.preventDefault(); seek(t); } }),
        el('button', { textContent: '×', title: 'remove', onclick: () => { form.wrong[i] = form.wrong[i].filter((x) => x !== t); render(); } })));
    }
    const markWrong = el('button', { className: 'secondary', textContent: 'Mark wrong', title: 'an incorrect or contradicting version ends here', onclick: () => {
      const t = now();
      if (t === null) { $('saveMsg').textContent = 'Play the recording first.'; return; }
      form.wrong[i] = [...new Set([...form.wrong[i], t])].sort((a, b) => a - b);
      // The last version is now a wrong one (rule 4; R55-F03), if it is inside the scored interval.
      const wins = pageWindows(view, form);
      if (wins.some((w) => t >= w.start && t <= w.end)) form.credited[i] = false;
      else $('saveMsg').textContent = `${fmt(t)} is outside the scored ${wins.length > 1 ? 'answers' : 'interval'}: it does not change the credit.`;
      render();
    } });
    const flag = (key, label, title) => {
      const c = el('input', { type: 'checkbox', checked: form[key][i], title });
      c.style.width = 'auto';
      c.addEventListener('change', () => { form[key][i] = c.checked; if (key !== 'uncertain' && c.checked) form.credited[i] = false; render(); });
      return el('label', { className: 'muted small', title }, c, ` ${label}`);
    };
    // A compound unit (e.g. a place and a day): when each required detail was said, so a cut that
    // removes one of them no longer credits the unit (review.md 3).
    const parts = el('div', { className: 'times small' });
    form.parts[i].forEach((p, k) => parts.append(el('span', { className: 't' }, `detail ${k + 1}: ${p.map(fmt).join(', ') || 'not marked'} `,
      el('button', { textContent: '+', title: 'said now', onclick: () => {
        const t = now();
        if (t === null) { $('saveMsg').textContent = 'Play the recording first.'; return; }
        form.parts[i][k] = [...new Set([...p, t])].sort((a, b) => a - b); render();
      } }),
      el('button', { textContent: '×', title: 'remove this detail', onclick: () => { form.parts[i].splice(k, 1); render(); } }))));
    const addPart = el('button', { className: 'secondary', textContent: 'Add detail', title: 'for a unit needing several details: mark when each was said', onclick: () => {
      while (form.parts[i].length < 1) form.parts[i].push([]);
      form.parts[i].push([]); render();
    } });
    const ex = (view.examples ?? [])[i];
    const textCell = el('td', { textContent: text });
    if (ex) textCell.append(el('div', { className: 'muted small', textContent: `✓ ${ex.accept}　✗ ${ex.insufficient}` }));
    body.append(el('tr', {}, el('td', { textContent: String(i + 1) }), textCell,
      el('td', {}, box), el('td', {}, times, mark, ' ', markWrong, ' ', addPart, parts, el('div', {},
        flag('unscorable', 'unscorable', 'the recording does not allow a judgment: the attempt becomes incomplete, never 0'), ' ',
        flag('uncertain', 'boundary unsure', 'this unit straddles a boundary (cutoff, sound, completion)'), ' ',
        flag('unresolved', 'unresolved', 'correct and wrong versions both given, no explicit correction: earns 0 (rule 4)')))));
  });
  const r4 = ruleFourProblems(form, pageWindows(view, form));
  $('partsReviewed').checked = form.partsReviewed;
  $('rule4').textContent = r4.length ? `Check before saving: ${r4.join('; ')}.` : '';
  $('onset').textContent = form.onset === null ? 'none' : fmt(form.onset);
  renderAnswerOnsets();
  $('note').value = form.note;
  $('outcome').value = form.outcome;
  $('deviations').value = form.deviations.join(', ');
}

/** Question-based story: a spoken 「以上です」 onset per answer (it ends that answer if earlier
 *  than the button, the mark or the time limit; scoring.answer_windows). */
function renderAnswerOnsets() {
  const box = $('answerOnsets');
  const answers = (view.answers ?? []).filter((w) => typeof w.start === 'number');
  $('legacyOnset').hidden = answers.length > 0;
  box.hidden = answers.length === 0;
  box.replaceChildren(...answers.map((w) => {
    const k = String(w.index);
    const t = form.answerOnsets[k];
    return el('div', { className: 'row' },
      el('span', { className: 'muted', textContent: `Q${w.index} spoken 「以上です」` }),
      el('span', { className: 't', textContent: typeof t === 'number' ? fmt(t) : 'none' }),
      el('button', { className: 'secondary', textContent: 'Mark now', onclick: () => {
        const x = now();
        if (x === null) { $('saveMsg').textContent = 'Play the recording first.'; return; }
        if (x < w.start || x > w.end + 1) { $('saveMsg').textContent = `${fmt(x)} is outside Q${w.index}'s answer (${fmt(w.start)}–${fmt(w.end)}).`; return; }
        form.answerOnsets[k] = x; render();
      } }),
      el('button', { className: 'secondary', textContent: 'Clear', onclick: () => { delete form.answerOnsets[k]; render(); } }));
  }));
}

$('partsReviewed').addEventListener('change', () => { if (form) form.partsReviewed = $('partsReviewed').checked; });
$('note').addEventListener('input', () => { if (form) form.note = $('note').value; });
$('outcome').addEventListener('change', () => { if (form) form.outcome = $('outcome').value; });
$('deviations').addEventListener('input', () => {
  if (form) form.deviations = $('deviations').value.split(',').map((s) => s.trim()).filter(Boolean);
});
$('onsetMark').addEventListener('click', () => {
  const t = now();
  if (t === null) { $('saveMsg').textContent = 'Play the recording first.'; return; }
  form.onset = t; render();
});
$('onsetClear').addEventListener('click', () => { form.onset = null; render(); });

$('save').addEventListener('click', async () => {
  const name = sheetName();
  const scorer = $('scorer').value.trim();
  if (!scorer) { $('saveMsg').textContent = 'Enter your scorer ID first.'; return; }
  const pp = partProblems(form);
  if (pp.length) { $('saveMsg').textContent = `Not saved: ${pp.join('; ')}.`; return; }
  const sheet = buildSheet(form, { scorer, adjudicate: $('adjudicate').checked, storyId: view.story_id, timeBasis: view.time_basis });
  const r4 = ruleFourProblems(form, pageWindows(view, form));
  // Every sheet, the scorers' too, is checked before it is saved (R56-F03).
  if (r4.length && !confirm(`Rule 4: ${r4.join('; ')}. Save anyway?`)) { $('saveMsg').textContent = 'Not saved.'; return; }
  const rep = replacing({ name, loadedFrom, versions: view.sheet_versions });
  if (rep.ask) {
    const old = view.sheets[name];
    const n = (old?.units ?? []).filter((u) => u.credited).length;
    if (!confirm(`A saved sheet "${name}" already exists (${n} unit(s) credited) and is not the one shown here. `
      + 'Replace it with these entries? The old one is kept in the history.')) {
      $('saveMsg').textContent = 'Not saved.';
      return;
    }
  }
  $('save').disabled = true;
  try {
    const r = await (await api('/api/op/score/sheet', { session_id: view.session_id, trial_id: view.trial_id,
      attempt_id: view.attempt_id, name, sheet, replaces: rep.replaces })).json();
    view.sheets[name] = sheet;
    view.sheet_versions[name] = r.version;
    loadedFrom = name;
    savedState = JSON.stringify(form);
    $('saveMsg').textContent = `Saved ${r.saved}.`;
    const lines = [r.outcome ? `Outcome ${r.outcome}: ${r.scored ? `${r.full_units} units (initial ${r.initial_units ?? '–'}, after the encouragement ${r.after_response_units ?? 'n/a'})` : r.needs_review ? 'needs review' : 'not scored'}` : 'Independent sheet saved; no adjudication yet.'];
    if (r.problems.length) lines.push(...r.problems.map((p) => `• ${p}`));
    $('result').textContent = lines.join('\n');
    loadList(`${view.session_id}/${view.trial_id}/${view.attempt_id}`);
  } catch (e) {
    $('saveMsg').textContent = `Not saved: ${e.message}`;
  } finally { $('save').disabled = false; }
});

// Closing or reloading the tab with unsaved entries asks first (R49 note).
window.addEventListener('beforeunload', (e) => { if (unsaved()) { e.preventDefault(); e.returnValue = ''; } });

if (!OP) $('listMsg').textContent = 'Open this page from the link the server prints (it carries the operator credential).';
else loadList();

// A new link pasted into an open tab changes only the #fragment, which does not reload the
// page: reload so the new operator credential is read (2026-12-07).
addEventListener('hashchange', () => { if (new URLSearchParams(location.hash.slice(1)).get('op')) location.reload(); });
