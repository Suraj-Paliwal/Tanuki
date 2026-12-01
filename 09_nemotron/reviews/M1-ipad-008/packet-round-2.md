# Fix-verification packet — M1-ipad-008 round 2 (R21 findings)

## Identity

- **Checkpoint:** `M1-ipad-008`, round 2, fix verification.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R22`. Write the report to
  `reviews/M1-ipad-008/goldfish-fix-verification-R22-round-2.md`.
- **Under recheck:** [R21](goldfish-review-R21-round-1.md) findings
  `M1-ipad-008-R21-F01` … `F03`.
- **Dispositions:** [resolution.md](resolution.md), including the user's
  decision on R21-F01.
- **Base commit:** `e446b0c`.
- **Earlier packet:** [packet.md](packet.md).

## Readiness questions

1. **R21-F01.** The user chose to state the residual and not to change the
   detector (`resolution.md`, "User decision"). Is it now stated accurately
   and with the right size, wherever the record, the comment and the status
   speak about early onsets? Check in particular:
   - the onset-rule bullets;
   - "Reflections, loud click" and "Reflections, near-threshold click";
   - the weak-click table;
   - the closing paragraph of "What the simulation shows";
   - the `LATE_RULE_MAX_MARGIN_DB` comment.

   Does the new −39.0 dBFS sweep row, with its "early PASS runs" column,
   reproduce your R21 finding?
2. **R21-F02.** Is each of the 6 items fixed against the JSON files? Are
   there any new inexact statements?
3. **R21-F03.** Does `bench_recheck.mjs` now:
   - flag every case it cannot reproduce;
   - take the saved figure from the file's own check;
   - fail its fixture test under the 6 reverts listed in `resolution.md`?

   Is the CLI guard (`import.meta.url` against `process.argv[1]`) sound on
   Windows paths?
4. **Regression only.** Does everything R14–R21 passed still hold? Besides
   the fixes, `onset.js` changed only in a comment.

## Snapshot

The SHA-256 digests below are of the working-tree files.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `4be0ae9f26d7141cb2efd30c52f33ffcc7b4e04429ac0dcf089f638069216ad9` |
| `tools/ipad_bench/bench.js` | `ed21e96e28ed03c559b69e71cf98970c8c597fcc0c79b2e83c88fc2f3a18d55f` |
| `tools/ipad_bench/index.html` | `428359e87f9ee1f5127b50cff65b02fbe4c659400a514e64ddb2d2a6e69cee93` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `tools/bench_server.py` | `936747905b1fce92a67203f05ee6df905dd33bbcf5dc4d61181fa980ef9031c1` |
| `tools/bench_sim.mjs` | `7847f5e204da7577d1a64161914f2da1ec0a9606750f2da430b3ef14904fcd59` |
| `tools/bench_recheck.mjs` | `0a1c9398195b1ff38e8c575011802dee105e61e3f21b8f18a553d987ff71b05e` |
| `tests/test_bench_onset.mjs` | `fd5ed678901286e93c778a56f4b65dbac54945988942dab8bf057df739ff6121` |
| `tests/test_bench_server.py` | `ea412a1126f96a082b3b20f3a821df52ebb26e6a7eb1a9029b1c3d894024cb02` |
| `validation/ipad_bench.md` | `4b238a65781dec0c23779b5623f7e38e31f471ad2d4a1042f585ebc996910244` |
| `DEVELOPMENT_STATUS.md` | `a5524db93804839c1eb1202530ccdb67835de0471523d09930ed9cd2490cd4b7` |
| `README.md` | `b627c6c1b345ddfba60e35c1c11c27371dae9bc11d264e3e05bbec0eac41d40c` |

The 23 run files are unchanged. Line endings: `core.autocrlf` is true, so
most working-tree files are CRLF. `DEVELOPMENT_STATUS.md` and `README.md`
are LF, which matches how Git stores them.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 255 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 89 pass |
| `node tools/bench_sim.mjs` | PASS | output is in the record; only the sweep table changed since round 1 |
| `node tools/bench_recheck.mjs` | PASS | output is in the record |
| `bench_recheck` reverts (6) | PASS | 6 of 6 fail |
| `reverts_bench.py` (75) and `m008\reverts_008.py` (21) | not rerun | Since they last ran, `onset.js` changed only in a comment, and the test file only gained a test. |

## Reviewer permissions

These are unchanged from `packet.md`.
