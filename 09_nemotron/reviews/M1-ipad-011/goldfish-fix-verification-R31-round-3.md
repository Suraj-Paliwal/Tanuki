# Goldfish review — M1-ipad-011 / fix-verification of R30-F01..F03 / R31 / round 3

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `reviewers/GOLDFISH.md`, `reviews/M1-ipad-011/packet-round-3.md`, R30's report and `resolution.md` (round 2). Because this is a fix verification, I read R30's findings. I saw no other verdict for this round.
- **Snapshot:** packet `M1-ipad-011` round 3, base `bd350d1` plus the uncommitted working tree.
  - All 5 round-3 digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `git status --short` at the end is identical to the start (`r31\git_status_start.txt`), and HEAD is still `bd350d1`.
- **Stage/lenses:** fix verification of R30-F01..F03. Lenses: paced-cost bounds against the four iPad result files; overstatement and understatement; correctness of the breadcrumb carry-over in `vad.js`; record consistency; regression. Readiness questions Q1–Q4 of the round-3 packet.
- **Files inspected:** `tools/ipad_bench/vad.js` (all); `validation/vad_probe.md` (lines 200–310: Evidence table, iPad results, what it shows and does not show); the four `validation/ipad_runs/20261202T02*-ipad_vad_probe.json` (every `burst`/`paced` summary, `steady_mean_ms`, `start_lateness`, `per_minute_mean_ms`, `all_calls`, warm-up calls); `DEVELOPMENT_STATUS.md` (current state, files table, uncommitted list, Next action); `README.md` (test counts); `reviews/INDEX.md`; `reviews/M1-ipad-011/resolution.md`; the author's headless output `m008\hl_out9`.
- **Executed.** All under `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r31\`, on full copies of `09_nemotron` in `r31\proj` (headless, tests) and `r31\proj2` (reverts). `PYTHONDONTWRITEBYTECODE=1`, loopback only, no audio device, no web, no installs.
  - `python -m unittest discover -s tests -p "test_*.py"`: **265 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs`: **101 pass, 0 fail**. `node --check` on `vad.js`: OK.
  - **Breadcrumb unit harness** `r31\crumb_unit.mjs`: extracts `CARRIED`/`setCrumb`/`clearCrumb`/`takeCrumb` from the real `vad.js` and runs them against a stub `localStorage` (no crumb; crumb with all four marks; marks `false`; corrupt JSON; array; number; string; `getItem` throwing; `setItem` throwing; clear-then-set; take-then-set).
  - **Headless Edge** (`--headless=new`, fresh `--user-data-dir` per variant under `r31\hl\prof_*`, `--virtual-time-budget=200000`, `?auto=1`, ports 8311–8314) against `r31\hl\hl.py` (R30's loopback server copy) serving `r31\proj`. Variants made by `r31\hl\mkvar.py` from the current `vad.js` (`835f5989…`); `vad.js` restored afterwards and re-verified `835f5989…`. Outputs in `r31\hl\out_<v>\`:
    - **orig:** unchanged.
    - **P:** page hidden 2–3 s into the first (Silero) run; the crumb logged every 3 s through both runs and after.
    - **Q:** page hidden 2–3 s, then reloaded at 25 s; crumb logged every 3 s on the reloaded page.
    - **E:** plain reload at 2 s. **Inconclusive**: the reload hook did not fire and the posted files are not in `out_E`; I do not rely on it. Q covers the reload path.
  - Revert suites (R30's copies with only `SRC` → `r31\proj2`, outputs in `r31\rev\*_out.txt`): `myrev.py` **9 of 9** reverts fail; `reverts_008.py` **21 of 21**; `reverts_bench.py` **75 of 75**, both baselines as in R30, R18-F09 `errors=1` as before.
- **Process note (self-reported).** My first headless launch used a run script whose working path still pointed at `scratchpad\r30`. I stopped it within about a minute and stopped only the processes it had started (identified by the `scratchpad\r30`/`r31` profile paths and my `hl.py`). It had served R30's scratch `proj` (unchanged, `vad.js` still `a540d4b3…`), reused R30's `prof_orig` profile, and written one stray result into `r30\hl\out_orig`, which I moved to `r31\hl\stray_r30_out_orig_031106Z.json`. Nothing in `09_nemotron` was touched; no results from that launch are used here.
- **NOT_RUN:** anything in Safari or on the iPad; a real out-of-memory kill; any web source; `m011\p_r30.py` (as instructed).

## My understanding

The probe page runs Silero (ONNX Runtime Web) and TEN VAD in Safari on a synthetic signal, back to back ("burst") and at the live pace ("paced"), checks outputs against a Node reference and posts the result. Because the iPad's `performance.now()` steps in 1 ms, the record may state the paced cost only as bounds the files support: the mean within 1 ms of its reading, and each call within 1 ms of its reading. A `localStorage` breadcrumb survives a killed page; since R30-F02 the hidden and unloaded marks must survive later stage rewrites of that breadcrumb within a run, but must not leak into the next run. The status, INDEX and evidence rows must agree with the review history.

## Answers to the readiness questions

### Q1 / R30-F01 — paced bounds

Checked against the four files:

| Statement in `vad_probe.md` | File values | Verdict |
|---|---|---|
| Silero mean at most 3.02 ms of 32 (9.4%) | run 1 paced mean 2.0215 (+1 = 3.02); soak 2.0011; 1.22.0 1.7307 | correct (3.0215 rounds to 3.02; 9.44%) |
| TEN VAD mean at most 1.98 of 16 (12.4%) | 0.9786 + 1 = 1.979; 12.37% | correct |
| Slowest Silero call read 3 ms, under 4 ms (12.5%) | paced `steady.max_ms` 3 (run 1, soak), 2 (1.22.0); `all_calls.max_ms` same | correct |
| Slowest TEN VAD call read 1 ms, under 2 ms (12.5%) | `max_ms` 1 | correct |
| Ranges 1.02–3.02 (1.31.1), 0.73–2.73 (1.22.0), 0–1.98 (TEN) | as above | correct |
| "At least half the calls started exactly 3 ms late" (run 1) | lateness median = p95 = max = 3, n = 937 | correct |
| Three of four paced means within 0.03 of a whole number | 2.021, 0.979, 2.001; 1.731 not | correct |
| Soak per-minute means 2.00, 2.00, 2.00, 2.01, 2.00; no call over 3 ms | 2.004, 1.997, 1.996, 2.006, 1.998; max 3 | correct |
| Table columns (means, slowest call, lateness) | all four rows match | correct |

The `summarise` comment (`vad.js:169-174`) now limits the averaging argument to the burst part and says the paced mean is known only to within one clock step: accurate. The live-stage requirement in `DEVELOPMENT_STATUS.md` Next action 2 ("measured in a way the 1 ms clock cannot bias, for example by timing groups of calls") is clear and actionable, and the record marks the audio-thread clock as unverified.

Residual: `DEVELOPMENT_STATUS.md:182-184` does not carry the mean/slowest-call split (R31-F01). The burst "These means are exact" is slightly strong (see R31-F01, second point).

### Q2 / R30-F02 — breadcrumb carry-over

- **Carry-over works.** Headless P: the crumb at the "paced 16 s" stage write (14 s after the hide, page visible again) still has `hidden_during_run: true` and `hidden_at_iso` of the hide. Headless Q: the reloaded page reported `INTERRUPTED` at "paced 16 s" with `hidden_at_iso` and `unloaded: true`/`unloaded_at_iso`, matching the author's `hl_out9`.
- **No leak between runs.** In P the crumb is `null` after the failed Silero run, and every TEN VAD crumb that follows has `hidden_during_run: false` and no `hidden_at_iso`. In Q every crumb of the reloaded page's two runs has no hidden or unloaded mark. The harness shows the same for clear-then-set and take-then-set. This holds because `probe()` always ends in `clearCrumb()` (the `try/catch` cannot skip it) and the page start runs `takeCrumb()`, which removes before parsing.
- **Cannot throw.** All `localStorage` access and `JSON.parse` are inside `try`; a non-object previous value (array, number, string, `null`) is handled; `getItem`/`setItem` throwing is swallowed. Only `prev[k]` truthy values are carried, so a `false` is not copied over a fresh value.
- **Edge (not a finding):** if the stored crumb were ever corrupt JSON, `setCrumb` would skip every later stage write and the stale crumb would remain. Only this page writes the key, always via `JSON.stringify`, so this cannot arise in practice.
- **Observation, not a finding:** `markCrumb` writes `visibility: 'hidden'` on hide but nothing on return to visible, so until the next stage write the crumb says `hidden` although the page is visible again (P, 3–16 s). `hidden_at_iso` keeps the latest hide. Neither changes the reading "hidden without `unloaded`".

### Q3 / R30-F03 — records

- Files table `DEVELOPMENT_STATUS.md:79`: 366 = 265 + 101, matching line 49 and `README.md:19-20`, and reproduced. Fixed.
- `reviews/INDEX.md:43-44`: rows for M1-ipad-011 rounds 1 and 2 added, correct. The R28 row (`:42`) still ends "not yet run on the iPad" (R31-F02).
- `vad_probe.md` Evidence table: the no-wake-lock row is added and says no automated test covers it; the breadcrumb row now says the marks were exercised headless with patched pages and that Safari's `pagehide` behaviour is unknown. Fixed.
- `DEVELOPMENT_STATUS.md:171-173` uncommitted list mentions only "the R29 review" for M1-ipad-011 (R31-F02).

### Q4 — regression

- Headless orig: both PASS, `warnings: []`. Headless P: hidden page gives Silero FAIL "the page was hidden during the run", TEN VAD PASS (R28-F01 holds).
- Revert suites 9/9, 21/21, 75/75; tests 265 Python and 101 JS pass.
- The early-release (R30 variant B) and no-wake-lock (F) headless variants were not re-run; the code paths for them (`withWakeLock`, `run()` lines 363–375) are byte-identical to the version R30 exercised apart from the `setCrumb`/comment changes, which do not touch them.

## Findings

### M1-ipad-011-R31-F01 — Minor — the status summary does not separate the mean bound from the slowest-call bound, and "these means are exact" is slightly strong

- **Where:** `DEVELOPMENT_STATUS.md:182-184` ("At the live pace the 1 ms clock only bounds the cost: at most 9.4% (Silero) and 12.5% (TEN VAD) of a frame (R29-F01)"); `validation/vad_probe.md` "What this shows", burst bullet ("These means are exact").
- **Requirement:** R30-F01's fix ("match this in the status"); the round-2 resolution says "Bounds now separate the mean from the slowest call"; `AGENTS.md`: state only what the evidence shows.
- **Evidence:**
  1. The status pairs Silero's **mean** bound (9.4%) with TEN VAD's **per-call** bound (12.5%; its mean bound is 12.4%). Read as a per-frame cost, Silero's 9.4% is understated: a Silero call that read 3 ms may have taken up to 4 ms (12.5%), as `vad_probe.md` itself now says. It cites only R29-F01.
  2. Burst means of quantized readings are unbiased only if call starts fall at random points in a tick (assumed, not shown), and even then carry a sampling error of order 0.5/√932 ≈ 0.02 ms. "Exact" overstates; "accurate to about ±0.02 ms" or "unbiased" would be correct. The conclusion (under 1% of the frame) is unaffected.
- **Proposed fix:** in the status, say "at most 9.4% (Silero) and 12.4% (TEN VAD) of a frame on average; no single call over 12.5%" and cite R30-F01. In the record, replace "exact" with "accurate to a few hundredths of a millisecond".
- **Verification:** read the lines against `paced.steady_mean_ms` and `paced.steady.max_ms` in the four files.
- **Scope blocked:** none. Planning should take its figures from `vad_probe.md`, which is correct.

### M1-ipad-011-R31-F02 — Minor — two small record leftovers

- **Where:** `reviews/INDEX.md:42` (R28 row: "3 Minors (R28-F01..F03) carried to `M1-ipad-011`; not yet run on the iPad"); `DEVELOPMENT_STATUS.md:171-173` (uncommitted M1-ipad-011 items: "… the bilingual-conversation decision and the R29 review").
- **Requirement:** `AGENTS.md` (update `DEVELOPMENT_STATUS.md` and `reviews/INDEX.md` when a checkpoint changes); R30-F03's proposed fix (note in the R28 row that the iPad has since run).
- **Evidence:** the iPad has run (four result files, INDEX row 43 "4 of 4 PASS"), so row 42's "not yet run on the iPad" is stale; the resolution reports F03 fixed but did not change that row. The uncommitted list omits the R30 report, the round-2/round-3 packets and the resolution, all of which are untracked (`git status`).
- **Proposed fix:** append "(the iPad has since run: see M1-ipad-011)" to row 42; extend the uncommitted list to "the R29 and R30 reviews, their packets and the resolution" (and R31 once added). Add the round-3 INDEX row when this review is recorded.
- **Verification:** read the lines; compare with `git status --short`.
- **Scope blocked:** none.

## Open research decisions / evidence gaps

- **Research-owned,** unchanged: approval of the English arm, the English voice, the per-language detector profile and the detector licence (`goal.md` §14, D12). Gates for stimulus freeze or deployment, not this probe.
- **Evidence gaps** (gate interpretation of an iPad `INTERRUPTED` result and the live-stage budget), carried from R30 and recorded by the author:
  - whether Safari on iPadOS fires `visibilitychange` before suspending or killing a page on screen lock, and whether it fires `pagehide` on screen lock or app switch;
  - no automated test pins the no-lock warning or the breadcrumb fields/carry-over; they are shown only by headless runs of patched copies (a revert of `CARRIED` would not be caught by any suite);
  - the current `vad.js` (`835f5989…`) has not run on the iPad; the four results came from `be616311…`;
  - the ±1 ms bounds assume WebKit's coarsened clock is a plain quantization; if it adds jitter, the bound per call could be wider. Not checkable on this PC;
  - the paced per-call cost itself, memory, a real out-of-memory kill, the live microphone, end-of-speech delay and accuracy (stated in the record as not shown).

## Verdict

**PASS_FOR_SCOPE** for M1-ipad-011 round 3: the fixes for R30-F01..F03.

- No Blockers, no Majors.
- **R30-F01 fixed** in the record: every paced bound, range and "at least half" in `vad_probe.md` agrees with the four files, the `summarise` comment is accurate, and the live-stage requirement is in the status and actionable. R31-F01 is a residual wording mismatch in the status summary and one "exact".
- **R30-F02 fixed:** `setCrumb` carries the hidden and unloaded marks across stage writes, does not leak them into the next run, and cannot throw (headless P and Q, unit harness).
- **R30-F03 fixed** where R30 pointed, except the R28 INDEX row; R31-F02 also notes the uncommitted list.
- **Regression:** hidden-page failure holds; reverts 9/9, 21/21, 75/75; 265 Python and 101 JS tests pass.

Both findings are Minor record wording and can be fixed without another review round.

**This verdict does not cover:** the current page in Safari or on the iPad; Safari's event order on screen lock, app switch or unload; a real out-of-memory kill; detector accuracy; the live microphone path; any web source; or research approval of the bilingual protocol.

## Reviewer permissions

As listed in `packet.md`. I wrote nothing inside `09_nemotron` except this report. Scratch work is under `scratchpad\r31`; the scratch `vad.js` was restored (`835f5989…`). I stopped only the loopback servers and headless Edge processes I started (including those from the mis-pathed first launch noted above). I did not run `m011\p_r30.py`.
