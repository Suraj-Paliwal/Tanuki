# Goldfish review — M1-ipad-007 / fix-verification / R19 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `packet-round-2.md`, then `packet.md`, R18's report and `resolution.md`, as a fix-verification review is allowed to.
- **Snapshot:** `reviews/M1-ipad-007/packet-round-2.md`, base `e446b0c` plus an uncommitted working tree.
  - All 10 packet digests matched with `sha256sum` at the start and again at the end. The snapshot is **unchanged**.
  - `capture-processor.js` is still `13703128…`.
  - The 11 step-2 run files match the digests now in `validation/ipad_bench.md` and in R18-F09.
  - `git status --short` was the same at the end as at the start.
- **Stage and lenses:** fix verification of R18-F01 to F09. Lenses: M1 audio feasibility (the detector), evidence identity, and the record. I answer the packet's five readiness questions below.
- **Files inspected:**
  - `src/bench/onset.js` (all of it)
  - `tools/bench_sim.mjs`
  - `tools/ipad_bench/bench.js`, `index.html` (diff and the relevant parts)
  - `tools/bench_server.py` (diff and `_send`)
  - `tests/test_bench_onset.mjs` (the new tests), `tests/test_bench_server.py` (the digest tests)
  - `validation/ipad_bench.md` (diff), `DEVELOPMENT_STATUS.md` (active checkpoint and M1 row), `README.md` (diff), `reviews/INDEX.md` (diff)
  - all 15 files in `validation/ipad_runs/`
- **Executed.** Everything ran in a copy of the project under `…\scratchpad\r19\proj`, with `PYTHONDONTWRITEBYTECODE=1`. Network use was loopback only. No audio device was opened, and the web was not used.
  - `python -m unittest discover -s tests -p "test_*.py"`: **255 OK** (Python 3.13.9).
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **78 pass, 0 fail** (Node v24.14.0).
  - `node --check` on `bench.js` and `bench_sim.mjs`: both parse.
  - `node tools/bench_sim.mjs`: 38 s. Every table row is **byte-identical** to the rows in `validation/ipad_bench.md:435-474` (checked with `diff`).
  - The revert script `reverts_bench.py`, unchanged except that `SRC` points at my copy (`r19\reverts_r19.py`), plus 10 reverts of my own:
    - **69 of the packet's 70 failed.** "server: overwrites same-second results" passed once in the full run. Run alone it failed 8 of 8 times, so the guard depends on timing (F05).
    - Of my 10 reverts, 7 were caught and 3 missed. One miss matters (F05). The other two are redundant code, explained under Q1.
  - My own simulations: `r19\sims\rms.mjs`, `r19sim.mjs` (coloured noise, slow-rising click) and `tone.mjs`.
- **NOT_RUN:**
  - anything on the iPad;
  - the page in Safari. The volume-box behaviour was checked by reading only;
  - the matched filter against the real step-2 captures. The JSON files hold no samples and no matched-filter fields.

## My understanding

The bench plays a 2 kHz, 20 ms click on the iPad and finds it in the iPad's own microphone capture, on one `AudioContext` clock. A quadrature matched filter decides whether the click is present. Its peak must clear a criterion based on the noise window, and since round 1 it must also clear a shape test: a correlation coefficient of at least 0.3. Where the click starts depends on the two detectors:

- if the threshold detector also finds the click within 3 ms, its leading edge is the onset;
- if only the matched filter finds it, the matched filter's lag is the onset;
- if both find it more than 3 ms apart, the trial is set aside and the run cannot PASS.

The record must reproduce its simulated tables from a committed script and state their limits honestly. The page now clears the volume box after a click run and shows the noted volume. The server records the digest it started with and the digest of each page file as it serves it.

## Answers to the readiness questions

**Q1. Is each R18 finding fixed by its stated mechanism, and does each guard fail on revert?**

| R18 ID | Fixed? | Revert evidence and notes |
|---|---|---|
| F01 (Major) | **Yes** | `tools/bench_sim.mjs` is in the project, and its output matches the record exactly. The noise is true-RMS Gaussian: RMS 0.9992–1.0014, kurtosis 2.99–3.01, lag autocorrelation below 0.002 over 5 seeds (`rms.mjs`). Each row has 100 trials, and the pure-noise rows cover the table's noise levels. |
| F02 | Yes, with the stated limit | The coherence, floor and noise-maximum reverts fail. The shape test has a new weakness in coloured noise (F01 below). |
| F03 | Yes, as designed | The "leading edge not preferred" and "disagreement not set aside" reverts fail. The rule's premise does not hold for a slow-rising click near the threshold floor (F02 below). |
| F04 | Yes | `ipad_bench.md:45-58` now gives the upper-bound reading first, and the second reading as conditional. The status row no longer generalises the interruption. |
| F05 | Mostly | "Reported" labels, the separate 30 s and 300 s descriptions, and 127–134 frames are all correct. I recomputed 134, 127 and 128 frames. One unlabelled report remains (F03 below). |
| F06 | Yes | I recomputed the start-offset table from the JSON, and it matches exactly. Every scheduled run had offset 0. |
| F07 | Click runs only | `bench.js:241` and `:278-284`. A capture run does not clear the box (F04 below). |
| F08 | Yes | All three new guards fail on revert. |
| F09 | Yes | The 11 digests are in the record and match. The "served digests not recorded" revert fails, and so does my revert that swaps the served digest for the on-disk digest. One limit: the `served` map lasts the whole server session, and the last file served wins. With a single iPad and `Cache-Control: no-store` (`bench_server.py:112`), that is what the iPad loaded. A second client loading a file after an edit would overwrite it. |

My extra reverts:

- **Caught:**
  - `AGREE_MS` set to 30 or to 0.5;
  - `MIN_COHERENCE` set to 0.7 or to 0.1;
  - the safety rules skipped for leading-edge onsets;
  - `onset_methods` dropped;
  - the served digest replaced by the on-disk digest.
- **Missed:**
  - `CRITERION_FLOOR` set to 1e-12 (F05).
  - `!disagree` removed from `distStatus`. This term is redundant, because every disagreeing trial is already a suspect. It is not a gap.
  - The threshold onset stored for a disagreeing trial. Such a trial is never kept, so this changes only the recorded `onset` value of a set-aside trial.

**Q2. The detector changes: a false FAIL in a healthy run, or a path to a false PASS?**

- **Shape test (0.3). Yes, it can reject a real click at a level the volume series may produce.**
  - The coefficient divides the matched-filter output by the **broadband** energy of the segment (`onset.js:139-143`). Low-frequency room noise therefore lowers it, although the matched filter ignores that noise.
  - **Hum** (50 + 150 Hz) at −50.5 dBFS RMS with a −60 dBFS click: all 60 trials were rejected as `not_click_shaped`, and none fell below the criterion.
  - **Brown noise** at the same RMS: 46 of 60 were rejected by shape.
  - **White noise** at the same RMS: 16 were rejected by shape and 43 by the criterion.

  The test errs towards FAIL, never towards a false PASS, and each trial records `rejected` and `coherence`, so the cause can be diagnosed (F01).
- **Leading-edge rule.**
  - **Early transient.** Yes, by design. A transient that the threshold detector catches up to 3 ms before the matched filter's lag becomes the onset. Neither `before_clip_body` nor `early_outlier` (15 ms) can see an error that small. The path to a false PASS is therefore bounded at about 3 ms per affected trial. It needs a transient that passes the threshold detector's 8× / floor and sustain tests within 3 ms before the click, in enough trials to move the p95. Against the measured 77–85 ms and the 100 ms candidate target, I do not count this as a finding.
  - **Late bias, which matters more.** Near the threshold detector's floor, its crossing comes **late** on a real, slowly rising click, and the rule then prefers that later point (F02).
    - **Real data, `075846`.** The threshold onsets were 87.40, 87.69, 88.52, 88.52, 88.54, 88.56, 92.31 and 93.56 ms from the start, against the 87.25 ms cluster of the loud runs. They came closer to the cluster as the reported volume rose.
    - **Simulation.** A click shaped by a Q-8 resonator at −40 dBFS gave leading-edge onsets 2.58–3.58 ms late, all kept, and the run PASSed.
- **Set-aside rule.** It cannot produce a false PASS: a disagreeing trial is a suspect, which forces INCONCLUSIVE. It can turn a healthy run into INCONCLUSIVE (INCOMPLETE), not FAIL:
  - In the simulation, a loud click with a 1.0× reflection at 12.1 ms had 87 of 100 trials set aside. The record says so.
  - In the real data, `075605`'s 55.25 ms transient would still be set aside, now as `methods_disagree`, as before.
  - The other weak-run detections (`075754` at 101.8 ms, `075907` at 124.9 ms) cannot be re-judged without samples.

**Q3. The simulation.**

- **The script reproduces the tables.** All 3 tables match row for row.
- **The noise is at the stated RMS**, as shown under Q1.
- **The 2.1 kHz limit is honest in substance.** One detail is wrong: at −40 dBFS, "all such trials were set aside" is not what happened. Of the 100 trials, 55 were set aside and 45 were rejected by shape (F03).
- **The reflection bias of a matched-filter-only onset is stated honestly,** including −11 to +16 ms for an equal, opposite-phase reflection, and is labelled as non-physical for the iPad's own path.
- **"The leading edge stays exact" holds only for the simulation's instant-rise click** (F02).
- **The sensitivity summary is conservative.** "Down to about 10 dB above the noise RMS": the table shows 100 of 100 found at 0 dB (peak equal to RMS). Timing is "well under 1 ms" only from about +10 dB.

**Q4. The record.**

- **Start-offset table:** correct against the JSON.
- **The 11 digests:** correct.
- **The step-2 table's "reported" labels:** correct.
- **Figures I recomputed exactly:**
  - the 87.2–87.4 ms cluster;
  - 55.3 ms;
  - 89.9–90.1 ms;
  - 101.8 and 124.9 ms;
  - 1, 8 and 1 of 20.
- **Remaining wording issues** are in F03.

**Q5. Regression.**

- 255 Python and 78 JS tests pass.
- Every earlier revert fails, except the timing-dependent same-second guard. It failed 8 of 8 times when run alone (F05).
- The safety rules apply to both onset methods. My revert that skips them for leading-edge onsets is caught.

## Findings

### M1-ipad-007-R19-F01 — Minor — the shape test is normalised by broadband energy, so low-frequency room noise rejects clicks that the matched filter detects

- **Where:**
  - `src/bench/onset.js:139-143`, the coefficient computed over the raw segment;
  - `onset.js:47-51`, which claims "a click near the detection limit stays above it";
  - `validation/ipad_bench.md:408-411` and `:433`;
  - `tools/bench_sim.mjs:84-91`, which uses white noise only.
- **Requirement:** packet round 2, Q2 (no false FAIL in a healthy run), and an honest statement of the detector's limits.
- **Evidence** (`r19\sims\r19sim.mjs colour`, 3 seeds × 20 trials, same harness as `bench_sim.mjs`). All rows have noise at −50.5 dBFS RMS and a −60 dBFS click:

  | Noise | Rejected `not_click_shaped` | Below criterion | Kept |
  |---|---|---|---|
  | white | 16 | 43 | 1 |
  | brown | 46 | 0 | 14 |
  | hum (50 + 150 Hz) | 60 | 0 | 0 |

  - The median coherence was about 0.21–0.22 in every case. In hum the matched filter clears its criterion every time, and the shape test alone discards the click.
  - The real step-2 noise level is known only as an upper bound: every threshold was at the floor, so the broadband noise RMS was at most −59 dBFS. Its spectrum is unknown.
- **Failure scenario.** The planned 8/16 run is made in a room with HVAC rumble or mains hum.
  - The matched filter clears its criterion, but every trial is rejected as `not_click_shaped`.
  - The run FAILs, and "the click is lost at 8/16" is read as the iPad's output limit. The real limit is the normalisation.
  - It errs towards FAIL, and the per-trial `rejected` and `coherence` fields make it diagnosable.
- **Proposed fix:**
  - Compute the coherence over a band-limited copy of the segment, for example a 1–3 kHz band-pass, or high-pass the capture once before both detectors.
  - Add coloured-noise and hum rows to `bench_sim.mjs`.
  - Qualify the "stays above it" claim.
- **Verification:** a hum or brown-noise case at −50 dBFS with a −60 dBFS click is found; the louder-noise, knock and tone rows stay as they are.
- **Scope blocked:** none for synthetic work. Worth fixing before the volume series.

### M1-ipad-007-R19-F02 — Minor — the leading edge is late near the threshold floor, so the "agree within 3 ms, take the leading edge" rule biases onsets late as the level falls

- **Where:**
  - `onset.js:18-22` and `:381-391`;
  - `validation/ipad_bench.md:400-404` ("A first arrival cannot be made early…"), `:492` ("The leading edge stays exact") and `:506-508` (the plan to compare full-volume leading edges with lower-volume matched-filter onsets).
- **Requirement:** packet round 2, Q2 (leading-edge rule); R18-F03's aim of an onset that reflections cannot move.
- **Evidence:**
  - **Real data, `20261201T075846Z-ipad_clicks_scheduled.json`.** The 8 threshold-detector onsets, in trial order 6, 9 and 11–16, were 93.56, 92.31, 88.54, 88.52, 87.69, 87.40, 88.52 and 88.56 ms from the start. The loud runs' cluster is 87.25 ms. These onsets are 0.15–6.3 ms late, and closer to the cluster in the later trials, which fits the developer's report that the volume rose during the run.
  - **Simulation** (`r19sim.mjs rise`; white noise 0.0003). The click went through a 2 kHz resonator, a stand-in for a band-limited speaker:

    | Resonator Q | Click level | Leading-edge error | Kept as leading edge |
    |---|---|---|---|
    | 8 | −20 dBFS | 0.08–0.10 ms | |
    | 8 | −38.4 dBFS | 1.58–2.10 ms | |
    | 8 | −40 dBFS | 2.58–3.58 ms | all 60; PASS |
    | 4 | −40 dBFS | 1.33–1.85 ms | |

  - The record's own table shows the start of this effect with the ideal click: at −40 dBFS the error range is up to 0.25 ms.
- **Failure scenario.** In the volume series, a level just above the −41 dBFS floor (perhaps 12/16) gets leading-edge onsets up to about 3 ms late. Those beyond 3 ms are set aside, which makes a healthy run INCONCLUSIVE. Lower levels switch to matched-filter onsets.
  - The level-dependent shift that results would be read as the matched filter's bias (`:506-508`), or as a volume effect on latency.
  - The direction is late, towards FAIL, so there is no false PASS.
- **Proposed fix:**
  - Take the leading edge only when the threshold margin is large, for example `peak_margin_db` of 10–12 dB or more, and otherwise use the matched filter.
  - Or walk the crossing back to where the rectified envelope first leaves the noise.
  - Add a slow-rise test, and reword `:492` and `:506-508`. The per-trial `threshold_onset` against `matched.onset` at full volume already measures the matched filter's bias directly within each trial.
- **Verification:** a Q-8 click at −40 dBFS is timed within 0.5 ms, and the rule's revert fails it.

### M1-ipad-007-R19-F03 — Minor — the record and status still have small inaccuracies

- **Where and evidence:**
  - **The tone row.** `validation/ipad_bench.md:485-486` and `tools/bench_sim.mjs:113-115` say that at −40 dBFS the threshold detector "fired and disagreed, so all such trials were set aside". In fact 55 of 100 were set aside (`methods_disagree`) and 45 were rejected `not_click_shaped`, with the same seeds and setup (`r19\sims\tone.mjs`). The outcome, 0 kept, is right; the mechanism is not.
  - **An unlabelled report.** `ipad_bench.md:271` says "30.0 s untouched, with Auto-Lock set to Never", and `DEVELOPMENT_STATUS.md:131` says "(Auto-Lock Never)". `065113Z` records neither, so both are the developer's report and should say so. This is the same class as R18-F05.
  - **A stale status line.** `DEVELOPMENT_STATUS.md:110-111` still says "The matched filter is now the onset method", which `:121` and the code have superseded. The onset is the leading edge when both detectors agree.
  - **The tables do not render.** The simulation tables at `ipad_bench.md:436`, `:451` and `:464` have no `|---|` separator row, and the header cell `|err| p95 ms` contains literal pipes. In rendered Markdown they come out as paragraphs or with misaligned columns.
- **Failure scenario:** a reader takes the tone result as proof that disagreement alone handles near-pitch tones, or takes Auto-Lock "Never" as recorded data.
- **Proposed fix:** correct the tone sentence and the script comment, label the Auto-Lock condition as reported, update `:110-111`, add separator rows, and escape or rename the `|err|` header.
- **Verification:** re-read; rerun the tone case.

### M1-ipad-007-R19-F04 — Minor — a capture run keeps the volume box filled, so a stale value can still reach a click run

- **Where:** `tools/ipad_bench/bench.js:265` (the capture reads `operatorNote()`), `:272-273` (no `clearVolume()`) and `:278-280`; `index.html:38-39` ("the box empties after each run").
- **Requirement:** R18-F07, that a stale volume must not be saved by accident.
- **Failure scenario.** The developer types "12/16", runs **Capture**, then lowers the volume to 8/16 and runs **Clicks**. The box still says 12/16, so the click run is saved as 12/16.
- **Proposed fix:** clear the box after a capture run too, or make the page text say "after each click run".
- **Verification:** by reading, or in Safari.

### M1-ipad-007-R19-F05 — Minor — two guards do not guard reliably

- **Where:**
  - `tests/test_bench_onset.mjs:475-481`, the floor test;
  - `tests/test_bench_server.py:93-96`, the same-second test.
- **Evidence:**
  - **The floor test.** Setting `CRITERION_FLOOR` to 1e-12 leaves the suite passing. The test compares `mf.criterion` with the imported constant, and the lone 1e-7 sample is rejected anyway by the shape test, whose coherence is about 1/√960 ≈ 0.03. So the floor itself is unguarded.
  - **The same-second test.** The revert "overwrites same-second results" passed once in my full revert run, so the packet's "70 of 70" was 69 of 70 here. Run alone it failed 8 of 8 times. The test assumes two POSTs land in the same wall-clock second, and they need not.
- **Failure scenario:** a future change to the floor, or to the unique-name loop, passes CI some or all of the time.
- **Proposed fix:**
  - Assert the floor's value, or use a case where only the floor rejects. For example, a click-shaped burst of 1e-9 amplitude over exact zeros: it passes the shape test, but its envelope is below 1e-5.
  - Patch `dt.datetime.now` in the server test so that both saves share one second.
- **Verification:** rerun both reverts several times; each must fail every time.

## Open research decisions / evidence gaps

- **The matched filter, the shape test and the leading-edge rule on the iPad: NOT_RUN.** Everything above about them is simulation, except the threshold-onset lateness taken from `075846`. The room noise spectrum is unknown, and it decides F01.
- **Safari's `noiseSuppression` and `autoGainControl`** are still not reported. Automatic gain would change levels between the noise and search windows.
- **Output delay alone** is still unmeasured (R17-F05). It gates recall time zero and M4.
- **The 100 ms target** is a candidate, not research-approved.
- **Page logic** (volume gate, clearing, display) is verified by reading only.

## Verdict

**PASS_FOR_SCOPE** for the round-2 fix verification of R18-F01 to F09, on this snapshot.

- **What passes:**
  - R18's one Major, F01, is fixed: the committed script reproduces the record's tables exactly, at a verified true RMS.
  - The eight Minors are fixed by their stated mechanisms.
  - Tests pass, and every listed revert fails, except one timing-dependent guard.
  - No new Blocker or Major was found.
- **The five new Minors** should be fixed or deferred with an owner. F01 (coloured noise and the shape test) and F02 (leading-edge lateness near the floor) bear directly on the planned volume series, and I recommend fixing them before it. Both err towards FAIL or INCONCLUSIVE, not towards a false PASS, and both are visible in the per-trial fields.
- **What this verdict does not cover:**
  - the detector's behaviour on the iPad;
  - the page in Safari;
  - any acoustic claim beyond the 15 JSON files;
  - participant use.
