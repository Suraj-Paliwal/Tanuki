# Review packet — LIPSYNC-002 round 2 (fix verification)

- **Reviewer:** `R44`. Report: `reviews/LIPSYNC-002/goldfish-fix-verification-R44-round-2.md`.
- **Round 1:** [R43](goldfish-review-R43-round-1.md). Fixes are in the [resolution](resolution.md), with the snapshot digests.

## Scope

1. **R43-F01 (Major).**
   - Rerun R43's probe, or your own. R43's scratch is in the session scratchpad under `r43\` (`probe.html`, `shot2.mjs`, `posesrv.py`).
   - Are the teeth, gums and tongue now drawn only where the mouth opening is in view, at partial openings, vowel mixes and head turns?
   - Is `tools/check_mouth_inside.mjs` a sound, repeatable check, and would it catch a revert?
   - Did the fix add a defect? For example:
     - the inside missing where the opening is in view, such as depth ties or the polygon offset on the iPad's GPU;
     - flicker as the mouth opens;
     - the crack line now that the wireframe pass is gone;
     - the existing model.
2. **Minors F02–F04: brief check only.**

Do not reopen other round-1 items.

## Rules

Same as round 1:
- Inspect and report only.
- Scratch goes in a new `r44/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r44`.
- Use ports 8845–8849 and CDP 9348. `tools/check_mouth_inside.mjs` picks its own free ports.
- Any headless browser must run with `--mute-audio`. Stop everything you start.
- No microphone. Leave `tanuki-data` alone.
- Do not stop the engines (10101, 50121).

The files in the resolution's snapshot will not change while you review.
