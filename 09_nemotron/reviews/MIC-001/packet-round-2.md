# Review packet — MIC-001 round 2 (R67 fix verification of R66-F01)

- **Reviewer:** `R67`. Report: `reviews/MIC-001/goldfish-fix-verification-R67-round-2.md`.
- **Read:** `goldfish-review-R66-round-1.md` and `resolution.md`.
- **Verify R66-F01:** in `experiment/ipad.js`, `resetMicCheck`, `finishMicCheck`, `feedMicCheck`, `endMicCheck`, the `micCheckBtn` and `micCheckDone` handlers, `closeAudio` and the enable flow.
  - Can any sequence still leave the check button disabled or showing a stale verdict?
  - Can a timeout fire after a reset and report a stale `no_input`?
  - Can a check started before a Stop report after it?
- Also look at the interactions with the Minor fixes: the server's `mic_check` scoping (`audio_enabled` floor, `seq`), and the listening gain curve in `score_api.listening_copy`.
- **Permissions:** read-only except your report. You may run `node --test tests/test_miccheck.mjs tests/test_page_syntax.mjs` and `python -m pytest -q tests/test_score_api.py tests/test_experiment_server.py`. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers, browsers or microphones, and leave the server on port 8080 alone.
