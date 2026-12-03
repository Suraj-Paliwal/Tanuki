# Goldfish review — M1-ipad-008 / fix-verification / R23 / round 3

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md` (all of it, and §8 closely: this is the last allowed iteration, so findings are carried forward, not fixed in another round), `reviews/M1-ipad-008/packet-round-3.md`, R22's report, `resolution.md` and, as the report model, R20's round-3 report. I did not read the Elephant's scratch scripts.
- **Snapshot:** `packet-round-3.md`, base `e446b0c` plus an uncommitted working tree.
  - All 12 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `validation/ipad_runs/` has 23 files, byte-identical (`cmp`) to R22's copy in `…\scratchpad\r22\proj`, at the start and at the end.
  - **The Git state changed during the review, but not through me.**
    - At the start, `git status --short` showed the packet's 10 modified and 6 untracked paths on `e446b0c`.
    - At the end, HEAD was `bd350d1` ("M1:m6", 2026-12-02 02:32:07 +0900, under the repository owner's author identity) and the tree was clean.
    - That commit adds exactly those paths. The working-tree digests of the 12 reviewed files are still the packet's, so the **content under review did not change**; only its commit base did.
    - I made no Git changes. Future packets should cite `bd350d1` as the base.
- **Stage and lenses:** fix verification of R22-F01..F04 and the packet's five questions. Lenses: M1 audio feasibility (the stated residual and its bounds), verification guards (the fixture and the CLI guard), and whether the record is exact against the JSON files.
- **Files inspected:**
  - diffs against R22's copy (`diff --strip-trailing-cr`) of `onset.js` (no difference), `bench_sim.mjs`, `bench_recheck.mjs` and `test_bench_onset.mjs`;
  - `src/bench/onset.js:55-80` (the constants, including the `LATE_RULE_MAX_MARGIN_DB` comment), `:395-432` (`chooseOnset`) and `:440-565` (`analyseTrials`, for `kept` and `round_trip_ms`);
  - `tools/bench_recheck.mjs` (all of it) and `tests/test_bench_onset.mjs:728-791` (the fixture test);
  - `validation/ipad_bench.md:400-445`, `:500-540`, `:580-640` and `:705-725`;
  - `DEVELOPMENT_STATUS.md:100-160`, `reviews/INDEX.md:34-36` and `resolution.md` (both rounds);
  - the 8 iPad JSON files from 2026-12-01T16 (UTC): margins, methods, threshold-detector counts, context times, `groupId`, `output_latency_s`.
- **Executed.** Everything ran in copies of the project under `…\scratchpad\r23\`: `proj`, and `projrev` for the reverts. `PYTHONDONTWRITEBYTECODE=1` was set. Network use was loopback only: the server tests bind `127.0.0.1`, port 0. No audio device was opened, the web was not used and nothing was installed. Node v24.14.0, Python 3.13.
  - `python -m unittest discover -s tests -p "test_*.py"`: **255 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **89 pass, 0 fail**.
  - `node tools/bench_sim.mjs`: exit 0, 354 s. All 70 table lines it prints appear verbatim in `ipad_bench.md` (0 missing). Against R22's saved output, the only difference is the 6 lines of the new table.
  - `node tools/bench_recheck.mjs`: 22 lines, byte-identical to R22's saved output.
  - **The `bench_recheck` reverts (Q3).** I copied R22's `reverts_recheck.py` and `reverts_recheck2.py` to `r23\rev\` and wrote my own `r23\rev\reverts_saved3.py`. All ran on `projrev`, where `bench_recheck.mjs` was converted to LF so that the scripts' LF patterns match; Node does not care about line endings.
  - **The CLI guard (Q4).** I ran the script by 8 path forms and through a directory junction (`mklink /J r23\junc r23\proj`, removed afterwards). I also imported it, and loaded it with `node -e`.
  - **R21's revert suites (Q5).** I copied `reverts_008.py` and `reverts_bench.py` to `r23\rev\`. They take `SRC` = `r23\proj` and work in subdirectories of `r23\rev\`.
  - **JSON extraction (Q2, F01).** R22's read-only `margins.mjs` and `sess.mjs`, run on my copy of the JSON files.
- **NOT_RUN:**
  - anything on the iPad;
  - the page in Safari (unchanged);
  - a file symlink for the CLI guard: `mklink` without `/J` needs a privilege this account lacks ("You do not have sufficient privilege");
  - a `subst` drive or a UNC share: the first would change system state, the second would use SMB.

## My understanding

The bench times a 2 kHz click in the iPad's own capture, on one `AudioContext` clock. A matched filter decides whether the click is there, and `chooseOnset` decides where it starts:

| Case | Onset |
|---|---|
| The threshold detector fires within 3 ms (`AGREE_MS`), and no more than 0.5 ms after the matched filter's point | the crossing |
| It fires 0.5–3 ms after the matched filter's point | the matched filter's point for a click under 6 dB over the threshold; the crossing for a louder click |
| Only the matched filter finds the click | the matched filter's point |

The figure is an upper bound on playback-onset delay, so early onsets are the risk.

For R21-F01, the user decided to document rather than fix a residual. Under a strong reflection, near-threshold and matched-filter-only onsets can be early in runs that pass.

R22 then found:

- F01: the size was understated and the bound mis-attributed;
- F02: four statements were inexact;
- F03: the fixture did not pin where "saved" comes from;
- F04: the CLI guard was silent through a junction.

This round checks those four fixes, and that nothing earlier regressed.

## Answers to the readiness questions

### Q1. R22-F01: does the new table reproduce and match the record and status? Is each bound attributed correctly?

**Reproduces: yes.** My run of `bench_sim.mjs` prints `ipad_bench.md:531-537` verbatim. This is simulation:

| Click | Gain | Runs | Early-PASS runs | Worst early, ms (delay, seed) |
|---|---|---|---|---|
| −39.0 dBFS | 0.85 | 180 | 52 | −2.98 (5.75 ms, seed 3) |
| −39.0 dBFS | 1 | 180 | 0 | – |
| −50.5 dBFS | 0.85 | 180 | 43 | −4.50 (6.75 ms, seed 4) |
| −50.5 dBFS | 1 | 180 | 18 | −7.10 (8.25 ms, seed 4) |

- Where the two overlap, these agree with R22's independent `bound.mjs` figures: 2.98 ms at seed 3, and 4.50 ms at seed 4 at gain 0.85.
- At gain 1.0, R22 ran seeds 1–3 (worst 6.67 ms). Seed 4 gives 7.10 ms.
- The new block uses the sweep's own definition: a passing run (`rows[0].runPass`) with a kept onset more than 0.25 ms early (`errMs < −0.25`).

**Matches the record's closing table and the status: yes.**

- `ipad_bench.md:625-628`: near the threshold, 2.98 ms at gain 0.85, bounded by `AGREE_MS`; for the matched filter alone, 4.50 / 7.10 ms, "No rule".
- `ipad_bench.md:596-597`: "the worst is 2.98 ms. `AGREE_MS` bounds this case at 3 ms".
- `DEVELOPMENT_STATUS.md:127-131`: "up to 3 ms early … up to 4.5 ms early at gain 0.85, or 7.1 ms at gain 1.0, in simulation".
- The round-2 section of `resolution.md` gives the same figures.

**Attribution: correct in the closing table.**

- **Near the threshold, the bound is `AGREE_MS`: correct.**
  - When the threshold detector fires, `chooseOnset` (`onset.js:420`) sets the trial aside if `|diff| > AGREE_MS`. So the matched point is at most 3 ms before a crossing.
  - A crossing cannot precede the first arrival unless noise triggers it.
  - Strictly, the bound is "at most 3 ms", not "under 3 ms": the comparison is `>`, so exactly 3 ms is kept. This changes nothing in practice.
- **The matched filter alone has no rule: correct.** When `thresholdIndex === null`, `chooseOnset` returns the matched point unconditionally (`onset.js:417`).
- **The old wording is gone.** The phrase "bounded, by `AGREE_MS` and the shape test, at about 4 ms" no longer appears.

**One sentence puts the iPad's 12/16 runs in the wrong case (F01).** `ipad_bench.md:597-599` places them in the near-threshold band that `AGREE_MS` bounds. But in those runs the threshold detector fired in only 4 of 60 trials, and every kept onset came from the matched filter. Smaller leftovers are in F02.

### Q2. R22-F02: are the four statements fixed against the JSON files?

| R22-F02 item | Fixed? | Evidence (my extraction) |
|---|---|---|
| 1. The series end time | **Yes** | `ipad_bench.md:717` reads "193.14 s for the series' last trial". In `160722Z` the first `startAt` is 174.14 and the last is 193.14. |
| 2. The 12/16 margins and intermediate volumes | **Yes, as figures** | `:598-599` reads "−1.42 to 0.63 dB … 13/16, and perhaps 14/16". The data: `160554Z` −0.92..−0.32, `160722Z` −0.94..0.63, `161230Z` −1.42..0.13. The typed "12/12" run `161412Z` (−2.78..−1.19) is not counted, which is harmless. For what the sentence implies, see F01. |
| 3. Stale status lines | **Yes** | `DEVELOPMENT_STATUS.md:114` reads "round 3, the last under §8; R21 and R22 PASS_FOR_SCOPE". `:133` reads "Done, figures checked by R21 and R22". |
| 4. The resolution's 2.56 ms | **Yes** | `resolution.md:26-27` reads "also at −39 dBFS, but with a different simulation setup: 10 trials against 20, and different noise". |

I re-checked these other figures against the JSON files, and all match:

- late crossings at 0.06 / 0.09 / 0.13 / 0.63 dB;
- the kept full-volume runs at 12.25–13.89 dB;
- threshold minus matched filter of −1.25..−0.83 and −1.25..−0.92 ms (the "0.83–1.25 ms late" bias);
- the `groupId` change from `C680D7…` to `99F109…`;
- the `output_latency_s` change from 0.008 to 0.0086042.

### Q3. R22-F03: does the fixture now pin "saved"? Is its `round_trip_ms` faithful?

**Faithful: yes.**

- `analyseTrials` builds `round_trip_ms` from `kept = found.filter((r) => !r.suspect && !r.window_damaged)` (`onset.js:514, 534`), where `found` is the trials with a non-null onset.
- The fixture (`test_bench_onset.mjs:740-741`) filters `!t.suspect && !t.window_damaged`, and every fixture trial has an onset.
- A `methods_disagree` trial is suspect in both.
- One path is not modelled: when no trial is kept, `analyseTrials` writes no `round_trip_ms`. The fixture never reaches it, and it does not matter here.

**Pinned: yes.** The new case (`:782-790`) sets a literal `[80, 90, 100]`. It asserts `saved` = `{median: 90, p95: 100}` on an ok run and on a damaged (flagged) run.

Reverts on `projrev` (the baseline and the restored file both pass):

| Revert of `bench_recheck.mjs` | Result |
|---|---|
| R22's two misses: "saved" over the tool's own subset, and "saved" over all found trials | **2 of 2 CAUGHT** (both were MISSED in round 2) |
| R22's six listed reverts: disagree skip, rounding, the suspect, damaged and moved flags, the saved line deleted | 6 of 6 CAUGHT |
| R22's extras: sample rate ignored, margin ignored, suspect trials not skipped, "saved" recomputed in the `now` branch | 4 of 4 CAUGHT |
| R22's extra: the moved tolerance widened to 5 samples | MISSED, as in round 2. At most 0.08 ms, so a coverage note only. |
| Mine: "saved" over the trials `analyseTrials` would keep | CAUGHT |
| Mine: "saved" set only after the flag return (ok rows only) | CAUGHT |
| Mine: "saved" from the file only when no trial is suspect or damaged | CAUGHT |
| Mine: "saved" = "now" on ok rows | CAUGHT |

### Q4. R22-F04: does the CLI run through a junction or symlink, and still not run when imported? Is the `try`/`catch` safe?

**Through a junction: yes.**

- `node <r23\junc>\tools\bench_recheck.mjs validation/ipad_runs`: exit 0, 22 table lines.
- `cd junc`, then `node tools/bench_recheck.mjs`: 22 lines.
- Under the old guard, R22 saw 0 lines here.
- **A file symlink was NOT_RUN**, for lack of privilege. By reasoning only: `realpathSync` resolves a symlink the same way as a junction.

**Other path forms still work.** Each gave exit 0 and 22 lines:

- `tools/…`, `./tools/…` and `tools\…`;
- `C:\…` and `c:\…`;
- the Git Bash form `/c/…`;
- the wrong case, `TOOLS\Bench_Recheck.mjs`;
- `tools/../tools/…`.

A `\\?\C:\…` path fails in Node's own loader, with exit 1 and an error, before the guard runs.

**Not run when imported: yes.** None of these printed a table, and each exported `recheckRun`:

- an import by `r22\imp.mjs`, directly and through the junction;
- `node -e "import(…)"`;
- `node --input-type=module -e` with an extra argument that is not a file.

The 89-test suite imports it too.

**The `try`/`catch` is safe.**

- Both sides of the comparison go through `realpathSync` (`bench_recheck.mjs:76-82`).
- It throws only when `argv[1]` is not a resolvable path, as with `node -e` plus an extra argument (tested). `false` is then right, because the module is not the entry point.
- When the script is the entry point, Node has just loaded `argv[1]`, so `realpathSync` of it should not fail.
- If it ever did, the guard would fall back to the old silent no-op. I could not construct such a case.

### Q5. Regression

- **`onset.js`:** identical to R22's copy (`diff --strip-trailing-cr`). Its digest, `4be0ae9f…`, is the same in rounds 2 and 3.
- **`bench_sim.mjs`:** the diff against R22's copy is only the 25-line block added after line 201. Its output differs only by the new table.
- **`bench_recheck.mjs`:** the diff is only the imports (`realpathSync`, `fileURLToPath`) and the guard (`:75-82`). Its output is byte-identical to R22's.
- **`test_bench_onset.mjs`:** only the `round_trip_ms` filter (`:740-741`) and the new case (`:782-790`) changed. No earlier assertion was removed.
- **Tests:** 255 Python OK, 89 JS pass.
- **R21's revert suites on this snapshot:**
  - `reverts_008.py`: **21 of 21** fail ("missed 0 of 21");
  - `reverts_bench.py`: **75 of 75** fail, JS and Python;
  - both baselines pass.
- As far as these checks reach, nothing that R14–R22 passed is undone.

## Findings

### M1-ipad-008-R23-F01 — Minor — the record puts the iPad's 12/16 runs in the near-threshold case that `AGREE_MS` bounds, but they were timed by the matched filter alone

- **Where:** `validation/ipad_bench.md:593-599`, the paragraph "Reflections, near-threshold click":
  - "`AGREE_MS` bounds this case at 3 ms, because the threshold detector also fires."
  - "The iPad's 12/16 runs sit in this band, with margins of −1.42 to 0.63 dB."
  - "At about 3.5 dB per volume step, 13/16, and perhaps 14/16, would too."
- **Requirement:** packet Q1 ("Is each figure's bound now attributed correctly?"), and the user's decision that the residual be stated accurately.
- **Evidence** (read from the JSON with `r22\margins.mjs`, run on my copy):

  | Run | Volume | Threshold detector fired | `onset_method` |
  |---|---|---|---|
  | `160554Z` | 12/16 | 0 of 20 trials | `matched_filter` 20/20 |
  | `160722Z` | 12/16 | 1 of 20 | `matched_filter` 20/20 |
  | `161230Z` | 12/16 | 3 of 20 | `matched_filter` 20/20 |
  | `161412Z` | typed "12/12" | 0 of 20 | `matched_filter` 20/20 |

  - **Few crossings.** Only 4 of the 60 trials at 12/16 had a crossing (4 of 80 counting the "12/12" run). Most margins are negative: the peak is below the threshold, so there is no crossing.
  - **The wrong case.** For 56 of 60 trials the case is "matched filter alone". The record's own closing table (`:628`) says no rule bounds it (4.50 / 7.10 ms early, in simulation). These trials are not in the 3 ms `AGREE_MS` case.
  - **The simulated click differs.** At −39.0 dBFS in the sweep, the threshold detector fires in most trials: 776, 499 and 460 leading-edge onsets of 900 (`:524-526`). The iPad's 12/16 clicks sit lower in the band than that simulated case.
- **Failure scenario.** A reader takes the 12/16 runs, the lower-volume setting in the series, to be covered by a 3 ms worst case. In fact their onsets fall in the case with no detector bound.
- **Why Minor.** No verdict changes on this iPad:
  - its bias was measured directly: the matched filter read 0.83–1.25 ms late;
  - even 7.1 ms early would be inside the 18.8 ms headroom.
- **Proposed fix** (wording only, consistent with the user's decision). For example: "The iPad's 12/16 runs sit at the bottom of this band (margins −1.42 to 0.63 dB). The threshold detector fired in only 4 of their 60 trials, so their onsets are the matched filter's alone: the unbounded case below, not this one. On this iPad that case was measured directly." Apply the same caveat to 13/16 and 14/16, or drop that clause.
- **Verification:** re-read the paragraph against the `margins.mjs` output: threshold counts 0 / 1 / 3 / 0, and `onset_method` `matched_filter` 20/20 in each run.
- **Disposition under §8 (last round):** carried forward to the Elephant as a wording correction. It does not need a review of its own.

### M1-ipad-008-R23-F02 — Minor — small leftovers: "a few ms" for late errors, a stale 2.7 ms in the code comment, and the status's simulation maxima read as ceilings

- **Where and evidence:**
  1. **"Early or late by a few ms."** `ipad_bench.md:618-619` says "an onset that is not a loud click's leading edge can be early or late by a few ms, and the run can still pass". The record's own figures disagree for late errors:
     - the reflections table (`:515-516`) has the matched filter alone 12.0 / 12.1 ms late (12.1 ms × ±1, kept 100/100);
     - the weak-click table (`:607`) says "about 12 ms late".

     Late is the conservative direction, so only the wording is affected. R22-F01 proposed saying "early error" where only early errors are meant; this sentence still pairs "late" with "a few ms".
  2. **The code comment.** `onset.js:73-76` was unchanged this round by design, and still says "up to about 2.7 ms early … (simulation, tools/bench_sim.mjs delay sweep)".
     - That is accurate for its cited source: seed 1, 2.67 ms.
     - The record now gives 2.98 ms over 4 seeds, and the 3 ms `AGREE_MS` bound.
     - The comment does not mention the matched-filter-alone case, which no rule bounds.
  3. **The status line.** `DEVELOPMENT_STATUS.md:128-130` says "can be up to 4.5 ms early at gain 0.85, or 7.1 ms at gain 1.0, in simulation".
     - These are maxima over 4 seeds; R22 saw 5.85 ms at gain 0.9.
     - The status does not carry the record's "no rule bounds it", so "up to" can read as a ceiling.
  4. **Trivial.** "Under 3 ms" (`:627`) does not match `chooseOnset`'s `> AGREE_MS` test, which keeps exactly 3 ms.
- **Requirement:** packet Q1, and the user's decision that the residual be stated accurately, with its size.
- **Failure scenario:** a maintainer who reads only the code comment or the status takes 2.7 ms, or 4.5 / 7.1 ms, as limits rather than simulation maxima for the matched-filter-alone case. No current verdict changes.
- **Proposed fix:**
  - In the record: "early by up to a few ms, or late by up to about 12 ms".
  - In the comment: "at most `AGREE_MS` (3 ms) near the threshold; not bounded by any rule for matched-filter-only onsets (see validation/ipad_bench.md)". This touches `onset.js`, but only a comment.
  - In the status: add "(simulation maxima over 4 seeds; no rule bounds it)".
- **Verification:** a read-through, and a `diff` showing that only the comment in `onset.js` changed.
- **Disposition under §8:** carried forward. Wording only.

## Open research decisions / evidence gaps

- **The early-onset residual is simulation only.** On this iPad, in its position, the matched filter read 0.83–1.25 ms late. Other positions and rooms were not tried.
- **Intermediate volumes** (13–15/16) were not run.
- **Safari's default voice processing** is still not fully known. Only the explicit `noiseSuppression` and `autoGainControl` requests are known to be ignored.
- **The render-quantum step's trigger** is unidentified.
- **Output delay alone** is unmeasured (R17-F05).
- **The 100 ms target** is a candidate, not research-approved.

## Verdict

**PASS_FOR_SCOPE** for the `M1-ipad-008` round-3 fix verification, on this snapshot: the content in `packet-round-3.md`, now committed as `bd350d1`.

- **What passes:**
  - **R22-F01.** The new table reproduces verbatim. The closing table and the status match it. Each bound is correctly attributed: `AGREE_MS` near the threshold, and no rule for the matched filter alone.
  - **R22-F02.** All four statements are fixed against the JSON files.
  - **R22-F03.** The fixture's `round_trip_ms` follows `analyseTrials`. Both of R22's missed variants, and four more of my own, now fail the suite.
  - **R22-F04.** The CLI runs through a junction (22 lines) and does not run when imported. The `try`/`catch` is safe.
  - **Regression.** 255 Python OK and 89 JS pass. 21 of 21 and 75 of 75 reverts fail. The simulation and re-timing outputs reproduce.
  - **The user's decision on R21-F01 stands:** the detector is unchanged.
  - **No Blocker or Major** was found.
- **What remains:** two Minors, both wording only, carried forward under §8:
  - **F01:** the iPad's 12/16 runs were timed by the matched filter alone, so they are not in the case `AGREE_MS` bounds;
  - **F02:** small leftovers in the record, the code comment and the status.
- **What this verdict does not cover:**
  - the detector on the iPad beyond the 8 runs;
  - the page in Safari;
  - any acoustic claim beyond simulation and the 23 JSON files;
  - output delay alone;
  - participant use.

## Snapshot

The SHA-256 digests below are of the working-tree files. I verified them with `sha256sum` at the start and the end of this review, and all match the packet.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `4be0ae9f26d7141cb2efd30c52f33ffcc7b4e04429ac0dcf089f638069216ad9` |
| `tools/ipad_bench/bench.js` | `ed21e96e28ed03c559b69e71cf98970c8c597fcc0c79b2e83c88fc2f3a18d55f` |
| `tools/ipad_bench/index.html` | `428359e87f9ee1f5127b50cff65b02fbe4c659400a514e64ddb2d2a6e69cee93` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `tools/bench_server.py` | `936747905b1fce92a67203f05ee6df905dd33bbcf5dc4d61181fa980ef9031c1` |
| `tools/bench_sim.mjs` | `bd42217c71cbad6eaf0aa0558eac21e6a51f28d0f4c05db38315bb0cdb6aae70` |
| `tools/bench_recheck.mjs` | `1d022147f1400b8a35af8b16955fe339bfefe66e8adefb90987645057160b588` |
| `tests/test_bench_onset.mjs` | `6b94d708f6740f8f97a7ff4e8a86c8fd5f489a14cf8bc97a97b6a3923df45a2c` |
| `tests/test_bench_server.py` | `ea412a1126f96a082b3b20f3a821df52ebb26e6a7eb1a9029b1c3d894024cb02` |
| `validation/ipad_bench.md` | `d60de379b1d2288ba4cc23b8cff8b8f0f0c04d3b5a4150f0ef8a538a59da990c` |
| `DEVELOPMENT_STATUS.md` | `3ae0ddab48be59de7f4c30e73d9a6738f0350bce650932ef7bf9bd61b1c5951c` |
| `README.md` | `b627c6c1b345ddfba60e35c1c11c27371dae9bc11d264e3e05bbec0eac41d40c` |

The 23 run files are unchanged: byte-identical to R22's copy. During this review the Git base moved from `e446b0c` to `bd350d1`, by a commit I did not make. The tree is clean at `bd350d1`.

## Evidence

All checks were run in the `…\scratchpad\r23\` copies on 2026-12-02. No device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 255 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 89 pass |
| `node tools/bench_sim.mjs` | PASS | 354 s; 70 table lines, all in the record; only the new table differs from R22's output |
| `node tools/bench_recheck.mjs` | PASS | 22 lines, identical to R22's output |
| `bench_recheck` reverts (13 of R22's, 4 of mine) | PASS | 16 of 17 caught. The miss is the 5-sample tolerance, a coverage note only. |
| CLI guard: 8 path forms, a junction, imports | PASS | 22 lines each when run as a command; nothing when imported |
| `reverts_008.py` (21) and `reverts_bench.py` (75) | PASS | 21 of 21 and 75 of 75 fail; both baselines pass |
| A file symlink, a `subst` drive, a UNC path | NOT_RUN | no privilege for the symlink; the other two would change system state or use SMB |

## Reviewer permissions

These are unchanged from `packet.md`. I wrote nothing inside `09_nemotron` except this report.
