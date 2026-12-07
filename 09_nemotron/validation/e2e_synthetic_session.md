# Full synthetic session on the PC, 2026-12-06 (rerun after R57)

**What ran.**
- The iPad page ran in headless Microsoft Edge 158 (Chromium) on this PC, with `--mute-audio`. Edge's **synthetic test camera and microphone** (`--use-fake-device-for-media-stream`) were used: a generated pattern and tone, not a real device.
- The server ran over plain **HTTP** on 127.0.0.1, not the HTTPS used with the iPad, with development stimuli (tones) and a throwaway data root in the session scratchpad.
- Session `X01-S1`: saved video, failure policy `continue_audio_only`, three trials (practice, d1, r1). Researcher actions went through the operator API.
- Driver: `scratchpad\ws\e2e.mjs` and `srv.py`. Raw output: `e2e_synthetic_session_raw.txt`.

| Step | Seen |
|---|---|
| Camera | The button was enabled only after the claim. The label was correct, and the preview showed in setup and was hidden in the session view. |
| Practice (completion mark) | Mic "● 録音中", camera "● 録画中". Audio: 8 chunks, complete and continuous. Video: MP4 (H.264), 610 kB, 4 pieces, complete. In the export, `practice=True`. |
| d1, the participant's Stop **while the iPad was offline** (R57 probe A) | 4 s after the Stop, still offline, the microphone and camera were **off** while the upload waited ("Waiting for the server… try 3"). Back online, the retried reports arrived: `ipad_ready` false, `mic_open` false, camera off. Audio and video were complete. |
| A researcher Start sent right after that Stop (probe B) | Refused. Here the server still had the trial active, because the iPad's reports were delayed. A Stop sent from the researcher page sets `ipad_ready` false at once (unit test `StopAndEndTest`), and the iPad itself refuses any start until the re-enable. |
| Break, then re-enable | Rest screen confirmed. Camera and microphone were turned on again, each by its own tap. |
| r1 (completion mark) | Audio and video complete. The adjudicated sheet scored 2 units (`scored=True`). |
| End session | `finished` true; microphone and camera off; the iPad shows ありがとうございました. |
| Export | 7 tables, no media; the d1 rating was 2 / n/a. |

**Intermittent `capture_rewind` faults in headless Chromium (cause not established).**
- In several headless runs, a trial ended at once, or mid-trial, with a `capture_rewind` fault: the capture timeline saw one audio quantum delivered twice and then one missing. It reported this as designed (FAULT, `recording_continuous` false), and nothing was hidden.
- It happened twice while the video recorder started *after* the trial controller (an intermediate R57-F04 fix), so that order was reverted. The fault then **recurred with the original order**: on 2026-12-07, mid-trial at t = 13 s, in the voice-set run below.
- So the recorder order is not shown to be the cause. The most likely explanation is a timing glitch of headless Chromium's synthetic audio device under load, but that is not established either.
- **To check on the iPad:** a `capture_rewind` there would end real trials. None was seen in the earlier iPad runs (DEV-01 to DEV-05), which had no video recording.

**Voice-set run, 2026-12-07.**
- The server was started with `stimuli/voices`. The researcher page's Voice list showed the default plus all 18 rendered voices, each with its matched speed and "draft clips".
- A session with 女声3 (`nemo-10004`, 1.10×, Boy's Tanuki) played the real P00 clip (8.9 s) with its lip-sync track (`mouth_track: played`). The session recorded `stimuli_set: nemo-10004`.
- That trial then ended with the `capture_rewind` fault described above. Its upload was complete.

**Stop races (R58-F01), 2026-12-07.**
- **Probe C:** a Start sent during the previous trial's tail, then a Stop 10 ms later. The deferred start never began, nothing was recorded for that trial, and the microphone and camera closed. Confirmed independently by R59, twice.
- **Probes D and D2:** a Stop just after a trial ended, with its end report lost, and with uploads held back. Capture was off within 1 s; run by R59 (`reviews/E2E-002/goldfish-review-R59-round-3.md`).
- In the raw output, the probe C status line reads "Recording saved… Waiting for the researcher". That came from code before the R58-F04/R59-F02 status fixes; the current code keeps the Stop message.

**Not exercised here.**
- Preview mode.
- The `stop_trial` failure policy and a camera failure. Only the unit test of `AttemptVideo` covers them.
- Video recovery after a reload.
- A reload during a break.
- Real speech.
- Safari on an iPad: MediaRecorder types, camera permission and indicator, performance.
- TLS.
- Audio–video alignment (`video.json` says it is unmeasured).
