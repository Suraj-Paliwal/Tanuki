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
    onset: sheet?.completion_onset ?? null,
    note: sheet?.note ?? '',
    outcome: sheet?.outcome ?? '',
    deviations: [...(sheet?.deviations ?? [])],
  };
}

/** True when the form holds anything a scorer entered. */
export function hasEntries(form) {
  return form.credited.some(Boolean) || form.evidence.some((e) => e.length) || form.onset !== null
    || Boolean(form.note) || Boolean(form.outcome) || form.deviations.length > 0;
}

/** The sheet to save. The adjudicated sheet is the one that is scored: it carries every unit
 *  decision with its evidence, and the outcome. */
export function buildSheet(form, { scorer, adjudicate, storyId, timeBasis }) {
  const sheet = {
    schema: SCHEMA, scorer_id: scorer, role: adjudicate ? 'adjudicator' : 'scorer',
    story_id: storyId, time_basis: timeBasis,
    units: form.credited.map((c, i) => ({ unit: i + 1, credited: c, evidence: form.evidence[i] })),
    completion_onset: form.onset, note: form.note,
  };
  if (adjudicate) { sheet.outcome = form.outcome; sheet.deviations = form.deviations; }
  return sheet;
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
