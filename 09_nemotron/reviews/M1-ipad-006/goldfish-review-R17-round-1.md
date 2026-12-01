# Goldfish review — M1-ipad-006 / readiness + focused / R17 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a newly spawned subagent with no development-chat history. I read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md` and the packet, in that order, then the cited sources.
- **Snapshot:** packet `reviews/M1-ipad-006/packet.md`, 14-file digest table.
  - At the start I computed full SHA-256 for all 14 files with `sha256sum`. All 14 matched the packet.
  - At the end I recomputed them and compared the first 16 hex characters of each. All 14 still matched, and `git status` was unchanged.
  - **Snapshot: unchanged.**
  - The packet's base-commit statement is inaccurate; see F06.
- **Stage and lenses:** readiness, plus a focused fix-verification of R16-F01 … F04. Lenses: audio feasibility (M1), recording and continuity, server security, and evidence identity. I answer the packet's five readiness questions below.
- **Files inspected:**
  - all 14 snapshot files;
  - `git diff HEAD` for the changed code, and `git show` of `e446b0c` and `dfd4b5c`;
  - `reviews/M1-ipad-005/packet-round-3.md`, `resolution.md` and `packet.md` (for the revert-script path);
  - `goal.md` (§§5–7, the M1 row) and `decisions.md` (D11 and the 100 ms target text);
  - `reviews/INDEX.md`;
  - the revert script `…/scratchpad/reverts_bench.py`, which I inspected before running it.
- **Executed.** All runs used scratch `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r17\`. That held a full project copy in `proj\`, with `PYTHONDONTWRITEBYTECODE=1`. Network use was loopback only, and no audio device was opened.
  - `python -m unittest discover -s tests` (Python 3.13.9): **PASS, 249 OK.** Note: plain `discover` from the root finds 0 tests; the README's `-s tests` form is needed.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` (Node 24.14.0): **PASS, 65/65.**
  - `node --check tools/ipad_bench/bench.js`: **PASS.**
  - The revert script, run from my own copy (`r17/extra_reverts.py`, which loads the Elephant's list unchanged and adds four more): **53 of 53 listed reverts fail their suite, reproduced.** Of my four extras, 3 were **MISSED** (F08).
  - An independent recomputation of every Results figure from the four JSON files (`r17/recompute.py`).
  - A replay of the four recorded `events` arrays through the new `eventProblems` (`r17/replay.mjs`).
  - A loopback TLS probe (`r17/tls_probe.py`): a plain-HTTP request carrying a token, 10 idle sockets, and a client that rejects the CA.
  - A loopback `--serve-ca` probe (`r17/ca_probe.py`): 6 paths, a POST, and 10 idle sockets.
- **NOT_RUN:**
  - anything on the iPad;
  - Safari's `onstatechange` behaviour (read only);
  - the server on a non-loopback address.

## My understanding

The iPad bench plays a 2 kHz click through the iPad's own speaker and finds it in the iPad's own microphone capture. Both use one `AudioContext` clock, so the figure is output delay plus capture delay, measured from the scheduled deadline. A capture run checks that the sample stream is continuous and that the audio clock keeps pace with the wall clocks. The run's verdict also fails on any page or audio event that says audio stopped; after R16-F01, that is any `context_*` state change. The server serves only the page files over local HTTPS on port 8080 and accepts only tokened JSON results. A separate `--serve-ca` mode serves only the CA page over HTTP. The results record should report what the four saved runs show, and no more.

## Answers to the readiness questions

**Q1. Are R16-F01 … F04 fixed, and do the guards fail on revert?**

- **F01: fixed.**
  - `isStoppingEvent` counts any `context_` prefix (`src/bench/onset.js:350-352`).
  - The page names the event from its own context `c` (`tools/ipad_bench/bench.js:57-61`), which I checked by reading.
  - The revert "only named states count" fails the suite.
- **F02: fixed.** The test `test_an_idle_connection_is_dropped_by_the_handshake_timeout_and_logged` fails when the timeout is removed, when the log line is removed, and in my extra revert where the handshake timeout ignores `read_timeout`.
- **F03: fixed on the success path.** The `finally: request.close()` is at `tools/bench_server.py:207-218`, and its revert fails. The exception path is untested (F08).
- **F04: fixed.**
  - `validation/ipad_bench.md:83-102` separates `continuous` from the run verdict.
  - Line 113 says the clock-lag check fails a run.
  - The word "informational" is gone from every snapshot file.

**Q2. Could the F01 rule fail a healthy run?**

- I replayed the recorded events through the new rule. Both click runs and the clean capture give `[]`, so they would still PASS. The interrupted capture gives `2 context_interrupted` plus `2 context_running`, so it is still FAIL.
- Correction to the packet: the clean capture's `events` is `[]`, not `wake_lock_held`. Capture runs never take a wake lock; only click runs use `withWakeLock` (`bench.js:184` versus `233-262`).
- The page's only `context_*` producer is `onstatechange` (`bench.js:61`). `resume()` happens in `startAudio`, before any run can start.
- The runs logged every `context_*` event under the old code too, and none appeared in a healthy run. So there is no observed false FAIL.
- I cannot rule out a benign state change from other Safari behaviour, such as an audio-route or session change, without the device. Such a change errs towards FAIL, which is the safe direction.

**Q3. Server problems?**

- **`--serve-ca` serves only the certificate page.** My probe got 200 for `/` and `/ca.crt`, 404 for `/bench/`, `/bench/bench.js`, `/api/result` and a traversal path, and 501 for POST.
- **One thread leak in `--serve-ca` mode** (F07).
- **TLS path: no leaks.** After 10 idle sockets, the thread count went 2 → 12 → 2 within the 1 s timeout, and Python's dev mode printed no ResourceWarnings.
- **Token: strong and unambiguous.** It is 31^12, about 59 bits, from an alphabet with no l/1/i/O/0/o, generated with `secrets.choice`. The test does not pin that `main()` uses it (F08).
- **Handshake log: nothing sensitive.** The token in a plain-HTTP request to the TLS port is not logged. The log prints only the client IP and the exception repr, for example `SSLError(1, '[SSL: HTTP_REQUEST] http request …')`.

**Q4. Results record.**

Every figure recomputes exactly from the JSON.

| Figure | Recomputed |
|---|---|
| Scheduled run, median / p95 / max | 87.25 / 87.25 / 87.25 ms |
| Scheduled run, net of lead | 77.25 ms |
| Scheduled run, call offset median | −93.33 ms (first trial −98.67) |
| Scheduled run, start offset | 0 |
| At-deadline run, median / p95 / min / max | 92.58 / 92.58 / 87.25 / 92.71 ms |
| At-deadline run, net of lead | 82.58 ms |
| At-deadline run, call offset median | +5.33 ms (trial 0: 0) |
| At-deadline run, residual after the start offset | 87.25–87.375 ms, spread 0.125 ms, so "within 0.2 ms" holds |
| Detections | 20/20 in each run, 0 suspect, 0 damaged |
| Detection threshold | 300/32768 in every trial |
| Click-run clock lags | −0.67 ms and 0 |
| Click-run integrity | no gaps, no zero runs, no missing head or tail |
| Interrupted capture | context 19.344 s vs wall 30.001 s, lag 10.657 s; frames written = spanned = 935 680; 0 gaps |
| Clean capture | lag −1.67 ms, 0 events, continuous |
| Environment | UA, 48 kHz, base latency 2.667 ms, output latency 8.604 ms, `echoCancellation: false`, `noiseSuppression` and `autoGainControl` absent, `currentFrame` basis: all as stated |

The table's rounding of 87.25 to 87.3 matches the page's `toFixed`.

The claims mostly follow from the evidence and are hedged well. The stability claim correctly states what it does not show. The interruption finding is consistent with the data: the two interruption intervals, 5.374 s and 5.271 s, sum to 10.645 s, which accounts for the 10.657 s lag. The unknowns are stated honestly. The overstatements are F01–F05.

**Q5. Evidence identity.**

- All four JSONs record the same page digests: `onset.js 7f30a0b0…`, `bench.js d5528288…`, `capture-processor.js 13703128…` and `index.html 67a0a337…`. These equal the `M1-ipad-005` round-3 snapshot (`packet-round-3.md:45-54`).
- They also equal the CRLF form of commit `e446b0c`.
- The claim that **only the server differed** cannot be verified from the evidence (F06).

## Findings

### M1-ipad-006-R17-F01 — Minor — the headline "extra silence" figure is stated more strongly than the evidence supports

**Where:** `validation/ipad_bench.md:215-220` and `:45-49`; `DEVELOPMENT_STATUS.md:118-121`.

**Requirement:** `goal.md:184` says to "validate actual last-speech-to-audible-response time, detector boundary error and playback delay separately". It defines the candidate target as "playback-onset delay after the eligible deadline". `AGENTS.md` asks that planned evidence not be presented as completed.

**Evidence:**

- The bold claim reads: the "extra silence a participant would get beyond the pause threshold **measures** 77.3 ms". Three things limit it:
  - It rests on the two assumptions that `ipad_bench.md:51-57` still says are "Neither … confirmed on the iPad yet". The Results section never revisits them. The `currentFrame` basis (line 199) is necessary for the second assumption, not proof of it.
  - It leaves out the detector's boundary error or decision latency, which `goal.md:184` lists as a separate component of last-speech-to-response.
  - Line 48 says the round trip "is the quantity the 100 ms target is about", but goal §7 defines the target as playback-onset delay.
- The PASS itself is not at risk. Output delay is at most the round trip, so "under the candidate target" holds a fortiori.

**Consequence:** a reader may take the 77–83 ms as the whole participant-facing delay. M3 could then budget the remaining 17–23 ms without accounting for:

- the VAD and endpoint latency;
- the study prompt's own leading silence (only line 68-71 says this, not the Results).

**Fix:** reword the headline as "the audio-path part of the extra silence (output plus capture), under the two assumptions above". State that it is an upper bound on goal §7's playback-onset delay, and that detector latency and the prompt's lead are still to be added. Apply the same wording in `DEVELOPMENT_STATUS.md:118` and `:211`.

**Verification:** read the edited text.

### M1-ipad-006-R17-F02 — Minor — the 5.3 ms is attributed to main-thread timer lateness without evidence

**Where:** `validation/ipad_bench.md:207` and `:226-228`; the JSON `call_delay_ms` values.

**Evidence:**

- In the at-deadline run, the call offset is exactly 5.333 ms in 19 of 20 trials, and 0 in trial 0. That is exactly 256 frames, two render quanta.
- The scheduled run shows the same pattern. The earliest quantum boundary at or after `deadline − 0.1 s` is −98.67 ms, observed only in trial 0. The other 19 trials observed −93.33 ms, also exactly two quanta later.
- A main-thread timer would jitter. An identical two-quantum offset in both modes fits better with `currentTime` advancing in 256-frame steps on the iPad (`waitUntil` polls `currentTime`, `bench.js:114-121`).

**Consequence:** the cause recorded for M3's design is not established. The conclusion "schedule ahead" still holds, and is if anything stronger.

**Fix:** say "+5.3 ms (exactly 256 frames, in 19 of 20 trials; consistent with `currentTime` granularity and/or timer lateness, not separated)".

### M1-ipad-006-R17-F03 — Minor — the interruption interpretation lists an implausible cause and generalises from one run

**Where:** `validation/ipad_bench.md:248` and `:251-258`; `20261201T062525Z-ipad_capture.json` `events`.

**Evidence:** the events tell a specific story.

- `context_interrupted` came 6.98 s and 17.28 s after the run started. The run started with a tap.
- `visibility_hidden` followed by 0.17 s and 0.37 s.
- The page became visible again by itself, 5.20 s and 4.90 s later.
- The context resumed after 5.37 s and 5.27 s.

Auto-lock is listed as a candidate cause, but:

- it does not fire about 7 s after a tap;
- it does not unlock the screen 5 s later;
- as far as I know, iPadOS's shortest Auto-Lock setting is minutes, though I did not verify that here.

The pattern, about 5 s twice, also matches step 6's "lock the screen for about 5 s". Two more points:

- The Auto-Lock setting during this first capture is not recorded. Capture runs hold no wake lock (`bench.js:233-262`).
- "On iPadOS an interruption pauses the audio clock rather than leaving a gap" generalises two same-pattern events of unknown cause to all interruptions: a phone call, Siri, a route change or a track mute might behave differently.

**Consequence:** the M3 fault rules and the `goal.md` §5 mitigation could be designed around one interruption type, presented as general.

**Fix:**

- Drop auto-lock as a candidate, or state why it is still plausible.
- Record the Auto-Lock setting for the run as "unknown".
- Narrow the claim to "in this run, both interruptions paused the audio clock; the lag is fully accounted for by the two interrupted intervals (10.645 s of 10.657 s)".
- Make "other interruption types" an open item.

### M1-ipad-006-R17-F04 — Minor — `DEVELOPMENT_STATUS.md` drops a qualifier on stability

**Where:** `DEVELOPMENT_STATUS.md:121-122`: "the figure was identical to within 0.2 ms".

**Evidence:** the at-deadline run's raw round trips span 87.25–92.71 ms, a 5.46 ms spread. They agree within 0.2 ms only after removing each trial's start offset, which `ipad_bench.md:222-223` correctly qualifies.

**Consequence:** the status file overstates repeatability for the timer mode.

**Fix:** copy the qualifier from `ipad_bench.md`.

### M1-ipad-006-R17-F05 — Minor — "the split does not matter" for participant-facing timing misses recall time zero

**Where:** `validation/ipad_bench.md:240-242`.

**Requirement:**

- `goal.md:131`: recall time zero is the instruction's audible end.
- `goal.md:166`: the scored interval starts there.
- `decisions.md:494-497`: that needs the measured output delay alone.
- The M1 row in `goal.md` asks for "the reported versus measured output delay".

**Evidence:** the record names only M4 (the avatar's mouth timing) as needing the output/capture split.

**Consequence:** the dependency of M3/M5 on the output delay alone (recall time zero, the 3-minute cap and the scored interval) is not carried forward. The M1 deliverable "measured output delay" could be read as met by the round trip.

**Fix:** list recall time zero (M3/M5) alongside M4. State that output delay alone is still unmeasured on the iPad.

### M1-ipad-006-R17-F06 — Minor — the server that produced the results cannot be identified, and the packet misstates the base

**Where:**

- `tools/bench_server.py:75-83`: `bench_digests` covers only the served page files, not the server.
- `validation/ipad_bench.md:186-187` and `:276`.
- `packet.md:9`: "Base commit `dfd4b5c`. Everything since then is uncommitted."

**Evidence:**

- HEAD is `e446b0c` ("ipad functionality test", 2026-12-01 15:19:43 +0900, that is 06:19:43Z), committed about 4.5 minutes before the first saved run at 06:24:20Z.
- In that commit, `onset.js` and `bench.js` equal the round-3 digests in CRLF form.
- Its `bench_server.py` (CRLF form `8f50ff0e…`) is neither the round-3 server (`68d69c83…`) nor the current one. It already has the handshake logging, but it still uses `secrets.token_urlsafe(16)` and defaults to 8443.
- The server that actually served the saved runs, with the token change, is preserved nowhere. No JSON records its digest.
- The server only adds a `server` block (`:171-175`), so "none touches the analysis" is plausible by reading, but the evidence cannot show it.

**Consequence:**

- Evidence identity for the runs rests on the author's statement.
- A future reviewer told that everything after `dfd4b5c` is uncommitted will diff against the wrong base.

**Fix:**

- Add `tools/bench_server.py` to the digests stored with each result.
- In the record, state that the run-time server was HEAD `e446b0c` plus the token change, and was not preserved.
- Correct the packet and `reviews/INDEX.md` base to `e446b0c`, noting that its CRLF-normalised page files equal round 3.

### M1-ipad-006-R17-F07 — Minor — the `--serve-ca` handler has no timeout, so idle connections hold threads

**Where:** `tools/bench_server.py:252-271`. `CAHandler` sets no `timeout`, unlike `BenchHandler` (`:231`).

**Evidence:** in my loopback probe, 10 idle TCP sockets raised the thread count from 2 to 12 and held it there after 15 s.

**Consequence:** any device on the room network can tie up threads and sockets for as long as the CA page runs. The impact is bounded: the mode is short-lived, attended and serves public data. But the packet asked about exactly this case.

**Fix:** set `timeout = READ_TIMEOUT_S` on `CAHandler`.

**Verification:** add a loopback test in which an idle socket is closed within the timeout.

### M1-ipad-006-R17-F08 — Minor — three new behaviours have no guard

**Where:** `tests/test_bench_server.py:304-330`.

**Evidence:** I ran three extra reverts in scratch, and the Python suite still passed (`OK`) for each:

1. `main()` going back to `token = secrets.token_urlsafe(16)` (`bench_server.py:430`). The token test checks only `make_token()`, so the hand-typing fix itself is not pinned.
2. The CA handler serving the bench page for unknown paths (`:256-264`). The CLI test stubs `make_ca_server`, and nothing exercises its routes, so "serves only the certificate page" is untested.
3. Closing the TLS socket only on the success path (`:207-218`). The `finally` on the exception path is unpinned.

**Consequence:** each of these regressions would pass CI.

**Fix:**

- Assert that `main()`'s printed URL token matches `^[TOKEN_ALPHABET]{12}$`.
- Add a loopback test of `make_ca_server` that gets 404 for `/bench/`.
- Optionally, add a handler that raises and an assertion that no SSLSocket ResourceWarning follows.

## Open research decisions and evidence gaps

These are not code defects.

- **Single session and conditions.** There is one session, one volume, one placement, and one 30 s clean capture. A session-length capture, a second volume and the VAD cost are still pending (packet "Still deferred"). This affects the M1 completion and M6 timing gates.
- **Voice processing.** Whether `noiseSuppression` and `autoGainControl` were applied is unknown. This affects the M1 "voice-processing settings actually applied" item.
- **Output delay alone** is unmeasured on the iPad (see F05).
- **The 100 ms tolerance** is a candidate, not research-approved (`goal.md` §14 gate).
- **New F01 code on the device.** The healthy-run behaviour of the new rule was inferred from logs made with the old code, which logged all `context_*` events. It has not been re-run on the iPad.

## Verdict

**PASS_FOR_SCOPE.**

**What passes:**

- R16-F01 … F04 are fixed.
- The server changes behave as claimed on loopback.
- 249/65 tests pass, and 53/53 reverts were reproduced.
- Every figure in "Results" recomputes exactly from the four JSON files.
- The page-file identity matches the `M1-ipad-005` round-3 snapshot.

**What remains:** eight Minors (F01–F08) should be fixed or deferred with an owner. F01–F05 are wording and interpretation in the record and status. F06 is evidence identity. F07–F08 are server robustness and test guards.

**What this verdict does not cover:**

- acoustic validity beyond these four runs;
- Safari's behaviour under the new F01 rule on the device;
- any research-owned tolerance;
- participant use;
- later edits to the snapshot.
