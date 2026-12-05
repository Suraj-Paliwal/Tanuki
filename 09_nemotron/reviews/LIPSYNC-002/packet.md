# Review packet — LIPSYNC-002 (Boy's 3D teeth; mouth movement; live-use notes)

- **Reviewer:** `R43`. Report: `reviews/LIPSYNC-002/goldfish-review-R43-round-1.md`.
- **Context:** [validation/mouth_live.md](../../validation/mouth_live.md). LIPSYNC-001 (complete) is the base.

## Scope

1. **3D mouth inside** (`experiment/avatar_view.js`: `markMouthInterior` with `inside`, `addMouthInside`, `toothRow`, `toothGeometry`; the renderer's `stencil: true`).
   - Stencil logic:
     - the gap mesh, with its shared `morphTargetInfluences` and no depth test;
     - the wireframe crack pass;
     - the inside drawn with `EqualStencilFunc`, no depth test, and renderOrder 2–7.
   - Can the inside ever show outside the open mouth? For example:
     - something drawn after it, such as transparent objects;
     - the 8% visibility threshold;
     - a closed or nearly closed mouth;
     - other shape keys (O, U, the consonant shapes);
     - the body motion moving the rig.
   - Is the sliver rule sound?
   - The traversal fix: meshes are collected before modification.
   - Is the existing model unaffected? Does the existing model's renderer behave the same with `stencil: true`?
   - Per-frame cost of `update`; disposal and leaks, if any.
   - GLSL and three r169 validity.
2. **Mouth movement** (`lipsync_timing.events`: consonant narrowing, undershoot, devoiced vowels; `BOY_MAP` O 0.7, U 0.8).
   - Are the events well formed and time-ordered, with no negative or over-1 weights after the driver's normalisation (`src/tanuki-lipsync.js`)?
   - Does `verify_track` still hold?
   - Is the claim about why shape agreement fell reasonable?
3. **Tests.**
   - Do the changed tests (`tests/test_avatar.mjs`, `tests/test_lipsync_timing.py`) test behaviour?
   - What about `addMouthInside`, which Node cannot import? Is a headless check adequate?
4. **The record** (`validation/mouth_live.md`): are its claims accurate and not overstated, including the techniques table and the live-use section?

Out of scope: LIPSYNC-001's reviewed timing code, except where `events` changed.

## Rules

- Inspect and report only. Do not edit repository files.
- Scratch goes in a new `r43/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r43`.
  - There is a headless pose and viewer harness you may copy into it: `...\scratchpad\mouth\` (`posesrv.py`, `pose.html`, `view.html`, `shot.mjs`).
- Use ports 8840–8844 and CDP 9347.
- Any headless browser must run with `--mute-audio`. Stop everything you start.
- No microphone. Leave `tanuki-data` alone.
- The engines are running (AivisSpeech 10101, Nemo 50121): use them, but do not stop them.

## Snapshot

| Path | SHA-256 |
|---|---|
| `experiment/avatar_view.js` | `e275d84d1877d9a68030c8d62ec811f0583105398c03661b4e3fa8ea0a2e3b8f` |
| `src/experiment/avatar.js` | `15df16edb5cb3edc67c89a1b8c59818c87b6e5b76df4df6cccbe2fc37a4d73ca` |
| `lipsync_timing.py` | `be948016cc1b990d3ab0a7b338a3abae87ea6b87528507b9caf21da3ce1132a1` |
| `tests/test_avatar.mjs` | `27175c5f37468070278ba80a68837630d135a3fbd6895eab9601557d40414060` |
| `tests/test_lipsync_timing.py` | `6b6eb2ed2fbc3f88df42ffc5f385aa1a91bdb911af6908dee511bbff5f9c686f` |
| `validation/mouth_live.md` | `797ac77df27921ad8e3d116fec126e4f1a6cac0e58f723a24e04cc8b804b1faf` |

These files will not change while you review. Tests: 324 Python and 162 JavaScript pass.

## Report

Write the report to `reviews/LIPSYNC-002/goldfish-review-R43-round-1.md` in the usual Goldfish format:
- a verdict;
- findings `R43-F01…`, each with a severity, evidence and a concrete failure scenario.
