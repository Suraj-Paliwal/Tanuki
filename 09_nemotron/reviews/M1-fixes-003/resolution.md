# M1-fixes-003 — resolution record

Checkpoint opened 2026-11-22 at the developer's request ("let's do it all").
Scope:

1. the four Minors R07 left open on `M1-avatar-002` (R07-F01..F04);
2. three defects in `tools/check_audio.py`'s microphone check, found by the
   developer's wired-microphone run on 2026-11-22 (CAP-1..CAP-3);
3. a new acoustic onset measurement (ACO-1), with the first real-hardware
   results.

Base commit: `dfd4b5c`. The developer committed it partway through the round,
so besides the R07-reviewed snapshot it already holds the R07-F03 adapter
change and its two JS tests. The packet spells out the full change.

## Dispositions

| ID | Finding | Disposition | Mechanism | Guarding test(s) |
|---|---|---|---|---|
| R07-F01(1) | Renaming `OUTPUT_STALL_FAULT` so it lacks "fault" passed every test | **Fixed** | JS reads the constant out of `audio_io.py` and asserts `endedReasonToStop` maps it to `STOP_FAULT`, then drives a stall stop with it | JS `the controller's stall reason, read from audio_io.py, is a fault stop` |
| R07-F01(2) | Bound formula unpinned | **Fixed** | Pinned: 50 ms at 22 ms latency, under the adapter's `DEFAULT_STALE_AFTER_MS` (read from the JS source); 360 ms at 180 ms | `test_the_stall_bound_is_pinned_and_under_the_adapter_stale_limit` |
| R07-F01(3) | Tail branch unreachable in tests | **Fixed: kept and tested** | The tail outlasts the bound when the per-block offset exceeds the reported latency (D5's estimator disagreement); a test builds exactly that | `test_a_stall_in_the_audible_tail_is_a_fault` |
| R07-F02 | Stall not latched; nobody named to stop | **Fixed, option (a)** | `_output_stall` returns the stall while `_stall_reported == generation`; only `play()`, a commit or `stop()` clears it. D10 and the docstring name M3's `on_fault` handler as the one to `stop()`, and warn it runs under the player lock | `test_a_stall_stays_latched_after_callbacks_resume` (resume, run out, tail, then `stop()` and a fresh `play()`) |
| R07-F03 | Armed generation N, first snapshot playing N+1 accepted | **Fixed** | Playing branch: with no clip yet driven, `g > armedGeneration` is `superseded` | JS `with its generation armed, a newer clip playing before any snapshot of the armed one is superseded` (also checks N itself is accepted, and that a plain `arm()` after a named one drops the name) |
| R07-F04(a) | "Durable" for an in-memory ledger record | **Fixed** | Comment reworded; points at C18 | re-read |
| R07-F04(b) | "Well under 250 ms" true only on WASAPI | **Fixed** | `avatar_clock.md`, D5, and the docstring give the per-host-API bound; the preflight now reports `output_stall_bound` and WARNs (non-blocking) when it is at or above 250 ms | `StallBoundTest` (3 tests, including that the Python mirror of 250 equals the JS source) |
| R07-F04(c) | Docstring gave the wrong reason | **Fixed** | The reason given is now how long the mouth stays parked; a stall does not become a stale stop | re-read |
| CAP-1 | `duplex_capture` was PASS whenever any frames arrived, even with `continuous: false` | **Fixed** | `_capture_verdict`: PASS only if continuous; FAIL with the reasons (gaps, anomalies, persistence); **INCONCLUSIVE**, a new status, when the basis cannot support continuity (no device timestamps). The report verdict treats INCONCLUSIVE like NOT_RUN | `test_frames_alone_are_not_a_pass_when_a_gap_was_seen`, `test_a_capture_with_no_device_timestamps_is_inconclusive`, `test_an_inconclusive_check_makes_the_report_incomplete` |
| CAP-2 | `--seconds` silently ignored for `--duplex` | **Fixed** | `--seconds` now applies to both modes (defaults 1 s and 2 s); the detail prints requested vs captured | `test_the_requested_length_is_captured`, `test_the_command_line_passes_seconds_to_the_capture` |
| CAP-3 | Drift printed from a < 2 s capture or from callback times | **Fixed** | Reported only on the device-clock basis and for at least 10 s (`DRIFT_MIN_CAPTURE_S`), and labelled an upper bound | `test_no_drift_figure_from_a_short_capture` |
| ACO-1 | No acoustic onset measurement existed (`goal.md` §7) | **Added** | `--acoustic-onset N --allow-microphone`: clicks through `run_commit_probe` while `ContinuousRecorder` records; onsets are located on the recorder's own timeline and reported against both the deadline and the device-latency estimate | `AcousticOnsetTest` (4 tests: simulated loopback at 4 ms and 150 ms is recovered to within 0.1 ms; a deaf mic fails detection; a suspect is excluded; consent required), `DetectOnsetTest` (4 tests) |

## ACO-1 design notes

- **The click starts at full level** (cosine phase, fade-out only).
  `tone_clip`'s 5 ms fade-in would put the threshold crossing at a
  gain-dependent point inside the fade.
- **Detection:** the threshold is the larger of 8× the noise RMS in the 65 ms
  before the deadline and 300 int16. The crossing must be **sustained**: at
  least a quarter of the next 2 ms above half the threshold. The first
  hardware run (`acoustic_*_run1.json`) had room transients trigger before
  the click on 3 of 40 trials; one was physically impossible (39 ms on a
  180 ms path).
- **Suspects:** a click more than 15 ms from the run's median residual is
  counted and left out of the distribution. The distribution is then
  INCONCLUSIVE, not PASS.
- **The distribution is INCONCLUSIVE** whenever the capture itself is not
  continuous. Both real runs were: MME has no device timestamps, and WASAPI
  failed continuity (HW-1).
- **What it measures, stated in the tool, the docstring and the validation
  record:** the microphone path, including the input stream's own timestamp
  error and the acoustic distance. It does not separate output from input.

## Revert checks

Each fix was reverted in a scratch copy, with the whole suite run each time:
Python for the Python reverts, JS for the JS ones. **All 15 reverts fail.**

| Revert | Result |
|---|---|
| F03: supersede check removed when no clip driven | JS fail |
| F01(1): `OUTPUT_STALL_FAULT = "output_stalled"` | JS fail (`requested` ≠ `fault`) |
| F01(2): `stall_bound_s` returns 1.0 | 4 failures |
| F01(3): `in_tail = False` | 1 failure |
| F02: latch removed | 1 failure |
| F04: preflight never warns | 1 failure |
| CAP-1: frames are a pass | 2 failures |
| CAP-2: capture length fixed at 2 s | 2 failures |
| CAP-2: CLI does not pass `seconds` | 1 error |
| CAP-3: drift always reported | 1 failure |
| verdict ignores INCONCLUSIVE | 1 failure |
| ACO-1: measured onset := estimate | 3 failures |
| ACO-1: click with a 5 ms fade-in | 2 failures |
| ACO-1: no sustain test | 1 failure |
| ACO-1: suspects kept in the distribution | 1 failure |

Failed attempts along the way:

- The first verdict test passed under its revert, because the report also
  held NOT_RUN entries. The verdict was moved into `verdict()` and tested
  directly.
- An RMS-based sustain test was fooled by a loud 0.2 ms tap. It was replaced
  with an above-threshold fraction.
- The long-capture drift test overflowed the recorder's 512-block queue,
  because the fake backend pumps faster than real time. That was the backlog
  fault working correctly. The test now uses a deeper queue.

## Hardware results

See `validation/hardware_2026-11-22.md`.

- 120 real probe commitments: none early, none timed out, none stuck.
- The first **acoustic** onset: on the HDMI monitor speaker over WASAPI,
  111.6 ms median and 114.9 ms p95 after the deadline, or 101.6 / 104.9 ms
  net of the click's 10 ms lead. That is 83–88 ms later than the
  device-latency estimate. (Corrected after R08-F04: the first version gave
  only the figures that include the lead.)
- WASAPI capture on this mic is not continuous (HW-1).

## Still open after this checkpoint

| ID | What | Owner |
|---|---|---|
| HW-1 | WASAPI mic capture fails continuity: 42 gaps and 0.8% apparent drift in 12 s. Timestamp artifact or real loss is undecided | developer |
| HW-2 | Split the acoustic excess between output and input (electrical reference) | developer |
| HW-3 | Choose the experiment's output device and measure it acoustically | developer + research team |
| HW-4 | Stall-bound false positives over a long real session; neither tool polls `position()` | developer, M3 |
| C12, C16, C18 | Unchanged, deferred to M3 | developer |

---

# Round 1 — R08: NEEDS_FIXES (ACO-1); R07 and CAP scopes PASS_FOR_SCOPE

[R08](goldfish-review-R08-round-1.md) verified all 32 packet digests before
and after its review, and the coordinator re-verified them on return. It
reproduced 213 Python and 34 JS tests, and all 15 reverts. Verdicts by scope:

- **R07-F01..F04: PASS_FOR_SCOPE.** The latch adds no false stall and does
  not touch the probe loop.
- **CAP-1..3 and the INCONCLUSIVE flow: PASS_FOR_SCOPE.**
- **ACO-1: NEEDS_FIXES.** One Major, two Minors.
- **The hardware record:** one Minor on interpretation (F04). Its main
  conclusions hold.

## Dispositions

| ID | Severity | Disposition | Mechanism | Guarding test(s) |
|---|---|---|---|---|
| R08-F01 | Major | **Fixed** | `acoustic_onset_detection` is FAIL when fewer trials ran than were requested, when any probe is stuck, or when any never committed. The detail names the requested count and every outcome count, as `commit_distribution` does | `test_a_run_cut_short_by_a_stuck_probe_fails` (stuck on trial 3 of 10; no check is PASS), `test_timed_out_probes_fail_detection` (2 of 6) |
| R08-F02 | Minor | **Fixed** | (a) The target verdict is INCONCLUSIVE unless the distribution is PASS. (b) The suspect rule is one-sided: only an *early* outlier, more than 15 ms below the run's median residual, is a suspect. A late onset stays in p95 and max. Every suspect is listed with its value and reason in the detail | `test_a_late_onset_stays_in_the_distribution`, `test_a_non_continuous_capture_does_not_judge_the_target`, plus the existing suspect test |
| R08-F03 | Minor | **Fixed** | The search window opens 50 ms before the deadline (`SEARCH_FROM_S`), and the noise window is moved earlier, to −120…−55 ms (`NOISE_WINDOW_S`). A detection before its own `committed_at` is a `before_commit` suspect; one on the window's first sample is `at_window_start`. Either makes the distribution INCONCLUSIVE | `test_onsets_from_early_input_timestamps_are_not_a_pass` (R08's −40 ms and −48 ms skews) |
| R08-F04 | Minor | **Fixed** | `hardware_2026-11-22.md`, D5, `avatar_clock.md`, README and status: (a) the 10 ms lead is stated, with figures both including it and net of it; (b) commit-delay and commit-to-sound components are shown and "therefore" is dropped; (c) the input attribution is removed and the mouth lead is "up to"; (d) clock steps are 2.09–2.51 and 2.00–2.78 ms; (e) the 0.8% sentence is rewritten. The duplex commit-delay observation is recorded as HW-5. The tool now prints the lead, the net figures and the components itself | re-read against the JSON (coordinator recomputation matches R08's: WASAPI commit 6.3 ms, commit-to-sound 104.9 ms; MME 28.1 and 245.4 ms) |
| R08-F05 | Minor | **Fixed** | D10 and the `_output_stall` docstring: the handler calls `stop(OUTPUT_STALL_FAULT)`, or another reason containing "fault"; a plain `stop()` turns the fault into an operator-style stop | `test_the_prescribed_stall_handler_keeps_the_fault_reason` (a demonstration of the contract, not a revert guard: the behaviour is M3's handler, not player code) |
| R08-F06 | Minor | **Fixed** | Three tests for the unguarded mechanisms. Line 712 and the `detect_onset` docstring are reflowed. The mixed-basis message now says "only some blocks carried device timestamps" | `test_a_non_continuous_capture_does_not_judge_the_target`, `test_no_drift_figure_without_device_timestamps_however_long`, `test_the_detection_windows_are_placed_around_the_deadline` |

## Revert checks, round 1 fixes

Each revert was run in a fresh scratch copy against the whole suite. **All 8
fail.** The 15 from the original checkpoint were re-run and still fail too, so
all 23 fail.

| Revert | Result |
|---|---|
| F01: shortfall ignored | 2 failures |
| F02: target not gated | 3 failures |
| F02: symmetric suspect rule | 1 failure |
| F03: before-commit check removed | 1 failure |
| F03: search opens at the deadline | 2 failures |
| F06: distribution ignores capture | 1 failure |
| F06: drift basis rule removed | 1 failure |
| F06: noise window after the deadline | 4 failures, 1 error |

Failed attempt: the first test for F06(a) simulated lost input frames by
moving the microphone's device clock. That also moved the simulated room by
50 ms, so every click became a suspect, and the test passed under the revert
for the wrong reason. The test now gives the check a non-continuous capture
verdict directly. The capture verdict itself is covered by `CaptureCheckTest`.

## Unchanged by this round

- The hardware runs and their JSON files.
- Runs 13–14 predate the F02/F03 rule changes. R08 confirmed that they are
  unaffected: every trial committed, there were no suspects, and the
  earliest detection was 104.4 ms (WASAPI) and 246.7 ms (MME), far from the
  window start.

Open after this round:

- HW-1..HW-4 as before;
- **HW-5** (new): MME's commit delay was 28 ms with the microphone open,
  against ~9 ms output-only.

---

# Round 2 — R09 fix verification: PASS_FOR_SCOPE, four new Minors fixed

[R09](goldfish-fix-verification-R09-round-2.md) verified all 32 digests
before and after its review; the coordinator re-verified the 13 round-2 target
digests on return, with 0 mismatches. R09 reproduced 221 Python and 34 JS
tests and all 23 reverts, and recomputed every corrected figure from the JSON.

- **R08-F01..F06: fixed.**
- **No regression** in the R07 or CAP items.
- **Verdict: PASS_FOR_SCOPE.**

R09 found four new Minors. One iteration remains under §8, so they were fixed
rather than carried: F01 and F02 bear on using the tool for HW-3, before a
low-latency output is measured. Round 3 asks for fix verification of these
four only.

| ID | Disposition | Mechanism | Guarding test(s) |
|---|---|---|---|
| R09-F01 | **Fixed** | A detection before `committed_at + lead` is a `before_clip_body` suspect. The click's body cannot sound inside its own leading silence | `test_onsets_inside_the_click_lead_are_not_a_pass` (skew 30 ms: 4 ms after commit), plus the existing −40/−48 ms test, whose reason name changed |
| R09-F02 | **Fixed** | Early commits and sounds before the deadline are counted and printed with the minimum. Any early commit makes the target **FAIL** ("early trigger"), whatever the distribution status, because it needs no microphone. A kept sound before the deadline implies an early commit: it is after commit + lead, or it would be a suspect. So it is judged through that commit, not by a separate, unreachable branch | `test_an_early_commit_fails_the_target` (60 ms early, heard before the deadline), `test_a_slightly_early_commit_fails_the_target_though_heard_late` (~5 ms early, heard after it) |
| R09-F03 | **Fixed** | Dedicated tests for: stuck on the last trial; an early transient on a 100 ms path after commit + lead; the lead, net-of-lead and component text; the mixed-basis wording | `test_a_probe_stuck_on_the_last_trial_fails`, `test_an_early_transient_on_a_long_path_is_an_early_outlier`, `test_the_detail_states_the_lead_and_the_components`, `test_a_mixed_timing_basis_is_described_as_mixed` |
| R09-F04 | **Fixed** | `DEVELOPMENT_STATUS.md`: the M1 ledger row, the two open-gate bullets and Next action now match the hardware record. D5: the "no microphone" sentence is dated | re-read |

## Revert checks after round 2

**29 of 29 fail**: the 23 earlier reverts plus 6 new. Each ran in a fresh
scratch copy against the whole suite.

| New revert | Result |
|---|---|
| R09-F01: `before_clip_body` compares with `committed_at` only | fails |
| R09-F02: early commits not judged | fails |
| R09-F03a: `stuck` condition removed | fails |
| R09-F03b: early-outlier rule removed | fails |
| R09-F03c: lead text dropped | fails |
| R09-F03c: mixed-basis wording reverted | fails |

Failed attempts:

- An `early_onsets` branch in the target verdict turned out to be
  unreachable for the reason given under R09-F02, so it was removed rather
  than left unguarded.
- The "slightly early" test first shifted the deadline by 5 ms. The fake
  backend commits about 10 ms after its deadline, so that made no commit
  early. The shift is now 15 ms.

R09's other observations, recorded:

- With the fixed 0.4 s gap between clicks, the tool cannot measure outputs
  whose onset is more than about 0.36 s after the deadline: the previous
  click's tail would reach the noise window. All outputs measured so far are
  under 0.28 s.
- The target can PASS from a single trial. The CLI user chooses N; 20 is
  what the record uses.

---

# Round 3 — R10 fix verification: PASS_FOR_SCOPE. `M1-fixes-003` is complete

[R10](goldfish-fix-verification-R10-round-3.md) verified 33 of 33 digests
before and after its review: the 11 round-3 targets, 8 carried from earlier
packets, and the 14 evidence files. The coordinator re-verified the round-3
targets on return, with 0 mismatches. R10 reproduced 228 Python and 34 JS
tests, and confirmed that all 29 listed reverts fail.

- **R09-F01..F04: fixed.**
- **The removal of the `early_onsets` branch:** sound, because it was dead
  code.
- **No new false FAIL** and no new false-PASS path. The early-commit rule is
  the exact negation of the player's commit gate.
- **The recorded runs 13–14:** no suspects and no early commits under the
  current rules. Their target is INCONCLUSIVE under the current tool, because
  the capture is not continuous. The JSON files hold FAIL from the older tool.
- **No regression** in anything R08 or R09 passed.

**`M1-fixes-003` is complete** for its scope and this snapshot:

- R07-F01..F04;
- CAP-1..3;
- ACO-1;
- the hardware evidence record.

The pass is not participant approval. It does not cover:

- real-device behaviour of the current tool rules, which have not been re-run
  on hardware;
- input-timestamp accuracy (HW-2);
- capture continuity (HW-1);
- M1 milestone acceptance;
- any research-owned decision.

## Open Minors carried forward (owner: developer)

This was the last iteration under §8. These are recorded, not fixed, to keep
the tree at the reviewed snapshot. They belong to the next checkpoint that
touches `tools/check_audio.py` or the validation records. That checkpoint
should be no later than the next acoustic run for HW-3, since F01 and the
evidence gap below bear directly on it.

| ID | Summary | Intended fix |
|---|---|---|
| R10-F01 | When no detection is kept or found, `acoustic_onset_check` returns before counting early commits, so an early commit on those paths leaves the target INCONCLUSIVE or absent. That contradicts "whatever the distribution status". The overall verdict is still FAIL or INCOMPLETE, and the current player cannot reach this path. It is untested | Count early commits over all committed rows before any early return, and FAIL the target on them on every path. Add a test with no detections and one early commit |
| R10-F02 | `validation/avatar_clock.md`'s gaps table still says "Acoustic onset, anywhere \| NOT_RUN \| … this PC has no input device". Also, `hardware_2026-11-22.md` describes the round-2 suspect and target rules, not the round-3 ones (`before_clip_body`, the early-commit FAIL) | Correct the row to point at the hardware record. Add a one-line note on the current rules to the hardware record |

**Evidence gap that no rule can close:** input timestamps early by less than
the true output delay give a kept, understated onset, and that can PASS. In
R10's probe, a 23 ms skew reported 21 ms against a true 44 ms. Only an
electrical reference closes it (HW-2). Until then, an ACO-1 PASS on a
low-latency output is a lower bound on the onset, not a measurement of it.
