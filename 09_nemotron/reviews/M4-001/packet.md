# Review packet — M4-001 round 1

## Identity

- **Checkpoint:** `M4-001`, the Tanuki in the participant view (first M4 chunk; lighter cadence: one review, Minors fixed without re-review).
- **Reviewer:** `R34`. Write the report to `reviews/M4-001/goldfish-review-R34-round-1.md`.
- **Base commit:** `bd350d1`. Nothing since it is committed; M3-001 (complete, R33) is also uncommitted.

## What was built

- **Two models, chosen per session.** The researcher picks "Existing Tanuki" (`model/tanuki.gltf`, the 08_avisspeech model) or "Boy's Tanuki" (`model/boy/tanuki_boy.gltf`) when creating a session. The choice is stored with the session and fixed for it (goal.md section 9: the display must be the same in every condition). The server offers only models whose files it can serve and verify.
- **Boy's model export.** `tools/export_boy_model.py`, run in Blender 5.1, opens `../Boy/Suraj_Tanuki.blend` (never saves it) and exports the `Tanuki` mesh with its ten shape keys (`A,E,I`, `CDGKNSTXYZ`, `L`, `FV`, `O`, `U`, `R`, `SH,J`, `BMP`, `H`) as sparse morph targets without morph normals, then records the outputs in `asset-provenance.json` as `derived_by` the script, with the source's digest. The file has no blink shape key. Boy's guide (`../Boy/Tanukiimplemetationboy.pdf`) describes rendering per-phrase PNG/video in Blender; the developer chose real-time 3D for both models instead.
- **Mouth mapping** (`src/experiment/avatar.js`). The 08_avisspeech driver (`src/tanuki-lipsync.js`, unchanged snapshot) speaks in A I U E O (+ Blink). `MorphBinding` maps channels to shape keys with weights and sums several channels on one key, clamped to 1. Existing model: identity. Boy's: あ→`A,E,I`; い→`CDGKNSTXYZ`; え→0.55 `A,E,I` + 0.45 `CDGKNSTXYZ`; う→`U`; お→`O`. `MappedLipSync` subclasses the driver, overriding only `_bind` and `_apply`; no blink when the model has none.
- **The view** (`experiment/avatar_view.js`): three.js from the pinned snapshot, head-and-chest framing from the bounding box, `BodyMotion`, capped at 30 fps and pixel ratio 2, paused while hidden; `FrameStats` (frame intervals, draw time) per attempt, stored as `avatar.frames` in the attempt record.
- **Wiring** (`experiment/ipad.js`): the avatar loads at boot; Enable waits for it and refuses to become ready without it. `audioPort.play` starts the clip's track with `getTime = ctx.currentTime − (scheduled start + reported output latency)`; `stopAll` returns the mouth to rest. Tracks are hash-checked like the audio. With development clips only, `window.tanukiMouth()` exposes the mouth values for headless checks.
- **Server** (`tools/experiment_server.py`): serves the renderer and models from `asset-provenance.json` (hash-checked per request), clip tracks named in the manifest (hash-checked), and the session's `avatar` to the iPad and the researcher.
- **Dev tracks** (`tools/make_dev_stimuli.py`): one vowel per beep, labelled `development-synthetic`.
- **Snapshot check** (`tools/verify_snapshot.py`): it failed before this change because the speech-detector files in `vendor/vad/` were not in its record; it now checks them against `tools/vad_assets.json`, and compares a derived asset's source with `source_sha256`.

## Scope and questions

1. Can the participant see anything that differs between conditions, or a timer, transcript or condition label? Can the model change within a session (reload, a second page, a server restart)?
2. Can a trial start with no Tanuki, or the wrong one? What happens if the model fails to load or WebGL is lost mid-session (a `webglcontextlost` event is not handled — is that a defect)?
3. Mouth timing: is `getTime` right for a clip scheduled ahead, for Stop mid-clip, and for back-to-back clips (story → instruction)? Can a superseded clip's mouth persist?
4. Can drawing disturb the trial clock or the detector (main-thread cost, rAF while hidden, resize)? Is anything recorded that would let the iPad run show it?
5. Mapping: is the summing/clamping correct with the driver's smoothing; does the subclass break anything in the base driver (`byName`, `setViseme`, `morphNames`, idle blink)?
6. Server: can the new routes serve anything outside the record, or a changed file? Are tracks served only for manifest entries?
7. Is the snapshot-check change sound (no hole for an unlisted file)?

Do not open a real microphone. Headless Edge with a file as fake input is allowed (scratchpad `m013/`, `m4/drive_avatar.mjs`). Blender 5.1 is at `C:/Program Files/Blender Foundation/Blender 5.1/blender.exe` if you want to re-export to a temporary copy; never save `../Boy/Suraj_Tanuki.blend`.

## Evidence

- Suites: 295 Python, 158 JavaScript, parity OK, `verify_snapshot.py --baseline` PASS.
- Headless run 6: `validation/experiment_headless.md`.

```text
python -m unittest discover -s tests -p "test_*.py"   # 295
node --test tests/*.mjs                               # 158
python tools/make_pause_parity.py --check
python tools/verify_snapshot.py --baseline
```

## Known limits (not findings)

- Not run on the iPad: frame rate, GPU memory, mouth-to-sound alignment unmeasured.
- Boy's model has no blink; the existing one blinks (an accepted difference between models, not between conditions).
- M2 materials (real stories and their tracks) do not exist yet.
- The researcher's break and rating controls are later M4 work.

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/experiment/avatar.js` | `094a349df9dd27828c581db090132ada288f81aed1931835d78229a852afb0b8` |
| `experiment/avatar_view.js` | `dfaba3a4220e152f7ea3aad9d063d6a7589af5ff3c46a256a94481aa3dd934fd` |
| `experiment/ipad.js` | `658f43304762169bda17ec37c1f8f7e15c2c66bc1347bb67571dc116ffa45c74` |
| `experiment/ipad.html` | `0e27ac5283a7d29027df49c8390fb312ce35b335698c2aa85a98bfc8d6a51b74` |
| `experiment/researcher.js` | `1c7fa913265b57f7bdc5a42bca5be118b16783df73b4cc26e6d19337dd0bcc46` |
| `experiment/researcher.html` | `7ced6a0544bdc4c3b576ab25f086c61a7a6b5487032acaf91f7d8e1f8405fe09` |
| `tools/experiment_server.py` | `906ee4f24bb26f5b75aa3ab2a1fa56f35421784414d49d16ce2cfe831534b463` |
| `tools/export_boy_model.py` | `dfd6311f51c6fe91b84c5c9be93720f9b9de0c5c0936de476254e88c557eba11` |
| `tools/make_dev_stimuli.py` | `5c97f8c3cd8a4ed746e02d8aa296a38128130fd1c23ec14c473c191e173282a4` |
| `tools/verify_snapshot.py` | `5ef0b6f5333734751d7e29bfc04328eb366b36fe8c24950d6bc502bf9829f850` |
| `asset-provenance.json` | `68d2436b3a7b79c5a5e351b057d095a57d9e91c5b203144ea74c71aac15c3fc0` |
| `tests/test_avatar.mjs` | `313a0b03ca554c2325dc5676ab8e96268c8684643b83c8bd380cee38f38f4258` |
| `tests/test_experiment_server.py` | `983ca7c2519ef602351d148a4aea6b7b3838b2f35fc5a64be1b1bf33e1ada98d` |
| `tests/test_snapshot.py` | `753fa86682898824323a251296360f67ff8a1aff2402251b6649b19bbc2df88c` |

These files will not change while you review.
