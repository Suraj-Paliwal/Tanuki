# Goldfish fix verification and review — E2E-002 / round 3 / R59

## Provenance and scope
- **Fresh context:** yes. I am a separate subagent with no development-chat history. I read `ELEPHANT_GOLDFISH_REVIEW.md`, `packet-round-3.md`, `goldfish-fix-verification-R58-round-2.md` and `resolution.md`, and then the sources the packet names.
- **Snapshot:** all 12 SHA-256 values in `packet-round-3.md` matched the working tree at the start and at the end of the review. Status: **unchanged**. `git status` was the same at the end as at the start, apart from this report.
- **Scope:** the packet's items 1–5: R58-F01, a glance at R58-F02 to F04, voice sets, retention, and the evidence files.
- **Executed.** Scratch is in `...\scratchpad\r59`.
  - **Servers:**
    - `r59\srv.py` is a copy of `ws\srv.py` on port 8895, with development clips and a data root in `r59\run`.
    - `r59\srv_sets.py` runs on port 8896 with the real launcher defaults: `stimuli_dir=STUDY_STIMULI` and `voice_sets_dir=stimuli/voices`, read only. It has its own data root.
    - `r59\vs_change.py` runs on port 8897. It uses copies of two sets in `r59\vs_change\voices`, never the originals.
  - **Driver:** `r59\probe.mjs`, built from `ws\e2e.mjs`.
    - Headless Edge 158 on CDP port 9359, with `--mute-audio`, `--use-fake-device-for-media-stream` and `--use-fake-ui-for-media-stream`. No real device was used.
    - Sessions were in record mode with `continue_audio_only`.
    - The probe records the page's `getUserMedia` streams, so it can count live tracks.
    - To simulate a lost request, it rejects iPad requests of a named event kind, or chunk and video PUTs.
    - A trial was ended on the iPad by dispatching `pagehide`, which gives a `page_unloaded` page fault.
    - Output: `r59\out_C1_C2.txt`, `out_C2_D.txt`, `out_D2_E2.txt`, `out_E2.txt` and `out_C3.txt`.
  - **Researcher page:** `r59\sets.mjs` (headless Edge, the same flags, port 8896).
  - **Tests and checks:**
    - `python -m unittest tests.test_experiment_server`: 47 tests, OK.
    - Mutation runs (`r59\mut_vs.py`, `mut_all.py`) patch `Handler._stimulus` in memory. No project file was changed.
    - `tools/check_materials.py --study <set>` on all 18 sets. Its CSVs were written to scratch.
    - `tools/retention_report.py` on the probe data, and on synthetic `video.json` files in scratch.
  - **No voice engine** was started.
- **Cleanup:** I stopped every process I started: both servers and their bash wrappers. Edge was closed by the drivers. Afterwards no process had `r59` in its command line, and nothing was listening on 8895–8899 or 9359.
- **NOT_RUN:**
  - Safari or iPadOS, any real device, and TLS;
  - the full Python and JS suites (only `tests.test_experiment_server`);
  - a real network outage. The lost requests were simulated in the page;
  - a Stop that arrives while the participant is re-enabling. This was reasoned about only (see Other checks).

## R58-F01 — FIXED

**Code:**
- `applyAction` (`ipad.js:653-666`) treats every `stop` that does not match a running attempt as a Stop:
  - it sets `ready = false` and clears `afterTail`;
  - it reports `start_refused` for a pending start;
  - it reports `stop_without_running_trial`;
  - it calls `stopCapture`.
- `stopCapture` (`:581-585`) waits for `released || done` and then calls `closeAfterStop`.
- A deferred start is guarded twice: `afterTail` is cleared, and `startAttempt` re-checks `ready` (`:330`).

**Probe C (C1 and C2, the same result each time):**
- **Setup:** t1 ended by a page fault. A Start for t2 was sent 5–6 ms after the fault, inside t1's tail, and a withdrawal Stop 10 ms later.
- **The start was deferred and then cancelled:**
  - The server noted "t2: the iPad refused the start (a Stop arrived before it began); not run".
  - `active` was null and t2 was not in `done`.
  - There is no t2 data folder.
- **Capture:**
  - The tracks were live at +0.5 s, because t1's tail was still saving. They had **ended by +1.5 s** and stayed ended at +3 s and +6 s.
  - The re-enable button was visible, and the status read "Stopped…".
  - The server showed `ipad_ready=false`, `mic_open=false` and the camera off.
- **Recovery:** after the re-enable, t2 ran normally.

**Probe D (t1's `trial_terminal` lost, then a distress Stop 100 ms after the iPad's attempt ended):**
- At +1 s, +3 s, +6 s and +10 s the iPad had no live tracks, and the re-enable button was visible with "Stopped…".
- The server showed not ready, with the microphone and camera off.
- t1 was closed by finalize (`ipad_finalize`, FAULT), and its upload was complete.
- After the re-enable, t2 started.

**Probe D2 (the same as D, with audio and video uploads held for 10 s):**
- Capture closed by +1 s and stayed closed.
- The upload finished once the uploads were released.
- t2 then ran after the re-enable.
- The status text is wrong; see R59-F02.

**New races in this path:**
- One race was probed: a lost `start_refused`. It leaves the session stuck (R59-F01).
- The status-text regression is R59-F02.
- Neither re-opens capture or starts a trial.

## R58-F02 to F04 — glance

### R58-F02: PARTLY FIXED
- **What works:**
  - Reports carry `seq`.
  - `_stale` and `STATE_REPORTS` (`experiment_server.py:62-63`, `:543-548`) order microphone and camera reports.
  - `audio_enabled` and `camera_on` are retried.
  - The unit test covers the R58 probe-E ordering.
- **What is missing:** `participant_stop` is not a state report, but it still sets `ipad_ready = False` (`:501-502`). Probe E2 reproduces the "late `participant_stop`" path that R58 named (R59-F03).

### R58-F03: FIXED for the reported path
- `trial_started.video_recording` drives `camera.recording` (`:525-527`), and a test covers it.

### R58-F04: FIXED for a running-trial Stop, a break and the end; REGRESSED for the new no-running-trial Stop
- The loop guard at `ipad.js:515` keys on `a.stoppedBy`.
- The new path does not set `a.stoppedBy` (R59-F02).

## Voice sets
- **Rendered sets:**
  - `check_voice_sets` finds 18 sets, all `study-draft`, with 12 clips each and no problems.
  - No set has a `speed_note`, so the `--speed` fallback was never used.
  - The speeds match `config/voice_speeds.json`.
  - The render log in the scratchpad shows that fumifumi (`aivisspeech-606865152`) failed the track check. The other 18 were rendered.
- **`_chosen_stimuli` (`:960-975`):**
  - It re-hashes only the chosen set, under the lock.
  - An unknown key, or a path used as the key, is refused with 409.
- **`_stimulus` (`:836-867`):**
  - The base folder comes from the session's own `stimuli_set`.
  - A file is served only if the session's frozen manifest names it, and only if it hashes to that manifest's digest.
  - The iPad hashes every clip again (`ipad.js:243`, `:249`), and every response is `no-store`.
- **Probe `vs_change.py`, on copies:**
  - A session on `nemo-10004` was served S01 from its own folder.
  - After a 1-byte change, and after S01 was replaced with `nemo-10000`'s file of the same name, the server returned **409** ("has changed since this session was created").
  - A new session with the changed set was refused, while the other set still worked.
  - A default-clip session gets 404 for a name its manifest does not list.
- **Probe `sets.mjs`, with the real sets:** a session on `nemo-10004` was served 24 files, each equal to that set's own file and to the frozen manifest. `nemo-10000`'s S01 differs.
- **Answer to the packet's two questions: no.**
  - A session is not served another set's clips.
  - A changed file does not slip through.
- **Frozen-allocation `kind` check:** it uses the chosen set (`:990-994`), and `_allocation_session` passes `stimuli_set` through. No test exercises it with a voice set.
- **Researcher Voice list:** 19 options: the default plus 18 voices, each with its speed, engine and "draft clips". **The Create button stays disabled when a voice is chosen** (R59-F04).
- **`VoiceSetTest`** cannot tell which folder a clip came from (R59-F05).

## Retention
- **`retain_until`:** keep-until is the date of `finalize_video` plus 5 years. 29 February becomes 28 February (2028-02-29 → 2033-02-28).
- **`video.json`:** records `retention {years, keep_until, where, decision}`, and a test checks it (`:576-581`).
- **`retention_report.py`:**
  - It only reads, and the tool has no delete path. The only media deletion in the store is the removal of video chunks after they have been joined (`session_store.py:337-341`).
  - A `video.json` without a date gets the note "decide by hand".
  - Probe data: 8 videos listed. With `--today 2031-12-07`, all 8 were "DUE", and nothing was deleted.
  - **One malformed `video.json` crashes the whole report** (R59-F06).
- **D13 wording:** "5 years on the local PC… nothing is deleted automatically" matches the code. It does not say when the 5 years start. The code counts from the day the video is checked (R59-F06).

## Evidence
- **`check_materials` on all 18 sets:** no clipping and no ±15% flags.
  - Set medians run from 11.03 s (女声3) to 15.19 s (まお).
  - The loudest peak of each set is between −1.0 and −4.96 dBFS. Some individual clips are quieter (to −6.85 dBFS), so "peaks −1.0 to −5.0" is correct only as the per-set maximum.
  - Matches `mouth_live.md`.
- **`e2e_synthetic_session.md`:**
  - The `capture_rewind` account matches the scratch run data: `ws\d3\data\V01-S1\trials\practice\a001\trial.json` has a `capture_rewind` FAULT at t = 13.07 s, with set `nemo-10004`.
  - It does not claim a cause.
- **Overstatements (all small; R59-F07):**
  - D13 says "every installed voice", but 18 of 19 are offered.
  - `mouth_live.md` says "about 2 minutes each", but the Nemo sets took about 20 s.
  - The evidence run used development clips as the default, which hid R59-F04.
  - The round-2 resolution cites probe C, but the evidence page's table has no probe C row. The raw line for probe C shows the iPad status "Recording saved on the server. Waiting for the researcher." after the Stop. The current code showed "Stopped…" in both of my runs, so that raw line probably predates the final code.

## Findings

### E2E-002-R59-F01 — Minor — a lost `start_refused` after a Stop cancels a deferred start leaves the server's trial active for ever; the only way out is a reload, which uses up the trial
- **Where:**
  - `experiment/ipad.js:660`: the cancelled start is reported with plain `report`, not `reportReliably`.
  - `tools/experiment_server.py:496-498`: only `start_refused` clears `active`. `stop_without_running_trial` (`ipad.js:663`) is ignored by the server.
  - `:325-331`: End session and breaks are refused while `active` is set.
  - `:419-424`: a reload marks the active trial `FAULT controller_replaced`.
- **Scenario, probe C3** (probe C with `start_refused` rejected once):
  - Capture closed correctly, but the server kept `active = {t2, started:false}`.
  - A break was refused ("a trial is active"), and so was End session.
  - A second Stop was accepted, but it changed nothing, because the iPad has no pending start left to refuse.
  - After a re-enable, any Start is refused with "a trial is already active".
  - A reload of the iPad page is the only way out. It records t2 as `FAULT`, so t2 "already ran" and needs a protocol decision.
  - This needs one POST to fail, right after a successful long-poll.
- **Fix:**
  - Send `start_refused` and `stop_without_running_trial` with `reportReliably`.
  - On the server, treat `stop_without_running_trial` for the active attempt whose `started` is false as "not run", and clear `active`.
  - Add a server test for that report.

### E2E-002-R59-F02 — Minor — after a Stop that met no running trial, the upload-wait text replaces "Stopped…" and stays after the upload (R58-F04 regression in the new path)
- **Where:**
  - `ipad.js:515` guards on `a.stoppedBy`.
  - The new Stop path (`:653-666`) never sets `a.stoppedBy`. It closes capture through `stopCapture`.
  - The final guard at `:542` includes `!stream`, but the loop guard does not.
- **Evidence, probe D2:**
  - +1 s: "Stopped. The microphone and camera are off…".
  - +3 s: "Waiting for the server to receive the recording (try 2)…".
  - After the upload completed: it still read "…(try 4)…", while capture was off and the re-enable button was shown.
- **Fix:** add `&& stream` to the loop guard at `:515`, or mark the attempt (for example `a.closedByStop = true`) in the new path and test for it in both guards.

### E2E-002-R59-F03 — Minor — a late `participant_stop` still undoes a newer re-enable (R58-F02, second path, not covered)
- **Where:**
  - `experiment_server.py:501-502` sets `ipad_ready = False` on every `participant_stop`, with no `_stale` check.
  - `participant_stop` is not in `STATE_REPORTS` (`:62-63`).
  - The report is retried (`ipad.js:738`) with back-off of up to 5 s.
- **Evidence, probe E2** (`participant_stop` held until after the re-enable):
  - After the re-enable the server had `ipad_ready=true` and `mic_open=true`.
  - Once the held report arrived, it had `ipad_ready=false`, while the iPad showed live tracks, "Ready…" and a hidden re-enable button.
  - Starts were refused ("the iPad has not enabled audio yet") at +7 s and again at +22 s.
  - A break or a reload is the way out.
- **Also:** the note `"{trial}: Stop pressed on the iPad"` (`:499-500`) goes to whichever trial is active when the report arrives, not to its `attempt_id`.
- **Fix:**
  - Apply the `ipad_ready = False` of `participant_stop` only when it is not stale. For example, include it in the seq comparison without making it a microphone report.
  - Match the note on `attempt_id`.
  - Add a test: `audio_enabled` seq 9, then `participant_stop` seq 5, and the iPad stays ready.

### E2E-002-R59-F04 — Minor — the researcher page disables Create whenever the default clips have problems, even when a voice set is chosen; with this tree's defaults the Voice list cannot be used
- **Where:**
  - `experiment/researcher.js:343-348`: `st.problems` (the default `--stimuli` set) disables `createBtn` whatever `voiceSet` holds.
  - The "Stimuli: …" message also always describes the default set.
  - The server is correct: `_chosen_stimuli` ignores the default's problems for a chosen set.
- **Evidence:**
  - `stimuli/study` does not exist in this tree, which is the `--stimuli` default (`experiment_server.py:1144-1145`).
  - With the 18 sets listed and `nemo-10004` selected, after a status refresh, Create was **disabled**, with "Stimulus files need attention…: study/manifest.json not found".
  - The same session through the API: **200**.
  - The validation run used development clips as the default, so it did not show this.
- **Fix:**
  - Base the Create state and the stimulus message on the selected option: the chosen set's `problems`, or the default's.
  - Re-evaluate on `change`.

### E2E-002-R59-F05 — Minor — `VoiceSetTest` cannot detect a clip served from the wrong folder
- **Where:** `tests/test_experiment_server.py:636-663`.
  - Both sets, and the server's default folder, are built by `make_dev_stimuli`, which is deterministic. The clips are byte-identical.
  - So the assertion "served from their own folder" (`:663`) passes whichever folder is read.
- **Mutation evidence (in memory):**
  - `_stimulus` serving from `cfg["stimuli_dir"]`: **not caught** by `VoiceSetTest` or by the whole module.
  - `_stimulus` serving from the other set: **not caught** by either.
  - The control (404) was caught, and removing the hash check is caught elsewhere in the module.
- **Fix:**
  - Make one set's clips differ (for example, rewrite one WAV in `nemo-2` and update its manifest digest), and assert the bytes equal that set's file and not the other's.
  - Add a case where a file in the chosen set changes after the session is created (409).
  - Optionally, add a frozen-allocation case with a voice set of kind `study-draft` (409).

### E2E-002-R59-F06 — Minor — `retention_report` stops on one malformed `video.json`; the date rule is unstated
- **Where:**
  - `tools/retention_report.py:22-27`.
  - `dt.date.fromisoformat(until)` raises on an invalid date. With `keep_until "2031-02-29"`, the report ended with a traceback and listed nothing.
  - A non-object JSON value (`[1]`) fails on `v.get`.
  - Unreadable JSON is handled.
- **Two smaller points:**
  - A video is listed as "past their keep-until date" on the keep-until day itself (`<= today`).
  - The 5 years run from the day `finalize_video` ran (`session_store.py:317`), which is not stated in D13.
- **Fix:**
  - Catch `ValueError`, `TypeError` and `AttributeError` for each file, and report that file as "retention date cannot be read".
  - Use `<` (or say "may be deleted from").
  - State the anchor ("from the recording date") in D13.
- Nothing is deleted in any case.

### E2E-002-R59-F07 — Minor — small documentation and tooling overstatements
- **D13 (`decisions.md:567`):** "every installed voice stays available". 18 of 19 are offered, and fumifumi is refused (`mouth_live.md:198`). Say "every installed voice that passes the lip-sync track check".
- **`mouth_live.md:196`:** "about 2 minutes each". The Nemo sets took about 20 s.
- **`tools/render_voice_sets.py`:**
  - The `speed_note` always states "because the matched speed failed the lip-sync track check", whatever the reason. Take the reason from the command line.
  - `--speed` without `--only` is silently ignored. Refuse it instead.
- **`validation/e2e_synthetic_session.md`:**
  - Add the round-2 probe C and D rerun to the table. It is cited only in `resolution.md` and the raw file.
  - Note that the raw probe C line ("Recording saved on the server. Waiting for the researcher.") is from before the final code.
  - Note that the voice-set run had development clips as its default.

## Other checks (no finding)
- **Theoretical, not probed: a Stop that arrives while the participant is re-enabling.** This needs the server to still have an active attempt after the iPad has closed capture, for example probe D2 with the researcher pressing Stop twice.
  - `closeAudio` could close the stream that the enable handler is still building.
  - The handler would then set `ready = true` with `ctx` null.
  - A later Start would then throw in `startAttempt`, and the action would be lost.
  - Unlikely. A guard would make it impossible: an "enable generation" counter checked after each `await` in the enable handler.
- **A start deferred twice:** `pendingStart` is overwritten without a report. The server issues no second start while one is active, so this cannot happen now.
- **The researcher Voice list** adds each option once and never updates its label or disabled state. This is harmless, because creating a session re-hashes the chosen set.

## Verdict
**PASS: no Blocker or Major finding.**
- **R58-F01: FIXED.**
  - In probes C1, C2, D and D2, a Stop that met a deferred start, or an attempt that had just ended, prevented the start. Capture had closed by 1–1.5 s, and the re-enable was offered.
  - Nothing was recorded for the cancelled trial.
- **R58-F02: PARTLY fixed** (R59-F03).
- **R58-F03: fixed.**
- **R58-F04: fixed, with a regression in the new Stop path** (R59-F02).
- **Voice sets:** serving is bound to the session's own set and hash-checked, and changed files are refused. The page cannot use the sets while the default clips are absent (R59-F04).
- **Retention:** recorded and report-only (R59-F06).
- **Minors R59-F01 to F07** can be fixed under the lighter cadence. R59-F01 matters most, because a reload uses up a trial.
- **Scope:** this verdict covers the snapshot above, on Chromium with synthetic devices over HTTP. It does not cover Safari on the iPad, real devices or TLS.
