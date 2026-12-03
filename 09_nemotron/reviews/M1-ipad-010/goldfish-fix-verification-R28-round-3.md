# Goldfish review — M1-ipad-010 / fix-verification / R28 / round 3

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md` (all of it; §8 closely: this is the last allowed iteration, so findings are carried forward with an owner, not fixed in another round), `reviews/M1-ipad-010/packet-round-3.md`, the R27 report it rechecks, and `resolution.md`. I used `reviews/M1-ipad-008/goldfish-fix-verification-R23-round-3.md` only as a format model.
- **Snapshot:** `packet-round-3.md`, base `bd350d1` plus an uncommitted working tree.
  - All 15 packet digests matched with `sha256sum` at the start and again at the end: **unchanged** (`r28\hash_start.txt`, `r28\hash_end.txt`, byte-identical).
  - `git status --short` at the end is identical to the start (`r28\git_status_start.txt`); HEAD is still `bd350d1`. I made no Git changes.
  - `vendor/vad/` has 16 files (`vendor/` as a whole has 29; the other 13 are `vendor/three/`, outside this checkpoint). `python tools/fetch_vad_assets.py --check` in my copy: 16 of 16 `ok`.
- **How I saw the round-3 changes.** I diffed my copy of the current tree against R27's copy (`scratchpad\r27\proj`), ignoring line endings. Changes: `bench_server.py` (one line, the "missing" digest); `vad.js` (the clock loop and the wake-lock/visibility block); `vad_core.js` (the comment); `test_vad_core.mjs` (the ramp test); `test_vad_assets.py` (branch list, reference route, served-at in a saved result); `vad_probe.md`, `goal.md`, `DEVELOPMENT_STATUS.md`, `README.md` (records). `vad.html`, `fetch_vad_assets.py`, `vad_reference.mjs`, `vad_assets.json`, `vad_reference.json` and `decisions.md` are unchanged.
- **Lenses:** fix verification of R27-F01 … F04; regression of R14–R27's guarantees.
- **Executed** (everything in copies under `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r28\`; `PYTHONDONTWRITEBYTECODE=1`; loopback only, ports 8151–8153; no audio device; no web; no installs). Node v24.14.0, Python 3.13.9, Edge headless with scratch profiles.
  - `python -m unittest discover -s tests -p "test_*.py"`: **264 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs`: **101 pass, 0 fail, 0 skipped**.
  - `r28\myrev.py`: 14 reverts of the round-3 fixes and nearby rules, run serially.
  - `r28\r27suite.py`: R27's 51-revert suite (`r27\myrev.py`, only its work directory renamed), against my copy.
  - `r28\rev\reverts_008.py` and `r28\rev\reverts_bench.py`: R27's copies, retargeted only in `SRC`. The bench suite already carries the R18-F09 retarget that the packet names.
  - `r28\exp\clock.mjs`: runs `clockGranularityMs`, extracted verbatim from `vad.js`, against simulated clocks.
  - Headless Edge `?auto=1` against `r27\hl\hl_server.py` (copied), on three copies: **A** unmodified; **B** with an in-page hook that sets `document.visibilityState` to `hidden` for 1 s, 2 s into the run, and dispatches `visibilitychange`; **C** with a hook that calls `lock.release()` 2 s into the run while the page stays visible. Outputs in `r28\hl\outA`, `outB`, `outC`.
- **NOT_RUN:** anything in Safari or on the iPad (so: whether Safari dispatches `visibilitychange`/`pagehide` before suspending a page on screen lock, whether it releases a wake lock in Low Power Mode, and its real clock step); the 5-minute soak; any web source.

## My understanding

Round 3 answers R27's four Minors. The probe page now requests a screen wake lock around each run and records `visibilitychange`, `pagehide`, `pageshow` and wake-lock events into the result; a run with a `pagehide` or any event observed while `hidden` does not PASS. The clock-step loop reads until 5 ticks, 50 ms, or 5 million iterations. Tests add a ramp through both down-sampling modes, more branch names in the URL check, the reference route, and served digests and served times in a saved result. The server records `"missing"` for a bench file that no longer exists instead of failing the save. Records were updated. F02 (is conversation mode bilingual?) stays open with the developer.

## Answers to the readiness questions

### Q1. R27-F01: the wake lock and visibility

- **Each run holds a lock and records the events: yes.** `withWakeLock` (`vad.js:85-91`) wraps every `probe` call (`:313`); events are sliced from the run's start (`:312`, `:316`). Headless A: Silero `pageshow`, `wake_lock_held` at 74 ms, `wake_lock_released` at 30 159 ms (the page's own release in `finally`); TEN `wake_lock_held` / `wake_lock_released` likewise. Both PASS, reference differences 5.0×10⁻⁶.
- **A hidden page fails the run: yes.** Headless B: both runs `FAIL` with "the page was hidden during the run"; events show `visibilitychange hidden` at 2088 ms and `visible` at 3088 ms. The reference checks still PASS, so the FAIL is from the visibility rule alone. The rule (`:317`) catches a hide even when the page is visible again by the end, because each event stores the state at the time it fired.
- **Is "a hidden page is the test" sound? For the hidden case, yes; it does not cover a lock lost while the page stays visible, and that loss is not distinguishable in the result.**
  - The Screen Wake Lock specification lets a user agent release a lock at any time, not only on hide (low battery is its example). Whether Safari does so in Low Power Mode I could not check (no web, no device).
  - Headless C shows what happens: the lock released at 2.0 s while visible, the run **PASSes**, and the only trace is a `wake_lock_released` event that looks exactly like the end-of-run release in A (same type, `visible`), differing only in its time.
  - If the screen then auto-locks, the page becomes hidden and the run fails, provided Safari delivers `visibilitychange` or `pagehide` before suspending it (reasoned from how browsers behave; not run on iOS). If only the screen dims, timings are probably unaffected. So the practical gap is small, but a reader cannot tell from the result that the guard was lost, and `wake_lock_unavailable` likewise passes silently.
  - The second half of R27-F01's failure scenario, a tab discarded while hidden and later reported as `INTERRUPTED`, is unchanged: the breadcrumb (`setCrumb`) does not record visibility, so a discard after a screen lock still reads like a crash. See F01.
- `vad.html:39-42` still says "do not lock the iPad" but not "set Auto-Lock to Never"; `vad_probe.md:183` says it. Minor wording, folded into F01.

### Q2. R27-F02

- **The ramp catches a one-sample shift in both modes: yes.** Reverts (`r28\myrev.py`): FIR phase `n % 3 === 1`, decimate phase `% 3 === 1`, FIR delay 32, decimate delay 1 — **all four caught**. The test (`test_vad_core.mjs:87-100`) runs two chunk sizes and both modes; with an integer ramp up to 6000 in Float32 the 10⁻² tolerance is far above rounding and far below 1.
- **The `/master/`, served-at and reference-route tests fail on revert: yes.** `/master/` and `/HEAD/` in `vad_assets.json`, dropping `bench_files_served_at_utc` or `bench_files_served_sha256` from the saved result, and removing the `/bench/vad_reference.json` route — **all caught**. (The route revert also produced an `ERROR` in `test_bench_server.test_a_negative_length_is_refused`; I did not investigate whether that is the intermittent error R26/R27 recorded. The `test_vad_assets` failure alone catches it.)
- **Still missed** (residual of R27-F02's proposal, not claimed fixed by `resolution.md`): a jsDelivr range URL (`@1.31/` or `@1/`, which resolves to the newest matching release) passes the deny-list, and a refused (HTTP 500) file recorded as served passes. Both are bounded — the SHA-256 pin makes a moved range fail the download check, and the 500 itself still reaches the page — so they are noted under F02 as carried forward, not as defects in this round's fixes.
- **The "missing" digest is a safe change.** `bench_digests` (`bench_server.py:119-131`) is the save-time digest of each route's file; the served digests and times are separate records taken at serve time (`:194-198`). A file that does not exist cannot have been served (the GET reads it and would fail), so a result can only show `"missing"` for a file the page did not load, or one deleted after it was served, in which case the served digest is still there beside it. The value is not a hex digest, so any comparison sees a mismatch. Before, the same situation lost the whole result to a 500. Reverting it to the round-2 line makes `test_served_then_refused_after_a_change` error, so it is pinned. It hides nothing that was visible before.

### Q3. R27-F03: the clock-step loop

Run with the function extracted verbatim (`r28\exp\clock.mjs`, three repetitions, `exp\clock_out.txt`):

| Clock | Result | Reads | Time on this PC |
|---|---|---|---|
| floored to 1 ms | 1.0000 ms | 54 k–93 k | 4.5–4.9 ms |
| floored to 0.1 ms | 0.1000 ms | 2 k–10 k | 0.4–0.5 ms |
| floored to 20 ms | 20.0 ms | ~1 M | 48–52 ms |
| frozen | `null` | 10 000 002 (5 M iterations, 2 reads each) | 60–62 ms |
| virtual, +0.1 ms per 100 k reads | 0.1000 ms | 500 001 | ~5 ms |

- **Correct** on 1 ms and 0.1 ms; `null` on a frozen clock is the honest answer.
- **Bounded:** by 50 ms on any clock that ticks, by the 5 M cap on a frozen one (about 60 ms here; on the iPad it scales with the cost of `performance.now()`, which I cannot measure — plausibly a few hundred ms at worst, called once per run and once per breadcrumb report).
- Headless A: Silero's environment records 0.1 ms, TEN's records `null` (the virtual clock was frozen when TEN started). The packet's "clock step 0.1 ms" is true of the Silero run only; see F03.
- Note, not a finding: on a clock with random jitter (Firefox-style fuzz) the minimum step measures the jitter, not the resolution (0.0001–0.003 ms in my jittered 1 ms model). WebKit is not known to me to fuzz `performance.now()`, but I could not check.

### Q4. R27-F04 and the records

- `goal.md:29-30`: "sections 11, 12 and 13 if conversation mode is also to be bilingual … open (R26-F02)". Accurate.
- `vad_probe.md:214`: the breadcrumb row now says the report path was exercised headless (R27) and that an out-of-memory kill on the iPad is not. Accurate.
- `vad_probe.md:180-184` (Screen): accurate for what the code does; "Safari releases the lock when the page is hidden" is the specification's behaviour and I did not check Safari. It does not say a lock lost while visible is only recorded (F01).
- `vad_core.js:46-49`: the comment now subtracts the delay, matching `inputIndexOf`. Fixed.
- `DEVELOPMENT_STATUS.md:49-52` and `README.md:20`: 365 = 264 + 101; 12 speech-detector tests. Match my runs.
- **Stale:** `vad_probe.md:208` still says `test_vad_core.mjs` has "11 tests"; it has 12 (F03).
- `resolution.md` round-2 row for F02 lists exactly what changed; it does not claim the regex or the refused-as-served test. Accurate, though "Fixed" is broader than the proposal it answers (F02).

### Q5. Regression

- `reverts_008.py`: **21 of 21** fail; baseline passes.
- `reverts_bench.py` (with the packet's R18-F09 retarget): **75 of 75** fail; both baselines pass. R18-F09 fails with `errors=1`.
- R27's 51-revert suite: **47 caught, 4 missed** (R27: 43 caught, 8 missed). Newly caught: FIR phase, decimate phase, served-at in the result, reference route. Still missed: Hann for Blackman and `>=` for `>` in over-budget (R26 and R27 called these harmless; I agree), tolerance 10⁻¹ (a judgement R27 accepted), and a refused file recorded as served (F02).
- Headless A: both detectors PASS, outputs within 5×10⁻⁶ of the reference, as before. The serve-time recheck and the missing-model path are unchanged code and their reverts are still caught.
- Nothing in round 3 weakens an earlier guarantee that I found.

## Findings

All three are Minor. Under §8 they are carried forward, not fixed in another round; the owner for each is the Elephant, at the next checkpoint that touches the probe page (the live microphone stage), unless the developer chooses to fix F01 before the iPad run.

### M1-ipad-010-R28-F01 — Minor — a wake lock lost while the page stays visible passes unnoticed, and the breadcrumb does not record visibility

- **Where.** `tools/ipad_bench/vad.js:85-91` (`withWakeLock`), `:312-320` (`run`), `:98` (`setCrumb`); `tools/ipad_bench/vad.html:39-42`; `validation/vad_probe.md:180-184`.
- **Requirement.** R27-F01 (a screen lock must not read as a detector stall or a crash); packet Q1 ("can a lock be released while the page stays visible … and go unnoticed?"); `goal.md:139` (a screen lock is a flagged fault, never a silent change).
- **Evidence.**
  - Headless C (`r28\hl\outC`): the lock released at 2.0 s while visible; both runs PASS; the event (`wake_lock_released`, `visible`) has the same form as the page's own end-of-run release in A (`r28\hl\outA`, at 30 159 ms). Only the timestamp tells them apart.
  - `wake_lock_unavailable` does not affect the status either.
  - The breadcrumb records detector, stage and time, not visibility, so R27-F01's "discarded while hidden reads as a leak crash" case is unchanged.
  - `vad.html` does not say "set Auto-Lock to Never"; only the record does.
- **Failure scenario.** In Low Power Mode (or any user-agent policy) the lock is dropped during the 5-minute soak; Auto-Lock then locks the screen. If Safari delivers `visibilitychange`, the run fails (correct). If the page is suspended or discarded without the event being observed, the result shows a large lateness or an `INTERRUPTED` record with nothing that says the screen locked, which is what R27-F01 set out to prevent.
- **Proposed fix.**
  - Set a flag before the page's own `release()` and tag the event `by_page: true`; add `wake_lock_lost_during_run: true` (a flag, not necessarily FAIL) when a release arrives before the probe returns, and show it on screen.
  - In the `visibilitychange` handler, write `hidden_at_iso` into the breadcrumb, so an `INTERRUPTED` report says whether the page had been hidden.
  - Add "Set Auto-Lock to Never" to `vad.html`.
- **Verification.** Rerun headless C: the result carries `wake_lock_lost_during_run: true`; A does not. Headless B cut off during the hidden second (or with a hook that writes the crumb and reloads) reports `INTERRUPTED` with `hidden_at_iso`.

### M1-ipad-010-R28-F02 — Minor — two parts of R27-F02's proposal are not in place: the URL check is a deny-list, and a refused file recorded as served is untested

- **Where.** `tests/test_vad_assets.py:50-53`, `:197-218`; `tools/bench_server.py:186-198`; `resolution.md` round-2 row F02.
- **Requirement.** R27-F02's proposed fix and verification ("require `@\d+\.\d+\.\d+/` or a 40-hex commit … assert … that the 500 path did not update `served`"); the test's own comment "a version, tag commit or commit in every URL, never a branch".
- **Evidence.** `r28\myrev.py`: `onnxruntime-web@1.31/…` and `onnxruntime-web@1/…` in `vad_assets.json` pass (jsDelivr resolves these ranges to the newest match). Moving the `served` record above the pin check passes (`myrev.py` and `r27suite.py`). The current code is correct on both; only the guard is missing.
- **Failure scenario.** A manifest update pins a range; the next fetch after a release fails its SHA-256 check (so not silent, but the test that claims to forbid it does not). A later edit records a refused file as served, and a result then names a digest the iPad never received.
- **Proposed fix.** Replace the deny-list with a positive regex (exact `@x.y.z/` or a 40-hex commit path). After the 500 in `test_served_then_refused_after_a_change`, assert `cfg["served"]` still holds the original digest.
- **Verification.** The two range reverts and the refused-as-served revert in `r28\myrev.py` fail.

### M1-ipad-010-R28-F03 — Minor — two record details: the test count in `vad_probe.md`, and the packet's headless clock step

- **Where.** `validation/vad_probe.md:208`; `packet-round-3.md` evidence row "Headless Edge".
- **Requirement.** Packet Q4 (are the record changes accurate?); `EGM_WORKFLOW.md` §6 (evidence states what was observed).
- **Evidence.** `test_vad_core.mjs` has 12 tests (`grep -c '^test('`; `DEVELOPMENT_STATUS.md:51` says 12); `vad_probe.md:208` says 11. In my headless A run Silero's `clock_granularity_ms` is 0.1 but TEN's is `null`; the packet says "clock step 0.1 ms" without qualification.
- **Failure scenario.** A reader of the record takes the count as current; a reader of the packet expects a non-null clock step in every headless result and treats TEN's `null` as a regression.
- **Proposed fix.** "12 tests, including the ramp through both modes"; "clock step 0.1 ms in the Silero run; `null` in the TEN run, where virtual time was frozen".
- **Verification.** Read the two lines.

## Open research decisions / evidence gaps

- **F02 (R26):** whether conversation mode is bilingual. Open with the developer; recorded in `goal.md:29-30` with sections 11–13. I did not assess it.
- **Research-owned gates** (`goal.md` §14): the bilingual protocol, the English voice, the per-language detector profile and the detector licence. Recorded; they block stimulus freeze or deployment, not this probe.
- **Evidence gaps:** the probe on the iPad and in Safari (NOT_RUN); whether Safari delivers `visibilitychange`/`pagehide` before suspending on screen lock, and whether it drops wake locks in Low Power Mode; Safari's real clock step; the 5-minute soak; an out-of-memory kill; per-call cost with the microphone and `AudioWorklet` running; every web source in `vad_probe.md`.

## Verdict

**PASS_FOR_SCOPE**, for M1-ipad-010 round 3, as ready for the developer to run `/bench/vad.html` on the iPad.

- No Blocker or Major. R27-F01 … F04 are fixed by the stated mechanisms:
  - each run holds a wake lock and records the events, and a hidden page fails the run (shown headless);
  - the ramp, `/master/`, served-at and reference-route reverts fail;
  - the clock loop is correct and bounded on 1 ms, 0.1 ms and frozen clocks;
  - the `goal.md` and breadcrumb record changes are accurate.
- The "missing" digest hides nothing that was visible before and is pinned by a test.
- Earlier guarantees hold: 21 of 21, 75 of 75, and 47 of R27's 51 reverts fail (the 4 misses are known judgement calls or F02).
- Three Minors are carried forward under §8. F01 is the only one bearing on the iPad run; its cheap part (tagging a mid-run lock loss and saying "Auto-Lock: Never" on the page) could be done before it, at the developer's choice.
- **This verdict does not cover:** any measurement on the iPad or in Safari; the soak run; detector accuracy; the live microphone path; the web sources; F02's answer; the research approval of the bilingual protocol.

## Reviewer permissions

These are unchanged from `packet.md`. I wrote nothing inside `09_nemotron` except this report. The loopback servers I started (ports 8151–8153) exited on their own timers; I stopped no process I did not start.
