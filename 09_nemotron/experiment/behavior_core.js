// Pure helpers of the behaviour page (behavior.js), testable under Node (tests/test_behavior_core.mjs).
// The server (behavior.py) checks every sheet and calculates every measure.

export const SCHEMA = 'tanuki-behavior-1';

const EMPTY = { question_end: null, completion_onset: null, speech_reviewed: false, speech: [], closing: null, prompt_status: null,
  prompt_onset: null, prompt_end: null, heard: null, resumption: null, resumption_at: null, revisions: [], completion: null,
  quality: null, uncertain: false, note: '' };

/** The form for a saved sheet, or an empty one: one entry per question the story reached. */
export function formFrom(sheet, questions) {
  return { note: sheet?.note ?? '', answers: questions.map((k) => ({ ...structuredClone(EMPTY),
    ...structuredClone(sheet?.answers?.find((a) => a.question === k) ?? {}), question: k })) };
}

export const touched = (a) => Object.keys(EMPTY).some((k) => JSON.stringify(a[k]) !== JSON.stringify(EMPTY[k]));
export const hasEntries = (form) => Boolean(form.note) || form.answers.some(touched);

/** The detector's spans inside an answer, as a start for marking. They can be the Tanuki, so
 *  copying them never marks the speech as reviewed. */
export function detectedIn(detected, answer) {
  return detected.map(([s, e]) => [Math.max(s, answer.start), Math.min(e ?? answer.end, answer.end)])
    .filter(([s, e]) => e > s).map((x) => x.map((t) => Math.round(t * 1000) / 1000));
}

/** Adds an interval, joining those it touches; times in order. */
export function addInterval(list, [s, e]) {
  const out = [];
  for (const [a, b] of [...list, [s, e]].sort((x, y) => x[0] - y[0])) {
    if (out.length && a <= out.at(-1)[1]) out.at(-1)[1] = Math.max(out.at(-1)[1], b);
    else out.push([a, b]);
  }
  return out;
}

/** Sets or clears where 「以上です」 starts; the phrase's interval follows it, or goes with it. */
export function setCompletion(a, t) {
  a.completion_onset = t;
  a.closing = t !== null && a.closing && t < a.closing[1] ? [t, a.closing[1]] : null;
}

export function buildSheet(form, { reviewer, adjudicate, storyId }) {
  return { schema: SCHEMA, reviewer_id: reviewer, role: adjudicate ? 'adjudicator' : 'reviewer', story_id: storyId,
    time_basis: 'audio_clock', note: form.note, answers: form.answers.filter(touched) };
}
