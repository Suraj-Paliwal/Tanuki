# Goldfish review — M1-ipad-007 / readiness + focused (detector, record) / R18 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md` and the packet, then the code, tests, record and run files. I did not read any other reviewer's verdict for this checkpoint. I did read the R17 report and the M1-ipad-006 resolution, because the packet carries their findings here (readiness question 4).
- **Snapshot:** packet `reviews/M1-ipad-007/packet.md`, base `e446b0c` plus an uncommitted working tree.
  - All 10 packet digests matched at the start and again at the end (`sha256sum`), so the snapshot is **unchanged**.
  - The four earlier run files match the digests in `reviews/M1-ipad-006/packet.md:90-93`.
  - The 11 step-2 run files have no digests in any packet (F09). Their digests at review time are listed under F09.
  - `git status` at the end matched the status at the start.
- **Stage and lenses:** readiness, focused on the matched-filter detector and on the results record. Lenses: audio feasibility (M1) and evidence identity. I answer the packet's five readiness questions below.
- **Files inspected:**
  - `src/bench/onset.js`
  - `tools/ipad_bench/bench.js`, `index.html`
  - `tools/bench_server.py`
  - `tests/test_bench_onset.mjs`, `tests/test_bench_server.py`
  - `validation/ipad_bench.md`, `DEVELOPMENT_STATUS.md`, `README.md`
  - `reviews/INDEX.md` (diff)
  - `reviews/M1-ipad-006/{packet,resolution,goldfish-review-R17-round-1}.md`
  - all 15 files in `validation/ipad_runs/`
  - the scratch scripts `mf_sens.mjs` and `reverts_bench.py`
- **Executed.** Everything ran in my own scratch folder `…\scratchpad\r18\`: a copy of the project, with `PYTHONDONTWRITEBYTECODE=1`. Network use was loopback only. No audio device was opened and the web was not used.
  - `python -m unittest discover -s tests -p "test_*.py"`: **253 OK** (Python 3.13.9).
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **71 pass, 0 fail** (Node v24.14.0).
  - `node --check tools/ipad_bench/bench.js`: parses.
  - `reverts_bench.py`, copied unchanged into `r18\`: **62 of 62 reverts make their suite fail**, reproduced.
  - My own `r18\extra_reverts.py`, 9 extra reverts: 4 caught and 5 **MISSED** (F08).
  - `mf_sens.mjs`, rerun from a copy: it reproduces the three rows of the record's table exactly, but the noise column is mislabelled (F01).
  - My own simulations: `r18\sim.mjs`, `sim2.mjs` and `sim3.mjs` (results under Q1 and Q2).
- **NOT_RUN:**
  - anything on the iPad;
  - the page logic in Safari. I checked the volume gate and the `operator` field by reading only.

## My understanding

The bench plays a 2 kHz, 20 ms click with a 10 ms lead through the iPad speaker on a shared `AudioContext` clock, and finds it in the iPad's own microphone capture. Since this checkpoint the onset is the lag where a quadrature (cosine and sine) matched filter of the click body peaks. That peak must exceed the larger of 6× the RMS of the noise window's filter output and 1.5× its maximum. The old threshold detector still runs and is reported as a cross-check. Every trial records its levels and margins, found or not. All the existing safety rules still decide whether a run can PASS:

- suspect onsets;
- early triggers;
- shortfall;
- capture coverage and continuity;
- frame basis.

The page now refuses a click run until a volume note is typed, and the server records its own digest. The record should state only what the 11 step-2 JSON files show, keep the developer's spoken conditions apart from the data, and label the simulation as simulation, stated correctly.

## Answers to the readiness questions

**Q1. The matched filter.**

- **Criterion.** It is sound for stationary noise. In 2,000 Gaussian-noise trials with no click, 1 trial gave a detection. It is **not** robust when the noise level differs between the noise window and the search window:
  - search-window noise 1.5× higher: 15 of 300 trials falsely detected;
  - 2× higher: 51 of 300;
  - 3× higher: 136 of 300.

  Non-click sounds with energy near 2 kHz are also accepted: a knock with amplitude 0.02, or a 2.1 kHz tone with amplitude 0.002. A noise window of exact zeros gives a criterion of 0, so anything is a detection. The damaged-window rule keeps that case from passing (F02).
- **The onset definition** is right where the direct sound dominates:
  - The error is 0.00 ms in every case at a direct-to-reverberant ratio of 20 dB or 10 dB.
  - Through a resonant "speaker" (Q 2 or Q 8), the matched filter is 0.2–1.0 ms after the body start; the threshold detector is 1.75–7.75 ms after.
  - Under strong early reflections the argmax moves, mostly late. A 0.8× reflection at 5 ms moves it 1.7 ms; a 1.0× reflection at 12.1 ms moves it 11.7 ms; at 0 dB DRR it moves −1.3 to +3.9 ms. The cross-check reports this disagreement but nothing acts on it (F03).
- **Safety rules.** `at_window_start`, `before_clip_body`, `early_outlier`, early trigger, shortfall, coverage and basis are unchanged in code (`onset.js:362-365`, `:375-404`, `:420-448`), and all of their reverts still fail. Two scoping notes:
  - `early_outlier` guards only the early side. A late wrong onset is kept (F02).
  - Such errors push p95 up, so they err towards FAIL, not towards a false PASS.
- **Stride and refine.** It can pick a different lag from an exhaustive search. That happened in 39 of 273 low-SNR detections, by up to 75 samples, with up to 0.62 % peak shortfall. Against the true onset, though, its median and maximum errors equal the exhaustive search's at every level tested (`sim3.mjs`; for example, max 2.21 ms against 2.21 ms at −60.9 dBFS). At −40.9 dBFS the two never differ. So it adds no material error.

**Q2. Cost.**

- **Count.** 20 trials × (540 noise lags + 7,560 search lags + 9 refine lags) = 162,180 envelope evaluations. Each is 1,920 multiply-adds, so about **311 M multiply-adds** per run.
- **Measured on this PC:** **174 ms** for all 20 trials, under Node v24.14.0 on a Ryzen 9 5950X.
- **On the iPad:** an A16 running JavaScriptCore should take well under a second, roughly 0.2–0.7 s. That is a guess, not a measurement. It runs once, on the main thread, after the capture has ended (`bench.js:229-230`), so it is reasonable.
- **Memory:** the capture buffer is about 5 MB at 20 trials.

**Q3. The record.** Every table figure in "Results — step 2" matches the JSON:

- counts, verdicts and the 87.2–87.4 ms cluster;
- the 55.3 ms early outlier;
- 92.6 / 95.3 ms gross and 82.6 / 85.3 ms net;
- 101.8 and 124.9 ms;
- 1, 8 and 1 of 20 found;
- the 300 s capture, with a lag of −3.3 ms;
- the page digests `a570f0f3…` and `85ca316f…`.

The table keeps the developer's reported volumes in a separate "Conditions (developer's report)" column, and the server identity is labelled as the coordinator's record. Four problems remain:

- the prose and the status file still state reported conditions as fact (F05);
- one frame figure is wrong (F05);
- the step-2 timing pattern is not recorded (F06);
- the simulated-sensitivity table is labelled as simulation but **misstated**: its "Noise RMS" column is the peak amplitude of uniform noise, so the true RMS is 4.8 dB lower. The script is not reproducible from the repository (F01).

**Q4. R17-F01 to F08.**

| ID | Fixed? | Notes |
|---|---|---|
| F01 | Only in the Results section | `ipad_bench.md:45-49` still says the opposite (F04) |
| F02 | Yes, as worded | Step-2 data weaken the retained inference (F06) |
| F03 | Yes in the record | `DEVELOPMENT_STATUS.md:214` still generalises (F04) |
| F04 | Yes | |
| F05 | Yes | |
| F06 | Yes | Code and the record's gap statement. The "taken at import" property has no guard (F08) |
| F07 | Yes | Its revert fails |
| F08 | Yes | All three guards fail on revert, including my revert that closes the TLS socket only on the success path |

**Q5. Regression.** Everything R14 to R17 passed still holds: all 53 earlier reverts fail, and the 253 Python and 71 JavaScript tests pass.

## Findings

### M1-ipad-007-R18-F01 — Major — the simulated-sensitivity table misstates its noise level and cannot be reproduced from the repository

- **Where:**
  - `validation/ipad_bench.md:367-378`;
  - the scratch `mf_sens.mjs`, where noise is `x[i]=r()*noise` and `r()` is uniform on [−1, 1];
  - `tests/test_bench_onset.mjs:28` and `:387-395`.
- **Requirement:**
  - packet readiness question 3 ("stated correctly");
  - `AGENTS.md` ("Keep evidence with commands, results, environment");
  - `EGM_WORKFLOW.md` §6 (evidence with the command).
- **Evidence:**
  - The column headed "Noise RMS" gives 0.0005 and 0.002. These are the **peak amplitudes of uniform noise**. The actual RMS is ÷√3: 0.00029 and 0.00115, which is 4.8 dB lower.
  - With Gaussian noise at a true RMS of 0.002, my `sim3.mjs` finds the −60.9 dBFS click in **65 of 100** trials, against the "all 20" in the table's third row. At −54.9 dBFS it finds 100 of 100.
  - Each row is one realisation (seed 11).
  - The script exists only in a session temp folder that a reboot may clear. The record names no script, command or seed.
  - "Pure noise gives no detection at either noise level tested" (`:377-378`) reads as the table's two levels. The only pure-noise check is the unit test, at 0.001 and 0.02, 10 trials each with one seed. `mf_sens.mjs` runs no pure-noise case.
- **Failure scenario:** the planned volume series (`DEVELOPMENT_STATUS.md`, Next action 2) is read against this table. A reader expects a −61 dBFS click to be found reliably in −54 dBFS room noise. In fact detection is already partial about 5 dB below that point. Several misses at 8/16 could then be read as an iPad output problem rather than the detector's limit.
- **Fix:**
  - Relabel the column as the uniform peak amplitude with its RMS, or rerun with Gaussian noise at a stated RMS and several seeds.
  - Report the found-rate, not "all 20".
  - Add the script to the repository, or record its exact command and seed.
  - Say which noise levels the pure-noise statement covers.
- **Verification:** rerun the committed script and match the table.
- **Scope blocked:** the record part of this checkpoint (readiness question 3).

### M1-ipad-007-R18-F02 — Minor — the criterion accepts non-stationary noise and non-click sounds, and late wrong onsets are not flagged

- **Where:** `src/bench/onset.js:100-124` (the criterion comes only from a 65 ms noise window, about 2 template lengths, and has no floor and no shape test) and `:389-398` (the outlier rule is early-only).
- **Evidence** (`r18\sim.mjs`, no click present):

  | Case | False detections |
  |---|---|
  | Search-window noise ×1.5 | 15 / 300 |
  | ×2 | 51 / 300 |
  | ×3 | 136 / 300 |
  | ×4 | 192 / 300 |
  | Knock, amplitude 0.02 | detected at +295 ms |
  | 2.1 kHz tone, amplitude 0.002 | detected at +285 ms |
  | Noise window of exact zeros | criterion 0, detection at +561 ms |

  The last case is held to INCONCLUSIVE only by the damaged-window rule.
- **Failure scenario.** At 8/16 volume, a trial whose click falls below the criterion can still be "found" on room noise, a footstep, a voice harmonic, or any sound locked to the trial, such as an output-path pop.
  - A late wrong onset is kept and inflates p95. An early one within 15 ms of the median is kept too.
  - "Found 20 of 20" then overstates the detector's sensitivity in exactly the run meant to measure it.
  - The direction is conservative for the target, so it gives no false PASS, but it corrupts the volume series.
- **Fix:**
  - Add a normalised-correlation (shape) test: the peak divided by √(segment energy × template energy) above a set value.
  - Add a small absolute floor on the criterion.
  - Flag late outliers symmetrically, for example more than 15 ms after the median.
  - Treat a low-margin detection as unconfirmed unless its timing joins the cluster.
- **Verification:** simulated cases with a level step, a knock and a tone must give no detection, or a flagged one.

### M1-ipad-007-R18-F03 — Minor — under strong reflections the argmax is not "where the body starts", and the cross-check that would show it is not acted on

- **Where:** `onset.js:17-18` ("its peak marks where the body starts"), `:369-374` and `:431-433`; `tests/test_bench_onset.mjs:418-428`.
- **Evidence:**
  - Single reflection (`sim.mjs` E):

    | Reflection | Onset error |
    |---|---|
    | 0.8× at 5 ms | +1.71 ms |
    | 1.0× at 5 ms | +2.46 ms |
    | 1.0× at 1.1 ms | +0.48 ms |
    | 1.0× at 7.3 ms | −0.35 ms |
    | 1.0× at 12.1 ms | +11.73 ms |

  - Diffuse reverberation (`sim2.mjs` E3): exact at a DRR of 20 dB and 10 dB; −1.33 to +3.94 ms at 0 dB.
  - The threshold detector stayed within 0.5 ms in most of these cases.
  - The only echo test uses 0.5× at 5 ms. That is exactly 10 carrier periods, so the echo arrives in phase, which is the benign case. Its tolerance is 0.5 ms.
- **Failure scenario.** The iPad is placed by a wall, or an external speaker is added (`validation/ipad_bench.md:11-12`). The matched-filter onset then shifts by milliseconds while the threshold detector does not. The figure moves, and nothing marks the run, although the cross-check median shows the disagreement.
- **Fix:**
  - When both detectors find a trial and their median difference exceeds a set bound (for example 1 ms), make the distribution INCONCLUSIVE, or at least name the difference in the check's status.
  - Define the onset as the best-match lag of the body, which equals the body start only when the direct sound dominates.
  - Add a test with an echo that arrives out of phase and one at or near unity gain.
- **Verification:** the new test fails when the gate is removed.

### M1-ipad-007-R18-F04 — Minor — R17-F01 is only partly fixed, and R17-F03's narrowing has slipped back into the status file

- **Where:** `validation/ipad_bench.md:45-49`; `DEVELOPMENT_STATUS.md:214`.
- **Evidence:**
  - Lines 47-49 still say: "The measured figure is the extra silence a participant gets beyond the configured threshold. That is the quantity the 100 ms candidate target is about." These are the words R17-F01 cited (as `:45-49`). They contradict the corrected Results text at `:221-231` (an upper bound on playback-onset delay; the participant reading is conditional).
  - The status M1 row says "an interruption pauses the audio clock". The record limits this to one run (`:277-280`; R17-F03).
- **Failure scenario:** a reader of "What the click figure is", or of the milestone table, takes the round trip as the participant's extra silence, or takes one interruption type as general. Those are the misreadings R17 asked to remove.
- **Fix:** reword `:45-49` to match `:221-231`, and change the status row to "in one run, an interruption paused the audio clock".
- **Verification:** read the edited text.

### M1-ipad-007-R18-F05 — Minor — reported conditions stated as fact in prose and status, and one wrong frame figure

- **Where:** `validation/ipad_bench.md:338-340` and `:347-348`; `DEVELOPMENT_STATUS.md:123-126`.
- **Evidence:**
  - "The threshold detector stops finding the click somewhere below full volume, although the clicks were audible":
    - no run is recorded at full volume: the morning runs say "study level", and `075605` says "volume raised";
    - "audible" is the developer's report.

    The status file repeats it as plain fact: "Clicks below full volume were missed … they were audible".
  - The status file says "captures of 30 s and 300 s (Guided Access on, Auto-Lock off)". The 30 s capture (`065113Z`) is recorded only as "Auto-Lock set to Never" (`ipad_bench.md:268`).
  - "2.5–2.8 ms longer (123–130 frames)". In `075636`, trials 11, 15 and 17 exceed the cluster median by 134, 127 and 128 frames (2.65–2.79 ms). 2.5–2.8 ms would be 120–134 frames.
- **Failure scenario:** readiness question 3 asks that reported volumes be kept apart from the data. A reader of the status file takes "full volume works, lower volumes fail" as measured.
- **Fix:**
  - Attribute these conditions to the developer's report, and say that no run's volume is in the data.
  - Drop "Guided Access on" from the 30 s capture.
  - Correct the frame range.
- **Verification:** read the edited text.

### M1-ipad-007-R18-F06 — Minor — the step-2 start offsets differ from the morning's and are not recorded; the kept "currentTime granularity" inference is weakened

- **Where:** `validation/ipad_bench.md:238-243`; `075636Z-ipad_clicks_at_deadline.json` and `075605Z-ipad_clicks_scheduled.json`.
- **Evidence:**
  - **Morning:** the start was exactly 256 frames after the deadline in 19 of 20 trials. The record says this "points to the granularity at which `currentTime` advances, not to timer lateness".
  - **Step 2, at the deadline:** the start was 128 frames after the deadline in 8 trials, 256 in 11 and 384 in 1.
  - **Step 2, scheduled:** `start()` was called 64 or 192 frames after `deadline − 0.1`, that is 0 or 1 quantum after the first boundary, not two.
  - A variable 1–3 quantum offset fits timer lateness quantised at 128 frames better than a fixed 256-frame step.
  - The three +128-frame round trips (F05) all occurred in trials with a 256-frame start offset, which hints at the `startAt = calledAt` approximation.
- **Failure scenario:** M3 design (D1, D11) cites a cause that the later data do not support. The design advice, to schedule ahead, still holds.
- **Fix:**
  - Record the step-2 offset distribution.
  - Withdraw "points to the granularity …, not to timer lateness", or keep it only as "one of two candidates".
  - Note the possible `startAt` understatement in at-deadline mode. The judged deadline-referenced figure is unaffected.
- **Verification:** read the edited text against the JSON.

### M1-ipad-007-R18-F07 — Minor — the volume gate is satisfied by a stale value

- **Where:** `tools/ipad_bench/bench.js:172-183`; `index.html:34-39`.
- **Evidence:** `operatorNote()` reads the field before each click run and requires it to be non-empty. The field is never cleared or reconfirmed after a run. `show()` (`:277-284`) does not display the `operator` value that was saved.
- **Failure scenario:** the planned 16/16 → 12/16 → 8/16 series. The developer lowers the iPad volume but forgets to edit the field, and the run is saved as "16/16". This is the confusion the gate was added to stop (2026-12-01).
- **Fix:** clear the field after each click run, or require it to be re-entered or confirmed. Echo the saved `operator` in the result pane.
- **Verification:** by reading, or in Safari: a second run without retyping is refused.

### M1-ipad-007-R18-F08 — Minor — new behaviours without a guard

- **Where:** `onset.js:96` and `:371-374`; `bench_server.py:59-63`; `tests/test_bench_server.py:86-89`.
- **Evidence** (`r18\extra_reverts.py`; each MISSED revert leaves its suite passing):

  | Revert | Result |
  |---|---|
  | `noiseMaxFactor = 0` (the 1.5× max term removed) | MISSED |
  | `threshold_detector_found: 0` (the only test expects 0) | MISSED |
  | `server_sha256` computed at save time instead of at import (the property the packet and the code comment claim) | MISSED |
  | Refinement width ±1 | MISSED, low importance |
  | Stride 16 | MISSED, low importance |
  | k 6 → 3 | caught |
  | rms term removed | caught |
  | matched levels dropped on a miss | caught |
  | TLS close only on the success path | caught |

- **Failure scenario:** each MISSED revert would pass CI.
- **Fix:**
  - A test where the noise window has one isolated peak, so that only the max term rejects a search peak.
  - A cross-check test with both detectors finding the click.
  - A test that edits the server file on disk after import and expects the saved digest to stay at the import-time value.
- **Verification:** rerun the reverts.

### M1-ipad-007-R18-F09 — Minor — evidence identity of the step-2 files

- **Where:**
  - `packet.md:96` ("unchanged since they were saved") for the 11 step-2 files, for which no packet gives digests;
  - `bench_server.py:180` and `:80-88`. This part was already there before this checkpoint: page digests are computed from disk when a result is saved, not when the page was served.
- **Evidence:**
  - "Unchanged" cannot be checked for the 11 files.
  - `ipad_bench.md:176-177` and `:313-314` say the iPad "loaded exactly" the recorded page files. That holds only if no page file changed between page load and POST. The M1-ipad-007 edits began about 08:02Z, minutes after the last run at 07:59Z.
- **Failure scenario:** in a later session with the code edited mid-session, a result is attributed to page files the iPad never ran.
- **Fix:**
  - Put the 11 digests in the packet or the record. Mine are below.
  - Take page digests when the server starts, as for `SERVER_SHA256`, or have the page post back the digest of what it loaded.
- **Digests at review time** (SHA-256, `validation/ipad_runs/20261201T…`):

  | File | SHA-256 |
  |---|---|
  | `071603Z-ipad_capture` | `04890e2d7ddd2502840bad0f694c707bcb6e3be10b2bafef957a89c119e93611` |
  | `074912Z-ipad_clicks_scheduled` | `13073b68610bef6646a4981e72f098830697be80d91958c7e757f900937e4eb6` |
  | `075005Z-ipad_clicks_at_deadline` | `8e30ae64ef1aa9b3c5b9a035f4ca29064c71432f1db90e559fba83a991cb2230` |
  | `075335Z-ipad_clicks_scheduled` | `95681ca4d9edf387d800913bbf0b22b76b8322acf0b46d9de0ecf979f9d06965` |
  | `075358Z-ipad_clicks_at_deadline` | `5c5ea292c198a8abc2bf8a2ca89b6b8af82a0ad60c1600bcf2796e80ad500999` |
  | `075539Z-ipad_clicks_scheduled` | `98fd7acce62f98e727d9467c0bc09d97ae107b6c0d73fc4281818a2c189d8814` |
  | `075605Z-ipad_clicks_scheduled` | `f37b7642adbb384eb4065fc8e3b1ad4e3dcf45c4ed9f06d27e88b622e9535181` |
  | `075636Z-ipad_clicks_at_deadline` | `4ae3618a91fbe7a105f66fa82f1f7dd36b06fbeda8037d9a51085fe4b790aac4` |
  | `075754Z-ipad_clicks_scheduled` | `1d3e185a0534b80500565430d1812b6a9b02338524ad6bf20296ea1332ff97ec` |
  | `075846Z-ipad_clicks_scheduled` | `a9206f35ff360aad906b53e2130ce77b3aa672f4e0879d184336df9f3335111a` |
  | `075907Z-ipad_clicks_at_deadline` | `caf81b91a5b3f0c912582da73fadf8cb79ba97e059dae6baae3a059a144c1cc2` |

## Open research decisions / evidence gaps

- **The matched filter on the iPad: NOT_RUN.** Everything said here about its sensitivity, false detections and reflections is simulation. That includes the room-noise spectrum, whether noise is stationary in the room, and the reflections at the iPad's position.
- **Analysis time on the iPad:** estimated, not measured.
- **Safari's `noiseSuppression` and `autoGainControl`:** not reported, so still unknown. Automatic gain would create exactly the level change between windows that F02 describes.
- **Output delay alone** is still unmeasured (R17-F05). It gates recall time zero and M4.
- **The 100 ms target** is a candidate, not research-approved.

## Verdict

**NEEDS_FIXES.**

- **What is ready.** The detector change, the page gate, the server changes and the R17-F02/F03/F05..F08 fixes are sound for synthetic work:
  - all tests pass;
  - all 62 listed reverts fail;
  - every step-2 table figure matches its JSON;
  - the safety rules are intact.
- **Why it does not pass.** One Major blocks the record part of the scope. The record states the matched filter's simulated sensitivity at the wrong noise level, and the simulation cannot be reproduced from the repository (F01). Readiness question 3 asks exactly this. The fix is small: relabel or rerun, and commit the script or its exact command.
- **The eight Minors** (F02–F09) should be fixed or deferred with an owner. F02 and F07 are worth fixing before the volume series, which is the next use of both.
- **What this verdict does not cover:**
  - the matched filter's behaviour on the device;
  - the page in Safari;
  - any acoustic claim beyond the 11 JSON files;
  - participant use.
