# Goldfish review — M1-fixes-003 / fix-verification / R09 / round 2

## Provenance and scope

- **Fresh context: yes.** This was a fresh subagent session with no development-chat history. I read, in order:
  - `reviewers/GOLDFISH.md`;
  - `EGM_WORKFLOW.md`;
  - `AGENTS.md`;
  - `packet-round-2.md` and `packet-round-1.md`;
  - R08's report;
  - `resolution.md`, all of it, including "Round 1 — R08";
  - `goal.md` §§5–7, 9 and 12.

  As a fix-verification reviewer I was allowed R08's findings and the dispositions. The only file I wrote inside `09_nemotron` is this report.
- **Snapshot: unchanged.**
  - I checked all **32** SHA-256 digests (the 13 round-2 targets, the 5 unchanged targets from round 1, and the 14 evidence JSON files) before any other work and again after all experiments. **32/32 matched both times.**
  - HEAD is `dfd4b5c`. `git status --porcelain` at start and at end equals the packet's 15 lines.
  - I also hashed several non-target files at start and end, and they did not change:
    - `DEVELOPMENT_STATUS.md`;
    - `reviews/INDEX.md`;
    - everything in `reviews/M1-fixes-003/`.
  - No `__pycache__` in the project is newer than my start.
- **Round-1 baseline used for diffs.** R08's scratch copy, `…\scratchpad\r08\tree`, holds `check_audio.py`, `test_check_audio.py` and `audio_io.py` with exactly the round-1 packet digests (`3aab53ea…`, `be6c3d9b…`, `b742800b…`). I diffed against those files, trusting them only because their digests match.
  - `audio_io.py`: the docstring is the only change (R08-F05).
  - `tools/check_audio.py`: changes only in:
    - `_capture_verdict`'s message;
    - the `detect_onset` docstring and line wrap;
    - the module constants;
    - `acoustic_onset_check`.

    This matches the packet.
  - `preflight.py`, `src/clock-adapter.js`, `tests/test_clock_adapter.mjs`, `tests/test_preflight.py` and `timing.py` are byte-identical to round 1.
- **Stage and lenses.** Fix verification of R08-F01…F06, plus the packet's Q2–Q4. The lenses were:
  - acoustic onset evidence (`goal.md` §7);
  - fault honesty (§6);
  - "missing evidence is not PASS" (`EGM_WORKFLOW.md` §6);
  - whether each guarding test fails on revert.
- **Executed in place, from `09_nemotron`,** with `PYTHONPYCACHEPREFIX` in my scratch directory, using only the permitted commands:

  | Command | Result |
  |---|---|
  | `python -m unittest discover -s tests -p "test_*.py"` | **221 OK**, which is 77 + 75 + 40 + 24 + 5 |
  | `node --test tests/test_clock_adapter.mjs` | **34 pass, 0 fail** |
  | `python tools/check_audio.py` | **8 PASS, 3 NOT_RUN, `INCOMPLETE`, exit 0** |
  | `python tools/verify_snapshot.py --baseline` | **23/23, PASS, exit 0** |
  | `git status --porcelain` | as above |

- **Scratch.** Everything is under `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r09\`.
  - `tree\` is a copy of the project without `model/`, `vendor/`, `.preparation/` or `__pycache__`. All 32 digests match there, and the suite gives 221 OK there too.
  - `reverts.py` and `reverts_r1.py` put each revert in its own fresh copy under `exp\<name>`, then run the whole Python suite and the JS suite.
  - `probes.py` uses the test file's simulated room: `FakeBackend`, `ManualClock`, and loopback with a travel time and an input-timestamp skew.
  - `recompute.py` reads the JSON files with `python -I`.
- **NOT_RUN by me, deliberately:**
  - `preflight.py`;
  - `make_position_trace.py`;
  - `check_audio.py` with any device flag.

  I opened no audio device or microphone, and installed and downloaded nothing.

## My understanding

`check_audio.py --acoustic-onset N` plays N deadline-gated clicks through the real probe path while the continuous recorder captures the microphone. For each committed trial it:

1. sets a threshold from a noise window 120–55 ms before the deadline;
2. searches from 50 ms before the deadline for a sustained crossing;
3. maps that sample to controller time through the recorder's own timeline.

The run's evidence is graded in three steps:

- **Detection** is PASS only if all N requested trials ran, none stuck, all committed, and every click was found.
- **The distribution** is PASS only if the capture was continuous on the device clock, detection passed, and no detection is suspect. A detection is suspect if it is:
  - on the window's first sample;
  - before its own commit;
  - more than 15 ms earlier than the run's median residual. A late outlier stays in.
- **The 100 ms candidate target** is judged only when the distribution is PASS. Otherwise it is INCONCLUSIVE.

The figures measure the microphone path, with its own timestamp error. They are reported both including the click's 10 ms lead and net of it, and split into commit delay and commit-to-sound.

## Per-finding verification

| R08 ID | Mechanism present and correct? | Guarding test(s) fail on revert? (my scratch runs) | Status |
|---|---|---|---|
| **F01** (Major): truncated or thinned run reported PASS | **Yes.** It is FAIL when `len(rows) < requested`, when any probe is `stuck`, or when `committed < rows`. The detail names the requested count and every outcome count. My probe "stuck on the last trial of 4" gives detection FAIL ("1 stuck"), and distribution and target INCONCLUSIVE. | Whole rule ignored: **2 failures**. Never-committed condition alone: **1 failure**. **The `stuck` condition alone, and the `rows < requested` condition alone: 221 OK** (see R09-F03). | **VERIFIED FIXED.** Test coverage is partial (R09-F03). |
| **F02** (Minor): target ungated; symmetric suspect rule | **Yes.** `target_status` is INCONCLUSIVE unless `dist_status == PASS`. The suspect rule is `residual < centre − 15 ms`, where the centre is the median of the plausible detections only. Suspects are listed with trial, reason and value. My probes:<br>• −20 ms shift → `early_outlier`, distribution INCONCLUSIVE;<br>• −10 ms → kept;<br>• +40 ms → kept, and in the p95 and the max (180 ms). | Target not gated: **3 failures**. Symmetric rule: **1 failure**. Suspects not listed: **1 failure**. **The early-outlier rule removed entirely: 221 OK** (see R09-F03). | **VERIFIED FIXED.** The one-sided rule itself has no guarding test (R09-F03). |
| **F03** (Minor): impossible or clamped detections PASS | **Yes, for R08's cases.**<br>• Search opens at d − 50 ms; the noise window is −120…−55 ms.<br>• `before_commit` and `at_window_start` suspects make the distribution INCONCLUSIVE.<br>• R08's −40 and −48 ms skews are now INCONCLUSIVE with `before_commit`.<br>• −86 and −88 ms skews (click already sounding at window open) are INCONCLUSIVE.<br>**A hole remains** for detections between the commit and commit + the click's lead (R09-F01). | `before_commit` removed: **1 failure**. Search at the deadline: **2 failures**. Search from −100 ms: **1 failure**. `at_window_start` removed: **221 OK**. It is redundant with `before_commit` unless a commit lands more than 50 ms early. | **VERIFIED FIXED for the reported cases.** R09-F01 is a residual gap of the same kind. |
| **F04** (Minor): record over-interprets | **Yes.** All five sub-items, (a) to (e), are addressed. Every figure in the corrected passages matches my recomputation from the JSON (table below). The tool now prints the lead, the net figures and the components. | Re-read. The tool's new lead, net and component text has no test: removing it gives 221 OK (R09-F03c). | **VERIFIED FIXED.** Stale lines outside the corrected passages: R09-F04. |
| **F05** (Minor): handler reason unspecified | **Yes.** D10 and the `_output_stall` docstring now require `stop(OUTPUT_STALL_FAULT)` or a reason containing "fault", and explain why a plain `stop()` loses it. The new test drives that handler and checks the first snapshot and three later ones. | A plain `stop()` in the test's handler: **1 failure**. Renaming the constant `"output_stalled"`: **1 Python failure and 1 JS failure**. This is a contract demonstration, as `resolution.md` says. | **VERIFIED FIXED** |
| **F06** (Minor): three untested mechanisms; cosmetics | **Yes.** It adds three tests. Line 712 and the docstring are reflowed. The mixed-basis message is correct. | Distribution ignores the capture: **1 failure**. Drift basis rule removed: **1 failure**. Noise window after the deadline: **5 failures and 1 error**. The packet says 4 and 1, but my window values differ; the result is the same. Old noise window (−70…−5 ms): **1 failure**. Mixed-basis message reverted: 221 OK; it is cosmetic. | **VERIFIED FIXED** |

**All 23 reverts listed in `resolution.md` fail in my runs.** That is the 8 new ones above, plus the 15 from round 1 re-run against the round-2 code:

| Revert | Result |
|---|---|
| R07-F03 | JS: 1 fail |
| R07-F01(1) | Python: 1 failure, the new F05 test. JS: 1 fail. |
| R07-F01(2) | 4 failures |
| R07-F01(3) | 1 failure |
| R07-F02 | 1 failure |
| R07-F04 | 1 failure |
| CAP-1 | 2 failures |
| CAP-2 length | 2 failures |
| CAP-2 CLI | 1 error |
| CAP-3 | 1 failure |
| verdict | 1 failure |
| ACO: measured := estimate | 6 failures |
| ACO: fade-in click | 2 failures |
| ACO: no sustain test | 1 failure |
| ACO: suspects kept | 1 failure |

## Answers to the packet's questions

**Q1. Are R08-F01…F06 fixed, and do the tests fail on revert?** Yes, by the stated mechanisms; see the table. Each claimed revert fails. Three sub-mechanisms have no guard of their own (R09-F03).

**Q2. Do the new rules have holes?**

- **`before_commit`.** It compares the detection with `committed_at`. But the click's body cannot sound before `committed_at` plus the clip's 10 ms lead. Detections in that 10 ms band are physically impossible and still PASS (R09-F01). Probe: input timestamps 26, 30 or 33 ms early, on the fake's 34 ms commit-to-sound path, give:
  - commit-to-sound of 8.0, 4.0 and 1.0 ms;
  - "net of the lead" medians of 8.0, 4.0 and 1.0 ms;
  - distribution **PASS** and target **PASS**.
- **`at_window_start`.** It is correct, but every case it catches is also caught by `before_commit`, unless the commit is more than 50 ms early. It is unguarded. It also flags only an exact `idx == search[0]`, so a tone already sounding whose first above-threshold sample is a few samples in would not be flagged. That is harmless today, because `before_commit` catches it.
- **The one-sided early-outlier rule.** It works as designed in my probes. Its centre comes from the plausible detections only, which is correct. A late outlier stays in the p95 and the max. It has no guarding test (R09-F03b).
- **The shortfall rule.** It is correct in every case I tried: stuck mid-run, stuck on the last trial, and timed-out probes. Only `stuck` catches a stuck *last* trial, and that path is unguarded (R09-F03a). An `AudioFault` raised inside the loop is not caught, so the tool fails loudly with a traceback and writes no report. That is not a false PASS. It does differ from `commit_distribution`, which turns the fault into a FAIL.
- **The target gate.** It is correct relative to the distribution. However, nothing in the acoustic check notices an **early trigger**. In my probe, one trial of six committed 60 ms before its deadline, and its click was measured 16 ms *before* the deadline. The distribution was PASS and the target was PASS. The printed detail gives only the median, p95 and max (44 ms each), so the −16 ms appears only in the JSON list (R09-F02). This predates the round: in round 1 the same sound would have been clamped to 0 ms. The goal's target, however, says "with no unintended early trigger". A one-trial run also gives target PASS from n = 1. I note that below; it is not a finding.
- **Noise window against the previous click's tail.**
  - From the real rows, the noise window opens this long after the previous click's body ends:
    - MME runs 11 and 14: at least 81.1 and 93.0 ms (it was about 50 ms more with the old window);
    - WASAPI runs 10 and 13: at least 254.1 and 253.0 ms.
  - So the move does not catch the previous click on the recorded paths.
  - On the fake, I raised the acoustic travel:
    - at 250 and 320 ms, the result is still clean;
    - at 360 and 400 ms, the previous click lands in the noise window: the threshold rises to about 14,000 and **detection FAILs**;
    - at 450 ms, it lands in the next search window and is flagged `before_commit`, so the result is **INCONCLUSIVE**.
  - **Contamination never produced a PASS.** The cost is a ceiling: with the fixed `gap_s = 0.4`, the tool cannot measure an output whose onset exceeds roughly 0.36 s after the deadline. That ceiling is about 50 ms lower than before. It fails loudly; see the evidence gaps.

**Q3. Do the corrected passages match the JSON?** Yes. I recomputed every figure from the four acoustic JSON files, the commit-only JSON files and the capture JSON files:

| Claim (file) | Recomputed from the JSON |
|---|---|
| WASAPI 111.6 / 114.9 / 115.3 ms; net of the lead 101.6 / 104.9 ms (`hardware_2026-11-22.md` §4, D5, README, status) | run 13: 111.6 / 114.9 / 115.3 ms; net 101.6 / 104.9 ms ✓ |
| MME 273.7 / 274.6 / 274.7 ms; net of the lead 263.7 / 264.6 ms | run 14: matches ✓ |
| Residuals +82.9…+87.5 ms (median +84.9) and +63.8…+64.6 ms (median +64.3); "83–88", "64", "64–88 ms" | ✓ |
| Components: commit 6.3 / 28.1 ms; commit to sound 104.9 / 245.4 ms; commit to estimate 20.0 / 181.0 ms | 6.3 / 28.1, 104.9 / 245.4, 20.0 / 181.0 ✓ |
| 140.5 ms and 162 ms faster; "about 5 ms" over the target; residuals differ by about 21 ms | 140.5, 162.1, 4.9, 20.6 ✓ |
| Output-only commit delay 8.9 ms on MME (runs 2 and 6); WASAPI 6.3 ms "no such increase" | 8.94 and 8.92 ms; WASAPI output-only 7.21 and 4.68 ms ✓ |
| Clock steps 2.09–2.51 ms (2 times) and 2.00–2.78 ms (14 times); 2 and 42 gaps; 215 and 4,582 frames; 0.80% of 574,560; 11.97 s | ✓ |
| "+8,094 ppm is the same 0.8% seen again: the timeline counts the gap estimates" | ✓ `device_frames` = 579,142 = 574,560 + 4,582, and the timebase anchors on `device_frames` (`timing.py:463-477`) |
| Runs 13–14 unaffected: no suspects; earliest detections 104.4 and 246.7 ms | ✓ Under round-2 rules, runs 13–14 have no `early_outlier`, no `before_commit` (even with the lead added) and no window-start detection. Runs 10–11 would give `early_outlier` on WASAPI trial 2 and MME trials 1 and 16, matching "one" and "two" in the record. |

I found no new overstatement in the corrected passages. A grep for the round-1 phrasings finds none left in the five files:

- "112 ms";
- "158 ms";
- "input-side share";
- "2–3.5";
- "0.8% fast";
- "about that much";
- "therefore";
- "213" and "247".

Older lines that the new evidence has made false: R09-F04.

**Q4. Regression in the R07 and CAP items?** None.

- `audio_io.py` changed only in a docstring. `preflight.py`, `clock-adapter.js`, the JS tests, `timing.py` and `test_preflight.py` are byte-identical to round 1.
- In `check_audio.py`, the only change outside ACO-1 is `_capture_verdict`'s wording for the `mixed` basis. Its status logic is unchanged.
- All 15 R07, CAP and ACO-1 reverts still fail.

## Findings

### M1-fixes-003-R09-F01 — Minor — `before_commit` ignores the click's own lead, so impossible onsets 0–10 ms after the commit still PASS

- **Location:** `tools/check_audio.py`, `acoustic_onset_check`, at `elif row["measured_onset"] < row["committed_at"]:`.
- **Requirement:**
  - R08-F03's intent: a physically impossible detection is not a measured onset;
  - `goal.md` §7: never label something a measured acoustic onset that is not one;
  - the packet's Q2.
- **Evidence:**
  - The measured onset is the click's *body*. `click_clip` puts 10 ms of silence first, and the tool already holds it as `lead_ms`. A body cannot sound before `committed_at + lead`.
  - Probe `skew` (`probes.py`): input timestamps 26, 30 or 33 ms early on the fake's 34 ms path give commit-to-sound of 8.0, 4.0 and 1.0 ms. The printed net-of-lead medians are 8.0, 4.0 and 1.0 ms. The **distribution is PASS and the target is PASS**, with no suspects.
  - The real paths here are 105–245 ms from commit to sound, so the recorded runs are unaffected. This matters for HW-3: a low-latency output, about 30 ms, combined with an input-timestamp error of 20–30 ms is plausible, since the two host APIs' inputs already disagree by about 21 ms.
- **Proposed fix:** compare with `committed_at + (click.leading_silence_s or 0)`. Rename or extend the reason, for example `before_clip_body`.
- **Verification:**
  - add a test with `skew=0.030`, expecting the distribution INCONCLUSIVE with that reason and the target not PASS;
  - check that it fails when the comparison is reverted to `committed_at`.
- **Scope blocked:** none for this checkpoint or for the recorded runs. Fix it before an ACO-1 PASS on a low-latency output is cited for HW-3 or for §7.

### M1-fixes-003-R09-F02 — Minor — an early trigger, sound before the deadline, enters the distribution and the target can still PASS

- **Location:** `tools/check_audio.py`, `acoustic_onset_check`:
  - the distribution and target block;
  - the printed detail, which shows the median, p95 and max but no minimum and no early count.
- **Requirement:**
  - `goal.md` §7: the candidate target is "no more than 100 ms at the 95th percentile, **with no unintended early trigger**";
  - §7: "Report all observations and maxima".
  - The sibling `commit_distribution` has a `no_early_commitment` check.
- **Evidence:** in probe `early_commit`, trial 1 of 6 commits 60 ms before its deadline. Its click is measured **16 ms before the deadline**, after its own commit, so no suspect rule fires. The result is:
  - detection PASS;
  - **distribution PASS and target PASS**;
  - a detail reading "median 44.0 ms, p95 44.0 ms, max 44.0 ms".

  The −16 ms appears only in `measured_onset_ms` in the JSON. Opening the search at d − 50 ms (R08-F03) made such a sound visible, but nothing judges it.

  **This is not a regression.** In round 1 the same sound would have read as 0 ms. No real run had an early commit (0 of 120, and 0 of 80 in the acoustic runs).
- **Proposed fix:**
  - count commits before their deadline, and measured onsets before the deadline;
  - make the target FAIL, as an early trigger, when either is non-zero;
  - print the minimum and the early count in the distribution detail.
- **Verification:** turn probe `early_commit` into a test, expecting the target FAIL and "early" in the detail. Reverting the count must fail it.
- **Scope blocked:** none for this checkpoint. The acoustic target verdict should not stand in for §7's "no early trigger" until this is fixed.

### M1-fixes-003-R09-F03 — Minor — three claimed mechanisms still have no guarding test of their own

- **Location:** `tests/test_check_audio.py`, `AcousticOnsetTest`, and `resolution.md`, "Round 1 — R08", dispositions F01 and F02.
- **Requirement:** `EGM_WORKFLOW.md` §8 (change plus evidence), and the packet's revert lens (Q1).
- **Evidence:** each revert below ran in its own scratch copy, and each gives **221 OK and 34 JS pass**.
  - **(a) The `stuck` condition of the R08-F01 Major.** The only test sticks on trial 3 of 10, where `rows < requested` also fires. With the `stuck` line removed, probe `stuck_last` (stuck on trial 4 of 4) gives **detection PASS, distribution PASS and target PASS**, R08-F01's exact failure, while the whole suite stays green. The `rows < requested` condition alone is redundant: only a stuck probe ends the loop early.
  - **(b) The one-sided early-outlier rule (R08-F02).** `resolution.md` lists "the existing suspect test" as guarding it. That test shifts a detection 50 ms early on a 34 ms path, so the round-2 code flags it `before_commit`, not `early_outlier`. With the rule removed, probe `early_outlier` (a 20 ms early transient on a 100 ms path, after its commit) gives **distribution PASS**.
  - **(c) Smaller items:**
    - `at_window_start`, which is redundant except for commits more than 50 ms early;
    - the tool's new lead, net-of-lead and component text (R08-F04, "the tool now prints…");
    - the mixed-basis wording.
- **Proposed fix:**
  - add a stuck-on-the-last-trial test;
  - add an early-transient test on a longer path, for example travel 100 ms with a −20 ms shift, asserting `early_outlier`;
  - optionally assert "net of it" and "commit to sound" in the distribution detail.
- **Verification:** remove `stuck` and `early_outlier` in turn; each new test must fail.
- **Scope blocked:** none.

### M1-fixes-003-R09-F04 — Minor — status and D5 lines contradict the hardware evidence this checkpoint records

- **Location:**
  - `DEVELOPMENT_STATUS.md`:
    - the milestone ledger row M1: "capture BLOCKED, acoustic onset and visual synchronisation NOT_RUN";
    - Open gates: "No capture device is attached";
    - Open gates: "Every onset figure is an estimate from PortAudio latency reporting";
    - Next action 1: "It found ACO-1 NEEDS_FIXES: one Major and five Minors".
  - `decisions.md` D5, the paragraph before "First acoustic measurement": "which needs a microphone this PC does not have".
- **Requirement:**
  - packet Q3;
  - `AGENTS.md`: keep status and evidence consistent and do not overstate or understate it;
  - `EGM_WORKFLOW.md` §10.
- **Evidence:**
  - `hardware_2026-11-22.md` records a wired USB microphone, a capture check that ran and FAILed (HW-1), and a measured acoustic onset (runs 13–14).
  - R08 found one Major and two Minors in ACO-1. F04 concerned the record, F05 was an M3 contract note, and F06 covered tests.
  - These lines predate the checkpoint and are not among the corrected passages. They are now false, and the M1 ledger row is what a resuming agent reads first.
- **Proposed fix:**
  - in the ledger: "capture FAIL on WASAPI (HW-1); acoustic onset measured on one output (microphone path, HW-2); visual synchronisation NOT_RUN";
  - in the gates: a microphone is attached; onset figures are estimates except the microphone-loopback measurement, which still lacks an electrical reference;
  - in D5: date the old sentence or reword it;
  - in Next action 1: "one Major and five Minors across ACO-1, the record and D10".
- **Verification:** re-read against the hardware record.
- **Scope blocked:** none.

## Open research decisions / evidence gaps

- **ACO-1 has not been re-run on hardware with the round-2 rules.** The packet marks this NOT_RUN, which is accurate. My replay of the round-2 rules on the recorded rows of runs 13–14 shows no suspect of any kind, so their figures stand.
- **Measurable range.** `gap_s` is a fixed 0.4 s. On the fake, the previous click contaminates the noise window once the onset is more than roughly 0.36–0.40 s after the deadline, and detection then FAILs. A Bluetooth output, such as the earbuds already surveyed, might exceed that. If one is considered for HW-3, scale `gap_s` with the path.
- **Small n.** The target can be PASS from n = 1, because the p95 of one value is that value. The HW-3 instruction uses 20 trials. A minimum n for the target verdict is a design choice for the developer.
- **HW-1…HW-5 stand as recorded.** In particular, the absolute acoustic figure still carries an unknown input-timestamp error (HW-2). Only an electrical reference closes it.
- **The 100 ms target remains a proposal** (`goal.md` §14). No research approval exists, and none is created here.
- **Deferred, unchanged:** C12, C16 and C18 (M3).

## Verdict

**PASS_FOR_SCOPE** for `M1-fixes-003` round 2. All six R08 findings are fixed by the stated mechanisms, and every claimed revert fails. No Blocker or Major remains in scope. Four new Minors are recorded for fixing or explicit deferral.

| Scope | Verdict |
|---|---|
| R08-F01 (Major) to F06 | **Verified fixed.** F01 and F02 have partial guards (R09-F03). |
| ACO-1 measurement tool, on synthetic and `FakeBackend` behaviour | **PASS_FOR_SCOPE**, with R09-F01, F02 and F03 Minor. I recommend fixing F01 and F02 before an ACO-1 PASS on a low-latency output is used as HW-3 or §7 evidence. |
| Hardware record, D5, D10, `avatar_clock.md` and README: corrected passages | **PASS_FOR_SCOPE.** Every figure matches the JSON. |
| `DEVELOPMENT_STATUS.md` and older D5 lines | Stale statements (R09-F04, Minor). |
| R07-F01..F04 and CAP-1..3 regression | **No regression.** |

This verdict covers synthetic, `FakeBackend` and Node behaviour, and the JSON evidence files, on the hashed snapshot. It does **not** cover:

- any real-device behaviour, including a hardware re-run of ACO-1 under the round-2 rules;
- the accuracy of real input timestamps (HW-2);
- WASAPI capture continuity (HW-1);
- the stall bound under real load (HW-4);
- visual or acoustic synchronisation of the avatar;
- the M3 controller;
- M1 milestone acceptance;
- any research-owned decision.

No participant-use approval and no universal safety guarantee follows from this review.
