# Review packet — E2E-002 (camera and saved video, session setup, allocation, researcher workspace) + R56-F01 recheck

- **Reviewer:** `R57`. Report: `reviews/E2E-002/goldfish-review-R57-round-1.md`.
- **Context:**
  - `decisions.md` D13 (2026-12-06):
    - camera: full (off / preview only, never sent or stored / saved video);
    - recording periods: trials + practice; ratings typed;
    - draft materials loaded and marked.
  - `ui/ux.md` §2 (stop transitions: a Stop closes every capture track, no automatic restart), §3 (camera), §4 (participant page states and indicators), §5 (Setup, Session, Export), §6 (data), §7 (failures).
  - `goal.md` §8 (allocation rules; §14: the controller must not invent the counterbalancing scheme), §9 (operator/iPad authority), §10.

## Scope

1. **Server** (`tools/experiment_server.py`).
   - `validate_setup`: consent confirmation, camera mode, failure policy, participant ID, language.
   - `validate_plan`: practice and position.
   - Video routes: `PUT /api/ipad/video`, `POST /api/ipad/video_finalize`.
     - Refused unless the session saves video.
     - Content-Type checks.
     - Claim checks.
   - `_allocation_session`: a frozen table needs study clips and consent; a candidate makes `allocation-candidate`.
   - Operator notes; `/api/op/export` (summary tables only, inside the data root); the camera state in `report`/`state`.
   - Routes: `video.js` is served.
   - Can the iPad capability reach any operator route? Can video be stored when the camera is off?
2. **Store** (`session_store.py`): `put_video_chunk`, `finalize_video`.
   - Atomicity, resend identity, missing sequence numbers.
   - The extension from the MIME type.
   - Deletion of the pieces only after joining.
3. **iPad** (`experiment/ipad.js`, `ipad.html`, `src/experiment/video.js`).
   - The camera button: its own tap; enabled only after the claim and not during a break.
   - Preview: closed when audio is enabled; self-view hidden during trials.
   - Record mode: a start is refused without a live camera.
   - `AttemptVideo` and the video upload queue (a separate IndexedDB); `finalizeVideo`; recovery after a reload.
   - The failure policy (`stop_trial` faults the attempt; `continue_audio_only` reports it).
   - `closeAudio` closes the camera; `closeAfterStop` closes everything after a Stop.
   - The truthful mic/camera labels.
   - Anything that could record video outside an attempt, or leave a camera open while the page says off?
4. **Allocation** (`allocation.py`, `tools/allocation_report.py`, `config/allocation.json`).
   - Does `check` implement the §8 rules?
   - Is the candidate clearly marked, and never able to make study data?
   - Does `session_plan` put the unscored practice first?
5. **Researcher page** (`experiment/researcher.html`/`.js`).
   - The Setup form, matching `validate_setup`.
   - The health badges: separate states, never one green badge.
   - Notes; export; the score link; XSS (text via `textContent`).
6. **Scoring follow-ups.**
   - `scoring.py` practice exclusion and R56-F02 (unresolved inside the interval).
   - `score_core.js` `pageInterval`/`ruleFourProblems`; `score.js`.
7. **R56-F01 recheck:** `tools/export_results.py` carries `unresolved` into the prefix credit and into `annotations.csv`/`units.csv`.
8. **Evidence:**
   - A full synthetic session was run headless: Edge with `--mute-audio` and Edge's synthetic test camera and microphone, so no real device.
   - Raw output: `validation/e2e_synthetic_session_raw.txt`. Driver: `scratchpad\ws\e2e.mjs`, `srv.py`.
   - You may rerun it on ports 8885–8889 and CDP 9357: copy the scripts and change the ports. Synthetic devices only.
   - Is the record honest about what it shows (Chromium, not Safari on an iPad)?
9. **Tests:** `tests/test_experiment_server.py` (SetupAndVideoTest, WorkspaceTest), `test_allocation.py`, `test_video.mjs`, `test_scoring.py`, `test_score_core.mjs`. Would a revert be caught?

## Rules

- Inspect and report only.
- Scratch goes in `...\scratchpad\r57`.
- A headless browser only with `--mute-audio`, and only Edge's synthetic fake devices (`--use-fake-device-for-media-stream`), never a real microphone or camera.
- Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only. No voice engines.
- Severity:
  - **Blocker/Major:** data recorded without authorization, a capture left open, wrong results, data loss, overstated evidence.
  - **Minor:** the rest.

## Snapshot

| Path | SHA-256 |
|---|---|
| `tools/experiment_server.py` | `126236c5a6a5b8309872c4bfeeffed32f50d1270305a5602990bcf99079ab097` |
| `session_store.py` | `f28b010ca634eb7842f4fae2aa65cba367d0b92f00c46c1ebe52014b87978c13` |
| `experiment/ipad.js` | `109e1be397423d97119c5a1a01a995d1eaf844f987ac698a6efe1a7c57279c15` |
| `experiment/ipad.html` | `9043e38f60c9dd464d036b5d073b43988f39c7b9f0786eca0be362cc22b134cf` |
| `src/experiment/video.js` | `b366e3ed1a25b2e8057b5957b000241df410ea3b01aa07a5956bcf0d86bee837` |
| `allocation.py` | `95bc05801e3764acc5b3c1b359c58efce1e1c337e321961fb9c9902cf1c65231` |
| `tools/allocation_report.py` | `e5fb4e3410fc5a5c9884a0ddd3d1d6b44e2ab83b3662fe79b9a1f8ba26befe0f` |
| `config/allocation.json` | `349d43ad71738adef8e55205b3c22b4038482fe41438ef8c2ef7e19b0edf3b51` |
| `experiment/researcher.html` | `1d5c3b7831ba4194d7e5462169809575a48907166cda9d3ac0ef49322e119d00` |
| `experiment/researcher.js` | `55b159699125d58ad605f0556382db8f1fc2bb97df339dd641ba3eec81f8b76c` |
| `scoring.py` | `3089aeb889f95e7139eebd1bb6a62bd99a20a645f31488ff38ec525e195a65bf` |
| `tools/export_results.py` | `1b0f2d412277ca5298816fd9de51cd7262219a2a69e4d740f82d88cef2ec5f53` |
| `experiment/score_core.js` | `52b1b63bc389da52e0ed5affe1e4a70017e39e721354208b51587dfcb0d6cf38` |
| `experiment/score.js` | `2b7d00f406b11cede49d9f0f9b62cc52747c4fb40e9c598940a674545767c0ec` |
| `tools/check_materials.py` | `47344de83af27ea2d8a543ea6fc349052f8a313bec4e964e371c231f90d1808d` |
| `tests/test_experiment_server.py` | `6537840b7ebfeb2cab8a9fcfe9189e274fd208a66e2f7d39be84669680f962bc` |
| `tests/test_allocation.py` | `6ab41603d83aaf3c0dedac8fcf0b970522c10729f1db930e83d1c421873fff07` |
| `tests/test_video.mjs` | `57a4cd0cc26c1da2650d73e0f0bf76ad16fac5d4e4358bf1235b10ad023b36ff` |
| `tests/test_scoring.py` | `4338eb46d2d8561e333682b3fd66bfdb5d3a83ed75996a5a246c7699dc3a509d` |
| `tests/test_score_core.mjs` | `67714d51e3b09b82fd3fe1babbae626cacad9c4f550b71e14654bc6cfee5fdef` |
| `validation/e2e_synthetic_session_raw.txt` | `2af35139a14b931dff5dfd525572ccadd559518d35d9936c00e0d1fc7a05d726` |
