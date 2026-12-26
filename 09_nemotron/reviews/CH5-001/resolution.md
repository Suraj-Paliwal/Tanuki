# CH5-001 — resolution of R70 (round 1)

R70 (fresh Goldfish, focused) returned **NEEDS_FIXES**: 5 Major, 5 Minor (`goldfish-review-R70-round-1.md`). All ten are changed. The Majors go to fix verification (R71); the Minors are fixed without re-review.

| Finding | Fix | Regression |
|---|---|---|
| F01 Major | Evidence in an answer with no detected speech still asks for review. An adjudicated behaviour sheet with the answer checked and speech marked at that time (within 0.25 s) settles it. Such an answer also no longer counts as silent for `no_speech_timeout`. The live `no_speech` field still means "no speech accepted by the detector"; `boundary_speech` holds the rest. | `test_f01_*` |
| F02 Major | The story's first encouragement is chosen from every audible onset, before the answer windows are applied. Audible without a time is unknown: blank, with a reason in both exports. | `test_f02_*` (2) |
| F03 Major | Overlap and resumption need a timed onset and usable audio; only a return during or after the encouragement counts. | `test_resumption_and_overlap_denominators` |
| F04 Major | Clearing or moving the start of 「以上です」 clears or moves its interval; the server refuses a sheet where they disagree. | `test_a_removed_or_moved_ending_*`, `test_behavior_core.mjs` |
| F05 Major | Records without `protocol` keep the file-start rule in scoring and the earlier rule in ratings. | `test_f05_*` |
| F06 | Speaking time and counts are blank, with the reason, when the audio is marked unusable or missing, or the recording does not cover the answer. | `test_no_zero_without_a_usable_recording` |
| F07 | Replay and `annotations.csv` use the adjudicated status; `prompt_occurred` is blank when unknown; a commitment without a play is unknown to the ratings; differing spoken endings are listed in the attempt's problems. The scoring and behaviour pages still show the record's own estimate, on purpose: reviewers work independently (D16). | `test_f07_*` (2), `test_replay_and_export_*` |
| F08 | With parts marked, a unit is first said at its last part. | `test_f08_*` |
| F09 | An acceptance is withdrawn if its offset arrives late and falls inside the guard. | `test_questions.mjs` (R70-F09) |
| F10 | A half-marked interval counts as unsaved and is cleared when another form is loaded. | `check_behavior_page.mjs` |

**Evidence gap accepted:** the trigger probe's control answers start 1 s after the question, so it does not measure answers lost inside the guard. The rule fixes that loss: any run ending before answer start + 0.35 s. How often people answer that briefly needs the iPad pilot.

## Round 2 (R71 fix verification)

R71: F01–F05 FIXED in the reported cases. **NEEDS_FIXES** for one new Major; four Minors (`goldfish-review-R71-round-2.md`). All five are changed. They have not been reviewed again: the Major is one rule with a direct regression test.

| Finding | Fix |
|---|---|
| R71-F01 Major | `before_prompt` and `after_prompt` are filled only in an answer with a timed, audible encouragement. `units_first` always holds the count. The story's `between_cutoff_and_sound` is blank when any answer's status is unknown or untimed. This changes an earlier test, which expected a number in answers without an encouragement; `review.md` §3 calls such fields inapplicable. |
| R71-F02 | Only reviewed speech inside the answer ends its silence. |
| R71-F03 | `after_response_units` is blank when no encouragement sounded inside a scored answer. |
| R71-F04 | Part times are checked in an answer with no detected speech, like evidence. |
| R71-F05 | An answer marked `missing_audio` is left out of the overlap and return counts. |

Tests: `ReviewR71Test`, `test_no_known_return_without_a_time_or_a_recording`.
