# Review packet — IPAD-001 (fixes from the first iPad run)

- **Reviewer:** `R39`. Report: `reviews/IPAD-001/goldfish-review-R39-round-1.md`.
- **Context:** [validation/experiment_ipad.md](../../validation/experiment_ipad.md). That record covers:
  - the first real-iPad sessions (P01-T01, DEV-01, DEV-02);
  - the problems they found;
  - the fixes below, made during and after the run.

## Scope

Review only the changes for these items, for correctness, regressions and whether the evidence supports the claims.

1. **Silent-mode audio** (`experiment/ipad.js`, Enable handler).
   - `navigator.audioSession.type = 'play-and-record'` is set before the AudioContext is created, and recorded as `audio.audio_session_type`.
   - Is the placement and the try/catch right?
   - Could it change capture or routing in a way that matters to the study, e.g. echo cancellation or output route?
   - Safari docs or WebKit sources may be consulted. Say what is confirmed and what is inferred.
2. **iPad startup** (`experiment/ipad.js`: `openDb`, `boot`, the final `boot().catch(...)`).
   - Changes: status text for each step; a 10 s timeout and `onblocked` rejection on IndexedDB open; startup errors shown on the page.
   - Is there a path where a late `onsuccess` after the timeout leaves a stray open connection, or where the page reports ready wrongly?
3. **Reopen link** (`experiment/researcher.js`): `#op=…&sid=…`.
   - Stored in sessionStorage, then the hash is cleared.
   - Any credential leak or confusion between sessions?
4. **QR code** (`tools/experiment_server.py` `ipad_qr`, `experiment/researcher.html/.js`, `requirements.txt` segno 1.6.1).
   - The create response now carries the capability inside a QR data URI. Does it go anywhere new, e.g. logs?
   - Is the `<img src=data:…>` use safe?
5. **Boy's mouth interior** (`src/experiment/avatar.js` `uncoveredFaces` and the `boy.mouthInterior` profile; `experiment/avatar_view.js` `markMouthInterior` and the per-frame `interior?.update(lips.current)`).
   - Is the face test sound, and the floor/median sampling?
   - Is the shader injection robust for three.js 0.169 `MeshStandardMaterial`? Look at `customProgramCacheKey` and the `#include` anchors used.
   - Does the existing model stay unaffected?
   - Load-time cost on 548k faces.
   - Does the darkening stay the same in every condition (goal.md: the view must look the same in every condition)?
6. **Tests and docs.** Do `tests/test_avatar.mjs` (2 new tests) and the `ipad_qr` assertion in `tests/test_experiment_server.py` test behaviour? Is the validation record accurate against the data and code?

Out of scope: earlier checkpoints' reviewed code; the voice tooling.

## Rules

- Inspect and report only. Do not edit repository files.
- Scratch goes in a new `r39/` folder of the session scratchpad.
- Use ports 8820–8824 and CDP 9343.
- Any headless browser must run with `--mute-audio`. Stop everything you start.
- No microphone. Do not touch `C:\Users\suraj\tanuki-data` except to read it.
- The voice engines (ports 10101 and 50121) are running: leave them alone.

## Snapshot

| Path | SHA-256 |
|---|---|
| `experiment/ipad.js` | `723793f6668c14719849d37496fc0cc5bc572c64f9bd8abbd5bd3795dff4c570` |
| `experiment/researcher.js` | `566b60e806adb166f6d1b4345723acd3f710ca110f2636a109f6ba22fa6e8a99` |
| `experiment/researcher.html` | `9053bdebe42d2fbf2f5a6e310054aa83d869d755ac8b03fea7017578b630746d` |
| `experiment/avatar_view.js` | `ec9d7fae8577fcd76d1d35ce779df1d01a9bed4d7d5d03807f2e8c31ec1a62a0` |
| `src/experiment/avatar.js` | `bc157990dc6483d736f0317b5c94f55820417e76894976a1646ff26fd791cf96` |
| `tools/experiment_server.py` | `da6e82a4f8ba3a8698a0e8b89e1570944c0e0bd0724e2de4136280cc1b86dd25` |
| `tests/test_avatar.mjs` | `b6420f21530436808b7c41365b679a59bab27c7219615ede3b2630ed2f801bf4` |
| `tests/test_experiment_server.py` | `e971143a00bbd0a6c21edf9866eb422377e8f3124fd4af8332b030cd90fbcba8` |
| `requirements.txt` | `6b1cc4bc7751a3e24c0507e9901be0ce758bf8d55256e75c6682a396bd307675` |

These files will not change while you review. Tests: 309 Python and 161 JavaScript pass; `tools/verify_snapshot.py` PASS.

## Report

Write the report to `reviews/IPAD-001/goldfish-review-R39-round-1.md` in the usual Goldfish format (see `reviewers/GOLDFISH.md`):
- a verdict (PASS_FOR_SCOPE or NOT_READY);
- findings `R39-F01…`, each with a severity, evidence and a concrete failure scenario.
