# VIDEO-002 — resolution of R68 (round 1)

R68 (fresh Goldfish, critic stage) returned **NEEDS_FIXES**: 1 Major, 5 Minor (`goldfish-review-R68-round-1.md`). The Major went to fix verification (R69); the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 Major | The camera tap now has a generation counter (`camGen`), which `closeCamera` increments, so every Stop, break and end (`closeAudio`) cancels a tap still waiting for the camera, for example on Safari's permission prompt. A camera that arrives after that is stopped at once: it never becomes `cam.stream`, never shows the self-view, never reports `camera_on`. A pending tap counts as something to close for `stopCapture` and the participant's Stop. The browser check holds a camera request back for 3 s, sends a researcher Stop, and asserts no live video track, no self-view and `camera.on` false. **Mutation check:** with the cancellation disabled, that assertion fails (`{"live":1,"preview":true}`). |
| F02 | `cameraLabel` puts recording first, so it shows ● 録画中 even after an earlier fault. A new story's recorder clears `cam.fault`, and the server clears `camera.fault` on a `trial_started` with `video_recording`. Tests in `test_video.mjs` and `WorkspaceTest`. |
| F03 | `video_approval()` counts as approved only when `approved` is true, `consent_versions` is a non-empty list of version names (a string would become a substring test) and `approved_by`/`approved_at` are filled in. Otherwise it returns not approved, with the problem, which the researcher page shows. `validate_setup` checks the same. Test: string versions, a null approver, an empty date and an empty list are each refused; reading from a file is tested. |
| F04 | The participant's 実験をやめる is enabled when only the camera is on, or while it is being turned on, and closes it (asserted in the browser check). |
| F05 | `tools/check_question_flow.mjs` now asserts (PASS/FAIL, and the run fails): the refusal codes; ● 録画中 during a story; the camera off after the participant's Stop and after End session; no camera request in a camera-off session; one complete `video.json` per attempt in video mode and none otherwise. The outputs, with the script's hash, are in `check_question_flow_runs.txt`. |
| F06 | `goal.md`, `DEVELOPMENT_PLAN.md` and `ui/ux.md` carry a dated D15 amendment note: camera-off holds for sessions without the video consent. The `retention_report.py` docstring is updated. |

Tests: 491 Python pass; every `tests/*.mjs` passes.

## Round 2 (R69 fix verification)

R69 results:
- **R68-F01:** FIXED.
- **Verdict:** PASS_FOR_SCOPE, with no new findings.

R69 also noted a narrow gap, without raising it as a finding: a camera tap made while a Stop waits for the last story to be stored could come on and be closed a few seconds later. It is now closed: a `stopping` flag is set from the moment a Stop is applied until capture has closed. A camera tap in that window is refused, and a camera arriving in it is stopped at once.

**Re-runs after that change:**
- `--video`: one run ended its second story with a FAULT right after the start (practice and its video were complete). Two further runs passed all 9 assertions.
- Camera-off run: passed all 6 assertions.

The intermittent fault fits the `capture_rewind` seen before in headless Edge, only while video records (validation/e2e_synthetic_session.md), but its kind was not captured in that run. It was not seen on the iPad. Watch for it in the iPad run.
