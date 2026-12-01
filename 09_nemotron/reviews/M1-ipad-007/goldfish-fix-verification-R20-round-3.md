# Goldfish review — M1-ipad-007 / fix-verification / R20 / round 3

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md` and `packet-round-3.md`, then `packet.md`, `packet-round-2.md`, R19's report and `resolution.md`, as a fix-verification review may. I did not open R18's report beyond what R19 and the resolution quote.
- **Snapshot:** `reviews/M1-ipad-007/packet-round-3.md`, base `e446b0c` plus an uncommitted working tree.
  - All 10 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `tools/ipad_bench/capture-processor.js` is still `13703128…`.
  - `git status --short` was the same at the end as at the start.
- **Stage and lenses:** fix verification of R19-F01..F05, plus the packet's four readiness questions. Lenses: M1 audio feasibility (the detector's onset rules), verification guards, and the record's honesty.
- **Files inspected:**
  - `src/bench/onset.js` (all of it)
  - `tools/bench_sim.mjs` (all of it)
  - `tests/test_bench_onset.mjs` (the R18 and R19 tests), `tests/test_bench_server.py` (the same-second test)
  - `tools/ipad_bench/bench.js` (`operatorNote`, `runClicks`, `runCapture`, `clearVolume`, `post`, the `getUserMedia` constraints), `index.html` (the volume text)
  - `tools/bench_server.py` (`_now` and the save path)
  - `validation/ipad_bench.md:395-546`, `DEVELOPMENT_STATUS.md:100-145`, the `README.md` and `reviews/INDEX.md` diffs
- **Executed.** Everything ran in a copy of the project under `…\scratchpad\r20\proj`, with `PYTHONDONTWRITEBYTECODE=1`. Network use was loopback only (the server tests). No audio device was opened, and the web was not used.
  - `python -m unittest discover -s tests -p "test_*.py"`: **255 OK** (Python 3.13).
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **83 pass, 0 fail** (Node v24.14.0); 49 of them in `test_bench_onset.mjs`.
  - `node --check` on `bench.js` and `bench_sim.mjs`: both parse.
  - `node tools/bench_sim.mjs`: 38 s. All 43 table lines it prints appear verbatim in `validation/ipad_bench.md:451-499`, and no printed line is missing from the record.
  - The packet's revert script, copied to `r20\reverts_r20.py` with `SRC` pointed at my copy and its work directory moved to `r20\revb`: **75 of 75 fail** (baseline passes; every listed revert makes its suite fail, including both R19-F05 guards and the three R19-F01/F02 reverts; the TLS accept-thread revert by timeout, as before).
  - 12 reverts of my own (`reverts_r20.py --r20`): 3 caught, 9 missed. See Q1 and F03.
  - My own simulations, in `r20\sims\`: `q2.mjs` (speaker, clipping, room), `q2b.mjs` (carrier phase and resonators near the floor), `cohclaim.mjs` (the coherence figures), `tone.mjs`, `antiphase.mjs`, `reflsweep.mjs` and `earlysweep.mjs` (reflections), and `margin.mjs` (threshold margins). `earlysweep.mjs` was also run against `r20\oldrule\`, a copy of `onset.js` with only `LEADING_EDGE_LATE_MS` set to 3.0, which is the round-2 rule.
- **NOT_RUN:**
  - anything on the iPad;
  - the page in Safari. The volume-box change was checked by reading only;
  - the detector against real step-2 samples, which were never saved.

## My understanding

The bench plays a 2 kHz, 20 ms click on the iPad and finds it in the iPad's own microphone capture, on one `AudioContext` clock. A quadrature matched filter decides whether the click is there: its peak must clear a noise-based criterion, and its match must be click-shaped, which now means a coherence of at least 0.7 against the window's energy after a 2 kHz band-pass (Q 2). Where the click starts depends on both detectors. If the threshold detector also fires within 3 ms and its crossing is no more than 0.5 ms after the matched filter's point, the crossing (the leading edge) is the onset. If it fires within 3 ms but more than 0.5 ms later, the matched filter's point is the onset. If only the matched filter finds it, its point is the onset. If they differ by more than 3 ms, the trial is set aside and the run cannot PASS. The figure is meant to be an upper bound on playback-onset delay, so an onset placed early is the error that matters most.

## Answers to the readiness questions

### Q1. Are R19-F01..F05 fixed by the stated mechanisms, and does each guard fail on revert?

| R19 ID | Fixed? | Evidence |
|---|---|---|
| F01 (shape test against broadband energy) | **Yes** | `onset.js:105-120, 167-173`: the coherence is now measured against `bandEnergy`. My hum and coloured-noise reproduction is in the hum row of `bench_sim.mjs` (100/100 found) and in `cohclaim.mjs` (800 clicks at −60 dBFS in −60 dBFS noise plus hum: coherence 0.912–0.975, none rejected). The revert "shape test over the whole band" is in the packet's list. The value 0.7 and the band centre are not pinned by any test (F03). |
| F02 (late leading edge near the floor) | **Yes for the case it names; it adds a new error** | `onset.js:418-428`. R19's own case, a 2 kHz Q-8 resonator at −40 dBFS, gave leading-edge onsets 2.58–3.58 ms late. It now gives matched-filter onsets 0.94–1.19 ms late (`q2b.mjs`), about the resonator's own group delay at 2 kHz (2Q/ω₀ ≈ 1.27 ms). But the same rule discards an exact leading edge when the matched filter's point is early, not when the crossing is late, so a loud click with a strong reflection is now timed up to 2.5 ms early (F01). |
| F03 (record wording) | **Mostly** | The tone sentence, the script comment and the table separators are fixed, and the 30 s capture is labelled "reported" in `ipad_bench.md:271`. `DEVELOPMENT_STATUS.md:139` still says "(Auto-Lock Never)" without "reported" (F02). The status line on the onset method is fixed (`DEVELOPMENT_STATUS.md:116-119`). |
| F04 (capture run keeps the volume) | **Yes, by reading** | `bench.js:273` calls `clearVolume()` after a capture; `index.html:38-39` says "empties after every run". `post()` catches its own errors (`bench.js:123-132`), so a failed save does not skip the clear. |
| F05 (two unreliable guards) | **Yes** | The floor test now uses a 1e-8 click in exact silence and also asserts `CRITERION_FLOOR >= 1e-6` (`test_bench_onset.mjs:600-608`). The save time comes from `_now()` (`bench_server.py:91-93, 187`), and the test patches it (`test_bench_server.py:93-101`). Both reverts are in the packet's list; see the revert result above. |

My 12 extra reverts:

- **Caught (3):** `LEADING_EDGE_LATE_MS` set to 3.0; `SHAPE_BAND_Q` set to 20; `threshold_late_ms` not recorded.
- **Missed (9):**
  - `LEADING_EDGE_LATE_MS` set to 1.5, or to 0;
  - `MIN_COHERENCE` set to 0.5, or to 0.95;
  - `SHAPE_BAND_Q` set to 0.5;
  - the band-pass centred at 1 kHz instead of the click frequency;
  - the band-pass not given its 480-sample lead-in;
  - the coherence cap at 1 removed. This one changes no decision, so it is not a gap;
  - late-crossing trials marked `methods_disagree`, which sets every one of them aside. The slow-rise test checks the onset method and value but not that the trial is kept.

The other eight are gaps (F03).

### Q2. The new detector rules: a false FAIL in a healthy run, or a path to a false PASS?

**Could 0.7 reject real iPad clicks?** Not in any case I could construct. The capture constraints switch off echo cancellation, noise suppression and automatic gain (`bench.js:63-64`), so Safari's voice processing should not reshape the click. Whether Safari honours that is still unreported (R19's open gap). In `q2.mjs` (noise −70.5 dBFS, 3 seeds × 20 trials per row):

| Distortion | Lowest coherence |
|---|---|
| Speaker as a band-pass at 0.8–3 kHz, Q 2–20, at −20 and −50 dBFS | 0.99 |
| Peaking EQ ±12–15 dB at 1–3.5 kHz | 0.99 |
| Hard clipping, drive 1.5× to 30× | 0.97 |
| Diffuse room tail, RT60 0.3–0.6 s, direct-to-reverberant ratio +20 to −3 dB | 0.92 |
| Q-8 resonance, 3× clipping and a room at +3 dB DRR, together | 0.98 |
| White noise at the click's level (`cohclaim.mjs`, 800 trials) | 0.913 |

So the shape test is not the weak point for real clicks.

- **The real risk is a strong early reflection.** A loud click with an equal anti-phase reflection 5 ms later scores 0.56–0.68, so every trial is rejected, the detection check fails, and the run verdict is **FAIL**, not INCONCLUSIVE (`antiphase.mjs`). In round 2 this case was set aside, which gives INCONCLUSIVE. `resolution.md` says it is "still not used", which is true, but the verdict is now harder.
- **When is that physical?** The record dismisses it as needing an inverted reflection (`ipad_bench.md:540-541`). But at 2 kHz an ordinary rigid reflection whose delay ends in a quarter period is in anti-phase with the carrier (for example, at 1.25, 2.25 or 5.25 ms). At gain 0.7 those still score 0.77–0.89 (`reflsweep.mjs`), so the reflection must be close to as strong as the direct sound before 0.7 rejects.

**Does the 0.5 ms rule misbehave when the crossing is legitimately within the first cycle?**

- **A wording point first.** A 2 kHz cycle is 0.5 ms, not 0.25 ms. Because the threshold detector uses |x|, it sees a peak every half-cycle (0.25 ms).
- **Phase-shifted arrivals** (`q2b.mjs`, carrier phase 0°, 45° and 90°, from −40.5 to −30 dBFS, noise 0.0003 and 0.001):
  - the crossing was 0–0.46 ms after the true onset, and the leading edge was used;
  - one trial crossed 0.52 ms late and switched to the matched filter, which was exact;
  - no trial was set aside or rejected.

  So within one cycle the rule behaves, and its error is late and at most 0.5 ms.
- **The flaw is elsewhere.** The rule measures the crossing against the matched filter's point, not against the true onset. "Crossing more than 0.5 ms after the matched filter" happens both when the crossing is late and when the matched filter's point is early. In the second case it throws away a correct leading edge for an early onset (F01).

**Is the cap at 1 hiding anything?**

- **For decisions, no.** Uncapped, clean clicks score 1.00–1.01 (`q2.mjs`, "raw" column): the band-pass's 0.3 ms rise slightly understates the in-band energy. The cap therefore changes no decision. Removing it fails no test, and that is correct.
- **It does hide one thing.** A mis-tuned band can let real clicks score far above 1. Centring the band at 1 kHz, for example, gives them about 3. The cap reports such a value as 1, and no test notices (F03). This is a maintenance blind spot, not a present defect.

**A path to a false PASS? Yes, a new bounded one (F01).**

- **Loud click.** At −30.5 dBFS, with a rigid reflection at gain 0.6–0.85 somewhere between 1 and 12 ms (`earlysweep.mjs`), the matched filter's point moves 0.6–2.5 ms **early**. The crossing stays exact, and the 0.5 ms rule then picks the early point. Every trial is shifted the same way, and the run verdict is PASS.
- **The round-2 rule** (`oldrule`) took the exact leading edge in every one of these cases.
- **Matched filter alone, weak click.** It is early by up to 2.27 ms with a rigid reflection at gain 0.5–0.7 (`reflsweep.mjs`). That contradicts the record's "mostly late".

The error is bounded by `AGREE_MS` (3 ms), against about 15 ms of headroom in the measured 77–85 ms.

### Q3. Simulation

- **Reproduction.** `node tools/bench_sim.mjs` reproduces every table line in the record exactly, including the hum and slow-rise rows.
- **Partial detection at −60 dBFS in −50.5 dBFS noise.** "19 of 100, up to 2.75 ms off" is right, and the range includes 1.54 ms early. "Such a run fails detection" is right: `detectStatus` requires every trial (`onset.js:455`). The preceding words "At the click's level … detection is partial" are wrong. At equal level (−50.5 in −50.5, −60 in −60) detection was 100/100. It is partial only about 9.5 dB below the noise (F02).
- **The ramped click, 1.2–1.5 ms late.** This is honest. The matched filter gave 1.19–1.21 ms at −38.4 dBFS, and the leading edge gave 1.23–1.48 ms at −30.5 dBFS. I reproduced the same lateness with resonators: Q 8 gives 0.94–1.25 ms and Q 4 gives 0.44–0.73 ms. "Late errors cannot make a run pass falsely" is true of late errors. It is not true of the rule as a whole (F01).
- **Five of 100 opposite-phase reflections kept, about 14 ms late.** The row shows 12.50–14.58 ms, so "about 14" is loose but acceptable. The record does not say that the other 95 trials are lost, so such a run FAILs detection and those 5 never enter a PASS. It also does not mention the loud-click row with the same reflection: 0 of 100 kept, all rejected by shape, and the run FAILs (F02).
- **The figures 0.93 and 0.50** (`onset.js:47-51`, `ipad_bench.md:413-417`) come from a 40-seed harness that is not in the project. Over 800 trials per case (`cohclaim.mjs`):
  - real clicks: minimum 0.913;
  - noise 3× louder: maximum 0.584;
  - knock: maximum 0.370;
  - 2.1 kHz tone: maximum 0.460.

  The margins round 0.7 still hold, but the stated extremes are a little optimistic and cannot be reproduced from the project (F02).
- **Tones.** A tone within 25 Hz of 2 kHz passes as a click 28 of 60 times, and a 2 kHz tone always does. That is inherent to any test of shape at the click frequency, not a defect.

### Q4. Regression

- 255 Python and 83 JS tests pass.
- The revert result is above.
- The safety rules (`at_window_start`, `before_clip_body`, `early_outlier`, `methods_disagree`, shortfall, coverage, basis) still apply to both onset methods (`onset.js:435-440, 465-499`), unchanged except for the new `threshold_late_ms` branch.
- R18-F09's served digests, R17-F06's server digest and the volume gate are unchanged apart from F04's clear.

## Findings

### M1-ipad-007-R20-F01 — Minor — the 0.5 ms rule cannot tell a late crossing from an early matched-filter point, so with a strong reflection it replaces an exact leading edge with an onset up to 2.5 ms early

- **Where:**
  - `src/bench/onset.js:57-61` and `:418-428`, the rule;
  - `onset.js:18-22`, which says reflections move the matched filter while the leading edge stands;
  - `validation/ipad_bench.md:425-426` ("A first arrival cannot be made early by reflections");
  - `ipad_bench.md:524-525` ("late errors cannot make a run pass falsely");
  - `ipad_bench.md:527` ("Reflections, loud click. The leading edge stays exact");
  - `ipad_bench.md:542` ("mostly late").
- **Requirement:** packet round 3, Q2 (no path to a false PASS); the onset figure as an upper bound on playback-onset delay (`ipad_bench.md` "What the click figure is"); R18-F03's aim that reflections cannot make the onset early.
- **Evidence:**
  - `r20\sims\earlysweep.mjs`: a −30.5 dBFS click, noise 0.001, one rigid (positive) reflection, delay swept 1–12 ms in 0.125 ms steps.

    | Reflection gain | Current rule: most negative kept error | Method | Verdict | Round-2 rule (late window = 3 ms) |
    |---|---|---|---|---|
    | 0.5 | 0.00 ms | leading edge | PASS | 0.00 ms |
    | 0.6 | −0.58 ms (4.25 ms delay) | matched filter | PASS | 0.00 ms |
    | 0.7 | −1.29 ms (2.75 ms delay) | matched filter | PASS | 0.00 ms |
    | 0.85 | −2.50 ms (5.25 ms delay) | matched filter | PASS | 0.00 ms |

  - The crossing itself was exact in each case. The matched filter's point moved early, because a carrier-anti-phase reflection cancels the late part of the body. The rule read that as "the threshold crossed late".
  - In `reflsweep.mjs`, the matched filter alone (a −50.5 dBFS click) was early by up to 2.27 ms with gain 0.5–0.7.
  - The record's reflection table uses only 5 ms (in phase at 2 kHz) and 12.1 ms. It therefore never shows this direction.
- **Failure scenario.**
  - In the volume series, the iPad's speaker-to-microphone path includes a strong reflection: for example, the iPad stands near a wall or a monitor, and the direct path is shadowed by the case.
  - At full volume, the run reports matched-filter onsets 1–2.5 ms earlier than the true first arrival, with verdict PASS.
  - The record says the leading edge is exact at that level, so the figure is taken as an upper bound when it is not.
  - The size is bounded by `AGREE_MS` (3 ms). It matters only if a p95 lands within about 3 ms of the target, and the iPad figures so far are 15 ms or more below it. Hence Minor. But it is the one false-PASS-direction path I found, and the round-3 fix introduced it.
- **Proposed fix:**
  - Apply the late rule only when the crossing really is near the threshold detector's floor. For example, take the matched filter's point only when `levels.peak_margin_db` is small (where the late rule rightly fired in my simulations, `peak_margin_db` was 1.2–3.0 dB; in the loud reflection cases it was 10.6–11.1 dB, measured with `r20\sims\margin.mjs`). Otherwise keep the leading edge.
  - Or test whether there is in-band signal between the matched filter's point and the crossing, and keep the crossing if there is none.
  - Correct the four record and comment statements. Add rigid reflections at quarter-period delays (for example 2.25 and 5.25 ms, gain 0.7) to `bench_sim.mjs`.
- **Verification:**
  - A loud click with a +0.7 reflection at 2.75 ms or 5.25 ms gives exact leading-edge onsets.
  - The existing slow-rise test still passes.
  - Reverting the margin condition fails the new test.
- **Scope blocked:** none for synthetic work. It should be settled before full-volume leading-edge figures are compared with lower-volume matched-filter figures to measure the matched filter's bias (`ipad_bench.md:544-546`): this error changes exactly that comparison.

### M1-ipad-007-R20-F02 — Minor — the record still has small inaccuracies, and its coherence figures cannot be reproduced from the project

- **Where and evidence:**
  - **Partial detection.** `validation/ipad_bench.md:505` says "At the click's level or below the noise, detection is partial". The table rows it summarises (`:459-463`) show 100/100 at equal level. Detection is partial only for a click 9.5 dB below the noise (`:464`).
  - **A loud-click row the prose omits.** `:527-529` describes loud clicks with reflections as "leading edge stays exact … set aside rather than mis-timed". It omits row `:492`: an equal anti-phase reflection gives 0 of 100 kept, all rejected by shape, so the run FAILs. The weak-click line `:538` does not say that the 5 kept trials sit in a run that FAILs detection. At 2 kHz, "opposite phase" also does not require an inverted reflection: any rigid reflection at a delay ending in a quarter period, such as 5.25 ms, is in anti-phase, so `:540-541` dismisses it on the wrong ground. Its strength is the right ground.
  - **Coherence figures.** `src/bench/onset.js:47-51` and `ipad_bench.md:413-417` give "0.93 or more" for clicks and "at most 0.50" for noise, a knock and a tone, "measured over 40 seeds". No script in the project produces them. Over 800 trials per case with the `bench_sim.mjs` setup (`r20\sims\cohclaim.mjs`), clicks went as low as 0.913 and noise 3× louder as high as 0.584.
  - **R19-F03 leftover.** `DEVELOPMENT_STATUS.md:139` still says "(Auto-Lock Never)" as data. The next phrase on the same line labels Guided Access as "reported". `ipad_bench.md:271` was fixed.
  - **The packet** calls 0.25 ms "the first cycle" at 2 kHz. A cycle is 0.5 ms. This is packet wording only.
- **Failure scenario:**
  - a reader takes a click at the noise level as only partly detectable;
  - a reader treats a FAILed run as a lost click when a strong reflection spoiled the shape;
  - a later reviewer cannot recheck 0.93 or 0.50.
- **Proposed fix:**
  - Reword `:505`.
  - Add the loud anti-phase row and the "run fails detection" consequence to the prose, and give strength, not polarity, as the reason it is unlikely.
  - Have `bench_sim.mjs` print coherence minimum and maximum per row, and quote those figures.
  - Label Auto-Lock as reported in `DEVELOPMENT_STATUS.md:139`.
- **Verification:** re-read, and rerun `bench_sim.mjs`.

### M1-ipad-007-R20-F03 — Minor — the new rules' parameters are not pinned by tests

- **Where:** `tests/test_bench_onset.mjs:555-608` against `onset.js:52, 61, 66, 107-108`.
- **Evidence** (`r20\reverts_r20.py --r20`; all 49 JS tests still pass under each):
  - `MIN_COHERENCE` 0.5 or 0.95. At 0.95, real clicks at the noise level (coherence 0.91–0.97) would start to be rejected, which is a false FAIL. At 0.5, the 3×-noise case (up to 0.584) comes within reach.
  - The band centred at 1 kHz. Real clicks then score about 3, and the cap reports 1.
  - `SHAPE_BAND_Q` 0.5, or the band filter's lead-in removed.
  - `LEADING_EDGE_LATE_MS` 1.5 or 0.
  - Late-crossing trials all set aside. The slow-rise test never checks that the trial is kept or that the run can PASS.

  The tone and 3×-noise tests score 0.21 and below 0.6, and the hum test about 1.0, so anything between them passes.
- **Failure scenario:** a later tuning change moves the threshold to 0.95 or detunes the band. CI stays green, and the volume series FAILs healthy runs, or the shape test quietly stops discriminating.
- **Proposed fix:**
  - Add a boundary pair: a click at the noise level (coherence about 0.91) must be kept, and noise 3× louder at a fixed seed (coherence above 0.5) must be rejected.
  - Assert that a clean click's uncapped in-band ratio is within 0.95–1.05. That catches a detuned band.
  - In the slow-rise test, assert that the run's distribution is PASS and that 4 trials are kept.
- **Verification:** the 8 missed reverts above fail.

## Open research decisions / evidence gaps

- **Everything about the matched filter, the shape test and the onset rules on the iPad is NOT_RUN.** All figures above are simulation. The room's noise spectrum and the iPad's own reflection geometry decide F01's relevance.
- **Whether Safari honours `echoCancellation: false`, `noiseSuppression: false` and `autoGainControl: false`.** It is still not reported from `track_settings` in a saved result. If voice processing stays on, the click's shape and level are not what the simulation assumes.
- **Output delay alone** is still unmeasured (R17-F05). It gates recall time zero and M4.
- **The 100 ms target** is a candidate, not research-approved.
- **Page logic** (volume gate and clearing) is verified by reading only.

## Verdict

**PASS_FOR_SCOPE** for the round-3 fix verification of R19-F01..F05, on this snapshot.

- **What passes:**
  - R19-F01, F04 and F05 are fixed by their stated mechanisms.
  - R19-F02 is fixed for the slow-rise case it named.
  - R19-F03 is fixed except one status-line label.
  - The simulation reproduces the record exactly.
  - Tests pass, and the packet's reverts give 75 of 75 failures.
  - No Blocker or Major was found.
- **What is carried forward:** under §8 this is the last iteration, so the three Minors go forward with an owner.
  - **F01 is the one to settle before the volume series.** The round-3 rule turns some strong-reflection cases from an exact leading edge into an onset up to 2.5 ms early, and the record currently states the opposite. It is bounded by 3 ms, which is why it is Minor and not Major.
  - **F02:** record wording.
  - **F03:** test pinning.
- **What this verdict does not cover:**
  - the detector on the iPad;
  - the page in Safari;
  - any acoustic claim beyond simulation and the 15 JSON files;
  - participant use.
