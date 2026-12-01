# Fix-verification packet — M1-ipad-008 round 3 (R22 findings)

## Identity

- **Checkpoint:** `M1-ipad-008`, round 3, fix verification. This is **the
  last** iteration that `EGM_WORKFLOW.md` §8 allows. Anything found now is
  carried forward with an owner, not fixed in another round.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R23`. Write the report to
  `reviews/M1-ipad-008/goldfish-fix-verification-R23-round-3.md`.
- **Under recheck:** [R22](goldfish-fix-verification-R22-round-2.md)
  findings `M1-ipad-008-R22-F01` … `F04`.
- **Dispositions:** [resolution.md](resolution.md), section "Round 2".
- **Base commit:** `e446b0c`.
- **Earlier packets:** [packet.md](packet.md),
  [packet-round-2.md](packet-round-2.md).

## Readiness questions

1. **R22-F01.** Does the new `bench_sim.mjs` table, "Early onsets in passing
   runs", reproduce, and match the record's closing table and the status?
   Is each figure's bound now attributed correctly?
   - near the threshold: `AGREE_MS`;
   - the matched filter alone: no rule.
2. **R22-F02.** Are the four statements fixed against the JSON files?
3. **R22-F03.** Does the fixture now fail when "saved" is recomputed from
   the tool's own trials, or dropped? Is the fixture's `round_trip_ms`
   faithful to `analyseTrials`?
4. **R22-F04.** Does the CLI run through a junction or symlink and still
   not run when imported? Is the `try`/`catch` around `realpathSync` safe?
5. **Regression only.** Does everything R14–R22 passed still hold?
   - `onset.js` is unchanged since round 2.
   - `bench_sim.mjs` only gained a table.
   - `bench_recheck.mjs` changed only in its guard.

## Snapshot

The SHA-256 digests below are of the working-tree files.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `4be0ae9f26d7141cb2efd30c52f33ffcc7b4e04429ac0dcf089f638069216ad9` |
| `tools/ipad_bench/bench.js` | `ed21e96e28ed03c559b69e71cf98970c8c597fcc0c79b2e83c88fc2f3a18d55f` |
| `tools/ipad_bench/index.html` | `428359e87f9ee1f5127b50cff65b02fbe4c659400a514e64ddb2d2a6e69cee93` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `tools/bench_server.py` | `936747905b1fce92a67203f05ee6df905dd33bbcf5dc4d61181fa980ef9031c1` |
| `tools/bench_sim.mjs` | `bd42217c71cbad6eaf0aa0558eac21e6a51f28d0f4c05db38315bb0cdb6aae70` |
| `tools/bench_recheck.mjs` | `1d022147f1400b8a35af8b16955fe339bfefe66e8adefb90987645057160b588` |
| `tests/test_bench_onset.mjs` | `6b94d708f6740f8f97a7ff4e8a86c8fd5f489a14cf8bc97a97b6a3923df45a2c` |
| `tests/test_bench_server.py` | `ea412a1126f96a082b3b20f3a821df52ebb26e6a7eb1a9029b1c3d894024cb02` |
| `validation/ipad_bench.md` | `d60de379b1d2288ba4cc23b8cff8b8f0f0c04d3b5a4150f0ef8a538a59da990c` |
| `DEVELOPMENT_STATUS.md` | `3ae0ddab48be59de7f4c30e73d9a6738f0350bce650932ef7bf9bd61b1c5951c` |
| `README.md` | `b627c6c1b345ddfba60e35c1c11c27371dae9bc11d264e3e05bbec0eac41d40c` |

The 23 run files are unchanged.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 255 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 89 pass |
| `node tools/bench_sim.mjs` | PASS | about 6 minutes; output is in the record. Only the new table differs from round 2 |
| `node tools/bench_recheck.mjs` | PASS | identical to round 2 |
| R22-F03's two variants (saved over the tool's own trials; saved absent) | PASS | both fail the suite |
| `bench_recheck.mjs` run through a directory junction | PASS | prints its 22 lines |

## Reviewer permissions

These are unchanged from `packet.md`.
