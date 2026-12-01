# Goldfish review — M1-fixes-003 / focused (implementation + fix verification) / R08 / round 1

## Provenance and scope

- **Fresh context: yes.** A fresh subagent session with no development-chat history. I read `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `AGENTS.md`, the packet, `resolution.md`, R07's round-3 report and `goal.md` §§5–7, 9, 12. As a fix-verification reviewer I was allowed R07's findings; I saw no other reviewer's verdict for this checkpoint. The only file I wrote inside `09_nemotron` is this report.
- **Snapshot: unchanged.**
  - I checked all **32** SHA-256 digests in the packet (18 targets and 14 evidence JSON files) against the working tree before any other work and again after all experiments, just before writing this report. **32/32 matched both times.**
  - HEAD is `dfd4b5c`. `git status --porcelain` at start and end was the packet's 11 lines plus the 4 post-assembly edits the packet names (`DEVELOPMENT_STATUS.md`, `reviews/INDEX.md`, `reviews/M1-avatar-002/resolution.md`, `reviews/M1-fixes-003/`). No `__pycache__` in the project is newer than my start.
- **Stage and lenses:** focused route, fix verification of R07-F01..F04, plus implementation review of CAP-1..3 and ACO-1 and an evidence-honesty check of `validation/hardware_2026-11-22.md`, D5/D10 and `validation/avatar_clock.md`. The lenses were timing/state, fault honesty (`goal.md` §6), acoustic onset evidence (§7), the avatar adapter (§7), and whether each test fails on revert.
- **Readiness questions:** the packet's Q1–Q5. Each is answered below.
- **Files inspected:**
  - all of `OutputPlayer` and `run_commit_probe` in `audio_io.py`, plus `FakeStream` and `FakeBackend`;
  - `CaptureTimeline` and `StreamTimebase` in `timing.py`;
  - the whole of `tools/check_audio.py` from line 400 to the end, and its header and `verdict()`;
  - `preflight.py` (diff);
  - the full `src/clock-adapter.js`;
  - the new tests in `tests/test_audio_io.py`, `tests/test_preflight.py`, `tests/test_check_audio.py` and `tests/test_clock_adapter.mjs`;
  - the diffs of `decisions.md`, `validation/avatar_clock.md` and `README.md`;
  - `validation/hardware_2026-11-22.md`;
  - all 14 JSON reports, parsed by script.

  No referenced source was unavailable.
- **Executed in place, from `09_nemotron`, permitted commands only,** with `PYTHONPYCACHEPREFIX` pointing into my scratch directory:

  | Command | Result |
  |---|---|
  | `python -m unittest discover -s tests -p "test_*.py"` | **213 OK** |
  | `node --test tests/test_clock_adapter.mjs` | **34 pass, 0 fail** |
  | `python tools/check_audio.py` | **8 PASS, 3 NOT_RUN, `INCOMPLETE`, exit 0** |
  | `python tools/verify_snapshot.py --baseline` | **23/23, PASS, exit 0** |
  | `git status --porcelain`, `git diff dfd4b5c -- 09_nemotron` | as above |

  The packet's results reproduce exactly.
- **Scratch experiments.** The scratch directory is `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r08`.
  - I copied the tree, excluding `model/`, `vendor/`, `.preparation/` and `__pycache__`, to `...\r08\tree`. All 32 digests matched in the copy, and the full suite passes there (213 OK, 34 JS pass).
  - Each revert ran in its own copy under `...\r08\exp\<name>`, using `revert.py`. Each one runs the whole Python suite and the JS suite.
  - The probes are `probe_aco.py`, `probe_aco2.py`, `probe_stuck.py` and `probe_latch.py`. They use only `FakeBackend` and `ManualClock`, and import the scratch copy.
- **NOT_RUN by me, deliberately:**
  - `preflight.py`;
  - `make_position_trace.py`;
  - `check_audio.py` with any device flag.

  I opened no audio device or microphone, and installed and downloaded nothing.

## My understanding

The Python controller owns output through a session-long stream and publishes `PlaybackPosition` snapshots that the browser adapter turns into `playTrack`'s `getTime`.

**R07 follow-ups.** A loaded clip that gets no output callback for longer than `stall_bound_s` is published as not-playing with `ended_reason: "output_stall_fault"`, and one fatal `output_stalled` fault is recorded. This round:
- latches that state for the generation until `play()`, a commit or `stop()`;
- names M3's `on_fault` handler as the party that must call `stop()`;
- pins the bound and the cross-language reason string with tests;
- makes the adapter treat a newer playing generation as `superseded` when a named, armed generation has not yet been seen.

**`check_audio.py`.** The microphone check now passes only when its timeline proves continuity. It reports a new INCONCLUSIVE status when the timing basis cannot see a loss, and INCONCLUSIVE keeps the report verdict at INCOMPLETE. `--seconds` is honoured, and drift is withheld unless the device clock is the basis and the capture lasts at least 10 s.

**ACO-1.** It plays clicks through the real deadline-gated probe while recording. It finds each click on the recorder's own sample↔controller-time map and reports the onset after the deadline, and its residual against the device-latency estimate. The first hardware results are recorded honestly, as microphone-path measurements that cannot separate output from input.

## Per-finding verification (R07-F01..F04)

| R07 ID | Mechanism present and correct? | Fails on revert? (my scratch runs) | Status |
|---|---|---|---|
| F01(1) reason string | **Yes.** The JS test reads `^OUTPUT_STALL_FAULT = "…"` out of `audio_io.py`, checks `endedReasonToStop` gives `STOP_FAULT`, and drives a stop with it. | `"output_stalled"`: Python 213 OK, **JS 1 fail** | **VERIFIED FIXED** |
| F01(2) bound pinned | **Yes.** It is 50 ms at 22 ms latency, 360 ms at 180 ms and 50 ms at 0 ms. It is checked to be below `DEFAULT_STALE_AFTER_MS`, which is read from the JS source. | `return 1.0`: **4 failures** | **VERIFIED FIXED** |
| F01(3) tail branch | **Yes.** It is kept, and the test reaches it with a per-block offset of 300 ms against a reported 0 ms. | `in_tail = False`: **1 failure** | **VERIFIED FIXED** |
| F02 latch | **Yes.** `_output_stall` returns non-None while `_stall_reported == generation`, and only `play()`, a commit or `stop()` bumps the generation. D10 and the docstring name `on_fault`, then `stop()`, and say not to call `close()` under the lock. | Latch removed: **1 failure** | **VERIFIED FIXED** (see F05 for an interaction) |
| F03 supersede | **Yes.** In the playing branch, `newer = generation !== null ? g > generation : armedGeneration !== null && g > armedGeneration`. The test also checks that N itself is accepted and that a plain `arm()` drops the name. | Old condition: **JS 1 fail** | **VERIFIED FIXED** |
| F04(a)(b)(c) wording | **Yes.** The "durable" comment now points at C18. `avatar_clock.md`, D5 and the docstring give the per-host-API bound. The docstring's reason is now how long the mouth is parked. The preflight emits a non-blocking `output_stall_bound` WARN at 250 ms or more, and a test ties its mirrored 250 to the JS source. | Preflight never warns: **1 failure** | **VERIFIED FIXED** |

All 15 reverts in `resolution.md` reproduce as failures in my runs, with the same counts:

- CAP-1: 2.
- CAP-2 length: 2. CAP-2 CLI: 1 error.
- CAP-3: 1, for the length condition alone. Removing both conditions gives 2.
- verdict: 1.
- ACO-1 measured := estimate: 3. Fade-in: 2. No sustain test: 1. Suspects kept: 1.

## Answers to the packet's questions

**Q1. Are R07-F01..F04 fixed, and do the tests fail on revert?** Yes, for all four (see the table above).

**Q2. Does the stall latch create a new problem?**

- **A clip published as stalled when it is not?** None found.
  - The latch is set only where the R07-reviewed detection already fires. Generations are monotonic, so a latch can never apply to a later clip.
  - Probe L3: after a latched stall, `run_commit_probe` commits, the commit bumps the generation, and the next snapshot is `playing`, generation 2, with no new fault.
- **A latch that survives a new clip?**
  - No new `play()` or commit can inherit it: L2 shows the next commit publishes generation 2 `playing`.
  - It does survive `begin_attempt()`, `arm()` before the commit, and `close()`/`open()` (L2 and L4), until something bumps the generation. That is the documented contract: M3 must call `stop()`.
- **Effect on `run_commit_probe`, the probe loop and `audible_end`.**
  - The probe loop never calls `position()`, so the latch cannot run inside it (L3).
  - Without `stop()`, `audible_end` still returns the resumed clip's end after a latched stall (L2: 300.32). With D10's `stop()` it is cleared (L5).
  - **One interaction worth recording (F05).** With the handler D10 prescribes, `stop()` runs inside the very `position()` call that detects the stall. So the stall reason is published for exactly one snapshot, already at the post-stop generation. After that, the published reason is whatever string M3 passed to `stop()`.

**Q3. Is CAP-1..3 fixed, and is INCONCLUSIVE handled consistently?**

- **CAP-1..3: yes.** The `_capture_verdict`, `--seconds` and drift-gating mechanisms are as described, and their reverts fail.
- **`verdict()`:** INCONCLUSIVE gives INCOMPLETE, FAIL wins over it, and the exit code is 1 only on FAIL. That is consistent with NOT_RUN.
- **Printed output:** the status column, the summary counts and the verdict all carry INCONCLUSIVE.
- **Gaps:**
  - The capture check is consistent, but `meets_candidate_onset_target_acoustic` is not gated by the distribution's INCONCLUSIVE (F02).
  - Several mechanisms are untested: the drift basis branch, and the rule that a non-continuous capture makes the distribution INCONCLUSIVE (F06).

**Q4. Is ACO-1 sound as a measurement?**

- **Sample↔time mapping.**
  - The onset uses `CaptureTimeline.sample_to_time`. That is the same mapping the recorder uses everywhere, so the measurement inherits the input timestamps' error. The tool, the docstring and the record all say so.
  - The windows use `time_to_sample`. It extrapolates at the nominal rate from each segment's start, while `sample_to_time` interpolates between 1 s marks in the last segment. The difference is bounded by device drift times segment age: a few ms at 100s of ppm over 20 s. It only moves the windows, not the onset, so I do not raise it.
  - The "inside a gap" flag from `time_to_sample` is discarded.
- **Noise window:** 70 ms to 5 ms before the deadline. I traced it against the gap between trials (about 0.52 s) and the measured path delays (112 ms and 274 ms). The previous click has decayed about 140 ms or more before the window opens. That is adequate.
- **Search window:** from the deadline to `d + max(0.6 s, 3 × estimate)`. It clears the next trial's click by only about 30 ms on WASAPI. Its start is what makes F03 possible.
- **Sustain test:** sound against short taps, and revert-checked. In runs 13–14 every threshold was exactly the 300 int16 floor, so the "8× noise" branch never applied on real hardware.
- **Suspect rule:** it is symmetric, so a genuinely *late* onset is removed from p95 and max as a "suspect" (F02).
- **Does it overstate what it measures?** The wording of the method is honest. **But it can report PASS on evidence that does not support it:**
  - a run truncated by a stuck probe, or with timed-out probes (F01, Major);
  - a target PASS computed after late onsets were excluded (F02);
  - physically impossible detections clamped at the window start (F03).

  None of these affects the recorded runs. Every trial committed, there were no suspects in runs 13–14, and no detection lies near the window start: the minimum measured onset is 104.4 ms on WASAPI and 246.7 ms on MME.

**Q5. Do the hardware record and D5/D10 claim more than the JSON supports?**

- **Every table figure matches the JSON**, except "2–3.5 ms" in the §3 table (F04d). I recomputed:
  - the medians, p95s and maxima;
  - the residual ranges and medians;
  - suspect counts of 0;
  - 20 of 20 found;
  - the estimated p95s of 199, 30, 191 and 31 ms;
  - callback maxima of 89, 24, 30 and 15 ms;
  - 2 and 42 gaps, 215 and 4,582 frames lost, +8,094 ppm and 10,456 ppm;
  - 120 commitments with 0 early;
  - the run 10 and 11 outliers: −57 ms, and 38.5 ms after the deadline.
- **Four interpretive statements go further than the data (F04):**
  - the "prompt heard 112 ms after deadline" figure includes the click's 10 ms of leading silence;
  - the 162-vs-158 ms agreement is partly coincidence, because 21.8 ms of the 162 is a commit-delay difference;
  - the "about 21 ms input-side share" is not separable;
  - the "0.8% fast" sentence's arithmetic is wrong.

## Findings

### M1-fixes-003-R08-F01 — Major — the acoustic check reports PASS for a run truncated by a stuck probe, or thinned by timed-out probes

- **Location:** `tools/check_audio.py`.
  - `acoustic_onset_check`, lines 764–778: the loop `break`s on `not probe.player_reusable`.
  - Lines 805–815: `committed` excludes rows with no commit, and `detect_status` compares found against committed only.
- **Requirement:**
  - `goal.md` §6: an unexpected playback failure must be flagged.
  - `EGM_WORKFLOW.md` §6: missing evidence is not PASS.
  - The principle CAP-1 was fixed for: PASS only when the evidence supports it.
  - The sibling `commit_distribution` (lines 470–502) turns `PROBE_STUCK` and any shortfall in commitments into FAIL.
- **Evidence:** `probe_stuck.py`, on `FakeBackend`, with `run_commit_probe` wrapped:
  - **STUCK on trial 3 of 10.** The loop stops after 3 trials. The output is `PASS acoustic_onset_detection: click found in 3 of 3 committed trials`, `PASS acoustic_onset_distribution n=3`, and `PASS meets_candidate_onset_target_acoustic`. **All three acoustic checks are PASS.** The requested count (10) appears nowhere in the printed output. Only the per-trial JSON row carries `"outcome": "stuck"`.
  - **Two of 6 probes timed out.** The output is `click found in 4 of 4 committed trials`, then PASS, PASS, PASS.

  A stuck probe is a clip that never finished, for example an output stall mid-click. That is exactly the kind of fault this tool exists to surface. The hardware runs are unaffected: every row's outcome is `committed`.
- **Proposed fix:**
  - Make `acoustic_onset_detection` FAIL if any probe is `stuck`, if any timed out, or if `len(rows) < trials`. Name the outcome counts and the requested `trials` in the detail.
  - Alternatively, mirror `commit_distribution`'s early-return FAIL.
- **Verification:** two tests that patch `run_commit_probe` as in my probe, one for stuck and one for timeout, and assert FAIL. Each must fail against the current file.
- **Scope blocked:**
  - using ACO-1 PASS rows as evidence for HW-3 device selection or the §7/M6 onset gate;
  - ACO-1's readiness in this checkpoint.

  It does not block the R07 or CAP items, or the recorded runs.

### M1-fixes-003-R08-F02 — Minor — `meets_candidate_onset_target_acoustic` is not gated by the distribution status, and the suspect rule removes genuinely late onsets from p95 and max

- **Location:** `tools/check_audio.py`.
  - Lines 826–838: the suspects are dropped, then `p95` and `max` are computed over `kept`.
  - Lines 855–859: the target status is `PASS if p95 <= target_ms else FAIL` and ignores `dist_status`.
- **Requirement:**
  - `goal.md` §7: "Report all observations and maxima, not only averages". The target is a p95 bound.
  - Q4: can it report a PASS that is wrong?
- **Evidence:**
  - **Late onset.** `probe_aco.py` case B, with one click genuinely 60 ms late out of 6:
    - the late click is marked a suspect and excluded;
    - the distribution is INCONCLUSIVE, with "p95 44.0 ms, max 44.0 ms", so the 104 ms observation is absent from the max;
    - **the target check is PASS.**

    The suspect rule is symmetric. It was introduced for *early* room transients, but it equally removes a real late onset, for example an HDMI resync, and p95 exists to catch exactly that.
  - **Non-continuous capture.** Case F: the capture is not continuous and the distribution is INCONCLUSIVE, but the target is PASS.
  - **Real runs.** MME runs 11 and 14 report a **FAIL** against the target from a distribution the tool itself calls INCONCLUSIVE.

  The report verdict stays INCOMPLETE or FAIL, so no report-level PASS results. The JSON per-trial rows keep the excluded trials.
- **Proposed fix:**
  - Make the target status INCONCLUSIVE unless `dist_status == PASS`.
  - Report the max over *all* detections, and list the suspects with their values in the detail. Alternatively, treat only *early* outliers, or physically impossible ones (F03), as suspects.
- **Verification:**
  - Case B and case F as tests: the target is not PASS, and the max includes the late trial.
  - Revert the gate, and the tests fail.
- **Scope blocked:** none beyond F01's. Fold it into the same fix.

### M1-fixes-003-R08-F03 — Minor — detections that are physically impossible, or clamped at the search-window start, yield a PASS distribution

- **Location:** `tools/check_audio.py:796-803`. The search starts exactly at the deadline. Nothing compares a detection with `committed_at`, or flags a detection at index `search[0]`.
- **Requirement:**
  - Q4: could it report a PASS distribution that is wrong?
  - `goal.md` §7: never label something a measured onset that is not one.
  - The hardware record itself calls a 39 ms onset on a 180 ms path "physically impossible".
- **Evidence:** `probe_aco2.py` makes the input timestamps early relative to the true sound, while the physics uses the true epoch. The true onset is 44 ms after the deadline.
  - **Skew −40 ms.** Measured 4.0 ms on all trials. The distribution is **PASS** and the target is **PASS**, although every "onset" precedes its own commit at d + 10 ms. The residual is a constant −36 ms, so there are no suspects.
  - **Skew −48 ms.** The click maps to 4 ms before the deadline. Detection clamps to the window start: **measured 0.0 ms, distribution PASS, target PASS.**
  - **Skew −52 ms or more.** The click enters the noise window and detection FAILs, which is at least loud.

  The input-side error on this PC is not known, and HW-2 is open: the two host APIs' inputs already disagree by about 20 ms. This matters most for the low-latency outputs HW-3 will test next. Because the search starts at d, the tool also cannot show an acoustically early prompt as early: it would read as about 0 ms.
- **Proposed fix:**
  - Treat as suspect/INCONCLUSIVE any detection earlier than `committed_at`, or earlier than `committed_at` plus the per-block offset.
  - Do the same for any detection where the first sample of the search window is already above threshold.
  - Alternatively, start the search before the deadline (for example d − 50 ms, with the noise window moved earlier) and report a negative onset as an early-trigger FAIL.
- **Verification:** the −40 ms and −48 ms skew probes as tests, expecting a result that is not PASS. My scratch reverts `X_search_from_minus_100ms` and `X_noise_after_deadline` both pass all 213 tests today, so the windows are currently unpinned.
- **Scope blocked:** none for the recorded runs. ACO-1's use for HW-3 should wait for F01–F03.

### M1-fixes-003-R08-F04 — Minor — the hardware record, D5 and `avatar_clock.md` interpret the acoustic figures beyond what the JSON supports

- **Location and evidence:**
  - **(a) The click's leading silence is in the absolute figures.**
    - `validation/hardware_2026-11-22.md:116` says "the prompt is heard about 112 ms after its deadline (p95 115 ms)". The README and the D5 table say the same.
    - `click_clip` has a 10 ms lead (`check_audio.py:663`), and the measured onset is the click body.
    - The clip-independent figure, deadline to sound minus the lead, is **101.6 ms median and 104.9 ms p95** (run 13, recomputed). The real prompt's lead belongs to the M2 asset.
    - The conclusion "above the 100 ms candidate" still holds, but by 5 ms, not 15. The lead is not mentioned anywhere in the record.
  - **(b) The 162-vs-158 ms agreement is partly a coincidence.**
    - Recomputed from the per-trial rows, the median commit delay in the acoustic runs is **28.1 ms on MME and 6.3 ms on WASAPI**. That is a 21.8 ms difference. MME's commit-only runs showed 8.9 ms, so running the input stream at the same time appears to slow MME scheduling.
    - Measured from the commit, the path is 245.4 ms against 104.9 ms. That is a **140.5 ms** difference, about 18 ms *less* than the reported-latency difference of 158 ms.
    - So "the *extra* delay is **therefore** a property of the path after the host API" (`hardware_2026-11-22.md:112-115`) and D5's "about the 158 ms its reported latency predicts" rest on a match that includes a scheduling difference.
  - **(c) The ~21 ms "input-side share".**
    - D5 says "an input-side share this setup cannot separate (about 21 ms …)", and `hardware_2026-11-22.md:126-128` says the same.
    - The residual gap is (post-commit path difference) minus (per-block-offset estimate difference): 140.5 − 161 ≈ −20.6 ms. Both the output estimators and the input timestamps change between the two runs, so the gap cannot be assigned to input. The sentence both says it cannot be separated and then gives the input side a size.
    - The related sentence in `avatar_clock.md`, "On that output the mouth would lead the sound by about that much" (64–88 ms), likewise treats the whole residual as output-side. HW-2 is exactly the open question there.
  - **(d) Clock steps.** "Device clock stepping backwards by 2–3.5 ms" covers runs 9 and 12 (`:87`). Their JSON jumps are 2.09–2.51 ms and 2.00–2.78 ms. The 3.5 ms is from acoustic run 13.
  - **(e) The "0.8% fast" sentence.** It says "if those run 0.8% fast, onsets late in a run are off by up to a few ms" (`:133-134`).
    - The 0.8% equals the gaps' lost-frame fraction: 4,582 of 574,560 frames is 0.80%. It is not a timestamp rate.
    - If it were a rate, 0.8% over a run of about 11 s would be about 88 ms, not "a few".
    - The real evidence is the 4.6 ms spread, and that spread cannot reveal a constant offset.
- **Requirement:** `AGENTS.md` and `EGM_WORKFLOW.md` §6: do not overstate evidence.
- **Proposed fix:**
  - (a) State the 10 ms lead, and give both figures: with the lead and clip-independent.
  - (b) Show the commit-delay and post-commit components, and drop "therefore".
  - (c) Say that the ~21 ms residual gap mixes output-estimator and input-timestamp differences, and remove the input attribution. In `avatar_clock.md`, say "up to" and point to HW-2.
  - (d) Change the table to 2.0–2.8 ms.
  - (e) Rewrite the sentence or remove it.
  - Consider recording the MME commit-delay change under duplex as an observation, since the experiment runs duplex.
- **Verification:** re-read against the recomputation in `...\r08` (per-trial rows of runs 13–14).
- **Scope blocked:** none. The record's main conclusions survive: the estimate is far short of the acoustic onset on this speaker, WASAPI beats MME, and the target is not met there.

### M1-fixes-003-R08-F05 — Minor — with the `on_fault` handler D10 prescribes, the latched stall is published for one snapshot only, and the reason after it is unspecified

- **Location:**
  - `audio_io.py:1572-1577` and `:1691-1697`: `_fault` runs `on_fault` inside `position()`, under the lock, and the snapshot then reads `self.generation`.
  - The D10 latch bullets in `decisions.md`.
- **Requirement:**
  - `goal.md` §6: terminal reasons stay distinct, and a fault is not recorded as something else.
  - R07-F02's intent: the stall stays visible as a fault.
- **Evidence:** probe L1, with a handler that calls `stop(…)` on `output_stalled`, as D10 says:
  - first snapshot: `playing False, generation 2, reason output_stall_fault`. That is the post-stop generation;
  - every later snapshot: `reason = <the string M3 passed to stop()>`.

  The adapter maps a reason to a fault only if it contains "fault". D10 says "must call `stop()`" but not with what reason. So a handler that calls `stop()`, `stop("output_stalled")` or `stop("stall")` publishes `requested` for every snapshot after the first. That one snapshot is not necessarily the one the transport delivers, if anything else also polls `position()`, such as logging or a second subscriber. The latch's behaviour is correct by itself; the gap is in the stated contract.
- **Proposed fix:**
  - D10 and the docstring: the handler calls `stop(OUTPUT_STALL_FAULT)`, or any reason containing "fault".
  - Optionally, a test with such a handler asserting that both the first and the following snapshots map to `STOP_FAULT`.
- **Verification:** a re-read, plus the optional test.
- **Scope blocked:** none for M1. It is an M3 controller requirement.

### M1-fixes-003-R08-F06 — Minor — three claimed mechanisms are untested, plus two cosmetic defects

- **Evidence (scratch reverts, each 213 OK and 34 JS pass):**
  - **`X_dist_ignores_capture`.** Dropping `cap_status == PASS` from `dist_status` passes every test. Yet `resolution.md` says "The distribution is INCONCLUSIVE whenever the capture itself is not continuous". My probe F shows the code does this today. Nothing guards it.
  - **`CAP3_basis_only`.** Removing the `gap_basis != "device_clock"` condition in `_drift_report` passes every test. The only callback-time test is 2 s long, so the length rule hides it.
  - **`X_noise_after_deadline` and `X_search_from_minus_100ms`.** Moving the noise window after the deadline, or starting the search 100 ms early, passes every test. The fake room is uniform noise, so the windows are never exercised.
  - **Cosmetic:**
    - `check_audio.py:712` has a collapsed line continuation (`and                 float(...)`), and the `detect_onset` docstring is broken mid-sentence (`:693-695`);
    - for the `mixed` basis, `_capture_verdict` says "this host API gave no device timestamps", which is untrue when some blocks had them.
- **Requirement:** `EGM_WORKFLOW.md` §8 (change and verification) and the packet's revert lens.
- **Proposed fix:** add three tests:
  - a non-continuous acoustic capture gives a distribution that is not PASS (probe F);
  - an 11 s callback-time capture reports no drift figure;
  - a loud transient inside the noise window, and a pre-deadline transient, are handled as designed.

  Then reflow line 712 and the docstring, and word the mixed-basis message correctly.
- **Verification:** each new test fails under the matching revert above.
- **Scope blocked:** none.

## Revert and probe experiment log (scratch copies only)

| Revert | Python | JS |
|---|---|---|
| F03: old `newer` condition | 213 OK | **1 fail** |
| F01(1): reason renamed `output_stalled` | 213 OK | **1 fail** |
| F01(2): bound 1.0 s | **4 failures** | 34 pass |
| F01(3): `in_tail = False` | **1 failure** | — |
| F02: latch removed | **1 failure** | 34 pass |
| F04: preflight never warns | **1 failure** | — |
| CAP-1: `continuous` check bypassed | **2 failures** | — |
| CAP-2: length fixed / CLI drops `seconds` | **2 failures / 1 error** | — |
| CAP-3: both conditions / length only / basis only | **2 / 1** / 213 OK → F06 | — |
| verdict ignores INCONCLUSIVE | **1 failure** | — |
| ACO: measured := estimate / fade-in click / no sustain / suspects kept | **3 / 2 / 1 / 1** | — |
| X: distribution ignores capture | 213 OK → F06 | — |
| X: distribution ignores suspects | **1 failure** | — |
| X: unverifiable basis returns PASS | **1 failure** | — |
| X: noise window after the deadline | 213 OK → F06 | — |
| X: search from d − 100 ms | 213 OK → F06 | — |
| X: sustain fraction 0.05 | **1 failure** | — |

| Probe | Result |
|---|---|
| ACO A | 4 ms simulated path: measured 44.0, residual +4.0, all PASS |
| ACO B | One click 60 ms late: suspect, distribution INCONCLUSIVE, max 44.0, **target PASS** (F02) |
| ACO F | Input block lost every 37 blocks: distribution INCONCLUSIVE, target PASS (F02); onsets still exact |
| ACO skew +20/+40/+60 ms | Measured moves by exactly the skew; the tool trusts the input timestamps, as documented |
| ACO skew −40 / −48 ms | Measured 4.0 / **0.0 ms** (clamped), **all PASS** (F03) |
| ACO skew −52 ms or more | Noise window contaminated: detection FAIL |
| Stuck at trial 3 of 10 | **All PASS, n=3** (F01) |
| 2 of 6 probes timed out | **All PASS, n=4** (F01) |
| L1: handler calls `stop()` | Stall reason for one snapshot at generation 2, then the handler's reason (F05) |
| L2: pending stall, resume, finish, `begin_attempt`, `arm`, commit | Latched until the commit; then generation 2 playing; one fault; `audible_end` still set before any stop |
| L3: probe after a latched stall | Committed; latch cleared; generation 2 playing |
| L4: `close()`/`open()` | Latch persists until a new generation (documented) |
| L5: `stop()` in the tail during a latch | Cleared; `audible_end` None |

## Open research decisions / evidence gaps

These are separate from the code defects above.

- **HW-1..HW-4 stand as recorded:**
  - WASAPI input continuity;
  - the output/input split, which F04(c) depends on;
  - the choice of output device;
  - long-session stall false positives.

  In particular, the acoustic onset's absolute value carries an unknown input-timestamp error. Only an electrical reference closes that.
- **Duplex scheduling on MME.** The acoustic runs show a commit delay of about 28 ms on MME with the input open, against 8.9 ms output-only. The experiment always runs duplex, so commit-only runs may understate the real commit delay on some host APIs. WASAPI showed no such shift: 6.3 against 7.2 ms. This is relevant to the M6 timing bounds.
- **The 100 ms target remains a proposal** (`goal.md` §14). No research approval exists, and none is created here.
- **Still deferred, unchanged:** C12, C16 and C18 (M3).
- **NOT_RUN, confirmed accurate in the packet:**
  - the stall bound under real jitter;
  - the bench page;
  - visual synchronisation;
  - the real transport.

## Verdict

**NEEDS_FIXES** for `M1-fixes-003` as a whole, because of one Major (F01) in ACO-1's scope.

| Scope | Verdict |
|---|---|
| R07-F01..F04 (`M1-avatar-002` Minors) | **PASS_FOR_SCOPE.** Fixed by the stated mechanisms; every guarding test fails on revert; the latch introduces no false stall and does not touch the probe loop. F05 is an M3 contract note. |
| CAP-1..3, and INCONCLUSIVE in the capture check and `verdict()` | **PASS_FOR_SCOPE.** Test gaps noted in F06. |
| ACO-1 measurement tool | **NEEDS_FIXES.** F01 (Major); F02 and F03 (Minor) should be fixed with it. |
| Hardware evidence record, D5/D10 additions | Figures accurate; **wording fixes needed (F04, Minor).** No recorded figure is invalidated by F01–F03. |

The Major is a narrow, cheap fix. A re-review should cover the F01–F03 changes in `check_audio.py`, their tests, and the F04 rewording.

This verdict covers synthetic, `FakeBackend` and Node behaviour, and the JSON evidence files, on the hashed snapshot. It does **not** cover:

- any real-device behaviour I did not run;
- the accuracy of real input timestamps;
- the stall bound under real load;
- visual or acoustic synchronisation of the avatar;
- the M3 controller;
- any research-owned decision.

No participant-use approval and no universal safety guarantee follows from this review.
