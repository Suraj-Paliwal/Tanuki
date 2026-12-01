# Review packet — M1-ipad-006, round 1

## Identity

- **Checkpoint:** `M1-ipad-006`, round 1.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer:** `R17`. Write the report to
  `reviews/M1-ipad-006/goldfish-review-R17-round-1.md`.
- **Base commit:** `dfd4b5c`. Everything since then is uncommitted.
- **Digests:** the snapshot table below is the authority. The digests are of
  working-tree files.

## Background

`M1-ipad-005` built the iPad audio bench and passed after three reviews
(R14, R15, R16), with four Minors carried forward: R16-F01 … F04. See
`reviews/M1-ipad-005/resolution.md`, round 3.

The developer then ran the bench on the iPad on 2026-12-01. Three changes
were made to `tools/bench_server.py` while doing so:

- **Port 8080.** Port 8443 never reached the PC on that network.
- **Handshake logging.** A silent TLS drop had hidden that problem.
- **Token without look-alike characters.** A hand-typed token lost the first
  set of runs.

The results are recorded in `validation/ipad_bench.md` under "Results". The
four result JSON files are in `validation/ipad_runs/`.

## Scope

1. **R16-F01:** any AudioContext state change during a run is a problem
   (`isStoppingEvent`), and the page names the event from its own context.
2. **R16-F02:** a test pins the TLS handshake timeout and its log line.
3. **R16-F03:** the server closes the wrapped TLS socket itself.
4. **R16-F04:** `ipad_bench.md` separates the capture's own `continuous`
   from the run verdict's event condition, and no longer calls the clock-lag
   check "informational".
5. **The server changes, made permanent and tested:**
   - port 8080 by default;
   - `--serve-ca` is a separate mode that serves only the certificate page;
     `--ca-port` is gone;
   - `make_token()` with `TOKEN_ALPHABET`;
   - handshake-failure logging.
6. **The results record:** `validation/ipad_bench.md` "Results" and
   "Deviations", and `DEVELOPMENT_STATUS.md`.

## Readiness questions

1. Is each of R16-F01 … F04 fixed? Does each guard fail on revert?
2. Could the F01 rule fail a healthy run? Check it against the three clean
   iPad runs. Their `events` arrays are in the JSON; they held only
   `wake_lock_held`. Is there any other AudioContext state change Safari
   could fire in a healthy run?
3. **Server.** Look for these problems:
   - the `--serve-ca` mode serving anything but the certificate page;
   - an error path that leaks a socket or a thread;
   - a token that is weak or ambiguous;
   - the handshake log printing anything sensitive.
4. **Results record.** This is the main question. Recompute every figure in
   `validation/ipad_bench.md` "Results" from the four JSON files: medians,
   p95s, net-of-lead values, call offsets, clock lags, frames and events. Do
   the claims follow from the evidence, without overstatement? In
   particular:
   - the "extra silence beyond the threshold" interpretation;
   - "under the candidate target";
   - the stability claim and what it does not show;
   - the interruption finding;
   - the stated unknowns, such as noise suppression and AGC not being
     reported, and the cause of the interruptions.
5. **Evidence identity.** Each JSON records the SHA-256 of the bench files it
   was served. Do those digests match the `M1-ipad-005` round-3 snapshot
   (`reviews/M1-ipad-005/packet-round-3.md`)? Is the record right that only
   the server differed?

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `a570f0f3b0a6069e521f30b809a2795fa0f28bb8d456e9a06002d1038001f41b` |
| `tools/ipad_bench/bench.js` | `85ca316ffc6268d36f225138477b21ad4424a61aa1976ad2427357a81c8d265e` |
| `tools/bench_server.py` | `04d81f9ebc44a5891f1d883c331c6497b455c385b70a63f42d2feace4267c5a9` |
| `tests/test_bench_onset.mjs` | `f74800d7b8f4b5b26d8b517d9ebc9a07cdf635c588c34942a82dbc5aead6d165` |
| `tests/test_bench_server.py` | `8c33002277e8df6910a8c9d3034bccf6c717a76792f42c3a3d432025cc63550d` |
| `validation/ipad_bench.md` | `715f7a1c5d0f6df287a7a6e61b2e6d446066f6bd0462e6299095785458c9c672` |
| `DEVELOPMENT_STATUS.md` | `bfc65d6254097ddae422c52cd1970ffb04f88b659de84fc6eaf5761c2547a0d8` |
| `README.md` | `e2bf89b3a977952fe9fd51a8d350a3b1a4ead687be0d34684d9c18309dc071ec` |
| `tools/ipad_bench/index.html` | `67a0a337f3b68342e6da5ef2950a3af383a7ed448fad178ff6bd7a115f1b2709` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `validation/ipad_runs/20261201T062420Z-ipad_clicks_scheduled.json` | `530c3b110f0529f92eab2ca4af6f7e82b771b448b6be064b9c92829f274500bd` |
| `validation/ipad_runs/20261201T062445Z-ipad_clicks_at_deadline.json` | `1ca26958970d59792067fe120b2581da1477181d1163c113a24403865a0f3902` |
| `validation/ipad_runs/20261201T062525Z-ipad_capture.json` | `0c2bb2abaad1f5f2a83d257b113a4ee6466a10015ff6fdfeb391f4856d53f0f2` |
| `validation/ipad_runs/20261201T065113Z-ipad_capture.json` | `3e081fb159f9ffccc98fc93b1f0fc8bf7fa26bb2e2b3ae1ac44668b66a9e5f3a` |

## Evidence

Run from `09_nemotron` on 2026-12-01. No device was opened.

| Check | Status | Result |
|---|---|---|
| Python unittest discover | PASS | 249 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 65 pass |
| `node --check tools/ipad_bench/bench.js` | PASS | parses |
| Revert script (`reverts_bench.py`, path in `reviews/M1-ipad-005/packet.md`) | PASS | 53 of 53 fail: 45 earlier, of which one was updated for the new `isStoppingEvent`, and 8 new |
| iPad runs | Recorded | 4 JSON files; the developer was present for all of them |

The new reverts:

- R16-F01: only named states count.
- R16-F02: no handshake timeout, and the handshake failure not logged.
- R16-F03: the TLS socket left to the garbage collector.
- Token with look-alike characters, and a 6-character token.
- Default port back to 8443.
- `--serve-ca` also serving the bench.

Not reachable from Node: the page's use of its own context in
`onstatechange`. Check it by reading.

## Reviewer permissions

- Inspect only. Use your own scratch copy, and loopback only.
- Open no audio device.
- Do not use the web.
- Write nothing inside `09_nemotron` except your report.
- Do not start the server on a network address.

## Still deferred

- R13-F01 and R13-F02, which go to M3.
- A session-length capture, a second volume, and the VAD cost measurement,
  which need the developer.
- Every research-owned decision in `goal.md` §14.
