# Review packet — LIPSYNC-001 round 2 (fix verification)

- **Reviewer:** `R42`. Report: `reviews/LIPSYNC-001/goldfish-fix-verification-R42-round-2.md`.
- **Round 1:** [R41](goldfish-review-R41-round-1.md). Fixes are in the [resolution](resolution.md), with the snapshot digests.

## Scope

1. **R41-F01 (Major).**
   - Rerun R41's question demonstration against live Nemo: compare the track with the audio, before and after the 「？」.
   - Does `timeline` now match what Nemo synthesises (questions, devoiced endings, several questions in one line, a question before a pause)?
   - Would a revert be caught by `tests/test_lipsync_timing.py`?
   - Did the fix add a defect? For example, on the AivisSpeech route (the references now include the rising mora, but the AivisSpeech query's own phrases may not), or a mora-count mismatch between references.
2. **Minors F02–F05: brief check only.**
   - The changed `verify_track` step rule.
   - The DTW distance and memory.
   - The fallback in `synthesize`.
   - `check_stimuli`.
   - The record.

Do not reopen other round-1 items.

## Rules

Same as round 1:
- Inspect and report only.
- Scratch goes in a new `r42/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r42`.
- Use ports 8835–8839 and CDP 9346.
- Any headless browser must run with `--mute-audio`. Stop everything you start.
- No microphone. Leave `tanuki-data` alone.
- The engines are running (AivisSpeech 10101, Nemo 50121): use them, but do not stop them.

The files in the resolution's snapshot will not change while you review.
