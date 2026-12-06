# Resolution — M5-001

## Round 1 (R45: NOT_READY, 3 Major, 7 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R45-F01: a time entered as a file position (without `file_to_clock`) gave a SCORED 0 | Major | Fixed. Every evidence time and the completion onset must lie in the attempt's recording (`upload.files` spans). An inverted or empty interval is also refused. Either case gives `needs_review`: not scored, status `NEEDS_REVIEW` in `planned_trials.csv`, never a 0. Test: `test_f01_…`, three cases. |
| R45-F02: a timeout with no speech was analysed as 0, decided silently | Major | Fixed. `terminal.no_speech` is carried and exported. New setting `no_speech_timeout` (proposal; `exclude` by default, `zero` allowed) gives status `TIMEOUT_NO_SPEECH`, not counted. Test: `test_f02_…` covers both settings. |
| R45-F03: controller flags, faults and recording gaps did not reach the export or the deviation rule | Major | Fixed. `attempts.csv` now carries `flags`, `faults`, `completion_mark_at`, `recording_continuous` and `gaps`. Every controller flag, and a recording that is not continuous (`recording_not_continuous`), is merged into the attempt's deviations, so the `deviations` setting applies to them; a gap is also reported as a problem. Fixed rule `controller_flags`. Test: `test_f03_…`, including the export columns. |
| R45-F04: the outcome was not checked against the terminal reason | Minor | TIMEOUT needs a TIMEOUT terminal. COMPLETE whose interval ends at a stop or fault before the annotated onset is refused. Both give `NEEDS_REVIEW`. A completion said before a later stop is accepted. Test: `test_f04_…`. |
| R45-F05: one malformed or cp932 sheet crashed the export and left an empty folder | Minor | `check_sheet` checks the types. Every file read catches `OSError`, `UnicodeDecodeError` and JSON errors, reports them ("save it as UTF-8 JSON") and goes on. The export reads and computes everything before creating its folder. Test: `test_f05_…`. |
| R45-F06: after-response was 0 when the prompt came after the recall | Minor | It is `None` (not applicable) unless the prompt's audible start lies inside the scored interval. The fixed rule states this. Test: `test_f06_…`, including the exact boundary (R45 mutant 2). |
| R45-F07: a replacement attempt showed as SCORED with no marker | Minor | `planned_trials.csv` has `attempts` and `replacement` columns. New setting `replacements` (proposal; `analyse` by default, `exclude` allowed) gives `EXCLUDED_REPLACEMENT`. Test: `test_f07_…`. |
| R45-F08: absolute path in the summary, no input identity, development sessions mixed in | Minor | The summary has `data_root_name` only. Each file read is listed by relative path and SHA-256, with the code digests. Each participant has a `kind`; group statistics use study sessions (`plan_kind: allocation`), and other sessions are reported in `group_differences_non_study`. On the real data root: 0 study and 5 other, 18 inputs, no account name. Test: `test_f08_…`. |
| R45-F09: tests missed several behaviours; two mutants survived | Minor | The tests above were added. R45's mutant 1 (no stop/fault endpoint), mutant 2 (`<` to `<=`) and a third (after-response always a number) now each fail the tests. Checked on temporary edits; the file was restored and compared. |
| R45-F10: most `RULES` were labels; any value other than "include" meant exclude-all; wrong section cited | Minor | `RULES` now holds only settings the code reads: `deviations`, `no_speech_timeout`, `replacements` and `min_trials_per_condition`. Each has `allowed` values and is validated (`check_rules`; an unknown value raises). What the code does unconditionally is `FIXED_RULES`. The digest covers the applied values and the fixed rules, not the wording. Citations corrected to §6. Test: `test_f10_…`. |

Snapshot after the fixes, for the round-2 check of F01–F03:

| Path | SHA-256 |
|---|---|
| `scoring.py` | `e0601d5883bc171ae1ed1daa9a623bfdcdee31f68fe6f5d56795787b48641a80` |
| `tools/export_results.py` | `ec8cbb1be4b1e6cf0e7fc215c43ea84d44fd9f83ffcb0dae3149f1ba025d13ec` |
| `tests/test_scoring.py` | `79d03b2da0fc93e14a54fc3f00f49a55e90d31bc89547312134a2cd28749a6fd` |

Tests: 357 Python (26 in test_scoring) and 167 JavaScript pass.

## Round 2 (R46: PASS_FOR_SCOPE for R45-F01..F03, 7 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| M5-001-R46-F01: a file position typed as a time can land inside the recording when it starts early on the audio clock, and pass every range check | Minor | Fixed. Every sheet must declare `"time_basis": "audio_clock"`; a sheet without it is refused and reported. A COMPLETE onset more than 1 s after the researcher's completion mark gives NEEDS_REVIEW. |
| M5-001-R46-F02: every controller flag was a fixed deviation, including early speech | Minor | Fixed. New setting `controller_deviations` (proposal): `except_early_speech` by default, `all` allowed. Early-speech flags are still exported as flags. |
| M5-001-R46-F03: credited units on a no-speech timeout were excluded silently | Minor | Fixed. It gives NEEDS_REVIEW ("no speech detected, but units are credited"). |
| M5-001-R46-F04: an attempt recovered after a reload was orphaned and did not mark the rerun as a replacement | Minor | Fixed. The trial and attempt IDs come from the folder when the record has none. A recovered record with no terminal is a FAULT and gets deviation `recovered_after_reload`. Any other attempt of the same trial now makes the scored one a replacement, whatever its record says. |
| M5-001-R46-F05: with no upload record the times went unchecked; an incomplete upload went unflagged | Minor | Fixed. No upload record gives NEEDS_REVIEW. `upload_complete: false` is the deviation `upload_incomplete` and is reported as a problem. |
| M5-001-R46-F06: five surviving mutants: spans across segment files, and some export columns not asserted | Minor | Tests added: evidence in a later segment is accepted, and inside a gap it is refused; the `no_speech`, `faults` and `completion_mark_at` columns are asserted. The "first file only" mutant, the old replacement rule (with an earlier attempt that never finished) and removing the time-basis check now each fail the tests. Checked on temporary edits; the file was restored and compared. |
| M5-001-R46-F07: no reason given in excluded rows; "(0 gap(s))" wording | Minor | Excluded rows in `planned_trials.csv` now carry their deviations, with no value. The gap count is shown only when there are gaps. |

**M5-001 is complete.** Tests: 365 Python (33 in `test_scoring`) and 167 JavaScript pass. The real data root exports cleanly (to scratch).

| Path (after round 2) | SHA-256 |
|---|---|
| `scoring.py` | `2b12e5535ad6dbccce546c94727335a6d35b9d2ff18e34c9fc9de174fc9c4ea7` |
| `tools/export_results.py` | `2f789af6a21334b371e28254c69be462cb550f6da0fd652c333b167beb80efc9` |
| `tests/test_scoring.py` | `bee88ec5c13f4a24abff8b1bda9ed4b837f8a3b150c3ea0d4d8156c3ba5c48e5` |
