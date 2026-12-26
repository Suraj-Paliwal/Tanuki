# Goldfish review — CH5-001 / fix-verification / R71 / round 2

## Provenance and scope
- Fresh context: yes. Separate agent session without the development conversation. It did see two one-line memory index entries (review cadence, iPad pings), the git status and recent commit titles, and, as allowed for this stage, R70's report and `resolution.md`.
- Snapshot: packet `CH5-001`, base `e997c00` plus uncommitted changes. The packet has no hash manifest, so I hashed the 40 changed/untracked files before and after my checks: unchanged. SHA-256 prefixes: `scoring.py` 5c0a16445ec67b13, `exposure.py` 8130d1b78d04f339, `behavior.py` 5d4f7faab9c4f0f9, `behavior.js` 10d1ad414d30dff3, `behavior_core.js` bd53b16e4ac6298d, `questions.js` 2beef6b564a5e16a, `replay_api.py` 8160eb6cf627ee49, `export_results.py` dafd7d84f86315c2.
- Stage/lenses: fix-verification of F01–F05, their regression evidence and interactions (free-recall scores and ratings, blank versus zero, reviewer independence, live/offline match). F06–F10 only for harm. Question: are the five Majors closed without a new Major in the same scope?
- Inspected: `exposure.py`, `behavior.py`, `behavior_core.js`, most of `behavior.js`, `scoring.py` 340–880, the speech and answer-closing code of `questions.js`, diffs of `ratings.py`, `replay_api.py` and part of `export_results.py`, the related tests, D16, `EGM_WORKFLOW.md` §§5–6 and its severity table. Not read in full: `EGM_WORKFLOW.md`, `goal.md`, `DEVELOPMENT_PLAN.md`, `review.md`, `runner.js`.
- Executed (Windows PC, synthetic only; scratch in `C:\Users\suraj\AppData\Local\Temp\claude\s\379164194816\scratchpad\r71`):
  - `test_behavior` 20, `test_exposure` 16, `test_question_scoring` 22, `test_scoring` 48, `test_ratings` 12, `test_score_api` 17, `test_analyse_reference` 10: pass. `test_questions.mjs` + `test_behavior_core.mjs`: 42 pass.
  - R70's scripts `rep.py`, `rep2.py`, `live.mjs`, `fuzz.mjs`, `cmp.py` rerun; new `p3.py`, `p4.py`, `leg.py`.
  - Parity fuzz: 600 stories, 1800 answers, both origins, 0/30/150 ms delay: 0 live/offline deadline mismatches; 0 accepted runs left labelled `not_armed`.
  - Free recall, current code against `HEAD`: 1500 random records (spans, early stops, missing plays, all endings; 1202 scored): 0 differences in scores, cut accounting, deviations, problems or the ratings' exposure decision.
- NOT_RUN: full suites, `check_playback_trigger.mjs`, browser tools, server, iPad, Safari, microphone, room.

## My understanding
A short answer at the question's end is not armed live, so it reads as "no speech detected"; an adjudicated behaviour sheet with checked speech at that time should make it scorable. Scores that depend on an encouragement count from the first audible one in the story, and are blank when its audibility or time is unknown. Summary counts include only answers where the event could be observed. The spoken ending and its phrase interval must agree. Free-recall sessions keep their earlier scores and ratings.

## Status of the Majors

| Finding | Status | Evidence |
|---|---|---|
| F01 | **FIXED** | All three original cases (over the question 9.0–10.3; just after it 10.05–10.34; undecided at End answer) still ask for review without a sheet, and score (2 units) with an adjudicated, checked interval. An unchecked interval, an empty checked answer, or only an individual reviewer's sheet does not settle it. Edge cases: F02 and F04 below. |
| F02 | **FIXED** for `initial_units` | The three cases: no onset → blank with a reason in both exports; onset 30.01 → 1; sound after a spoken 「以上です」 → 1 with the deviation. The per-answer counts keep the same error: F01 below. |
| F03 | **FIXED** | (a) no onset: `resumption_known=0`, count blank. (b) unusable: overlap, resumption, correction and wait counts all 0 known, counts blank. "Before", "none" and "uncertain" are also counted correctly. The new test covers (b) but not (a). One gap: F05 below. |
| F04 | **FIXED** | The page's Clear and Mark now go through `setCompletion`, which clears or moves `closing`; `check_answer` refuses both original contradictions. Tested in Node and Python; the page was read, not run. |
| F05 | **FIXED** | The original case gives initial 1, after 1, onset 130.0 with and without a span; 0 differences from `HEAD` in 1500 records. |

Interactions: the live/offline match holds. Individual reviewers' sheets do not affect scores, and the scoring and behaviour pages still show the record's own estimate. I found no harm from F06, F07, F09 or F10; F08 interacts with F01 (F04 below).

## Findings

### CH5-001-R71-F01 — Major — per-answer "before the prompt" counts are filled in when the prompt's time is unknown
- `scoring.py:807` (`answers.csv` `before_prompt`), copied at `behavior.py:398` (`speech_behavior.csv` `units_before_prompt`). D16: prompt-dependent scores are blank when the record cannot tell. `behavior.py` promises blank with a reason.
- Reproduced: Q2 encouragement with first word at 55.57, stopped at 55.57 (`uncertain`), units at 45 and 60. Both exports give before = 2, after = blank. After an adjudicated `cut_short` without an onset: the same 2. With the onset entered: before 1, after 1. So a unit said after the encouragement is exported as said before it, while the story's `initial_units` is correctly blank.
- Related, `scoring.py:827`: with Q1 `uncertain` and Q2 timed, the story's `between_cutoff_and_sound` is 1, a partial sum shown as the total.
- The `uncertain` case predates these fixes and R70 did not report it. It is the F02 error left in the per-answer columns.
- Fix: blank `before_prompt` when the answer's status is unknown or its onset is missing, and the story's `between` when any answer's exposure is unknown. Also decide whether `before_prompt` should be blank with no encouragement at all: it now equals `units_first`, which D16's wording excludes. Verify with the three states above in both exports.

### CH5-001-R71-F02 — Minor — reviewed speech outside the answer cancels the "no speech" exclusion
- `scoring.py:410`. `_reviewed_speech` returns every interval, without comparing it to the answer's window.
- Reproduced: all three answers silent to their limits, adjudicated speech for Q2 at 36–38 (Q2 opens at 40). `no_speech` becomes False and the trial is `SCORED` with 0 units instead of `TIMEOUT_NO_SPEECH`, so a zero enters the participant's mean.
- Fix: count only intervals that overlap the answer window. Verify with speech outside and inside it.

### CH5-001-R71-F03 — Minor — `after_response_units` is 0 where there was no chance to respond
- `scoring.py:825`, introduced by the F02 fix. Requirement: a zero needs an observed opportunity.
- Reproduced: the only encouragement sounds at 56.27, after Q2's spoken ending at 54. Story `after_response_units = 0`; every answer's `after_prompt` is blank. R70's case K (reviewed onset 70.01, answer end 70.0) also gives 0.
- Fix: blank it unless at least one answer has an encouragement inside its window. `initial_units` should stay as it is now.

### CH5-001-R71-F04 — Minor — a part marked in an undetected answer is not checked
- `scoring.py:718` looks at `evidence` and `wrong`, not `parts`.
- Reproduced: Q1 `no_speech`, unit with parts 10.2 (Q1) and 85 (Q3), evidence 85: credited and scored with no review request. With 10.2 as evidence, the same story asks for review.
- Fix: include the part times. Verify with this case.

### CH5-001-R71-F05 — Minor — "missing audio" without a quality entry still counts a resumption
- `behavior.py:556`. With `completion: missing_audio`, `quality` blank and resumption `content`: `resumption_known=1, resumed_after_prompt=1`, while overlap, corrections and waits are excluded. It needs a contradictory entry.
- Fix: exclude `missing_audio` as for `unusable`, or refuse the contradiction.

## Open research decisions / evidence gaps
- Guard length, answer start and how often people answer inside the guard: iPad pilot (gate: collection). `resolution.md` accepts this gap.
- The page changes for F04 and R70-F10 have only the author's browser evidence.
- The packet still has no hash manifest (`EGM_WORKFLOW.md` §6).
- Add a regression test for R70-F03 case (a).

## Verdict
**NEEDS_FIXES**, for R71-F01 only. All five original Majors are fixed in the cases R70 reported, and their fixes did not change free-recall results or the live/offline match. R71-F01 is a small correction to two exported columns; the four Minors do not block. This verdict covers synthetic checks of the scoring, exposure and behaviour code. It does not cover browser use, iPad, Safari, room acoustics or participant readiness.
