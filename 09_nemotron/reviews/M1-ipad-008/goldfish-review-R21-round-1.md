# Goldfish review — M1-ipad-008 / review / R21 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `AGENTS.md`, `EGM_WORKFLOW.md`, `reviewers/GOLDFISH.md` and `reviews/M1-ipad-008/packet.md`. I also read `reviews/M1-ipad-007/resolution.md` and R20's report, as the packet's background directs. I did not read R18's or R19's reports.
- **Snapshot:** `reviews/M1-ipad-008/packet.md`, base `e446b0c` plus an uncommitted working tree.
  - All 12 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `validation/ipad_runs/` has 23 files. The 8 files from 2026-12-02 hash to the 12-character prefixes the record gives (`58e0c665d1e7` … `9b2abcf715a8`).
  - `git status --short` was the same at the end as at the start.
- **Stage and lenses:** a focused review of round 1. Lenses: M1 audio feasibility (the onset rules), verification guards, and whether the record is honest against the JSON files.
- **Files inspected:**
  - `src/bench/onset.js` (all of it, and its diff against R20's copy of `60fdf7a844de`)
  - `tools/bench_recheck.mjs` and `tools/bench_sim.mjs` (all of each)
  - `tests/test_bench_onset.mjs:560-725` (the R19 and M1-ipad-008 tests)
  - `validation/ipad_bench.md:401-766`
  - `DEVELOPMENT_STATUS.md:100-160`, the `README.md` diff, and the `reviews/INDEX.md` row
  - every field of the 8 iPad JSON files I cite below. I also read the trial keys of one pre-M1-ipad-007 file.
  - `tools/ipad_bench/bench.js:64` (the capture constraints)
- **Executed.** Everything ran in a copy of the project under `…\scratchpad\r21\proj`, with `PYTHONDONTWRITEBYTECODE=1`. Network use was loopback only (the server tests). No audio device was opened, and the web was not used. Node v24.14.0, Python 3.13.9.
  - `python -m unittest discover -s tests -p "test_*.py"`: **255 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **88 pass, 0 fail**.
  - `node tools/bench_sim.mjs`: 2 min 44 s. The output has 61 table lines, and every one appears verbatim in `ipad_bench.md`. Every table line in `ipad_bench.md:462-533` appears in the output.
  - `node tools/bench_recheck.mjs`: its 20 rows are identical to `ipad_bench.md:724-743`.
  - The packet's `reverts_008.py`, copied to `r21\reverts_008.py` with `SRC` set to my copy: **21 of 21 fail** (the baseline passes).
  - The packet's `reverts_bench.py`, copied the same way: **75 of 75 fail** (the baseline passes, JS and Python).
  - 6 reverts of my own (`r21\myrev.py`): 5 caught, 1 missed. The miss treats a null margin as near the threshold, which cannot happen when the threshold detector fires, so it is not a gap.
  - My own simulations, all in `r21\sims\`, are listed with Q1. All of them are simulation, not measurement.
  - `r21\runs.py`: per-trial extraction from the 8 iPad files.
  - `r21\qvar\qv.mjs`: how tightly the seed-14 coherence test pins the band.
- **NOT_RUN:**
  - anything on the iPad;
  - the page in Safari. It is unchanged since M1-ipad-007;
  - R20's `earlysweep.mjs`. My `marginsweep.mjs` covers the same loud-click case and also the levels below it.

## My understanding

The bench plays a 2 kHz, 20 ms click on the iPad and finds it in the iPad's own microphone capture, on one `AudioContext` clock. A matched filter decides whether the click is there. A shape test (in-band coherence ≥ 0.7) decides whether the match looks like a click. Where the click starts is chosen by `chooseOnset`:

- If the threshold detector fires no more than 0.5 ms after the matched filter's point, or before it (within 3 ms), the onset is the crossing (the leading edge).
- If it fires 0.5–3 ms after, the choice depends on the click's peak margin over the threshold:
  - below 6 dB, the crossing is taken to be late, and the matched filter's point is used;
  - at 6 dB or more, the matched filter's point is taken to be early, and the crossing is used.
- If the threshold detector does not fire, the matched filter's point is used.
- If the two are more than 3 ms apart, the trial is set aside.

The figure is meant to be an upper bound on playback-onset delay, so an onset placed early is the error that matters most. `bench_recheck.mjs` re-applies `chooseOnset` to saved trials, without the audio.

## Answers to the readiness questions

### Q1. Does the margin gate remove the early-onset path for loud clicks without creating another?

**For loud clicks, yes.** `r21\sims\marginsweep.mjs` used:

- a click with a sharp onset, at −40.5 to −27 dBFS in 1.5 dB steps, in noise of RMS 0.001. The threshold sits at its floor, −40.8 dBFS;
- one rigid reflection, gain 0.5, 0.6, 0.7 or 0.85, at delays from 1 to 12 ms in 0.25 ms steps;
- 10 trials per delay.

From −34.5 dBFS up (peak margin 6.8 dB or more), every kept onset was the exact leading edge, at every gain and delay. That is R20-F01's case, and the gate closes it. The `chooseOnset` refactor is otherwise behaviour-preserving: the diff against R20's `60fdf7a844de` changes only the gate, `bandRatio` and comments.

**Below 6 dB the same path is still open (F01).**

- From −40.5 to −36 dBFS (margin 1.3–6 dB), the threshold crossing was still exact; `one.mjs` printed the crossing error as 0.00 ms.
- A reflection of gain 0.6–0.85 moves the matched filter's point early. The crossing then looks "late", the margin is under 6 dB, and the late rule replaces the exact edge with that early point.
- Worst early onset in a run that PASSes:
  - 0.75–1.08 ms at gain 0.6;
  - 1.50–1.54 ms at gain 0.7;
  - 2.56 ms at gain 0.85.
- For example, at −39 dBFS with a 0.7 reflection at 3.25 ms:
  - all 20 crossings were exact;
  - 19 of the 20 trials were given the matched filter's point, up to 1.54 ms early;
  - the run verdict was PASS.

This is not new: it is R20-F01's mechanism, narrowed to the band where the gate lets the late rule fire. It is bounded by `AGREE_MS` (3 ms), because the threshold detector fired.

**Is 6 dB the right value?** In simulation, any value from about 3 to 6.8 dB separates the cases tested.

- **Where the late rule should fire.** A click rising over 4 ms is at 1.2–4.8 dB (`knock.mjs`). R20 found 1.2–3.0 dB.
- **The loud reflection cases.** They are blocked from 6.8 dB up.
- **On the iPad, the late crossings** were at 0.06–0.63 dB (`runs.py`: `160722Z` trial 0; `161230Z` trials 0, 1 and 9).
- **On the iPad, the kept full-volume runs** were at 12.25–13.89 dB.

So 6 dB is reasonable. But the gate cannot tell the two causes apart in the band below 6 dB. That band is where the iPad's 12/16 runs sit: −0.94 to +0.63 dB.

**A loud transient in the search window, raising `peak_margin_db`** (`knock.mjs`: a click rising over 4 ms, plus a 0.5 ms spike of peak 0.05 at +200 ms):

- the margin rose to 14.7 dB;
- the late crossing was then taken as the onset;
- the error went from 1.19–1.21 ms late (matched filter) to 2.48–3.98 ms late (leading edge), and the runs PASSed.

That error is late, so it is conservative for an upper bound. It is bounded by `AGREE_MS` plus the matched filter's own lateness. It does not matter for the target.

**Is the remaining limit stated honestly and bounded?** Partly (F01).

- **What the record covers.** `ipad_bench.md:594-597` and `DEVELOPMENT_STATUS.md:127-129` describe the limit for a click "found by the matched filter alone".
- **The case it does not name.** When the threshold detector does fire and the click is within 6 dB of the threshold, an exact leading edge is discarded. `ipad_bench.md:565-568` ("The rule now applies only near the threshold") reads as though the problem is gone.
- **No stated bound for the matched filter alone.** In the record's own sweep row (`:523`, `:585`), the 3.75 ms early error is in runs that PASS. In `perrun.mjs`, with seed 1 and 20 trials:
  - gain 0.85: 10 of 45 delays (7.25–11.75 ms) PASS with onsets 3.75 ms early;
  - gains 0.6 and 0.7: 22 of 45 delays PASS with onsets 1.75 and 2.17 ms early.

  The record says this only of the 5.25 ms row: there "the run fails detection", which is true for each of its 5 seeds (6–9 of 20 kept). A reader can infer the same of the sweep, and that inference is wrong. This error is larger than `AGREE_MS`.
- **The iPad measurement** (matched filter 0.83–1.25 ms late against the leading edge in this position) is stated properly as setup-specific.

### Q2. Re-timing (`bench_recheck.mjs`)

**Faithful for these 23 files.**

- **Index rounding.** `Math.round(t * sr)` recovers the frame exactly. Over 474 saved onset values, the largest fractional residue of `t × 48000` was 9.3e-10. Differences between the two detectors are therefore exact.
- **Sample rate.** It is read from `environment.context.sample_rate`, which is 48000 in all 8 new files.
- **What it skips.**
  - The 3 capture files, silently. The table has 20 rows for 23 files, and the record does not say why.
  - The 12 runs from before M1-ipad-007, as "no matched-filter onsets saved". This is correct: their trials have no `matched` or `levels` field (`075907Z` checked).
  - Suspect trials. None of the 8 new runs has one.
  - Trials the new rule would set aside as a disagreement. The agreement window did not change, so none moved.
- **The figures.** The deadline-based gross figure matches `analyseTrials`. Each "saved" median / p95 equals the file's own `acoustic_onset_distribution` figure, for example `160435Z` 87.25 / 87.67 against 87.3 / 87.7.

The record's reading holds:

- 0 onsets changed;
- the late rule fired in 4 trials (`160722Z` trial 0; `161230Z` trials 0, 1, 9), 2.06–2.33 ms late, at margins 0.06–0.63 dB;
- in the full-volume runs the crossing was 0.83–1.25 ms before the matched filter, except one trial of the excluded run at +0.02 ms.

**The tool's general limits** (F03). It does not recompute any suspect rule, the early-outlier rule or the damaged-window exclusion. Its "saved" column is computed over its own subset of trials, not over the file's kept set. None of this changes a figure today. No test covers the tool.

### Q3. Does `bench_sim.mjs` reproduce the tables, and are the prose claims supported?

**It reproduces them exactly** (see Provenance).

**Prose against the tables, `ipad_bench.md:537-605`:**

- **Supported:**
  - sensitivity: under 1 ms to the noise RMS (−0.52..0.96); 19/100, up to 2.75 ms, 9.5 dB below the noise;
  - 0.584 against 0.912;
  - hum within 1.2 ms (−1.10..1.15);
  - slow rise 1.2–1.5 ms late (1.19..1.48);
  - loud-click reflections all exact, with set-aside and shape rejections as described (5 ms × −1: 0/100; gain 0.85: 740/900);
  - the weak-click table's figures, and the quarter-period explanation of anti-phase.
- **Supported, but incomplete:**
  - "Kept trials are exact … The rule now applies only near the threshold" (`:565-568`) is true at the sweep's −30.5 dBFS. It says nothing about clicks within 6 dB of the threshold, where the early path persists (F01).
  - The sweep row (`:585`) does not say that its early errors occur in runs that PASS (F01).

**The `MIN_COHERENCE` comment** (`onset.js:48-53`) and `ipad_bench.md:413-418` quote the 40-seed table correctly: 0.912 and 0.584.

### Q4. Do the new tests fail under each revert, and do they over-fit?

**Reverts.**

- 21 of 21 of the packet's reverts fail, on my copy.
- My 6 extra reverts:
  - **caught (5):** margin passed as the matched filter's margin; margin not passed; the late-edge comparison made exclusive; the loud branch returning the matched point under a leading-edge label; `bandRatio` squared;
  - **missed (1):** a null margin counted as near the threshold. That cannot occur when the threshold detector fires.

**Over-fitting.**

- **The seed-14 coherence window (0.90–0.93).** Seed 14 is the lowest-scoring of seeds 1–200 for Q up to 2.5 (`qv.mjs`), so it is a genuine worst case, not a lucky one. The window accepts Q 1.8–2.2 (0.906–0.922) and rejects Q 1.5 (0.890) and Q 2.5 (0.931). It pins the band to about ±10–20 % in Q. That is intended: a retune must re-measure. It is not a false constraint.
- **"bandRatio > 1".** It held at 1.004–1.009 for every Q from 1.5 to 3, so it is robust.
- **The equality pins** on `AGREE_MS`, `LEADING_EDGE_LATE_MS`, `LATE_RULE_MAX_MARGIN_DB` and `MIN_COHERENCE` make any retune fail by design.
- **The loud-reflection test** asserts that `matched_early_ms > 0.5` in at least one trial, so it proves that the gated branch is exercised.

**A gap.** No test covers the near-threshold reflection case (F01) or `bench_recheck.mjs` (F03).

### Q5. The iPad write-ups against the JSON files

I checked every number in `ipad_bench.md:607-766` against `runs.py`'s extraction.

**Exact:**

- every peak range, method count, gross median / p95, net p95 and file digest;
- the excluded run's trials 5 and 6 (−31.3 and −38.3 dBFS);
- trial 0 of the 8/16 run (−41.6 dBFS, matched-filter frame 4365);
- threshold-detector counts of 0, 1, 3, 20 and 0;
- matched-filter margin ≥ 28.9 dB;
- coherence: ≥ 0.9975 in the series, ≥ 0.9951 in the order check;
- matched-filter frames 4235–4248 and 4364–4376, so the 128-frame step;
- the served digests, including `capture-processor.js` `13703128cdbf`;
- events: only `wake_lock_held`; every run continuous.

**Not exact, or stronger than the data** (F02):

- **The matched filter's late bias.** It is "1.0–1.25 ms" in `:603` and `DEVELOPMENT_STATUS.md:129, :138`, but "0.83–1.25 ms" in `:657`. The data say 0.83–1.25 within the full-volume runs (`160518Z` trial 15: −0.83; `161324Z`: −0.92..−1.25), and 1.25 ms across runs.
- **"Inside the simulation's 'up to 1.2 ms'"** (`:659`). 1.25 is above 1.19, and that row is a weak click with a half-strength reflection, which is not comparable.
- **The order check's session.** "Run immediately after the series on the same bench" (`:676`) leaves out that the order check ran in a **new page session**:
  - the context time restarts (3.61 s, against 173.3 s at the end of the series);
  - `track_settings.groupId` changes from `C680D7…` to `99F109…`;
  - the reported `output_latency_s` changes from 0.008000 to 0.008604;
  - about 5 minutes passed (16:07:22 to 16:12:30 UTC).
- **"Volume played no part"** (`:702`) is stronger than the data.
  - In the series' session, the shift appeared at the first volume change (16/16 to 12/16, between `160518Z` and `160554Z`) and persisted.
  - In the new session, two volume changes produced no shift.
  - That shows that volume level does not set the alignment. Whether a change in that first session triggered it is not excluded (one case for, two against, in different sessions).
  - "Its trigger is not identified" (`:703`) is the honest part.
- **Voice processing** (`:761-763`). "Unknown whether those are honoured" leaves out data in the same files: `supported_constraints` lists `echoCancellation` but **not** `noiseSuppression` or `autoGainControl`. So Safari does not recognise those two constraints, and the page's requests for them (`bench.js:64`) were ignored. Whether Safari applies such processing anyway is still unknown, but the request was not honoured, not merely unconfirmed.
- **The margins in the comment.** `onset.js:71-72` gives "late crossings … at -0.9-0.6 dB and full-volume clicks at 12.9-14.3 dB".
  - A crossing cannot have a negative margin; the late crossings were at 0.06–0.63 dB.
  - The kept full-volume runs were at 12.25–13.89 dB. 14.31 occurs only in the excluded run.

**Kept apart properly:**

- **Reported conditions.** Guided Access, the excluded run's volume change, and "12/12" are all labelled as reported or as typed. The record also says that the notes field still read "off" in the Guided Access run.
- **The Auto-Lock leftover from R20-F02** is now labelled "reported" (`DEVELOPMENT_STATUS.md:148`).

### Q6. Regression

- 255 Python and 88 JS tests pass.
- The packet's reverts: see Provenance.
- `bench.js`, `index.html`, `bench_server.py` and `test_bench_server.py` are byte-identical to R20's copy.
- In `onset.js`, the diff against `60fdf7a844de` touches only:
  - the onset choice, now `chooseOnset` plus the gate;
  - `bandRatio`;
  - comments.

  The safety rules (`at_window_start`, `before_clip_body`, `early_outlier`, `methods_disagree`, shortfall, coverage and basis) are unchanged at `onset.js:472-535`.

## Findings

### M1-ipad-008-R21-F01 — Minor — the gate closes the loud-click case, but within 6 dB of the threshold an exact leading edge is still replaced by an early matched-filter point. The record presents the residual as "matched filter alone" and does not say the early sweep runs PASS

- **Where:**
  - the reasoning and the rule: `src/bench/onset.js:64-69` ("A late crossing is only plausible there") and `:403-405`, `:417-419`;
  - the record: `validation/ipad_bench.md:430-433`, `:565-568` ("The rule now applies only near the threshold"), `:585` and `:594-597`;
  - the status: `DEVELOPMENT_STATUS.md:127-129`.
- **Requirement:** packet Q1 (no early path; the remaining limit stated honestly and bounded); the click figure as an upper bound on playback-onset delay.
- **Evidence** (simulation, `r21\sims\`):
  - **`marginsweep.mjs`.** A click with a sharp onset, at −40.5 to −36 dBFS (margin 1.3–6 dB), with a rigid reflection at 1–12 ms:

    | Reflection gain | Worst early onset in a PASS run | Delays (of 45) with a PASS run and an onset > 0.25 ms early |
    |---|---|---|
    | 0.6 | 0.75–1.08 ms | 18–19 |
    | 0.7 | 1.50–1.54 ms | 21 |
    | 0.85 | 2.56 ms (`pass85.mjs`) | 13 |

    From −34.5 dBFS up, every gain and delay gives an exact onset.
  - **`one.mjs`.** At −39 dBFS, with a 0.7 reflection at 3.25 ms:
    - all 20 threshold crossings are exact;
    - 19 onsets are the matched filter's point, up to 1.54 ms early;
    - the run verdict is PASS.
  - **`perrun.mjs`.** The matched filter alone (−50.5 dBFS):
    - at gain 0.85, delays 7.25–11.75 ms give PASS runs with onsets 3.75 ms early;
    - at gain 0.6 and 0.7, 22 delays give PASS runs with onsets 1.75 and 2.17 ms early.

    The record gives these figures (`:585`) but does not say that the runs pass. Of the 5.25 ms row it does say that the run fails.
  - **On the iPad,** the 12/16 runs sit in exactly this band (margin −0.94 to +0.63 dB). Volumes between 12/16 and 16/16 would put the click at about 3–10 dB.
- **Failure scenario.**
  - The iPad is placed near a wall or monitor, and run at 13/16 or 14/16.
  - The run PASSes, with onsets 1.5–2.6 ms earlier than the first arrival (3.75 ms where the threshold detector does not fire).
  - The record says the early path was closed and that only matched-filter-only onsets carry reflection bias, so the figure is read as an upper bound.
  - The size is bounded at about 3–4 ms, against 18.8 ms of headroom in the worst iPad p95. Hence Minor.
- **Proposed fix.** One of the following:
  1. **State the residual.**
     - In the comment, the record and the status, say that within 6 dB of the threshold the rule cannot tell a late crossing from an early matched-filter point. With a strong reflection, the onset can then be up to about 2.6 ms early (simulation, bounded by `AGREE_MS`). By the matched filter alone it can be up to about 3.75 ms early, in runs that PASS.
     - Add a near-threshold row (for example −39 dBFS, 0.7 at 3.25 ms) to `bench_sim.mjs`'s sweep, and a "PASS runs" column.
  2. **Discriminate.** When the late rule would fire, look for in-band energy between the matched filter's point and the crossing (R20's second option). If the band-passed envelope rises above a few × noise before the crossing, the arrival really rose slowly, so keep the matched filter. If not, the crossing is the first arrival, so keep the leading edge.
  3. **Take the later of the two** when both fire within `AGREE_MS`, which errs late for an upper bound. This reverses R19-F02's accepted rule, so under §8 it is the user's decision, not a routine fix.
- **Verification:**
  - −39 dBFS with a 0.7 reflection at 3.25 ms gives exact onsets under option 2 or 3, or an accurately described error under option 1;
  - the slow-rise test still passes;
  - reverting the discriminator fails a new test.
- **Scope blocked:** none for synthetic work. Settle it before figures from clicks within 6 dB of the threshold, or from the matched filter alone, are quoted as upper bounds without qualification.

### M1-ipad-008-R21-F02 — Minor — the iPad write-ups and one code comment state several things more strongly or less exactly than the JSON files show

- **Where and evidence** (`r21\runs.py` on the 8 files):
  1. **The comment's margins.** `onset.js:71-72` gives "-0.9-0.6 dB" for the late crossings. A crossing cannot be below 0 dB, and they were 0.06–0.63 dB. It gives "12.9-14.3 dB" for full volume, but the kept runs were 12.25–13.89 dB, and 14.31 is only in the excluded run.
  2. **The matched filter's bias.** It is "1.0–1.25 ms" in `ipad_bench.md:603` and `DEVELOPMENT_STATUS.md:129, :138`, but "0.83–1.25 ms" in `ipad_bench.md:657`. The data say 0.83–1.25 within runs and 1.25 across runs.
  3. **The simulation comparison.** `ipad_bench.md:659` says the bias is "inside the simulation's 'up to 1.2 ms'". 1.25 is above 1.19, and that row is not comparable (a weak click with a half-strength reflection).
  4. **The order check's session.** `ipad_bench.md:676` says "Run immediately after … on the same bench". It was about 5 minutes later, in a new page session:
     - context time 3.61 s, against 173.3 s;
     - `groupId` `C680D7…` changed to `99F109…`;
     - `output_latency_s` 0.008000 changed to 0.008604.
  5. **The cause of the step.** `ipad_bench.md:702` says "Volume played no part".
     - The data show that the volume *level* does not set the alignment.
     - In the first session the shift appeared at the first volume change and persisted.
     - In the new session two changes produced none.
     - A trigger by the change in the first session is not excluded.
  6. **Voice processing.** `ipad_bench.md:761-763` says it is "still unknown whether those are honoured". The same files' `supported_constraints` omit `noiseSuppression` and `autoGainControl`, so Safari ignored those requests (`bench.js:64`). Only Safari's own default processing remains unknown.
- **Failure scenario.**
  - A reader takes the bias as at least 1.0 ms when it was 0.83 ms.
  - A reader treats the order check as a same-session repetition and rules out volume changes as the trigger, when the session change is an equally live factor.
  - A later reviewer searches for margins that do not exist.
- **Proposed fix:**
  - Correct items 1–3.
  - In the order check, record the new session (context time, `groupId`, output latency), and reword item 5 as "the volume level does not set it; the trigger, possibly a volume change or a session event, is not identified".
  - Cite `supported_constraints` in the voice-processing section.
- **Verification:** re-read against `runs.py`'s output.

### M1-ipad-008-R21-F03 — Minor — `bench_recheck.mjs` is correct for the 23 saved files but does not re-apply the rest of the analysis, and nothing tests it

- **Where:** `tools/bench_recheck.mjs:22-38`.
- **Requirement:** packet Q2 (a faithful re-application); the tool's header says it re-applies "the current onset rule".
- **Evidence:**
  - It excludes trials that were `suspect` under the old rule and keeps `window_damaged` trials.
  - It does not re-evaluate `before_clip_body`, `at_window_start` or `early_outlier` after an onset moves.
  - Its "saved" column is computed over its own subset of trials, not over the file's kept set.
  - No test imports it. Breaking its `pick.disagree` skip or its rounding fails nothing.
  - In the 8 new files there are no suspect or damaged trials, and every "saved" figure equals the file's own check. So the record is unaffected today.
- **Failure scenario:** the tool is reused on a future run that has a suspect or damaged trial, or in which a changed onset crosses `before_clip_body`. Its "now" figure then differs from what `analyseTrials` would report, with no warning.
- **Proposed fix:**
  - Either rebuild the rows and rerun the post-onset part of `analyseTrials` (or factor that part out so it can be shared), or print a warning and count wherever suspect or damaged trials are present.
  - Add one fixture test: a synthetic saved run with a known late-rule trial and one suspect trial.
- **Verification:** the fixture test fails if the disagree skip or the rounding is broken.

## Open research decisions / evidence gaps

- **Everything about the onset rules on the iPad beyond the 8 runs is NOT_RUN.**
  - The near-threshold reflection case (F01) is simulation only.
  - On the iPad, in its desk position, the matched filter read late. A different position was not tried.
- **Intermediate volumes (13–15/16)** put the click at 3–10 dB over the threshold, where the gate decides. They were not run.
- **Safari's own voice processing.** `noiseSuppression` and `autoGainControl` are not supported constraints in this Safari. Whether processing is applied regardless is unknown. Coherence ≥ 0.995 suggests the shape is preserved, but not that the level is.
- **The render-quantum alignment's trigger** is unidentified (F02 items 4–5). It is one quantum (2.67 ms) of run-to-run variation in the reported figure.
- **Output delay alone** is still unmeasured (R17-F05). It gates recall time zero and M4.
- **The 100 ms target** is a candidate, not research-approved.

## Verdict

**PASS_FOR_SCOPE** for `M1-ipad-008` round 1, on this snapshot.

- **What passes:**
  - R20-F01 is fixed for the case it named: loud clicks keep their exact leading edge at every gain and delay simulated.
  - R20-F02 is fixed, apart from the new wording points in F02.
  - R20-F03 is fixed: 21 of 21 reverts fail, and the pins are reasonable.
  - The simulation and the re-timing reproduce the record exactly.
  - Every number in the iPad tables matches the JSON files.
  - 255 Python and 88 JS tests pass, and the earlier reverts give 75 of 75 failures.
  - No Blocker or Major was found.
- **What remains (all Minor):**
  - **F01**, the residual early path within 6 dB of the threshold, and the unstated PASS status of the matched-filter-only early cases. It should be stated, or closed, before near-threshold or matched-filter-only figures are quoted as upper bounds.
  - **F02**, record precision: the order check's new session, "Volume played no part", the bias range, and the comment's margins.
  - **F03**, the re-timing tool's generality and the lack of a test for it.
- **What this verdict does not cover:**
  - the detector on the iPad beyond the 8 runs;
  - the page in Safari;
  - any acoustic claim beyond simulation and the 23 JSON files;
  - output delay alone;
  - participant use.
