# Fix-verification packet — M1-ipad-005 round 3 (R15 findings)

## Identity

- **Checkpoint:** `M1-ipad-005`, round 3, fix verification. This is **the
  last** iteration that `EGM_WORKFLOW.md` §8 allows. Anything found now is
  carried forward with an owner, not fixed in another round.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer ID:** `R16`.
- **Report path:**
  `reviews/M1-ipad-005/goldfish-fix-verification-R16-round-3.md`.
- **Under recheck:** [R15](goldfish-fix-verification-R15-round-2.md)
  findings `M1-ipad-005-R15-F01` … `F03`, plus the two carry-forward notes
  R15 recorded.
- **Dispositions, guards and reverts:** [resolution.md](resolution.md),
  section "Round 2".
- **Background:** [packet.md](packet.md) and
  [packet-round-2.md](packet-round-2.md).

## Readiness questions

1. Are R15-F01 … F03 fixed by the stated mechanisms, and does each guard fail
   on revert?
2. Do the new rules add a false FAIL in a healthy run, or a path to a false
   PASS? Check in particular:
   - Taking the larger of `performance.now()` and `Date.now()`. Could a
     healthy run fail because of it, for example through an NTP adjustment
     during a 30 s run? That would be a FAIL, the safe direction, but a
     nuisance.
   - The stopping-event list. Does an event Safari fires in a healthy run
     appear in it?
   - The TLS server change. Does the read timeout still apply after the
     handshake? Can a failed handshake leak a thread or a socket?
3. Page logic that Node cannot reach: is `eventProblems` applied to both run
   types, and to the right slice of events?
4. Regression check only: everything R14 and R15 passed.

## Snapshot

The base commit is `dfd4b5c`. The SHA-256 digests are of the working-tree
files.

| Path | Change | SHA-256 |
|---|---|---|
| `src/bench/onset.js` | F01: second wall clock, `eventProblems` | `7f30a0b0c4245bd927ea40c6894bd72ed659ac1ca1bc306140a2a8db48f3bfd6` |
| `tools/ipad_bench/bench.js` | F01: records `Date.now()`, applies `eventProblems` | `d55282889585a31ac1b0e9feaa587cf80555498862a681802123fe31a1e36ad6` |
| `tools/bench_server.py` | F02: per-request TLS handshake | `68d69c83b96a04546afae6172c09280e18c99a9ca12fa9ab7fc68c0e2aa1cd2d` |
| `tests/test_bench_onset.mjs` | 5 new tests | `9f062ae4b973894a3594cb913b6fe4134b35c84f4e9b321200880855d5f9151d` |
| `tests/test_bench_server.py` | 1 new test | `418c0007f5d3c6cdc32377ea67aebe6e966adbd904f91e6f44dbcb023ff6d7e3` |
| `validation/ipad_bench.md` | F01 wording; the M2 and M3 carry-forwards | `f4a38233f94cd9780b460394aceaf52686ad2c5b38aef9492d256deaa4adcc3d` |
| `DEVELOPMENT_STATUS.md` | counts, checkpoint | `f0a2237cea9ba11212552eca7eec125d1a8d0fced62ad0558bbd864b2570ffeb` |
| `README.md` | counts | `30f740fb584b465e240e84f4b40479b5b840658718d80e4ef9d98a62103ca1d5` |
| `tools/ipad_bench/index.html` | unchanged | `67a0a337f3b68342e6da5ef2950a3af383a7ed448fad178ff6bd7a115f1b2709` |
| `tools/ipad_bench/capture-processor.js` | unchanged | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |

## Evidence

Run from `09_nemotron` on 2026-12-01. No audio device was opened.

| Check | Status | Result |
|---|---|---|
| Python unittest discover | PASS | 245 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 64 pass |
| `node --check tools/ipad_bench/bench.js` | PASS | parses |
| Revert script (path in `packet.md`) | PASS | 45 of 45 fail |
| On the iPad | **NOT_RUN** | — |

## Reviewer permissions

These are unchanged from `packet.md`:

- inspect only;
- work in your own scratch copy;
- use loopback only;
- open no audio device;
- do not use the web;
- write nothing inside `09_nemotron` except your report.
