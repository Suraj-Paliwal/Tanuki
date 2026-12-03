# Goldfish review — M1-ipad-010 / fix-verification / R27 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md` (§6–§8), `reviews/M1-ipad-010/packet-round-2.md`, the R26 report it rechecks (`goldfish-review-R26-round-1.md`), `resolution.md`, and the earlier `packet.md` (for the round-1 digests only). I used `reviews/M1-ipad-008/goldfish-fix-verification-R22-round-2.md` only as a format model.
- **Snapshot:** `packet-round-2.md`, base `bd350d1` plus an uncommitted working tree.
  - All 15 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `git status --short` and `git diff bd350d1 --stat` were the same at the end as at the start (saved in `r27\git_status_start.txt`, `r27\git_diffstat_start.txt`).
  - `python tools/fetch_vad_assets.py --check` in my copy: 16 of 16 `ok`.
- **How I saw the round-2 changes.** R26's copy (`scratchpad\r26\proj`) still matches all 12 round-1 digests from `packet.md` that I checked (13th, `vad_assets.json`, is unchanged between rounds). I diffed it against my copy of the current tree. Note: `fetch_vad_assets.py`, `vad.html` and `vad_core.js` changed line endings to CRLF in round 2, so their whole-file diffs are mostly whitespace. The substantive changes are small and are described below.
- **Lenses:** fix verification of R26-F01 and F03–F09; regression (R14–R26 guarantees).
- **Executed** (everything in my copy, `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r27\proj`, including `vendor/`; `PYTHONDONTWRITEBYTECODE=1`; loopback only; no audio device; no web; no installs). Node v24.14.0, Python 3.13.9 with the already-installed onnxruntime 1.24.4, Edge headless with scratch profiles on ports 8137–8140.
  - `python -m unittest discover -s tests -p "test_*.py"`: **264 OK**, three runs, all clean.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs`: **100 pass, 0 fail, 0 skipped** (vendor present, so the reference test ran).
  - `node tools/vad_reference.mjs --write`, three times: the written `src/bench/vad_reference.json` was **byte-identical** to the packet digest (`0cdb3eff…`) each time.
  - `r27\exp\pyref_all.py`: an independent Silero reference (my own Python signal generator and framing, native onnxruntime 1.24.4) against the stored reference.
  - Headless Edge `?auto=1` against my own loopback server (`r27\hl\hl_server.py`): normal; with Silero's state carry reverted in `vad.js`; with the model withheld; and a run cut off mid-probe then reopened with the same scratch profile (breadcrumb).
  - `r27\exp\simd.mjs`, `r27\exp\clock.mjs`, `r27\exp\qmean.mjs`, `r27\exp\ramp.mjs`: small Node checks named below.
  - Reverts: `r27\myrev.py` (R26's 35 reverts, the merged-routes one retargeted to the round-2 line, plus 16 of my own for the round-2 fixes) and `r27\myrev_py.py` (the Python ones again, serially; see the note below). Earlier suites: `r27\rev\reverts_008.py` and `r27\rev\reverts_bench.py`, retargeted to my copy.
  - **Intermittent error.** My first combined revert run, made while other suites were running, had its Python baseline end `FAILED (errors=1)`, and one revert reported "caught" only through that error. In isolation the same baseline passed 3 of 3 and that revert passed. I reran all Python reverts serially with failing test names recorded; the figures below are from that run. This matches the unidentified intermittent error R26 recorded; I did not identify it either.
- **NOT_RUN:** anything in Safari or on the iPad; any web source; a run longer than the 30 s paced part in headless (the 5-minute soak was not run).

## My understanding

Round 2 responds to R26's nine Minors. The bench server now rehashes each vendor file when it serves it and returns HTTP 500 on a mismatch, and records when each file was served. The probe page checks the HTTP status of each download, keeps a `localStorage` breadcrumb so an unfinished run is reported as `INTERRUPTED` on the next load, records the clock step and a real SIMD test, reports the first 5 calls apart from the steady figures, adds a paced run (30 s, or 5 minutes for Silero) with start lateness and per-minute means, and compares every output with a stored Node reference (`src/bench/vad_reference.json`, written by `tools/vad_reference.mjs`) within 10⁻³. Tests were added for the filter cutoff, the FIR index, decimate phase across chunks, the running server, the start-up printout and `--check`. The records were updated; F02 (is conversation mode bilingual?) is open with the developer.

## Answers to the readiness questions

### Q1. Is each fix in place by the stated mechanism, and does its test fail when reverted?

| Item | Fixed by the stated mechanism? | Revert caught? |
|---|---|---|
| Serve-time recheck (F04) | **Yes.** `bench_server.py:186-199`: the body is read once, hashed, compared with the pin from `vendor_routes` (now a 3-tuple), and those same bytes are served, so there is no read/serve race. Non-vendor routes have no pin and are unaffected. | **Yes**: removing the check, or an empty `vendor_sha`, fails `test_served_then_refused_after_a_change`. Not caught: recording a refused file as served, and dropping `bench_files_served_at_utc` from the saved result (F02). |
| HTTP status per download (F05) | **Yes.** `fetchOk` (`vad.js:89-93`) is used for the reference and the model. Headless with the model withheld (`r27\hl\out3`): Silero `FAIL` at `model fetch`, "model: HTTP 404 for ./vendor/vad/silero-v6.2.3/silero_vad.onnx"; TEN still `PASS`. ORT's own wasm fetch and the module imports are not covered by `fetchOk`, but an import of a refused file throws at stage `import`, which is correct. | Page-only; no automated test. Checked headless. |
| Crash breadcrumb (F05), read only as asked | **Yes**, by reading `vad.js:72-76`, `:205-208`, `:262`, `:297-302`: set at each stage, cleared when the probe returns (pass or fail), reported on the next load. I also **exercised it**: a headless run cut off by the virtual-time budget during the paced part, then the page reopened with the same scratch profile, posted `status: INTERRUPTED`, `previous_run.stage: "paced"` (`r27\hl\out4`). | — |
| Warm-up excluded (F06) | **Yes.** `summarise` (`vad.js:100-111`): `steady` and `steady_mean_ms` use `times.slice(5)`; `all_calls` keeps the full set. Headless: `steady.n` 932 of 937 (Silero) and 1870 of 1875 (TEN). | Page-only; read. |
| Paced run and lateness (F06) | **Yes.** `vad.js:230-252`: due times are absolute (`start + i·budget`), so lateness does not accumulate; per-minute means are kept. See Q3 for what it measures, and F01. | Page-only; ran headless (functional only). |
| SIMD test (F06) | **Yes.** The bytes at `vad.js:52-53` are a valid module whose one function returns `v128` via `i8x16.splat` and `i8x16.popcnt`: `WebAssembly.validate` is true in Node; corrupting the `0xfd` prefix makes it false; a control module without SIMD is valid (`r27\exp\simd.mjs`). An engine without SIMD rejects the `v128` type. I could not run an engine with SIMD disabled (Node 24 has no such flag). | No automated test (page code). |
| Reference check and its NaN fix (F07) | **Yes.** `compareReference` (`vad_core.js:185-196`): PASS needs full length, no non-finite difference and max ≤ 10⁻³. | NaN overwritten by a later value, NaN ignored, a short run passing, no-reference → PASS, `PROBE_SECONDS` 20, a different seed: **all caught**. Loosening the tolerance to 10⁻¹ is **not** caught (the wiring bugs differ by about 0.79); to 1.0 is caught. Page-level revert of `state = out.stateN` in `vad.js`, headless: Silero `FAIL`, `max_abs_diff` **0.786** at call 45; TEN unaffected (`r27\hl\out2`). |
| Filter, index and decimate tests (F08) | **Partly.** Cutoff 10 kHz and decimate ignoring the global count are now caught. A one-sample phase shift (`n % 3 === 1`) in either mode still passes (F02). | See F02. |
| CLI and `--check` tests (F08) | **Yes.** `--check` downloading, the round-1 `main` binding its paths at definition, and dropping the `not served:` print all fail. The URL-pin test is unchanged: a `/master/` URL still passes (F02). | Mixed; see F02. |
| Node evidence (F09) | **Yes.** `tools/vad_reference.mjs` prints the figures. My run: session 241 / 223 ms, 0.329 / 0.293 ms per call, identical outputs on 1.31.1 and 1.22.0, TEN 0.095 ms per hop; consistent with `vad_probe.md:81-86` (253 / 234 ms, 0.344 / 0.312, 0.100). | — |

**Revert totals.**

- `vad_core.js` against `test_vad_core.mjs`: 31 reverts, **26 caught, 5 missed**. Missed: FIR phase +1, decimate phase +1, Hann for Blackman, `>=` for `>` in over-budget, tolerance 10⁻¹. R26 called the middle two harmless; I agree, and the tolerance one is a judgement (see Q2).
- Server and fetch tool against `test_vad_assets` + `test_bench_server` (serial run): 20 reverts, **16 caught, 4 missed**. Missed: `bench_files_served_at_utc` dropped from the saved result; a refused file recorded as served; the `/bench/vad_reference.json` route removed (the page would then fail at "reference fetch", but no Python test notices); a `/master/` URL in the manifest.
- Of the six misses R26 counted as real, five are now caught: decimate ignoring the global count, cutoff 10 kHz, vendor routes not merged, the `not served:` print, and `--check` downloading. The sixth, a one-sample phase shift, still passes, in both modes.

### Q2. The reference

- **Reproducible: yes.** `node tools/vad_reference.mjs --write` three times gave a file byte-identical to the packet digest `0cdb3eff…`. Values are rounded to 10⁻⁵ (`vad_reference.mjs:20`), so rounding alone contributes at most 5×10⁻⁶; the headless run's 5.0×10⁻⁶ is exactly that.
- **Is 10⁻³ sound? Yes, with a wide margin on both sides.**
  - An independent native runtime agrees to 5.4×10⁻⁶: `r27\exp\pyref_all.py` recomputes the signal and the 64+512 framing in Python and runs onnxruntime 1.24.4 (CPU, not WebAssembly); max difference 5.36×10⁻⁶, mean 2.5×10⁻⁶ over 937 calls.
  - Wiring errors are far above it: state reset 0.786 (935 of 937 calls over 10⁻³), context zeroed 0.75 (312 calls), one-frame shift 0.72 (309 calls).
  - Safari's WebAssembly is specified to give the same IEEE results as V8's for ordinary float operations. Differences can come only from non-deterministic corners (NaN bit patterns, relaxed-SIMD instructions if the build uses them, or a different kernel chosen at run time). Those would be of the order seen between native and WebAssembly ORT here (10⁻⁶), so 10⁻³ leaves about 200× headroom and still sits about 700× below the smallest wiring bug I tried. I have not run Safari, so this is reasoning, not a measurement.
- **Could it hide a bug shared with the page?**
  - For Silero, my Python check removes the shared code: it does not use `vad_core`'s `probeSignal` or `Framer`, and it agrees. A bug in either would have shown.
  - For TEN, there is no independent implementation here. The shared parts are `Framer` without context and `toInt16`, both pinned by unit tests (`test_vad_core.mjs:99-109`). The residual is small.
  - What the reference cannot show: that the probe signal resembles speech, or anything about accuracy. The record says so.
  - In the 5-minute soak only the first 30 s are compared (`vad.js:252`, `compareReference` compares a prefix). That is enough for wiring, not for numerical drift late in a long run. Minor; not raised as a finding.

### Q3. The paced run

- **Cadence: a fair proxy.** One call per 32 ms (Silero) or 16 ms (TEN), with absolute due times, matches the live rate and lets the CPU idle between calls, which back-to-back calls do not.
- **What it does not reproduce.** The live path will feed the detector from an `AudioWorklet` (`goal.md:124, 133`) through message events, with the microphone and audio thread running. Message delivery is not subject to timer clamping, and an active audio session can change the CPU's power state. So paced per-call cost is a better estimate than burst cost, but it is not the live cost.
- **Start lateness.** It is the main thread's timer lateness at the clock's step, which is meaningful as a measure of main-thread scheduling, not of detector latency. Safari's clamping matters little at 16–32 ms delays. It matters during catch-up: after a stall, the next calls are due in the past and run with a 0 ms delay, which browsers clamp (by the HTML timer rules, about 4 ms after five nested timers). So a stall appears as one large lateness followed by a short recovery tail. `vad_probe.md:150-153` says only "how late each call starts", which is accurate.
- **Coarse clock.** Under a 1 ms clock the steady mean stays close. My model (`r27\exp\qmean.mjs`; the timer fires at the precise scheduling time plus an integer delay plus jitter) gives 0.099 / 0.101 ms for a true 0.1 ms call, and 0.296–0.299 for 0.3 ms, in both burst and paced modes. "Exact" (`vad_probe.md:160`) is a little strong, as it holds in expectation if call starts are spread across clock ticks. It would be biased only if Safari aligned timer firings to clock ticks, which I cannot check. Not raised as a finding.
- **The clock-step value itself** can come back empty on a coarse clock (F03).
- **Screen lock** can stop a paced run, and the run does not record it (F01).

### Q4. The records

- **`goal.md` 0.5 note** (`goal.md:28-31`): sections 5 and 8 added; section 11 listed conditionally; "That question is open (R26-F02)". **F02 is recorded as open**, as required.
  - Sections 12 and 13 also carry conversation-mode Japanese (`goal.md:308` `prompts/conversation_ja.txt` in the M7 row; `:338` "Japanese reply constraints"), and R26 named §11–13. They are not listed (F04).
- **`goal.md` §14** (`:358-361`): the recall instruction, the completion phrase replacing 「以上です」, allocation within each language, the accuracy checkpoint, and a new licence row (university and developer, BSD notices) are all there, research-owned, with timing. Accurate.
- **`decisions.md`**: D12 row in the dependency table (`:558`). Accurate.
- **`validation/vad_probe.md`**: the pinning rule (`:107-111`) is stated with its limitation ("this review cannot recheck them"). The serve-time check and the per-file times (`:117-129`) match the code. The evidence table matches what I reproduced.
  - **The breadcrumb's "not exercised" is honest** about the developer's run. But its reason, "a headless run cannot kill the tab mid-run" (`:208`), is not right: I exercised the report path headless by cutting a run off mid-probe (F04).
- **`DEVELOPMENT_STATUS.md` / `README.md`**: 264 Python and 100 JS tests, the new command. Match my runs.
- **`resolution.md`**: accurate except where it says F08 is fixed. Two of R26's verification items still pass when reverted, and the URL test is unchanged (F02). "The docstring is corrected" refers to `test_vad_assets.py:1-6`, which now does start a server. The class comment R26 noted in `vad_core.js:47` ("+ the filter's group delay") still has the wrong sign.
- **Overstatement:** none beyond the above. The paced figures, the SIMD field, the reference and the breadcrumb are described as what they are. The iPad remains `NOT_RUN`.

### Q5. Regression

- `vendor_routes` returns 3-tuples. `make_server` strips them to `(src, ct)` for `routes`, and every other consumer (`do_GET`, `bench_digests`) uses only `routes`, so nothing else sees the change. Tests use `[1]` and `[2]` on the 3-tuple (`test_vad_assets.py:117-120`).
- `bench_digests` now also covers `src/bench/vad_reference.json`, because it is a route, so every result records the reference's digest. Good.
- Earlier revert suites against my copy:
  - `reverts_008.py`: **21 of 21** fail; baseline passes.
  - `reverts_bench.py`: the R18-F09 entry targets `self.cfg["served"][path] = hashlib.sha256(body).hexdigest()`, which round 2 rewrote to `… = digest`. The suite stopped there (assertion "count 0") after 69 entries, all caught. I retargeted that one entry to the new line, with the same meaning (the served digest not recorded), and reran the whole suite: **75 of 75** fail, JS and Python; both baselines pass. The retargeted entry fails through `KeyError` in `test_served_files_are_digested_as_served` and `test_served_then_refused_after_a_change`, confirmed in isolation.
- The packet's evidence table does not list the earlier revert suites as run in round 2. Whoever runs them next needs the same one-line retarget.

## Findings

### M1-ipad-010-R27-F01 — Minor — the probe keeps no wake lock and does not record the screen locking during a run

- **Where.** `tools/ipad_bench/vad.js:282-291` (`run`), `:57-65` (visibility read once, at the start); `tools/ipad_bench/vad.html:38-42`; `validation/vad_probe.md:148-153`.
- **Requirement.** Packet Q3 (is the paced run a fair proxy for the live pace?); R26-F05/F06's aim, that the single iPad run is informative; `goal.md:139` (a screen lock must be a flagged fault, never a silent change).
- **Evidence.**
  - Run 3 is a 5-minute paced Silero run, about 6 minutes untouched in all. The page asks the user "do not lock the iPad" but does nothing to prevent Auto-Lock.
  - The capture bench does: `bench.js:134-139` holds `navigator.wakeLock` and records `wake_lock_held` / `wake_lock_unavailable`, and `validation/ipad_bench.md:163` tells the user to set Auto-Lock to Never. `vad.js` does neither (grep finds no `wakeLock` and no `visibilitychange`).
  - `environment().visibility` is read once, when the probe starts.
- **Failure scenario.** Auto-Lock is shorter than the run, so the screen locks mid-run. Safari suspends timers (or discards the tab). If suspended, the paced run resumes on unlock with one call minutes late and a short catch-up. The saved result shows a large `max` lateness and a per-minute mean from fewer calls, which reads as throttling or a stall in the detector. If discarded, an `INTERRUPTED` record at `paced 180 s` reads as the leak-induced crash the soak was added to find.
- **Proposed fix.**
  - Hold a screen wake lock for the run, as `bench.js` does, and record whether it was held.
  - Count `visibilitychange` events and hidden time during the run, and mark the paced figures invalid if the page was hidden.
  - Add "Set Auto-Lock to Never" to `vad.html` and the run steps in `vad_probe.md`.
- **Verification.** A saved result carries `wake_lock` and `hidden_ms`. In headless, dispatching a `visibilitychange` with `document.hidden` overridden during the paced part marks the result.

### M1-ipad-010-R27-F02 — Minor — R26-F08 is only partly fixed: a one-sample phase shift, a branch URL and three server records still pass the tests

- **Where.** `tests/test_vad_core.mjs:75-85`, `:62-72`; `tests/test_vad_assets.py:51-53`, `:133-143`, `:197-207`; `src/bench/vad_core.js:47`; `resolution.md` row F08.
- **Requirement.** R26-F08's verification: "the decimate, phase, cutoff, merge, print and `--check` reverts fail"; the comments at `test_vad_core.mjs:83` ("Exact: a one-sample phase error would move every speech boundary") and `test_vad_assets.py:51` ("never a branch").
- **Evidence** (`r27\myrev.py`, `r27\myrev_py.py`):
  - **FIR `n % 3 === 1`** passes. With the impulse at 3·510 − 31, the shifted filter's largest output is at n = 1531, which is still output k = 510, so `inputIndexOf(best)` is unchanged. **Decimate `% 3 === 1`** passes too: the chunk test compares the decimator with itself.
    - The size is small: one 48 kHz sample, 0.02 ms. But the test's own comment claims it catches this.
    - A ramp pins it exactly. With `x[n] = n/4096`, `y[k]·4096 − inputIndexOf(k)` is 0 in both modes from k = 30 on (`r27\exp\ramp.mjs`). A one-sample shift makes it 1.
  - **A `/master/` URL** in `tools/vad_assets.json` passes: the test still checks only `/main/` and `@latest`. R26 asked for a regex, and the resolution does not mention it.
  - Not tested:
    - `bench_files_served_at_utc` being saved with a result (only `cfg["served_at"]` is checked);
    - a refused (500) file being kept out of `served`;
    - the `/bench/vad_reference.json` route. Without it the page fails at "reference fetch", but `test_probe_page_routes_and_manifest_digest` lists only three probe routes.
  - The class comment at `vad_core.js:47` still says "+ the filter's group delay"; the code (correctly) subtracts it.
- **Failure scenario.** A later edit shifts the decimation phase, or a manifest update pins a branch URL, with all tests green; or the served-time record silently disappears from results, and a later reviewer cannot tie a result to its page load (the purpose of R26-F04's second half).
- **Proposed fix.**
  - Add the ramp test for both modes.
  - Require `@\d+\.\d+\.\d+/` or a 40-hex commit in each URL by regex.
  - In the running-server test, POST a result and assert `bench_files_served_at_utc` and that the 500 path did not update `served`.
  - Add `/bench/vad_reference.json` to the route test.
  - Fix the comment's sign.
- **Verification.** Rerun `r27\myrev.py`: the two phase reverts, `/master/`, served-at-in-result, refused-recorded and reference-route reverts fail.

### M1-ipad-010-R27-F03 — Minor — the clock-step measurement can return nothing on a coarse clock

- **Where.** `tools/ipad_bench/vad.js:40-47`; `vad_probe.md:161`.
- **Requirement.** R26-F06: "Record timer granularity … in `environment`", so a reader can tell a 0.00 median from a quantised one.
- **Evidence.**
  - The loop takes a fixed 20 000 reads and returns `null` if the clock never ticks.
  - On this PC 20 000 `performance.now()` reads took about 1.0 ms (`r27\exp\clock.mjs`: 0.99–1.0 ms after warm-up).
  - With a 1 ms step (the value R26 cited for WebKit; I could not confirm it), a device as fast or faster can finish the loop between ticks. The function then returns `null`, shown as "clock step - ms".
  - In my headless run the TEN result's `clock_granularity_ms` was `null` (frozen virtual time, so not evidence about Safari, but it shows the path is reached and not distinguished).
- **Failure scenario.** The iPad result has `clock_granularity_ms: null` exactly when the clock is coarse, the case the field was added to reveal, and medians of 0.000 are again uninterpretable.
- **Proposed fix.** Loop until at least two ticks are seen or 50 ms pass. Report the smallest step and the number of ticks.
- **Verification.** With `performance.now` floored to 1 ms and a fast loop, the field reads 1.0, never `null`.

### M1-ipad-010-R27-F04 — Minor — two record details: §12–13 not listed with §11, and the breadcrumb's stated reason

- **Where.** `goal.md:28-31`; `validation/vad_probe.md:208`.
- **Requirement.** Packet Q4 (accuracy, no overstatement; is the breadcrumb's "not exercised" honest?); R26-F01's proposal "(and 11–13 per F02)".
- **Evidence.**
  - `goal.md:308` (§12, M7 row: `prompts/conversation_ja.txt`) and `:338` (§13: "Japanese reply constraints") depend on the same open F02 question as §11, but only §11 is listed conditionally.
  - `vad_probe.md:208`: "not exercised: a headless run cannot kill the tab mid-run". I exercised the report path headless: a run cut off during the paced part, reopened with the same profile, was saved as `INTERRUPTED` with `stage: "paced"` (`r27\hl\out4\20261202T000644Z-ipad_vad_probe.json`). An out-of-memory kill on iOS is still unexercised.
- **Failure scenario.** When F02 is answered, §12–13 are missed in the rewrite. The record understates what can be checked, so the next round does not run the cheap check.
- **Proposed fix.** Say "sections 11–13 (conversation mode)". Change the row to "report path exercised headless by cutting a run off; an out-of-memory kill on the iPad not exercised", with the command.
- **Verification.** Read the two lines.

## Open research decisions / evidence gaps

- **F02 (R26):** whether conversation mode is bilingual. It is open with the developer and recorded in `goal.md:30`. I did not assess it further.
- **Research-owned gates** (`goal.md` §14, `:358-361`): the bilingual protocol, the English voice, the per-language detector profile, and the detector licence. They are recorded correctly and block stimulus freeze or deployment, not this probe.
- **Evidence gaps:**
  - the probe on the iPad and in Safari (NOT_RUN);
  - the 5-minute soak (not run anywhere, as far as the record shows);
  - an out-of-memory kill;
  - per-call cost with the microphone and `AudioWorklet` running;
  - Safari's actual `performance.now()` step;
  - every web source and date in `vad_probe.md`.

## Verdict

**PASS_FOR_SCOPE**, for M1-ipad-010 round 2, as ready for the developer to run `/bench/vad.html` on the iPad.

- There is no Blocker or Major.
  - R26-F01 and F03–F07 and F09 are fixed by the stated mechanisms.
  - The serve-time recheck, the status check, the warm-up split, the SIMD test, the reference check and its NaN handling work, and their reverts fail (or, for page code, are shown headless).
  - The reference is byte-reproducible and agrees with an independent native implementation to 5.4×10⁻⁶. 10⁻³ catches every wiring bug I tried by a factor of more than 700.
  - The earlier revert suites still fail as before, with one entry retargeted to a rewritten line.
- R26-F08 is partly fixed (F02).
- All four findings are Minor.
  - F01 and F03 are cheap and bear directly on the one iPad run, so I recommend fixing them before it.
  - F02 and F04 can follow.
- **This verdict does not cover:**
  - any measurement on the iPad or in Safari;
  - the soak run;
  - detector accuracy;
  - the live microphone path;
  - the web sources;
  - F02's answer;
  - the research approval of the bilingual protocol.
