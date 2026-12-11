# Goldfish review — VIDEO-002 / critic / R68 / round 1

## Provenance and scope
- **Fresh context:** yes. I was started as a separate subagent with no development-chat history. I read only the packet, the project instructions (AGENTS.md, reviewers/GOLDFISH.md, EGM_WORKFLOW.md §5), decisions.md D15, SETUP.md §4b, and the code and tests listed below. I did not see other reviewers' reports.
- **Snapshot:** packet `reviews/VIDEO-002/packet.md`. It gives no hash manifest or base commit. HEAD is `2c3273d`, and the reviewed files are uncommitted or untracked changes on top of it. At the start of the review I recorded sha256 hashes of the 12 scoped files (`experiment_server.py` ed848565…, `session_store.py` 615e4213…, `ipad.js` fba504fb…, `ipad.html` ee9ea6ac…, `video.js` cda42ee8…, `researcher.js` ee7e6922…, `researcher.html` 90e39eb3…, `test_video.mjs` e1707284…, `test_experiment_server.py` 98e92942…, `check_question_flow.mjs` 4f1e19a8…, `retention_report.py` f1f0c1ec…, `video_approval.json` 50c56361…) and checked them again at the end. **Unchanged.** No file in the folder was newer than the packet.
- **Stage/lenses:** critic. Lenses: consent and approval gating of video; capture truthfulness; interactions with the question-study code; operator/iPad authority; test adequacy. Readiness question (from the packet): can video be recorded or stored without approval or consent, can the camera be on or recording while the page says otherwise, and can the server's `active` be left stuck?
- **Files inspected:** `tools/experiment_server.py` (validate_setup, video_approval, Relay.create/action/report/_stale/video_chunk/_issued/video_finalize/finalize, do_GET/do_POST/do_PUT, _allocation_session), `session_store.py` (put_video_chunk, finalize_video, constants), `tools/retention_report.py`, `experiment/ipad.js` (whole camera, attempt, finalize, Stop, break, end, enable, mic-check, boot and recovery paths), `experiment/ipad.html` (camera elements and stage CSS), `src/experiment/video.js`, `experiment/researcher.js`/`.html` (setup form, approval note, badges), `tests/test_video.mjs`, `tests/test_experiment_server.py` (SetupTest, WorkspaceTest), `tools/check_question_flow.mjs`, `config/video_approval.json`, `allocation.py` plan_kind, the camera sections of `goal.md`, `DEVELOPMENT_PLAN.md` and `ui/ux.md`, `DEVELOPMENT_STATUS.md` next action. For comparison: `git show f030586^:09_nemotron/experiment/ipad.js` (the earlier camera tap handler).
- **Executed (permitted):**
  - `python -m pytest -q tests/test_experiment_server.py`: **57 passed** (48.5 s). It uses an in-process test server on a temporary directory, as the packet permits.
  - `node --test tests/test_video.mjs tests/test_page_syntax.mjs`: **6 passed, 0 failed**.
- **NOT_RUN:** `tools/check_question_flow.mjs --video` (it starts a server and a browser), the full 490-test Python suite, and any iPad run. I did not open `C:\Users\suraj\tanuki-data`.

## My understanding
Saved video is optional for each participant. It is a separate consent item, unticked by default. A session saves video only when its setup chose camera mode "record" with the video consent ticked and a failure policy chosen in advance. A study session (frozen allocation) also needs `config/video_approval.json` to be approved for that session's consent-form version. Until then, only development or candidate sessions, which are never study data, can record. The server must refuse every video upload and finalisation for a session not in "record" mode, and for attempts it never issued. On the iPad, the camera opens only by its own tap and before the microphone. It records one file per story while the story runs, and its indicator must always say truthfully whether the camera is on and whether it is recording. Every Stop, break and session end must close the camera together with the microphone. The camera must never be left open while the page or the researcher page says it is off.

## Findings

### VIDEO-002-R68-F01 — Major — a camera tap still in progress is not cancelled by a break, the end of the session or a Stop
- **Where:** `experiment/ipad.js`, `$('cameraBtn').onclick` (about lines 1033–1057), together with `closeAudio` (about 665), `startBreak` (about 693), `finishSession` (about 719) and `stopCapture` (about 683).
- **Requirement:**
  - Capture truthfulness: "Break: devices actually closed before this message appears" and "Finished: Recording/camera off" (ui/ux.md §4 table; D15 restores ux.md's camera behaviour).
  - DEVELOPMENT_PLAN.md: "Break/finished screens show recording off only after tracks close".
  - The packet asks whether the camera can be kept on while the page says off.
- **Evidence:** the tap handler checks `finished || onBreak` only before `await navigator.mediaDevices.getUserMedia(...)`. After the await it does not check them again, and it has no generation counter. The enable flow got one for R61-F01 (`enableGen`/`alive()`); the camera tap did not. `closeAudio()` calls `closeCamera()`, which can stop only a stream that already exists in `cam.stream`. The earlier version (`f030586^`, line 815 on) had the same gap, so the restoration carried it over. That version closed a late stream only for the old "preview" mode (`preview_ends_at_session_start`).
- **Failure case (break or end):**
  1. In a record session the researcher (or participant) taps カメラをオンにする. Safari shows its camera permission prompt, so `getUserMedia` stays pending.
  2. The researcher presses Break, or End session. A break and an end need only `active is None`, not `ipad_ready`.
  3. `startBreak`/`finishSession` run `closeAudio()`, which finds `cam.stream === null` and does nothing to the camera. The page reports `break_shown`/`session_finished` and shows "Break. The microphone is off." or "Session finished. The microphone and camera are off."
  4. The permission is then granted. `getUserMedia` resolves, `cam.stream` is set and the preview is attached. `reportReliably({kind:'camera_on'})` is sent with a higher `seq`, so the server sets `camera.on = true`.
  5. During a break the stage is `''`, so the setup card, and with it the self-view `#preview`, is visible during the break. After the end, the camera stays on until the tab closes. The researcher page's header reads "Session ended: the iPad has closed its microphone and camera" (`researcher.js:95`), which contradicts its own camera badge.
- **Failure case (Stop):** a researcher Stop while the tap is pending reaches `stopCapture`. `!stream && !cam.stream && !enablingAudio` is true, so the Stop does nothing, and the camera comes on afterwards.
- **Limits:** no recording starts, because a story still needs the microphone re-enable and the server's `ipad_ready`. This is a camera that is on while the iPad and the researcher's text say it is off, and a self-view during a break.
- **Fix:**
  - Add a `camGen` counter. `closeCamera()`/`closeAudio()`, `startBreak` and `finishSession` increment it.
  - After `getUserMedia` resolves, if the counter changed or `onBreak || finished` is now true, stop the new tracks, do not set `cam.stream` and do not report `camera_on`. Optionally report `camera_off` with reason `cancelled_by_stop`.
  - Let `stopCapture` also count a pending camera tap as "something to close".
- **Verification:** in the headless flow, wrap `getUserMedia` (the script already wraps it) to delay a video request by about 3 s. Tap the camera, send `break_start` (and in another run `end_session` and `stop`), wait for the delay, then assert:
  - every video track is `readyState === 'ended'` or `cam.stream === null`;
  - `#preview` is hidden;
  - `/api/op/state` shows `camera.on === false`.
- **Scope blocked:** the claim "every Stop/break/end closes the camera".

### VIDEO-002-R68-F02 — Minor — after a video fault, the iPad shows カメラ：エラー instead of ● 録画中 while a later story records
- **Where:** `src/experiment/video.js` `cameraLabel` (checks `fault` before `recording`); `experiment/ipad.js` `videoFault` sets `cam.fault`, and only a successful camera tap clears it (line 1040).
- **Requirement:** the iPad indicator must say what the camera does (D15: "plain-Japanese indicator (カメラ オン, ● 録画中)"); ux.md §5: "Display ... camera track, video recording ... as separate states".
- **Evidence and failure case:**
  1. A fault that leaves the camera track live ends recording during story N. Examples: `recorder_error: …` or `video_storage_write_failed` under `continue_audio_only`, or the same under `stop_trial`.
  2. For story N+1, `startAttemptInner` sees a live track and starts a new `AttemptVideo`, which records.
  3. `videoRecording()` is now true, but `cameraLabel('record', {on:true, recording:true, fault:'recorder_error…'})` returns `'カメラ：エラー'`. The pill gets class `rec` (red), but its text does not say 録画中.
  4. On the server, `trial_started` sets `recording = true` without clearing `camera.fault`. The researcher sees both badges, but the participant-facing label does not say that video is being recorded.
- **Fix:** clear `cam.fault` when a new attempt's recorder starts successfully, or make `cameraLabel` return `'● 録画中'` whenever `recording` is true. Clear the server's `camera.fault` on a `trial_started` with `video_recording: true`.
- **Verification:** add a `cameraLabel('record', {on:true, recording:true, fault:'x'})` case to `test_video.mjs` (expect 録画中). Add a server test: `video_fault`, then `trial_started` with `video_recording: true`, then expect state `camera.fault` to be null.

### VIDEO-002-R68-F03 — Minor — the approval check accepts a malformed or incomplete approval record
- **Where:** `tools/experiment_server.py` `validate_setup`, about line 249: `consent["version"] in (ap.get("consent_versions") or [])`.
- **Requirement:** D15 and SETUP.md §4b: study video only when the amended protocol is approved, with `approved_by`/`approved_at` filled in and the consent versions that include the video item listed.
- **Evidence:**
  - If the researcher writes `"consent_versions": "v2-video"` (a string, not a list), `in` becomes a substring test. A study session whose consent version is `"v2"`, `"v"` or `"video"` would then pass. That could be the pre-amendment form without the video item.
  - `approved: true` with `approved_by`/`approved_at` left `null` is also accepted. The session then records `camera.approval = {approved_by: null, approved_at: null}`.
  - `video_approval()` validates only that the file is a JSON object.
- **Fix:** in `video_approval()` (or the gate), require `consent_versions` to be a list of non-empty strings and require non-empty `approved_by`/`approved_at` when `approved` is true. Otherwise treat the file as not approved, and say why on the researcher page.
- **Verification:**
  - Unit cases: a `consent_versions` string with a version that is its substring, and `approved: true` with a null approver. Both must raise.
  - An integration test that goes through `/api/op/session` with `use_allocation` and a frozen table, with `VIDEO_APPROVAL` pointed at a temporary file. The existing tests inject `approval=` directly and never exercise the file-reading path.

### VIDEO-002-R68-F04 — Minor — the participant's Stop is unavailable while only the camera is on
- **Where:** `experiment/ipad.js` `showMic()` (`$('stop').disabled = finished || !(stream || attempt…)`) and `$('stop').onclick` (`if (!stream) return;` between trials).
- **Requirement:** participant authority over capture. DEVELOPMENT_PLAN: "実験をやめる works whenever there is something to stop". ux.md §2: a participant or researcher Stop closes "all capture tracks", the camera preview included.
- **Evidence:** in record mode the camera must be turned on before the microphone. Between the camera tap and "Turn on microphone and sound", the camera and the self-view are on, but `stream` is null, so the participant's Stop button is disabled and its handler returns. Only a researcher Stop (`stopCapture`, which does check `cam.stream`) or closing the tab turns the camera off.
- **Fix:** treat `cam.stream` as something to stop. Enable the button when `cam.stream` is set (and call `showMic()`, or a shared update, from `showCamera()`), and let the between-trials branch close the camera when only the camera is open.
- **Verification:** headless: tap the camera only, assert that Stop is enabled, click it, and assert that `camera.on` is false and the tracks have ended.

### VIDEO-002-R68-F05 — Minor — the packet's video evidence cannot be reproduced by the committed check, and the iPad camera lifecycle has no assertions
- **Where:** `tools/check_question_flow.mjs` (the `--video` branch); packet "Evidence"; DEVELOPMENT_STATUS.md next action.
- **Requirement:** EGM evidence must be reproducible with file identity. "A screenshot does not prove cancellation."
- **Evidence:**
  - The packet claims "● 録画中 during stories" and "a Stop closes the camera".
  - The script reads the camera pill only before and right after the camera tap. `ui()` returns the microphone pill (`● 録音中`), not `#cam`. After Stops it waits only on `mic_open`, never on `camera.on`.
  - Most checks are printed with `say()` and not asserted. The run fails only on an exception or a page exception. For example, it does not check that "record without video consent refused" returned 400, or that the non-video run made no video `getUserMedia` call.
  - No output from the `--video` run is kept in `reviews/VIDEO-002/` or `validation/`.
  - No automated test covers the iPad's camera close on break, end or Stop, which is where F01 sits.
- **Fix:**
  - In `--video`: assert `#cam` reads `● 録画中` during each story, assert `camera.on === false` and the preview hidden after each Stop, break and end, and assert one `video.json` with `complete: true` per attempt.
  - In the non-video run: assert that no `getUserMedia` call contains `video`.
  - Assert the refusal status codes.
  - Save the output with the packet.
- **Verification:** the stored output shows each assertion, with the script hash.

### VIDEO-002-R68-F06 — Minor — the requirement documents still say "camera off" and conflict with D15
- **Where:**
  - `goal.md` line 3 migration notice: "Study profile: … camera off".
  - `DEVELOPMENT_PLAN.md` line 16 ("Camera off throughout this study: no permission request, preview or saved video"), line 63 ("Camera controls are absent from this study's UI"), line 83 ("Enforce camera-off … on both client and server") and line 87 ("camera never opens").
  - `ui/ux.md` line 7.
  - `tools/retention_report.py` docstring ("5-year retention; decisions.md D13").
- **Requirement:** AGENTS.md: "Conflicts must be recorded and resolved, not hidden by weakening acceptance criteria"; goal.md and DEVELOPMENT_PLAN.md are the requirement sources.
- **Evidence:** D15 records the researcher's decision, but neither goal.md nor DEVELOPMENT_PLAN.md is modified in this snapshot (git status). A fresh implementer or reviewer reading the governing plan would treat the restored camera as a defect, or remove it again.
- **Fix:** amend the goal.md notice and the DEVELOPMENT_PLAN.md lines to say "camera off unless the session chose optional saved video under D15". Keep "camera never opens" as the requirement for camera-off sessions. Update the retention_report docstring.
- **Verification:** a documentation consistency read, for example `grep -n -i "camera off\|camera never" goal.md DEVELOPMENT_PLAN.md ui/ux.md`.

### Checked and found sound (no finding)
- **Server gating:** "record" is refused without `consent.video`, without a failure policy, and in a study session without the approval for that consent version. Every video PUT and finalize checks the claim, the session's `mode == "record"` (403 otherwise) and `_issued`. `put_video_chunk` refuses after `video.json` exists. The type allowlist and the 16 MB per-piece limit hold. I found no other route that stores video. Export is media-free. Replay video is operator-only.
- **Camera-off sessions:** the iPad never requests video. `cameraBtn` returns early, and `AttemptVideo` exists only in record mode. The iPad derives its mode from the server's setup, not from anything local.
- **Allocation-candidate sessions** are created with `dev=True`, so they can record before approval. This matches D15 and SETUP.md ("never count as study data"). I note it, but it is not a defect.
- **Record mode:** the microphone requires the camera first. `startAttemptInner` refuses a story without a live camera before `attempt = a`. A recorder failure at start is held until the runner starts, and then the policy is applied. `finalize` stops the video, and `closeAfterStop` closes the camera after the attempt is stored.
- **Indicator during the tail:** `● 録画中` stays true during the 0.5 s tail, which is accurate.
- **Self-view:** hidden in stage `ready`, so it is not shown during stories.
- **Server `active`:** the camera refusal uses the existing `start_refused` path. If that single report were lost, `active` stays set until a Stop clears it through `stop_without_running_trial`. Other refusals already share this pattern, so it is not new here.

## Open research decisions / evidence gaps
- **Approval:** `config/video_approval.json` is `approved: false`. Study video stays gated on the amended protocol and consent wording (research-owned; D15 "Not decided"). This gates study use of video, not synthetic development.
- **Access and analysis:** who may view the video, and how participants who decline video are handled in analysis, are undecided (D15). This gates the study release.
- **Withdrawal:** a Stop given for withdrawal or distress keeps the video recording for the 0.5 s tail, the same as the audio. Whether video after a withdrawal Stop must be discarded or kept is a protocol question for the amended consent.
- **iPad evidence:** there is no iPad run. MP4 recording on Safari, the effect on timing, storage growth and the audio/video offset have not been measured (ux.md §3). This gates the readiness of real sessions with video.

## Verdict
**NEEDS_FIXES**

Scope: the server's consent and approval gate, the video routes and storage, the restored iPad camera flow and its interactions with the question-study code, the researcher setup and badges, and the listed tests, at the snapshot hashed above.

- **Privacy gate:** I found no route by which a session without the video consent, or a study session without approval, can store video. The approval-file robustness gap (F03) is the exception.
- **Major (F01):** a pending camera tap survives a break, an end or a Stop. The camera is then on (and the self-view visible during a break) while the iPad and the researcher page say it is off. This should be fixed and covered by an assertion before the checkpoint passes.
- **Minor:** F02–F06 can be fixed without a re-review, per the project's review cadence.

This verdict does not cover:
- the replay page's video handling;
- the `--video` headless run, which I did not run;
- any behaviour on the iPad or Safari;
- participant-use approval.
