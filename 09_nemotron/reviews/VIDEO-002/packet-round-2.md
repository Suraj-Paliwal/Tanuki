# Review packet — VIDEO-002 round 2 (R69 fix verification of R68-F01)

- **Reviewer:** `R69`. Report: `reviews/VIDEO-002/goldfish-fix-verification-R69-round-2.md`.
- **Read:** `goldfish-review-R68-round-1.md`, `resolution.md` and `check_question_flow_runs.txt`.
- **Verify R68-F01:** in `experiment/ipad.js`:
  - `camGen`/`camPending`, the `cameraBtn` handler, `closeCamera`, `closeAudio`, `stopCapture`;
  - the participant's Stop (`$('stop').onclick`, `showMic`);
  - `startBreak`, `finishSession`.

  Can a camera still come on, show its self-view or report `camera_on` after a Stop, break or end? Can the cancellation leave the button stuck, or the camera unusable after a legitimate re-enable?
- Also look at the interactions with the Minor fixes: `cameraLabel`, the clearing of `fault`, `video_approval()`, and the tool's assertions.
- **Permissions:** read-only except your report. You may run `python -m pytest -q tests/test_experiment_server.py` and `node --test tests/test_video.mjs tests/test_page_syntax.mjs`. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers, browsers, cameras or microphones.
