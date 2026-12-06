# Review packet — M5-003 round 3 (fix verification)

- **Reviewer:** `R50`. Report: `reviews/M5-003/goldfish-fix-verification-R50-round-3.md`.
- **Earlier rounds:**
  - [R48](goldfish-review-R48-round-1.md);
  - [R49](goldfish-fix-verification-R49-round-2.md);
  - fixes in the [resolution](resolution.md) round 2, with the snapshot digests.

## Scope

1. **R49-F01 (Major).**
   - Rerun R49's two scenarios (scratch `r49\`):
     - the fresh form typed under an existing name;
     - "s1", then "S1".
   - Does the version check (`replaces`, `sheet_versions`) close them on the server, whatever the page does?
   - Would a revert be caught?
   - Did the fix add a defect? Examples:
     - a legitimate save refused: after a save, after Adjudicate starts from a scorer sheet, after a reload;
     - the version computed on different bytes than those saved;
     - two tabs.
2. **R49-F02 and the two notes: brief check.**

Do not reopen other items.

## Rules

- Inspect and report only.
- Scratch goes in a new `r50/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r50`.
- Use ports 8860–8864 and CDP 9351. Any headless browser must run with `--mute-audio`. Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only; use a temporary data root.
- No microphone.

The files in the resolution's round-2 snapshot will not change while you review.
