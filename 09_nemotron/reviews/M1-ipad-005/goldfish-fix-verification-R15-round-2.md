# Goldfish review — M1-ipad-005 / fix-verification / R15 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `packet-round-2.md`, `packet.md`, R14's report and `resolution.md`, then the files the packets name. As a fix-verification reviewer I was allowed to see R14's findings and the dispositions.
- **Snapshot:** packet `M1-ipad-005` round 2, base commit `dfd4b5c`, with uncommitted and untracked changes.
  - I ran `sha256sum` on all 11 packet files at the start and again at the end. **All 11 match the round-2 table both times.**
  - The reference files `tools/check_audio.py` (`7ee1c96b…`), `goal.md` (`d0504f70…`) and `decisions.md` (`f760964f…`) match the digests R14 recorded.
  - `git status --short` showed the same 25 entries at the start and at the end, so the test runs left nothing in the tree. `validation/ipad_runs/` does not exist.
- **Stage:** fix verification of R14-F01 to F07, answering the packet's five readiness questions. Lenses: capture integrity and timing, page logic, server, and records.
- **Files inspected:** `src/bench/onset.js`, `tools/ipad_bench/bench.js`, `tools/ipad_bench/capture-processor.js`, `tools/bench_server.py`, `tests/test_bench_onset.mjs`, `tests/test_bench_server.py`, `validation/ipad_bench.md`, the relevant parts of `DEVELOPMENT_STATUS.md`, the `README.md` diff, `reviews/INDEX.md` rows, and the Elephant's revert script `scratchpad\reverts_bench.py`.
- **Executed**, from `09_nemotron` with `PYTHONDONTWRITEBYTECODE=1`, on Node v24.14.0 and Python 3.13.9. My scratch directory is `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r15`.
  - `python -m unittest discover -s tests -p "test_*.py"`: **PASS**, 244 OK.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **PASS**, 59 of 59.
  - `node --check` on `bench.js` and `capture-processor.js`: **PASS**.
  - **Reverts.** I copied the Elephant's script to `r15\reverts_r15.py` and moved its working copy into my scratch (`r15\revb15`, deleted afterwards). **All 38 listed reverts make their suite fail**, which reproduces the claim. I added 6 reverts of my own; their results are in F03.
  - **Node simulation `r15\exp_healthy.mjs`.** It feeds a scratch copy of `onset.js` the message order that `beginRun`/`endRun` produce, to answer Q2. Results are under Q2 and F01.
  - **Loopback TLS probe `r15\exp_tls_stall.py`.** It runs a scratch copy of `bench_server.py` with throwaway certificates on 127.0.0.1. Results are in F02.
- **NOT_RUN:** anything in Safari or on the iPad; any audio device; any browser execution of the page. I reviewed `bench.js` and `capture-processor.js` by reading them only.

## My understanding

The bench is a Safari page. It opens the microphone only when the operator taps, plays a 2 kHz click on one `AudioContext`, and records through an AudioWorklet that labels each quantum with `currentFrame`. A pure module (`onset.js`) then finds the click, or checks a plain capture for continuity, and the page posts only the analysis JSON to a token-protected local HTTPS server.

The round-2 fixes do five things:
- A capture counts as continuous only if it covers the run at both ends (within 0.1 s) and the audio clock kept pace with a wall clock (within 0.25 s). Quanta that arrive with no input become holes.
- A frame basis other than `currentFrame` blocks a PASS.
- The target is judged net of the click's 10 ms lead, and this is stated.
- Stop during a run no longer crashes the page.
- The server refuses bad lengths and slow bodies, and serves the CA only on request with a fingerprint check.

The capture test exists to answer D11's question: does Safari keep recording continuously, including across a screen lock?

## Readiness answers

### Q1. Is each finding fixed by its stated mechanism, and does each guard fail on revert?

| ID | Mechanism present? | Guard fails on revert? | Notes |
|---|---|---|---|
| F01 | Yes: `onset.js:186-226`; page `bench.js:72-81`, `147-162` and `226-255` | Yes, 6 of 6 | One residual false-PASS path remains (my F01). The tolerance values themselves are not pinned (my F03) |
| F02 | Yes: `onset.js:127-130`, `285`, `301`; `bench.js:242` | Yes | The `'mixed'` branch is untested (my F03). Its impact is low, because `'mixed'` also fails the gate |
| F03 | Yes, stated in `onset.js:318-321` and `ipad_bench.md:66-69`; the result carries `p95_net_ms`, `p95_gross_ms` and `judged_on` | Yes. The gross-105/net-95 test pins the boundary that R14 found untested | — |
| F04 | Yes, by reading: `beginRun` and `endRun` hold their own `c` and `cap`, and `busy` is cleared in `finally` (`bench.js:221-223`, `252-254`) | Not reachable from Node | See Q3 |
| F05 | Yes: `bench_server.py:148-159`, `192` | Yes, 3 of 3 | The read timeout does not cover the TLS handshake (my F02) |
| F06 | Yes: `--serve-ca`, fingerprint printing, `ipad_bench.md:109-121` | Yes | — |
| F07 | Yes: `bench.js:186-202` records `start_arg` and derives `startAt` from it | Page only | Traced: changing `when` to `deadline - x` would now produce `startAt < deadline` and fire the early-trigger rule |

### Q2. Do the fixes add a false FAIL, or a new path to a false PASS?

**False FAIL in a healthy run: I found none.** `exp_healthy.mjs` simulated main-thread `currentTime` quantised to a 1024-frame IO buffer:

- **In-flight messages from before `t0`** only move `firstFrame` earlier, so the head shortfall is 0.
- **A first message 25 ms after `t0`** gives a head shortfall of 0.043 s. Only a first frame more than about 0.08 s after the real `t0` trips the check.
  - The worklet has been posting since `startAudio`, long before `beginRun`. The first quantum after `t0` therefore follows within one render burst, and the delay of `addModule` does not apply.
  - The worst plausible case is a very large IO buffer (4096 frames, about 85 ms) together with main-thread lag. That stays under 0.1 s, but the margin is narrow.
- **The 150 ms settle** covers message delivery of up to about 140 ms at the end. A delivery lag of 300 ms gives "stopped 0.149 s early".
  - That FAIL is conservative and would show in `problems`. It is not a false PASS.
- **Clock lag.** A 0.2 s difference from wall-clock jitter stays under 0.25 s. Lag is checked one-sided only, so an audio clock running ahead of the wall clock is never flagged. That direction cannot hide a missed stretch of time.
- **A remaining source of false FAIL, honest but worth knowing.** If a run starts on the first quanta after Start, before Safari delivers input, those quanta are holes and the result is INCONCLUSIVE or FAIL. Rerunning resolves it.

**New or residual path to a false PASS: one, F01 below.** The "wall clock" is `performance.now()`. It is monotonic, and on Apple platforms it typically does not advance while the device sleeps. The capture verdict also ignores the recorded `context_*` and `track_mute` events. In the device-sleep case the simulation returns `continuous`.

### Q3. Page logic that Node cannot reach

- **F04, Stop during a click run.**
  - `stopAudio` sets `ctx = null`. The next `running(c)` in `waitUntil` therefore throws, because `ctx !== c`, and the error is recorded as a fault.
  - `endRun` then uses the run's own `c` and `cap`. `analyseTrials` reports a shortfall, the result is FAIL and is posted, and `busy` is cleared in `finally`.
- **F04, Stop during a capture.** `sleep` is wall-clock time. `endRun` sees `c.state === 'closed'`, which sets `contextClosed` and gives FAIL.
- **Stop followed by Start during a capture.** The new context's worklet messages land in the old run's buffer, because the global `capture` still points at it. They show as overlaps or gaps, and `contextClosed` already gives FAIL. This cannot produce a false PASS.
- **`busy`.** I found no path where it sticks. If `post()` hangs it stays set until the fetch fails, which is the server issue in F02.
- **F07.** `start_arg` is `deadline` in scheduled mode and `0` in at-deadline mode. `startAt = max(when, calledAt)` is correct for both, and the early-trigger rule now responds to the value actually passed to `start()`.
- **`markMissing` use.** `bench.js:79-80` calls it with 128 frames, which matches the worklet's counter. `noteBasis` is applied to no-input messages too, which is correct.
- **The capture verdict's extra conditions.** It checks `contextClosed`, an ended track (on the current global `stream`, which is adequate because a replaced stream implies `contextClosed`) and the basis.
  - **It does not check context interruptions or track mutes, although both are recorded** (F01).

### Q4. Is the F03 decision sound and plainly stated?

Yes. The net figure isolates the system path: the lead is silence inside the test clip. It is stated in the code and in the record, and both figures are reported. A comparison with `check_audio.py` is now possible without confusion.

A point to carry forward: the study's own prompt lead is then counted nowhere in this bench. `ipad_bench.md:67-68` names it an M2 asset property but does not say that M2 must add it before judging against the same target. I list this under evidence gaps, not as a defect.

### Q5. Regression: everything R14 passed

| Property | Result | Evidence |
|---|---|---|
| Microphone opens only on a tap | Unchanged | `bench.js:266`; `getUserMedia` appears only in `startAudio` |
| No audio is posted | Unchanged | `post()` sends only the analysis object; `capture-processor.js` is identical, digest matches |
| Microphone not routed to the speaker | Unchanged | gain 0 sink, `bench.js:69-71` |
| Allowlist, token, Host, Origin | Unchanged | suite passes; reverts caught |
| Certificate properties | Unchanged | `make_certs` unchanged in substance; cert tests and reverts caught |

## Findings

### M1-ipad-005-R15-F01 — Major — A screen lock during which the iPad sleeps can still give a capture PASS: the "wall clock" is `performance.now()`, and the verdict ignores the recorded interruption events

- **Location:**
  - `tools/ipad_bench/bench.js:144` and `151`: `p0` and `endWall` come from `performance.now()`;
  - `bench.js:235`: `sleep()` is a `setTimeout` on the same monotonic clock;
  - `bench.js:238-245`: the capture verdict's conditions;
  - `src/bench/onset.js:213-218`: the clock-lag check;
  - `validation/ipad_bench.md:78-79`: "the audio clock kept pace with the page's wall clock … this is what catches a screen lock that suspends the context".
- **Requirement.** R14-F01 case (C): a suspension that leaves the frames contiguous must not PASS. The governing requirement is D11, where Safari failing to hold a continuous recording would overturn the platform. Step 6 of the procedure locks the screen precisely to answer this.
- **Evidence.**
  - `performance.now()` is a monotonic clock. In WebKit on Darwin it is derived from `mach_absolute_time`, which does not advance while the system sleeps. That `performance.now()` does not count sleep is long-standing behaviour across browsers.
  - Suppose Safari interrupts the audio session on lock and the iPad then sleeps. The context clock, the page timer and `performance.now()` all stop together.
  - On wake, the frames are contiguous, `firstFrame` and `nextFrame` cover `t0` to `endCtx`, and `clock_lag_s` is about 0.
  - `exp_healthy.mjs`, row "device sleep: both clocks stop 5 s", returns `continuous` with no problems. The page then saves **PASS**.
  - The events that would expose this are recorded and then ignored: `context_interrupted`/`context_suspended` from `onstatechange` (`bench.js:58`) and `track_mute` (`bench.js:64`).
  - No absolute wall time from the start of the run is saved. `page_time_iso` is taken only at the end (`bench.js:44`), so the 5 s cannot be reconstructed from the record afterwards either.
- **Failure scenario.** The developer runs step 6 and locks for 5 s.
  - Safari interrupts capture, and iPadOS sleeps the processor.
  - On unlock the context resumes and the result reads PASS, "continuous", with a lag near 0.
  - `DEVELOPMENT_STATUS` then records that Safari holds a recording across a lock. The D11 question is answered falsely, which is the outcome R14-F01 was raised to prevent.
  - Whether iPadOS 27 sleeps within 5 s in this state is unverified. The path is credible, cannot be excluded without the fix, and costs little to close.
- **Proposed fix:**
  - Record `Date.now()` at `beginRun` and `endRun`, and give `integrity` a second lag check against it with the same 0.25 s tolerance. `Date.now()` is real time and keeps advancing across sleep.
  - Make the capture verdict FAIL, or at least not PASS, when any event in `events.slice(run.firstEvent)` is a `context_*` state other than `context_running`, or is `track_mute` or `track_ended`. These are direct evidence, independent of which clocks stop.
  - In `ipad_bench.md:78-79`, say which clock is used and what it cannot see.
- **Verification:**
  - A Node test in which the context, performance and wall clocks all stop except `Date`, expecting a result other than PASS.
  - A pure verdict function, or a test-reachable helper, that fails on an interruption event. Both must fail on revert.
  - On the iPad, compare the saved `Date` span with a stopwatch.
- **Scope blocked.** The capture test's screen-lock verdict only. The click analysis is not affected.

### M1-ipad-005-R15-F02 — Minor — One idle TCP connection stalls the whole HTTPS server: the F05 read timeout does not cover the TLS handshake

- **Location:** `tools/bench_server.py:192-195`.
  - The listening socket is wrapped with `tls.wrap_socket(httpd.socket, server_side=True)`, which keeps the default `do_handshake_on_connect=True`.
  - The handshake therefore runs inside `accept()` on the single serving thread. This happens before the handler, and with it `timeout = read_timeout`, applies to the connection.
- **Requirement.** R14-F05's fix claims "Connections have a read timeout" (`resolution.md`, F05). The server must stay available for the run's result POST.
- **Evidence.** `r15\exp_tls_stall.py`, on loopback, runs a scratch copy with throwaway certificates:
  - a GET before the idle socket: 200 in 0.00 s;
  - **with one TCP connection open that sends nothing: the GET times out after 5.00 s in the handshake;**
  - after closing that socket: 200 again.
  - The stall lasts as long as the idle connection stays open, which can be indefinitely.
- **Failure scenario.** Any device on the shared or campus Wi-Fi that the procedure allows opens a TCP connection to port 8443 and sends nothing. It might be a port scanner, a misbehaving client or an attacker.
  - From then on the iPad's page load and `post()` hang. The run's analysis is shown on the iPad but never saved, and `busy` stays set until Safari's fetch gives up.
  - No integrity or false-PASS impact; it is an availability gap in the claimed fix.
- **Proposed fix.** Wrap with `do_handshake_on_connect=False` and call `self.connection.do_handshake()` in the handler's `setup()`, after the timeout is set. Alternatively, override `get_request` to set a timeout on the raw socket before wrapping it. Either way the handshake runs per connection, in the handler thread, under the read timeout.
- **Verification.** Add a loopback TLS test like `exp_tls_stall.py`: with an idle connection open, a second client still gets 200, and the idle one is dropped within `read_timeout`.

### M1-ipad-005-R15-F03 — Minor — The new tolerances and the `'mixed'` basis are not pinned by any test

- **Location:**
  - `src/bench/onset.js:187`, the defaults `edgeToleranceS = 0.1` and `suspendToleranceS = 0.25`;
  - `onset.js:127-130`, `noteBasis`;
  - `tests/test_bench_onset.mjs:233-296`.
- **Evidence.** These are my extra reverts in `r15\reverts_r15.py`, all run on a scratch copy.
  - **Caught:**
    - edge tolerance 0.1 → 1.0, caught only because the "starts late" case is exactly 1 s.
  - **Missed:**
    - suspend tolerance 0.25 → 2.5: every test still passes. The only lag test uses 5 s.
    - removing the `'mixed'` branch;
    - making `noteBasis` keep only the last basis;
    - dropping the frame-gap entry that `markMissing` adds when a missing quantum arrives after a jump. The no-input entry still makes the capture non-continuous, so the impact is low.
- **Failure scenario.** A later edit loosens the lag tolerance to several seconds, for example to silence a false FAIL on some device. A 1–2 s suspension would then PASS the capture test with every test green. Likewise, a change to `noteBasis` that let a later `currentFrame` message overwrite an earlier `counted` one would let a mixed run PASS the basis gate unseen.
- **Proposed fix.** Add boundary tests:
  - a head or tail shortfall of 0.09 s (continuous) and 0.11 s (not continuous);
  - a lag of 0.24 s (continuous) and 0.26 s (not continuous);
  - a `counted` then `currentFrame` sequence that yields `'mixed'` and an INCONCLUSIVE distribution.
- **Verification.** Rerun the six reverts above; each should then fail its suite.

## Open research decisions / evidence gaps

- **The iPad gate.** Every iPad figure is still **NOT_RUN**: both click modes, capture continuity, screen-lock behaviour, `currentFrame` support, the applied `track_settings`, Stop and `start_arg` on the page, and whether the module graph loads in Safari. The M1 iPad gate stays open.
- **M3.** R14 found that the round-trip figure equals the participant's extra silence only if M3's pause deadline is computed from capture-frame labels, not from main-thread arrival time. I find this carried nowhere: not in `ipad_bench.md`, `resolution.md`, `DEVELOPMENT_STATUS.md` or `decisions.md`. It should be recorded as an M3 design obligation. It is not a defect in this checkpoint.
- **M2.** Under F03 the target is judged net of the click lead, so the study prompt's own leading silence must be added when M2 judges real assets against the same 100 ms candidate. `ipad_bench.md:67-68` names the lead as an M2 property but does not state that obligation.
- **Research gates.** The 100 ms target is a candidate (`goal.md` §14). R13-F01 and R13-F02 are carried to M3.

## What I could not verify

- **Safari and iPad behaviour:**
  - whether `performance.now()`, `AudioContext.currentTime` and timers stop together when iPadOS sleeps (the premise of F01);
  - what the worklet receives when the track is muted or the screen locks;
  - `currentFrame` support;
  - the actual size of Safari's render bursts (the margin under the 0.1 s head tolerance).
- **F04 and F07** by execution. I traced them only by reading.
- **TLS behaviour on the LAN with iPad Safari.** F02 is shown on loopback with a Python client.

## Verdict

**NEEDS_FIXES** for the `M1-ipad-005` bench-tooling scope, round 2.

- **What is fixed.** All seven R14 findings are fixed by their stated mechanisms. All 38 listed reverts fail their suites, and 244 Python and 59 JS tests pass. The Q5 regression properties hold. I found no false FAIL in a healthy run within the tolerances.
- **What blocks the scope.** F01 (Major) leaves a credible residual path to the false PASS that R14-F01 targeted. A screen lock during which the device sleeps stops every clock the check uses, and the verdict ignores the interruption events the page already records. The fix is small: a `Date.now()` lag check plus an event gate.
- **Minor findings.** F02 and F03 should be fixed or deferred with an owner.
- **What this verdict does not cover.** It is not an iPad measurement, a timing pass or a research approval. It covers only the round-2 snapshot, whose 11 digests were unchanged at the start and end of this review.
