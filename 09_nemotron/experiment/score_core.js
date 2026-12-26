// Pure helpers of the scoring page (score.js), testable under Node (tests/test_score_core.mjs).

export const SCHEMA = 'tanuki-score-1';
export const UNITS = 7;

/** The session-clock time of a player position in one recording file, to the millisecond,
 *  kept inside the file: rounding never moves a mark at the very start or end of a file
 *  out of the recording (M5-003 R48-F03). */
export function clockAt(file, position) {
  const lo = Math.ceil(file.start * 1000) / 1000;
  const hi = Math.floor((file.start + file.duration) * 1000) / 1000;
  const t = Math.round((file.start + Math.max(0, position)) * 1000) / 1000;
  return Math.min(hi, Math.max(lo, t));
}

/** The form state for a saved sheet, or an empty one. */
export function formFrom(sheet) {
  const units = sheet?.units ?? [];
  return {
    credited: Array.from({ length: UNITS }, (_, i) => Boolean(units.find((u) => u.unit === i + 1)?.credited)),
    evidence: Array.from({ length: UNITS }, (_, i) => [...(units.find((u) => u.unit === i + 1)?.evidence ?? [])]),
    // Times an incorrect or contradicting version was completed; a unit the recording does not
    // let anyone judge; a boundary the scorer is unsure of (STORY_COMPLETION_AND_EVALUATION_DRAFT.md).
    wrong: Array.from({ length: UNITS }, (_, i) => [...(units.find((u) => u.unit === i + 1)?.wrong ?? [])]),
    unscorable: Array.from({ length: UNITS }, (_, i) => Boolean(units.find((u) => u.unit === i + 1)?.unscorable)),
    uncertain: Array.from({ length: UNITS }, (_, i) => Boolean(units.find((u) => u.unit === i + 1)?.boundary_uncertain)),
    unresolved: Array.from({ length: UNITS }, (_, i) => Boolean(units.find((u) => u.unit === i + 1)?.unresolved)),
    // The required details of a compound unit: for each, the times it was said (review.md 3).
    parts: Array.from({ length: UNITS }, (_, i) => (units.find((u) => u.unit === i + 1)?.parts ?? []).map((p) => [...p])),
    partsReviewed: Boolean(sheet?.parts_reviewed),
    onset: sheet?.completion_onset ?? null,
    // Question-based story: the spoken 「以上です」 onset of each answer, if heard ({"1": t, ...}).
    answerOnsets: { ...(sheet?.answer_completion_onsets ?? {}) },
    note: sheet?.note ?? '',
    outcome: sheet?.outcome ?? '',
    deviations: [...(sheet?.deviations ?? [])],
  };
}

/** True when the form holds anything a scorer entered. */
export function hasEntries(form) {
  return form.credited.some(Boolean) || form.evidence.some((e) => e.length) || form.onset !== null
    || (form.wrong ?? []).some((e) => e.length) || (form.unscorable ?? []).some(Boolean) || (form.uncertain ?? []).some(Boolean)
    || (form.unresolved ?? []).some(Boolean)
    || (form.parts ?? []).some((p) => p.length) || Boolean(form.partsReviewed)
    || Object.values(form.answerOnsets ?? {}).some((t) => t !== null && t !== undefined)
    || Boolean(form.note) || Boolean(form.outcome) || form.deviations.length > 0;
}

/** The scored interval the page can know: recall start to the earliest of the annotated
 *  completion onset, the cap and the recorded end (scoring.scored_interval). */
export function pageInterval(markers, onset) {
  const stopped = ['ABORTED', 'FAULT', 'TIMEOUT'].includes(markers?.terminal);
  const ends = [onset, markers?.cap_at, stopped ? markers?.terminal_at : null].filter((x) => typeof x === 'number');
  return { start: markers?.recall_zero ?? -Infinity, end: ends.length ? Math.min(...ends) : Infinity };
}

/** The answer windows of a question-based story as the page can know them (scoring.answer_windows):
 *  each answer from its start to the earlier of its live end and its annotated spoken onset;
 *  a free-recall attempt has one window, pageInterval's. */
export function pageWindows(view, form) {
  if (!view?.answers?.length) return [pageInterval(view?.markers, form?.onset ?? null)];
  return view.answers.filter((w) => typeof w.start === 'number').map((w) => {
    const o = form?.answerOnsets?.[String(w.index)];
    const ends = [w.end, typeof o === 'number' ? o : null].filter((x) => typeof x === 'number');
    return { start: w.start, end: ends.length ? Math.min(...ends) : Infinity, index: w.index };
  });
}

/** The sheet to save. The adjudicated sheet is the one that is scored: it carries every unit
 *  decision with its evidence, and the outcome. */
export function buildSheet(form, { scorer, adjudicate, storyId, timeBasis }) {
  const sheet = {
    schema: SCHEMA, scorer_id: scorer, role: adjudicate ? 'adjudicator' : 'scorer',
    story_id: storyId, time_basis: timeBasis,
    units: form.credited.map((c, i) => ({
      unit: i + 1, credited: c && !form.unscorable?.[i] && !form.unresolved?.[i], evidence: form.evidence[i],
      wrong: form.wrong?.[i] ?? [], unscorable: Boolean(form.unscorable?.[i]), boundary_uncertain: Boolean(form.uncertain?.[i]),
      unresolved: Boolean(form.unresolved?.[i]),
      ...(form.parts?.[i]?.length ? { parts: form.parts[i] } : {}),
    })),
    ...(form.partsReviewed ? { parts_reviewed: true } : {}),
    completion_onset: form.onset, note: form.note,
  };
  const ao = Object.fromEntries(Object.entries(form.answerOnsets ?? {}).filter(([, t]) => t !== undefined));
  if (Object.keys(ao).length) sheet.answer_completion_onsets = ao;
  if (adjudicate) { sheet.outcome = form.outcome; sheet.deviations = form.deviations; }
  return sheet;
}

/** Compound units the server would refuse or misread: a single detail, or one never marked. */
export function partProblems(form) {
  return (form.parts ?? []).flatMap((p, i) => (!p.length ? []
    : p.length < 2 ? [`unit ${i + 1}: mark at least two details, or remove the detail`]
      : p.some((x) => !x.length) ? [`unit ${i + 1}: every detail needs the time it was said`] : []));
}

/** Rule 4 problems in a form, for the page to show before saving (R55-F03): a credited unit
 *  whose last marked version is wrong, a corrected unit left uncredited and not marked
 *  unresolved, and "unresolved" without both versions marked. */
export function ruleFourProblems(form, interval = { start: -Infinity, end: Infinity }) {
  // Only versions inside the scored interval count, as in scoring.py (R56-F02); at the same
  // time a wrong version sorts first, as Python sorts (t, False) before (t, True) (R56-F03).
  // A question-based story passes its answer windows: inside any of them counts.
  const wins = Array.isArray(interval) ? interval : [interval];
  const inside = (t) => wins.some((w) => t >= w.start && t <= w.end);
  const out = [];
  for (let i = 0; i < UNITS; i++) {
    const seq = [...form.evidence[i].filter(inside).map((t) => [t, true]),
      ...(form.wrong?.[i] ?? []).filter(inside).map((t) => [t, false])]
      .sort((a, b) => a[0] - b[0] || (a[1] === b[1] ? 0 : a[1] ? 1 : -1));
    if (form.unresolved?.[i] && !(seq.some((x) => x[1]) && seq.some((x) => !x[1]))) {
      out.push(`unit ${i + 1}: unresolved needs a correct and a wrong version inside the scored interval`);
      continue;
    }
    if (!seq.some((x) => !x[1]) || form.unresolved?.[i]) continue;
    const lastOk = seq[seq.length - 1][1];
    if (form.credited[i] && !lastOk) out.push(`unit ${i + 1}: credited, but the last version marked is wrong`);
    if (!form.credited[i] && lastOk && !form.unscorable?.[i]) out.push(`unit ${i + 1}: corrected to the right version: credit it, or tick "unresolved"`);
  }
  return out;
}

/** What a change of scorer ID or of the Adjudicate box does to the form (M5-003 R48-F01).
 *  Unsaved entries (different from what was last loaded or saved) are kept. Otherwise the
 *  saved sheet for the new name loads; an adjudicator with no adjudicated sheet yet starts
 *  from their own scorer sheet. Returns { action: 'keep' } or { action: 'load', source }. */
export function onNameChange({ form, savedState, sheets, name, scorer }) {
  if (form && hasEntries(form) && JSON.stringify(form) !== savedState) return { action: 'keep' };
  const has = (k) => Boolean(k) && Object.hasOwn(sheets, k);      // not inherited names like "constructor"
  let source = has(name) ? name : null;
  if (!source && name === 'adjudicated' && has(scorer)) source = scorer;
  return { action: 'load', source };
}

/** The version a save replaces, or a question to ask first (M5-003 R49-F01). The form was
 *  loaded from `loadedFrom`; `versions` are the saved sheets' versions. */
export function replacing({ name, loadedFrom, versions }) {
  if (!Object.hasOwn(versions, name)) return { replaces: null, ask: false };
  return { replaces: versions[name], ask: loadedFrom !== name };
}
