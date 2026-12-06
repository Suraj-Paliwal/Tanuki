# Break and rating controls on the iPad (UI-001), 2026-12-06

Session DEV-05: Boy's model; development clips (tones); two dialogue trials. Run by the researcher on the iPad (Safari) and the PC researcher page. The event log is `C:\Users\suraj\tanuki-data\DEV-05\events.jsonl`.

| Check | Result |
|---|---|
| t1 ran; the t1 rating form appeared on the PC without a reload (R53-F01) | **Yes** (researcher) |
| The iPad closed capture before confirming the break | **Yes, per the iPad's own report:** `break_shown` with `capture_closed: true` for the right action (seq 14), and no fault was logged for the deliberate close (t1 and t2 fault lists empty) |
| The "マイク オン" pill and the iOS microphone indicator went off | **Not reported by eye.** To confirm at the next iPad run |
| After End break, the "Turn on microphone and sound" tap re-enabled audio | **Yes** (researcher; `enable_tapped` and `audio_enabled`, seq 18–19) |
| t2 ran and recorded after the break | **Yes**: ABORTED (`researcher`), upload complete and continuous |
| A reload of the iPad page during the break came back to the rest screen | **Not tested.** The researcher reported that the reload worked with "a little bit of delay". In the log, the reload (`controller_replaced` ×2, seq 16–17) came *after* End break (seq 15), so the page did not reload during a break |

t1 ended COMPLETION_CANDIDATE with the flag `speech_overlaps_prompt`; its upload is complete and continuous.

Not covered yet:
- a reload *during* a break;
- the microphone indicators seen to go off;
- several breaks in one session (each re-enable loads the speech detector again).
