# Review packet — LIPSYNC-001 (lip-sync timing; Boy's teeth and tongue)

- **Reviewer:** `R41`. Report: `reviews/LIPSYNC-001/goldfish-review-R41-round-1.md`.
- **Context:** [validation/lipsync_timing.md](../../validation/lipsync_timing.md): what the researcher asked for after the DEV-04 iPad look, what was wrong, the changes and the measurement.

## Scope

Review these changes for correctness, regressions and whether the evidence supports the claims.

1. **Timing** (`lipsync_timing.py`; `voices.py` `nemo_references`, `make_track`, `synthesize`, `REFERENCE_ENGINE`).
   - Is `timeline` right for VOICEVOX queries, including speed scaling, pauses, っ, ん and devoiced vowels?
   - Are `events` and the lip closures right?
   - Is `dtw_path` (anti-diagonal recurrence) correct?
   - Is `carry` (warp through run midpoints) sound?
   - Is the median per mora sound?
   - Can a reference reading differ in mora count from the clip's query, e.g. `/mora_data` changing phrases? If so, what happens?
   - Memory and time on a long story (`MAX_FRAMES`).
2. **`verify_track` change** (correlation ≥ 0.35 plus best lag within ±60 ms).
   - Does it still catch a track that is wrong for its audio?
   - Is it weaker than before in a way that matters?
3. **Study render** (`tools/voice_lab.py render_study`): it refuses `audio-aligned-estimate` and records `track_timing` and `track_references`. Is the refusal complete, and is the manifest still accepted by `tools/experiment_server.py check_stimuli`?
4. **Boy's teeth and tongue** (`src/experiment/avatar.js` `mouthCoords` and the profile; `experiment/avatar_view.js` `markMouthInterior` teeth option, `MOUTH_INSIDE_GLSL`, normal override).
   - Is the shader injection valid GLSL for three.js r169 MeshStandardMaterial, e.g. the global `mouthRough` written inside a function?
   - Is the existing model unaffected?
   - Do the per-frame uniform updates (`tongueLift`, `mouthRound`) behave at rest and at full opening?
5. **Tests and evidence.**
   - Do the new tests (`tests/test_lipsync_timing.py`, additions to `tests/test_voices.py` and `tests/test_avatar.mjs`) test behaviour, and would they catch a revert?
   - Is `validation/lipsync_timing.md` accurate? You may rerun `tools/check_lipsync_timing.py`; it takes about 5 minutes.

Out of scope: earlier checkpoints' reviewed code.

## Rules

- Inspect and report only. Do not edit repository files.
- Scratch goes in a new `r41/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r41`.
- Use ports 8830–8834 and CDP 9345.
- Any headless browser must run with `--mute-audio`. Stop everything you start.
- No microphone. Do not touch `C:\Users\suraj\tanuki-data`.
- The voice engines are running (AivisSpeech 10101, Nemo 50121): use them, but do not stop them.

## Snapshot

| Path | SHA-256 |
|---|---|
| `lipsync_timing.py` | `6bdd0a78b88db3c1a34680d4cf7be84534cdbf3a8498497d865b754570679ebe` |
| `voices.py` | `cd2d5d148dc538f5d61d213d8568418b7fb5d92595d0232e9756773d326f6089` |
| `tools/voice_lab.py` | `e7cc8f57bf4a607f6ebd0002190daed4333434f8a3e91d248a5352abc58a0653` |
| `tools/check_lipsync_timing.py` | `de769e13e729b90d2362b1d1502cc5a15e684672eb67c4f490dbaf3e86aaf500` |
| `src/experiment/avatar.js` | `f88551a537ce0a0b7d2a44b4a646ac1154bea9fc7785e5128c81b17941b730db` |
| `experiment/avatar_view.js` | `c6438698f9109e9187a8ea0d5e8d61dd873db8c83f973c06a2f33b309876ca25` |
| `tests/test_lipsync_timing.py` | `b219718c026642454d5e6a7a4d2e97f19aa0234219913390de7d48652954ba1e` |
| `tests/test_voices.py` | `881fc54001a4fb183ea0028359047cf53ac8d02f4d1c5e1317493e182df51b37` |
| `tests/test_avatar.mjs` | `951add8c178ebca1330cf3e1f7965cf817668fc666fbd98cdc277037548944a4` |
| `validation/lipsync_timing.md` | `f7253fc9ae4a0be4a711e99de1e63230f3800d5fca5a21566047648b16fd92da` |

These files will not change while you review. Tests: 318 Python and 163 JavaScript pass.

## Report

Write the report to `reviews/LIPSYNC-001/goldfish-review-R41-round-1.md` in the usual Goldfish format (see `reviewers/GOLDFISH.md`):
- a verdict (PASS_FOR_SCOPE or NOT_READY);
- findings `R41-F01…`, each with a severity, evidence and a concrete failure scenario.
