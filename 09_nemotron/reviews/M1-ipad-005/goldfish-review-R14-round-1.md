# Goldfish review — M1-ipad-005 / readiness (focused: port fidelity, timing, capture integrity, page, server, records) / R14 / round 1

## Provenance and scope

- **Fresh context:** yes. A subagent started without the development conversation. It read only `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, the packet, and the files and dependencies the packet references.
- **Snapshot:** packet `M1-ipad-005` round 1, base commit `dfd4b5c`, with uncommitted changes.
  - I took SHA-256 digests with `sha256sum` at the start and again at the end. All 11 packet files match the packet table both times. **There is no mismatch.**
  - The reference files `tools/check_audio.py` (`7ee1c96b…`), `goal.md` (`d0504f70…`) and `decisions.md` (`f760964f…`) match the `M0-platform-004` round-3 packet digests at both points.
  - `validation/ipad_runs/` does not exist, so no iPad result has been saved.
- **Stage:** readiness for the bench tooling only, covering the six questions in the packet. It does not cover any iPad measurement.
- **Files inspected:**
  - `src/bench/onset.js`
  - `tools/ipad_bench/index.html`, `bench.js` and `capture-processor.js`
  - `tools/bench_server.py`
  - `tests/test_bench_onset.mjs` and `tests/test_bench_server.py`
  - `validation/ipad_bench.md`, `DEVELOPMENT_STATUS.md` (relevant sections), the `README.md` diff and `.gitignore`
  - `tools/check_audio.py`, which is the port source
  - `decisions.md` D3 and D11, and `validation/hardware_2026-11-22.md` (the lead/net passage)
  - the Elephant's revert script
- **Executed.** I ran everything from `09_nemotron` with Node v24.14.0 and Python 3.13.9. My scratch directory is `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r14`.
  - `python -m unittest discover -s tests -p "test_*.py"`: **PASS**, 239 OK.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **PASS**, 51 pass.
  - `node --check` on `bench.js` and `capture-processor.js`: **PASS**.
  - The revert script, copied to `r14\reverts_r14.py` with its working directory moved into my scratch: **26 of 26 reverts caught**. "Size not checked" was caught only by a timeout, as the packet says.
  - **My additional revert.** I changed the target to use the gross p95 (`q <= targetMs`). The JS suite still passed 17 of 17, so no test pins that rule (see F03).
  - **Node simulation `r14\exp1.mjs`** of `CaptureBuffer` and `analyseTrials`. Results are given in F01 to F03.
  - **Loopback server probe `r14\exp2.py`** against a scratch copy, run on 127.0.0.1 over HTTP:
    - path traversal: 404;
    - bad Host: 421;
    - `kind` set to `../../../etc/passwd/x`: saved as `…-etc_passwd_x.json` inside the output directory;
    - honest 5 MB body: 413;
    - **`Content-Length: -1` with a 5 MB body: 200, and 5,243,483 bytes saved** (F05).
  - **TLS probe `r14\exp3.py`** on 127.0.0.1 with throwaway certificates:
    - GET `/bench/` and POST a result, verifying against the generated CA: 200 and 200.
    - CA extensions: BasicConstraints ca=True with path length 0 (critical); KeyUsage keyCertSign and cRLSign (critical); NameConstraints permitting only 127.0.0.1/32 and `localhost` (critical); validity 397 days.
    - Leaf extensions: serverAuth EKU, ca=False, the expected SAN, validity 397 days.
    - A leaf signed by that CA for 127.0.0.2 was **rejected** by OpenSSL with CERTIFICATE_VERIFY_FAILED, so the name constraint is enforced.
- **NOT_RUN:**
  - anything on the iPad or in Safari;
  - any audio device;
  - any browser execution of `bench.js` or `capture-processor.js`. I reviewed them statically.

## My understanding

The bench is a Safari page that opens the microphone only on an operator tap. It plays a 2 kHz click on a shared `AudioContext`, either scheduled 100 ms ahead or started from the main thread at the deadline. It records the microphone through an AudioWorklet that stamps each render quantum with `currentFrame`.

The page then finds each click with the detector ported from `check_audio.py` and posts only the analysis JSON to a token-protected local HTTPS server. Because the deadline, the scheduled start and the capture labels share one context clock, the measured figure is output delay plus capture delay. The packet argues that this sum equals the participant's extra silence, because the pause timer will see speech through the same capture path.

A second mode, the capture test, records for N seconds and should show whether Safari keeps the capture unbroken, including across a screen lock. The checkpoint claims the tooling only. Nothing has run on the iPad.

## Answers to the readiness questions

1. **Port fidelity: largely yes, with one unstated divergence in the verdict rule.**
   - **Matches.** The click matches: cosine phase, 10 ms lead, 20 ms body, 0.3 amplitude and a linear fade over the last 5 ms. The detector matches: 8x noise RMS, a floor of 300/32768 in float units, and a sustain test of 2 ms where at least 25% of samples are above half the threshold. The p95 rank uses half-to-even rounding. The `at_window_start`, `before_clip_body` and `early_outlier` rules match, as do the 15 ms suspect residual, the shortfall rule and the early-trigger rule applied over all trials.
   - **Intended differences that are stated.** The windows are anchored on `startAt` (`onset.js:25`, and the packet). `before_clip_body` uses `startAt` in place of `committed_at`.
   - **Differences that are not stated:**
     - **The target is judged net of the click lead in JS** (`onset.js:254`) but on the gross p95 in Python (`check_audio.py:959`). See F03.
     - The search window ends at a fixed `startAt + 0.6 s` (`onset.js:28`), where Python uses `max(0.6, 3 × estimate)` (`check_audio.py:814`).
     - `early_outlier` measures against `onset − startAt` instead of against the device-latency estimate.
     - Trials whose noise window precedes the capture are skipped (`onset.js:185`), where Python clamps them.
     - At 44.1 kHz the fade length rounds to 221 samples instead of 220.
   - The differences in the last list are low-impact.
2. **The round-trip argument: sound under its stated assumptions, and not overstated in `ipad_bench.md` §"What the click figure is".**
   - **Can samples be placed earlier than they were heard?** On the `currentFrame` basis they cannot. Input samples delivered in a quantum stamped frame F were physically captured no later than F, because input latency is causal. Labels are therefore late by the capture delay, never early.
   - **The exception is the worklet's `counted` fallback** (`capture-processor.js:22-23`). Its labels start at 0 instead of the true context frame, so they are early by the context time that elapsed before the worklet started. The analysis does not look at the basis, and I reproduced a false PASS (F02).
   - **An assumption the records should add.** The argument needs M3's pause deadline to be computed from the capture-frame label of the speech end. If it were computed from main-thread time when the VAD result arrives, the sum would no longer be the participant's silence. This belongs in M3 and is not a defect here.
3. **Capture integrity: mixed.**
   - **Within the stream, the rules work.** Frame gaps are listed and left as holes, and samples after a gap are not shifted. Both points are tested, and both revert experiments are caught. The zero-run heuristic and its blind spot ("filled with low noise") are stated. A damaged trial window is excluded from `kept`, and it makes the distribution INCONCLUSIVE.
   - **At the end of the stream they do not.** An input that stops and never resumes, an input that never starts, and a suspended context are all invisible. In the capture test each of these gives **PASS** (F01).
   - **A minor point.** The `early_outlier` median is taken over plausible detections, and that set includes damaged-window trials (`onset.js:207`). The effect is bounded, because damaged trials already force INCONCLUSIVE.
4. **The page.**
   - **Scheduling and timing order.** This is correct in both modes.
   - **`startAt` when a timer fires late.**
     - In scheduled mode, `startAt = max(deadline, calledAt)`. When the timer fires late this is a lower bound, because `start()` with a past time begins at the next quantum. That only makes `before_clip_body` slightly more lenient; the figure is measured from the deadline and is unaffected.
     - However, `startAt` is derived from `deadline` and not from the value actually passed to `start()`. In at-deadline mode, the code waits until `currentTime >= deadline`.
     - Together these mean the early-trigger rule can never fire on the page (F07).
   - **The context stopping mid-run.** `waitUntil` throws, the fault is recorded and the verdict is FAIL. That path is good. **Tapping Stop mid-run** instead crashes the run (F04).
   - **Microphone and audio routing.** No path posts samples. The microphone opens only from the Start button's `onclick`. The worklet writes no output and feeds a gain of 0, so the microphone is not routed to the speaker. `track_settings` may carry device identifiers but not audio.
5. **The server.**
   - **Correct.** The allowlist is exact-match and I could not read anything outside it. The token is compared in constant time. Host is checked on every request and Origin on POST. Only `application/json` objects are accepted. Filenames are sanitized and de-duplicated under a lock, and nothing is written outside `--out`. The certificates are correct, and the name constraint is enforced.
   - **Gaps:**
     - the size limit can be bypassed with a negative `Content-Length` (F05);
     - the CA is handed out over plain HTTP with no fingerprint check (F06).
6. **Records.**
   - `validation/ipad_bench.md` and `DEVELOPMENT_STATUS.md` say plainly that nothing has run on the iPad. The test counts (17 JS bench tests, 8 server tests, 239 Python, 51 JS) match what I ran.
   - **One overstated statement.** `ipad_bench.md:62-64` says "A worklet keeps running when the microphone stops delivering". That is an untested claim about Safari presented as fact. It is also contradicted by the processor's own `samples: null` branch, which the page discards. The run procedure (step 6) relies on the capture verdict to judge a screen lock (F01).

## Findings

### M1-ipad-005-R14-F01 — Major — The capture test reports PASS when the capture stopped, never started, or lost wall time to a suspension

- **Location:**
  - the capture verdict at `tools/ipad_bench/bench.js:193-198`;
  - `src/bench/onset.js:151-162`, `integrity()`, where `continuous` only means "no gap between pushes";
  - the page dropping null-input quanta at `tools/ipad_bench/bench.js:74`, against `capture-processor.js:29-32`;
  - the procedure at `validation/ipad_bench.md:62-64` and `103-104`.
- **Requirement.** D3 and D11 make capture continuity through a whole trial an M1 question; D11 says Safari failing to hold a continuous recording would overturn the platform. The packet asks the same in Q3.
- **Evidence.** I reproduced this with `r14\exp1.mjs` against the snapshot's `onset.js`:
  - **(A) Input stops for good.** Pushes for 10 s of a 30 s run, then none, give `{"continuous":true,"frames_written":480000,"gaps":0,...}`.
  - **(B) No input ever arrives.** `{"continuous":true,"frames_written":0,"frames_spanned":0}`.
  - **(C) The context suspends.** The frames stay contiguous, because the context clock pauses, so `continuous: true`.
  - In every case `runCapture` sets `verdict: integ.continuous && !fault ? 'PASS' : 'FAIL'`, which gives **PASS**.
  - `context_elapsed_s` against `wall_elapsed_s`, the `frames_vs_context_s` value, and the `context_*`, `track_mute` and `track_ended` events are all recorded, but none of them affects the verdict.
  - Null-input quanta from the worklet are skipped without trace. A trailing stop therefore never becomes a gap, and only a stop followed by a resumption does.
- **Failure scenario.** The developer follows step 6 and locks the screen for 5 s in a 30 s capture.
  - Safari interrupts the context and resumes it on unlock. Five seconds of real time are never captured, but the context frames are contiguous, so the result is saved as **PASS**.
  - If Safari instead leaves the context interrupted, no further pushes arrive and the result is still PASS.
  - The status then records that Safari holds a continuous recording across a lock. That is the exact D11 question, answered falsely.
- **Proposed fix.** Move the capture verdict into a pure function in `onset.js` and have it fail or report INCONCLUSIVE when any of these holds:
  - `frames_written === 0`;
  - `frames_spanned` is less than requested × sample rate minus a stated tolerance;
  - `|wall_elapsed − context_elapsed|` exceeds a stated tolerance;
  - any `context_` state change other than `running`, or a `track_mute` or `track_ended` event, occurs during the run.

  The page should also pass null-input quanta to the buffer as explicit holes, recording frame and length, instead of dropping them. Finally, reword `ipad_bench.md:62-64` as a hypothesis to be measured.
- **Verification.** Add Node tests for (A), (B) and (C) and for a wall-clock shortfall, each expecting a result other than PASS. A revert that restores `continuous`-only must fail them.
- **Scope blocked.** The capture test and its screen-lock procedure. The click analysis is not affected, because a dead input there makes detection FAIL.

### M1-ipad-005-R14-F02 — Minor — The `counted` frame basis places samples earlier than heard, and the analysis ignores the basis

- **Location:**
  - `tools/ipad_bench/capture-processor.js:14,22-23`, where the counter starts at 0;
  - `tools/ipad_bench/bench.js:73`, which records only the basis of the last message;
  - `src/bench/onset.js:175-260`, where `analyseTrials` has no basis input.
- **Evidence.** In `r14\exp1.mjs`, run D, the true round trip was 130 ms, which gives FAIL on the `currentFrame` basis. With the labels 60 ms early, the result was median 80 ms and **PASS**. With the labels 40 ms early, the median was 100 ms and the result was also PASS.
- **Failure scenario.** A Safari build without `currentFrame` (none is known; the risk is low) would produce a plausible but early figure and a false PASS. The basis appears only as `frame_basis` in the environment block.
- **Proposed fix.** Pass the basis into `analyseTrials`, or check it in `bench.js`. Make the distribution INCONCLUSIVE unless every message used `currentFrame`, and record whether the basis was mixed.
- **Verification.** Add a Node test in which a counted basis yields INCONCLUSIVE.

### M1-ipad-005-R14-F03 — Minor — The target is judged on the net p95 in JS and the gross p95 in Python; this is unstated and untested

- **Location:** `src/bench/onset.js:254`, `q - leadMs <= targetMs`, against `tools/check_audio.py:959`, `p95 <= target_ms`, where p95 includes the 10 ms lead.
- **Evidence.**
  - Neither the `onset.js` header, the packet's list of intended differences nor `ipad_bench.md` mentions this divergence.
  - In `exp1.mjs` (run E), a gross p95 of 105 ms gives **PASS** on the iPad, while the PC tool would give FAIL for the same delay.
  - Changing the JS rule to the gross p95 leaves the suite at 17 of 17. The existing "target ignores the lead" revert uses `+1000`, so it does not test this boundary.
  - The PC record (`hardware_2026-11-22.md:103-107`) treats the net figure as the meaningful one, so the JS choice may be the intended one.
- **Failure scenario.** Someone compares iPad and PC verdicts on the claim that the figures are made the same way, and a 100–110 ms gross p95 passes on one and fails on the other.
- **Proposed fix.** State the net-of-lead rule as a deliberate port difference in `onset.js` and `ipad_bench.md`, or align the two tools. Add a test at gross 105 ms / net 95 ms that pins the chosen rule.

### M1-ipad-005-R14-F04 — Minor — Tapping Stop during a run crashes it, leaves `busy` set and saves nothing

- **Location:**
  - `tools/ipad_bench/bench.js:89`, where `stopAudio` sets `capture = null`;
  - `bench.js:166` and `193`, where `capture.finish()` is called after the try block;
  - `bench.js:176` and `208`, where `busy = false` runs only on the success path.
- **Failure scenario.** The operator taps Stop during a click run or a capture.
  - In a click run, `waitUntil` throws on the now-null `ctx`; the error is caught and recorded as a fault.
  - In both functions, `capture.finish()` then throws a `TypeError`, which becomes an unhandled rejection.
  - No result is posted, and `busy` stays `true`. After Start is tapped again, every run button returns silently until the page is reloaded.
  - This cannot produce a false PASS, but the fault record is lost and the bench appears dead.
- **Proposed fix.** Keep a local `const cap = capture`. Wrap the whole body in `try`/`finally { busy = false; }`, and post a FAIL result with the fault when the run is stopped.

### M1-ipad-005-R14-F05 — Minor — A negative `Content-Length` bypasses the 2 MB limit

- **Location:** `tools/bench_server.py:139-146`. `int("-1")` passes the `length > MAX_BODY` check, and `rfile.read(-1)` then reads to end of stream.
- **Evidence.** `r14\exp2.py` on loopback sent a valid token, Host and Origin with `Content-Length: -1` and a 5 MB JSON body. The response was 200, and the 5,243,483-byte file `…-x.json` was saved. With an honest `Content-Length` the same body gets 413.
- **Failure scenario.** A client holding the token sends an arbitrarily large body, which is read into memory and written to `validation/ipad_runs/`. The Origin header is trivial to forge outside a browser, and the token sits in the page URL. This contradicts the documented 2 MB guarantee (`bench_server.py:5-6`, `ipad_bench.md:77-78`).
  - Separately, a declared length larger than the body makes the handler thread wait forever, because no socket timeout is set. The packet's own revert note shows this.
- **Proposed fix.** Reject `length < 0` with 400, and set a handler `timeout`, for example `timeout = 10` on the handler class.
- **Verification.** Add tests for a negative length and a short body.

### M1-ipad-005-R14-F06 — Minor — The CA certificate is fetched over plain HTTP and never fingerprint-checked

- **Location:** `tools/bench_server.py:182-212` and `336`; `validation/ipad_bench.md:91-96`.
- **Failure scenario.** The procedure itself says the network may be a campus or shared Wi-Fi. On such a network, another host can answer `http://<ip>:8080/ca.crt` (by ARP or DNS spoofing) with its own **unconstrained** CA. The operator then installs it and turns on full trust on the participant's iPad. The name constraint protects only the certificate that is actually generated.
- **Proposed fix.** Print the CA's SHA-256 fingerprint at `--make-cert` and at server start. Have the procedure check it in the iPad's profile details before turning on trust, or transfer `ca.crt` by cable or AirDrop.

### M1-ipad-005-R14-F07 — Minor — The page's early-trigger check is unfalsifiable: `startAt` is not the value passed to `start()`

- **Location:** `tools/ipad_bench/bench.js:146-154`. Scheduled mode calls `s.start(deadline)` but records `startAt = Math.max(deadline, calledAt)`. At-deadline mode returns only after `currentTime >= deadline`.
- **Failure scenario.** `startAt >= deadline` always holds, so `earlyCommits` is always 0 on the page. A future edit that scheduled `start(deadline - x)` would still report "no early trigger". The JS tests exercise the rule only with hand-built trials.
- **Proposed fix.** Compute `const when = deadline;`, call `s.start(when)`, and record `startAt = Math.max(when, calledAt)` together with `when`. Optionally assert in a test, or in a page self-check, that `when` is recorded.

## Open research decisions / evidence gaps

- Every iPad figure is **NOT_RUN**: the click round trip in both modes, capture continuity, screen-lock behaviour, the applied `track_settings`, and whether `currentFrame` exists in Safari on iPadOS 27.2.1. The M1 iPad gate stays open.
- Whether the round trip equals the participant's extra silence depends on M3 computing the pause deadline from capture-frame labels (answer to Q2). This should be carried into the M3 design.
- The 100 ms target is a candidate, not a research-approved tolerance (`goal.md` §14). It is not affected by this review.
- R13-F01 and R13-F02 are deferred to M3, as listed in the packet.

## What I could not verify

- Any behaviour in real Safari or on the iPad. This includes whether the worklet keeps running, delivers zeros or delivers nothing when the microphone stops or the screen locks; Safari's `currentFrame` support; `start()` behaviour with a past time; and `wakeLock` support.
- That the page module graph actually loads. `/bench/onset.js` is served by the allowlist and `bench.js` imports `./onset.js`, so this looks right, but I did not open it in a browser.
- The certificate install flow on iPadOS and Apple's acceptance of the certificates. Only OpenSSL verification was run.
- That ARP or DNS spoofing works on the developer's network (F06 is a threat model, not a demonstration).

## Verdict

**NEEDS_FIXES** for the `M1-ipad-005` bench-tooling scope.

- **What is sound.** The click analysis is a faithful port, apart from the unstated net-of-lead target rule (F03). The round-trip argument holds on the `currentFrame` basis. The server's allowlist, Host, Origin, token and certificate properties work.
- **What blocks the scope.** F01 is a Major defect. The capture test, including the screen-lock run the procedure prescribes, can report PASS when capture stopped, never started, or lost wall time to a suspension. That would answer a D11 overturn question falsely.
- **Minor findings.** F02 to F07 should be fixed or recorded as deferred.
- **What this verdict does not cover.** It is not an iPad measurement, a timing pass or a research approval. It covers only the snapshot whose digests are listed in the packet, which were unchanged at the start and end of this review.
