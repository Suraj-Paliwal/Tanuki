# Review packet — M2-001 round 2 (fix verification)

- **Reviewer:** `R38`. Report: `reviews/M2-001/goldfish-fix-verification-R38-round-2.md`.
- **Round 1:** [R36](goldfish-review-R36-round-1.md); fixes in [resolution](resolution.md).

## Scope

For F01–F03 (Majors): rerun R36's demonstrations; does each fix close them, would a revert be caught, and did the fix add a defect (e.g. `_recheck_stimuli` racing with requests, or hashing cost per page read)? F04–F05: brief check. Also check `tools/install_voices.py` (new): it downloads only from AivisHub and the official GitHub release, verifies the Nemo digest, and writes nothing into Git-tracked paths. Do not reopen round 1. Engines are running (AivisSpeech 10101, Nemo 50121): use, don't stop. No microphone. Scratch in a new `r38/` folder of the session scratchpad; never write the repo's `stimuli/study/` or `.preparation/`. Ports 8815-8819, CDP 9342. R37 is concurrently checking `experiment/ipad.js` and avatar files: leave them alone.

## Snapshot

| Path | SHA-256 |
|---|---|
| `voices.py` | `e1c47744f6688ab74055bc8af1fed38a6286bcf76ba13fdf5ace9f87c80ccb2d` |
| `tools/voice_lab.py` | `4ce2a4c7a29a8ded68c3ae3823d09e78be6652919b2eca6cfdbf09a2c50f1943` |
| `experiment/voice_lab.js` | `74bcdcb1130425956fe81223497440e20f47dfa2cf52c045b42dac5def90aaa3` |
| `tools/experiment_server.py` | `ee4a9f26953ce19f696f7a22d9c54135ace8c980431a8db64efe0a60a649acaf` |
| `tools/install_voices.py` | `080d38e64273371a80e3e73ec2a4f2038859137b12cbddc75db80e34e9f04075` |
| `tests/test_voices.py` | `3bc69aeeb02ab349583735b1ae19ab741de313b3e260fe6e99c8e03a755ef3f4` |
| `tests/test_experiment_server.py` | `2bd7c1601467cd5052a02961c3f1d6ad739d0af4e9d9bde6794f9261b0bf9601` |

These files will not change while you review.
