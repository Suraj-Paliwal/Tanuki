# E2E-002 — resolution of R57 (round 1)

R57 found 2 Major and 13 Minor (`goldfish-review-R57-round-1.md`). It confirmed R56-F01 and R56-F02 fixed.

| Finding | Fix |
|---|---|
| F01 Major: capture stayed open until the upload was verified | `finalize` sets `a.released` as soon as the tail chunks are in page storage, the video has stopped and the record is built. After a Stop, `closeAfterStop` runs then, before any upload. A break waits for `released` only. Rerun with the iPad offline: microphone and camera off 4 s after the Stop (`validation/e2e_synthetic_session.md`). |
| F02 Major: a Start right after a Stop skipped the re-enable | The iPad sets `ready = false` on either Stop, so a start is refused. The server sets `ipad_ready = false` on a researcher Stop and on the iPad's `participant_stop`. Test: `StopAndEndTest.test_a_start_right_after_a_stop_is_refused_until_audio_is_enabled_again`. |
| F03 | The camera label comes from the current attempt's recorder (`videoRecording()`); `cam.recording` is gone. |
| F04 | A video fault is always reported. One that arrives before the controller runs is held and applied once it does. The recorder still starts before the controller. Starting it after coincided with `capture_rewind` faults at trial start in two headless runs, but the fault later recurred with the original order, so the order is not shown to be the cause (`validation/e2e_synthetic_session.md`). |
| F05 | The researcher's microphone badge follows the iPad's `mic_open` (from `audio_enabled`, break, Stop-close and finish). `camera_off` is reported on every close, and a camera that ends is reported. State reports the page depends on are sent with retries (`reportReliably`). |
| F06 | Video is never finalised while pieces wait. It reports `video_upload_pending` and keeps retrying in the background, then finalises. |
| F07 | A frozen table makes study sessions only from approved clips (manifest kind `study`, set by the new `tools/approve_stimuli.py`, which refuses while texts, story reviews or rating wording are drafts), in Japanese, and once per participant row. |
| F08 | `allocation.check`: a frozen table must state `reference_roles` (matching the table) and, when there are warnings, record `accepted_imbalance` (by, at, note). The practice id is validated, and a malformed trial entry is an error, not a crash. |
| F09 | A `practice` column in `attempts.csv` and `annotations.csv`. |
| F10 | In record mode the microphone button asks for the camera first. A preview tap is ignored, or closed at once, while the session is starting. |
| F11 | D13 wording corrected (the microphone stays open but unrecorded between trials). New **End session** action: the iPad closes everything and shows ありがとうございました; nothing runs after it. |
| F12 | `unittest.main()` moved to the end of `test_experiment_server.py`. New tests:<br>- frozen consent;<br>- approved clips, Japanese only, one session per row;<br>- `video_finalize` 403;<br>- media for unissued attempts;<br>- Stop then Start;<br>- End session;<br>- two exports in one second.<br>The iPad camera rules are exercised only by the headless run. |
| F13 | Left as is: the scoring page's interval is an approximation, and the server's review catches every mismatch. Recorded here. |
| F14 | The evidence record states HTTP, Chromium and the paths not exercised. |
| F15 | Video is stored only for attempts the server issued (`_issued`, from the event log). Audio is unchanged (existing behaviour). Exports in the same second get a `-2` suffix. |

Tests: 440 Python and 183 JavaScript, all passing. The headless session was rerun with probes A and B.

## Round 2 (R58 fix verification)

R58 results:
- **R57-F01 and F02:** FIXED (probes A, H, B, B2).
- **New Major:** R58-F01.

| Finding | Fix |
|---|---|
| R58-F01 Major: a Stop with no running trial was ignored | Every `stop` action is a Stop on the iPad:<br>- `ready = false`;<br>- a start still waiting for the last trial's tail is cancelled and reported `start_refused` (the server clears it);<br>- `stopCapture` closes the microphone and camera once the last attempt is in page storage;<br>- `stop_without_running_trial` is reported.<br>Probe C (Start during the tail, Stop 10 ms later): the deferred start never began, the server showed not ready with mic and camera off, and nothing was recorded for that trial. |
| R58-F02 | Every iPad report carries the page's sequence number. The server applies microphone and camera state reports only if they are newer than the last one applied from that page (`_stale`, `STATE_REPORTS`). `audio_enabled` and `camera_on` are retried. `reportReliably` gives up after 120 tries. Test: `test_state_reports_apply_in_the_ipads_order_r58_f02`. |
| R58-F03 | `trial_started` carries `video_recording`, and the server's badge follows it. Test: `test_video_recording_follows_the_ipad_at_trial_start_r58_f03`. |
| R58-F04 | The upload-wait message never replaces a Stop, break or end message, or a closed-capture message. |
| Untested server rule | New test: `test_a_participant_stop_report_makes_the_ipad_not_ready`. |
| Design note (held video fault) | Under `stop_trial`, a recorder that fails at the trial's start uses up that trial (FAULT). A missing camera refuses the start instead. This is recorded as the intended behaviour: the failure policy is chosen in advance. |

## Round 3 (R59)

R59 verdict: **PASS**, 0 Blocker/Major, 7 Minor. R58-F01 is FIXED (probes C ×2, D, D2). Under the lighter cadence, the Minors were fixed without re-review.

| Finding | Fix |
|---|---|
| R59-F01 | The cancelled start's `start_refused` and the `stop_without_running_trial` report are both retried. The server also treats `stop_without_running_trial` for an issued but unstarted attempt as not run. Test: `test_a_stop_that_met_an_unstarted_trial_clears_it_r59_f01`. |
| R59-F02 | The no-running-trial Stop marks the last attempt `stoppedBy`. The upload-wait message also needs an open microphone. |
| R59-F03 | `participant_stop` is in `STATE_REPORTS`, and a stale one no longer clears `ipad_ready`. Test: `test_a_late_participant_stop_report_never_undoes_a_newer_re_enable_r59_f03`. |
| R59-F04 | The researcher page blocks Create on problems with the default clips only when no voice set is chosen. Checked headless with no `stimuli/study`: choosing morioki enabled Create, and the session recorded `stimuli_set`. |
| R59-F05 | `VoiceSetTest` sets now differ byte for byte. The test checks that the chosen set's bytes are served and that a default-clip session never gets them. |
| R59-F06 | `retention_report` survives a malformed record and marks a video due only *after* its keep-until day. D13 says the 5 years count from the day the video was saved on the server. |
| R59-F07 | - D13 now says 18 of 19 voices are offered.<br>- Render times are corrected.<br>- `--speed` needs `--only`, and `--reason` is recorded.<br>- The evidence page cites probes C and D and explains the old status line in the raw output. |

Tests: 446 Python and 183 JavaScript, all passing. `E2E-002` is complete for its scope: Chromium with synthetic devices over HTTP, not Safari on the iPad.
