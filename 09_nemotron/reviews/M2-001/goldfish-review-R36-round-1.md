# Goldfish review — M2-001 / focused (critic + readiness) / R36 / round 1

## Provenance and scope
- Fresh context: yes. Separate subagent with no development-chat history; read only GOLDFISH.md, AGENTS.md, the packet, the files it names, and the dependencies they use.
- Snapshot: all 12 SHA-256 values in `packet.md` match the files (checked before review, rechecked at the end for `voices.py`, `tools/voice_lab.py` and `tools/experiment_server.py`). The snapshot is unchanged. The base commit is HEAD `be474fd` plus uncommitted files.
- Stage: focused (critic + readiness), covering packet questions 1–6.
- Files inspected: `voices.py`, `tools/voice_lab.py`, `experiment/voice_lab.{html,js}`, the `tools/experiment_server.py` diff and its relevant handlers, the `experiment/researcher.{js,html}` diff, `stimuli/source/texts.json`, `.gitignore`, the M2 row of `DEVELOPMENT_STATUS.md`, and the stimulus loader in `experiment/ipad.js` (read only, lines 156–230; R37 owns that file). `lib/*.py` was checked only by hash and by how it is used.
- Executed (scratch at `...\scratchpad\r36\`; ports 8811/8812; engine AivisSpeech 1.2.0 at 127.0.0.1:10101, already running and left running):
  - `t1.py`: synthesized the encouragement and instruction scripts in every installed style (10 styles: まお ×6, コハク ×4) and measured loudness, gain, peak and `verify_track`.
  - `t2.py`: ran `verify_track` against deliberately wrong tracks.
  - `t3.py`: ran `Lab(cache=r36/cache, study=r36/study, texts=r36/texts.json)` and rendered 12 clips (P00/S07–S09 filled with copies of S01–S04 text). Then ran `check_stimuli` on the result, started an in-process experiment server on 8811, changed and deleted files after startup, created a session, and fetched stimuli.
  - `t4.py`: probed the voice-lab HTTP server on 8812 (Host, Origin, credential, `/lab/` names, bad inputs).
  - `python -m unittest tests.test_voices tests.test_experiment_server`: 33 tests OK.
  - All in-process servers stopped when their scripts exited. Nothing was written to the repo's `stimuli/study/` or `.preparation/` (`stimuli/` still holds only `source/`).
- NOT_RUN: the full 302/158 suites, the headless browser page drive (it duplicates the packet evidence; R37 owns the avatar), anything on an iPad, Nemo, and the five missing AivisSpeech models.

## My understanding
A researcher-only page, served by its own server on port 8081 with an operator credential, lists the requested voice/style rows against what each local engine reports. It plays three comparison clips per row at one normalised loudness with the Tanuki's mouth driven by a lip-sync track. It records a chosen voice and speed, then renders 12 clips (P00, S01–S09, instruction, encouragement) into `stimuli/study/`. Each clip has a verified track, and a manifest records versions, IDs, speed, durations and hashes. The rendered set is swapped in whole. The experiment server plays only manifest-listed files, which are hash-checked again on the iPad. A researcher must see any missing or changed file before a session starts, and the participant never sees voice choice.

## Findings

### M2-001-R36-F01 — Major — stimulus check runs only at server start; sessions are created over changed or missing files
- Location: `tools/experiment_server.py:556-559` uses `self.cfg["stimuli_problems"]`, which is computed once at `:666` (`check_stimuli` in `make_server`). The cached `cfg["stimuli"]` manifest is used by `/api/op/sessions` (`:479-483`) and `_stimulus` (`:521-538`).
- Requirement: "a missing or hash-failing file is shown to the researcher before the session starts". `DEVELOPMENT_STATUS.md` M2 row also claims the server "refuses a session while any file is missing or changed".
- Evidence (executed, `t3.py`):
  1. Rendered a set and started the server; `check_stimuli` reported `[]`.
  2. Changed 2 bytes of `S03.wav` and deleted `encouragement.track.json`.
  3. `/api/op/sessions` still reported no problems, and `POST /api/op/session` returned **200** with an iPad capability.
  4. The iPad then got 500 for `S03.wav`. `encouragement.track.json` raised an uncaught `FileNotFoundError` at `:535`, so the connection dropped with no response (`RemoteDisconnected`).
- Realistic scenario: the researcher re-renders in Voice Preview, a separate process, while the experiment server is running. `render_study` swaps in new files under the same `stimuli/study` path. The experiment server keeps the old manifest, so the researcher page shows the *old* voice and "no problems", sessions are accepted, and every clip then fails on the iPad. The failure is discovered on the participant device, not by the researcher beforehand.
- Fix:
  1. Call `check_stimuli(stimuli_dir)` inside the `/api/op/session` handler and in `/api/op/sessions`. Store the fresh manifest, or refuse if it differs from the one loaded at startup ("restart the server after re-rendering").
  2. In `_stimulus`, catch `OSError` and return 404/500.
  3. Freeze the manifest per session; this is already done via `relay.create(..., stimuli=...)`, so keep it.
- Verification: add a test that creates the server, tampers with or removes a WAV and a track, then expects 409 from session create, the problem listed by `/api/op/sessions`, and a clean status code (not a dropped connection) from `/stimuli/<missing>`.

### M2-001-R36-F02 — Major — sessions using the study-draft set are recorded as `plan_kind: "allocation"`
- Location: `tools/experiment_server.py:563` `dev=self.cfg["stimuli"].get("kind") == "development-synthetic"` → `:184` `"plan_kind": "development" if dev else "allocation"`.
- Requirement: goal.md §8 says the frozen allocation is separate and versioned, and `validate_plan`'s own docstring says each session "records that its plan is a development plan" until the frozen allocation exists. No allocation exists yet (DEVELOPMENT_STATUS: "allocation table … not received").
- Evidence (executed, `t3.py`): a session created over the voice_lab-rendered set (`kind: study-draft`) with the hand-typed textarea plan was stored and served to the iPad with `"plan_kind": "allocation"`. Before this change the value was always `dev=True`.
- Impact: session records and exports would label hand-typed development plans as the validated allocation. This is a research-record integrity error, and it is exactly the test session the acceptance step asks for.
- Fix: keep `plan_kind` tied to how the plan was supplied. It stays `"development"` until a frozen allocation loader exists, and stimulus kind (`study-draft`) is recorded separately.
- Verification: a server test with a study-draft manifest should assert `plan_kind == "development"` in `session.json` and in `/api/ipad/session`.

### M2-001-R36-F03 — Major — `verify_track` passes a track whose mouth never opens (NaN correlation fails open)
- Location: `voices.py:272` and `:289`. `np.corrcoef` of a constant mouth (all zeros) is NaN, and `NaN < 0.5` is False, so no problem is added. `open_in_silence` is also 0.
- Evidence (executed, `t2.py`, Mao·おちつき 0.9×, S01 audio):

  | Track | Result |
  |---|---|
  | correct | ok, r = 0.70 |
  | **all-closed (2 keys)** | **ok = True, r = nan** |
  | **all-closed (dense keys)** | **ok = True, r = nan** |
  | shifted 0.15 s | rejected (r = 0.38) |
  | shifted 0.3 s | rejected |
  | shifted 0.6 s | rejected |
  | S02 track stretched onto S01 | rejected (r = 0.37) |
  | constant open | rejected |
  | time-reversed | rejected |

- So the check catches wrong, shifted and mismatched tracks without failing good ones, but a dead mouth is certified as "checked" both in the render manifest (`track_verify.ok`) and on the page.
- Fix: treat a non-finite `corr` as a failure (`if not np.isfinite(corr) or corr < 0.5`). Also require some minimum mouth activity during voiced frames, for example a mean opening above 0.2 in voiced frames.
- Verification: add a unit test that a zeroed track and a constant track are rejected.

### M2-001-R36-F04 — Minor — `/api/select` stores any float speed, including NaN, and a NaN selection breaks the page
- Location: `tools/voice_lab.py:115-120` (no range check), `:269`; `voice_lab.js:166` `JSON.parse` of `/api/state`.
- Evidence (executed, `t4.py`): `speed: 9` and `speed: NaN` were both accepted (200), and `selection.json` was written with `"speed": NaN`. Python then emits `NaN` in `/api/state`, which browser `JSON.parse` rejects (reasoning). The page cannot load until the file is deleted by hand. `speed: 9` fails only at render time.
- Fix: validate `0.5 <= speed <= 2.0` and `math.isfinite` in `select`, or reuse the `synthesize` check. Write and serve with `allow_nan=False`.

### M2-001-R36-F05 — Minor — speed field shows an out-of-range value it will not use; preview cache key omits model version and processing settings
- `voice_lab.js:117`: typing 1.6 (above `max=1.5`) leaves 1.6 displayed, but the preview and "Use this voice" silently keep the previous speed. The "Last clip" panel does show the real speed (reasoning). Fix: clamp or reset `inp.value` on reject.
- `voice_lab.py:100`: the cache key includes the engine version but not `model_version`, `LOUDNESS_DBFS` or the track method. After a model update or a `voices.py` change, previews can replay stale audio and stale track checks (reasoning). This affects only audition, not the rendered set. Fix: add `row.get("model_version")` and a processing-version constant to the key.

## Packet questions — other results (no finding)
- Q1:
  - All 9 requested voices are present in `REQUESTED` in the requested order, including "*" expansion, Mao おちつき default 0.90, and NFKC/space-insensitive name matching.
  - IDs are read from `/speakers`.
  - Missing items show "Model not installed" / "Engine not running" and the row is disabled.
  - AivisSpeech works with Nemo absent (executed: a Nemo preview returns 409, AivisSpeech previews work).
  - Exact script wording comes from `texts.json`. P00 buttons are disabled and render is refused while P00/S07–S09 are missing (executed: 409 with the list).
  - The missing texts and models are stated honestly in DEVELOPMENT_STATUS.
- Q2 (executed, `t1.py`/`t3.py`): every one of 20 clips across 10 styles, plus all 12 rendered clips, came out at loudness −20.00 dBFS. Peaks were −2.5 to −4.9 dBFS, so the −1 dBFS peak cap never engaged and nothing clipped. The page and `ipad.js` both connect the source straight to the destination at gain 1. Limit: loudness is unweighted mean power, not perceptual (K-weighted) loudness. That is acceptable for same-engine comparison and should be confirmed by ear on the iPad.
- Q3: the track is built from `decode_wav(pcm16(x))`, the exact bytes saved (`voices.py:307-309`). See F03 for the one false pass.
- Q4 (executed render, 64.5 s, 12 clips, all tracks ok, r = 0.68–0.75):
  - The manifest holds engine version, model UUID/name/version, speaker UUID, style ID, speed, files, durations, SHA-256 of WAV and track, and the texts hash.
  - Rendering goes to `.rendering` and is swapped in, so a failed or partial render leaves the old set intact.
  - `check_stimuli` catches a missing or changed WAV or track and missing roles at load time, but not after start (F01).
- Q5 (executed, `t4.py`): unauthenticated `/api/state` returns 403, a bad Host returns 421, a POST without Origin returns 403, and `/lab/` names are restricted to 24-hex+`.wav` (traversal returns 404). `/stimuli/` now requires the iPad capability or operator credential (anonymous request returns 403). No issue found beyond F01's unhandled `FileNotFoundError`.
- Q6: voice choice exists only in `voice_lab.*` on the separate 8081 server. The experiment server does not route `voice_lab.*`, and the participant iPad receives only the frozen manifest. Nothing in this checkpoint reaches a participant.

## Open research decisions / evidence gaps
- P00, S07–S09 texts and the allocation table are not received, so a real 12-clip render and the acceptance test session cannot run (gate: M2 study set).
- morioki, fumifumi, みちのくあいり, 阿井田 茂, らせつん and VOICEVOX Nemo are not installed. Their catalog rows, Nemo synthesis/track generation and the morioki/fumifumi acceptance step are unverified (gate: M2 acceptance).
- Study-device acceptance (iPad speaker, mouth sync, playback with both engines shut down) needs the device.

## Verdict
**NOT_READY** (NEEDS_FIXES) for M2-001 as scoped. Rendering, loudness and voice-lab access control work as described. However:
- F01: the "refuse a session with a missing or changed file" guarantee holds only at server start.
- F02: study-draft sessions are mislabelled as using the allocation.
- F03: track verification certifies a motionless mouth.

F04–F05 are Minor. This verdict does not cover `experiment/ipad.js` or the avatar files (R37), Nemo, the uninstalled models, or on-device acceptance.
