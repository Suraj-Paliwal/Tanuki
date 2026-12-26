// Behaviour page (review.md 2): mark when the participant spoke, what the encouragement did and
// how each answer went, by listening. The server (behavior.py) checks and stores the sheet and
// calculates every measure; the iPad's own record is never changed. Times are on the session
// clock (file start + player position), as on the scoring page.
import { clockAt, onNameChange, replacing } from './score_core.js';
import { formFrom, hasEntries, detectedIn, addInterval, setCompletion, buildSheet } from './behavior_core.js';

const $ = (id) => document.getElementById(id);
const fromHash = new URLSearchParams(location.hash.slice(1)).get('op');
if (fromHash) { sessionStorage.setItem('opToken', fromHash); history.replaceState(null, '', location.pathname); }
const OP = sessionStorage.getItem('opToken') || '';
addEventListener('hashchange', () => { if (new URLSearchParams(location.hash.slice(1)).get('op')) location.reload(); });

async function api(path, json) {
  const res = await fetch(path, { method: json ? 'POST' : 'GET', cache: 'no-store',
    headers: { Authorization: `Bearer ${OP}`, ...(json ? { 'Content-Type': 'application/json' } : {}) },
    body: json ? JSON.stringify(json) : undefined });
  if (!res.ok) {
    const text = await res.text();
    let msg = text; try { msg = JSON.parse(text).error || text; } catch { /* plain text */ }
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return res;
}
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const fmt = (t) => (typeof t === 'number' ? t.toFixed(3) : '–');
const words = (s) => String(s).replace(/_/g, ' ');
const say = (s) => { $('msg').textContent = s; };

let view = null, form = null, loadedFrom = null, saved = null, active = null;
let opening = 0;
let pending = {};               // question -> the start of an interval being marked
const urls = [];
const unsaved = () => form !== null && (Object.keys(pending).length > 0 || (hasEntries(form) && JSON.stringify(form) !== saved));
const name = () => ($('adjudicate').checked ? 'adjudicated' : $('reviewer').value.trim());

$('reviewer').value = sessionStorage.getItem('scorer') || '';
$('reviewer').addEventListener('change', () => { sessionStorage.setItem('scorer', $('reviewer').value.trim()); load(); });
$('adjudicate').addEventListener('change', load);

const now = () => (active ? clockAt(active.file, active.audio.currentTime) : null);
/** The player's time, or null with a message. */
function mark() {
  const t = now();
  if (t === null) say('Play the recording first.');
  return t;
}
function seek(t) {
  const f = view.files.find((x) => t >= x.start && t <= x.start + x.duration);
  if (!f) { say(`${fmt(t)} is not in the recording`); return; }
  const audio = document.querySelector(`audio[data-file="${f.index}"]`);
  audio.currentTime = Math.max(0, t - f.start);
  active = { audio, file: f };
  $('clock').textContent = fmt(now());
}
const link = (t) => el('a', { href: '#', textContent: fmt(t), onclick: (e) => { e.preventDefault(); seek(t); } });

async function list() {
  try {
    const { attempts } = await (await api('/api/op/score/attempts')).json();
    $('list').replaceChildren(...attempts.map((a) => {
      const tr = el('tr', {}, el('td', { textContent: `${a.session_id} / ${a.trial_id} / ${a.attempt_id}` }), el('td', { textContent: a.story_id ?? '' }));
      tr.addEventListener('click', () => open(a, tr));
      return tr;
    }));
    $('listMsg').textContent = attempts.length ? '' : 'No recorded attempts in this data root.';
  } catch (e) { $('listMsg').textContent = `Cannot list attempts: ${e.message}`; }
}

async function open(a, tr) {
  if (unsaved() && !confirm('Leave this attempt? Unsaved entries will be lost.')) return;
  const my = ++opening;
  const q = new URLSearchParams({ session_id: a.session_id, trial_id: a.trial_id, attempt_id: a.attempt_id });
  let v;
  try { v = await (await api(`/api/op/score/attempt?${q}`)).json(); } catch (e) { $('listMsg').textContent = e.message; return; }
  if (my !== opening) return;
  for (const u of urls.splice(0)) URL.revokeObjectURL(u);
  view = v; active = null; form = null; pending = {};
  for (const x of $('list').children) x.className = x === tr ? 'sel' : '';
  $('work').hidden = false;
  $('title').textContent = `${view.session_id} / ${view.trial_id} / ${view.attempt_id} · story ${view.story_id ?? '?'}`;
  const usable = view.answers.length > 0;
  $('save').disabled = !usable;
  $('players').replaceChildren();
  if (!usable) { $('answers').replaceChildren(el('p', { className: 'muted', textContent: 'Only question-based stories have a behaviour sheet.' })); return; }
  if (view.recording_continuous === false) $('players').append(el('p', { className: 'muted', textContent: 'The recording has gaps: one player per continuous part. Never mark speech across a gap.' }));
  for (const f of view.files) {
    const audio = el('audio', { controls: true, preload: 'metadata' });
    audio.dataset.file = f.index;
    for (const ev of ['play', 'seeked', 'timeupdate']) audio.addEventListener(ev, () => { active = { audio, file: f }; $('clock').textContent = fmt(now()); });
    $('players').append(el('div', { className: 'muted', textContent: `Part ${f.index + 1}: ${fmt(f.start)} to ${fmt(f.start + f.duration)} (an amplified listening copy)` }), audio);
    api(`/api/op/score/audio?${q}&file=${f.index}&gain=auto`).then((r) => r.blob()).then((b) => {
      if (my !== opening) return;
      const u = URL.createObjectURL(b); urls.push(u); audio.src = u;
    }).catch((e) => say(`Audio part ${f.index + 1}: ${e.message}`));
  }
  load();
}

/** Loads the sheet for the name shown; unsaved entries are kept (as on the scoring page). */
function load() {
  if (!view?.answers.length) return;
  const { sheets, versions } = view.behavior;
  const d = form && unsaved() ? { action: 'keep' }
    : onNameChange({ form: null, savedState: null, sheets, name: name(), scorer: $('reviewer').value.trim() });
  if (d.action === 'keep') {
    say(`Your unsaved entries are kept and will be saved as "${name() || '?'}".${replacing({ name: name(), loadedFrom, versions }).ask ? ' A saved sheet exists: you will be asked before it is replaced.' : ''}`);
    return;
  }
  pending = {};
  form = formFrom(d.source ? sheets[d.source] : null, view.answers.filter((w) => typeof w.start === 'number').map((w) => w.index));
  loadedFrom = d.source === name() ? d.source : null;
  saved = loadedFrom ? JSON.stringify(form) : null;
  say(loadedFrom ? `Loaded the saved sheet "${loadedFrom}".` : d.source ? `Started from your sheet "${d.source}".` : '');
  render();
}

/** A time set from the player, with a link to it and a way to clear it. */
function timeField(a, key, label, set = (t) => { a[key] = t; }) {
  return el('div', { className: 'row' }, el('span', { className: 'muted', textContent: label }), a[key] === null ? 'none' : link(a[key]),
    el('button', { className: 'secondary', textContent: 'Mark now', onclick: () => { const t = mark(); if (t !== null) { set(t); render(); } } }),
    el('button', { className: 'secondary', textContent: 'Clear', onclick: () => { set(null); render(); } }));
}
function choice(a, key, label, options, onSet = () => {}) {
  const s = el('select', {}, el('option', { value: '', textContent: 'not recorded' }), ...options.map((o) => el('option', { value: o, textContent: words(o) })));
  s.value = a[key] ?? '';
  s.addEventListener('change', () => { a[key] = s.value || null; onSet(); render(); });
  return el('label', { className: 'inline' }, `${label} `, s);
}
function tick(a, key, label) {
  const c = el('input', { type: 'checkbox', checked: a[key] });
  c.addEventListener('change', () => { a[key] = c.checked; });
  return el('label', { className: 'inline' }, c, ` ${label}`);
}

function card(a) {
  const w = view.answers.find((x) => x.index === a.question), c = view.behavior.choices;
  const box = el('div', { className: 'answer' });
  box.append(el('h3', {}, `Q${a.question} `, link(w.start), ' to ', link(w.end)),
    el('p', { className: 'muted' }, `Ended by ${words(w.route ?? '?')}. Encouragement, from the record: ${words(w.encouragement_status)}`,
      ...(typeof w.encouragement === 'number' ? [' at ', link(w.encouragement)] : [])));
  // Participant speech
  const spans = el('div', { className: 'times' }, ...a.speech.map((s, i) => el('span', { className: 't' }, link(s[0]), '–', link(s[1]),
    el('button', { textContent: '×', title: 'remove', onclick: () => { a.speech.splice(i, 1); render(); } }))));
  const start = pending[a.question];
  box.append(el('h4', { textContent: 'Participant speech (include overlap; leave the Tanuki out)' }), spans, el('div', { className: 'row' },
    el('button', { textContent: start === undefined ? 'Speech starts' : `Speech ends (from ${fmt(start)})`, onclick: () => {
      const t = mark();
      if (t === null) return;
      if (start === undefined) pending[a.question] = t;
      else if (t <= start) { say('The end must be after the start.'); return; } else { a.speech = addInterval(a.speech, [start, t]); delete pending[a.question]; }
      render();
    } }),
    ...(start === undefined ? [] : [el('button', { className: 'secondary', textContent: 'Cancel', onclick: () => { delete pending[a.question]; render(); } })]),
    el('button', { className: 'secondary', textContent: 'Copy the detector\'s spans', title: 'a start only: they can be the Tanuki, so check each one', onclick: () => {
      for (const s of detectedIn(view.detected, w)) a.speech = addInterval(a.speech, s);
      a.speech_reviewed = false; render();
    } }), tick(a, 'speech_reviewed', 'whole answer checked: all speech and revisions marked')));
  box.append(timeField(a, 'question_end', 'Question\'s last word ends'), timeField(a, 'completion_onset', 'Spoken 「以上です」 starts', (t) => setCompletion(a, t)));
  box.append(el('div', { className: 'row' }, el('span', { className: 'muted', textContent: '「以上です」 from start to' }), a.closing ? link(a.closing[1]) : 'not marked',
    el('button', { className: 'secondary', textContent: 'Ends now', onclick: () => {
      const t = mark();
      if (t === null) return;
      if (a.completion_onset === null || t <= a.completion_onset) { say('Mark where 「以上です」 starts first.'); return; }
      a.closing = [a.completion_onset, t]; render();
    } }), el('button', { className: 'secondary', textContent: 'Clear', onclick: () => { a.closing = null; render(); } })));
  // Encouragement
  const sounded = ['audible', 'cut_short'].includes(a.prompt_status);
  box.append(el('h4', { textContent: 'Encouragement' }), el('div', { className: 'row' },
    choice(a, 'prompt_status', 'On the recording', c.prompt_status, () => { if (!['audible', 'cut_short'].includes(a.prompt_status)) { a.prompt_onset = null; a.prompt_end = null; } }),
    choice(a, 'heard', 'Heard by the participant', c.heard)));
  if (sounded) box.append(timeField(a, 'prompt_onset', 'First word starts'), timeField(a, 'prompt_end', 'Last word ends'));
  box.append(el('div', { className: 'row' }, choice(a, 'resumption', 'Return to the story', c.resumption, () => { if (a.resumption !== 'content') a.resumption_at = null; })));
  if (a.resumption === 'content') box.append(timeField(a, 'resumption_at', 'First return to story content'));
  // Revisions
  box.append(el('h4', { textContent: 'Revisions and repetitions' }), ...a.revisions.map((r, i) => {
    const kind = el('select', {}, ...c.revision.map((k) => el('option', { value: k, textContent: words(k), selected: k === r.kind })));
    kind.addEventListener('change', () => { r.kind = kind.value; });
    const unit = el('select', {}, el('option', { value: '', textContent: 'other detail' }), ...view.units.map((u, k) => el('option', { value: String(k + 1), textContent: `${k + 1}. ${u}` })));
    unit.value = r.unit ? String(r.unit) : '';
    unit.addEventListener('change', () => { r.unit = unit.value ? Number(unit.value) : null; });
    const text = (key, ph) => { const t = el('input', { value: r[key], placeholder: ph, size: 12 }); t.addEventListener('input', () => { r[key] = t.value; }); return t; };
    return el('div', { className: 'row' }, link(r.at), kind, unit, text('old', 'before'), text('new', 'after'),
      el('button', { className: 'secondary', textContent: '×', title: 'remove', onclick: () => { a.revisions.splice(i, 1); render(); } }));
  }), el('button', { className: 'secondary', textContent: 'Add at this position', onclick: () => {
    const t = mark();
    if (t !== null) { a.revisions.push({ at: t, kind: 'within_answer', unit: null, old: '', new: '' }); render(); }
  } }));
  // How the answer went
  const note = el('input', { value: a.note, placeholder: 'note' });
  note.addEventListener('input', () => { a.note = note.value; });
  box.append(el('h4', { textContent: 'Answer' }), el('div', { className: 'row' }, choice(a, 'completion', 'How it went', c.completion),
    choice(a, 'quality', 'Audio', c.quality), tick(a, 'uncertain', 'uncertain')), note);
  return box;
}

function render() {
  $('answers').replaceChildren(...form.answers.map(card));
  $('note').value = form.note;
}
$('note').addEventListener('input', () => { if (form) form.note = $('note').value; });

$('save').addEventListener('click', async () => {
  const reviewer = $('reviewer').value.trim();
  if (!reviewer || !form) { say('Enter your reviewer ID first.'); return; }
  if (Object.keys(pending).length) { say('Not saved: a speech interval has a start and no end.'); return; }
  const n = name(), { sheets, versions } = view.behavior;
  const rep = replacing({ name: n, loadedFrom, versions });
  if (rep.ask && !confirm(`A saved sheet "${n}" exists and is not the one shown here. Replace it? The old one is kept in the history.`)) { say('Not saved.'); return; }
  const target = view, kept = JSON.stringify(form);
  $('save').disabled = true;
  try {
    const r = await (await api('/api/op/score/behavior', { session_id: view.session_id, trial_id: view.trial_id, attempt_id: view.attempt_id,
      name: n, replaces: rep.replaces, sheet: buildSheet(form, { reviewer, adjudicate: $('adjudicate').checked, storyId: view.story_id }) })).json();
    target.behavior.sheets[n] = r.sheet; target.behavior.versions[n] = r.version;
    if (view === target) { loadedFrom = n; saved = kept; }
    say(`Saved ${r.saved}. ${n === 'adjudicated' ? 'The exports use this sheet.' : 'The exports use the adjudicated sheet.'}`);
  } catch (e) { say(`Not saved: ${e.message}`); } finally { $('save').disabled = !view?.answers.length; }
});
window.addEventListener('beforeunload', (e) => { if (unsaved()) { e.preventDefault(); e.returnValue = ''; } });

if (!OP) $('listMsg').textContent = 'Open this page from the link the server prints (it carries the operator credential).';
else list();
