# Review packet — M1-ipad-008, round 1

## Identity

- **Checkpoint:** `M1-ipad-008`, round 1.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer ID:** `R21`.
- **Report:** `reviews/M1-ipad-008/goldfish-review-R21-round-1.md`.
- **Base commit:** `e446b0c`, the developer's commit "ipad functionality
  test". Everything after it is uncommitted.
- **Digests:** the authority for this review. They are of working-tree files.

## Background

`M1-ipad-007` passed R20 with 3 Minors, carried here. See
`reviews/M1-ipad-007/resolution.md` and
`reviews/M1-ipad-007/goldfish-fix-verification-R20-round-3.md`.

On 2026-12-02 (JST) the developer ran two series on the iPad with the
M1-ipad-007 bench, 8 result files in all:

- a volume series: 5 runs, the first excluded because the volume was
  changed mid-run;
- an order check: 3 runs.

## Scope

1. **R20-F01** (`src/bench/onset.js`). The onset choice is now a pure
   exported function, `chooseOnset`. The late rule (`LEADING_EDGE_LATE_MS`)
   applies only when the click's peak is less than `LATE_RULE_MAX_MARGIN_DB`
   (6 dB) over the threshold. Above that, the leading edge stands, and
   `matched_early_ms` is recorded. `matchedOnset` also reports the uncapped
   in-band ratio (`bandRatio`, saved per trial as `band_ratio`).
2. **Saved results.** `tools/bench_recheck.mjs` (new) applies `chooseOnset`
   to every saved click run, from saved per-trial fields.
3. **R20-F02.**
   - `tools/bench_sim.mjs` now prints a coherence range per row, a fixed
     5.25 ms × 0.85 reflection row, a reflection delay sweep, and a
     40-seed coherence table.
   - The record and the `MIN_COHERENCE` comment quote that table.
   - The record's wording is corrected, and `DEVELOPMENT_STATUS.md`'s
     Auto-Lock is labelled as reported.
4. **R20-F03** (`tests/test_bench_onset.mjs`). New tests pin:
   - the onset rule's limits, through `chooseOnset`;
   - the loud-click reflection case;
   - the coherence boundary, at fixed seeds;
   - a clean click's in-band ratio and the coherence cap;
   - the band filter's gain;
   - the slow-rise run passing with all 4 trials kept.
5. **Record** (`validation/ipad_bench.md`):
   - the volume series;
   - the order check and its reading of the 128-frame step;
   - the re-timing;
   - the voice-processing settings Safari reported.

## Readiness questions

1. **R20-F01.** Does the margin gate remove the early-onset path for loud
   clicks without creating another?
   - Is 6 dB right, given R20's 1.2–3.0 dB (should fire) and 10.6–11.1 dB
     (reflections)? On the iPad the late crossings were at 0.06–0.63 dB and
     full volume at about 13–14 dB.
   - `peak_margin_db` is the search window's peak over the threshold, so a
     loud reflection or a knock in the window raises it. Can that make a
     genuinely late crossing on a weak click take the leading edge, and
     does that matter? That error would be late.
   - Is the remaining limit, that a weak click timed by the matched filter
     alone can be early, stated honestly and bounded?
2. **Re-timing.** Is `bench_recheck.mjs` a faithful re-application, and
   does the record's reading of it hold for the 23 files? Check its index
   rounding, its skipping of suspects and disagreements, and its figure
   from the deadline.
3. **R20-F02.** Does `node tools/bench_sim.mjs` reproduce the record's
   tables? It takes about 3 minutes. Is each prose claim supported by
   them?
4. **R20-F03.** Do the new tests fail under each revert R20 listed, and do
   they over-fit? Some pin exact seeds or values, such as coherence
   0.90–0.93 at seed 14 and band ratio above 1.
5. **The iPad write-ups.** Is every claim in "Results — volume series",
   "Order check", "Saved results re-timed" and "Voice processing"
   supported by the JSON files? In particular:
   - the 128-frame step, and its reading as not caused by volume;
   - the matched filter's 1.0–1.25 ms late bias;
   - keeping reported conditions apart from data: Guided Access, the
     excluded run, and the "12/12" label.

   The 8 files are `validation/ipad_runs/20261201T16*.json` (UTC names).
6. **Regression only.** Does everything R14–R20 passed still hold?

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `bdfb3ce0a9b9e38e38f836ae1cf614c35c09e29d2acf07391193ac7e16b7898c` |
| `tools/ipad_bench/bench.js` | `ed21e96e28ed03c559b69e71cf98970c8c597fcc0c79b2e83c88fc2f3a18d55f` |
| `tools/ipad_bench/index.html` | `428359e87f9ee1f5127b50cff65b02fbe4c659400a514e64ddb2d2a6e69cee93` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `tools/bench_server.py` | `936747905b1fce92a67203f05ee6df905dd33bbcf5dc4d61181fa980ef9031c1` |
| `tools/bench_sim.mjs` | `7eda28b920557cbee56402564291c0938e86b3498b583bd18c1c7e7e8c7d4a71` |
| `tools/bench_recheck.mjs` | `0bba0ff7431576f526998e07e12ca7466e620b741e7ba5e1cb4f68d20fabbe29` |
| `tests/test_bench_onset.mjs` | `29f398ace0ef39c46c89abc81079835205712ac0e7d2eba7ea03ba748ae11b9b` |
| `tests/test_bench_server.py` | `ea412a1126f96a082b3b20f3a821df52ebb26e6a7eb1a9029b1c3d894024cb02` |
| `validation/ipad_bench.md` | `11206cb406d477ba15614dd4d3a3e677034e9e8a3dbd69f3f59745f604a2c3c1` |
| `DEVELOPMENT_STATUS.md` | `d01bdb3b902be2d0ea766e56f0675e9b737b7b7aa0126963c4eeb319c7fe8ed4` |
| `README.md` | `c181f317d5f9be922ab3d5a1593f0d2d2484731866eb867e8a3bf21f740dda50` |

- **Unchanged since `M1-ipad-007`:** the page, the worklet and the server.
- **The 8 runs from 2026-12-02:** served by the M1-ipad-007 `onset.js`
  (`60fdf7a844de…`), as each file's `server` block shows.
- **`validation/ipad_runs/`:** 23 files. The 15 earlier ones are unchanged.

## Evidence

Checks were run from `09_nemotron` on 2026-12-02. No device was opened by
these checks. The iPad runs were made by the developer.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 255 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 88 pass |
| `node tools/bench_sim.mjs` | PASS | output is in the record |
| `node tools/bench_recheck.mjs` | PASS | output is in the record |
| `reverts_bench.py` (path in `reviews/M1-ipad-005/packet.md`) | PASS | 75 of 75 fail. 3 were retargeted at the refactored onset choice: "007 threshold detector primary again", "R18-F03 leading edge not preferred", "R19-F02 late crossing still taken" |
| M1-ipad-008 reverts | PASS | 21 of 21 fail |
| R20's `earlysweep.mjs`, against the project `onset.js` | PASS | no early onset at gain 0.5–0.85 |

**The 21 reverts.** Script:
`C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\m008\reverts_008.py`.

- **R20-F03's list, adapted:**
  - the late window at 3.0, 1.5 and 0 ms;
  - coherence 0.5 and 0.95;
  - band Q 0.5 and 20;
  - the band at 1 kHz;
  - no lead-in;
  - no coherence cap;
  - late time not recorded;
  - late crossings set aside.
- **New:**
  - the gate removed, at 0 dB, at 12 dB, and made inclusive;
  - `matched_early_ms`, `threshold_late_ms` or disagreement not copied to
    the row;
  - the agreement edge made exclusive;
  - the band ratio capped.

R20's `earlysweep.mjs` is at `scratchpad\r20\sims\` in the same scratchpad.
Run it with `ONSET` set to the project `onset.js` as a `file:///` URL.

The page logic was not changed in this checkpoint.

## Reviewer permissions

- Inspect only, in a scratch copy, on loopback only.
- Do not open any audio device, and do not use the web.
- Write nothing inside `09_nemotron` except your report.
- Do not start the server on a network address.
