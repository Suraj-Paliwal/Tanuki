# Review packet — M5-003 round 2 (fix verification)

- **Reviewer:** `R49`. Report: `reviews/M5-003/goldfish-fix-verification-R49-round-2.md`.
- **Round 1:** [R48](goldfish-review-R48-round-1.md). Fixes are in the [resolution](resolution.md), with the snapshot digests.

## Scope

1. **R48-F01 and F02 (Major).**
   - Rerun R48's reproductions: headless for F01, and the case-only names for F02. Its scratch is in `scratchpad\r48\`.
   - Does each fix close its finding?
   - Would a revert be caught?
   - Did a fix add a defect? Examples:
     - entries kept when they should load, or loaded when they should be kept;
     - the "start from your own sheet" path for the adjudicator;
     - the leave-attempt confirmation;
     - a legitimate name refused.
2. **Minors F03–F07: brief check only.**

Do not reopen other round-1 items.

## Rules

- Inspect and report only.
- Scratch goes in a new `r49/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r49`.
- Use ports 8855–8859 and CDP 9350. Any headless browser must run with `--mute-audio`. Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only; use a temporary data root.
- No microphone.

The files in the resolution's snapshot will not change while you review.
