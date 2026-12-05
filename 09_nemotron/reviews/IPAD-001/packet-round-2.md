# Review packet — IPAD-001 round 2 (fix verification)

- **Reviewer:** `R40`. Report: `reviews/IPAD-001/goldfish-fix-verification-R40-round-2.md`.
- **Round 1:** [R39](goldfish-review-R39-round-1.md). Fixes are in the [resolution](resolution.md), with the snapshot digests.

## Scope

1. **R39-F01 (Major).**
   - Re-render Boy's model at the い pose (`CDGKNSTXYZ` = 1, channel I = 1), the same way R39 did. Also render closed, A, E, O and U.
   - Is the mouth dark at every vowel, and is the closed mouth unchanged?
   - Would a revert be caught by `tests/test_avatar.mjs`?
   - Did the fix add a defect? For example: cheek or lip skin darkened at E or I (い now darkens the `A,E,I` mask), or the per-frame uniform update.
2. **Minors F02–F04: brief check only.**
   - Is the `openDb` change in `experiment/ipad.js` correct?
   - Is `validation/experiment_ipad.md` now accurate?

Do not reopen other round-1 items.

## Rules

Same as round 1:
- Inspect and report only.
- Scratch goes in a new `r40/` folder of the session scratchpad.
- Use ports 8825–8829 and CDP 9344.
- Any headless browser must run with `--mute-audio`. Stop everything you start.
- No microphone. Leave the voice engines and `tanuki-data` alone.

The files in the resolution's snapshot will not change while you review.
