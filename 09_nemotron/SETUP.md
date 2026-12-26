# Setup

How to prepare a Windows PC and the participant iPad for `09_nemotron`. Commands are for PowerShell, run from this folder (`C:\Users\suraj\Downloads\Tanuki\09_nemotron`) unless stated otherwise. For what to run day to day, see [README.md](README.md).

Nothing here sends participant data anywhere. Downloads (speech detector, voice models, voice engine) happen once, during setup.

## 1. Software on the PC

| Need | Version used | For |
|---|---|---|
| Python | 3.13 | server, tools, tests |
| Python packages | `requirements.txt` (numpy 2.3.5, sounddevice 0.5.5, scipy 1.16.3, segno 1.6.1) | |
| Node.js | 24 | JavaScript tests |
| Microsoft Edge | any current | optional: headless page checks |
| Blender | 5.1 | optional: re-exporting Boy's Tanuki |
| AivisSpeech Engine | 1.2.0 (`../08_avisspeech/runtime/Windows-x64/run.exe`) | voice preview and rendering only |
| VOICEVOX Nemo engine | 0.26.0 (`runtime/nemo/`) | voice preview and rendering only; also times the Tanuki's mouth for AivisSpeech voices (keep it running while rendering) |
| whisper.cpp | 1.9.5, release b5454, CPU build with OpenBLAS (`runtime/whisper/`), model `ggml-large-v3-turbo-q8_0` | optional: draft transcripts for scoring (`python tools/install_whisper.py`, about 0.9 GB, SHA-256 checked) |

```powershell
python -m pip install -r requirements.txt
python tools/fetch_vad_assets.py          # pinned speech-detector files into vendor/vad/ (hash-checked)
python tools/verify_snapshot.py --baseline # the Tanuki renderer, both models and the detector files are intact
```

`model/`, `vendor/` and `runtime/` are excluded from Git; `asset-provenance.json` and `tools/vad_assets.json` record their hashes.

**Boy's Tanuki** (`model/boy/`) is exported from `../Boy/Suraj_Tanuki.blend`, which is only read, never saved:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe" -b ..\Boy\Suraj_Tanuki.blend --python tools\export_boy_model.py
```

## 2. Certificate for the iPad (once per PC address)

The iPad loads the pages over HTTPS from this PC.

```powershell
python tools/bench_server.py --make-cert
```

Install `.bench-cert/ca.crt` on the iPad as a profile and turn on full trust for it (Settings → General → About → Certificate Trust Settings). Remove the profile when the study ends. If the PC's network address changes, run `--make-cert` again.

## 3. Voice engines (stimulus preparation only)

Start them on this PC only (`127.0.0.1`); they are needed for the Voice Preview and for rendering, not for running sessions.

```powershell
# AivisSpeech (port 10101)
Start-Process ..\08_avisspeech\runtime\Windows-x64\run.exe -ArgumentList '--host','127.0.0.1','--port','10101','--disable_sentry' -WindowStyle Hidden
# VOICEVOX Nemo (port 50121), after step 3b
Start-Process .\runtime\nemo\windows-cpu\run.exe -ArgumentList '--host','127.0.0.1','--port','50121' -WindowStyle Hidden
```

**3a. AivisSpeech voices.** まお and コハク come with AivisSpeech. The other five audition voices (morioki, fumifumi, みちのくあいり, 阿井田 茂, らせつん) are installed from AivisHub by the running engine; all are under the Aivis Common Model License (ACML) 1.0:

```powershell
python tools/install_voices.py
```

**3b. VOICEVOX Nemo.** Downloads the official Windows CPU engine 0.26.0 from GitHub, checks its SHA-256 against the one GitHub publishes, and unpacks it into `runtime/nemo/` (uses the 7-Zip that ships with VOICEVOX):

```powershell
python tools/install_voices.py --nemo
```

Check: `Invoke-RestMethod http://127.0.0.1:10101/version` and `http://127.0.0.1:50121/version` answer, and the Voice Preview lists all 19 voice/style rows as installed.

To stop the engines afterwards: `Get-Process run | Where-Object { $_.Path -like '*08_avisspeech*' -or $_.Path -like '*09_nemotron\runtime\nemo*' } | Stop-Process`.

## 4. Study materials

- `stimuli/source/texts.json`: story texts, seven-unit rubrics (with draft accept/insufficient examples for S07–S09) and the two fixed scripts. P00 and S07–S09 are **drafts** from `STORY_COMPLETION_AND_EVALUATION_DRAFT.md`. They have had no native-speaker review yet (decisions.md D13); the researcher and scoring pages say so.
- After rendering, screen the clips with `python tools/check_materials.py`. It reports durations, silences and peaks. A clip flagged at ±15% from the median duration means "listen and review", never "stretch it". For a blank language-review sheet: `python tools/check_materials.py --review-sheet <file.csv>`.
- `config/allocation.json` gives the story, type and threshold each participant gets at each of the nine positions. Check it with `python tools/allocation_report.py`: it applies the goal.md §8 rules and prints the cross-tabulations.
  - The file in the repository is a **development candidate** (written with `--write-candidate`). Sessions made from it are labelled `allocation-candidate` and never count as study data.
  - The research director supplies the frozen table: `status: "frozen"`, `frozen_at`, `reference_roles` (fixed or rotating), and, when the report shows balance warnings, `accepted_imbalance` (by, at, note).
- Study sessions need **approved** clips. Once the texts, story reviews and rating wording are no longer drafts, the researcher records the approval with `python tools/approve_stimuli.py --by <role>`. The tool refuses while anything is still a draft. A study session must also be in Japanese, and each participant's row makes only one.
- Voice Preview (researcher setup only): `python tools/voice_lab.py`, open the printed `…/voice_lab.html#op=…` link on the iPad, compare voices, press **Use this voice**, then **Render the 42 study clips**. This writes `stimuli/study/` (42 WAV files: 10 stories, 30 questions, instruction and encouragement; 42 lip-sync tracks, `manifest.json`). Keep **both** engines running while rendering: an AivisSpeech voice reports no sound timing, so its mouth is timed against three Nemo reference voices (`lipsync_timing.py`). Without Nemo the render stops and says so.
- **Every voice as a session option.** `python tools/render_voice_sets.py` renders the 42 clips for every installed voice, each at its rate-matched speed (`config/voice_speeds.json`), into `stimuli/voices/<engine>-<style id>/`. It takes about 6 minutes per voice with both engines running. The researcher page's **Voice** list then offers every set whose files check out, and the session keeps the one chosen. Use `--skip-existing` to add only new voices; `--only <key>` renders one again.
- After rendering, the engines can be stopped: sessions play the saved files.

## 5. Running a session

```powershell
python tools/experiment_server.py --data-root C:\Users\suraj\tanuki-data
```

The data root must be outside this folder. Open the printed researcher link on the second device and fill in **Setup**:
- the participant's research ID (no names), the session ID and the language;
- the consent confirmation: consent is documented in the university system, its version, audio agreed, and video agreed when video is saved. Nothing is scanned or stored here;
- the camera:
  - **off**;
  - **preview only:** a framing check on the iPad, never sent or stored, and closed when the session starts;
  - **saved video:** needs video consent, plus a choice in advance of what happens if the camera fails during a trial;
- the trial plan: the participant's row of the allocation table, or a typed development plan.

Then choose the Tanuki model, create the session, and open the iPad link in Safari on the participant iPad: scan the QR code the researcher page shows with the iPad's Camera, which avoids copying the long link by hand. Close older Tanuki tabs on the iPad first. Turn off Silent mode and turn the volume up. To reopen a session's researcher page later, add `&sid=<session id>` to the researcher link. **Tapping "Turn on microphone and sound" on the iPad turns on its microphone.**

**Camera.** With a camera mode, the iPad first shows a separate **カメラをオンにする · Turn on camera** button. The camera turns on only with that tap, and its label always says what it is doing: off, preview (not saved), on (records during trials), or ● recording. Saved video records only during trials and practice, as MP4 (or WebM), next to the microphone recording. The microphone recording stays the one used for timing and scoring. If any stimulus file is missing or changed, the researcher page names it and no session can be created.

**Breaks and stops.** **Start break** and **End break** work between trials only.

1. **Start break.** The iPad first finishes saving the previous trial's recording (a few seconds). It then turns its microphone and audio off; the "マイク オン" light goes out. Only then does it show the rest screen. The researcher page says "waiting for the iPad to close its microphone…" until the iPad confirms, and End break stays disabled until then.
2. **End break.** On the iPad, tap **Turn on microphone and sound** again; this turns the microphone back on. No trial can start before that tap.

A rest request *during* a trial is a **Stop**: choose its reason first (rest, withdrawal, distress, other). The reason is saved with the trial, and the trial is never resumed. After any Stop (the researcher's, or the participant's やめる), the iPad turns its microphone and camera **off** once the attempt is saved. Continuing needs the labelled taps again (ui/ux.md §2).

**Saved video retention.** Saved videos are kept for 5 years on this PC, in the research-data root (decisions.md D13). Each attempt's `video.json` records its keep-until date. `python tools/retention_report.py --data-root <dir>` lists the videos and which are past that date. It never deletes anything: deletion is done by hand, under the approved procedure.

**End of the session.** After the last trial, press **End session**. The iPad closes its microphone and camera and shows ありがとうございました, and nothing more can run in that session. Between trials the microphone (and, with saved video, the camera) stays open but records nothing, and the iPad's label says so.

**Notes and status.** The researcher page shows separate states: microphone, audio recording, camera, video and verified uploads, never a single green light. Operator notes are time-stamped into the event log and never shown on the iPad.

**Ratings.** After each trial, ask the two five-point questions aloud and record the answers in **Ratings after each trial**: 1–5, "skipped" if not answered, or "n/a" for the interruption question when no encouragement played. The question wording in `config/ratings.json` is the **draft** candidate wording from the story draft. It is not yet reviewed or approved, and the page says so.

For development without the study clips: `python tools/make_dev_stimuli.py`, then add `--dev-stimuli` to the server command (synthetic tones; never for participants).

## 4b. Video (optional for each participant; decisions.md D15)

Tick **Video of the face agreed** only if this participant gave the separate video consent. Then set **Camera** to *Record* and choose in advance what happens if the camera fails during a story.

In study sessions this is allowed only after the amended protocol and consent form are approved. Record that in `config/video_approval.json`: set `approved` to true, fill in `approved_by` and `approved_at`, and list the consent form versions that include the video item in `consent_versions`. Until then only a development plan can record video, and those sessions are never study data.

On the iPad, tap **カメラをオンにする** first, then **Turn on microphone and sound**. The picture shows only during setup, for framing. During each story the indicator reads ● 録画中, and one video file per story is saved next to the audio. Review it on the replay page.

## 5. Microphone check (each time the microphone is turned on)

After **Turn on microphone and sound**, the iPad shows **マイクのチェック**. Tap it:
1. 2 s of quiet (the room noise);
2. then the participant says 「今日は、よろしくお願いします」 in their normal voice (5 s).

The iPad says 「よく聞こえています」 (good), 「少し小さいです…」 (move closer) or 「声が小さすぎます…」 (too quiet). The researcher page shows the levels under Recording health. Only these levels are kept: the check records no audio. Repeat it until it says good (the iPad about 40–50 cm from the participant, or a close microphone), then tap **Continue**. A Start from the researcher page also ends the check. The thresholds are engineering defaults (`src/experiment/miccheck.js`): voice at least −40 dBFS and 15 dB above the room for "good"; under 8 dB above the room is "too quiet".

## 5a. Replay

The printed **replay page** link (`…/experiment/replay.html#op=…`, also the **Replay** tab on the researcher page) rebuilds one attempt from the saved data. It shows the Tanuki speaking the same clips with the same lip-sync tracks at the times the iPad logged, beside the saved camera video, with the microphone recording and a timeline (clips, recall period, microphone level, live speech detections).

It is a **reconstruction, not a screen recording**:
- clip times are the scheduled time plus the reported output latency;
- the video is placed at the time recording was requested, so its offset from the audio is not measured.

The camera video has no sound by design; the participant's voice is in `microphone.wav`, which the page plays (with an adjustable boost). The microphone also picked up the Tanuki from the loudspeaker. Operator only; the page shows the participant's face and voice. It writes nothing.

## 5b. Scoring and results

While the experiment server runs, open the printed **scoring page** link (`…/experiment/score.html#op=…`) on the researcher's device. It plays each attempt's recording and does not show the pause condition.

1. Enter your scorer ID.
2. Choose an attempt and listen.
3. For each story unit the participant recalled, press **Mark now** where it was said. Mark the spoken 「以上です」 onset the same way.
4. Save.

The page saves times on the session clock from the player's position, so never type a time read from another audio player.

Independent scorers score first. The adjudicator then ticks **Adjudicate**. The page starts from the adjudicator's own sheet, if they saved one.

**Only the adjudicated sheet is scored,** so it must hold every final decision: each unit's credit and evidence time, the 「以上です」 onset, the outcome and any deviations. An adjudicated sheet saved with only an outcome scores 0 units.

Each sheet is checked when it is saved, and earlier versions are kept under `scores/history/`. Sheet names that differ only in letter case are refused, because Windows file names ignore case.

Optional draft transcripts, made on this PC and never uploaded. They help scorers find what was said, but they are not scores. The scoring page shows them as a machine draft, and every line jumps to its moment:

```
python transcribe.py --data-root C:\Users\suraj\tanuki-data
```

Other options:
- `--session <id>`: one session only.
- `--language en`: for English recordings; English accuracy is not yet measured.

Work files stay inside each attempt folder and are deleted afterwards. A transcript that a person has corrected (its status is no longer `machine-draft`) is never overwritten. A draft is replaced only with `--overwrite-drafts`, and the old one is kept.

**Double-scored subset.** Choose it from the session plans before any scoring: `python tools/select_double_scoring.py --data-root C:\Users\suraj\tanuki-data`. For question-based sessions it picks two of the nine main stories per participant, about 22%. (For the earlier free-recall sessions: one live trial per threshold and one reference trial.) A later run only adds new participants; it never redraws earlier ones. The scoring page marks the chosen attempts "double-score".

**Units needing several details** (for example a place and a day): press **Add detail** and mark when each one was said with **+**. A simulated cut then credits the unit only if every detail survives. When all such units are done, tick **Units needing several details were checked**. Until then the exported cut scores say `provisional`.

**Behaviour record (question-based stories).** Open the printed **behaviour page** link, or the **Behaviour** tab on the researcher page.
1. Enter your reviewer ID and choose an attempt.
2. For each answer, mark where the participant speaks. **Copy the detector's spans** gives a starting point, but they can be the Tanuki, so check each one.
3. Tick **whole answer checked** when all speech and revisions are marked. Speaking time, wait, silence, overlap and corrections are reported only for checked answers.
4. Record the encouragement, the return to the story, revisions and how the answer went. Leave what you cannot tell as "not recorded".
5. Save. The adjudicator then ticks **Adjudicate**; the exports use only that sheet, and keep every reviewer's marks in `behavior_events.csv`.

**Before using a voice**, check that its questions never invite by themselves: `node tools/check_playback_trigger.mjs`. It needs no room, so it does not replace check A of `review.md` on the iPad.

**Marking each unit.**
- **Mark now:** where a correct version was completed.
- **Mark wrong:** where a wrong or contradicting version was completed.
- **unresolved:** both versions were given with no explicit correction. The unit earns 0.
- **unscorable:** the recording does not allow a judgment. The trial becomes incomplete, never 0.

Then export the results, either from the command line or with **Export results tables** on the researcher page. The export goes outside this folder:

```
python tools/export_results.py --data-root C:\Users\suraj\tanuki-data
python tools/check_reference_cuts.py --data-root C:\Users\suraj\tanuki-data
```

The analysis settings that are still research decisions (deviations, no-speech timeouts, replacements, early speech, the minimum number of trials per condition) are marked "proposal" in `scoring.py` and recorded in every export.

## 6. Checks

```powershell
python -m unittest discover -s tests -p "test_*.py"
node --test tests/*.mjs
python tools/make_pause_parity.py --check
python tools/verify_snapshot.py --baseline
```
