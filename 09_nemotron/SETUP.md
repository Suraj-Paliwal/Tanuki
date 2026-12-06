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

- `stimuli/source/texts.json`: story texts, seven-unit rubrics and the two fixed scripts. P00 and S07–S09 must be filled in before the study clips can be rendered.
- Voice Preview (researcher setup only): `python tools/voice_lab.py`, open the printed `…/voice_lab.html#op=…` link on the iPad, compare voices, press **Use this voice**, then **Render the 12 study clips**. This writes `stimuli/study/` (12 WAV files, 12 lip-sync tracks, `manifest.json`). Keep **both** engines running while rendering: an AivisSpeech voice reports no sound timing, so its mouth is timed against three Nemo reference voices (`lipsync_timing.py`). Without Nemo the render stops and says so.
- After rendering, the engines can be stopped: sessions play the saved files.

## 5. Running a session

```powershell
python tools/experiment_server.py --data-root C:\Users\suraj\tanuki-data
```

The data root must be outside this folder. Open the printed researcher link on the second device, choose the Tanuki model, create the session, and open the iPad link in Safari on the participant iPad: scan the QR code the researcher page shows with the iPad's Camera, which avoids copying the long link by hand. Close older Tanuki tabs on the iPad first. Turn off Silent mode and turn the volume up. To reopen a session's researcher page later, add `&sid=<session id>` to the researcher link. **Tapping "Turn on microphone and sound" on the iPad turns on its microphone.** If any stimulus file is missing or changed, the researcher page names it and no session can be created.

**Breaks and stops.** **Start break** and **End break** work between trials only.

1. **Start break.** The iPad first finishes saving the previous trial's recording (a few seconds). It then turns its microphone and audio off; the "マイク オン" light goes out. Only then does it show the rest screen. The researcher page says "waiting for the iPad to close its microphone…" until the iPad confirms, and End break stays disabled until then.
2. **End break.** On the iPad, tap **Turn on microphone and sound** again; this turns the microphone back on. No trial can start before that tap.

A rest request *during* a trial is a **Stop**: choose its reason first (rest, withdrawal, distress, other). The reason is saved with the trial, and the trial is never resumed.

**Ratings.** After each trial, ask the two five-point questions aloud and record the answers in **Ratings after each trial**: 1–5, "skipped" if not answered, or "n/a" for the interruption question when no encouragement played. The question wording in `config/ratings.json` is a **placeholder** until the researcher supplies the approved wording, and the page says so.

For development without the study clips: `python tools/make_dev_stimuli.py`, then add `--dev-stimuli` to the server command (synthetic tones; never for participants).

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

Then export the results; the export goes outside this folder:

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
