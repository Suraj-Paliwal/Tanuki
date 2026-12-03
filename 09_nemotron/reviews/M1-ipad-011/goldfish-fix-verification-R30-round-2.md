# Goldfish review — M1-ipad-011 / fix-verification of R29-F01..F04 / R30 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `reviewers/GOLDFISH.md`, `reviews/M1-ipad-011/packet-round-2.md`, `packet.md` (for permissions and the round-1 snapshot), R29's report and `resolution.md`. Because this is a fix verification, I read R29's findings. I saw no other verdict for this round.
- **Snapshot:** packet `M1-ipad-011` round 2, base `bd350d1` plus the uncommitted working tree.
  - All 9 round-2 digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - Round-1 `packet.md` digests: the 12 files that round 2 calls unchanged still match (`vad.html`, `test_vad_assets.py`, `goal.md`, `decisions.md`, `bench_server.py`, `vad_core.js`, the reference, the manifest and the four iPad result files). The four that differ are the files round 2 re-pins.
  - `git status --short` at the end is identical to the start (`r30\git_status_start.txt`), and HEAD is still `bd350d1`.
  - `vad.js` `a540d4b3…` against R29's `8090b61c…` (ignoring line endings): the only changes are `markCrumb(extra)`, the hidden fields and the `unloaded` fields in the two handlers, the `warning:` line in `show()`, and the `res.warnings` rule.
- **Stage/lenses:** fix verification of R29-F01..F04. Lenses: correctness of the breadcrumb, wake-lock and warning logic; the paced-cost wording against the four iPad result files; overstatement and understatement; record consistency; regression. The readiness questions are Q1–Q5 of the round-2 packet.
- **Files inspected:** `tools/ipad_bench/vad.js` (all of it); `src/bench/vad_core.js` (`timingSummary`); `validation/vad_probe.md` (lines 150–295); the four `validation/ipad_runs/20261202T02*-ipad_vad_probe.json` (every summary field and the events); `DEVELOPMENT_STATUS.md` (current state, the files table, active checkpoint, next action); `README.md` (test counts); `reviews/INDEX.md`; `reviews/M1-ipad-010/resolution.md` (R26-F02 row); `reviews/M1-ipad-011/resolution.md`.
- **Executed.** Everything ran under `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r30\`, on full copies of `09_nemotron` in `r30\proj` (headless) and `r30\proj2` (reverts). `PYTHONDONTWRITEBYTECODE=1`, loopback only, ports 8301–8307, no audio device, no web, no installs.
  - `python -m unittest discover -s tests -p "test_*.py"`: **265 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs`: **101 pass, 0 fail**.
  - `node --check` on the real `vad.js`: OK.
  - `r30\rev\myrev.py`, `reverts_bench.py` and `reverts_008.py` are R29's copies with only `SRC` changed to `r30\proj2`. Outputs are in `r30\rev\*_out.txt`.
  - Headless Edge used `--headless=new`, a fresh `--user-data-dir` per run under `r30\hl\prof_*`, `--virtual-time-budget=200000` and `?auto=1`. It ran against `r30\hl\hl.py`, R29's copy of the loopback server serving `r30\proj`. The variants are made by `r30\hl\mkvar.py` from the current `vad.js`, and the outputs are in `r30\hl\out_<v>\`. `vad.js` was restored afterwards, and its digest re-verified as `a540d4b3…`. The variants:
    - **orig:** unchanged.
    - **B:** the lock is released 2 s into the run.
    - **C:** the page is hidden 2–3 s into the run, and the crumb is logged at 2 s, 3 s, 12 s and 25 s.
    - **D:** the page is hidden, then reloaded.
    - **E:** a plain reload while visible.
    - **F:** `navigator.wakeLock` is removed.
    - **G:** the page is hidden from 2 s and stays hidden, and the crumb is logged at 12 s and 25 s.
- **NOT_RUN:**
  - Anything in Safari or on the iPad: whether Safari fires `visibilitychange` before it suspends or kills a page on screen lock, and whether it fires `pagehide` on an app switch or screen lock.
  - A real out-of-memory kill.
  - Any web source.

## My understanding

The probe page loads Silero (via ONNX Runtime Web) and TEN VAD in Safari. It runs a synthetic signal through each detector twice: back to back ("burst") and at the live pace ("paced"). It checks the outputs against a Node reference and posts the result.

- A run fails if the page was hidden, or if the wake lock was released before the page's own end-of-run release.
- With no wake lock at all, the run now carries a saved and displayed warning instead of failing.
- A `localStorage` breadcrumb survives a killed page. It should now say whether and when the page was hidden, and whether it was then unloaded, so that a reload can be told apart from a kill after backgrounding.
- The record must state the iPad paced cost only as bounds the 1 ms clock supports, and say what the live stage must measure.

## Answers to the readiness questions

### Q1 / F01 — paced-cost wording

The fix does most of what R29 asked:

- "About 10 times slower" and "about 6%" are gone from `vad_probe.md`, `DEVELOPMENT_STATUS.md` and `README.md` (grep).
- The burst means are called exact, and the paced means not exact.
- The soak claim is limited to "a slowdown of a whole millisecond or more".
- A requirement for the live stage is written down.

The figures it quotes are right: 2.021, 0.979 and 2.001 lie within 0.03 of a whole number, and the per-minute means are 2.00, 2.00, 2.00, 2.01 and 2.00.

Three statements still go beyond the files (R30-F01):

- the headline per-call bound;
- the lower bound for Silero;
- "the same whole number for all 937 calls".

The `vad.js` comment R29 also cited is unchanged. The live-stage requirement sits only in `vad_probe.md`, and one of its two suggested methods is not known to work (R30-F01).

### Q2 / F02 — warning, not failure

The choice is sound, on the page's own premise that a screen lock hides the page, and a hidden page already fails the run.

Headless F: both detectors PASS. The result has `warnings: ["no screen wake lock: …check Auto-Lock is Never"]`, which is saved in the posted JSON, and the screen shows a `warning:` line. orig has `warnings: []`.

The premise rests on Safari firing `visibilitychange` before it suspends a page. That is an open evidence gap, as R29 noted, and it applies equally with a lock held. The warning line is not styled differently from a PASS. That is cosmetic, and not a finding.

### Q3 / F03 — breadcrumb

- **`markCrumb` cannot throw or corrupt the crumb.** The read, `JSON.parse` and the write are all inside `try`. It merges only into an existing crumb, and does nothing outside a run.
- **Fields while hidden.** Headless C and G, read while hidden, show `visibility: "hidden"`, `hidden_during_run: true` and `hidden_at_iso`, and no `unloaded`.
- **Fields after an unload.** Headless E (a plain reload) gives `INTERRUPTED` with `unloaded: true` and `unloaded_at_iso`, and so does D (hide, then reload).

So the distinction works headless, and **the `unloaded` mark is now exercised headless (by R30)**. The record and the resolution still say it is not exercised. They also say a headless page "cannot be hidden or unloaded mid-run without a patch", but a patch in a scratch copy is the method already used for the wake-lock evidence.

**New defect (R30-F02):** the next stage write erases `hidden_at_iso`, so the crumb does not reliably say *when* the page was hidden.

The honesty of the meaning of `unloaded`: the record's reading ("hidden without `unloaded`: hidden, then killed") assumes Safari does not fire `pagehide` on a screen lock or app switch. That is not verified. It is listed under evidence gaps.

### Q4 / F04 — counts and lists

Most of the drift is fixed:

- `DEVELOPMENT_STATUS.md:49-53` reads 366 = 265 + 101 with 10 asset tests, and I reproduced 265 and 101.
- `README.md:19-20` reads 265 and 101.
- M1-ipad-010 and -011 are in the uncommitted list (`:166-173`).
- The R26-F02 row says "Decided 'Yes' on 2026-12-02 (D12…)".

Two stale items remain (R30-F03):

- the files table at `DEVELOPMENT_STATUS.md:79`;
- `reviews/INDEX.md`, which has no `M1-ipad-011` row.

### Q5 — regression

- **Headless B:** an early release gives Silero FAIL with "the screen wake lock was released before the run ended" (`end_of_run: false`). The TEN run that follows PASSes. R28-F01 holds.
- **Headless C and G:** a hidden page gives FAIL with "the page was hidden during the run". In G, TEN also fails, because the page stayed hidden.
- **Headless orig:** both PASS. The release is `end_of_run: true`, and `warnings` is empty.
- **Revert suites:**
  - `myrev.py`: 9 of 9 reverts fail.
  - `reverts_bench.py`: 75 of 75 fail, both baselines pass, and R18-F09 fails with `errors=1`, as before.
  - `reverts_008.py`: 21 of 21 fail.
- **Tests:** 265 Python and 101 JavaScript pass.

## Findings

### M1-ipad-011-R30-F01 — Minor — the paced bounds are still slightly overstated in three places, and the `vad.js` comment R29 cited is unchanged

- **Where:**
  - `validation/vad_probe.md:259-261` ("Silero takes at most 3 ms of each 32 ms frame (9.4%)");
  - `:273-278` ("start lateness was the same whole number for all 937 calls"; "Silero's between 1 and 3 ms");
  - `DEVELOPMENT_STATUS.md:182-184` ("at most 9.4% (Silero) … of a frame");
  - `resolution.md` F01 row;
  - `tools/ipad_bench/vad.js:158-159`;
  - `vad_probe.md:281-284` (the live-stage requirement).
- **Requirement:** R29-F01's fix ("give the paced cost as bounds"); `AGENTS.md`: state only what the evidence shows; packet Q1 ("without overstating or understating; are the bounds right; is the live-stage requirement clear enough to act on").
- **Evidence (from the four result files, using `timingSummary` in `vad_core.js:146-157`):**
  1. **Per-call upper bound.** On a 1 ms clock, a reading of k means a true time in (k−1, k+1). In run `021241Z` the paced steady max is 3, and in `022001Z` it is 3 (`max_ms`).
     - In run `021241Z`, with median 2 and p95 2, the mean of 2.021 needs about 20 more calls reading 3 than reading 1 or less, over 932 calls.
     - Those calls may have taken up to 4 ms, which is 12.5% of 32 ms, not 9.4%. "At most 3 ms of each 32 ms frame" is therefore not supported per frame.
     - As a bound on the mean, the right figure is reading mean + 1: 3.02 ms (9.4%) for run 1, and 3.00 for the soak.
     - TEN VAD's "at most 2 ms (12.5%)" is right, both per call (max reading 1) and for the mean.
  2. **Lower bound.** The ORT 1.22.0 run (`022201Z`) has a paced mean of 1.731 with median 2. About 27% of its calls read 1 ms, which places them in (0, 2). "Silero's between 1 and 3 ms" holds for a call that reads 2, not for Silero in general. This understates nothing that planning depends on, but it is stated as a general fact.
  3. **"The same whole number for all 937 calls."** The result files keep only n, median, p95 and max (no minimum and no per-call array). Run 1 has lateness median = p95 = max = 3, which shows that at least 469 of 937 calls started exactly 3 ms late. It says nothing about the lower half. The files support "at least half", not "all". The near-integer means still support the fixed-phase explanation, and the bounds do not depend on it.
  4. **The `vad.js` comment.** `vad.js:158-159` still says the steady mean is "accurate as a mean even when the clock is too coarse … (rounding errors average out)". `summarise()` is used for the paced part too, and `show()` prints the paced mean to three decimals. R29 listed this comment in F01, and it now contradicts the record.
  5. **The live-stage requirement.** It appears only in `vad_probe.md`. `DEVELOPMENT_STATUS.md` Next action 2 ("live microphone cost") does not carry it. Of its two methods, "a group of back-to-back calls in each slot" is concrete. "The audio thread's own timing" is not shown to give sub-millisecond resolution in Safari's AudioWorklet: render-quantum time is 2.67 ms at 48 kHz, and no `performance.now()` there is established. That method may not be able to meet the requirement.
- **Proposed fix:**
  - Say "the mean paced cost is at most ≈3.0 ms of 32 (9.4%) for Silero and < 2 ms of 16 (12.5%) for TEN VAD; single Silero calls that read 3 ms may have taken up to 4 ms (12.5%)", and match this in the status and the resolution.
  - Say "a call reading 2 ms took between 1 and 3 ms".
  - Say "at least half of the 937 calls (median = p95 = max = 3)".
  - Qualify the `vad.js` comment to cover burst only, or make `show()` mark the paced mean as a bound.
  - Copy the requirement into Next action 2, naming the grouped-calls method, or a worklet method once its clock resolution has been shown.
- **Verification:** read the edited lines against `paced.steady.max_ms`, `steady_mean_ms` and `start_lateness` in the four files.
- **Scope blocked:** none for synthetic work. It limits what the live-stage budget may take from this record.

### M1-ipad-011-R30-F02 — Minor — `hidden_at_iso` (and any `markCrumb` field) is erased by the next stage write, so the breadcrumb does not reliably say *when* the page was hidden

- **Where:** `tools/ipad_bench/vad.js:259-263` (`res.crumb()` builds a fresh object), `:302` (`setCrumb(res.crumb())` every 500 paced calls), `:87-98`; `validation/vad_probe.md:220` ("records whether and when the page was hidden (`hidden_during_run`, `hidden_at_iso`)"); the comment at `vad.js:81-82` ("and when").
- **Requirement:** R29-F03's fix (`hidden_at_iso`) and the record's claim.
- **Evidence:** `setCrumb` replaces the whole crumb with `res.crumb()`, which does not carry `hidden_at_iso`, `unloaded` or `unloaded_at_iso`.
  - In headless C, the crumb at 2 s, 3 s and 12 s has `hidden_at_iso: …42.944Z`. At 25 s, after the "paced 16 s" stage write, it is `{…"stage":"paced 16 s",…,"visibility":"visible","hidden_during_run":true}` with no `hidden_at_iso`.
  - Headless G, with the page still hidden, is the same at 25 s: `visibility: "hidden"`, `hidden_during_run: true`, and no `hidden_at_iso`.
  - Stage writes come every 16 s for Silero and every 8 s for TEN VAD, including throughout the 5-minute soak. A page hidden and then killed more than one write later therefore reports that it was hidden, but not when. `hidden_during_run` survives because it is recomputed from `events`.
  - `unloaded` is not affected in practice, because no stage write follows an unload. The exception is a bfcache restore, and that run fails anyway.
- **Proposed fix:** keep the hide and unload marks on `res`, or in a module variable that `res.crumb()` spreads in. Alternatively, have `setCrumb` merge into the existing crumb for the same run. Then make the record's "and when" true, or drop it.
- **Verification:** headless C/G as in `r30\hl\mkvar.py`: the 25 s crumb still has `hidden_at_iso`. Headless E still shows `unloaded: true`.

### M1-ipad-011-R30-F03 — Minor — two stale records remain after R29-F04

- **Where:**
  - `DEVELOPMENT_STATUS.md:79`, the files table: "`tests/` | 338 tests: 255 Python …, 83 JavaScript". The current figures are 366 = 265 + 101, as line 49 says.
  - `reviews/INDEX.md`: no row for `M1-ipad-011`. Its last rows are M1-ipad-010 rounds 1–3, and the R28 row still says the R28 Minors are "carried to `M1-ipad-011`; not yet run on the iPad", although the iPad has since run.
  - `validation/vad_probe.md:220` and `resolution.md` F03 row: "the `unloaded` mark is not exercised" and "a headless page cannot be hidden or unloaded mid-run without a patch". R29 (variant E) and R30 (D, E) exercised it headless using scratch patches, the same method as the wake-lock evidence in `:219`. The Evidence table also has no row for the R29-F02 no-wake-lock headless check, which `resolution.md` reports.
- **Requirement:** `AGENTS.md` ("Update `DEVELOPMENT_STATUS.md`, relevant validation records and `reviews/INDEX.md` when a checkpoint changes"); packet Q4.
- **Evidence:** as quoted above (grep and read).
- **Proposed fix:**
  - Update `:79` to 366 = 265 + 101, or point it to line 49.
  - Add M1-ipad-011 round 1 (R29, PASS_FOR_SCOPE, 4 Minors fixed) and round 2 (R30) rows to `INDEX.md`, and note in the R28 row that the iPad has since run.
  - Change the `unloaded` wording to "exercised headless with a patched reload (R29-E, R30-D/E); not in Safari".
  - Add an Evidence row for the no-wake-lock run.
- **Verification:** read the lines.

## Open research decisions / evidence gaps

- **Research-owned,** unchanged from R29 (gates for stimulus freeze or deployment, not this probe): approval of the English arm, the English voice, the per-language detector profile, and the detector licence (`goal.md` §14, D12).
- **Evidence gaps.** These gate interpretation of a future iPad `INTERRUPTED` result, and the live-stage budget:
  - Whether Safari 27.2 on iPadOS fires `visibilitychange` before it suspends or kills a page on screen lock. The F02 warning-not-failure argument depends on it.
  - Whether Safari fires `pagehide` on a screen lock or app switch. If it does, "hidden without `unloaded`" cannot occur, and the F03 distinction would not separate a kill after backgrounding from a reload.
  - No automated test pins the F02 warning or the F03 crumb fields. They are shown only by headless runs of patched copies; `vad.js` has no unit tests. A revert would not be caught by the suites.
  - The current `vad.js` (`a540d4b3…`) has not run on the iPad. The four results came from `be616311…`.
  - The paced cost per call (R30-F01). Memory, a real out-of-memory kill, the live microphone, end-of-speech delay and accuracy are all stated in the record as not shown.

## Verdict

**PASS_FOR_SCOPE** for M1-ipad-011 round 2: the fixes for R29-F01..F04.

- There are no Blockers and no Majors.
- **R29-F02 is fixed** and shown headless: the warning is saved and displayed, and both detectors PASS.
- **R29-F03 is fixed** in its main intent. Hidden-only and unloaded crumbs are distinguishable headless (C, G vs D, E), and `markCrumb` cannot throw or corrupt the crumb. R30-F02 is a residual: `hidden_at_iso` is lost at the next stage write.
- **R29-F01 is largely fixed.** The overstated figures are withdrawn and a live-stage requirement is recorded. R30-F01 tightens three remaining statements and the unchanged code comment; the conclusion that the cost is small holds.
- **R29-F04 is fixed** where R29 pointed. R30-F03 covers the remaining stale files row, the missing INDEX rows, and the "not exercised" wording.
- **Regression:** R28-F01's early-release failure and the hidden-page failure still work. 9/9, 75/75 and 21/21 reverts fail; 265 Python and 101 JS tests pass.

All three findings are Minor record or robustness items. They should be fixed before the live stage relies on the paced figure or on an iPad `INTERRUPTED` crumb.

**This verdict does not cover:** the current page in Safari or on the iPad; Safari's event order on screen lock, app switch or unload; a real out-of-memory kill; detector accuracy; the live microphone path; any web source; or research approval of the bilingual protocol.

## Reviewer permissions

As listed in `packet.md`. I wrote nothing inside `09_nemotron` except this report. The scratch `vad.js` was restored after the headless variants (`a540d4b3…`). I stopped only the loopback servers and headless Edge processes I started (ports 8301–8307), and no python process remains. I did not run `m011\p_r29.py`.
