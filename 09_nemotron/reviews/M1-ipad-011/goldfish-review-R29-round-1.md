# Goldfish review — M1-ipad-011 / focused + fix-verification of R28-F01..F03 / R29 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `reviewers/GOLDFISH.md`, the packet `reviews/M1-ipad-011/packet.md`, and, because this is also a fix verification, R28's report (`reviews/M1-ipad-010/goldfish-fix-verification-R28-round-3.md`) and `reviews/M1-ipad-010/resolution.md`. I saw no other verdict for this checkpoint.
- **Snapshot:** packet `M1-ipad-011` round 1, base `bd350d1` plus the uncommitted working tree.
  - All 16 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `git status --short` at the end is identical to the start (`r29\git_status_start.txt`); HEAD is still `bd350d1`. I made no Git changes.
  - The four iPad result files' server records name `vad.html` `da2b5d27…` and `vad.js` `be616311…`, as the packet says. I diffed `be616311…` (kept in R28's scratch copy, `r28\proj`) against the current `vad.js` ignoring line endings: the only changes are the F01 lines (the `markCrumbHidden` handler, the awaited release with `end_of_run`, the crumb's `visibility`/`hidden_during_run`, and the new FAIL rule).
- **Stage/lenses:** focused review plus fix verification of R28-F01..F03; correctness of the wake-lock/breadcrumb logic, test strength by revert, the iPad figures against the four result files, overstatement, record consistency. Readiness question: are the F01–F03 fixes in place and pinned, and is the "iPad results (2026-12-02)" section accurate and appropriately limited?
- **Files inspected:** `tools/ipad_bench/vad.js`, `vad.html`; `tests/test_vad_assets.py`; `tools/bench_server.py` (serve path); `tools/vad_assets.json`; `validation/vad_probe.md` (lines 160–278); the four `validation/ipad_runs/20261202T02*-ipad_vad_probe.json`; `goal.md` (0.5 note, §14); `decisions.md` D12 and its dependency table; `DEVELOPMENT_STATUS.md`; `README.md` (test counts); `reviews/INDEX.md`; `reviews/M1-ipad-010/resolution.md`.
- **Executed** (all under `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r29\`, on a full copy of `09_nemotron` in `r29\proj`; `PYTHONDONTWRITEBYTECODE=1`; loopback only, ports 8161–8165; no audio device; no web; no installs):
  - `python -m unittest discover -s tests -p "test_*.py"`: **265 OK**.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs`: **101 pass, 0 fail**.
  - `r29\myrev.py`: 9 reverts of the R28-F02 fixes and the serve-time recheck; output `r29\myrev_out.txt`.
  - `r29\rev\reverts_bench.py` and `r29\rev\reverts_008.py`: R28's copies (which carry the R18-F09 retarget), with only `SRC` changed to `r29\proj`. Both copy into their own work folders and never write to `SRC`. Outputs `r29\rev\revbench_out.txt`, `rev008_out.txt`.
  - Headless Edge (`--headless=new`, fresh `--user-data-dir` per run under `r29\hl\`, `--virtual-time-budget=200000`, `?auto=1`) against `r29\hl\hl.py`, a copy of the packet's `hl_server.py` that serves `r29\proj` on its own port. Five variants of `vad.js`, each restored afterwards (digest re-verified `8090b61c…`); outputs `r29\hl\out_<variant>\`:
    - **orig:** unmodified;
    - **B:** `lock.release()` called by a hook 2 s into the Silero run, page visible;
    - **C:** `document.visibilityState` overridden to `hidden` for 1 s (2–3 s into the run), `visibilitychange` dispatched, the breadcrumb logged before and after;
    - **D:** the same hide, then `location.reload()` once (sessionStorage flag);
    - **E:** `location.reload()` once, 2 s in, with no hide.
- **NOT_RUN:** anything in Safari or on the iPad (whether WebKit dispatches `release` synchronously inside `release()`; whether Safari fires `visibilitychange` before `pagehide`; Safari's timer phase against its 1 ms clock); any web source; a real out-of-memory kill.

## My understanding

The probe page loads each speech detector (Silero via ONNX Runtime Web, and TEN VAD) in Safari, runs a synthetic 16 kHz signal through it back to back ("burst") and at the live pace ("paced"), compares every output with a Node reference, and posts the result to the loopback bench server. Under R28-F01 a run must now fail if the screen wake lock is released by anything other than the page's own end-of-run release, and the crash breadcrumb in `localStorage` records whether the page was hidden, so an `INTERRUPTED` report can say so. Under R28-F02 the asset-URL test is an allow-list of exact npm versions and 40-hex GitHub commits, and the running-server test proves a file refused with HTTP 500 does not overwrite the served-digest record. The record `validation/vad_probe.md` reports four iPad runs (all PASS) and must state exactly what the result files show and no more; `goal.md` 0.5 and D12 must record the developer's "yes" to a bilingual conversation mode.

## Answers to the readiness questions

### Q1. Wake lock: mechanism, revert, `await` in `finally`

- **Works by the stated mechanism: yes.** Headless orig: Silero and TEN PASS; each run's events end with `wake_lock_released`, `end_of_run: true` (Silero at 30 124 ms, TEN at 105 993 ms). Headless B: the hook's release at 2 034 ms is recorded `end_of_run: false`, and the Silero run FAILs with "the screen wake lock was released before the run ended" while its reference checks PASS — so the FAIL comes from the new rule alone. The TEN run that follows, with its own lock, PASSes: the `ending` flag is per call, closed over by its own listener, so a late event from one run cannot fail another. This reproduces the packet's mutation evidence by a different hook (2 s instead of 50 ms).
- **Is `await lock.release()` in `finally` correct: yes.** It is the first thing after `ending = true`, and a rejection is caught. If the user agent had already released the lock, `release()` is a no-op and no second event fires. A UA release in the instant between `fn()` resolving and `ending = true` would be marked as end-of-run, but there is no await between them, so the window is the synchronous continuation only.
- **Could `release` arrive after `run()` slices the events?** Only if a browser queued the event as a task rather than firing it inside `release()`. The iPad evidence answers this for Safari 27.2: the iPad ran the *old* page (`be616311…`), whose `finally` did **not** await `release()`, and all four results still contain the `wake_lock_released` event. So WebKit fires it before the microtasks that lead to the slice. In any browser that did queue it, the effect would be a missing end-of-run event, not a false FAIL (the closure's `ending` is already true).
- **Residual (F02 below):** `wake_lock_unavailable` still lets a run PASS, and nothing on screen says the lock was missing.

### Q2. The breadcrumb

- **Can `markCrumbHidden` corrupt the breadcrumb or throw?** No. All storage access and `JSON.parse` are inside `try`; it only adds `hidden_during_run: true` to an existing crumb, and does nothing when no crumb exists (outside a run). Headless C shows the crumb before and after the hide: all fields kept, `hidden_during_run: true`, and later `setCrumb` writes keep it `true` (because `res.crumb()` recomputes it from the events, which keep the `hidden` entry). Headless D: after a hide and reload, the next load posts `INTERRUPTED` with `previous_run.hidden_during_run: true`.
- **But what the two fields mean is not what the record says** (F03): headless E — a plain reload with the page visible throughout — also produces `hidden_during_run: true`, because unloading a page fires `visibilitychange` to `hidden` (and `pagehide`). And `visibility` in the crumb stays `"visible"` after the page has been hidden, because `markCrumbHidden` does not update it.

### Q3. `PINNED_URL`

- **Tight enough:** `r29\myrev.py`, 9 of 9 reverts fail `tests.test_vad_assets`: `@1.31/` and `@1/` in the real manifest, a 7-hex GitHub commit, a GitHub tag, the pattern loosened to any dotted version or any GitHub ref, the served record moved above the pin check, only `served_at` updated on a refusal, and the serve-time recheck removed.
- **Not over-tight:** all 16 real URLs match (the test passes on the real manifest). It would reject a scoped npm package (`@scope/name`) or a prerelease version (`1.2.3-dev`); neither is in the manifest, and rejecting them fails safe (a test failure, not a silent pass).

### Q4. The iPad figures

Every figure in the table and the text matches the result files (load times, burst/paced steady means, slowest paced call, start-lateness median and max, reference max diff, per-minute means 2.004/1.997/1.996/2.006/1.998 → "2.00, 2.00, 2.00, 2.01, 2.00", no over-budget calls, no page errors, 4 threads, SIMD, no isolation, 1 ms clock, wake lock held ~30.8 s and ~300.6 s, events all `visible`). The server digest in all four is `c6ad1b42…`, and every vendor file served matches the current file byte for byte (I rehashed them). One claim, and two conclusions built on it, go beyond the evidence: F01.

### Q5. Regression

- `reverts_bench.py`: **75 of 75** reverts fail; both baselines pass; R18-F09 fails with `errors=1`, as before.
- `reverts_008.py`: **21 of 21** reverts fail; baseline passes.
- Headless orig: both detectors PASS, outputs within 5.0×10⁻⁶ of the reference, Silero clock step 0.1 ms and TEN `null`, as the record now says (R28-F03).

### R28-F03

Fixed. `vad_probe.md:209` says 12 tests (there are 12 `test(` calls) and `:210` says 10 (there are 10); `:213` qualifies the clock step per run; `resolution.md`'s R27-F03 row says "(corrected under R28-F03)". The remaining count drift is in other records (F04).

## Findings

### M1-ipad-011-R29-F01 — Minor — "the means are exact" is not true of the paced runs, so the paced cost, "about 10 times slower" and "about 6%" are overstated

- **Where.** `validation/vad_probe.md:252-257` ("What this shows": ~2 ms of 32 ms, ~1 ms of 16 ms, "about 6%", the flat soak "would have shown"), `:261-267` ("the means are exact because they come from total time over many calls"; "about 10 times slower"; "the paced figure is the one to plan with"); `DEVELOPMENT_STATUS.md` Next action 1 ("each detector used about 6% of its frame"); the comment at `vad.js:147-148`.
- **Requirement.** Packet scope 2 / Q4 ("whether any claim goes beyond the evidence"; "a 1 ms clock"); `AGENTS.md` ("Do not turn … timer timestamps into acoustic measurements"; evidence states what was observed).
- **Evidence.**
  - A mean of 1 ms-rounded per-call readings is unbiased only if each call starts at a random phase of the clock tick. Burst calls are back to back, so their readings nearly telescope into the wall time (Silero run 1: steady 0.194 × 932 + warm-up 7 ≈ 188 ms against `wall_ms` 190). Paced calls each start from a `setTimeout` callback, and nothing makes that phase random.
  - The data suggest it is not random. Start lateness is a constant integer: 3 ms for all 937 calls of run 1 (median = p95 = max = 3), 5 ms for all 937 of run 4. And three of the four paced means sit within 0.03 ms of a whole number — 2.021, 0.979, 2.001 (and 1.731) — while none of the burst means do (0.194, 0.096, 0.172, 0.183). For real costs at random phase, three of four within ±0.03 of an integer has a probability of about 4 × 0.06³ ≈ 0.001. A fixed phase f gives a reading of k whenever k ≤ f + d < k + 1, which produces exactly this near-integer pattern.
  - With an unknown fixed phase, a reading that is almost always 2 means Silero's paced cost lies somewhere in (1, 3) ms, and a reading that is almost always 1 means TEN's lies in (0, 2) ms. So TEN's paced cost may be no higher than its 0.1 ms burst cost; the "about 10 times slower" is not established for either detector; and the cause the record speculates about (CPU idling) may not exist.
  - For the soak: a gradual slowdown smaller than the distance from f + d to the next integer would leave the readings at 2 and the per-minute means flat.
- **What still holds.** The conclusion that the cost is small. Even at the upper ends, Silero ≤ 3 ms of 32 ms (≤ 9.4%) and TEN ≤ 2 ms of 16 ms (≤ 12.5%), with no call over budget.
- **Proposed fix.** Record wording: the means are exact for burst (contiguous calls); a paced mean can be off by up to 1 ms when the timer fires at a fixed phase of the 1 ms clock, which the near-integer means suggest; give the paced cost as bounds (Silero ≤ 3 ms, TEN ≤ 2 ms; ≤ 9% and ≤ 13% of a frame); drop or qualify "10 times slower" and the soak's "would have shown"; correct "about 6%" in `DEVELOPMENT_STATUS.md` the same way. Before the live stage plans with a paced figure, measure it so rounding cannot bias it, e.g. in each paced slot run a short back-to-back group (say 8 calls) and record the group time, or time the paced loop's busy fraction against its wall time.
- **Verification.** Read the edited lines. If the method is changed: on the iPad the grouped per-call figure is not a near-integer, and its relation to the burst figure decides the "slower when paced" question.
- **Scope blocked.** None for synthetic work; it bounds what the live-stage budget may take from this record.

### M1-ipad-011-R29-F02 — Minor — a run with no wake lock still PASSes, and the page does not show it

- **Where.** `tools/ipad_bench/vad.js:96-97`, `:336-343`, `show()` `:311-325`; `validation/vad_probe.md:180-185`.
- **Requirement.** R28-F01 ("`wake_lock_unavailable` likewise passes silently"); the record's "The page holds a screen wake lock during a run".
- **Evidence.** The new FAIL rule looks only for a `wake_lock_released` without `end_of_run`. If `navigator.wakeLock` is missing or `request()` rejects, the result has `wake_lock_unavailable` and no other trace, and the run can PASS; `show()` prints no events, so the developer sees "PASS". On Safari 27.2 the lock was held in all four runs, and the page now tells the developer to set Auto-Lock to Never, so the risk is small.
- **Proposed fix.** Either fail (or mark `PASS (no wake lock)`) when the lock was unavailable, or print a line in `show()` when it was; say in the record which.
- **Verification.** Headless with `navigator.wakeLock` deleted by a hook: the screen and result show the missing lock.

### M1-ipad-011-R29-F03 — Minor — the breadcrumb's `hidden_during_run` is also set by any reload or navigation, and its `visibility` goes stale

- **Where.** `tools/ipad_bench/vad.js:81-91` (`markCrumbHidden`), `:248-252` (`res.crumb()`); `validation/vad_probe.md:216` ("the breadcrumb also records the visibility and whether the page was hidden during the run").
- **Requirement.** R28-F01's purpose: an `INTERRUPTED` report should say whether a screen lock, rather than a crash, ended the run.
- **Evidence.** Headless E: a plain `location.reload()` with the page visible throughout produces `INTERRUPTED` with `previous_run.hidden_during_run: true` — unloading fires `visibilitychange` to `hidden`. So the same value results from the screen locking, from the user reloading or leaving the page, and from Safari reloading a tab. In C, D and E the crumb's `visibility` reads `"visible"` after the hide, because `markCrumbHidden` adds only the flag. An out-of-memory kill without events still leaves `false`, which is correct.
- **Proposed fix.** In `markCrumbHidden`, write `visibility: 'hidden'` and `hidden_at_iso`; in the `pagehide` handler add `unloaded: true` (and `persisted`). Then "hidden, not unloaded" means the page was backgrounded and later killed; "unloaded" means a reload or navigation. Say in the record what each field means.
- **Verification.** Headless E gives `unloaded: true`; headless C, reading the crumb while hidden, gives `visibility: 'hidden'` and `hidden_at_iso` without `unloaded`.

### M1-ipad-011-R29-F04 — Minor — test counts and the uncommitted-work list are stale outside `vad_probe.md`

- **Where.** `DEVELOPMENT_STATUS.md:49-53` (365 = 264 + 101; "9 speech-detector assets"), its "Active checkpoint" list of uncommitted work (ends at `M1-ipad-009`); `README.md:19` ("264 tests"); `reviews/M1-ipad-010/resolution.md` R26-F02 row ("Recorded as open").
- **Requirement.** `AGENTS.md`: update `DEVELOPMENT_STATUS.md` and the records when a checkpoint changes; packet scope 3 (status consistent with the decision).
- **Evidence.** I ran 265 Python tests (10 in `test_vad_assets.py`, which the record itself now says) and 101 JS. The status still says 264 and 9 "as of M1-ipad-010 round 3", which was true then but is the current-state section. `M1-ipad-010` and `-011` files (`vad.js`, `vad_core.js`, the probe results …) are untracked but not in the "Everything after it is uncommitted" list. The R26-F02 row in the M1-ipad-010 resolution still reads "open", with no pointer to the decision.
- **Proposed fix.** 366 = 265 + 101, "10 speech-detector assets"; README 265; add M1-ipad-010/011 to the uncommitted list; append "decided Yes, 2026-12-02 (D12)" to the R26-F02 row.
- **Verification.** Read the lines; rerun the counts.

## Scope 3: the bilingual-conversation decision

Recorded consistently. `goal.md:28-31` (0.5 note) and `decisions.md` D12 "Conversation mode too" both say the developer answered yes on 2026-12-02 to conversation mode being bilingual, that its recognition, replies and voice need English, and (D12) that the delivery order is unchanged. The 0.5 note lists §11–13 among the affected sections and says only §14 is amended so far, which is honest. `DEVELOPMENT_STATUS.md` Next action 1 says "Decided 2026-12-02 … (R26-F02, D12, `goal.md` 0.5)". D12's dependency-table row and the §14 rows keep the research-owned parts (English arm approval, voice, per-language detector profile, detector licence) open. I cannot see the developer's answer itself, only these records of it. The only stale trace is the resolution row in F04.

## Open research decisions / evidence gaps

- **Research-owned (gates for stimulus freeze or deployment, not this probe):** approval of an English arm and its materials; the English voice; per-language detector profile; the detector licence (`goal.md` §14, D12).
- **Evidence gaps:**
  - the F01 page has not run on the iPad (the iPad ran `be616311…`); the `end_of_run` mark and the crumb fields are shown only headless;
  - device identity: the result has a desktop-Safari user agent and 4 threads; the iPad model and iPadOS version are the developer's statement only (no `maxTouchPoints` or model in the result);
  - the paced cost per call (F01);
  - whether Safari fires `visibilitychange` before suspending a page on screen lock; behaviour in Low Power Mode; a real out-of-memory kill;
  - the soak was Silero on ORT 1.31.1 only; TEN and ORT 1.22.0 ran 30 s each;
  - memory, live microphone cost, end-of-speech delay, accuracy in either language (all stated in the record as not shown or later checkpoints).

## Verdict

**PASS_FOR_SCOPE**, for M1-ipad-011 round 1: the R28-F01..F03 fixes, the iPad-results section and the bilingual-conversation records.

- No Blocker or Major. R28-F01 works by the stated mechanism (a mid-run release fails the run; the end-of-run release is marked; the breadcrumb gains the flag without corrupting it), R28-F02's allow-list and refused-file test fail on all 9 reverts, and R28-F03 is fixed.
- Earlier guarantees hold: 75 of 75 and 21 of 21 reverts fail; 265 Python and 101 JS tests pass.
- Every iPad figure matches its result file. Four Minors: F01 (the paced means are not exact on a 1 ms clock, so "about 10 times slower" and the ~6% paced cost are overstated; the "cost is small" conclusion holds within bounds) should be corrected before the live stage plans with the paced figure; F02 and F03 are small residuals of R28-F01's intent; F04 is record drift.
- **This verdict does not cover:** the F01 page on the iPad or in Safari; Safari's event order on screen lock or unload; a real out-of-memory kill; detector accuracy; the live microphone path; any web source; the developer's answer itself (only its records); research approval of the bilingual protocol.

## Reviewer permissions

As listed in the packet. I wrote nothing inside `09_nemotron` except this report. The scratch copy of `vad.js` was restored after each headless variant (`8090b61c…`). I stopped only the loopback servers and headless Edge processes I started (ports 8161–8165).
