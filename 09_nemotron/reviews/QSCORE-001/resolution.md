# QSCORE-001 — resolution of R62 (round 1)

R62 (fresh Goldfish, critic stage) returned **NEEDS_FIXES**: 2 Major, 3 Minor (`goldfish-review-R62-round-1.md`). The Majors go to fix verification (R63); the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 Major | Every question-v1 attempt gets one row per question **before** any scoring decision: `scoring.answer_rows(answer_windows(...))` in `score_attempt`. Scored stories then overwrite the rows with the measures. `answer_windows` and `answers.csv` now carry `not_reached_reason`, the live `ended_at`, `cap_s`, `cap_reason` and `outcome`. The scoring `end` stays separate from the live `ended_at`, so a spoken onset never hides the tap time. FIXED_RULES `answer_rows`. Test `test_f01_every_question_story_has_its_rows_scored_or_not`: a story stopped in Q3, an unadjudicated story, and a spoken onset. |
| F02 Major | FIXED_RULES `question_no_speech` (a proposal, listed as open in decisions.md D14): a story whose **every** answer ended at its time limit with no speech is the 'timeout with no speech' that `no_speech_timeout` governs. It is excluded by default (`TIMEOUT_NO_SPEECH`) and never a silent 0. An answer ended by End answer or the mark before any speech is the participant's "nothing to add", scored as given. A unit credited in an answer where the detector heard no speech → NEEDS_REVIEW. Test `test_f02_a_story_silent_to_every_time_limit_is_not_a_zero`. |
| F03 | `analyse_reference.cut(..., zero=...)` looks only at events received before that answer's end, so a silent answer reads "no speech after recall start". The legacy path (no `zero`) is unchanged. The export docstring says the `cut` column is blank for question stories and points to `cut_per_question`. Test `test_f03_...`. |
| F04 | `participant_results` lists `unknown_protocol_participants` (any protocol other than question-v1, none or mixed), and the summary reports it. Test `test_f04_...`. |
| F05 | `tools/make_question_parity.mjs` writes `tests/fixtures/question_parity.json`: five stories run through the live `QuestionTrialController`, one of them with speech already running at an answer's start. `test_f05_...` checks that the offline per-answer cut equals each live commit. A mutation check (setting the in-progress `armed` start to False) makes it fail. |

Tests: `tests/test_question_scoring.py` 18; full suite 476 Python and 216 JavaScript, all passing.

## Round 2 (R63 fix verification)

R63 results:
- **R62-F01 and R62-F02:** FIXED.
- **Verdict:** PASS_FOR_SCOPE, with 5 new Minor findings, fixed without re-review.

| Finding | Fix |
|---|---|
| R63-F01 | The rows set before scoring use the live answers only: an annotated onset shapes a window once the sheet is validated, so a rejected onset never exports an inverted window. A story with unscorable units (not scored) gets blank unit measures. |
| R63-F02 | `load_attempts` gives a record without a protocol its session's protocol. A recovered record with no question data gets three rows with the status "unknown: recovered after a reload". |
| R63-F03, F04 | Any version, correct or wrong, marked inside an answer where the detector heard no speech sends the story to review. The check runs before anything is counted. |
| R63-F05 | The story-level `no_speech` comes from the live record for every question story, scored or not. decisions.md D14 now lists the no-speech readings as an open research decision. |

Tests: `tests/test_question_scoring.py` 22.
