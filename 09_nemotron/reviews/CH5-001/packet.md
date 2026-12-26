# Review packet — CH5-001 (Chapter 5 review: answer boundary, exposure, behaviour record)

- **Reviewer:** `R70`. Report: `reviews/CH5-001/goldfish-review-R70-round-1.md`.
- **Base commit:** `e997c00`; everything under review is uncommitted (`git diff`, `git status`).
- **Requirement:** `review.md` "What to implement or settle before collection" §§1–3. Design: `decisions.md` D16. Protocol rules: `DEVELOPMENT_PLAN.md`, `goal.md`.

## Scope

1. **Live controller:** `src/experiment/questions.js` (boundary guard), `src/experiment/runner.js` (speech times, answer start). Can playback alone still arm or reset the timer? Can a genuine answer be lost beyond the documented cost? Races with Stop, cap, End answer.
2. **Offline parity:** `analyse_reference.py` against the controller, including `last_strong` origin and older records; `tools/make_question_parity.mjs`.
3. **Exposure:** `exposure.py` and its users `scoring.py`, `ratings.py`, `replay_api.py`, `score_api.py`, `tools/export_results.py`. Any place that can still disagree?
4. **Scoring:** initial / after / between counts, automatic `post_completion_prompt`, compound `parts`, `provisional` cut scores. Free-recall sessions must score as before.
5. **Behaviour record:** `behavior.py`, `experiment/behavior.{html,js}`, `behavior_core.js`, the server route, `session_store.save_versioned`. Is any missing measure exported as 0? Are the denominators right? Can the page lose or misfile a reviewer's entries?
6. **Tools:** `tools/check_playback_trigger.mjs`, `tools/check_behavior_page.mjs`.

## Evidence (Windows PC, synthetic input only)

- Python suite 517 pass and JavaScript 236 pass before the last change to `behavior.py` (corrections only for checked answers); `tests.test_behavior` 16 pass after it.
- `check_playback_trigger.mjs`: 540 clips × 3 waits × 3 delays, false invitations 0/4860 at −47, −30 and −18 dBFS; control answers missed 0. The review's original probe: 307 of 540 clips.
- `check_question_flow.mjs`, basic and `--speech`: pass. In the speech run Q1's leftover speech was recorded as `boundary_speech_not_armed`; each answer got one invitation.
- `check_behavior_page.mjs`: pass.

**NOT_RUN:** iPad, Safari, room acoustics, real microphone, `--video` flow after these changes.

## Permissions

Read-only except your report. You may run single Python test modules (`python -B -m unittest tests.<name>`), `node --test tests/<file>`, `node tools/check_playback_trigger.mjs`, and scratch scripts outside the repository. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers, browsers, cameras or microphones.
