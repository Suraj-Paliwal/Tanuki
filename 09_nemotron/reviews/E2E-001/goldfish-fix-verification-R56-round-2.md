# Goldfish fix verification — E2E-001 / round 2 / R56

## Provenance and scope
- **Fresh context:** yes. Fresh subagent. I read `packet-round-2.md`, `goldfish-review-R55-round-1.md`, `resolution.md`, the snapshot files and the local code they call (`voices.py`, `tools/voice_lab.py`, `analyse_reference.py`, `tests/test_voices.py` fakes).
- **Snapshot:** all 10 SHA-256 values in the packet matched at the start and again just before writing this report: **unchanged**. Other files (`experiment/ipad.*`, `researcher.*`, `tools/experiment_server.py`, `tests/test_experiment_server.py`) changed in the working tree while I worked. They are out of scope and I did not review them.
- **Scope:** F01, F02, F03 and their immediate surroundings, as the packet says. Minor fixes only where they touch these (F04, F08, F10).
- **Executed** (scratch `…\scratchpad\r56`; no voice engines, no browser, no microphone, no server or port started, `tanuki-data` not touched):
  - `python -X utf8 -m unittest discover -s tests -p "test_*.py"`: **434 tests, OK** (resolution says 431; out-of-scope test files changed meanwhile).
  - `node --test tests/*.mjs`: **182 pass, 0 fail**.
  - `python -X utf8 tests/test_scoring.py` run directly: **47 tests**, the same as `-m unittest tests.test_scoring` (47). F10 fixed.
  - `r56/f01.py`: a 12-clip study render through `voice_lab.render_study` with the test suite's `FakeEngine`/`FakeNemo` (no real engine), then `check_materials.screen` and `check_materials.main` on the written `manifest.json`. Temp output in scratch, deleted.
  - `r56/f0203.py`: `check_sheet`/`score_attempt`/`prefix_credited`/`set_accounting` probes, `load_attempts` reference cuts, and a full `export_results.export` on a temporary data root (system temp, deleted).
  - `r56/f03.mjs`: `ruleFourProblems` and `buildSheet` from `experiment/score_core.js` under Node.
- **NOT_RUN:** the scoring page in a browser. The `score.js` points below are from reading the code plus the `score_core.js` probe.

## F01 — materials screen on a real manifest: **FIXED**
- `check_materials.py:78-84` reads `speech_span_s` as `[start, end]`: speech = end − start, leading = start, trailing = duration − end. A non-list span is flagged "render again" rather than crashing.
- `:92-99` the 15% flag now uses clip duration (the draft's wording), with the speech length shown beside it. The docstring says so.
- Probe `f01.py`, on a manifest written by `render_study` itself: no exception. For all 10 stories `trailing_silence_s == duration_s − end` (0.285 s each). The median main-story duration was 5.42 s. S07 (+16.6%), S08 and S09 (−23.2%) were flagged; the others were not. P00 (practice) is left out of the comparison. The CLI wrote the CSV, and a second write to the same path was refused (`open(..., "x")`).
- `tests/test_check_materials.py:53-55` now builds the real `[start, end]` shape and checks trailing silence and speech length.

## F02 — the `unresolved` flag: **PARTLY FIXED**
Fixed where the packet points:
- **`check_sheet`** (`scoring.py:170-177`): unresolved + credited is refused. Unresolved without both a correct and a wrong time is refused. A non-boolean is refused. Probe: all four cases raise `ScoringError`.
- **`prefix_credited`** (`:443-448`): 0 once both versions are in the prefix. R55's probe P1 (wrong 110, correct 120, unresolved, live cutoff 125) now gives **prefix 0, lost 0, net 0, no review**. In R55 it gave lost 1, net −1. With correct 110 and wrong 128 marked unresolved, the prefix is credited at 112 and 125 and not at 129. That matches FIXED_RULES `prefix_credit` as now written.
- **`set_accounting` / reference-cut set columns** (`:451-457`, `:641-652`): reference probe with cuts at 104.5/105.0. Unit 1 (wrong 102, correct 103, unresolved) is not in the prefix. Unit 2 (correct 103, wrong 110, unresolved) is in the prefix and lost. Unit 3 credited. Result: prefix 2, retained 0, lost 1, net −1 at both cuts, and 1/0/0/0 for no cut, as the documented rule says. `reference_cuts.csv` carries the same values.
- `attempts.csv` for the live probe: prefix 1, retained 0, lost 0, correct.

Not fixed in the export's per-unit annotation (see R56-F01): `annotations.csv` `initial_credit` still ignores `unresolved`. So R55-F02's symptom (initial credit, then "lost", for a unit that was never creditable) survives in that file.

## F03 — rule 4 consistency: **FIXED** (with Minor residuals R56-F02, R56-F03)
- **`score_attempt`** (`scoring.py:381-394`): R55's probe P2 (correct 110, wrong 120, credited) now gives `needs_review = True` with "credited, but its last version in the interval is wrong (rule 4: 0)". Wrong 110 → correct 120, neither credited nor unresolved: needs review ("corrected to the right version but not credited"). An explicit self-correction (credited), c→w→c credited, c→w uncredited, and unscorable units all pass without review, as intended. The problems reach the save result (`score_api.py:255-257` → `score.js` result box).
- **`score_core.js`**:
  - `ruleFourProblems` (`:63-78`) flags credited-with-last-wrong, corrected-but-uncredited, and unresolved without both versions.
  - `buildSheet` (`:50`) never saves an unresolved or unscorable unit as credited.
  - Probe `f03.mjs`: every one of these cases behaves as described. `tests/test_score_core.mjs:86-99` covers them.
- **`score.js`**:
  - "Mark wrong" unticks the credit (`:200`).
  - Ticking unresolved or unscorable unticks it (`:206`).
  - The rule-4 warning is rendered above Save (`:218-219`, `score.html:102`).
- Minor fixes nearby, confirmed by tests and probes:
  - **F04:** `wrong` times outside the recording go to review (test at `test_scoring.py:782-785`).
  - **F08:** a statement exactly at the cutoff counts in the prefix only (`between = 0`).
  - **F10:** the direct run of `test_scoring.py` now runs all 47 tests.

## New or remaining defects

### E2E-001-R56-F01 — Major — `annotations.csv` `initial_credit` ignores `unresolved`, and no export carries the flag
- **Where:**
  - `tools/export_results.py:113` builds `detail = {"statements": ...}` without `"unresolved"`, then calls `scoring.prefix_credited(detail, a.live_cutoff)` at `:127`.
  - `ANNOTATION_FIELDS` (`:70-74`) and the `units.csv` columns (`:227-228`) have no `unresolved` column.
- **Requirement:** draft rule 4 ("an unresolved pair earns 0"), FIXED_RULES `prefix_credit` (R55-F02), and the draft's per-unit `initial_credit`/`final_credit` annotation.
- **Failure:** in probe `f0203.py`, a live trial with cutoff 125 and unit 1 marked wrong at 110, correct at 120, unresolved. `attempts.csv` correctly gives prefix 1 (unit 2 only) and lost 0. But the adjudicator's `annotations.csv` row for unit 1 says **`initial_credit = True`, `final_credit = False`**. Anyone deriving lost/net from the annotation columns gets the R55-F02 error (lost 1, net −1). The unresolved decision itself cannot be recovered from `units.csv` or `annotations.csv`, so it cannot be told apart from a final wrong version. The primary endpoint (`credited`) is not affected.
- **Fix:** pass the unit's flag, i.e. `detail = {"statements": ..., "unresolved": u.get("unresolved", False)}`. Add `unresolved` to `ANNOTATION_FIELDS` and to the `units.csv` columns.
- **Verification:** extend `test_r55_rule_4_unresolved_pairs_and_inconsistent_credit`, or the export test, so that the annotation row of an unresolved unit with both versions before the cutoff has `initial_credit` False and `unresolved` True.

### E2E-001-R56-F02 — Minor — page and analysis disagree on statements outside the scored interval; "Mark wrong" can silently zero a unit
- **Where:**
  - `experiment/score.js:200` (Mark wrong always unticks the credit).
  - `experiment/score_core.js:66-75` (`ruleFourProblems` uses every marked time).
  - `scoring.py:383-393` (the consistency check uses only statements inside the scored interval, and skips any unit marked unresolved).
- **Failure (probes):**
  - Correct at 110, wrong at 160, completion onset 150. Python treats the wrong version as outside the interval.
    - After "Mark wrong" the page saves `credited: false` with no page warning and no server review. The result is final 0, prefix 1, **lost 1**, although FIXED_RULES (last statement inside the interval is correct) would credit it.
    - If the scorer keeps the credit, the page warns "credited, but the last version marked is wrong" and the server accepts the sheet. The two checks disagree.
  - Unresolved with one version outside the interval (wrong at 95 before recall zero, or at 160 after completion; correct at 110): accepted without review. The result is final 0, prefix 1, lost 1, with only a correct version inside the interval.
- **Note:** whether a wrong version spoken after 「以上です」 should remove credit is partly a research decision. The defect is that the page, the analysis and FIXED_RULES give different answers without a flag.
- **Fix:** give `ruleFourProblems` the scored interval (or at least the completion onset), and untick only when the new wrong time is the last statement inside it. In `score_attempt`, also send to review an uncredited unit whose last in-interval statement is correct and whose wrong versions all lie outside the interval. Send to review an unresolved unit that lacks both versions inside the interval. Or state the outside-interval rule in FIXED_RULES and follow it in both places.
- **Verification:** score and `score_core` tests with a wrong time after the completion onset.

### E2E-001-R56-F03 — Minor — the rule-4 warning goes stale when the credit box is clicked; independent scorer sheets are never checked
- **Where:** `experiment/score.js:175`. The credited checkbox's `change` handler sets `form.credited[i]` but does not call `render()`, and the warning is computed only in `render()` (`:218-219`). Also `scoring.score_attempt` checks rule 4 on the adjudicated sheet only.
- **Failure:** after "Mark wrong" (credit unticked), a scorer re-ticks the credit. No warning appears until some other action re-renders. For an adjudicated sheet, the server still flags it on save (not silent). An independent scorer's sheet with credited-plus-last-wrong is saved with no check anywhere. It then feeds `scorer_agreement` and the scorer rows of `annotations.csv`. Unticking also leaves a stale warning on screen.
- **Fix:** call `render()` (or update `#rule4`) in the checkbox handler. Optionally report rule-4 problems for scorer sheets in the save result as well.
- **Nit, same area:** a correct and a wrong time at the same millisecond sort differently. Python puts the correct one last, because tuples sort `(t, False)` before `(t, True)`. JavaScript's stable sort puts the wrong one last. So the page warns about a sheet that the server accepts. Unlikely in practice.

### Nit — `check_materials.py:84`
`row["flag"] = "speech span not recorded…"` overwrites an earlier "clip text differs from texts.json" flag set at `:76`. Probe: text differs and span is a scalar, and only the span message remains. Append the message, as the clipped-samples branch at `:89-90` does.

## Verdict
**NEEDS_FIXES** for the round-2 scope.
- **F01: FIXED.**
- **F03: FIXED.** `score_attempt` and the page's main path both enforce rule 4, with tests.
- **F02: PARTLY FIXED.** `check_sheet`, `prefix_credited`, `set_accounting` and the reference-cut columns are correct. `annotations.csv` `initial_credit` still credits an unresolved pair (R56-F01, Major, a one-line fix plus a column).
- R56-F02 and R56-F03 are Minor and can be fixed without re-review under the lighter cadence. R56-F01 needs a quick recheck.

This verification covers only the snapshot above. It does not cover browser or iPad behaviour, the out-of-scope files that changed during the review, or participant use.
