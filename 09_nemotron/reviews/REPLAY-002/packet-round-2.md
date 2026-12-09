# Review packet — REPLAY-002 round 2 (R65 fix verification of R64-F01 and F02)

- **Reviewer:** `R65`. Report: `reviews/REPLAY-002/goldfish-fix-verification-R65-round-2.md`.
- **Read:** `goldfish-review-R64-round-1.md` and `resolution.md`.
- **Verify:**
  - `stimulus_archive.py` (new);
  - `tools/voice_lab.py` `render_study` (archiving before the swap, `.previous` handling);
  - `tools/render_voice_sets.py`;
  - `replay_api.session_clip_dirs` / `clip_bytes`;
  - `tools/experiment_server.py` `_stimulus`.

  Can any path still replace or delete a clip set without a verified archive copy? Can either route serve a file that does not match the session's frozen SHA-256? Does the iPad route still refuse a changed clip when no exact copy is kept?
- **Permissions:** read-only except your report. You may run `python -m pytest -q tests/test_replay_api.py tests/test_voices.py tests/test_experiment_server.py`. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers or browsers, and do not render voices.
