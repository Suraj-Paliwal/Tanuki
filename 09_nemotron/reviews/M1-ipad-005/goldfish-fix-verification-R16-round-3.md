# Goldfish review — M1-ipad-005 / fix-verification / R16 / round 3

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `packet-round-3.md`, R15's report and `resolution.md`, then the files the packet names. As a fix-verification reviewer I was allowed to see the earlier findings and dispositions.
- **Snapshot:** packet `M1-ipad-005` round 3, base commit `dfd4b5c`, with uncommitted and untracked changes.
  - I ran `sha256sum` on all 10 packet files at the start and again at the end. **All 10 match the round-3 table both times.**
  - `git status --short` was saved at the start and compared at the end: identical (25 entries). `validation/ipad_runs/` does not exist, so nothing was saved by my runs.
- **Stage:** fix verification of R15-F01 to F03 and R15's two carry-forward notes. I answer the packet's four readiness questions. This is the last iteration that `EGM_WORKFLOW.md` §8 allows.
- **Files inspected:** `src/bench/onset.js`, `tools/ipad_bench/bench.js`, `tools/bench_server.py`, `tests/test_bench_onset.mjs`, `tests/test_bench_server.py`, `validation/ipad_bench.md`, the count lines of `DEVELOPMENT_STATUS.md` and `README.md`, and the Elephant's revert script `scratchpad\reverts_bench.py`. `index.html` and `capture-processor.js` were checked by digest only; both are unchanged.
- **Executed**, from `09_nemotron` with `PYTHONDONTWRITEBYTECODE=1`, on Node v24.14.0 and Python 3.13.9. My scratch directory is `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r16`.
  - `python -m unittest discover -s tests -p "test_*.py"`: **PASS**, 245 OK.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **PASS**, 64 of 64.
  - `node --check tools/ipad_bench/bench.js`: **PASS**.
  - **Reverts.** I copied the Elephant's script to `r16\reverts_r16.py` and pointed its working copy at `r16\revb16`, which the script deleted afterwards. **All 45 listed reverts make their suite fail.** I added 4 reverts of my own:
    - 2 are caught: `context_interrupted` removed from the list, and `eventProblems` returning nothing.
    - 2 are missed: removing the handshake timeout (F02 below), and using `Date.now()` only. The second is a design alternative rather than a safety regression, so it is not a finding.
  - **Loopback TLS probe `r16\exp_tls.py`.** It runs a scratch copy of `bench_server.py` on 127.0.0.1 with throwaway certificates and a 1 s read timeout. Results:
    - an idle TCP connection is dropped after 1.00 s;
    - partial headers after a completed handshake are dropped after 1.01 s;
    - an idle client after a completed handshake is dropped after 1.00 s;
    - 30 plain-HTTP connections to the TLS port leave the thread count at its baseline of 2;
    - 30 good GETs also leave the thread count at baseline, but produce 30 `ResourceWarning: unclosed <ssl.SSLSocket …>` on server-side sockets (F03);
    - with an idle socket open, a GET is answered in 0.00 s.
  - **Mutant probe `r16\exp_mut.py`** removes `request.settimeout(self.handshake_timeout)`. Twenty idle sockets then hold 20 threads for more than 3 s against a 1 s read timeout. The suite still passes.
- **NOT_RUN:** anything in Safari or on the iPad, any audio device, and any browser execution of the page. I reviewed `bench.js` by reading only.

## My understanding

The iPad bench is a Safari page. It plays a click on one `AudioContext`, records the microphone through an AudioWorklet that labels each quantum with its context frame, and posts only an analysis JSON to a token-protected local HTTPS server.

A capture or click run must not PASS if the audio or the microphone stopped. Round 2 added two guards for this:
- the audio clock must keep pace with the larger of `performance.now()` and `Date.now()`, because `performance.now()` may stop while the device sleeps;
- any page event during the run that reports a stop (context suspended, interrupted or closed; track muted or ended; `pagehide`; Stop; a run fault) fails the run.

Round 2 also moved the server's TLS handshake off the accept thread and under the read timeout, so one idle connection no longer blocks other clients. It added boundary tests for the 0.1 s edge and 0.25 s lag tolerances and for the mixed frame basis.

## Readiness answers

### Q1. Are R15-F01 … F03 fixed by the stated mechanisms, and does each guard fail on revert?

| ID | Mechanism present? | Guard fails on revert? | Notes |
|---|---|---|---|
| R15-F01 | Yes. `onset.js:218` takes `Math.max(wallS, epochS)`. `bench.js:144`, `152` and `158` record `Date.now()` at the start and end. `onset.js:342-351` defines `STOPPING_EVENTS` and `eventProblems`, which are applied at `bench.js:216-218` (clicks) and `bench.js:243` (capture) | Yes: 3 of 3, plus my 2 extra event reverts | The context-event recording is weaker than it looks (F01 below) |
| R15-F02 | Yes. `bench_server.py:183-198`: `finish_request` runs in the per-request thread, sets the timeout, then wraps | The accept-thread revert is caught. **The timeout itself is not pinned** (F02) | The read timeout still applies after the handshake (probe, cases 2 and 5) |
| R15-F03 | Yes. Tests at `test_bench_onset.mjs:316-350` | Yes, 3 of 3 | R15's "0.24/0.26" became "0.2/0.3"; that is adequate |
| R15 notes | Yes. `ipad_bench.md:69-78` records the M2 lead obligation and the M3 capture-frame deadline | n/a | — |

### Q2. Do the new rules add a false FAIL in a healthy run, or a path to a false PASS?

**Taking the larger of `performance.now()` and `Date.now()`.**
- A false FAIL needs a forward step of more than 0.25 s in system time during the run.
  - iPadOS normally slews small corrections. A step of that size would be rare.
  - The resulting FAIL is visible in `problems` as a clock lag, and a rerun clears it.
  - A backward step lowers `epochS`, and `max` then falls back to `performance.now()`, so it cannot cause a FAIL.
- The drift between the audio clock and the system clock over 30 s (at about 50 ppm, roughly 1.5 ms) is negligible.
- This is an acceptable nuisance, and `onset.js:185-186` states it.

**The stopping-event list.**
- None of the listed events should fire in a healthy, uninterrupted run:
  - the start-up `suspended` to `running` transition happens before `beginRun` takes `firstEvent`;
  - `visibility_*`, `pageshow`, `wake_lock_*` and `context_running` are not in the list, and `test_bench_onset.mjs:354` confirms this.
- Two things I cannot verify:
  - whether iPadOS Safari emits a spurious track `mute` when the page starts playing audio while capturing;
  - whether it emits a context state change when the click output starts.
- Either would show as a FAIL with a named event, so it is a safe-direction risk to watch on the first iPad run.
- I found no new false-PASS path. The weakness I did find (F01) is defence in depth only, because the `Date.now()` lag, the frame gaps and the no-input checks still apply.

**The TLS server change.**
- The read timeout applies after the handshake: `StreamRequestHandler.setup` sets it on the wrapped socket, and the probe shows a drop at 1.0 s.
- A failed handshake does not leak a thread. The thread count returns to baseline after 30 failures.
- A failed handshake does not leak a socket either: `SSLSocket._create` closes itself when the handshake fails.
- After a **successful** handshake, however, the server never explicitly closes the wrapped socket (F03).

### Q3. Is `eventProblems` applied to both run types, and to the right slice of events?

- **Both run types: yes.** `runClicks` makes the verdict FAIL on any problem (`bench.js:216-218`). The precedence `(fault || problems.length) ? 'FAIL' : …` is correct. `runCapture` adds the event problems to the integrity problems (`bench.js:243`).
- **The slice: yes.**
  - The slice is `events.slice(run.firstEvent)`, with `firstEvent` taken in `beginRun` (`bench.js:145`).
  - It is evaluated after `endRun`'s 150 ms settle, so it also includes events in that window. That errs towards FAIL.
  - `busy` prevents two runs from sharing a slice.
  - A `run_fault` is noted before `endRun`, so it is included.
- **A Stop during a run** records `audio_stopped` (`bench.js:99`), which fails the run.
- **A caveat on what gets recorded:** see F01.

### Q4. Regression: everything R14 and R15 passed

| Property | Result | Evidence |
|---|---|---|
| Microphone opens only on a tap | Unchanged | `getUserMedia` appears only in `startAudio` (`bench.js:60`) |
| No audio is posted | Unchanged | `post()` sends the analysis object; the rows hold onset times and thresholds, not samples |
| Microphone not routed to the speaker | Unchanged | gain-0 sink, `bench.js:69-71` |
| Allowlist, token, Host, Origin, size, short body, negative length, CA gating | Unchanged | suite passes; all of the corresponding reverts are caught |
| Certificate properties | Unchanged | cert tests pass; reverts caught |
| R14-F01 coverage, R14-F02 basis, R14-F03 net judgement | Unchanged | tests pass; reverts caught |
| Counts in `README.md` and `DEVELOPMENT_STATUS.md` (245 + 64) | Match my runs | `README.md:19-20`, `DEVELOPMENT_STATUS.md:49-50` |

## Findings

### M1-ipad-005-R16-F01 — Minor — Context state events record the context's state when the handler runs, not the transition, so an interruption can be logged as `context_running`

- **Location:**
  - `tools/ipad_bench/bench.js:58`: `ctx.onstatechange = () => note('context_' + ctx.state)`;
  - `bench.js:23-26`: `note` reads the global `ctx`;
  - `src/bench/onset.js:342-345`: `STOPPING_EVENTS`.
- **Requirement.** R15-F01's fix is that the verdict fails on "any event during the run that says the audio … stopped" (`resolution.md`, round 2; `ipad_bench.md:91-93`).
- **Evidence.**
  - The handler names the event after the state at the moment the handler runs.
  - On a screen lock, Safari can freeze the page's JavaScript. The `interrupted` statechange is then queued, and the context returns to `running` on unlock before the queued handlers run.
  - Both handlers then read `ctx.state === 'running'` and record `context_running` twice. Neither record is in `STOPPING_EVENTS`.
  - Separately, `stopAudio` sets the global `ctx = null` before `close()` resolves (`bench.js:97-98`). The `closed` handler then throws a TypeError, so `context_closed` is never recorded. `audio_stopped` still is, so the Stop case remains covered.
- **Failure scenario.** In step 6 the developer locks the screen for 5 s.
  - Safari interrupts the context and freezes the page. On unlock the context resumes.
  - The events log shows two `context_running` entries, and the event gate is silent.
  - The run is then judged only by the clock-lag, gap and no-input checks. If Safari advanced `currentTime` across the interruption without a frame jump, and no `track_mute` fired, nothing catches it.
  - That combination is unverified and needs several things to go wrong together, so this is a weakening of defence in depth, not a demonstrated false PASS.
- **Proposed fix:**
  - Treat **any** `context_*` statechange during a run as a problem, since a healthy run has none.
  - Alternatively, record the previous and new state per event, using the run's own `c` (`c.onstatechange = () => note('context_state_change', { now: c.state })`) and not the global `ctx`.
- **Verification:**
  - A unit test in which `eventProblems([{ type: 'context_running' }])` during a run is a problem, or the equivalent for the new event type.
  - On the iPad, the lock run's events log shows the interruption.
- **Disposition suggestion:** carry to the first iPad run (round limit reached).

### M1-ipad-005-R16-F02 — Minor — No test pins the TLS handshake timeout; removing it leaves every idle connection holding a thread forever, and the suite stays green

- **Location:**
  - `tools/bench_server.py:193`: `request.settimeout(self.handshake_timeout)`;
  - `tests/test_bench_server.py:152-180`: the only TLS stall test.
- **Requirement.** R15-F02 was resolved as "the TLS handshake runs … under the read timeout" (`resolution.md`, round 2). R15's proposed verification also required "the idle one is dropped within `read_timeout`".
- **Evidence.**
  - My extra revert, which deletes line 193, gives `MISS … ['OK']`: the server suite passes.
  - `r16\exp_mut.py` on that mutant shows 20 idle sockets holding 20 threads for more than 3 s with a 1 s read timeout, and the idle socket is never closed.
  - The existing test only checks that a *second* client is served, and that still holds because the threads are separate.
- **Failure scenario.** A later edit drops or misplaces the `settimeout`, for example by moving it after `wrap_socket`. Each scanner probe on the room Wi-Fi then pins a thread and a socket for the server's lifetime, with every test green.
- **Proposed fix.** Extend `test_an_idle_connection_does_not_stall_other_clients`: with `read_timeout=1.0`, assert that `idle.recv(1)` returns `b''` within about 2 s.
- **Verification.** The handshake-timeout revert then fails the suite.

### M1-ipad-005-R16-F03 — Minor — After a successful handshake the server never closes the wrapped TLS socket; garbage collection does

- **Location:** `tools/bench_server.py:191-198`.
- **Evidence.**
  - `finish_request` rebinds the local name `request` to the new `SSLSocket`. `socketserver`'s `process_request_thread` then calls `shutdown_request` with the *original* raw socket. `wrap_socket` has already detached that socket, so the shutdown and close are no-ops.
  - The `SSLSocket` is closed only when it is garbage-collected.
  - Under `python -X dev`, 30 good GETs produce 30 `ResourceWarning: unclosed <ssl.SSLSocket … laddr=('127.0.0.1', <server port>)>`.
  - The thread count and file descriptors return to baseline, because CPython's reference counting frees each socket promptly.
- **Failure scenario.** This has little practical impact today. There is no orderly TLS or TCP shutdown: close happens whenever the handler object is released. If a reference cycle or a future change keeps a handler alive, for example an exception traceback held in a log, the descriptors accumulate silently. The warnings also add noise to any `-W error` test run.
- **Proposed fix.** In `finish_request`, wrap the call in `try: super().finish_request(request, client_address) finally: self.shutdown_request(request)` when TLS is used.
- **Verification.** The `-X dev` probe shows no unclosed `SSLSocket` warnings.

### M1-ipad-005-R16-F04 — Minor — The record lists event gating as a condition of "continuous", but the saved `capture_integrity.continuous` ignores events

- **Location:**
  - `validation/ipad_bench.md:82-94`: "A capture counts as continuous only if all of these hold: … no event during the run says the audio or the microphone stopped";
  - `src/bench/onset.js:229-230`;
  - `tools/ipad_bench/bench.js:241-249`.
- **Evidence.**
  - Event problems are added only to the page's `problems` and `verdict`. `capture_integrity.continuous` in the saved JSON is computed without them.
  - `ipad_bench.md:105-106` also calls the context-versus-wall-clock rate "informational", although line 87 makes it a gate.
- **Failure scenario.** A lock run in which Safari reports `context_interrupted` but the frames stay clean is saved with `verdict: FAIL` and `capture_integrity.continuous: true`. Someone reading the JSON for D11 could cite `continuous: true` as evidence that Safari held the recording across the lock.
- **Proposed fix:**
  - In `ipad_bench.md`, separate "the capture is continuous" (integrity) from "the run passes" (integrity plus events, a closed context, an ended track and the frame basis).
  - Reword line 105 to say that the lag is a suspension gate, not a calibrated drift figure.
- **Verification.** Read-through only.

## Open research decisions / evidence gaps

- **The iPad gate.** Every iPad figure is still **NOT_RUN**:
  - both click modes;
  - capture continuity and screen-lock behaviour;
  - `currentFrame` support;
  - the applied `track_settings`;
  - Stop and `start_arg` on the page;
  - whether Safari fires spurious `track_mute` or statechange events in a healthy run, which would be a false FAIL in the safe direction;
  - what the event log shows during a lock (F01).

  The M1 iPad gate stays open.
- **M2 and M3 obligations** are now recorded in `ipad_bench.md:69-78`. They are gates for those milestones, not defects here.
- **Research gates.** The 100 ms target is a candidate (`goal.md` §14). R13-F01 and R13-F02 are carried to M3, as before.

## What I could not verify

- **Safari and iPadOS behaviour:**
  - whether `performance.now()`, `Date.now()` and `AudioContext.currentTime` behave during a lock as assumed;
  - whether statechange handlers are delayed while the page is frozen (the premise of F01);
  - whether `track_mute` fires on a lock.
- **Page logic (`bench.js`) by execution.** I traced it by reading only.
- **TLS with iPad Safari on the LAN.** The TLS results come from loopback with Python clients.
- **The size of NTP steps on iPadOS** during a run.

## Verdict

**PASS_FOR_SCOPE** for the `M1-ipad-005` bench-tooling scope at the round-3 snapshot (10 digests unchanged at start and end).

- **What is fixed.**
  - R15-F01, F02 and F03 are fixed by their stated mechanisms.
  - The R15 notes are recorded.
  - All 45 listed reverts fail their suites.
  - 245 Python and 64 JS tests pass.
  - The regression properties from R14 and R15 hold.
  - I found no false FAIL in a healthy run beyond a rare, visible NTP-step nuisance, and no new path to a false PASS.
- **What remains.** Four Minors:
  - F01 weakens the event gate as defence in depth;
  - F02 is a test gap in the handshake-timeout guard;
  - F03 is socket-close hygiene;
  - F04 is record wording.

  None is a Major. Under §8 they should be carried forward with an owner. F01 and F04 are best settled at the first iPad run.
- **What this verdict does not cover.** It is not an iPad measurement, a timing pass, an acoustic-latency result or a research approval. It covers only this snapshot.
