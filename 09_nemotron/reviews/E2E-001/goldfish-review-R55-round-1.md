# Goldfish review — E2E-001 / critic + focused / R55 / round 1

## Provenance and scope
- **Fresh context:** yes. Spawned as a fresh subagent with no development-chat history. I read only `ELEPHANT_GOLDFISH_REVIEW.md`, `reviewers/GOLDFISH.md`, the packet, the files it names, and the local dependencies I needed (`STORY_COMPLETION_AND_EVALUATION_DRAFT.md`, `src/experiment/trial.js`, `tools/voice_lab.py`, `tools/experiment_server.py`, `ratings.py`, the tests, and the two validation records).
- **Snapshot:** all 17 SHA-256 values in the packet matched at the start. I checked them again just before writing this report and they still matched: **unchanged**.
  - Outside the snapshot, `tools/experiment_server.py`, `session_store.py` and `decisions.md` were changing while I reviewed (the `create()` signature gained `setup`/`language` between two of my reads). I did not review those changes. They affect R55-F07 only, as noted there.
- **Stage/lenses:** critic + focused. Covered research rules (draft rules 1–6, FIXED_RULES, R45–R52), scoring correctness, export integrity, materials tooling, the scoring page, and whether the tests would catch a revert.
- **Executed (scratch: `…\scratchpad\r55`):**
  - `python -X utf8 -m unittest discover -s tests -p "test_*.py"`: **419 tests, OK**.
  - `node --test tests/*.mjs`: **177 pass**.
  - `python -X utf8 tests/test_scoring.py` (run directly): **35 tests**, compared with 43 under `-m unittest` (see F10).
  - `r55/cmp.py`: the texts in `texts.json` compared with the draft document and with `HEAD`.
  - `r55/cm.py`: `check_materials.screen` run on a manifest shaped the way `voice_lab.render_study` writes it.
  - `r55/probe.py`: scoring and export edge cases. Its exports and roots went to the system temp folder and were deleted.
  - Read-only look at `C:\Users\suraj\tanuki-data\DEV-05\events.jsonl` (seq 12–21) to check `validation/ui_break_ipad.md`.
- **NOT_RUN:**
  - `node tools/check_mouth_inside.mjs`. It starts its own browser on a random port, not the permitted 8875–8879/9355. So "PASS, 54 poses" in `mouth_live.md` was not re-verified by me.
  - `tools/match_speaking_rate.py`. It needs the voice engines, which I may not start.
  - No iPad or visual check of the tongue-only mouth.

## My understanding
On the researcher's request, the draft practice story P00 and the main stories S07–S09 (with their unit keys and accept/insufficient examples) and the draft wording for the two rating questions were loaded as clearly marked drafts.

Scoring now follows the draft's proposals:
- Scorers record, per unit, when correct and wrong versions were said, whether a unit is unscorable, and whether its boundary is uncertain.
- An unscorable unit makes the attempt incomplete, never 0.
- Live trials get prefix/retained/lost measures at the committed candidate's deadline. Reference trials get them at each offline cut, using per-unit sets.
- The primary condition mean requires both planned trials, with a labelled single-trial sensitivity analysis in the export.
- A double-scored subset is chosen once from the plans, and agreement is reported with a 2×2 table.

Separately, the boy model's teeth were removed (tongue only), and preview speeds were rate-matched to morioki at 0.9×.

## Verified as correct (no finding)
- **Texts:** P00/S07/S08/S09 texts, units and all 21 example pairs match the draft character for character. S01–S06 are byte-identical to `HEAD`. Every added story is marked `review: draft`, and the top-level status says draft.
- **Ratings:** `config/ratings.json` wording and anchors match the draft exactly, with `status: "draft"`. The researcher page shows a draft warning (`researcher.js:170-171`).
- **Draft hand-worked checks:** correct→incorrect, incorrect→correct and c→i→c at both cut positions give the draft's gain/loss/net. The illustrative live example gives final 6, prefix 3, retained 3, between 1, after 2.
- **No prompt:** post-prompt measures are blank, not 0. Unscorable is never 0. `min_trials_per_condition` defaults to 2. The sensitivity analysis is exported only when the primary is 2.
- **Export:** still refuses to write into the repository and refuses an existing folder.
- **XSS:** examples and units are rendered with `textContent` (`score.js:207-208`).
- **Live cutoff:** it is the committed candidate's `deadline` as `trial.js:222-276` writes it (offset origin + threshold), consistent with `analyse_reference.cut`.
- **Teeth:** `addMouthInside` builds no tooth or gum meshes when `teeth` is null. The remaining render order (stencil 1, cavity 2, tongue 3; gums/teeth 4–7 only when given) stays back-to-front. The boy profile has `teeth: null, gum: null`. `test_mouth_inside.mjs` covers both.
- **Speeds:** `voices.catalog` uses an explicit REQUESTED speed, then the rate-matched speed, then 1.0, and the tests cover that order. `voice_speeds.json` agrees with the table in `mouth_live.md`. Measured rates of 8.24–8.63 are within ±3% of 8.45, as claimed.
- **`ui_break_ipad.md`:** matches DEV-05 seq 13–19: `break_shown` with `capture_closed: true` at 14, `break_end` at 15, `controller_replaced` ×2 at 16–17, then `enable_tapped`/`audio_enabled` at 18–19. Untested items are labelled as untested. No overstatement found.

## Findings

### E2E-001-R55-F01 — Major — the materials screen crashes on every real render
- **Where:**
  - `tools/check_materials.py:76-78` and `:85-89`, against `voices.py:431` and `:323` and `tools/voice_lab.py:174`.
  - Requirement: draft step 2 (the 15% screen, trailing silence) and the packet's question about the 15% flag and trailing silence.
- **Evidence:**
  - `voices.make_track` returns `speech` as `[start, end]`. `synthesize` stores it unchanged as `speech_span_s`, and `render_study` copies it into the manifest. So `speech_span_s` in a real study manifest is a two-element list, not a number of seconds.
  - `check_materials.screen` then computes `dur - lead - span`, which raises `TypeError: unsupported operand type(s) for -: 'float' and 'list'`. Reproduced in `r55/cm.py`.
  - Even without the crash, the `isinstance(..., (int, float))` filter would drop every main story. The median would be None and the 15% flag would never fire, silently.
  - The tests pass only because `test_check_materials.py:53-54` builds `speech_span_s` as a scalar, a shape no real manifest has.
- **Fix:** derive span = `end - start` from the list, and trailing silence = `duration_s - end`. Accept a scalar too, for older manifests. Change the test fixture to the real `[start, end]` shape, or build it by calling `voice_lab`'s manifest code with a fake engine.
- **Verification:** run `screen` on a manifest from `RenderTest`'s fake render. The 15% flag fires and trailing silence equals duration minus end.

### E2E-001-R55-F02 — Major — prefix credit ignores rule 4's "unresolved pair earns 0", so lost/net are wrong
- **Where:**
  - `scoring.py:93-95` (FIXED_RULES `prefix_credit`), `:414-417` (`prefix_credited`), `:420-426`.
  - Requirement: draft rule 4 ("An unresolved pair of incompatible answers earns 0") and the set accounting ("|C minus F| = initial credit subsequently lost").
- **Evidence:** `prefix_credited` always credits the unit when the last statement before the cut is correct. The sheet cannot say whether a wrong→correct sequence was an explicit self-correction or an unresolved contradiction.
  - Probe P1: wrong at 110, correct at 120, no explicit correction. The adjudicator correctly gives final credit 0. At the live cutoff (125) the code gives prefix 1 and **lost 1, net −1**.
  - So the export reports "initial credit subsequently lost" for a unit that was never creditable. The prefix measured after the last statement even disagrees with the final credit.
  - FIXED_RULES cites rule 4 as its basis, which it only half implements.
- **Fix (either):**
  - (a) Record the scorer's own prefix decision, as the draft's annotation columns already propose (`initial_credit` beside `final_credit`, per unit, at the cutoff). Or add an `unresolved` marker per unit or per statement that `prefix_credited` honours.
  - (b) At minimum, mark NEEDS_REVIEW when the derived prefix at a cut after the last in-interval statement differs from the adjudicated credit.
- **Verification:** a test with an unresolved pair before the cutoff gives prefix 0 and lost 0, and the inconsistency case is flagged.

### E2E-001-R55-F03 — Major — `credited: true` after a final wrong version is accepted silently, and the page makes this easy
- **Where:**
  - `scoring.py:143-163` (no reconciliation) and `experiment/score.js:180-199`. "Mark now" sets `credited = true`. "Mark wrong" leaves `credited` unchanged.
  - Requirement: draft rule 4 ("A later incorrect explicit correction removes that unit's final credit").
- **Evidence:**
  - Probe P2: a unit with evidence at 110, wrong at 120, `credited: true` gives full 1, prefix 0, **retained 1**, with no problem and `needs_review = false`.
  - On the page, a scorer who marks the correct version (auto-credited) and then the later wrong correction gets exactly this sheet unless they remember to untick the box.
  - When the last statement inside the scored interval is wrong, rule 4 gives 0 whether the wrong version was an explicit correction or an unresolved contradiction. So this sheet is always inconsistent with the rule. Because the adjudicated `credited` is the primary endpoint, this can change the primary score.
- **Fix:**
  - In `score_attempt`, when `credited` is true and the last in-interval statement is wrong, call `a.review(...)` (or at least add a problem).
  - On the page, show a warning on that unit row (or clear `credited` when "Mark wrong" is the latest mark), and say so in the save result.
- **Verification:** a scoring test for the inconsistent sheet, and a `score_core` test for the page rule.

### E2E-001-R55-F04 — Minor — `wrong` times are not range-checked against the recording (R45-F01 invariant)
- **Where:** `scoring.py:346-351`, which collects only `evidence` and `completion_onset`, against the module docstring's "Times outside the attempt's recording are refused".
- **Evidence:** probe P3. A `wrong` time of 12.0 (a file position typed as a clock time) is not refused (`needs_review = false`). `_statements` then drops it silently, so the prefix sees only the correct version. The same mistake in `evidence` is refused.
- **Practical risk:** low through the page, because `clockAt` clamps to the file. It matters for sheets written by hand or converted with `file_to_clock`.
- **Fix:** include `u["wrong"]` in `times` at line 346, and add a test.

### E2E-001-R55-F05 — Minor — the double-scoring subset depends on which sessions exist when it is written, and cannot be extended
- **Where:** `tools/select_double_scoring.py:46-48` and `scoring.py:661-673`.
- **Evidence:**
  - The rotation index `i` is the participant's position in `sorted(plan)` among the study sessions present when the tool runs. Probe P7: P3's 0.5 s pick is `d2` when P2 is absent and `d1` when P2 is present.
  - The file is write-once, and sessions are created per participant at the visit (setup carries the consent confirmation). So running it early freezes a subset that misses every later participant, and the tool refuses to add them. Running it only after all sessions exist works, but neither the docstring nor any check says so.
- **Fix (either):**
  - Key the rotation on something fixed per participant (e.g. the frozen allocation row number), and allow an append mode that adds new participants without changing existing entries.
  - Or refuse and warn unless the expected number of study participants is present.
- **Also:** `tools/select_double_scoring.py` has no tests (write-once, study-only, dry-run).

### E2E-001-R55-F06 — Minor — the "double-score" badge disappears once anyone saves a sheet
- **Where:** `experiment/score.js:48-55`. The badge is the fifth branch, so it shows only while an attempt has no sheet, no outcome and no review state.
- **Scenario:** scorer A scores a subset attempt and the badge turns into "1 sheet(s)". Scorer B can no longer see that this attempt needs an independent second score, which is when the badge is most needed.
- **Fix:** render the double-score badge in addition to the state badge (e.g. "double-score 1/2").
- **Also:** `score_api._subset`/`_examples` and the `double_score` field have no tests.

### E2E-001-R55-F07 — Minor — `annotations.csv` reports values that look definite but are not
- **Where:** `tools/export_results.py:104-111` and `:77-80`.
- **Evidence:**
  - `prompt_occurred = a.prompt_audible is not None`. `prompt_audible` is set only after adjudication and every review check (`scoring.py:310-374`). Probe P5: an unadjudicated attempt whose encouragement played exports `prompt_occurred = False`. The same happens for NEEDS_REVIEW attempts, and when the prompt's audible start falls after the scored interval. These are exactly the pre-adjudication rows that double scorers produce.
  - `language` is read from `session.get("language")`, a key the snapshot's server never writes, so it is always blank. The out-of-snapshot server change now stores it under `setup.language`.
  - `text_version` and `rubric_version` are the same digest.
  - The `inputs` argument is unused: sheets are read a second time without being hashed.
- **Fix:**
  - Derive `prompt_occurred` from `trial.plays`, independent of adjudication, and leave it blank when unknown.
  - Read `setup.language`.
  - Either document that the two version columns share one digest, or hash the units/examples separately.
  - Record the re-read inputs.

### E2E-001-R55-F08 — Minor — a statement exactly at the live cutoff counts both in the prefix and as "between cutoff and sound"
- **Where:** `scoring.py:389` (`cutoff <= first`) against `:416` (`t <= c`).
- **Evidence:** probe P4. Evidence at exactly 125.0 (the cutoff) gives prefix 1 and between 1. The measures are meant to be disjoint (the draft: "never label these post-prompt recovery").
- **Fix:** use `cutoff < first` for `between`, or `t < c` for the prefix, and document which side the boundary belongs to.

### E2E-001-R55-F09 — Minor — agreement counts unscorable units, and pools all sessions
- **Where:** `scoring.py:628-652`.
- **Evidence:**
  - Probe P6: two scorers who both mark all seven units unscorable produce agreement 1.0 with seven "neither" cells. A unit nobody could judge inflates agreement.
  - The function also pools development sessions and attempts outside the preselected subset. The export says group statistics are study-only.
- **Fix:** leave out unit pairs where either scorer marked the unit unscorable (report their count separately). Restrict to study sessions, optionally to the subset, or report those apart.

### E2E-001-R55-F10 — Minor — StoryDraftScoringTest is defined after `unittest.main()`
- **Where:** `tests/test_scoring.py:620-624`.
- **Evidence:** `python tests/test_scoring.py` runs 35 tests. `python -m unittest tests.test_scoring` runs 43. The 8 new draft-rule tests (including the min-2 revert guard) are silently skipped when the file is run directly. The module-level `setUpModule`/`tearDownModule` pair is sound under unittest discovery (it restores the shared `RULES` dict even when a test fails), and the min-2 revert is caught by `assertEqual(_PRIMARY_MIN, 2)`. Only the direct run loses it.
- **Fix:** move the `if __name__ == "__main__"` block to the end of the file.

### E2E-001-R55-F11 — Minor — two different "initial" measures, and an unclear status for unscorable trials
- **Where:** `scoring.py:80-82` and `:385-386`, `export_results.py:63-64` and `:114`, `score.js:256`; `scoring.py:485`.
- **Evidence:**
  - `initial_units` counts units first said before the *audible onset*, ignoring corrections. The draft's "Initial-prefix score" is at the *cutoff*, with corrections. That is `prefix_units`, and in `annotations.csv` it is `initial_credit`.
  - So the score page's "initial N" and `attempts.csv` `initial_units` are not the draft's initial-prefix score, even though the name suggests they are.
  - A trial whose only attempt has unscorable units is listed as `UNSCORED: COMPLETE` in `planned_trials.csv`, which hides the reason.
- **Fix:** rename (e.g. `before_audible_onset_units`) or document the difference in the export docstring, and give the unscorable case its own status (`INCOMPLETE_UNSCORABLE_UNITS`).

### E2E-001-R55-F12 — Minor — the draft status of the stories and examples is not shown where people use them
- **Where:** `experiment/researcher.js:258`, `experiment/score.js:206-208`, `tools/voice_lab.py:182`.
- **Evidence:**
  - The ratings draft warning exists. However, the researcher page shows the stimuli only as `Stimuli: study-draft, N clips`, in plain text. `voice_lab` hard-codes `kind: "study-draft"`, so the label will not change on approval and does not reflect `texts.json` status.
  - The scoring page shows the examples as "✓ … ✗ …" without saying that they are draft coding decisions, "not a complete synonym dictionary" (draft, and `texts.json` `scoring_notes`).
- **Fix:** surface `texts.json` `status` (or each story's `review`) as a warning on the researcher page. Label the examples "draft examples" on the scoring page.

### E2E-001-R55-F13 — Minor — smaller tooling notes
- **`check_materials.py:85-92`:** the flag compares *speech span*, while the draft's proposal is "duration more than 15% above/below the main-story median". Speech span is a defensible choice, but say in the output and docstring that it departs from the draft wording.
- **`check_materials.py:106-108` and `:129-131`, `select_double_scoring.py:46-62`:** check-then-write. Use `open(..., "x")` so "never overwritten" also holds against a race.
- **`tools/match_speaking_rate.py:41-43`:** voiced frames use an absolute −40 dB threshold on *un-normalised* engine output. `synthesize` normalises but `rate()` does not, so speaking time depends on each engine's output level. Separately, the rate is matched on the two short scripts only, not on the stories. Both are acceptable for preview defaults. `mouth_live.md` already says the result is unconfirmed by ear. Consider normalising before `frame_db`.
- **`voices.py:170`:** the speed lookup key uses the *requested* style string, while `match_speaking_rate.py:86` writes the *installed* style name. They match today. If a requested name differs from the installed one only in normalisation, the default speed would silently fall back to 1.0.

## Open research decisions / evidence gaps (not code defects)
- The scoring rules themselves (unit-5 interpretation, 朝→午前, お宮→神社, the correction rule, the boundary straddling rule, min-2 missingness, the 48-recording subset) remain draft proposals. That gates collection, not synthetic work.
- The draft stories and rating wording are unreviewed by native speakers. That gates audio rendering for the study and participant use.
- Not re-verified by me: the tongue-only mouth on the iPad, and "PASS, 54 poses" (NOT_RUN). `mouth_live.md` does not overstate them; it cites the run.
- Matched speaking rates are not confirmed by ear. This is stated in `mouth_live.md`.
- Out of this snapshot: the camera chunk and the concurrent `experiment_server.py`/`session_store.py` edits.

## Verdict
**NEEDS_FIXES** for the E2E-001 scope.
- **F01** makes the materials screen unusable on real renders.
- **F02** and **F03** let the per-unit statement record and the final/prefix credit disagree, without a flag, in ways that contradict draft rule 4. F03 can affect the primary score.
- **F04–F13** are Minor.

The materials loading, the ratings wording, the min-2 rule, the unscorable rule, the export's no-overwrite and no-repo guarantees, the teeth removal, the speed precedence and the validation records all checked out.

This verdict does not cover the camera chunk, the out-of-snapshot server/session edits, any visual or iPad behaviour, or participant use.
