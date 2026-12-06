# Goldfish review — M5-001 / fix-verification / R46 / round 2

## Provenance and scope
- **Fresh context:** yes. I was spawned as a separate subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `packet-round-2.md`, the round-1 packet, R45's report and `resolution.md`. Local dependencies read for interactions:
  - `session_store.py` `finalize_attempt` / `check_continuity`;
  - `src/experiment/trial.js` (flags, faults, terminal);
  - `experiment/ipad.js` (finalise and reload recovery);
  - `tools/experiment_server.py` `finalize`;
  - `goal.md` §6 and §14 lines.
- **Snapshot:** SHA-256 checked against the resolution before and after the review. All three were unchanged:
  - `scoring.py` `e0601d58…b48641a80`
  - `tools/export_results.py` `ec8cbb1b…ba025d13ec`
  - `tests/test_scoring.py` `79d03b2d…28749a6fd`

  The files are untracked, so the hash manifest is the snapshot identity. I edited no repository file other than this report.
- **Stage/lenses:** fix-verification of R45-F01, F02 and F03 (Major), including regressions: legitimate attempts refused by the span check, flags that should not be deviations, and the defaults. Brief check of F04–F10. `analyse_reference.py` is out of scope.
- **Executed.** All scratch is under `…\scratchpad\r46`, with TMP/TEMP pointed there:
  - `python -B -m unittest tests.test_scoring`: 26/26 OK.
  - R45's `probe.py`, rerun unchanged as `r46\probe\r45_probe.py`. Case 1 (onset 45) is now refused. Case 1b still gives `scored True, full 0`, because R45's helper calls `score_attempt` without `upload` (see F05). Cases 3, 4 and 7 are fixed. Case 5 errors on the new 4-tuple return of `load_attempts`; this is an interface change, not a defect.
  - My probes `r46\probe\probe46.py`, `probe46b.py` and `probe46c.py`, on synthetic fixtures built with the test helpers and real-record timing. Results are quoted below.
  - 13 mutants on scratch copies (`r46\mut.py`, `r46\mut\*`). The repository files were never edited.
  - `tools/export_results.py --data-root C:\Users\suraj\tanuki-data --out r46\real_export`: succeeded. A SHA-256 of every file under the data root, taken before and after, is identical. The summary shows `data_root_name: tanuki-data`, 0 study / 5 other, 18 inputs, and no account name in the text.
  - NOT_RUN: the full Python (357) and JavaScript (167) suites. No microphone, browser or services were used, and no process I started is still running.

## My understanding
People score each attempt. An adjudicated sheet gives per-unit credit with evidence times on the attempt's AudioContext clock, plus a completion onset, an outcome and deviations. `scoring.py` validates the sheets and counts credited units whose evidence lies in the scored interval: from `recall_zero` to the earliest of the annotated onset, the cap, or the stop/fault time.

The round-1 fixes add three behaviours:
- Times outside the recording, inverted intervals and outcome/terminal mismatches become `NEEDS_REVIEW`, never a scored 0.
- A no-speech timeout gets its own status under a proposal setting, excluded by default.
- Controller flags and capture discontinuity are exported and merged into the deviations, so the predeclared deviation setting applies to them.

Participant means and paired differences use only analysed trials. Missing is never zero.

## Fix verification (F01–F03)

| Finding | Closed? | Evidence | Revert caught? |
|---|---|---|---|
| R45-F01 | **Yes for R45's cases and the common case; a narrow residual remains (F01 below).** | With an upload: onset 45 gives `NEEDS_REVIEW` "1 time(s) outside the recording". Evidence 11–14 gives `NEEDS_REVIEW`. An inverted interval inside the recording gives "empty or inverted". On DEV-04-like timing, B2/B4 are refused. | M1 (span check off), M2 (inverted check off) and M11 (problem without review): all killed. |
| R45-F02 | **Yes.** | A no-speech TIMEOUT gives `TIMEOUT_NO_SPEECH`, blank units and the mean unchanged. Under `zero` it is analysed. `no_speech` is exported. | M3 killed. M7 (`no_speech` column dropped from export) **survives**. |
| R45-F03 | **Yes.** | Flags and `recording_not_continuous` are merged into deviations. With `exclude` the trial becomes `EXCLUDED_DEVIATION`. `flags`, `faults`, `completion_mark_at`, `recording_continuous` and `gaps` are in `attempts.csv`. The real export shows DEV-01/t1 `speech_overlaps_prompt` and the P01-T01 practice `early_speech`. | M4, M5 and M6 killed. M12 (faults blank) and M13 (`completion_mark_at` blank) **survive**. |

**Span-check regressions on legitimate attempts:**
- Segment files after a gap: evidence in both segments is accepted (C1). A file position in segment 2 converted with `file_to_clock` is accepted (C3). A time inside the gap is refused (C2), which is correct.
- Rounding at the edges: the tolerance is 1e-6 s. A time rounded 0.002 s before the first sample (D1), or 0.01 s past the last (D2), is refused as `NEEDS_REVIEW`. On the real records, the recording starts about 10.1 s before `recall_zero` and ends about 0.5 s after the terminal time, so evidence at those edges is implausible, and the failure is in the safe direction (review, not a wrong value). This is not a finding, but a scorer-facing note ("enter times with at least ms precision") would avoid confusion.

**Defaults:** `deviations: include`, `no_speech_timeout: exclude`, `replacements: analyse`, `min_trials: 1`. All are validated, and the digest changes only with applied values.

## Findings

### M5-001-R46-F01 — Minor — the recording-span guard misses unconverted file positions when the recording's clock start is small
- **Location:** `scoring.py` `score_attempt` lines 261–269.
- **Requirement:** R45-F01 / `goal.md` §13: an entry error must not become a scored value.
- **Evidence:** the guard only fires when some entered time falls before the recording's clock start `s`. A file position `p` is inside the recording whenever `p ≥ s`. On real records, `s` is 16.1 s (DEV-04/t1, no practice) and 72.6 s (DEV-02/t1, first dialogue trial after practice).
  - Probe B5 (DEV-04 timing): true units at 40/55/70/85 and onset 90, prompt at 50. Entered as file positions (23.9…68.9, onset 73.9), the result is **SCORED 3** instead of 4, with initial/after 1/2 instead of 1/3. The only trace is one per-unit "not counted" problem.
  - Probe B6 (DEV-02 timing, slow starter): file positions are accepted with no problem at all. The interval ends at 157.39 instead of 230, and any prompt split would be silently wrong.
- **Failure scenario:** on the first dialogue trial of a session, a scorer forgets `file_to_clock`. The trial is SCORED with a shifted interval. A unit spoken early can drop out, and the secondary initial/after counts are misassigned.
- **Fix, one of:**
  - for a `COMPLETION_CANDIDATE` terminal, require the onset to lie within a bounded lag before `completion_mark_at` (it was 18 s and 75 s off in B5/B6), else review;
  - have sheets declare `time_basis` (or enter `file` plus position and convert in code), so a forgotten conversion is an explicit error.
- **Verification:** B5/B6 as tests asserting `NEEDS_REVIEW`.

### M5-001-R46-F02 — Minor — every controller flag is fixed as a deviation, including early speech, which `goal.md` treats as its own policy
- **Location:** `scoring.py` `FIXED_RULES["controller_flags"]`, line 230.
- **Requirement:**
  - `goal.md` §6, line 196: early speech is "retained and flagged … Predeclare its handling". It is already removed from the scored interval.
  - §14, line 352: early-speech and overlap policies are separate research decisions.
  - R45-F10: research-owned choices are settings, not fixed code.
- **Evidence:** probe E, under `deviations: exclude`. Each of `early_speech`, `speech_in_progress_at_recall_zero`, `deadline_already_past` and `speech_overlaps_prompt` alone turns a COMPLETE-4 trial into `EXCLUDED_DEVIATION` and leaves the condition mean `None`. Early speech is common in the real data: the P01-T01 practice has six `early_speech` flags, and DEV-02/t2 has one.
- **Failure scenario:** the team predeclares "exclude deviations", meaning late suppression failures and prompt overlap (§6, line 175). Every trial where the participant began talking during the instruction is then dropped too. The data loss is participant-dependent, and changing it needs a code edit.
- **Fix:**
  - Classify flags. `speech_overlaps_prompt`, `deadline_already_past` and recording discontinuity are deviations. `early_speech` and `speech_in_progress_at_recall_zero` are informational, since the interval rule already handles them.
  - Alternatively, make the set of flags counted as deviations a `RULES` proposal setting.
- **Verification:** a test that an early-speech-only trial stays SCORED under `exclude`.
- **Scope:** default `include` is unaffected. This gates the collection freeze (§14).

### M5-001-R46-F03 — Minor — a no-speech TIMEOUT with credited units is excluded silently
- **Location:** `scoring.py` `_trial_status` line 349 and `score_attempt` line 273.
- **Requirement:** `goal.md` §6: a browser event alone does not decide the outcome; human adjudication is separate. "Low-volume speech" is a named test case (line 214).
- **Evidence:** probe F1: `no_speech: true`, adjudicated TIMEOUT, three credited units at 151–153 s. The attempt computes `full 3`, but the trial status is `TIMEOUT_NO_SPEECH` with blank units. The only problem is the generic "timeout with no speech" note. Nothing reports that the detector and the adjudicator disagree.
- **Failure scenario:** a quiet participant's recall is missed by the detector. Scorers hear and credit it, but the trial disappears from the analysis under the default, and the export does not show why it conflicts.
- **Fix:** when `no_speech` and any unit is credited, add a distinct problem, or mark `NEEDS_REVIEW`. State in the rule text whether the controller flag or the annotation decides.
- **Verification:** the F1 probe as a test.

### M5-001-R46-F04 — Minor — an attempt recovered after a page reload is orphaned, so the replacement after it is not marked
- **Location:** `scoring.py` `load_attempts` lines 448–456. `trial_id` and `attempt_id` are taken only from the record. `_trial_status` line 346 requires `terminal`.
- **Interaction:** `experiment/ipad.js` line 541 finalises a recovered attempt with `record: {recovered_after_reload: true, chunks_held}`. That record has no `trial_id`, `attempt_id` or `terminal`.
- **Requirement:** R45-F07 / `goal.md` §6: "Restarts/replacements require a recorded protocol decision because repeating a story changes exposure". Page reload is a required case (line 330).
- **Evidence:** probe `probe46c.py`. Recovered a001 plus a re-run a002 COMPLETE-5 gives attempts `[(None, None, None), ('d1', 'a002', …)]`. Under both `analyse` and `exclude`, the result is `SCORED 5, attempts 1, replacement False`. The orphan row has blank IDs in `attempts.csv`.
- **Failure scenario:** the iPad reloads mid-story, and the researcher re-runs the trial. Under a predeclared `replacements: exclude`, the twice-heard story is still analysed.
- **Fix:**
  - Take session, trial and attempt IDs from the directory path (and report a problem when the record disagrees).
  - Count any other attempt directory of the trial as earlier exposure, whatever its `terminal`.
- **Verification:** the probe as a test.

### M5-001-R46-F05 — Minor — the recording check is skipped silently without an upload, and an incomplete upload is ignored
- **Location:** `scoring.py` `score_attempt`: `upload=None` default and line 264. `upload_complete` and `upload.problems` are never read or exported.
- **Evidence:**
  - Probe A3: the same file-position sheet without `upload` gives `SCORED 0` with no hint that the check did not run. R45's own unchanged probe hits exactly this.
  - Probe J1: a TIMEOUT whose tail chunks are missing gives `SCORED 3`, no deviation and no problem. In that probe, `upload_complete: false`, the problems include "end frame differs from the iPad's", `recording_continuous: true`, and audio after 250 s was lost.
- **Failure scenario:** a lost tail (a refused last chunk) is scored as if the recording were whole. The audio absence reaches neither the deviation rule nor `attempts.csv`, contrary to §10 "a gap is never silence".
- **Fix:**
  - Add a problem, or review, when `upload` is absent.
  - Export `upload_complete` and the upload problems, and treat `upload_complete: false` like `recording_not_continuous`.
- **Verification:** A3 and J1 as tests.

### M5-001-R46-F06 — Minor — regression tests miss the gap-segment span and three export columns
- **Location:** `tests/test_scoring.py`. The F03 fixture has `gaps` but only one file. `test_f02` checks the attribute, not the column.
- **Evidence:** surviving mutants:
  - M8: spans from the first file only. This would make every legitimate attempt whose evidence lies in a post-gap segment `NEEDS_REVIEW`, the regression the packet asks about.
  - M9: one hull span that accepts times inside gaps.
  - M7, M12, M13: `no_speech`, `faults` and `completion_mark_at` blanked in `attempts.csv`.
- **Fix:** a two-segment fixture asserting C1 (accepted) and C2 (refused), plus assertions on the three columns.
- **Verification:** rerun the mutants.

### M5-001-R46-F07 — Minor — `planned_trials.csv` does not say which deviation excluded a trial
- **Location:** `scoring.py` lines 378 and 386. `deviations` is filled only when `a` is not None, but `_trial_status` returns `None` for `EXCLUDED_DEVIATION`.
- **Evidence:** probe I. The row reads `status EXCLUDED_DEVIATION … deviations ''`. The reason sits only in `attempts.csv`.
- **Also:** the problem text reads "recording not continuous (0 gap(s))" for an overlap-only or multi-file record (probe G1/H1).
- **Fix:** return the chosen attempt alongside the status, and fill `deviations` for excluded rows. Word the discontinuity problem from gaps or overlaps.
- **Verification:** assert the column in the deviation test.

## Brief check of R45 Minors F04–F10
- **F04:** closed. TIMEOUT on a non-TIMEOUT terminal and COMPLETE ending at a stop or fault before the onset are both refused. A completion before a later stop is accepted. M10 killed.
- **F05:** closed. R45's mixed-type and cp932 cases now export "OK", and the folder is created after computing.
- **F06:** closed. After-response is `None` when the prompt falls outside the interval, and the boundary unit is classed "after".
- **F07:** closed for normal attempts. Reload recovery is not covered (R46-F04).
- **F08:** closed. Verified on the real data root: folder name only, input digests, kinds, and group statistics restricted to study sessions.
- **F09:** largely closed. New survivors are listed in R46-F06.
- **F10:** closed. `check_rules` raises on unknown values, the settings are only those read by code, and the citations now read §6.

## Open research decisions / evidence gaps
- The rest of R45's list stands. The research team still has to decide:
  - which controller flags are deviations (F02);
  - whether a no-speech timeout is decided by the detector or the annotation (F03);
  - the replacement rule.

  These gate the collection freeze (§14), not synthetic development.
- **NOT_RUN:** the full 357/167 suites. Real sheets: none exist in the data root, so the real export ran with every trial unadjudicated.

## Verdict
**PASS_FOR_SCOPE** for the round-2 fix verification of M5-001 at the three hashes above.

R45-F01, F02 and F03 are closed for their reported cases, and a revert of each core fix is caught by the tests. No Blocker or Major was found. The seven Minors can be fixed without re-review, under the project's cadence. F01 (residual entry-error path), F04 (reload replacement) and F05 (incomplete upload) are the most worth fixing before any real scoring.

This verdict does not cover:
- the full test suites;
- `analyse_reference.py`;
- earlier checkpoints;
- research-owned decisions;
- later edits;
- participant-use approval.
