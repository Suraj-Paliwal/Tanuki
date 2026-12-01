# Fix-verification packet — M1-ipad-007 round 2 (R18 findings)

## Identity

- **Checkpoint:** `M1-ipad-007`, round 2, fix verification.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer:** `R19`.
- **Report path:**
  `reviews/M1-ipad-007/goldfish-fix-verification-R19-round-2.md`.
- **Under recheck:** [R18](goldfish-review-R18-round-1.md) findings
  `M1-ipad-007-R18-F01` … `F09`. The dispositions are in
  [resolution.md](resolution.md).
- **Base commit:** `e446b0c`. Background and scope are as in
  [packet.md](packet.md).

## Readiness questions

1. Is each of R18-F01 … F09 fixed by its stated mechanism? Does each guard
   fail when its fix is reverted?
2. **The detector changes.** Do any of these add a false FAIL in a healthy
   run, or a path to a false PASS?
   - **Shape test.** The coherence threshold is 0.3. Could it reject a real
     click at a level the volume series will produce?
   - **Leading-edge rule.** The onset is taken from the leading edge when the
     two detectors agree within 3 ms. Could a transient that the threshold
     detector catches early, but within 3 ms of the matched filter, become
     the onset?
   - **Set-aside rule.** A trial where the detectors disagree is set aside.

   Check these against the 4 morning and 11 step-2 JSON files where you can.
   Those files record each threshold onset, but no matched-filter data,
   because they predate this checkpoint.
3. **Simulation.**
   - Does `tools/bench_sim.mjs` produce the tables in `validation/ipad_bench.md`?
   - Is each table described honestly, including the 2.1 kHz limit and the
     reflection bias of an onset found by the matched filter alone?
   - Is the noise really at the stated RMS?
4. **The record.** Check the new start-offset table, the digests and the
   wording labelled "reported" against the JSON.
5. **Regression only.** Does everything R14 to R18 passed still hold?

## Snapshot

Digests are SHA-256 of the files in the working tree.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `ea5881044aec34a503e0543a0d60449cad54f98943f37665c6c453fa87532380` |
| `tools/ipad_bench/bench.js` | `c3c25bc539fb25fac0db056cc71de570255c00a1afb8ec87eb35af81f321710e` |
| `tools/ipad_bench/index.html` | `5a4cfc0d0f1a19445707810da1f60402e20eb99b36c0ca7a191ab01b7280b08a` |
| `tools/bench_server.py` | `a9ccf9882b6af4cffb573a4fa496b5f5c69f31d9af9b155e0ee423f271136796` |
| `tools/bench_sim.mjs` | `14429296aafeb40ad1d88fb0b32f1d536a969451c6469e5d53a926fdb88b712f` |
| `tests/test_bench_onset.mjs` | `a52b971f6204f56876bbb55c4ea9a414d6582540fb050135df7a883e0ce0e105` |
| `tests/test_bench_server.py` | `65fe73124002851bc6a870674674ef1b546e166feb5401edb751aca500e764ed` |
| `validation/ipad_bench.md` | `d61275a2ba3375969b445631e9c0c157de4d27eb78102281d4a7aaaddf664711` |
| `DEVELOPMENT_STATUS.md` | `7fe411100225db60b7120185f4069f5e8cf0d04caecef9a847671eface8067ed` |
| `README.md` | `77e5db74c596ec13695f4b5267e780e962c1041f8625d22c037666a768dd5d97` |

`capture-processor.js` and the 15 run files are unchanged. The step-2 run
files are listed with digests in `validation/ipad_bench.md`.

## Evidence

All checks were run from `09_nemotron` on 2026-12-01. No device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 255 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 78 pass |
| `node --check` on `bench.js` and `bench_sim.mjs` | PASS | — |
| `node tools/bench_sim.mjs` | PASS | about 35 s; output is in the record |
| Revert script (`reverts_bench.py`, path in `reviews/M1-ipad-005/packet.md`) | PASS | 70 of 70 fail |
| On the iPad | **NOT_RUN** | — |

The page logic cannot be reached from Node; check it by reading. That covers
the volume box being cleared after a run and the noted volume being shown in
the result.

## Reviewer permissions

These are unchanged from `packet.md`.
