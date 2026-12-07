# E2E-001 — resolution of R55 (round 1)

R55 found 3 Major and 10 Minor (`goldfish-review-R55-round-1.md`). Under the lighter cadence:
- the three Majors go to fix verification (R56);
- the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 Major, materials screen crashed on real manifests | `speech_span_s` is read as `[start, end]`. The 15% flag uses the clip **duration**, as the draft says, with the speech length shown beside it. The test fixture now uses the real shape. |
| F02 Major, unresolved pair not 0 | New per-unit `unresolved` flag:<br>- it needs both versions marked;<br>- it cannot be credited (`check_sheet`);<br>- `prefix_credited` gives 0 once both versions are in the prefix;<br>- FIXED_RULES `prefix_credit` says so. |
| F03 Major, credited with last version wrong | `score_attempt` sends the attempt to NEEDS_REVIEW in two cases (FIXED_RULES `statement_consistency`):<br>- credited, but the last version in the interval is wrong;<br>- corrected to the right version, but neither credited nor marked unresolved.<br>On the scoring page:<br>- Mark wrong unticks the credit;<br>- an "unresolved" box was added;<br>- `ruleFourProblems` lists these problems before saving;<br>- an unresolved unit is never saved as credited. |
| F04 | `wrong` times are checked against the recording like evidence. |
| F05 | The rotation comes from a hash of the participant ID. The tool adds new participants and never changes earlier rows. Practice is excluded. There are now tool tests. |
| F06 | The double-score badge is shown beside every scoring state. |
| F07 | In `annotations.csv`:<br>- `prompt_occurred` and the onset come from the trial plays;<br>- `language` comes from the session setup;<br>- `text_version` is the story text's hash;<br>- `rubric_version` is the texts.json hash.<br>The sheets read are hashed into `inputs`. |
| F08 | A first statement exactly at the cutoff counts in the prefix only (`cutoff < first`). |
| F09 | Agreement covers study sessions only, with others under `non_study`. Units either scorer marked unscorable are counted apart. |
| F10 | `StoryDraftScoringTest` now sits before `unittest.main()`. |
| F11 | FIXED_RULES `initial_units` explains how it differs from `prefix_units`. A trial with unscorable units gets the status `INCOMPLETE_UNSCORABLE`. |
| F12 | The scoring page shows each story's review status from texts.json. The researcher page follows in the workspace chunk. |
| F13 | - "Never overwrite" is enforced with exclusive create (`open(..., "x")`).<br>- The speed lookup is normalised across width and spaces.<br>- The −40 dB limit of the rate measure is recorded in `validation/mouth_live.md`. |

Tests after the fixes: 431 Python, 182 JavaScript, all passing.

## Round 2 (R56 fix verification)

R56 results:
- **F01 and F03:** FIXED.
- **F02:** PARTLY fixed. `annotations.csv` still gave credit for an unresolved pair.

| Finding | Fix |
|---|---|
| R56-F01 Major | `export_results._annotations` passes `unresolved` into `prefix_credited`. There is now an `unresolved` column in `annotations.csv` and `units.csv` (test `test_r56_the_export_keeps_unresolved_at_0...`). Recheck is in R57 (E2E-002 packet, item 7). |
| R56-F02 | `score_attempt` sends an unresolved unit to review unless both versions lie inside the scored interval. On the page, `ruleFourProblems` takes the interval (`pageInterval`: recall start to the earliest of the annotated onset, the cap, or a stop/fault/timeout end). Mark wrong unticks the credit only for a time inside it. |
| R56-F03 | The credit checkbox re-renders the warning. Every sheet, a scorer's too, asks before saving with rule-4 problems. A correct and a wrong version at the same millisecond sort the same way as in Python (the wrong one first). |
| Nit | The `check_materials` span flag is appended to an earlier flag rather than replacing it. |

Also: the practice trial (plan `practice: true`) gets no reference cuts (`AttemptScore.practice`).
