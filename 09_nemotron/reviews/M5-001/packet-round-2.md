# Review packet — M5-001 round 2 (fix verification)

- **Reviewer:** `R46`. Report: `reviews/M5-001/goldfish-fix-verification-R46-round-2.md`.
- **Round 1:** [R45](goldfish-review-R45-round-1.md). Fixes are in the [resolution](resolution.md), with the snapshot digests.

## Scope

1. **R45-F01, F02 and F03 (Major).**
   - Rerun R45's probes (scratch `r45\`).
   - Does each fix close its finding?
   - Would a revert be caught?
   - Did a fix add a defect? For example:
     - a legitimate attempt now refused by the recording-span check: segment files after a gap, rounding at the edges;
     - flags that should not be deviations;
     - the default settings.
2. **Minors F04–F10: brief check only.**

Do not reopen other round-1 items. `analyse_reference.py` and its test are a later checkpoint: out of scope.

## Rules

- Inspect and report only.
- Scratch goes in a new `r46/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r46`.
- The real data root `C:\Users\suraj\tanuki-data` is read only. Use `--out` into scratch.
- No microphone, no browser.

The files in the resolution's snapshot will not change while you review.
