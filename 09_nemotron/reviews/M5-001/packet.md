# Review packet — M5-001 (scoring and results export)

- **Reviewer:** `R45`. Report: `reviews/M5-001/goldfish-review-R45-round-1.md`.
- **Context:**
  - `goal.md` §3 (study contract, analysis), §7 (event precedence and scored interval), §8 (scoring records, exports), §10 (data), §13 ("expected unit/participant calculations match fixtures", "missing is not zero") and §14 (research-owned decisions).
  - Real trial records are in `C:\Users\suraj\tanuki-data\<session>\trials\<trial>\<attempt>\trial.json`. Read only.

## Scope

1. **`scoring.py`.**
   - Sheet validation (`check_sheet`).
   - The scored interval (`scored_interval`, `score_attempt`), against `goal.md` §7:
     - early speech;
     - a late completion mark;
     - the cap, stop and fault;
     - COMPLETE without an annotated onset.
   - Initial-segment and after-response counts.
   - Clock conversion (`file_to_clock`), against how `trial.json` records capture frames.
   - Agreement and kappa.
   - `mean_ci` and `participant_results`:
     - condition means and paired differences;
     - missing and unscored handling;
     - several scored attempts;
     - deviations.
   - Is anything research-owned decided silently instead of being an explicit `RULES` entry marked "proposal"?
   - Are the calculations right, including the t interval?
2. **`tools/export_results.py`.**
   - Outputs and their columns.
   - Writes only outside the repository; never overwrites.
   - No audio copied.
   - Problems reported.
   - Does anything leak that should not, e.g. data-root paths?
3. **Tests** (`tests/test_scoring.py`).
   - Are the known answers right?
   - Would a revert be caught, e.g. missing counted as zero, or the late completion mark extending the interval?

Out of scope: earlier checkpoints.

## Rules

- Inspect and report only. Do not edit repository files.
- Scratch goes in a new `r45/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r45`.
- You may run the export on the real data root with `--out` pointing into your scratch folder. Never write into `tanuki-data`.
- No microphone, no browser needed. No voice engines are running.

## Snapshot

| Path | SHA-256 |
|---|---|
| `scoring.py` | `7a61c129c04feadb4f25a9a5c4890b104a2b6b301f724adc84faafbb9e220661` |
| `tools/export_results.py` | `f8fdad154a9a058dfcb80d6fd41223732d65980c5e0303919a4c69719f78dcf8` |
| `tests/test_scoring.py` | `d3e5ff48b1a57fb866469b3fba9a0695ca2f855deee1ecbc7204bab8b2c8dcf6` |

These files will not change while you review. Tests: 342 Python and 167 JavaScript pass.

## Report

Write the report to `reviews/M5-001/goldfish-review-R45-round-1.md` in the usual Goldfish format:
- a verdict;
- findings `R45-F01…`, each with a severity, evidence and a concrete failure scenario.
