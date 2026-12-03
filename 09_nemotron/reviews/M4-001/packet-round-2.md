# Review packet — M4-001 round 2 (fix verification)

- **Reviewer:** `R35`. Write the report to `reviews/M4-001/goldfish-fix-verification-R35-round-2.md`.
- **Round 1:** [R34 review](goldfish-review-R34-round-1.md), NOT_READY (1 Major, 3 Minor). Fixes: [resolution](resolution.md).

## Scope

Fix verification only (lighter cadence). For F01 (Major): does the fix close the failure R34 demonstrated (rerun R34's context-loss demonstration, scratchpad `r34/`, and/or `m4/drive_lost.mjs`)? Would a revert of each part (fault during attempt; Start refused while lost) be caught by the evidence? Did the fix add a defect (e.g. a fault on a spurious loss outside a trial, a stuck refusal after restore, a second WebGL context on retry)? For F02–F04: a brief check that each is as described. Do not reopen round 1. Do not open a real microphone. Other new files in the tree (`voices.py`, `lib/`, `stimuli/`, `tools/voice_lab.py`, `experiment/voice_lab.*`) are separate work, out of scope.

## Snapshot

| Path | SHA-256 |
|---|---|
| `experiment/avatar_view.js` | `1278cb9af1370ba4a6fb3ce363d0af68210cfea2d921ae89263ddac5ad4eb61c` |
| `experiment/ipad.js` | `f50d457b0f5cb6dab5ab8177fa60cee18f0e062679e336ad83bc1d9748b21b04` |
| `src/experiment/avatar.js` | `076a686079ae577db9d5b87bf6161a0fd923b9dff3f3b21736cf283d1f35b075` |
| `tests/test_avatar.mjs` | `78daedac845cb9eeebb23456835ed0b58905f25df03f203af50fda6de09f32b3` |

These files will not change while you review.
