# Review packet — MIC-001 (microphone check in the setup; listening level for scoring and replay; page syntax test)

- **Reviewer:** `R66`. Report: `reviews/MIC-001/goldfish-review-R66-round-1.md`.
- **Context:** DEVELOPMENT_STATUS.md's top entry ("Microphone check and listening level"), SETUP.md §5 "Microphone check".

## Scope

1. **`src/experiment/miccheck.js`** (new) and `tests/test_miccheck.mjs`. Questions:
   - Are the level measures right (frame RMS; 20th percentile for the room, 90th for the voice)?
   - Are the verdicts sensible?
   - Can the check misjudge in an obvious way?
2. **`experiment/ipad.js` and `ipad.html`:**
   - the check step after the enable flow (`data-stage="check"`);
   - `feedMicCheck` in `onQuantum` (samples used only while no attempt is recording);
   - `endMicCheck` on Start and in `closeAudio`;
   - only levels are reported (`mic_check`).

   Is any audio kept or sent? Can the check run during a trial, or block a Start? Does the setup layout still work?
3. **`tools/experiment_server.py`:** the `mic_check` report, `state.mic_check`, the note, and the `miccheck.js` route. **`experiment/researcher.js`:** the health badge.
4. **`score_api.py`:** `listening_gain_db`, `listening_copy` (automatic gain measured on the answer windows or the recall), and the `X-Listening-Gain-dB` header (`_send` `extra`). **`experiment/score.js`:** the Listening volume control. **`experiment/replay.js`:** `autoBoost`.
   - Is the stored recording ever changed?
   - Are times unchanged?
   - Is clipping handled?
5. **`tests/test_page_syntax.mjs`:** does it really catch a module syntax error that `node --check file.js` misses?

## Evidence

- Full suite: 488 Python pass; every `tests/*.mjs` passes.
- `tools/check_question_flow.mjs` headless runs: with the silent fake microphone the result is `no_input`; with looped TTS speech it is `good` (voice −17.5 dBFS, room −60.7 dBFS).

## Permissions

Read-only except your report. You may run `node --test tests/test_miccheck.mjs tests/test_page_syntax.mjs` and `python -m pytest -q tests/test_score_api.py tests/test_experiment_server.py`. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers, browsers or microphones. A server is running on port 8080 for the researcher: leave it alone.
