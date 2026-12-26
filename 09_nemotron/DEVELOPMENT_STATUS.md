# Development status

Updated: 2026-12-26 (Japan time).

## Current state

- **iPad run TEST-A1, 2026-12-26 (development data, a person answering, microphone check not run).**
  - The Tanuki's own question was detected at every answer opening and rejected by the 0.35 s guard: 9 of 9 answers with a saved log (t1, t3, t4).
  - **Fixed:** t2's record was refused with HTTP 413 because the decision ledger (about 52 kB per second of story) passed the server's 4 MB limit. The finalise route now accepts 64 MB, the iPad keeps retrying while its page is open, and the researcher page says "not saved yet". Two server tests added; 535 Python and 238 JavaScript tests pass, and `check_question_flow.mjs` ran. Not independently reviewed; not yet rerun on the iPad.
  - **Open:** t4 Q1 has an audible answer (about -55 dBFS) that the detector missed. t1 Q1's encouragement followed a 0.13 s sound at -55 dBFS that may not be speech. Repeat after a "good" microphone check before changing any threshold.
  - **Open:** sessions live in server memory, so a restart strands audio still held on the iPad.
  - Check A of `review.md` (silence after every question) has not been run as written.
- **Guides and demo video, 2026-12-26:** `guide/EXPERIMENT_GUIDE.md`, `guide/ANNOTATOR_GUIDE.md`, `demo/` (draft participant video; needs Japanese, supervisor and ethics review).

- **Platform change, 2026-11-22.** `goal.md` is now version 0.4: the
  experiment runs in Safari on the participant's iPad (playback, recording and
  every timing decision on one audio clock), with a local server on the room
  network for the site, the recordings and the researcher's second device.
  Loudspeaker output, no headphones. The developer chose this; it is recorded
  in `decisions.md` D11 and is under review as `M0-platform-004`.
- **Everything below about M1 describes the Windows-native layer built under
  `goal.md` 0.3.** It stays as tested reference rules (D1, D3, D4, D7) and
  measurement methods. Its device figures describe the development PC and do
  not transfer to the iPad.
- Research-owned decisions in `goal.md` §14 remain open, with one added: the
  0.4 data flow (audio held briefly on the iPad and sent over the room
  network).
- **M1 device/timing layer implemented and through two review rounds.** Round
  1 (R01/R02) found eight Majors, all fixed; round 2 (R03) verified seven of
  them, found the device-clock gap detector partially fixed with three new
  Majors plus a snapshot-drift process fault, all now fixed. Round 3 (R04) is
  the final iteration of the bounded loop.
- **Session preflight implemented** (`preflight.py`, `config/experiment.json`):
  the start-of-session validation and measurement step required by `goal.md`
  §6, now part of the application rather than a bench script.
- **The avatar clock adapter and renderer snapshot now exist**
  (`M1-avatar-002`): the piece `goal.md` §7 requires, whose absence R01, R02
  and R03 all gave as the reason M1 could not be complete.
- **`M1-audio-001` is complete.** Fresh review R06 returned PASS_FOR_SCOPE
  on 2026-11-20. Its one Minor was closed with tests only. Real-device runs
  after the probe refactor are still NOT_RUN.
- **`M1-avatar-002` is complete.** Fresh review R07 returned PASS_FOR_SCOPE
  on 2026-11-20, after three iterations: R05, R06, R07. Its four Minors
  (R07-F01..F04) were fixed in `M1-fixes-003`.
- **`M1-fixes-003` is complete** (R10 PASS_FOR_SCOPE, 2026-11-22). It also
  covers the microphone-check fixes and the first acoustic onset
  measurement.
- **R05 returned NEEDS_FIXES on both scopes; all 13 findings are fixed**
  (`reviews/M1-avatar-002/resolution.md`). Scope A: the probe loop is now one
  shared helper (`audio_io.run_commit_probe`) with loop-level tests. Scope B:
  the adapter has an explicit `arm()` lifecycle with latched stops and a
  staleness clock that starts at arm; the controller publishes a starting clip
  as playing and keeps publishing playing through the audible tail
  (`audible_end_s`, `OutputPlayer.audible_end`); the cross-language fixture
  is guarded against drift. The user chose one more fix cycle for scope A
  despite the bounded-loop cap.
- **629 tests pass** (2026-12-07, after R59): 446 Python and 183 JavaScript. After R58 fixes: 627 (444 and 183). After E2E-002 round 1 fixes: 623 (440 and 183). After the iPad run changes: 584 (408 and 176). At M5-002: 538 (370 and 168). At LIPSYNC-002: 492 (325 and 167). At LIPSYNC-001: 487 (324 and 163). After the first iPad run fixes (2026-12-04): 470 (309 and 161). At M4-001 and M2-001: 468 (309 and 159). After M3 (2026-12-02): 438 (290 and 148). At the start of M3: 389 (267 and 122). Before M3: **366**: 265 Python (77 timing, 75 audio I/O, 40 preflight,
  34 check_audio, 24 bench server, 10 speech-detector assets, 5 snapshot)
  and 101 JavaScript (34 avatar clock adapter, 55 iPad bench analysis, 12
  speech-detector plumbing; Node's test runner), as of `M1-ipad-011`
  (2026-12-02).
  Every R05 fix was also reverted in a scratch copy and its test failed.
  Executed evidence is in `validation/audio_spike.md`,
  `validation/avatar_clock.md` and `validation/preflight_wasapi.json`.
- The user has made every commit, the coordinator none. The latest is
  `bd350d1` ("M1:m6"); the commit state is under "Active checkpoint".

### Files that exist

| Path | What it is |
|---|---|
| `timing.py` | Clocks, capture timeline, speech segmenter, pause timer, playback position, event ledger |
| `audio_io.py` | Device inventory, PortAudio and fake backends, continuous recorder, output player with the deadline-gated prompt slot |
| `preflight.py` | Session preflight: device pinning, timing measurement, disk, stimulus hashes, optional capture check |
| `config/experiment.json` | Development configuration; every proposal is labelled as one |
| `tools/check_audio.py` | Bench tool: inventory, synthetic checks, host-API survey, commit-timing distributions, microphone capture check, acoustic onset measurement |
| `validation/hardware_2026-11-22.md` | First real-device runs since the probe refactor, and the first acoustic onset measurement |
| `requirements.txt` | Exact pins (`numpy==2.3.5`, `sounddevice==0.5.5`) |
| `decisions.md` | Engineering decisions D1-D11 with alternatives and dependencies; D11 is the iPad platform |
| `src/clock-adapter.js` | Browser clock adapter: drives `playTrack` from the controller's playback clock, with a stale-update fault and `stop()` on every ending |
| `src/` + `model/` + `vendor/` | Minimal renderer snapshot copied from the baseline; `asset-provenance.json` (tracked) records source paths and hashes, the 21 MB of assets are gitignored |
| `tools/verify_snapshot.py` | Verifies the snapshot against its provenance record |
| `tools/make_position_trace.py` | Records a real `OutputPlayer` trace so the JS adapter is checked against actual controller output |
| `tools/avatar_clock_check.html` | Bench harness for the real renderer. **Not yet opened** |
| `src/bench/onset.js`, `tools/ipad_bench/`, `tools/bench_server.py` | iPad audio bench (`M1-ipad-005`): click and capture tests in Safari, analysis module, local HTTPS server with a name-constrained bench CA. **Not yet run on the iPad** |
| `validation/ipad_bench.md` | What the bench measures, its limits, and the run procedure; results go here |
| `tests/` | 470 tests: 309 Python on the fake backend with a manual clock or loopback HTTP/HTTPS, 161 JavaScript on an injected clock or simulated captures |
| `src/experiment/` | iPad controller (M3): `pause.js`, `trial.js` (decisions), `capture.js` (capture timeline, detector feed, chunking), `runner.js` (audio-clock driver), `upload.js` (keep-until-verified queue) |
| `experiment/`, `tools/experiment_server.py`, `session_store.py` | iPad page, researcher page, local server and session storage (M3). **Not yet run on the iPad** |
| `validation/experiment_headless.md` | Headless PC run of the pages with a file as fake microphone input; not an iPad result |
| `tools/bench_sim.mjs` | Deterministic simulation of the bench detector (`node tools/bench_sim.mjs`); simulation, not measurement |
| `validation/` | Executed evidence, including what was NOT_RUN and why |

### Measured facts about this PC, not worked around

- **No input device is attached.** PortAudio reports
  `default_input_device = -1` for MME, DirectSound and WASAPI; the only
  input-capable endpoints are two Bluetooth hands-free headsets on WDM-KS,
  which are unsuitable for a study that measures speech-offset boundaries.
  Capture is therefore `BLOCKED` and every microphone-side behaviour is
  verified only on the fake backend.
- **The Windows default output device misses the candidate timing target.**
  Estimated onset delay p95 ≈ 191 ms on MME against ≈ 30 ms on WASAPI
  (device 8), where the 100 ms figure in `goal.md` §7 is a proposal. WASAPI is
  the proposed output path (`decisions.md` D5).
- **These measurements were taken over a TeamViewer session,** which can
  redirect or claim audio endpoints. They must be repeated at the physical
  machine with the final speakers and microphone attached.
- An earlier version of this file and of `validation/audio_spike.md` reported
  onset figures inflated by 50 ms by a probe-clip artifact that independent
  review caught. The corrected figures are above; the superseded ones are kept
  and marked in the spike record.

## Active checkpoint

**`M1-ipad-007` is complete** (R20 PASS_FOR_SCOPE, 2026-12-01). It delivered:

- the matched-filter detector, with per-trial levels;
- the in-band shape test;
- the leading-edge rules;
- the required volume note;
- the server and page digests;
- the step-2 write-up.

**`M1-ipad-008` is complete** (R23 PASS_FOR_SCOPE, 2026-12-02). Two wording Minors (R23-F01, F02) are carried to `M1-ipad-009`. It covered:

- **R20-F01.** The late rule now applies only to clicks less than 6 dB over
  the threshold. A loud click keeps its leading edge.
- **Saved results.** All saved results were re-timed under the new rule
  (`tools/bench_recheck.mjs`). No onset changed.
- **R20-F02.** The record is corrected. The coherence figures are now
  printed by `tools/bench_sim.mjs`, which also has a reflection delay
  sweep.
- **R20-F03.** Boundary tests pin the onset rule's limits, the shape
  threshold and the band.
- **The write-ups.** The volume series and order check.

The simulation also shows a limit the current rule does not remove (R21-F01).
Under a strong reflection, a click near the threshold, where the threshold
detector fires, can be at most 3 ms early, and the run still passes. One
timed by the matched filter alone has no bound. In simulation, the worst
seen over 4 seeds was 4.5 ms early at gain 0.85 and 7.1 ms at gain 1.0. Most
onsets in the iPad's 12/16 runs are of this kind. On this iPad, in its position, the matched filter read
0.83–1.25 ms late.

**Done, figures checked by R21 and R22:** the volume series on the iPad, run on
2026-12-02 and recorded in `validation/ipad_bench.md`. Four runs are kept
(16/16, 12/16, 8/16, and 12/16 with Guided Access) and all PASS. One run is
excluded because the volume was changed mid-run. The worst net p95 is
81.2 ms. Guided Access made no difference. The lower volumes were one render
quantum (128 frames) later than full volume. An order check (12/16, 16/16,
12/16, in a new page session) showed that the volume level does not set
it. The trigger is not identified. It also
measured the matched filter as reading 0.83–1.25 ms late on this iPad.

**What the iPad has shown so far** (`validation/ipad_bench.md`):

- **Clicks.** Output plus capture delay is **77.3 ms p95** when scheduled
  ahead and **82.6 ms** at the deadline, net of the click's lead. These are
  upper bounds on playback-onset delay, under the 100 ms candidate target.
  The figure reproduced hours later. In runs the developer reports as below
  full volume, the old threshold detector found nothing; the developer heard
  the clicks faintly.
- **Captures.** An uninterrupted 30 s capture (reported: Auto-Lock Never) and a 300 s
  capture (reported: Guided Access on) are continuous. One 30 s capture had two interruptions
  (cause not established): the audio clock paused with no gap in the frames.
- **Server identity.** The morning's server code is not identifiable. The
  afternoon's was the reviewed `04d81f9e…`, by the coordinator's record.

`M1-ipad-006` is complete (R17), and `M1-ipad-005` is complete (R16). HEAD is
the developer's `bd350d1` ("M1:m6"), which holds M1-ipad-008's reviewed
files. Everything after it is uncommitted:

- the R23 report and the `M1-ipad-008` completion records;
- all of `M1-ipad-009`: the wording edits in the record, `onset.js` and this
  file, its packet, the R24 report and its resolution;
- all of `M1-ipad-010`: the speech-detector probe (`vad.html`, `vad.js`,
  `vad_core.js`, `vad_reference.json`, `vad_assets.json`,
  `fetch_vad_assets.py`, `vad_reference.mjs`, their tests and the server's
  vendor routes), `validation/vad_probe.md`, the bilingual records (D12,
  `goal.md` 0.5) and the R26–R28 reviews;
- all of `M1-ipad-011`: the R28, R29 and R30 fixes, the four iPad probe
  results in `validation/ipad_runs/`, their record, the
  bilingual-conversation decision, the three packets, the R29–R31 reports
  and the resolution. `vendor/` stays out of Git.

## Next action

0000000000000000. **Chapter 5 review, 2026-12-25 (`review.md`; decisions.md D16; `reviews/CH5-001`).**
   - **Built:** the boundary guard against the Tanuki's own question, answer start at the last word, one exposure decision, compound-unit cuts, the behaviour record with its page and three export tables.
   - **Checked:** see `reviews/CH5-001/packet.md`. Synthetic only.
   - **Next, on the iPad:** check A of `review.md` (Tanuki alone, no invitation), then B–G. Nothing here has run in Safari.
   - **Still the researcher's:** acoustic timing reference and limits, the 「以上です」 wording and button procedure, Japanese review and one approved voice, the frozen allocation, ethics and equipment sign-off.
000000000000000. **Saved video returns as optional, 2026-12-09 (decisions.md D15; `reviews/VIDEO-002`).**
   - The researcher will amend the protocol so that video is optional, by a separate consent.
   - The camera code is restored and gated. "Record" needs the video consent; in a study session it also needs `config/video_approval.json` approved for that consent version (currently not approved), so for now only development sessions can record.
   - Retention follows the research-data rule (recorded as a rule, not a date).
   - Checked: 490 Python and all JavaScript tests; `tools/check_question_flow.mjs --video` with Edge's fake camera (camera tap, ● 録画中, one complete MP4 per story, Stop closes the camera). Not yet run on the iPad.
00000000000000. **Microphone check and listening level, 2026-12-09.**
   - **Why:** in P01-S01 and P01-Q01 the answers were 50–60 dB below full scale and only a few dB over the room noise. Little speech can be heard even amplified (for example 0.3 s of clear sound in P01-S01 p1), and the detector missed the practice Q1 answer.
   - **Built:**
     - `src/experiment/miccheck.js` and the iPad setup step: room noise, then a spoken sentence; good / quiet / too quiet / no input. Only the levels are reported, shown in the researcher page's health.
     - The scoring page's Listening volume (an automatic gain from the answer periods, or fixed); the replay's automatic mic boost. Listening copies only; recordings unchanged.
   - **Also found:** `node --check` passes a `.js` file with `import` even when it has a syntax error. A broken string in `experiment/replay.js` stopped the replay page. Fixed, and `tests/test_page_syntax.mjs` now checks every script as a module.
   - **Checked:** unit tests; headless runs (fake microphone silent → no input; looped TTS speech → good). On the iPad, not yet.
0000000000000. **Replay fixes and the loss of P01-S01's clips, 2026-12-09 (`reviews/REPLAY-002`).**
   - **Seen:** on the replay page nothing played. All DEV sessions used the development tones, but the server ran without `--dev-stimuli`, so every clip was a 404, and the first missing clip stopped the whole page.
   - **Loss (caused by this session):**
     - Re-rendering all voice sets (checkpoint B) replaced the clips of `aivisspeech-1310138976`, the set P01-S01 used on 2026-12-07. A new render is not byte-identical.
     - The previous copies were in its `.previous` folder, and I deleted that during clean-up. The WAV files were not in Git.
     - A search of the 1,032 WAV files on this PC found 0 of P01-S01's 12 clips.
     - P01-S01 was the researcher's own iPad test, not a participant. Its microphone and video recordings are intact.
     - Its replay now plays the microphone and video without the Tanuki's voice, and says so.
   - **Fixed** (after R64: archiving is in `voice_lab.render_study` via `stimulus_archive.py`, so it covers the Voice Preview's default clips and every voice set; R65 fix verification passed, 1 Minor fixed after):
     - `tools/render_voice_sets.py` copies a set into `stimuli/voices/_archive/<set>/<rendered_at>/` (outside Git) before replacing it, and never deletes an archived version.
     - The replay (`replay_api.clip_bytes`) and the iPad clip route (`experiment_server._stimulus`) look there for a session's exact clips, by SHA-256.
     - The replay also finds the development tones without `--dev-stimuli`, keeps playing when a clip is missing (with a note), and lists the newest session first (`/api/op/replay/attempts`).
     - The server's start-up message names the ready voice sets instead of saying no session can be created.
   - **iPad run, later the same day (P01-Q01, candidate allocation row P01, voice 阿井田 茂):**
     - The practice and p1 (reference) were run. Both COMPLETE, uploads complete, no faults, and no encouragement (correct for reference stories).
     - The questions ended by 回答を終える and by the researcher's mark.
     - Not yet run: a dialogue story (p2 onwards), a break, End session.
000000000000. **Question-based study migration, 2026-12-09 (`DEVELOPMENT_PLAN.md`; decisions.md D14).**
   - **A. Controller** (`src/experiment/questions.js`, runner changes; `reviews/QCTL-001`): R60 PASS_FOR_SCOPE, 6 Minor, all fixed. 34 controller and runner tests.
   - **B. Materials:**
     - 30 draft questions and the protocol instruction (`texts.json`);
     - 42 clips per voice set;
     - the materials check;
     - development question tones;
     - thresholds 1.0/1.5/2.0 and the regenerated `candidate-dev-2`.
     - All 18 voice sets were re-rendered with the question clips (42 clips each; every set passes the server's clip check; fumifumi still fails its lip-sync check and stays out). The engines were started locally for this and stopped afterwards.
   - **C. Server and pages** (`reviews/QUI-001`: R61 PASS_FOR_SCOPE, 7 Minor, all fixed; the server listen backlog was raised to 64 after intermittent headless failures):
     - camera refused and the video routes removed;
     - Japanese only, consent with the two secondary-use choices, protocol and retention recorded;
     - the completion mark bound to the open answer;
     - Stop available outside a story;
     - the iPad page with 回答を終える, larger text and a fixed 実験をやめる;
     - the researcher page with Q1/Q2/Q3 status and answer timers.
     - Synthetic browser runs: `validation/question_flow_synthetic.md`.
   - **D. Scoring, export and replay** (`reviews/QSCORE-001`: R62 NEEDS_FIXES, 2 Major and 3 Minor; R63 found both Majors FIXED and passed, with 5 Minor fixed after):
     - answer windows;
     - units counted once per story;
     - spoken onsets per answer;
     - per-answer live and reference cuts;
     - per-protocol thresholds, with earlier sessions apart;
     - ~20% double scoring;
     - `answers.csv`;
     - the scoring page's per-answer marks;
     - answer periods in the replay.
   - **Next:** the iPad run (readability, reach, the two buttons, audio), then native review of the questions and button wording.
**Current priority, 2026-12-09 — question-based study migration:** See `DEVELOPMENT_PLAN.md` and the current-design notice in `ui/ux.md`. User requested an iPad End answer button and simpler older-adult UX. Plan specifies question-bound, idempotent completion, distinct immediate Stop, spoken/researcher fallback and no camera for the latest study. *Updated later on 2026-12-09:* the runtime now runs this design (entry below; decisions.md D14). Timer accounting, instruction frequency and timeout progression were decided by the researcher; multi-question secondary scoring remains open. Older next-action entries below describe historical work and do not authorize camera use in the revised study.

00000000000. **Replay page, 2026-12-09 (`experiment/replay.html`, `replay_api.py`, `tests/test_replay_api.py`; not yet reviewed).**
   - **Built:** an operator-only page that rebuilds one attempt: the Tanuki speaking the session's own clips and lip-sync tracks (hash-checked against the session's manifest) at the logged audible-start estimates, beside the saved camera video and the microphone recording, with a timeline. A reconstruction, not a screen recording; the page says so. Writes nothing.
   - **Checked:** P01-S01 p3 loads and plays in headless Edge (muted, no devices). The mouth opens during clips and holds when paused. Software rendering gave only a few frames per second, so smoothness is unchecked.
   - **Finding (P01-S01 recordings):** the participant's speech after recall start is about 55–62 dBFS RMS, roughly 10 dB below the Tanuki leaking from the loudspeaker (about 46–48 dBFS). The camera shows the participant about 1 m from the device. The camera files have no audio track by design (`microphone.wav` is the only sound).
   - **Finding (P01-S01 p4):** the completion mark was accepted during the INSTRUCTION phase (clock 139.71; instruction audible until 145.56), so the attempt ended `COMPLETION_CANDIDATE` with no recall period (`recall_zero` null). Whether a completion mark before recall should be refused is open.
0000000000. **iPad run with saved video, 2026-12-07 (P01-S01; `validation/ipad_e2e_2026-12-07.md`).**
   - **Ran:** Safari recorded MP4 (H.264, 1280×720, 30 fps). Five trials (practice, p1–p4); audio and video complete for all, no faults. Both kinds of Stop closed the microphone and camera within 1 s.
   - **Finding:** the microphone hears the Tanuki's own voice. Every trial has 6–9 `early_speech` flags that follow the clip's sentences. Next: classify detections that overlap playback, and check whether leakage can arm the timer at recall zero.
   - **Not covered:** break, reload during a break, End session.
   - **Fixed after the run:** operator and iPad links use hex credentials. A trailing `_` was lost when the link was pasted from chat, so every request got 403. The pages also reload when a new link is pasted into an open tab.
000000000. **Researcher decisions, 2026-12-07.**
   - **Voices:** keep every voice as a UI option, at its optimal speed. `tools/render_voice_sets.py` rendered a full set for **18 of 19** voice/styles into `stimuli/voices/`. All pass the clip screen. fumifumi repeatedly fails the lip-sync check and is not offered (`validation/mouth_live.md`). Setup has a Voice list; the session keeps the chosen set.
   - **Saved videos:** kept 5 years on the local PC (`video.json` `retention`, `tools/retention_report.py`).
   - **iPad run:** deferred by the researcher.
   - **R58 (E2E-002 round 2):** both R57 Majors were fixed, and a new Major was found (R58-F01: a Stop with no running trial was ignored). It is fixed, along with R58-F02–F04. R59 then **passed** (7 Minor, fixed). E2E-002 is complete for its scope. The iPad checks are pending.
00000000. **End-to-end system from `ui/ux.md` and the story draft (2026-12-06; decisions.md D13; reviews E2E-001, E2E-002).**
   - **Decisions (researcher):**
     - camera: full (off / preview only / saved video);
     - recording periods: trials and practice; ratings typed;
     - P00 and S07–S09 and the rating wording loaded as marked drafts.
   - **Materials:**
     - texts and keys loaded, with the draft examples;
     - `tools/check_materials.py` (duration ±15% screen, silences, peaks, review sheet).
   - **Scoring (story draft):**
     - wrong versions, unresolved pairs and unscorable units;
     - rule-4 consistency;
     - prefix and set accounting (retained / lost / net) at the live cutoff and at each reference cut;
     - the both-trials primary rule, plus a single-trial sensitivity analysis;
     - the 2×2 agreement table;
     - the double-scored subset (`tools/select_double_scoring.py`);
     - `annotations.csv`.
   - **Researcher workspace:**
     - Setup: research ID, language, consent confirmation, camera mode and failure policy;
     - the plan from the allocation table;
     - separate health badges, time-stamped notes, an export button and the score link.
   - **Allocation:** `allocation.py` and `tools/allocation_report.py` check goal.md §8. The table in the repository is a development **candidate**; only a frozen table makes study sessions.
   - **iPad:**
     - the camera has its own tap and truthful labels;
     - saved video per attempt (`src/experiment/video.js`; the server joins the pieces and records gaps and the unmeasured alignment);
     - a Stop closes the microphone and camera.
   - **Evidence:** a full synthetic session in headless Edge with synthetic devices (`validation/e2e_synthetic_session.md`). Not shown: Safari on the iPad, real speech, audio–video alignment.
   - **Reviews:**
     - E2E-001: R55 NEEDS_FIXES; fixes verified by R56 except R56-F01, now fixed and in the R57 recheck.
     - E2E-002: R57 NEEDS_FIXES (2 Major, 13 Minor), all addressed; R58 fix verification in progress.
   - **Added after R57:**
     - End session (Finished state);
     - `tools/approve_stimuli.py`: only approved, non-draft materials make study sessions;
     - reliable state reports from the iPad;
     - a frozen allocation must record its reference roles and the acceptance of any imbalance.
   - **Next iPad run** (about 15 min):
     - the camera tap and labels;
     - one saved-video trial;
     - a Stop that turns the mic and camera off;
     - a reload during a break;
     - the matched voice speeds by ear.
   - **Waiting for the researcher:**
     - native review of the drafts;
     - the frozen allocation table;
     - the study voice;
     - the video purpose, retention and access (goal.md data inventory).
0000000. **iPad run, 2026-12-06 (DEV-05 and the Voice Preview; `validation/mouth_live.md`, `validation/ui_break_ipad.md`).**
   - **Boy's mouth:** the tongue looks good; the 3D teeth did not, and were removed (tongue only). Voices and lip sync now seem normal.
   - **Pace:** the researcher judged morioki best at 0.9×. `tools/match_speaking_rate.py` matched every voice's speaking rate to it, within ±3%, and wrote `config/voice_speeds.json`, which the Voice Preview reads as default speeds.
   - **Break and ratings:** the t1 rating form appeared without a reload; the iPad confirmed it closed capture with no fault; re-enable worked; t2 recorded.
   - **Still to see on the iPad:**
     - a reload *during* a break (the reload happened after End break);
     - the microphone indicators going off;
     - several breaks in one session;
     - whether the matched speeds sound equally paced.
000000. **Scoring and results export (2026-12-05, `M5-001`).**
   - The iPad looks for LIPSYNC-001/002 are deferred by the researcher (Voice Preview with Boy's model; no microphone).
   - `scoring.py`:
     - checks scorer and adjudicator sheets: seven units, each credited one with an evidence time, on the attempt's audio clock;
     - sets the scored interval: instruction end to the earliest of the annotated 「以上です」 onset, the cap or a stop/fault (`goal.md` §7);
     - counts full-recall, initial-segment and after-response units;
     - gives participant means per threshold, paired differences 0.5−1.0 and 2.0−1.0, t-based 95% intervals, and Cohen's kappa between scorers.
   - Missing, unscored, aborted and faulted trials keep their status and are never zero.
   - Research-owned rules are explicit settings marked "proposal", with a digest, in every export (`scoring.RULES`): the initial-segment boundary, deviations, the minimum number of trials per condition, and which attempt is analysed.
   - `tools/export_results.py` writes CSV/JSON summary tables outside the repository and never overwrites an export.
   - Known-answer fixture tests: `tests/test_scoring.py`.
   - **`M5-001` complete** (R45 NOT_READY: 3 Major and 7 Minor fixed; R46 PASS_FOR_SCOPE: 7 Minor fixed). Each sheet declares its time basis (`audio_clock`). The export now also carries the controller's flags, faults and recording gaps, refuses times outside the recording, and keeps no-speech timeouts and development sessions apart.
   - **`M5-002` offline reference cuts, complete** (R47 PASS_FOR_SCOPE; 5 Minor fixed).
     - `analyse_reference.py` places a cut at each threshold (or no-cut, with the reason) from the detector events the iPad recorded, with the controller's own rules.
     - Each scored reference attempt counts the units said before each cut; the export writes `reference_cuts.csv`.
     - Evidence:
       - 180 synthetic streams run through the live controller (`trial.js`) at 0.5, 1.0 and 2.0 s give the same deadlines (`tests/fixtures/reference_parity.json`, checked from both languages);
       - on the real dev sessions, 3 of 3 committed encouragements are reproduced, and a ledger replay through the controller at all three thresholds agrees in 30 of 30 attempt-thresholds (`tools/check_reference_cuts.py`).
     - Open research decision: whether the reference analysis counts units before each cut (as now) or uses the draft's gain/loss accounting.
   - **`M5-003` scoring page complete** (R48 NOT_READY: 2 Major and 5 Minor fixed; R49 NOT_READY: 1 new Major fixed with version-checked saves; R50 PASS_FOR_SCOPE: 2 Minor fixed).
     - `experiment/score.html`/`score.js` with the operator-only routes in `score_api.py`:
       - lists attempts, blind to the pause condition;
       - plays each recording as 16-bit audio (the source is unchanged);
       - records units, evidence times and the completion onset with **Mark now**, on the session clock;
       - saves checked sheets and keeps earlier versions.
     - Checked headless (Edge, muted) end to end: player positions 0.6 and 1.0 s saved as clock 90.6 and 91.0; the adjudicated attempt scored 2.
   - **`M5-004` draft transcription complete** (R51 NOT_READY: 1 Major and 7 Minor fixed; R52 PASS_FOR_SCOPE: 3 Minor fixed). The researcher approved the install on 2026-12-05.
     - `tools/install_whisper.py`: whisper.cpp b5454 CPU+BLAS and large-v3-turbo q8_0, pinned and SHA-256 checked, in `runtime/whisper/`.
     - `transcribe.py`: writes `transcript.json` per attempt as a machine draft, on the audio clock, never over a corrected one.
     - The scoring page shows the draft with clickable times.
     - Synthesized scripts: exact on 7 instruction clips, 0.967 on 4 encouragement clips (kana/kanji only). Real speech is not measured (`validation/transcription.md`).
   - Researcher asked (2026-12-05) about blind scoring: whether scorers may see each other's sheets before adjudication. An explanation was sent; the decision is pending.
   - **`UI-001` break and rating controls complete** (R53 NOT_READY: 2 Major and 5 Minor fixed; R54 PASS_FOR_SCOPE: 3 Minor fixed). A break closes the iPad's microphone after the last recording is saved; resuming needs the labelled tap again.
   - **Pending on the iPad:**
     - the LIPSYNC-001/002 looks: teeth, mouth movement, lip sync;
     - the break: the microphone light off, the re-enable, a reload during a break, several breaks.
   - **Pending from the researcher:**
     - the rating question wording (`config/ratings.json` is a placeholder);
     - blind scoring (whether scorers see each other's sheets);
     - the P00/S07–S09 texts, the allocation table, and the voice choice.
     - Start/End break between trials only: the iPad shows a rest screen, Start is refused during a break, and both are logged.
     - Stop carries a reason (rest, withdrawal, distress, other), recorded as `researcher_<reason>`.
     - The two five-point ratings after each trial (`ratings.py`, `config/ratings.json`) take 1–5, skipped or n/a. The interruption question is n/a when no encouragement played. Saves are version-checked; the export carries the ratings.
     - The question wording is a **placeholder** until the researcher supplies it.
     - Researcher page checked headless with a simulated iPad. The iPad's rest screen is not yet seen on the iPad.
00000. **Boy's 3D teeth, mouth movement, other techniques and live use (2026-12-05, `LIPSYNC-002`, `validation/mouth_live.md`).**
   - iPad Voice Preview after LIPSYNC-001: loudness even across voices; the painted teeth looked artificial.
   - Now:
     - 3D teeth, gums, tongue and a shaded back wall, drawn through a stencil of the mouth gap (`addMouthInside`);
     - consonant narrowing, short-vowel undershoot and half-strength devoiced vowels (`lipsync_timing.events`);
     - Boy's お and う toned down (`BOY_MAP`).
   - Also tried: a trained vowel recogniser with forced alignment. It is about 100× faster, a candidate for live speech, but less accurate (0.72–0.79 against 0.83–0.89).
   - Live and real-room considerations are recorded.
   - Next:
     1. **`LIPSYNC-002` complete** (R43 NOT_READY: 1 Major and 3 Minor fixed; R44 PASS_FOR_SCOPE: 2 Minor fixed). `node tools/check_mouth_inside.mjs` checks that the teeth stay inside the lips.
     2. An iPad look: Voice Preview with Boy's model (no microphone).
**UI/recording design, 2026-12-05:** `ui/ux.md` specifies participant/researcher layouts, extended task-period audio, separate camera preview/video states, review/scoring/export, data inventory and acceptance checks. `UI-UX-001` documentation review findings fixed and independently verified. No capture or implementation performed; camera and extended recording require finalized research scope/consent before participant use.

**Materials proposal, 2026-12-05:** `STORY_COMPLETION_AND_EVALUATION_DRAFT.md` supplies P00 and S07–S09 drafts, seven-unit keys and a thesis-aligned evaluation proposal. Two fresh-context documentation reviews passed for draft scope; three minor clarifications were incorporated (`reviews/STORY-DRAFT-001/resolution.md`). Researcher acceptance, native-language review and pilot evidence remain pending. These texts are drafted but not copied into active `texts.json` or rendered. Earlier statements that no drafts exist are superseded by this note.

0000. **Lip-sync timing and Boy's teeth and tongue (2026-12-05, `LIPSYNC-001`, `validation/lipsync_timing.md`).**
   - DEV-04 on the iPad: Boy's dark mouth looked natural. The researcher asked for teeth and a tongue, as in Boy's chart, and said the lip sync still looked odd.
   - Cause: the old track spread moras evenly and warped them to loudness. On 40 Nemo clips with known timing it showed the spoken vowel in 0.25 of open frames (median).
   - Now (`lipsync_timing.py`):
     - Nemo voices use the engine's phoneme lengths: 0.93.
     - AivisSpeech voices are aligned to three timed Nemo reference voices: 0.80, vowel onsets within a median 16 ms.
     - Study renders need Nemo running.
   - Boy's mouth gap is painted with teeth, a tongue that rises with い/え/う, and a lip edge.
   - Next:
     1. **`LIPSYNC-001` complete** (R41 NOT_READY: 1 Major and 4 Minor fixed; R42 PASS_FOR_SCOPE: 1 Minor fixed).
     2. An iPad look: Voice Preview with Boy's model and a few voices (no microphone).
000. **First iPad run of the experiment pages done (2026-12-04, `validation/experiment_ipad.md`).**
   - Sessions DEV-01 (existing model) and DEV-02 (Boy's model) ran correctly:
     - all uploads verified, with no capture gaps;
     - detector lag 3.3 ms (p95);
     - steady 36 ms frames;
     - the tones were not detected as speech;
     - screen lock ended the trial as FAULT.
   - Fixed during and after the run; **`IPAD-001` complete** (R39 NOT_READY: 1 Major and 3 Minor fixed; R40 PASS_FOR_SCOPE: 3 Minor fixed):
     - Silent-mode audio (`audioSession`);
     - startup status and the local-store timeout on the iPad;
     - the `#sid=` reopen link;
     - Boy's dark mouth interior (`uncoveredFaces` and `markMouthInterior`);
     - the iPad link as a QR code on the researcher page (`ipad_qr`, segno 1.6.1).
   - Next:
     1. The Voice Preview on the iPad's speaker (Part 2; no microphone).
     2. A quick look at Boy's mouth on the iPad, including the thin upper-lip strip at O and U (R40 note).
   - Then, when the P00 and S07–S09 texts arrive: choose a voice, render the 12 clips, and run the acceptance check with both engines stopped.
00. **`M4-001` and `M2-001` are complete (2026-12-04; R37 and R38 PASS_FOR_SCOPE).**
   The iPad run they called for is item 000.
0. **`M3-001` is complete (2026-12-02).** Next: run the experiment pages on the
   iPad with the development clips (this opens the iPad's microphone). Check
   on the device: the capture timeline (gaps, rewinds), the detector's
   decision lag, Safari's output latency, speaker leakage into the detector
   during the story and the prompt, and screen lock/app switch as faults.
   Then M4 (the Tanuki animation in the participant view).
1. **`M1-ipad-010` is complete** (R28 PASS_FOR_SCOPE, 2026-12-02): the
   speech-detector load-and-cost probe (`validation/vad_probe.md`).
   - **iPad run (2026-12-02): 4 of 4 PASS.** These were Silero on ORT 1.31.1
     (30 s and 5 minutes), TEN VAD, and Silero on ORT 1.22.0. Outputs
     matched Node within 5×10⁻⁶. Back to back, each detector used under 1%
     of its frame. At the live pace the 1 ms clock only bounds the cost
     (R29-F01, R30-F01, R31-F01): on average at most 9.4% (Silero) and
     12.4% (TEN VAD) of a frame, and under 12.5% for the slowest call of
     either. Silero
     showed no slowdown of 1 ms or more over 5 minutes. Memory is not
     measured. The results and their limits are in
     `validation/vad_probe.md`, "iPad results".
   - **`M1-ipad-011` is complete** (R31 PASS_FOR_SCOPE, 2026-12-02): the
     R28-F01..F03 fixes, the iPad results and the bilingual-conversation
     records. See `reviews/M1-ipad-011/resolution.md`. The updated probe
     page has not run on the iPad, and Safari's events on a screen lock are
     unverified.
   - **Decided 2026-12-02:** conversation mode is bilingual too (R26-F02,
     D12, `goal.md` 0.5).
2. **Then:**
   - live microphone cost. Its per-call detector cost must be measured in a
     way the 1 ms clock cannot bias, for example by timing groups of calls
     (R29-F01, R30-F01; `validation/vad_probe.md`);
   - the detector's end-of-speech delay;
   - offline accuracy in Japanese and English (D12) with the same runtime
     under Node: Silero against TEN VAD, WebRTC VAD and an energy baseline.
3. **Output delay alone,** needed for recall time zero and the avatar
   (R17-F05), needs a method, because the round trip cannot separate it.
4. **Bilingual (D12, `goal.md` 0.5):** the English materials, the English
   voice and the protocol change are research-owned. They are listed in
   `goal.md` section 14.
5. Research-owned decisions carried from `goal.md` §14, including the 0.4
   data flow and the connection-loss timeout.

Do not install Nemotron; M7/M8 come after the experiment's engineering
acceptance.

## Avatar clock adapter behaviour

- The renderer plays **no audio**. The controller owns playback; the browser
  gets position snapshots and drives `playTrack(track, getTime)`, which is
  audio-free by design.
- `getTime` returns **file time** — seconds from the start of the complete WAV
  including its leading silence — because that is how the mouth track is
  indexed.
- The adapter extrapolates from **snapshot arrival**, not from the
  controller's clock, because the two processes do not share a time base
  (`decisions.md` D9). The cost is a mouth that lags by the transport latency;
  that bias is stated and never subtracted out.
- A **stale clock is a fault**: past 250 ms with no update the adapter stops
  and reports it, rather than extrapolating forever and holding the mouth open
  on a silent Tanuki. An external-clock track has no end event of its own.
- The controller publishes two things the renderer cannot infer
  (`decisions.md` D10): `pre_roll_s`, so the mouth does not move during the
  output latency before a clip is audible, and `ended_reason`, so clip end is
  distinguishable from an operator stop on an idle snapshot where `file_time`
  and `duration` are both zero. Both were found by the cross-language trace
  check, not by inspection.
- **Visual synchronisation is unverified and NOT_RUN.** Nothing here plays
  audio, so no claim about the mouth matching speech follows from any test
  passing.

## Session preflight behaviour

Implements the recorded operating decision: **measure the configuration at the
start of every session, store the measurements with the session, and let
development proceed** rather than waiting for a frozen tolerance.

- Devices are pinned by identity (`DeviceIdentity.key()`), never by index. A
  pinned device that is absent or ambiguous **blocks** the session; the
  preflight does not fall back to another device, because a session's timing is
  a property of its devices.
- Timing worse than the configured target records a `WARN`, surfaces to the
  operator and goes into the session record — it does not refuse the session.
  `timing_policy.blocking` flips that for participant collection once a
  tolerance is frozen.
- `no_early_output`, the detector profile, disk space, stimulus hashes and a
  missing data root are blocking checks.
- **The microphone is not opened unless `preflight.check_capture` is explicitly
  enabled.** It is off in `config/experiment.json`. A disabled check reports
  `NOT_RUN`, never `PASS`.
- A report containing any `NOT_RUN` or `BLOCKED` check never calls itself a
  pass; `verdict` and `may_start` are separate questions.
- `acoustic_onset` is permanently `NOT_RUN` until a reference channel exists,
  and no code path can label a value `measured`.

Run it with:

```text
python preflight.py --config config/experiment.json --out <report.json>
python preflight.py --config config/experiment.json --check-capture   # opens the mic
```

## Milestone ledger

| Milestone | Status | Evidence / pending condition |
|---|---|---|
| M0 specification/review | `goal.md` 0.4 (iPad platform) reviewed: `M0-platform-004` complete (R13); research-owned decisions open | `goal.md`, `decisions.md` D11, historical design review |
| M1 audio feasibility | **Restarted for the iPad under 0.4.** iPad bench built and reviewed (`M1-ipad-005` complete, R16). First iPad runs on 2026-12-01: round trip 77.3 ms p95 net when scheduled ahead (PASS against the candidate target); uninterrupted 30 s and 300 s captures are continuous; in the one interrupted run the audio clock paused with no gap in the frames (`validation/ipad_bench.md`). The Windows-native layer (device/timing layer, preflight, avatar adapter) is built and reviewed, and is now PC reference only | `validation/audio_spike.md`, `validation/avatar_clock.md`, `validation/hardware_2026-11-22.md`, `reviews/`; capture FAIL on WASAPI (HW-1); acoustic onset measured on one output through the microphone path, without an electrical reference (HW-2); visual synchronisation NOT_RUN |
| M2 materials/tooling | **Voice Preview and render tooling: `M2-001` complete (R38)**: `voices.py` (AivisSpeech and VOICEVOX Nemo, common loudness -20 dBFS, lip-sync track built and verified per clip), `tools/voice_lab.py` + `experiment/voice_lab.*` (audition on the iPad with the Tanuki; choose a voice; render 12 clips to `stimuli/study/` with a manifest of versions, IDs, speeds, durations, hashes). The experiment server plays only that set and refuses a session while any file is missing or changed. Texts: `stimuli/source/texts.json` has S01–S06 (original draft) and both scripts; **P00, S07–S09 and the allocation table were not received** | Installed 2026-12-04 at the developer's request: morioki, fumifumi, みちのくあいり, 阿井田 茂, らせつん from AivisHub (ACML 1.0) into AivisSpeech 1.2.0, and VOICEVOX Nemo engine 0.26.0 (Windows CPU, SHA-256 checked) in `runtime/nemo/`; all 19 audition rows are installed (`tools/install_voices.py`, SETUP.md). AivisSpeech output varies slightly between runs (instruction 12.04 s vs 12.36 s), so clips are rendered once and replayed |
| M3 controller | **Built 2026-12-02; `M3-001` complete (R32 NOT_READY, 6 Major and 6 Minor fixed; R33 PASS_FOR_SCOPE, 1 Minor fixed). Not yet run on the iPad.** Decisions: `src/experiment/pause.js` (port of timing.py, checked against a Python-generated fixture) and `trial.js` (section 6 state machine). Wiring: `capture.js`, `runner.js` (ticks from the capture worklet, clip ends from the schedule, Stop/fault/completion applied at once), `upload.js` (chunks kept on the iPad until the server verifies the attempt). Pages: `experiment/ipad.html` (the microphone opens only on a labelled tap; a "Microphone on" indicator stays visible) and `experiment/researcher.html`. Server: `tools/experiment_server.py` (operator credential, per-session iPad capability, one controlling page, relay) and `session_store.py` (float32 WAV, gaps and overlaps kept apart, never filled). Headless PC run: three trials ended as expected; the 0.5 s prompt was committed 2 ms after its deadline | `tests/test_trial.mjs` (21), `tests/test_runner.mjs` (26), `tests/test_pause_parity.py` (2), `tests/test_experiment_server.py` (23), `validation/experiment_headless.md`; open: iPad run, speaker leakage into the detector, the Tanuki animation (M4), server restart loses in-memory relay state; connection loss is detected by a 2 s heartbeat with a 4 s timeout, untested against a real network drop |
| M4 interface | **Tanuki in the participant view: `M4-001` complete (R37)**: two models, per-session choice, mouth on the audio clock, display loss ends a trial and needs a reload; headless only | Not run on the iPad; researcher break/rating controls not built |
| M5 analysis/export | Not started | No implementation evidence |
| M6 experiment validation | Not started | Final-hardware tests and research gates pending |
| M7 model feasibility | Not started | RTX 2080 Ti compatibility/performance unverified |
| M8 conversation | Not started | No local conversation pipeline |

## Open gates

`goal.md` §14 is the decision list. Sharpened or added by M1 evidence and by
round-1 review:

- **iPad, speaker and microphone.** The iPad model, iPadOS/Safari version,
  and built-in or external loudspeaker and microphone are not chosen.
  Headphones are ruled out. Developer + research director, M1/M6. (The PC
  findings HW-1..HW-5 are history under 0.4.)
- **The 0.4 data flow.** Audio is buffered on the iPad and streamed over the
  room network to the local server. Research director/university, before
  collection.
- **Measured timing tolerance and calibration method.** Onset figures are
  estimates from PortAudio latency reporting, except the microphone-loopback
  measurement of 2026-11-22 (`validation/hardware_2026-11-22.md`). That
  measurement still lacks an electrical reference, so output and input error
  cannot be separated (HW-2) before any tolerance can be verified. The preflight now
  accumulates per-session measurements that a tolerance could be frozen from.
- **Detector profile** (`timing.DEFAULT_PROFILE`: 32 ms frames, 96 ms minimum
  speech, 150 ms hangover). Shapes where a speech offset lands; part of the
  frozen manipulation.
- **Which reading of "where speech ended" the live deadline counts from** —
  `run_end` (the in-speech run including hysteresis-band frames) or
  `last_strong` (the last frame above the speech threshold). This is now a
  `PauseTimer` configuration option recorded with each trial, default
  `run_end`. Both readings are recorded per event; they differ by the band
  dwell, which directly changes how much silence a participant received before
  the prompt. It governs the manipulation, not only the analysis.
- **The lateness budget** beyond which a deadline becomes a
  `deadline_already_past` deviation rather than a prompt (engineering default
  50 ms).
- **Whether a trial containing a counted recorder-side gap is analysable.**

Final materials and allocation, operational policies, scoring boundaries, data
governance and reconciled research approvals remain as in §14. None of these
block unrelated synthetic engineering. Live conversation is a later milestone
and cannot alter experiment behaviour.

## Resume contract

On each handoff update this file with the active checkpoint, actual changed
files, checks run (including failures), review packet/verdict, unresolved
finding IDs, owned running processes and the exact next action. Re-read actual
files before trusting a stale status entry. Preserve history in
review/validation records rather than appending duplicate status prose here.

No long-running process is owned by this session: every check is a short-lived
command that exited on its own. No file outside `09_nemotron` has been
modified; `08_avisspeech` is untouched.
