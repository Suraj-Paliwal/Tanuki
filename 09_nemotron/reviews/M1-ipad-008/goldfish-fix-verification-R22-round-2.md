# Goldfish review — M1-ipad-008 / fix-verification / R22 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md` (§8 and the rest), `reviews/M1-ipad-008/packet-round-2.md`, R21's report, `resolution.md` and, as the report model, R20's round-3 report. I did not read the Elephant's scratch scripts.
- **Snapshot:** `packet-round-2.md`, base `e446b0c` plus an uncommitted working tree.
  - All 12 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `validation/ipad_runs/` has 23 files, byte-identical (SHA-256) to R21's copy in `…\scratchpad\r21\proj`.
  - `bench.js`, `index.html`, `capture-processor.js`, `bench_server.py` and `test_bench_server.py` are byte-identical to R21's copy.
  - `git status --short` was the same at the end as at the start.
- **Stage and lenses:** fix verification of R21-F01..F03 and the packet's four questions. Lenses: M1 audio feasibility (the onset rules and the stated residual), verification guards, and whether the record is exact against the JSON files.
- **Files inspected:**
  - `src/bench/onset.js`: the constants block (`:40-80`), `matchedOnset` (`:146-196`), `chooseOnset` and `analyseTrials` (`:395-565`), and its diff against R21's copy (comment-only, `:71-76`)
  - `tools/bench_recheck.mjs` (all of it) and R21's copy, for the diff
  - `tools/bench_sim.mjs` (all of it, and its diff against R21's copy)
  - `tests/test_bench_onset.mjs:728-784` (the new fixture test) and its diff against R21's copy (one import plus that test)
  - `validation/ipad_bench.md:401-460` and `:500-810`
  - `DEVELOPMENT_STATUS.md:100-160`, the `README.md` diff and the `reviews/INDEX.md` row
  - the 8 iPad JSON files from 2026-12-01T16 (UTC): margins, methods, frames, context times, `groupId`, `output_latency_s`, `supported_constraints`
- **Executed.** Everything ran in a copy of the project under `…\scratchpad\r22\proj`, with `PYTHONDONTWRITEBYTECODE=1`. Network use was loopback only (the server tests bind `127.0.0.1`, port 0). No audio device was opened and the web was not used. Node v24.14.0, Python 3.13.
  - `python -m unittest discover -s tests -p "test_*.py"`: **255 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **89 pass, 0 fail**.
  - `node tools/bench_sim.mjs`: 3 min 12 s. All 64 table lines it prints appear verbatim in `ipad_bench.md`, and every table line in `ipad_bench.md:462-535` is in the output. Against R21's saved output, only the delay-sweep table differs (the new column and the −39.0 dBFS rows).
  - `node tools/bench_recheck.mjs`: its 20 rows are identical to `ipad_bench.md` (the table under "Saved results re-timed").
  - `r22\rev\reverts_recheck.py` and `reverts_recheck2.py`: my own reverts of `bench_recheck.mjs`, against the fixture test (Q3).
  - The CLI guard, invoked by 10 path forms, a directory junction and an import (Q3).
  - R21's `reverts_008.py` and `reverts_bench.py`, copied to `r22\rev\` with `SRC` set to my copy. `reverts_008.py` now also copies `tools\`, because the test file imports `tools/bench_recheck.mjs`. Results: **21 of 21** (`reverts_008.py`) and **75 of 75** (`reverts_bench.py`, JS and Python) fail; both baselines pass.
  - `r22\margins.mjs`, `r22\sess.mjs`: per-run extraction from the 8 JSON files.
  - `r22\sims\bound.mjs`: the record's own `run()` harness (first 67 lines of `bench_sim.mjs`), with more seeds and gains (Q1). **Simulation, not measurement.**
- **NOT_RUN:** anything on the iPad; the page in Safari (unchanged since M1-ipad-007).

## My understanding

The bench finds a 2 kHz click in the iPad's own capture on one `AudioContext` clock. A matched filter decides whether the click is there; `chooseOnset` decides where it starts. If the threshold detector fires within 3 ms (`AGREE_MS`) and no more than 0.5 ms after the matched filter's point, the crossing (leading edge) is the onset. If it fires 0.5–3 ms after, a click under 6 dB over the threshold gets the matched filter's point (the crossing is taken as late), and a louder click keeps the crossing. If only the matched filter finds it, its point is the onset. More than 3 ms apart, the trial is set aside. The figure is an upper bound on playback-onset delay, so early onsets matter most.

R21-F01 showed that, under a strong reflection, a click under 6 dB can lose an exact leading edge to an early matched-filter point, and that matched-filter-only onsets can be early in runs that pass. The user chose to document this, not change the detector. This round checks that the documentation is accurate and correctly sized, that R21-F02's six items are fixed, and that `bench_recheck.mjs` now flags and is tested as stated.

## Answers to the readiness questions

### Q1. R21-F01: is the residual stated accurately and with the right size?

**The user's decision is implemented.** `chooseOnset` (`onset.js:418-429`) is unchanged; only the comment at `:71-76` changed. The residual is now stated in each place the packet lists.

| Place | Stated? | Accurate? |
|---|---|---|
| Onset-rule bullets, `ipad_bench.md:428-436` | Yes: "The rule cannot tell this from a strong reflection … so here the onset can be early" | Yes |
| "Reflections, loud click", `:569-582` | "The rule now applies only within 6 dB of the threshold. R21 found every onset exact from −34.5 dBFS up." | Yes. The −34.5 dBFS figure is labelled as R21's. |
| "Reflections, near-threshold click", `:583-589` | Yes: 19 / 21 / 13 of 45 delays pass with onsets up to 0.81 / 1.54 / 2.67 ms early | The figures match the sweep. Two statements about the iPad are inexact (F02). |
| Weak-click table, `:600` | Yes: "22 / 22 / 10 of 45 delays give a run that **passes** with an early onset" | Matches the sweep (seed 1). |
| Closing paragraph, `:609-617` | Yes | **The size is understated, and the bound is mis-attributed (F01).** |
| `LATE_RULE_MAX_MARGIN_DB` comment, `onset.js:71-76` | Yes: "up to about 2.7 ms early in a run that passes (simulation …)" | Yes for its scope. In my extra seeds the near-threshold case reached 2.98 ms; the hard bound is `AGREE_MS`, 3 ms. |
| `DEVELOPMENT_STATUS.md:127-131` | Yes | "about 4 ms at most" for the matched filter alone is understated (F01). |

**Does the −39.0 dBFS row reproduce R21-F01?** Yes.

- The early-PASS delay counts are identical to R21's at −39 dBFS: **19 / 21 / 13**.
- The worst figures:
  - 0.81 ms, against R21's 0.75 at −39 (0.75–1.08 across levels);
  - **1.54 ms** at 3.25 ms, identical to R21's `one.mjs` case;
  - 2.67 ms, against R21's 2.56.
- The column's definition (`bench_sim.mjs:182-186`) is R21's: a passing run (`verdict(res.checks) === PASS`) with a kept onset more than 0.25 ms early.
- **One inexact explanation.** `resolution.md:26` says "R21's 2.56 ms was at a slightly different level". R21's `marginsweep_out.txt` gives −2.56 at −39 dBFS itself, and also at −37.5 and −36. The difference comes from the harness (10 trials per delay against 20, different noise draws, and 10^(−39/20) = 0.01122 against 0.0112), not the level. This is in the resolution, not the record (F02, item 4).

**Is the size right?** For the near-threshold case, yes in substance. For the matched filter alone, no.

`r22\sims\bound.mjs` runs `bench_sim.mjs`'s own `run()` over 45 delays (1–12 ms) with more seeds. Simulation only:

| Click | Gain | Seed | PASS runs | Early-PASS runs | Worst early onset in a PASS run |
|---|---|---|---|---|---|
| −50.5 dBFS (matched filter alone) | 0.85 | 1 (the record) | — | 10 | 3.75 ms |
| −50.5 | 0.85 | 2 | 20/45 | 11 | **4.23 ms** |
| −50.5 | 0.85 | 3 | 34/45 | 11 | 3.04 ms |
| −50.5 | 0.85 | 4 | 34/45 | 11 | **4.50 ms** |
| −50.5 | 0.9 | 1 / 2 / 3 | 31 / 18 / 21 | 8 / 9 / 9 | 4.73 / 4.96 / **5.85 ms** |
| −50.5 | 1.0 | 1 / 2 / 3 | 23 / 17 / 20 | 0 / 8 / 7 | 0 / 6.13 / **6.67 ms** |
| −39.0 (near threshold) | 0.85 | 2 / 3 / 4 | 36 each | 13 each | 2.77 / **2.98** / 2.54 ms |
| −39.0 | 1.0 | 1 / 2 | 9 each | 0 | — |

- **Near the threshold** the early error stays under 3 ms, as `AGREE_MS` guarantees: the matched point must be within 3 ms of a crossing that cannot precede the first arrival. "About 2.7 ms" is one seed's maximum. The bound is 3 ms.
- **For the matched filter alone**, no detector rule bounds the error. `AGREE_MS` does not apply, because there is no crossing. The shape test rejects some trials but did not stop 4.2–4.5 ms early onsets at gain 0.85, within the record's own gain range, or 5.9–6.7 ms at gain 0.9–1.0, in runs that pass. The record's own table already lists 4.50 ms early for 5.25 ms × 0.85 (`:513`), in a run that fails.
- **What stays true.** Even 6.7 ms is well inside the 18.8 ms headroom. The record says that a reflection of 0.6 or more is not expected on the iPad's own path (`:605-607`). On this iPad the matched filter read late. So this does not change a verdict. It corrects a stated size and the reason given for it.

### Q2. R21-F02: are the 6 items fixed against the JSON files? Any new inexact statements?

| R21-F02 item | Fixed? | Evidence (`r22\margins.mjs`, `r22\sess.mjs`) |
|---|---|---|
| 1. Comment margins | **Yes** | `onset.js:71-72`: 0.06–0.63 dB and 12.25–13.89 dB. The data: late crossings 0.06, 0.09, 0.13, 0.63 dB; `160518Z` 12.94–13.88 and `161324Z` 12.25–13.89 dB. |
| 2. Bias 0.83–1.25 ms everywhere | **Yes** | `ipad_bench.md:622, 678, 741, 743, 789` and `DEVELOPMENT_STATUS.md:131, 141`. The data: `160518Z` −1.25..−0.83 and `161324Z` −1.25..−0.92 ms. |
| 3. Simulation comparison removed | **Yes** | `:679-680`: "No simulation row is directly comparable." |
| 4. Order check is a new session | **Yes, with one inexact figure** | `groupId` `C680D7…` to `99F109…`, and `output_latency_s` 0.008 to 0.0086042 (exact). But "4.45 s, against 174.14 s at the end of the series" (`:701`): 174.14 s is the **first** trial of the series' last run (`160722Z`). That run's last trial is at 193.14 s. See F02, item 1. |
| 5. Cause of the step | **Yes** | `:686-688` and `:731-738`: "the volume level does not set it … Its trigger is not identified", with both possibilities stated. |
| 6. Voice processing | **Yes** | `:797-806`. In all 8 files, `supported_constraints` lacks `noiseSuppression` and `autoGainControl`, and `track_settings.echoCancellation` is false. `bench.js:64` requests all three as false. |

**New inexact statements** (F02):

- `:588` "The iPad's 12/16 runs sit in this band (margin −0.94 to 0.63 dB)." The 12/16 runs span −1.42 to 0.63 dB: `161230Z` reaches −1.42, and the typed "12/12" run is −2.78..−1.19. The conclusion (under 6 dB) is unaffected.
- `:588-589` "Volumes between 12/16 and 16/16 would too." By the record's own figure (`:657`, about 14 dB per 4 steps, so about 3.5 dB per step from about 0 dB at 12/16), 13/16 would be about 3.5 dB, inside the band. 14/16 would be about 7 dB and 15/16 about 10.5 dB, both outside it. R21 put intermediate volumes at 3–10 dB. Only about 13/16 (perhaps 14/16) would be in the band. The volume curve has only 3 measured points, so this is an estimate either way.
- `DEVELOPMENT_STATUS.md:114` "`M1-ipad-008` is in review (round 1 …)". Round 1 is closed (R21 PASS_FOR_SCOPE); round 2 is in review. `:133` "Done, not yet reviewed: the volume series" — R21 checked every figure of that write-up against the JSON (R21 Q5). These two status lines are stale.
- `resolution.md:26`: see Q1.

All other figures I checked match the JSON files:

- the matched-filter frames, 4235–4248 / 4364–4376 and 4247–4248 / 4237–4248 / 4236–4248;
- the late crossings, 2.06–2.33 ms;
- the threshold-detector counts;
- context restart (4.45 s);
- methods 20/20 per run.

### Q3. R21-F03: `bench_recheck.mjs`

**Does it flag every case it cannot reproduce?** Yes, for files that `analyseTrials` wrote.

- It flags a suspect trial, a damaged window, a moved onset and a would-be set-aside (`:39-58`).
- **Why that covers everything (reasoning).** In `analyseTrials`, `found` is exactly the trials with a non-null `matched.onset` (`onset.js:463, 475`), and `levels` is always set first (`:452-454`). With no suspect, no damaged trial and no onset moving by more than half a sample:
  - the tool's subset equals the file's `kept`;
  - each "now" value equals the saved onset;
  - the suspect rules, whose inputs are unchanged, cannot change.

  So an "ok" row reproduces the file's figure.
- The tool does not check `now` against `saved` itself. A hand-edited or partial file (for example, a found trial with no `matched`) would be silently dropped from "now". That is outside its stated scope, so it is not a finding.

**Does it take the saved figure from the file's own check?** Yes: `:28-30` reads `acoustic_onset_distribution.round_trip_ms`.

**Does the fixture fail under the 6 listed reverts?** I wrote my own versions of the six (`r22\rev\reverts_recheck.py`). All six are caught:

- disagree skip removed;
- rounding removed;
- suspect flag removed;
- damaged flag removed;
- moved flag removed;
- the saved line deleted.

Three extra reverts (sample rate ignored, margin ignored, suspect trials not skipped) are also caught. Two are missed:

- **The saved figure computed over the tool's own subset**, which is R21-era behaviour and the very thing R21-F03 asked to change. Two variants (`reverts_recheck2.py`) pass the fixture:
  - non-suspect trials with matched onsets;
  - all found trials.

  The cause is the fixture's own `round_trip_ms`, `trials.filter((t) => !t.suspect)` (`test_bench_onset.mjs:740`). It includes damaged trials, unlike `analyseTrials`' `kept`, and so coincides with the tool's own subset. `saved` is also never asserted on a flagged row, which is the only place the two differ (F03).
- **The moved tolerance widened from 0.5 to 5 samples.** A move of 1–4 samples (≤ 0.08 ms) would go unflagged. This has negligible effect, and I record it only as a coverage note.

**Is the CLI guard sound on Windows paths?** Yes for ordinary invocations, but not through a junction or symlink (F04).

`import.meta.url === pathToFileURL(process.argv[1]).href` (`:75`) printed the full 22-line table for each of:

- `tools/bench_recheck.mjs`, `./tools/…`, `tools\…`;
- an absolute `C:\…` path, and the same with a lower-case `c:`;
- the Git-Bash form `/c/…`;
- the wrong case `…\TOOLS\Bench_Recheck.mjs`;
- a `..` segment;
- a directory named `weird a b#%é`.

Importing the module printed nothing and exported `recheckRun`.

**Through a directory junction** (`mklink /J r22\junc r22\proj`, then `node r22\junc\tools\bench_recheck.mjs`), it printed **0 lines with exit code 0**. Node resolves the entry module's real path for `import.meta.url`, but `argv[1]` keeps the junction path. With `--preserve-symlinks-main`, 22 lines. The 8.3 short-path form fails in Node itself (`ERR_UNKNOWN_FILE_EXTENSION ".MJS"`), loudly, so it is not the guard's fault. I removed the junction afterwards.

### Q4. Regression

- 255 Python and 89 JS tests pass.
- `onset.js` differs from R21's copy only in the comment at `:71-76` (`diff --strip-trailing-cr`). `test_bench_onset.mjs` differs only by the import at `:11` and the new test at `:728-783`; no earlier line was removed.
- `bench_sim.mjs` changed only in the sweep (the `verdict`/`PASS` import, `runPass`, the −39.0 row, the column). Its other tables are identical to R21's output.
- R21's reverts rerun on this snapshot: **21 of 21** (`reverts_008.py`) and **75 of 75** (`reverts_bench.py`, JS and Python) fail; both baselines pass.
- Nothing R14–R21 passed is undone, as far as these checks reach.

## Findings

### M1-ipad-008-R22-F01 — Minor — the closing paragraph and the status understate the matched-filter-only early error and attribute its bound to rules that do not bound it

- **Where:**
  - `validation/ipad_bench.md:609-617` ("up to about 3.75 ms … The error is bounded, by `AGREE_MS` and the shape test, at about 4 ms");
  - `DEVELOPMENT_STATUS.md:127-131` ("about 4 ms at most");
  - `resolution.md:80-83` ("about 3.75 ms by the matched filter alone").
- **Requirement:** packet Q1 ("stated accurately and with the right size"); the user's decision is to document the residual with its size.
- **Evidence** (simulation, `r22\sims\bound.mjs`, using `bench_sim.mjs`'s own harness, −50.5 dBFS click, noise RMS 0.001):
  - **Gain 0.85**, the record's own top gain: seeds 2 and 4 give passing runs with onsets **4.23 and 4.50 ms** early (record: 3.75, seed 1 only).
  - **Gains 0.9–1.0:** up to **5.85 and 6.67 ms** early in passing runs.
  - **`AGREE_MS` cannot bound it.** It applies only when the threshold detector fires, and here it does not.
  - **The shape test does not bound it either.** It let these through.
  - **The record's own fixed table** lists −4.50 ms (`:513`), in a failing run.
  - **"bounded … at about 4 ms" is also contradicted for late errors** by the same table: about 12 ms late for a 12.1 ms × 1 reflection, kept 100/100 (`:600`). Late is conservative, but the sentence says "The error".
  - **Near the threshold**, the 3 ms bound from `AGREE_MS` is real: my worst was 2.98 ms.
- **Failure scenario.** A reader takes "about 4 ms at most" as a guarantee of the detector. A future setup with a strong reflection and a quiet click then gets an early figure larger than the stated size. With 18.8 ms of headroom on this iPad, no current verdict changes. Hence Minor.
- **Proposed fix (wording only, consistent with the user's decision):**
  - Near the threshold: "bounded by `AGREE_MS`: under 3 ms (2.67 ms at seed 1)".
  - Matched filter alone: "no rule bounds it. In simulation, up to 4.5 ms at gain 0.85 over 4 seeds, and 6.7 ms at gain 1.0, in passing runs".
  - Say "early error" where only early errors are meant.
  - Optionally add the extra seeds as a `bench_sim.mjs` row so the figure is reproducible from the project.
- **Verification:** the stated figures match a `bench_sim.mjs` run with the added seeds; the status line matches the record.

### M1-ipad-008-R22-F02 — Minor — four small new inexact statements in the record, status and resolution

- **Where and evidence:**
  1. **The series end time.** `ipad_bench.md:701-702` says "174.14 s at the end of the series". 174.14 s is trial 0 of `160722Z`; the series' last trial is at 193.14 s (`sess.mjs`). The conclusion (the context restarted) stands.
  2. **The 12/16 margins and intermediate volumes.** `ipad_bench.md:588-589`:
     - "12/16 runs … −0.94 to 0.63 dB". The data give −1.42 to 0.63 (`161230Z` min −1.42), or −2.78 if the typed "12/12" run is included.
     - "Volumes between 12/16 and 16/16 would too". By the record's own about 3.5 dB per step (`:657`), only about 13/16 (perhaps 14/16) falls under 6 dB.
  3. **Stale status lines.** `DEVELOPMENT_STATUS.md:114` still says "round 1", and `:133` says the volume series is "not yet reviewed", though R21 verified its figures.
  4. **The resolution's explanation.** `resolution.md:26` says R21's 2.56 ms "was at a slightly different level". R21's sweep gives −2.56 ms at −39 dBFS too. The difference is the harness (10 against 20 trials, noise draws, amplitude 0.01122 against 0.0112).
- **Failure scenario.** A reader runs 14/16 or 15/16 expecting the near-threshold residual, or concludes the opposite of what the margins show. A later reviewer searches for a 174 s series end, or a round-1 review that is closed.
- **Proposed fix:** correct each sentence as above.
- **Verification:** re-read against `r22\margins.mjs` and `r22\sess.mjs` output, and R21's `marginsweep_out.txt`.

### M1-ipad-008-R22-F03 — Minor — the fixture test does not pin where the "saved" figure comes from

- **Where:** `tests/test_bench_onset.mjs:738-740` (the fixture builds `round_trip_ms` as all non-suspect trials) and `:745-783` (no assertion on `saved` except `deepEqual(ok.now, ok.saved)` on an ok row).
- **Requirement:** packet Q3 ("take the saved figure from the file's own check … fail its fixture test under the 6 reverts"); R21-F03's point that the "saved" column was the tool's own subset.
- **Evidence:**
  - Replacing `:28-30` of `bench_recheck.mjs` with R21-era behaviour (saved = median / p95 over the tool's own non-suspect matched trials), or with all found trials, leaves the suite passing (`r22\rev\reverts_recheck2.py`: 2 of 2 MISSED).
  - Deleting the line is caught, which is presumably the resolution's sixth revert.
  - On an ok row the two sources coincide by construction (Q3 reasoning). They differ only on flagged rows, where "saved" is still printed and is not asserted.
  - The fixture's `round_trip_ms` also includes damaged trials, which `analyseTrials`' `kept` excludes (`onset.js:514`).
- **Failure scenario:** a refactor reverts to computing "saved" from the trials. A flagged file then shows a "saved" figure that is not the file's own, the fixture still passes, and the record's claim that "the saved figure is the file's own distribution check" silently stops being true.
- **Proposed fix:**
  - Build `round_trip_ms` in the fixture as `analyseTrials` does (exclude damaged too).
  - In one flagged case (for example the damaged or suspect one), assert `r.saved` equals the median / p95 of the check's `round_trip_ms`.
  - Or give the check a sentinel `round_trip_ms` that differs from the trials and assert it is echoed.
- **Verification:** both variants in `reverts_recheck2.py` fail the suite.

### M1-ipad-008-R22-F04 — Minor — the CLI guard is silent when the script is reached through a junction or symlink

- **Where:** `tools/bench_recheck.mjs:75`.
- **Requirement:** packet Q3 ("Is the CLI guard … sound on Windows paths?").
- **Evidence:**
  - `node r22\junc\tools\bench_recheck.mjs validation/ipad_runs`, where `junc` is a directory junction to the copy, printed nothing and exited 0.
  - Ten other path forms worked (Q3).
  - Node gives `import.meta.url` the entry's real path but leaves `argv[1]` as typed.
  - In the same Node, `realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)` was true for both the junction and the direct path, and `import.meta.main` is `true` for an entry module.
- **Failure scenario:** the project sits under a junctioned or symlinked folder (common with synced or relocated user folders). An operator runs the re-check, sees no table and no error, and may read that as "nothing to report".
- **Proposed fix:** compare real paths (`realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)`, in a try/catch), or use `import.meta.main` (this Node is v24.14.0).
- **Verification:** the junction invocation prints the 22-line table; importing the module still prints nothing.

## Open research decisions / evidence gaps

- **The near-threshold and matched-filter-only early errors are simulation only.** On this iPad, in its position, the matched filter read 0.83–1.25 ms late. Other positions were not tried.
- **Intermediate volumes** (13–15/16) were not run.
- **Safari's default voice processing** is still unknown. Only the explicit `noiseSuppression` and `autoGainControl` requests are known to be ignored.
- **The render-quantum step's trigger** is unidentified.
- **Output delay alone** is unmeasured (R17-F05).
- **The 100 ms target** is a candidate, not research-approved.

## Verdict

**PASS_FOR_SCOPE** for the `M1-ipad-008` round-2 fix verification, on this snapshot.

- **What passes:**
  - R21-F01: the user's decision (document, no detector change) is implemented. The residual is stated in every place the packet lists, and the −39.0 dBFS row reproduces R21's finding (19 / 21 / 13 early-PASS delays; 1.54 ms at 3.25 ms identical).
  - R21-F02: all 6 items are fixed against the JSON files.
  - R21-F03: the tool flags as stated, takes the saved figure from the file's check, and its fixture fails under the six listed kinds of revert.
  - Regression: 255 Python and 89 JS tests pass, and R21's revert suites still fail as before (**21 of 21** (`reverts_008.py`) and **75 of 75** (`reverts_bench.py`, JS and Python) fail; both baselines pass). The simulation and re-timing tables reproduce verbatim.
  - No Blocker or Major was found.
- **What remains (all Minor):**
  - F01: the matched-filter-only size (4.5 ms at gain 0.85 over more seeds, 6.7 ms at gain 1.0) and the reason it is said to be bounded;
  - F02: four small wording points;
  - F03: the fixture does not pin the saved figure's source;
  - F04: the CLI guard is silent through a junction or symlink.
- **What this verdict does not cover:**
  - the detector on the iPad beyond the 8 runs;
  - the page in Safari;
  - any acoustic claim beyond simulation and the 23 JSON files;
  - output delay alone;
  - participant use.
