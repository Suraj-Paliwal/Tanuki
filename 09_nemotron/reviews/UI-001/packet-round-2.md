# Review packet — UI-001 round 2 (fix verification)

- **Reviewer:** `R54`. Report: `reviews/UI-001/goldfish-fix-verification-R54-round-2.md`.
- **Round 1:** [R53](goldfish-review-R53-round-1.md). Fixes are in the [resolution](resolution.md), with the snapshot digests.

## Scope

1. **R53-F01 and F02 (Major).**
   - F01: rerun R53's headless scenario (scratch `r53\`), with the record written only at finalize.
   - F02: read `ipad.js` `startBreak`, `endBreak`, `closeAudio`, the boot path for a page reloaded during a break, and the enable handler. Check them against the server rules. Look for:
     - a path where the microphone stays open during a break;
     - a break shown before capture closed;
     - a deliberate close mistaken for a fault (`pageFault`);
     - a trial startable before the labelled re-enable;
     - an attempt's finalize broken by closing the audio context (it uses `ctx.sampleRate`).
   - Would a revert be caught? Did a fix add a defect?
2. **Minors F03–F07: brief check.**

The iPad page cannot run headless without a microphone, and no fake media may be used. Say what remains for the iPad run.

## Rules

- Inspect and report only.
- Scratch goes in a new `r54/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r54`.
- Use ports 8875–8879 and CDP 9354, `--mute-audio`. No microphone, fake or real. Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only.

The files in the resolution's snapshot will not change while you review.
