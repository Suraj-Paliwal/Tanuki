# Resolution — IPAD-001

## Round 1 (R39: NOT_READY, 1 Major, 3 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R39-F01: い opened Boy's mouth (`BOY_MAP.I` drives `CDGKNSTXYZ`) but did not darken it, so the grey, hollow mouth stayed | Major | Fixed. `boy.mouthInterior.targets` is now `{ 'A,E,I': [A, I, U, E, O], CDGKNSTXYZ: [I, E] }`: `CDGKNSTXYZ` has its own mask, and い also darkens the `A,E,I` mask, which covers two grey patches left by `CDGKNSTXYZ` alone. Headless poses: closed, A, E, I, O and U all show a dark mouth, and closed is unchanged. The new test requires every channel that `BOY_MAP` routes into a masked shape to darken it, and every vowel to darken some mask. Reverting to the four-channel list fails it (checked). |
| R39-F02: the record gave 434 + 14 faces; the code marks 244 | Minor | Fixed in `validation/experiment_ipad.md`. Now 244 (`A,E,I`) + 114 (`CDGKNSTXYZ`), 250 in total; the earlier number is explained. |
| R39-F03: `onblocked` is dead code for a fixed version-1 open; a success after the timeout leaked a connection; no status during `queue.held()` | Minor | Fixed in `experiment/ipad.js`: removed `onblocked`; the timer is cleared on success or error; a late success closes the connection; a status line is shown before `queue.held()`. |
| R39-F04: the Silent-mode cause was stated as fact | Minor | Fixed in the record. The cause is not established; the record now gives what the WebKit source suggests (capture already selects PlayAndRecord) as inference, and says the change alone has not been tested in Silent mode. |

Snapshot after the fixes (for the round-2 check of F01):

| Path | SHA-256 |
|---|---|
| `src/experiment/avatar.js` | `5788e73c9e2f4467ba2b70e999147dd9b57e701203b513e881dd97ff2072cb0d` |
| `experiment/avatar_view.js` | `ec9d7fae8577fcd76d1d35ce779df1d01a9bed4d7d5d03807f2e8c31ec1a62a0` (unchanged) |
| `experiment/ipad.js` | `362eda5b255330600a8f39dc93b6022db745a54afed3279232443a856a9f2bd8` |
| `tests/test_avatar.mjs` | `e267e8a5447bae6d3d0f41ac532140779bfd2e560a0007004facb17bf684e030` |
| `validation/experiment_ipad.md` | `0647701f2ab832f69908f7033d75a2e63261324c287622f12974f5aa0d3ce9db` |

Tests: 161 JavaScript and 309 Python pass.

## Round 2 (R40: PASS_FOR_SCOPE for R39-F01, 3 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R40-F01: the `CDGKNSTXYZ` mask darkened a thin streak on the cheek at E and I (two faces between the nose and the left eye patch) | Minor | Fixed by dropping that mask. `boy.mouthInterior.targets` is now `{ 'A,E,I': [A, I, U, E, O] }`: one mask, darkened by every vowel. Headless poses closed, A, E, I, O and U: dark mouth at every vowel, closed unchanged, no cheek streak. |
| R40-F02: removing I from the `A,E,I` list was not caught by the test | Minor | Fixed by the same change. The "every vowel darkens some mask" check now covers it; removing I fails the test (checked on a temporary copy, file restored). |
| R40-F03: the record said 114 and 250 faces; the code marked 113 and 249 | Minor | The record now gives 244, the shipped single mask, as R39 measured it, and notes the earlier counts. |

R40's note that O and U keep a thin grey strip along the upper lip is recorded in `validation/experiment_ipad.md`, for the look check on the iPad.

**IPAD-001 is complete.** Tests: 161 JavaScript and 309 Python pass.
