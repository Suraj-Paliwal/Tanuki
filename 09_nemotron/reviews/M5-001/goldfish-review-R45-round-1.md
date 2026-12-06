# Goldfish review — M5-001 / critic + readiness / R45 / round 1

## Provenance and scope
- Fresh context: yes. I was spawned as a separate subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet, the relevant `goal.md` sections, the files under review and their local dependencies (`session_store.py` finalisation, `src/experiment/trial.js` flags/terminal), plus real `trial.json`/`session.json` records (read only).
- Snapshot: packet M5-001. SHA-256 checked before and after the review, and unchanged:
  - `scoring.py` `7a61c129…e220661`
  - `tools/export_results.py` `f8fdad15…dcf8`
  - `tests/test_scoring.py` `d3e5ff48…c8dcf6`
  The files are untracked in Git, so the hash manifest is the snapshot identity.
- Stage/lenses: critic and readiness for scoring and export. Covers the scored interval, unit counts, clock conversion, agreement/kappa, participant means and paired differences with t intervals, missingness, deviations, export safety and test strength.
- Section numbering: the packet's "goal.md §7 event precedence and scored interval" is in fact `goal.md` §6, subsection "Event precedence and scored interval" (lines 179–196). §7 is timing evidence.
- Executed (all scratch under `…\scratchpad\r45`):
  - `python -B -m unittest tests.test_scoring -v`, with TMP set to scratch: 17/17 OK. I did not run the full 342/167 suites (NOT_RUN).
  - `python tools/export_results.py --data-root C:\Users\suraj\tanuki-data --out <scratch>\real_export`: succeeded. Afterwards the data root still held only its five session folders, and no `exports/` folder had been written there.
  - Probe script `r45\probe\probe.py`, on synthetic fixtures built with the test helpers: results are quoted in the findings below.
  - Mutation runs on copies in `r45\mut1` and `r45\mut2`: both mutants survive (F09).
  - No microphone, browser or services were used. No processes were left running.

## My understanding
People score; the code validates and combines their scores. Each attempt has independent scorer sheets and one adjudicated sheet. The adjudicated sheet gives:
- per-unit credit, with evidence times on the attempt's AudioContext clock;
- the spoken completion onset;
- the outcome;
- the deviations.

For COMPLETE or TIMEOUT outcomes, units count only if they have evidence inside the scored interval. That interval runs from `recall_zero` (the instruction's audible end) to the earliest of the annotated completion onset, the cap, or the stop/fault time. A late operator completion mark must never extend it. Units are then split at the encouragement's audible start into initial-segment and after-response counts.

At participant level, each planned dialogue trial gets a status. Condition means come only from SCORED trials, never from zeros for missing trials. Paired differences 0.5−1.0 and 2.0−1.0 go into t-based 95% CIs. Research-owned choices are explicit `RULES` marked "proposal". The export writes CSV/JSON summaries outside the repository, never overwrites and never copies audio.

## Findings

### M5-001-R45-F01 — Major — an entry error becomes a scored zero instead of a problem trial
- **Location:** `scoring.py` `score_attempt` lines 190–215 and `scored` property 148–150. `check_sheet` 101–103 does no range check.
- **Requirement:** `goal.md` §8, §13: "missing is not zero"; expected calculations must match.
- **Evidence:** scorers will annotate by listening to `microphone.wav`. In it, positions are file-relative, and converting them needs `file_to_clock`. Nothing checks that annotated times lie on the attempt's clock range. Probe results:
  - Completion onset 45.0 (file-relative) instead of 145.0 gives interval `(100.0, 45.0, 'completion')`, which is inverted. The result is `scored True, full 0`, with four per-unit problems.
  - Evidence 11–14 instead of 111–114 gives `scored True, full 0`.
  - In both cases `planned_trials.csv` shows `SCORED` with `full_units` 0, and the 0 enters the condition mean. The per-unit problem strings sit in `attempts.csv`, but the trial is still analysed.
- **Failure scenario:** a scorer forgets the file-to-clock conversion on one sheet. The trial silently contributes 0 units, and the participant's paired difference shifts by up to 3.5 units.
- **Fix:**
  - Reject or flag as unscored any adjudicated sheet whose completion onset is before `recall_zero`.
  - Do the same when any evidence time lies outside the attempt's recorded range (`upload.files[*].start_frame … +samples` over the sample rate).
  - Consider a status such as `NEEDS_REVIEW` when credited units fall outside the interval, instead of SCORED.
- **Verification:** tests for an inverted interval and for file-relative evidence, each asserting non-SCORED status and no 0 in the means.

### M5-001-R45-F02 — Major — a TIMEOUT with no speech is analysed as a zero, decided silently
- **Location:** `scoring.py` `SCORED_OUTCOMES` line 42, `score_attempt` 188–215 and `RULES["analysed_attempt"]`. `tools/export_results.py` lines 61–69 drop `terminal.no_speech`.
- **Requirement:** `goal.md` §6 step 4: "No speech before the cap is a timeout, not a successful zero-score completion". The precedence table says "`TIMEOUT`, not completed/zero-score". §14 makes the primary scoring endpoint research-owned.
- **Evidence:**
  - The controller records `terminal.no_speech` (`src/experiment/trial.js` `onCapCheck`).
  - Probe: a TIMEOUT with `no_speech: true` and an empty adjudicated sheet gives `scored True, full 0, problems []`, so it counts as 0 in the condition mean.
  - The `analysed_attempt` rule says "adjudicated COMPLETE or TIMEOUT" but never states that a no-speech timeout counts as zero.
  - The export does not carry `no_speech`, so an analyst cannot even find these trials.
- **Failure scenario:** a participant freezes on one 2.0 s trial and says nothing for three minutes. That trial enters the 2.0 mean as 0, which is exactly the "zero-score" reading the goal text disallows. No proposal rule records the choice.
- **Fix:**
  - Give no-speech timeouts their own status, e.g. `TIMEOUT_NO_SPEECH`.
  - Add an explicit `RULES` entry (proposal) that decides whether they are included as 0 or excluded.
  - Export `no_speech` in `attempts.csv`.
- **Verification:** a test where a no-speech timeout yields the new status under the default rule, plus a test with the rule flipped.

### M5-001-R45-F03 — Major — controller flags, faults and recording gaps never reach the export or the deviation rule
- **Location:**
  - `scoring.py` `score_attempt`: `deviations` comes only from the adjudicated sheet (line 184).
  - `participant_results` lines 283–284.
  - `tools/export_results.py` lines 61–69: the `attempts.csv` columns.
  - `load_attempts` line 318 discards `rec["upload"]`.
- **Requirement:**
  - `goal.md` §6: "Log late suppression failures as deviations and retain them in exports"; overlap after commit should be flagged "for the predeclared deviation rule".
  - A retrospective completion must "never erase … a post-completion prompt deviation".
  - §10: a gap is "never … silence".
  - §13: "Exports distinguish … deviation".
- **Evidence:**
  - `trial.json` carries `trial.flags`: `early_speech`, `speech_in_progress_at_recall_zero`, `speech_overlaps_prompt`, `deadline_already_past`. Real record DEV-01/t1 has `speech_overlaps_prompt`.
  - `trial.json` also carries `trial.faults`, `completion_mark_at`, `upload.gaps` and `upload.recording_continuous`.
  - None of these appear in any export file. The probe searched every output file for `speech_overlaps_prompt` and for "gap": both False.
  - With `deviations = "exclude"`, a trial with a controller `speech_overlaps_prompt` flag and a recording gap stays `SCORED 4`.
- **Failure scenario:** the research team predeclares "exclude deviations". An adjudicator does not copy the controller's overlap flag into the sheet's `deviations`, and the trial is still analysed. A trial whose recording has a capture gap is scored as if continuous, with no indication in the export. The goal requires "retain them in exports", and they are lost.
- **Fix:**
  - Export `flags`, `faults`, `completion_mark_at`, `recording_continuous` and `gaps` per attempt.
  - Merge the controller deviation flags into the deviation set used by `participant_results`, or require the adjudicator's list to be a superset and report a problem when it is not.
  - Treat a non-continuous recording as a problem.
- **Verification:** a fixture with a `speech_overlaps_prompt` flag and an `upload.gaps` entry, asserting it appears in `attempts.csv` and is excluded under the exclude rule.

### M5-001-R45-F04 — Minor — the adjudicated outcome is not checked against the terminal reason
- **Location:** `scoring.py` `score_attempt` lines 184–197.
- **Requirement:** `goal.md` §6: keep terminal reason and adjudicated outcome distinct; aborted and faulted trials are not scores. §13: exports distinguish aborted, timeout and complete.
- **Evidence:** probe: terminal `ABORTED` at 120 s, adjudicated `TIMEOUT`, gives interval `(100, 120, 'aborted')`, `scored True, full 3`, and no problem. Likewise, a `COMPLETION_CANDIDATE` terminal adjudicated `TIMEOUT` would score up to the cap, past the completion.
- **Failure scenario:** one wrong outcome choice turns a researcher-stopped trial into an analysed score, with no warning in the export.
- **Fix:** add a problem when outcome TIMEOUT has a terminal reason other than TIMEOUT. Also add one, at least a warning, when the interval end reason disagrees with the outcome (e.g. COMPLETE ending at 'aborted').
- **Verification:** unit test for both cases.

### M5-001-R45-F05 — Minor — one malformed sheet crashes the whole export and leaves an empty folder
- **Location:**
  - `scoring.py` `check_sheet` lines 88 and 91: `sorted` on mixed unit types, and `u["unit"]` on a non-dict entry.
  - `load_attempts` line 325: only `ScoringError` and `JSONDecodeError` are caught.
  - `tools/export_results.py` line 54: `mkdir` runs before loading.
- **Evidence:** probe results:
  - Units `[1, "2", 3…7]` give `TypeError: '<' not supported between instances of 'str' and 'int'`.
  - A sheet saved in cp932 (plausible for a Japanese team on Windows) gives `UnicodeDecodeError`.
  - Both leave the output directory present and empty.
- **Fix:**
  - Validate types inside `check_sheet`, raising `ScoringError`.
  - Catch `UnicodeDecodeError`/`OSError` per file and report it as a problem.
  - Load before creating the folder, or clean up on failure.
- **Verification:** the two probe cases as tests, asserting a reported problem and a completed export.

### M5-001-R45-F06 — Minor — the after-response count is 0, not "not applicable", when the prompt was audible after the scored interval
- **Location:** `scoring.py` `score_attempt` lines 198–214.
- **Requirement:** `goal.md` §3 secondary outcome "newly conveyed information after response" and §6 post-completion prompt deviation; zeros must not stand in for absent measurements.
- **Evidence:** probe: completion onset 150, encouragement audible at 152 (a late suppression failure). Result: `initial 3, after 0`. The prompt did not occur within the scored interval, so the after-response measure is undefined, but 0 is reported.
- **Related:** `first` uses only in-interval evidence. A unit voiced during flagged early speech and repeated after the prompt is therefore counted as "newly conveyed after response".
- **Fix:** set `after_response_units = None` when `prompt_start` is not inside `[start, end]`. Decide, via a proposal rule, whether pre-interval evidence disqualifies "new".
- **Verification:** unit test.

### M5-001-R45-F07 — Minor — a replacement attempt is SCORED with no exposure flag
- **Location:** `scoring.py` `participant_results` lines 274–287.
- **Requirement:** `goal.md` §6: "Restarts/replacements require a recorded protocol decision because repeating a story changes exposure."
- **Evidence:** an aborted or faulted attempt followed by a COMPLETE attempt of the same trial gets status `SCORED` in `planned_trials.csv`. Nothing in that table shows the story was heard twice. `attempts.csv` lists both, but nothing links them.
- **Fix:** add an `attempts` count and/or a `REPLACEMENT` marker to `planned_trials.csv`. Add a proposal rule for whether replacements are analysed.
- **Verification:** fixture with ABORTED a001 and COMPLETE a005.

### M5-001-R45-F08 — Minor — export metadata leaks the absolute path, records no input identity and does not separate development sessions
- **Location:** `tools/export_results.py` lines 88–101.
- **Evidence:**
  - The real-data export's `summary.json` contains `"data_root": "C:\\Users\\suraj\\tanuki-data"`, which exposes the local account name when an export is shared with an analyst.
  - The module docstring promises "the inputs read", but only session IDs are recorded. There are no digests of the sheets or `trial.json`, and no `scoring.py` version or hash, so an export cannot later be matched to the sheets it used.
  - The real export reports `"participants": 5`. All five sessions are `plan_kind: development`, including `P01-T01`, whose name looks like a participant's. No CSV carries `plan_kind` or stimuli kind, and development sessions enter the group CIs. The `note` asks the analyst to check this by hand.
- **Fix:**
  - Record the data-root folder name or a hash instead of the absolute path.
  - Record SHA-256 of each sheet and trial record read, plus the code hash.
  - Carry `plan_kind` per participant and exclude non-study sessions from group statistics by default, or report them separately.
- **Verification:** export test asserting no absolute path and that a development session is reported separately.

### M5-001-R45-F09 — Minor — tests miss several required behaviours; two mutants survive
- **Location:** `tests/test_scoring.py`.
- **Evidence:** on scratch copies, all 17 tests still pass when:
  - mut1 deletes the stop/fault/timeout endpoint branch from `scored_interval` (lines 163–165). The TIMEOUT test ties at `cap_at == t_end`, and no test scores a COMPLETE attempt that ended by stop or fault.
  - mut2 changes the initial/after boundary `first < prompt_start` to `<=`.
- **Also untested:** inverted intervals (F01), no-speech timeouts (F02), controller flags and gaps (F03), outcome/terminal mismatch (F04) and crash-on-malformed input (F05).
- **What the tests do catch:** the hand-calculated means, differences, t interval (t₀.₉₇₅,₁ = 12.7062) and kappa are correct. Reverts that count missing as zero, or that replace the onset by a later completion mark, are caught.
- **Fix:** add the cases above. For the endpoint test, use a COMPLETE outcome on a terminal FAULT at 140 with onset 150 and evidence at 145, and add an exact-boundary test at `prompt_start`.

### M5-001-R45-F10 — Minor — most `RULES` are labels, not settings, and one value is misread
- **Location:** `scoring.py` lines 46–67 and 265–266.
- **Evidence:**
  - Only `min_trials_per_condition` and `deviations` are read by code. `scored_interval`, `initial_segment_end`, `after_response` and `analysed_attempt` are hard-coded, yet editing their text changes `rules_digest`. The docstring says "Changing one changes the export's rules digest": true, but an export can then claim a rule that was not applied.
  - Any `deviations` value other than `"include"` silently means exclude-all, e.g. a narrower "exclude post_completion_prompt only".
  - Several statuses cite "goal.md section 7"; the scored interval is in §6.
- **Fix:**
  - Mark the hard-coded rules as such, or make them operative.
  - Validate `deviations` against `{"include", "exclude"}`.
  - Correct the citations.
- **Verification:** a test that an unknown deviations value raises.

## Checks that passed
- **`file_to_clock`:** matches how capture frames are recorded. `upload.files[i].start_frame` is a worklet `currentFrame` on the AudioContext. In the real record P01-T01/t2, 11670272 / 48000 = 243.1307, against a ledger start of 243.1333. Segment files after a gap carry their own `start_frame` (`session_store.py` 261–266), so the per-file conversion is correct.
- **Scored interval:** early speech before `recall_zero` is excluded. A late completion mark (`COMPLETION_CANDIDATE`) is never an endpoint. A COMPLETE without an onset is refused.
- **Agreement:** the kappa formula and the undefined case (`pe == 1`) are correct.
- **Statistics:** `mean_ci` uses the sample SD and t(0.5+level/2, n−1). Several scored attempts are flagged, not averaged.
- **Export safety:** the export refuses repository paths. `exist_ok=False` prevents overwriting. Only CSV/JSON is written; no audio. The real-data export ran without writing into the data root.

## Open research decisions / evidence gaps
- **Initial-segment boundary:** set as the encouragement's audible start, which conflates the initial cutoff with the actual audible response that `goal.md` §8 keeps separate. It is marked proposal; it gates the collection freeze (§14), not this development checkpoint.
- **Mixed time bases:** evidence times mapped by `file_to_clock` are capture-frame times, which lag the sound by the unreported input latency (`time_basis.speech_events`). `recall_zero` and the prompt audible start are output-side estimates. Boundary classification is off by that latency, probably tens of ms and below annotation precision. The basis should be documented; it affects the timing-evidence gate (§7, M6).
- **Rules still to decide:** the inclusion of no-speech timeouts (F02), of replacement attempts (F07) and of controller-flagged deviations (F03) needs explicit research rules before collection.
- **Not exercised:** secondary outcomes (initial-segment and after-response counts) are exported only per attempt, with no participant-level means. Neither ratings nor task duration are in the export. Whether M5 must aggregate them is not stated in the packet.
- **NOT_RUN:** full Python/JS suites (342/167). Real sheets: none exist in the data root, so the real-data export ran with all trials unadjudicated.

## Verdict
**NOT_READY** (NEEDS_FIXES) for the M5-001 scope.

Three Majors (F01–F03) affect the correctness of the analysed values or the goal's "missing is not zero / deviations retained in exports" contract:
- entry errors silently become scored zeros;
- no-speech timeouts become undeclared zeros;
- controller deviation flags and recording gaps are dropped from the export and the deviation rule.

The core arithmetic (means, paired differences, t interval, kappa), the interval rule's main cases and the export's write safety are correct. This verdict covers only the three snapshot files at the hashes above. It is not participant-use approval, and it does not cover earlier checkpoints or later edits.
