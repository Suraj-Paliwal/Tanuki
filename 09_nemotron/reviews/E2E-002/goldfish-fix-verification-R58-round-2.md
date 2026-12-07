# Goldfish fix verification — E2E-002 / round 2 / R58

## Provenance and scope
- **Fresh context:** yes. I am a separate subagent with no development-chat history. I read `packet-round-2.md`, `goldfish-review-R57-round-1.md`, `resolution.md` and the round-1 `packet.md`, and then the sources the packet names.
- **Snapshot:** all 6 SHA-256 values in `packet-round-2.md` matched the working tree at the start and at the end of the review. Status: **unchanged**.
- **Scope:**
  - R57-F01: `experiment/ipad.js` `finalize`, `closeAfterStop`, `startBreak` and `finishSession`.
  - R57-F02: the iPad's `ready` and the server's `ipad_ready`.
  - `reportReliably`.
  - The held video fault (R57-F04).
  - Whether a Stop can still race the deferred start (`afterTail`).
- **Executed.** Scratch is in `...\scratchpad\r58`.
  - **Server:** `r58\srv.py`, a copy of the R57 driver's server re-ported to 8890. It used a temporary data root under `r58\run`.
  - **Driver:** `r58\probe.mjs`, built from the R57 probe.
    - Headless Edge 158 on CDP port 9358, with `--mute-audio`, `--use-fake-device-for-media-stream` and `--use-fake-ui-for-media-stream`. No real device.
    - Record mode. The policy was `continue_audio_only`, except in F, which used `stop_trial`.
    - The probe can see the page's `getUserMedia` streams.
    - It can block iPad requests of a named event kind, or to a named URL, to simulate a lost or delayed request.
    - Outputs are in `r58\{A,A2,B,B2,C1,D,E,F,G,H}.txt`.
  - **Tests:**
    - `python -m unittest tests.test_experiment_server`: 43 tests, OK.
    - `python tests/test_experiment_server.py` run directly: 43 tests, OK, so R57-F12's direct-run gap is closed.
    - `node --test tests/test_video.mjs`: 4 pass.
  - **Cleanup:** I stopped every process I started. Afterwards no python, msedge or node process had `r58` in its command line, and nothing was listening on 8890 or 9358.
- **NOT_RUN:**
  - Safari or iPadOS, any real device, and TLS;
  - the full Python and JS suites (only the suites above);
  - a real network outage with a re-enable inside `reportReliably`'s back-off window. Probe E forces that ordering instead.

## R57-F01 — FIXED
- **Code:**
  - `finalize` (`ipad.js:479-499`) stops the recorder, flushes the chunker, and waits for the detector feed (2 s or less) and for the recorder stop (3 s or less).
  - It then sets `a.released` and, after a Stop, calls `closeAfterStop` (`:499`). This happens before the upload loop (`:501`).
  - `closeAfterStop` → `closeAudio` → `closeCamera` waits for nothing on the network. Its reports go out through `reportReliably`, which is not awaited.
  - `startBreak` (`:583`) and `finishSession` (`:607`) wait only for `released || done`.
- **Probe A (participant Stop with the iPad offline):**
  - Microphone and camera tracks were **ended by 0.5 s** after the Stop, and stayed ended at 1, 2, 3, 4, 6, 10 and 20 s.
  - The camera pill read "Camera off", and the re-enable button was available.
  - Once back online, the audio was `upload_complete:true, recording_continuous:true` (3 chunks) and the video `complete:true`.
  - The server then showed `ipad_ready=false`, `mic_open=false` and the camera off, and refused a Start.
- **Probe H (uploads blocked, control reachable):**
  - A break was confirmed 0.67 s after `break_start`, with the tracks ended. An End session was confirmed 0.67 s after `end_session`.
  - Neither waited for the held uploads. Once the uploads were released, both attempts' audio and video arrived complete.

## R57-F02 — FIXED
- **Code:**
  - On the iPad, both Stop paths set `ready = false` (`ipad.js:644`, `:703`), and `startAttempt` refuses on that before it would defer (`:324` comes before `:333`).
  - On the server, `ipad_ready = False` is set on a `stop` action (`experiment_server.py:334`), on `participant_stop` (`:471`) and on `capture_closed_after_stop` (`:500`).
- **Probe B (researcher Stop, reason withdrawal, then a Start every 50 ms for 6 s):**
  - All 98 Starts were refused with "the iPad has not enabled audio yet".
  - The tracks ended.
  - After the re-enable (camera, then microphone), t2 was accepted and started.
- **Probe B2 (participant Stop with the `participant_stop` report held back):**
  - The server had `ipad_ready=true` and **accepted** a Start for t2 19 ms after the terminal report.
  - The iPad refused it ("audio not enabled"); the server noted "not run" and cleared `active`.
  - The tracks ended. The iPad-side guard therefore works without the server's.
- **Test:** `StopAndEndTest.test_a_start_right_after_a_stop_...` guards `:334`. A revert of `:471` (participant Stop) is not caught by any test; see R58-F04.

## Other checks
- **`reportReliably` (`ipad.js:193-200`):**
  - **Can it block anything?** No. Every call site sends it and moves on without waiting (`:175`, `:572`, `:587`, `:611`, `:705`).
  - **Can it loop forever?** Yes, at one request per 5 s at most. It stops on a 400, or when the server says another page controls the session. It does not stop on a 403 or 404, a 5xx, or a network that stays down.
    - Sessions live only in the server's memory, so after a server restart every pending report retries for as long as the page stays open.
    - The long-poll does the same, so I did not raise this as a separate defect.
  - **Its real defect is ordering.** A retried report can arrive after a later state report (R58-F02).
- **Held video fault (R57-F04): applied.** In probes F and G the recorder refused to start.
  - In both, `video_fault` was reported with the policy, and the iPad pill read "Camera fault".
  - **`stop_trial`:** the attempt became a `FAULT` terminal at once, and `video.json` recorded `complete:false`.
  - **`continue_audio_only`:** the trial ran audio-only.
  - **Residual:** the server's `camera.recording` stayed `true` in both. See R58-F03.
  - **Observation, not a finding:** under `stop_trial`, a recorder that refuses at the start consumes the trial (`done: FAULT`). Re-running it then needs a protocol decision, whereas a missing camera gives `start_refused`, which does not consume the trial. That is a design choice to record.
- **Stop against the deferred start: it still races** (R58-F01).

## Findings

### E2E-002-R58-F01 — Major — a Stop that does not match the iPad's current running attempt is ignored. A deferred start then runs and records; a Stop just after the trial ends leaves capture open and the session stuck
- **Where:**
  - `experiment/ipad.js:633-636`: `applyAction` ignores a `stop` unless `attempt.attempt_id === act.attempt_id` and the attempt is not terminal.
  - `:333`: the deferral to `afterTail`.
  - `:489`: the deferred start runs.
  - `tools/experiment_server.py:327-334`: the server accepts the Stop for its `active` attempt and sets `ipad_ready=False`.
- **Requirement:** ui/ux.md §2: a Stop immediately stops and closes every capture track, with no restart.
- **Scenario 1, probe C (deferred start):**
  - t1 ended (a page fault). A Start for t2 was accepted and deferred during t1's 0.5 s tail. A researcher Stop (withdrawal) reached the iPad 11 ms later.
  - The iPad reported `stop_ignored` ("no matching active attempt"). 0.5 s later `afterTail` started t2 anyway, because `ready` was still true.
  - t2 recorded audio chunks and video pieces (`run/data/R58-C-1/trials/t2/a002/{chunks,video}`), with the pills reading "● 録音中" / "● 録画中".
  - It was still recording 8 s later. The researcher page showed no note about the ignored Stop.
  - **Window:** from t1's terminal to its tail completing: 0.5 s plus the detector drain, 2 s at most.
- **Scenario 2, probe D (Stop after the iPad's attempt ended, before the server knew):**
  - The iPad's attempt ended (a fault) and its plain `trial_terminal` report was lost. This is realistic for a `control_connection_lost` fault, which happens exactly when reports fail.
  - A researcher Stop (distress) was accepted, and the server set `ipad_ready=false`. The iPad ignored the Stop, so the microphone and camera **stayed live**.
  - Once finalize cleared `active`:
    - the iPad said "Recording saved on the server. Waiting for the researcher.", with its re-enable control hidden;
    - the server refused every Start ("the iPad has not enabled audio yet");
    - the researcher page asked the researcher to tap "Turn on microphone and sound" on the iPad, but that control is not visible there.
  - It was unchanged 10 s later. The only way out is a break or a reload.
  - The same state follows Scenario 1 once t2 ends.
- **Fix:**
  - On the iPad, treat every `stop` action as a Stop:
    - set `ready = false`;
    - if a deferred start is pending for `act.attempt_id`, cancel it (`attempt.afterTail = null`) and report `start_refused`/`stop_applied`;
    - if the attempt with that id has already ended, set `stoppedBy` when it is not yet `released`, or call `closeAfterStop` at once when it is.
  - Report `stop_applied` in every one of these cases, so the server and the iPad agree.
- **Verification:**
  - Rerun probes C and D: t2 must not start, the tracks must end, and the re-enable must be offered.
  - Add a server-side or page-level test for the deferred-start Stop.

### E2E-002-R58-F02 — Minor — state reports can arrive out of order, so the researcher page can show the microphone off while it is on, and Starts can be refused
- **Where:**
  - `ipad.js:193-200`: `reportReliably` retries with back-off up to 5 s.
  - `:758`: `audio_enabled` and `camera_on` (`:798`) are sent once, with plain `report`.
  - `experiment_server.py:461-500`: the server applies each report as it arrives, with no sequence number.
- **Scenario, probe E (the ordering was forced by holding back one report):**
  1. The `capture_closed_after_stop` report was still retrying after a Stop while the iPad re-enabled.
  2. `audio_enabled` arrived first: `ipad_ready=true`, `mic_open=true`.
  3. The held report then arrived, giving `ipad_ready=false`, `mic_open=false` and the camera off.
  4. Meanwhile, on the iPad, the microphone and camera were live, the re-enable control was disabled, and the status said "Ready".
  5. The server refused Starts. The badges read "Microphone: off" and "Camera: off", which was false.
- **In the field:** a Stop while offline (the R57-F01 case), followed by a re-enable inside the back-off window after the network returns. A late `participant_stop` or `camera_off` does the same.
- **Second path:** a lost `audio_enabled` leaves the server not ready while the iPad says "Ready". There is no retry.
- **Fix:**
  - Put a page-local sequence number (or a capture epoch) on the iPad's state reports, and make the server ignore older state transitions.
  - Send `audio_enabled` and `camera_on` with `reportReliably` too.

### E2E-002-R58-F03 — Minor — the server's "Video: recording" stays true after a held video fault (part of R57-F05, not addressed)
- **Where:** `experiment_server.py:492-493`. `trial_started` sets `recording = (record mode and camera on)`, even after a `video_fault` for the same attempt. On the iPad, `video_fault` (`ipad.js:367` → `:432`) is sent before `trial_started` (`:381`).
- **Evidence (probes F and G):** the server showed `camera.recording=true` alongside `fault=recorder_start…`, so the researcher page shows "Camera: fault" and "Video: recording" at the same time.
  - In F (`stop_trial`), the flag stayed true after the trial had already faulted. `trial_started` arrived after `trial_terminal`.
  - In D, a lost `trial_terminal` also left it true, because the finalize path (`:584-589`) does not clear it.
- **Fix:**
  - Do not set `recording` when the attempt already has a `video_fault`, or when the attempt is not active.
  - Clear it in `finalize` when that call closes the attempt.

### E2E-002-R58-F04 — Minor — after a Stop or a break, the upload status replaces the iPad's capture-state text and stays after the upload succeeds
- **Where:**
  - `ipad.js:504`: `setStatus('Waiting for the server…')` on each upload retry.
  - `:529`: after a Stop or the end, the function returns without restoring the text.
- **Evidence (probe A2):** "Stopped. The microphone and camera are off. To continue, tap…" was replaced within 1 s. After the upload was verified, the status still read "Waiting for the server to receive the recording (try 6)…".
- **Same pattern:**
  - a break's "Break. The microphone is off." can be replaced the same way;
  - a stopped attempt that is still uploading can overwrite the status of the next trial after a re-enable.
- **Fix:** keep the upload progress in its own element, or restore the Stop, break or finished text once the loop ends.
- **Tests:** no test guards the server's `participant_stop` rule (`experiment_server.py:471`). Add one with F01's fix.

## Verdict
**NEEDS_FIXES.**
- **R57-F01:** FIXED.
- **R57-F02:** FIXED, for the paths it named (a Start after a researcher Stop or a participant Stop).
- **New Major, R58-F01:**
  - A Stop that arrives while a deferred start is pending is ignored, and the trial then records.
  - A Stop that arrives just after the iPad's attempt ended leaves capture open and the session stuck until a break.
  - This is the packet's "Stop against the deferred start" question, and it still races. The window is narrow (about 0.5–2.5 s after a trial ends), or it needs a lost terminal report. The consequence is recording after a withdrawal Stop.
- **Minors:** R58-F02 to F04, which can be fixed under the lighter cadence.
- **Scope:** this verdict covers the snapshot above, on Chromium with synthetic devices over HTTP. It does not cover Safari on the iPad or real devices.
