# Fix-verification packet — M1-ipad-005 round 2 (R14 findings)

## Identity

- **Checkpoint:** `M1-ipad-005`, round 2, fix verification.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer ID:** `R15`.
- **Report path:** `reviews/M1-ipad-005/goldfish-fix-verification-R15-round-2.md`.
- **Findings under recheck:** [R14](goldfish-review-R14-round-1.md) findings
  `M1-ipad-005-R14-F01` … `F07`.
- **Dispositions, mechanisms, guards and reverts:** [resolution.md](resolution.md).
- **Scope and background:** as in [packet.md](packet.md).

## Readiness questions

1. Is each of R14-F01 … F07 fixed by the stated mechanism? Does each listed
   guard fail when its fix is reverted?
2. Do the fixes add a false FAIL, or a new path to a false PASS? Check in
   particular:
   - the coverage tolerances: 0.1 s at each edge, and 0.25 s of clock lag;
   - the 150 ms settle in `endRun`;
   - whether a normal, healthy run would trip a coverage check. One case:
     the worklet's first message arrives after `t0`, because of
     `addModule`, the first quantum, or message latency.
3. Page logic that Node cannot reach. Check it by reading:
   - F04: Stop during a run;
   - F07: `start_arg` and `startAt`;
   - `markMissing` use in the page;
   - the capture verdict's extra conditions.

   Look for any path where `busy` sticks, a run reads a buffer that has been
   replaced, or the verdict ignores a fault.
4. Is the F03 decision sound and plainly stated? The iPad judges the target
   net of the click's lead; `check_audio.py` judges gross.
5. Regression only: everything R14 passed. That covers the microphone opening
   only on a tap, no audio posted, the allowlist, the token, Host and Origin
   checks, and the certificate properties.

## Snapshot

The base commit is `dfd4b5c`. The SHA-256 digests are of the working-tree files.

| Path | Changed this round | SHA-256 |
|---|---|---|
| `src/bench/onset.js` | F01, F02, F03 | `76cc98e681f3e4b2bc48ad6d329f8e03e3ab532123d7a9ac0ac0151cf7b29a43` |
| `tools/ipad_bench/bench.js` | F01, F04, F07 | `25cd956b9e7c462354f079ad4727a2c24a77ec8a19a10b0b4bdadd84e1fd2313` |
| `tools/bench_server.py` | F05, F06 | `8c802a957f9b5ae486afe68e053788639ad144c510eba156bdb3d6c1818d1fad` |
| `tests/test_bench_onset.mjs` | +8 tests; helper supplies coverage and basis | `077589f281260c9697a73c3e953a1d610ca3c6f353182ee77535f6019008253a` |
| `tests/test_bench_server.py` | +5 tests | `edf20fce08f272293adc4a9ff124f745a88dc4c8fc59ddb1be280c0ad594a418` |
| `validation/ipad_bench.md` | F01, F02, F03, F06, F04 wording | `b5f174b4cff0f4dd0ac41f181e4c0397d8f0fe5c7bf5a306eaab675a665a595a` |
| `DEVELOPMENT_STATUS.md` | counts, checkpoint | `8aca067a89b2465cd719535808617860a062e1de8c773bd8f9825fce11814a81` |
| `README.md` | counts | `d057af4fa3c0861d7c58e4c57d99e218e24e2cac30eee5cacfcdcb40aeb82cc1` |
| `tools/ipad_bench/index.html` | unchanged | `67a0a337f3b68342e6da5ef2950a3af383a7ed448fad178ff6bd7a115f1b2709` |
| `tools/ipad_bench/capture-processor.js` | unchanged | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `.gitignore` | unchanged | `e4c9910739b3c396ae66c2c315fbc5689cce26125c1b3d63faddcf2537e8c8a9` |

## Evidence

All checks were run from `09_nemotron` on 2026-12-01. No audio device was
opened.

| Check | Status | Result |
|---|---|---|
| Python unittest discover | PASS | 244 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 59 pass |
| `node --check tools/ipad_bench/bench.js` | PASS | parses |
| Revert script (path in `packet.md`) | PASS | 38 of 38 fail |
| On the iPad | **NOT_RUN** | — |

The certificate has been generated in `.bench-cert/`, which is gitignored and
outside the review. The server has not been started on the network.

## Reviewer permissions

Unchanged from `packet.md`:

- inspect, read and run commands only;
- your own scratch directory for copies;
- loopback only;
- no audio device;
- no web;
- write nothing inside `09_nemotron` except your report.
