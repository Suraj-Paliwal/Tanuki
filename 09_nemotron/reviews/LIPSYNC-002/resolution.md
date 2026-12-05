# Resolution — LIPSYNC-002

## Round 1 (R43: NOT_READY, 1 Major, 3 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R43-F01: the teeth and gums were drawn over the upper lip at partial openings. The stencil gap mesh was not depth-tested, so gap faces tucked behind the lip marked it. | Major | Fixed. The gap mesh is now depth-tested, with a small polygon offset so it wins ties with the head's own faces. The wireframe crack pass is removed: it leaked through the lip at grazing angles (up to 200 px in the probe). Without it there are 0 px. New `tools/check_mouth_inside.mjs` and `.html`: R43's leak measure over 54 poses (A from 0.03 to 1; I, E, O and U at 0.1–1; mixes; five poses at five head turns). It fails above 8 px. Result: PASS, 0 px in every pose. On the old stencil it FAILs, up to 1,408 px (temporary edit, restored). `tests/test_mouth_inside.mjs` also asserts the depth-tested stencil and fails on that revert. |
| R43-F02: the helper meshes carried the head's shape dictionary, so a `MorphBinding` built later applied each weight three times | Minor | Fixed. The helper has the head's weights array but no dictionary. Test: `a MorphBinding made after the inside drives each shape once`; it fails on the revert. |
| R43-F03: wrong or unsupported statements | Minor | Corrected in the record and the code comments. う was not wider than あ; its 0.8 is now given as a visual choice with a reason. The techniques table compares each run with the references on the same clips; the combination gained 0.00–0.03. The flicker statement is now marked as an intent, not measured. "Always frame" is now backed by the check. The prototype is archived in `experiments/lipsync_recogniser/` with a README. |
| R43-F04: no tests for the inside or for the narrowing exceptions | Minor | `tests/test_mouth_inside.mjs` (5 tests, Node with three r169, on a synthetic head). `test_which_consonants_narrow_the_mouth` covers y, w and h, the 0.02 s guard and bilabials taking precedence. The repeatable on-screen check is the headless tool above. |

Snapshot after the fixes, for the round-2 check of F01:

| Path | SHA-256 |
|---|---|
| `experiment/avatar_view.js` | `c64043c71916a46d128c011eceaec771f8dde36d52b12f4c046696339a73ce37` |
| `src/experiment/avatar.js` | `5e7843760375627d575cc35b64adb44fdaea615440c5e3fdcec57f67bed03e30` |
| `lipsync_timing.py` | `be948016cc1b990d3ab0a7b338a3abae87ea6b87528507b9caf21da3ce1132a1` |
| `tests/test_mouth_inside.mjs` | `7a95030f3a211c5b2eac815e64c472755eac0696edbffdf2da473e4834593430` |
| `tests/test_lipsync_timing.py` | `3786e409f76a0f93f71c350a8895a4589e6c33613b4ac4ac71410de48f7da686` |
| `tests/test_avatar.mjs` | `27175c5f37468070278ba80a68837630d135a3fbd6895eab9601557d40414060` |
| `tools/check_mouth_inside.mjs` | `12f644004208626fd1bb53ebd51f37b70ee375971971b469d75d828c0598e890` |
| `tools/check_mouth_inside.html` | `0d7d25ffde832158f1fb5881c8575f0b5c20288fb9c23e96fd9a7f7783b3497e` |
| `validation/mouth_live.md` | `ae1f300d14f2eb9253ee7ea8d022b52097911f121772b2f9fcc98ebdb3e934f8` |

Tests: 325 Python and 167 JavaScript pass. `node tools/check_mouth_inside.mjs`: PASS.
