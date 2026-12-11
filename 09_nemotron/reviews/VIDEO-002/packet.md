# Review packet — VIDEO-002 (saved video restored as optional, gated by consent and approval)

- **Reviewer:** `R68`. Report: `reviews/VIDEO-002/goldfish-review-R68-round-1.md`.
- **Context:** decisions.md D15, SETUP.md §4b. The earlier camera implementation (reviewed in E2E-002, R57–R59) was removed on 2026-12-09 and has been restored from `git show f030586^` and adapted. It was not merely copied: compare with that version where useful.

## Scope

1. **`tools/experiment_server.py`:**
   - `video_approval`, `validate_setup`: camera off/record, the separate video consent, the failure policy, and the study-session gate on `config/video_approval.json` with the consent version.
   - Restored: the video routes (`PUT /api/ipad/video`, `POST /api/ipad/video_finalize`), `_camera`/`_issued`/`video_chunk`/`video_finalize`, camera state in `report`/`state`, `STATE_REPORTS`.

   Can a study session record video without the approval and the participant's consent? Can a session without the consent store video by any route? Is the iPad capability limited as before?
2. **`session_store.py`:** restored `put_video_chunk`/`finalize_video` and the constants, with retention now a rule (`VIDEO_RETENTION_RULE`, `keep_until: null`). Also `tools/retention_report.py`.
3. **`experiment/ipad.js`, `ipad.html`, `src/experiment/video.js`:** the camera restored into the question-based page.
   - The camera tap.
   - Record mode requires the camera before the microphone.
   - `startAttempt` with `AttemptVideo`; `finalize`/`finalizeVideo`.
   - `closeAudio`→`closeCamera`.
   - Breaks and end.
   - `recoverVideo`.
   - The Japanese `cameraLabel`.
   - The preview shown only in setup.

   Interactions with the newer code: the microphone check stage, the cancellation of the enable flow (R61-F01), Stop between stories, `startAttempt`'s try/catch. Anything that could record video outside a story, keep the camera on while the page says off, or leave the server's `active` stuck?
4. **`experiment/researcher.html` / `researcher.js`:** the video consent tick, camera mode, failure policy, the approval note, and the camera/video health badges.
5. **Tests:** `tests/test_experiment_server.py` (`SetupTest`, `WorkspaceTest`), `tests/test_video.mjs`, and `tools/check_question_flow.mjs --video`.

## Evidence

- 490 Python pass; every `tests/*.mjs` passes.
- The `--video` headless run, with Edge's fake camera:
  - the camera tap;
  - ● 録画中 during stories;
  - one complete MP4 per story (`video.json` complete);
  - a Stop closes the camera;
  - no page exceptions.

## Permissions

Read-only except your report. You may run `python -m pytest -q tests/test_experiment_server.py` and `node --test tests/test_video.mjs tests/test_page_syntax.mjs`. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers, browsers, cameras or microphones.
