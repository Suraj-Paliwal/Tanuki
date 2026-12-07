# Goldfish review — E2E-002 / focused (critic + fix-verification for R56-F01) / R57 / round 1

## Provenance and scope
- **Fresh context:** yes. This is a separate subagent with no development-chat history. It read `ELEPHANT_GOLDFISH_REVIEW.md`, `reviewers/GOLDFISH.md`, the packet, and the sources the packet names. It read the earlier review (R56) only for the R56-F01/F02 text.
- **Snapshot:** all 21 SHA-256 values in `reviews/E2E-002/packet.md` match the working tree at the start of the review. Status: **unchanged**. Base commit `86e9bc8`, plus uncommitted changes.
- **Stage and lenses:**
  - Critic: capture/stop transitions, video storage, authorization, allocation, export.
  - Fix-verification: R56-F01, and the R56-F02 follow-up.
  - Question: does E2E-002 meet D13 and ui/ux.md §§2–7 for synthetic work?
- **Files inspected:**
  - every file in the snapshot table;
  - `src/experiment/upload.js`, `runner.js`, `trial.js` (start and fault handling);
  - `score_api.py` (markers), `tools/voice_lab.py` (manifest kind);
  - `decisions.md` D13, `ui/ux.md`, `goal.md` §§3, 8–10 and 14;
  - `validation/e2e_synthetic_session.md`, `DEVELOPMENT_STATUS.md` (top entry);
  - the original drivers `scratchpad\ws\e2e.mjs` and `srv.py`.
- **Executed.** Scratch is in `...\scratchpad\r57`. Every process I started was stopped and checked afterwards: no python or msedge process with `r57` in its command line remained.
  - **Test suites:**
    - `python -m unittest tests.test_experiment_server tests.test_allocation tests.test_scoring`: 92 tests, OK.
    - `node --test tests/test_video.mjs tests/test_score_core.mjs`: 14 pass.
    - `python tests/test_experiment_server.py` run directly: only **33** tests, against **39** under unittest discovery (see F12).
  - **E2E rerun** (`r57\e2e.mjs`, `srv.py`): ports 8885 and CDP 9357, headless Edge 158, `--mute-audio`, `--use-fake-device-for-media-stream`, `--use-fake-ui-for-media-stream`. It reproduced the recorded raw output line for line. Byte counts differed; the outcomes were the same.
  - **Probe A** (`r57\probe.mjs A`): same flags. Saved-video session; participant Stop with CDP network offline. Results under F01.
  - **Probe B** (`r57\probe.mjs B`): researcher Stop (withdrawal), then Start at once. Results under F02 and F03.
  - **`r57\probe_policy.mjs`** (Node): `stop_trial` with a recorder that refuses at start. Results under F04.
  - **`r57\probe_srv.py`** (port 8886, temporary data root):
    - a frozen table with `study-draft` clips and language `en`;
    - the same participant row used twice;
    - how the practice appears in the export.
- **NOT_RUN:**
  - Safari or iPadOS (MediaRecorder types, `timeslice` behaviour, camera indicator, performance);
  - any real microphone or camera;
  - TLS;
  - audio–video alignment;
  - mutation runs against the project tree (inspect-only). Revert coverage was judged from the test code.

## My understanding
A session's setup (research ID, language, consent confirmation, camera mode and, for saved video, a failure policy) is validated by the server and frozen into `session.json`. The camera is opened only by its own tap on the iPad. In preview mode it closes when audio is enabled and nothing leaves the iPad. In record mode every attempt (practice and trials) records the camera with MediaRecorder; the pieces upload through their own IndexedDB queue; the server joins them, records missing pieces, and refuses video unless the session saves video. The failure policy either faults the attempt or continues with audio only, visibly. A Stop (participant or researcher) must close every capture track, with no automatic restart; continuing needs the labelled re-enable tap. Plans come from a typed development plan or from `config/allocation.json`. Only a frozen table, with study clips and consent, makes study data; the candidate makes `allocation-candidate` sessions. The practice comes first and is unscored. The researcher page shows separate health states, notes, a summary-only export and the score link.

## Findings

### E2E-002-R57-F01 — Major — a Stop closes the microphone and camera only after the upload is verified; when the network is down they stay open indefinitely
- **Where:**
  - `experiment/ipad.js:436-484`: `finalize` waits in an unbounded loop until every audio chunk is acknowledged (`:452-457`). It then retries the finalize POST up to 10 times (about 110 s), then runs `finalizeVideo`, and only then reaches `closeAfterStop` (`:474`, `:483`).
  - `closeAfterStop` → `closeAudio` (`:504-527`).
- **Requirement:** ui/ux.md §2: a Stop "immediately stop[s] trial and session audio, video recorder and camera preview; close all capture tracks". §7: participant-local Stop must work when the network does not. goal.md §9.
- **Evidence (probe A):** a participant Stop with the network offline.

  | After the Stop | Microphone | Camera | iPad status |
  |---|---|---|---|
  | 3 s | live | live | — |
  | 10 s | live | live | — |
  | 20 s | live | live | "Waiting for the server to receive the recording (try 6)…" |
  | After the network returned | ended | ended | — |

  Throughout, the iPad camera pill said "● 録画中 · Recording video", although the recorder had already been stopped. Nothing further was recorded (`onQuantum` drops audio once `closing`), but both devices stayed open for as long as the network stayed down.
- **Why the wait is not needed:** the microphone is not needed after `a.chunker.flush()`, the feed drain (`:440-441`) and `a.video.stop()` (`:447`). Every chunk is then in IndexedDB.
- **Fix:**
  - For a stopped attempt, call `closeAudio()` (or a capture-only close) right after `:447`, and report `capture_closed_after_stop` then, before the upload loop.
  - Keep uploading and finalising afterwards; the upload does not need the tracks.
  - For a Stop during a trial, `closeAudio` must not close the AudioContext before the in-flight `feed.chain` and `video.stop()` settle. Both are already awaited by then.
- **Verification:** extend probe A into a repeatable headless check: offline, participant Stop, then assert that both tracks have ended within about 3 s while upload is still pending. Then go online and assert that the attempt is finalised and complete.

### E2E-002-R57-F02 — Major — a researcher Start sent just after a Stop bypasses the re-enable tap; capture is never closed and the next trial records
- **Where:**
  - **Server** `tools/experiment_server.py:303-318`: `start_trial` checks `ipad_ready`. That flag stays `True` after a Stop until the iPad reports `capture_closed_after_stop` (`:473-477`). `trial_terminal` (`:439-442`) clears `active` immediately, so Start is accepted.
  - **iPad** `experiment/ipad.js`:
    - `startAttempt` defers the start to `afterTail` (`:307`) and runs it from `finalize` (`:443`);
    - `closeAfterStop` then returns early because `attempt !== a` (`:520`).
  - **Researcher page** `researcher.js:118`: the Start buttons are enabled as soon as `active` is null.
- **Requirement:**
  - ui/ux.md §2: after a Stop, "close all capture tracks; no automatic restart"; continuing needs explicit researcher-assisted restart and renewed participant willingness.
  - The server's own note says the next trial "needs the labelled re-enable".
- **Evidence (probe B):**
  - A researcher Stop with reason `withdrawal`. `ipad_ready=true` straight after the terminal report.
  - A Start for t2, sent 0.27 s later, was **accepted**. t2 started, and its audio chunks and a video piece reached the server (`R57-B/trials/t2/a002/{chunks,video/chunks}`).
  - The tracks stayed live, and the event log has no `capture_closed_after_stop`.
  - A participant Stop takes the same path.
- **Fix:**
  - **Server:** set `ipad_ready = False` when a `stop` action is issued and when a `participant_stop` report arrives (or refuse `start_trial` until `capture_closed_after_stop` has been seen for that attempt), and say why on the researcher page.
  - **iPad:** if `stoppedBy` is set, `startAttempt` should refuse (`start_refused: capture closing after a Stop`) rather than defer to `afterTail`.
- **Verification:**
  - A server test: after a stop action, `start_trial` returns 409 until `capture_closed_after_stop`.
  - Probe B repeated: the Start is refused and the tracks end.

### E2E-002-R57-F03 — Minor — the iPad camera pill is wrong around attempt boundaries
- **Where:** `experiment/ipad.js`:
  - `cam.recording` is set `true` only in `startAttempt` (`:338`);
  - it is cleared in `finalizeVideo` (`:407`), which runs only after the previous attempt's audio upload, or in `videoFault`.
- **Requirement:** truthful indicators (ui/ux.md §4; packet item 3).
- **Evidence:**
  1. **Probe B:** t2 started while t1 was still finalising. During t2's recording, t1's `finalizeVideo` cleared the flag, so the pill read "カメラ：オン（試行中のみ録画）· Camera on, records during trials", not "● 録画中". The server meanwhile said `recording: true`.
  2. **Probe A:** "● 録画中" stayed for at least 20 s after the recorder had stopped.

  Case 1 understates an active recording. Case 2 overstates it.
- **Fix:**
  - Derive the label from the current attempt only: `cam.recording = Boolean(attempt?.video && attempt.video.rec?.state === 'recording')`.
  - Clear it when `a.video.stop()` is called, and only if `attempt === a`.
- **Verification:** extend `test_video.mjs`, or a page-level check, with back-to-back attempts.

### E2E-002-R57-F04 — Minor — `stop_trial` is silently not applied when the recorder fails as the attempt starts
- **Where:** `experiment/ipad.js:331-347`:
  - `a.video.start()` runs before `a.runner.start()`;
  - a synchronous failure (`recorder_refused`, `recorder_start`) calls `videoFault` → `a.runner.fault(...)` while the controller is still `READY`;
  - `trial.js:302-306` keeps the fault but does not end an inactive trial;
  - `runner.start` then plays the story as usual.
- **Additional gap:** under `stop_trial`, `videoFault` sends no `video_fault` report (`:400-401`), so the researcher's badge says "Video: recording".
- **Requirement:**
  - ui/ux.md §3: the video failure policy is a frozen choice, "never a silent fallback".
  - Packet: `stop_trial` faults the attempt.
- **Evidence:** `r57\probe_policy.mjs` with a recorder that refuses: `start()` returns `false`, there is no terminal, and the state afterwards is `STORY`, with the fault only in `faults`. `video.json` would later show `complete: false`, but the trial itself ran audio-only.
- **Fix:**
  - When `cam.mode === 'record'`, start the video before `attempt = a`. If `start()` returns false:
    - under `stop_trial`, report `start_refused` (like a missing camera);
    - under `continue_audio_only`, report `video_fault`.
  - Always report `video_fault`, whatever the policy.
- **Verification:** a Node test of this ordering with a refusing recorder, for both policies.

### E2E-002-R57-F05 — Minor — the researcher's camera and microphone badges are not driven by what the iPad actually closed
- **Where:**
  - `ipad.js:682`: preview is closed at enable without a report.
  - `ipad.js:713-717`: a camera `ended` event is not reported.
  - `experiment_server.py:467-468`: `trial_started` sets `recording = on`, even after an earlier `video_fault` from the same start.
  - `experiment_server.py:326-330`: `ipad_ready=False` at `break_start`, before the iPad has closed the microphone.
  - `researcher.js:238-243`: the badges are built from these flags.
- **Requirement:** ui/ux.md §5: separate, truthful health states.
- **Failure cases:**
  - In preview mode, the badge shows "Camera: on · preview only" for the whole session after the preview was closed at enable.
  - In record mode, a camera that ends between trials still shows "Camera: on · saves video" until a Start is refused.
  - The "Microphone: off" badge appears while the iPad is still closing capture for a break.
- **Fix:**
  - Report `camera_off` from `closeCamera()` and from the track's `ended` handler.
  - Leave the server's `recording` flag false once a `video_fault` has arrived for the attempt.
  - Label the microphone badge "closing…" until the iPad confirms the break.
- **Verification:** extend `WorkspaceTest.test_camera_state_follows_the_ipad...`.

### E2E-002-R57-F06 — Minor — video is finalised after a bounded wait while pieces are still pending; the late pieces are refused for good and then block the next session
- **Where:**
  - `experiment/ipad.js:409-422`: at most 30 pump tries (about 140 s), then `video_finalize` regardless.
  - `session_store.py:256-258`: once `video.json` exists, every piece is refused with 409.
  - `upload.js:98-104`: a 4xx is marked `refused` and kept.
  - `ipad.js:831-834`: any held item from another session blocks the iPad.
- **Requirement:** ui/ux.md §6 and §7 (never discard unverified data; pending uploads shown); goal.md §10 (the iPad copy is a buffer until verified).
- **Failure:**
  - The finalize POST succeeds while piece uploads keep failing for more than about 140 s (a flaky Wi-Fi, or a piece over 16 MB → 413 if Safari ignores `timeslice`).
  - The server joins what it has, writes `complete:false` and deletes the pieces. Each late piece is then refused for good.
  - Bytes the iPad still holds can never be joined. The next session's page then refuses to start, with the message "Audio from an earlier session…". Neither the reload recovery (`:730-742`) nor reopening the old session clears refused pieces.
- **Fix:**
  - Wait for the video queue without a bound, as the audio path does, while showing the pending state.
  - Or let the server accept late pieces and re-join them, with versioned `video.json`.
  - Word the held-data message to cover video.
- **Verification:** a Node test of `finalizeVideo` with a queue that fails for N tries; a store test that a late piece is not silently lost.

### E2E-002-R57-F07 — Minor — study data can be made from draft materials or the unapproved English arm, and a participant's row can be used for several study sessions
- **Where:** `tools/experiment_server.py:864-866`. A frozen table refuses only `kind == "development-synthetic"`. The only study clips the renderer produces are `kind: "study-draft"` (`tools/voice_lab.py:181`). `validate_setup` accepts `language: "en"` for any session.
- **Requirement:**
  - goal.md §14: drafts cannot be used as validated materials, and English materials stay development fixtures.
  - D13: "the drafts are not approved materials".
- **Evidence (`probe_srv.py`):**
  - A frozen table with `study-draft` clips, language `en` and consent created a session with `plan_kind: "allocation"`. That is analysed as `study` (`scoring.STUDY_PLAN_KINDS`).
  - A second session from the same participant row (`F3`) was accepted too.
  - `load_attempts` merges both sessions' plans under one participant, so condition means would pool up to four trials.
- **Status:** no exposure today, because the repository table is a candidate. The guard is the problem.
- **Fix:**
  - Require an approved or frozen material status in the stimuli manifest (or record it, and keep the session non-study when it is draft).
  - Refuse, or mark non-study, a study session in a language whose materials are not approved.
  - Refuse a second study session for a participant unless a recorded decision allows it.
- **Verification:** extend `test_a_frozen_table_needs_study_clips_and_the_consent_confirmation` with a `study-draft` manifest.

### E2E-002-R57-F08 — Minor — `allocation.check` leaves required §8 acceptances as unrecorded warnings and does not validate the practice or malformed rows
- **Where:** `allocation.py:57-118`.
- **Requirement:** goal.md §8:
  - validate the two-per-order balance;
  - record whether reference roles are fixed or rotate;
  - require explicit acceptance of residual imbalance.
- **Failure cases:**
  - A frozen table with unbalanced orders, or uneven story × condition counts, makes study sessions. There is only a warning, and the table has no field recording the researcher's acceptance.
  - The reference-role policy is not recorded.
  - `practice` is not checked: it could be a main story, or a missing ID.
  - A non-object trial entry raises `AttributeError` in `check`. This drops `/api/op/sessions` and `/api/op/session` (500 or a dropped connection), not a readable error.
- **Fix:**
  - For a frozen table, require `accepted_warnings` (the exact warning texts, or a digest) and a `reference_roles` field.
  - Validate `practice ∉ MAIN_STORIES`.
  - Type-check the trial entries.
- **Verification:** unit tests for each case.

### E2E-002-R57-F09 — Minor — the practice is unmarked in `attempts.csv` and `annotations.csv`
- **Where:**
  - `scoring.py:641-643` computes `a.practice`;
  - `tools/export_results.py:60-67` (`ATTEMPT_FIELDS`) and `:115-132` never write it;
  - `scoring.scorer_agreement` (`:683-702`) also counts a double-scored practice.
- **Evidence (`probe_srv.py`, P2):**
  - The practice trial `warmup` with a complete sheet comes out in `attempts.csv` as `type=reference, scored=True`, with no practice column.
  - In `annotations.csv` it gives 7 rows with `assigned_condition=reference, trial_position=1`.
  - Anyone analysing reference trials from these tables includes the unscored practice.
  - The primary tables (participants, reference cuts) exclude it correctly.
- **Fix:**
  - Add a `practice` column to both tables.
  - Set `assigned_condition` to `practice`.
  - Skip the practice in agreement.
- **Verification:** extend `test_r56_the_export_keeps_unresolved_at_0_and_practice_has_no_reference_cuts`.

### E2E-002-R57-F10 — Minor — the camera cannot be turned on once audio is enabled, and the preview has a race at enable
- **Where:**
  - `experiment/ipad.html:89`: `body[data-stage="ready"] .setup { display:none }` hides the camera button.
  - `ipad.js:713-717`: after a camera ends during a trial, the stage is never reset.
  - `ipad.js:682` together with `:719`.
- **Failures:**
  - **Record mode:** if the camera was not tapped before "Turn on microphone and sound", or it ended during a trial, every Start is refused ("camera not on"). No control on the iPad can turn it back on short of a Stop, a break or a reload.
  - **Preview mode:** a camera tap whose `getUserMedia` resolves after `:682` (during clip or avatar loading) leaves the preview camera open through the trials (hidden, labelled "Preview only").
- **Fix:**
  - Keep the camera button reachable outside attempts (for example a small control outside `.setup`).
  - Reset the stage after the attempt in which the camera ended.
  - In preview mode, close the stream in the camera handler when `ready` is already true.
- **Verification:** headless check with a delayed `getUserMedia`.

### E2E-002-R57-F11 — Minor — capture stays open between trials and after the last trial; this does not match D13's wording, and there is no Finished state
- **Where:** `ipad.js` header (`:12-15`). The microphone (and in record mode the camera) stays open from enable until a Stop or a break. There is no end-of-session action (`ACTIONS`, `experiment_server.py:61`).
- **Requirement:**
  - D13: "the microphone is off between trials".
  - ui/ux.md §4 Finished: "Recording/camera off".
- **What is and is not wrong:** nothing is stored between trials, and the pills say "Microphone on" truthfully. But the specification and the code disagree, and after the last trial the devices stay open until someone starts a break or closes the tab.
- **Fix:**
  - Either correct D13 to "not recorded between trials, the microphone stays open", or close capture after each attempt.
  - Add an "End session" action that closes capture and shows the Finished screen.

### E2E-002-R57-F12 — Minor — test gaps: a direct run skips the new classes, and several rules have no revert guard
- **Direct run skips classes:** `tests/test_experiment_server.py:501` calls `unittest.main()` before `SetupAndVideoTest` and `WorkspaceTest` are defined. `python tests/test_experiment_server.py` runs 33 tests; discovery runs 39 (both executed).
- **Not guarded against a revert:**
  - the consent requirement for a frozen table. `test_allocation.py:77-87` stops at the stimuli check, so changing `dev=not frozen` to `dev=True` passes;
  - the `video_finalize` 403 when the session does not save video;
  - every `ipad.js` camera rule:
    - preview closed at enable;
    - start refused without a live camera;
    - `closeAudio` closing the camera;
    - the failure policy;
    - the camera button gating.
- **E2E coverage:** the single manual E2E run covers record mode with `continue_audio_only` only.
- **Fix:**
  - Move `unittest.main()` to the end of the file.
  - Add the two server tests.
  - Extract the camera/attempt glue into a testable module, or add a headless check that runs in CI-like scripts.

### E2E-002-R57-F13 — Minor — the scoring page and the analysis can still differ on the interval and on "Mark wrong"
- **Where:**
  - `experiment/score_core.js:45-49`: `pageInterval` always uses `form.onset`. `scoring.scored_interval` uses the onset only when the outcome is COMPLETE (`scoring.py:348`).
  - `experiment/score.js:200-203`: "Mark wrong" unticks the credit whenever the time is inside the interval, even when a later correct statement is also inside it.
- **Effect:** both cases end in a page warning or server review, not silently wrong numbers. For example: outcome TIMEOUT with an onset left in the form; or a wrong version marked earlier than an existing correct one.
- **Fix:**
  - Pass the outcome to `pageInterval`.
  - Untick only when the new wrong time is the last in-interval statement.

### E2E-002-R57-F14 — Minor — the evidence record is honest about Chromium versus Safari but leaves out a few facts
- **Where:** `validation/e2e_synthetic_session.md`, `e2e_synthetic_session_raw.txt`.
- **Correct as written:** Edge, `--mute-audio`, synthetic devices, development tones, "not Safari on an iPad", alignment unmeasured.
- **Omitted:**
  - **Plain HTTP:** the server ran over plain HTTP on `127.0.0.1:8099` (`srv.py` passes no TLS), not the HTTPS deployment path.
  - **"Camera button enabled only after the page claimed the session":** this was not observed. The driver waits until the button is enabled and never sampled it before the claim.
  - **Paths not exercised:**
    - preview mode;
    - the `stop_trial` policy;
    - a camera or recorder failure;
    - reload recovery of video;
    - a Stop with the network down (which F01 shows to matter).
- **Fix:** add these to "What this does not show", and reword the claim about the camera button.

### E2E-002-R57-F15 — Minor — the server does not bind video (or audio) uploads to a started attempt, and an export collision drops the connection
- **Where:**
  - `experiment_server.py:508-520` and `session_store.put_video_chunk`: any `trial_id`/`attempt_id` that passes `safe_id` is accepted from the session's iPad, outside any started attempt. Only the iPad code confines video to attempts.
  - `/api/op/export` (`:806-812`): two exports in the same UTC second raise `FileExistsError`, which is not a `StoreError`. The request is dropped.
- **Fix:**
  - Accept media only for attempts the server has started (in `rt["active"]` or `rt["done"]`, or with an `attempt_finalized` event).
  - Add seconds plus a counter, or map `FileExistsError` to a 409.

## Fix verification: R56-F01 and R56-F02
- **R56-F01: FIXED.**
  - `tools/export_results.py:113` passes `unresolved` into the prefix-credit detail.
  - `unresolved` is in `ANNOTATION_FIELDS` (`:73`) and in the `units.csv` columns (`:229`). `scoring.unit_detail` carries it (`scoring.py:429`).
  - `test_r56_the_export_keeps_unresolved_at_0_...` asserts `initial_credit=False, final_credit=False, unresolved=True` for an unresolved pair before the cutoff, and checks the `units.csv` column. Reverting `:113` would fail that test.
- **R56-F02: FIXED for the reported cases.**
  - `score_attempt` sends to review an unresolved unit that lacks both versions inside the interval (`scoring.py:385-388`).
  - The page counts only in-interval statements, with matching tie order.
  - "Mark wrong" outside the interval keeps the credit.
  - Tests are present in both languages.
  - Residual: F13.
- **R56-F03:** sheets are checked before saving (`score.js:246-248`), and the warning refreshes when the box changes.

## Other checks with no finding
- **Video storage and the camera mode:** video is refused (403) for `off` and `preview` sessions, on both routes.
- **The participant iPad and operator routes:**
  - the iPad capability cannot reach any `/api/op/*` route (Bearer only);
  - `/api/ipad/session` exposes language and camera mode only, not consent or the participant ID.
- **Video store:**
  - piece writes are atomic;
  - a resend must be identical (seq, MIME, bytes, digest);
  - missing sequence numbers include leading and declared trailing gaps;
  - the extension comes from the MIME prefix;
  - pieces are deleted only after a successful join and `video.json`.
- **Researcher page:**
  - all text goes in via `textContent` or `el()` (no HTML sinks);
  - the QR `src` is restricted to an SVG data URI;
  - the Setup form matches `validate_setup`;
  - the plan-kind warning badge is present;
  - the export is summary-only, under `<data-root>/exports`.
- **Allocation:**
  - the candidate is marked in the file, in `plan_kind` and on the page;
  - `session_plan` puts the unscored practice first.

## Open research decisions / evidence gaps
- **Saved video:** its purpose, consent, retention, access and failure policy are not approved (D13). Until then saved video is development-only. This gates the use of video, not the synthetic work.
- **Not yet shown on the iPad:**
  - Safari MediaRecorder: the MIME type, whether `timeslice` is honoured (F06's 16 MB limit), and the camera indicator;
  - the timing cost of uploading video during a trial (heartbeat timeout 4 s, ui/ux.md §3 benchmark);
  - audio–video drift.
- **For the research team:**
  - whether "the microphone is off between trials" means closed or not recorded (F11);
  - acceptance of allocation imbalance and the reference-role policy, before the freeze (F08).

## Verdict
**NEEDS_FIXES.**
- **Majors:**
  - F01: a Stop leaves the microphone and camera open until the upload is verified, indefinitely when the network is down;
  - F02: a Start right after a Stop bypasses the re-enable and records the next trial.
- **Minors:** F03–F15, which can be fixed under the lighter cadence.
- **Scope:** this verdict covers the snapshot above, on Chromium with synthetic devices and in-process probes. It does not cover Safari on the iPad, real devices, TLS, or participant use. R56-F01 is verified as fixed.
