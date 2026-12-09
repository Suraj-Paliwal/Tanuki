# Review packet — QCTL-001 (question-based story controller, checkpoint A)

- **Reviewer:** `R60`. Report: `reviews/QCTL-001/goldfish-review-R60-round-1.md`.
- **Context (read first):**
  - `DEVELOPMENT_PLAN.md` (2026-12-09): the current design. Three fixed questions per story; thresholds 1.0/1.5/2.0 s; at most one encouragement per question, none in references; End answer (participant_button) and researcher mark (researcher_mark), bound to the question; Stop and fault win; 90 s per answer, 180 s per story; not-reached questions never scored as 0; the "Required checks" list.
  - The researcher's decisions of 2026-12-09, recorded in the header of `src/experiment/questions.js` and in the approved plan:
    1. all three questions are always asked;
    2. the instruction plays in practice only;
    3. a timeout moves on automatically through the same between-question pause;
    4. question texts are drafted later (checkpoint B), so not in scope here.
  - Time-budget rule, an engineering default to be confirmed: the answer period runs from the question's audible end and counts pauses and the encouragement; cap = min(90, story time left − 30 × questions still to ask).
  - `decisions.md` D1, D4 and D7 (prompt commitment rules) carry over from `src/experiment/trial.js`.

## Scope

1. `src/experiment/questions.js` (new): `QuestionTrialController`.
   - States, precedence at equal times, completion binding (question_id + version), the budget arithmetic, stop_prompt versus stop_output, not_reached/interrupted statuses, the record.
   - Can any sequence of events complete the wrong question, give two encouragements in one question, give one in a reference, exceed 180 s of answer time, or score a question that was never asked?
   - Can the controller get stuck (no tick-driven exit from a state)?
2. `src/experiment/runner.js` (changed): the `Controller` option, `question_ended` delivery with the question index, `stop_prompt` (one clip only), `endAnswer`, question info on plays. Is the legacy `TrialController` path unchanged?
3. `tests/test_questions.mjs` (new, 22 tests): do they test what they claim? What important case is missing?

Not in scope: the iPad and researcher pages (not yet changed: `ipad.js` still uses the legacy controller), materials, scoring, server.

## Evidence

- `node --test tests/test_questions.mjs`: 22 pass.
- `node --test tests/test_runner.mjs`: 26 pass (legacy path).

Read-only: do not edit any file except your report. Do not open `C:\Users\suraj\tanuki-data`.
