# QCTL-001 — resolution of R60 (round 1)

R60 (fresh Goldfish, critic stage) returned **PASS_FOR_SCOPE** with 6 Minor findings and no Blocker or Major (`goldfish-review-R60-round-1.md`). Under the lighter cadence the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 | `onCompletion`: a completion **after** `cap_at` closes the answer as the cap at `cap_at`, with the late completion logged. At exactly `cap_at` the completion still wins (precedence 3 over 4). A completion dated before already-applied events is applied at the latest applied time and noted. The note "completion after the encouragement was committed" is restored. |
| F02 | `runner.urgent` releases clip ends already due, as `tick` does, so a tap just after the encouragement's audible end does not stop a finished prompt. The runner marks an encouragement as stopped only if its audible-end estimate is after the stop, the same rule as the controller. |
| F03 | `urgent` builds `{...fields, type, t}`, so the type can no longer be overridden. `completion` and `endAnswer` pass only naming fields (`question_id`, `version`, `trial_id`, `attempt_id`, `event_id`, `action_id`). The recorded source comes from the route; a differing caller `source` is noted and ignored. |
| F04 | A completion must match `trial_id` when it names one, and `attempt_id` when the controller was given one (`cfg.attempt_id`). The header states the binding. |
| F05 | The header no longer claims "spoken completion" coverage; that is a scoring annotation, handled in checkpoint D. New tests cover (a) the cap during the encouragement, (b) Stop/fault during the encouragement, (c) completion versus the cap at equal times, (d) fault versus completion, (e) three questions with one encouragement each, (f) `question_ended` for another question, and (g) runner Stop during BETWEEN and QUESTION, plus a cap-stopped prompt in the plays. There are also regression tests for F01–F04 and F06. |
| F06 | The controller provides `timeBasis()`, which the runner records in place of the legacy free-recall entries. The legacy record is unchanged. The `commit_prompt` action carries `question_id`. |

Tests: `tests/test_questions.mjs` 34 pass; `tests/test_runner.mjs` 26 pass (legacy path).
