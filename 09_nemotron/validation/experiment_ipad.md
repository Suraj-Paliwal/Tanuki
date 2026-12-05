# Experiment pages on the iPad (M3 + M4), 2026-12-04

The first runs of the participant page on the real iPad with the
development clips (tones, not speech). The researcher ran the PC page and
spoke to the iPad. The recordings stay in `C:\Users\suraj\tanuki-data` (not in Git).

- iPad: Safari, at 172.17.69.71; server on the PC at 172.17.69.63:8080 (bench certificate).
- Detector: `silero_vad_v6.2.3/ort-1.31.1`. Audio 48 kHz; Safari reported output latency 8.0–8.6 ms.
- Clips: `.dev-stimuli` (development-synthetic): an 8 s story, a 2 s instruction and a 0.8 s encouragement.

## Runs

| Session | Model | Trials | Ended as |
|---|---|---|---|
| P01-T01 | existing | practice, t1, t2, t3 | ABORTED (iPad Stop), ABORTED (iPad Stop), ABORTED (researcher Stop), COMPLETION_CANDIDATE |
| DEV-01 | existing | practice, t1, t2, t3 | ABORTED (researcher), COMPLETION_CANDIDATE, ABORTED (researcher), FAULT `page_hidden` (screen locked) |
| DEV-02 | Boy's | practice, t1, t2, t3 | ABORTED (researcher), COMPLETION_CANDIDATE, ABORTED (iPad やめる), FAULT `page_hidden` (screen locked) |

All 12 attempts were uploaded and verified by the server, with no gaps in capture.

## Results

| Check | P01-T01 | DEV-01 | DEV-02 |
|---|---|---|---|
| Stimuli audible | **No**: the microphone read −62 dBFS during the story, about the noise floor | Yes: −51 dBFS during the story | Yes: −51 to −52 dBFS |
| Detector decision lag, p95 / max | 3.3 / 11.3 ms | 3.3 / 16.6 ms | 3.3 / 16.6 ms |
| Tanuki frame interval, p50 / p95 / max | 35 / 37 / 48 ms | 36 / 37–38 / 48 ms | 36 / 37–39 / 55 ms; no long frames |
| Encouragement, audible start minus deadline (estimate) | 0.020 s | 0.021 s | 0.021 s |
| Story or instruction tones detected as speech | none | none | none |
| Speech detected during the encouragement | — | yes, 0.22 s, flagged `speech_overlaps_prompt` | none: the researcher stayed silent on purpose |

- **Speaker leakage.** No story, instruction or encouragement tone was detected as speech.
  - In DEV-02 the researcher stayed silent through the encouragement, and nothing was detected.
  - The DEV-01 overlap was therefore most likely the researcher talking.
  - This was tested with tones at this iPad's volume only. Recorded speech is not tested yet.
  - The DEV-02 t2 `early_speech` flag (during the instruction) is unattributed.
- **The encouragement timing** is an estimate (scheduled time plus reported output latency), not an acoustic measurement.
- **Mouth.** The researcher reported that the Tanuki was smooth and the mouth moved with the tones, for both models. In Boy's model, the open mouth looked hollow (fixed below).

## Problems found and fixed

1. **No sound in P01-T01.** The tones were scheduled but barely reached the iPad's microphone. **The cause is not established.**
   - Likely causes: Silent mode, or a low volume.
   - Between sessions the researcher also turned off Silent mode and turned the volume up.
   - Change: `experiment/ipad.js` sets `navigator.audioSession.type = 'play-and-record'` before creating the AudioContext, and records the value as `audio.audio_session_type`. DEV-01 and DEV-02 recorded `play-and-record`.
   - R39-F04, from the WebKit source: once the microphone is capturing, Safari already uses a play-and-record session. So the setting only changes the moment before capture starts, and it probably does not change echo cancellation, output route or latency during trials. This is inferred, not measured.
   - Whether this change alone makes sound play in Silent mode has not been tested. SETUP.md says to turn Silent mode off.
2. **The iPad page hung on "Connecting…"** after many earlier tabs had been opened. The server log showed no session request after the modules loaded.
   - Fix: the page now shows each startup step, including the check for recordings kept on the iPad.
   - Opening the iPad's local store times out after 10 s. If the store opens after the timeout, the page closes it (R39-F03).
   - Any startup error is shown on the page.
   - The cause was not confirmed. After all Tanuki tabs were closed, the page connected.
3. **Wrong iPad link.** The link copied to the iPad gave 403 on `/api/ipad/session`. A QR code of the link (made by hand this time) solved it.
   - Follow-up: the researcher page should show the iPad link as a QR code.
4. **Reopening a session.** The researcher page could only show a session created in the same tab. A `#op=…&sid=<id>` link now reopens an existing session.
5. **Boy's hollow mouth.** The model is a single head shell with no inside to the mouth.
   - When the mouth opens, lip skin that was edge-on turns towards the viewer and shows grey, stretched texture.
   - Fix: at load, the viewer marks the 244 faces that the wide-open shape (`A,E,I`) uncovers. This takes about 20–27 ms on this PC (R39).
   - `src/experiment/avatar.js` `uncoveredFaces` selects them: front-view area more than 3× the closed area plus a floor.
   - The viewer darkens them by how far any vowel is open: fully dark at 40% open.
   - い was missing at first, and its mouth stayed grey (R39-F01). い opens the mouth through `CDGKNSTXYZ` (`BOY_MAP`).
   - The test now requires every channel routed into a masked shape to darken it, and every vowel to darken the mask.
   - Checked headless, at fixed poses (closed, A, E, I, O, U), before and after the fix:
     - closed is unchanged;
     - A, E, I, O and U show a dark mouth.
   - Masks computed from `CDGKNSTXYZ`, O and U were tried and rejected: they darkened streaks or patches on the cheek (R40-F01). The `A,E,I` mask covers those vowels' gaps.
   - A thin grey strip along the upper lip remains at O and U (R40 note).
   - Earlier drafts of this record gave 434 + 14 faces and then 250. Both came from trial versions, not the shipped code (R39-F02, R40-F03).
   - **Not yet seen on the iPad.**

## What this does not show

- Speech stimuli. Only tones were used, at one volume and one room position.
- An acoustic measurement of output latency or of the prompt's audible onset.
- A real network drop.
- How Boy's darkened mouth looks on the iPad, and what the extra shader costs there. The mask is computed once at load.
- The Voice Preview on the iPad speaker (Part 2 of the iPad run).
