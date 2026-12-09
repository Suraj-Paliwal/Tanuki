# Review packet — REPLAY-002 (replay robustness; keeping old voice sets)

- **Reviewer:** `R64`. Report: `reviews/REPLAY-002/goldfish-review-R64-round-1.md`.
- **Context:**
  - DEVELOPMENT_STATUS.md's top entry ("Replay fixes and the loss of P01-S01's clips"): why this change exists.
  - Sessions freeze the manifest of the voice set they used (`session.json` `stimuli`, `stimuli_set`). A re-render produces different audio bytes.

## Scope

1. `tools/render_voice_sets.py`: `archive()` and `ARCHIVE`.
   - Is the old set always kept before it is replaced?
   - Can an archived version be overwritten or deleted?
   - What happens with no manifest, or when a render fails after archiving?
2. `replay_api.py`: `clip_bytes`, with candidate directories (the set, the default, `DEV_STIMULI`, the archive), and `list_attempts`.
   - Is only a file matching the session's frozen SHA-256 ever served?
   - Are 404 and 409 distinguished correctly?
3. `tools/experiment_server.py`:
   - `_stimulus` archive fallback for the iPad: can it serve a file that does not match the session's manifest, or a file from another session's set?
   - The `/api/op/replay/attempts` route: is it operator-only?
   - The start-up message.
4. `experiment/replay.js`: a missing clip no longer stops the replay. Do the timeline, mouth and audio cope with `p.buffer` null? The list now comes from the new route.
5. `.gitignore`: `stimuli/voices/_archive/`.

## Evidence

Tests:
- `tests/test_replay_api.py`: the development tones, the archive, newest first.
- `tests/test_experiment_server.py`: `test_a_set_rendered_again_during_a_session_serves_the_sessions_own_clips_from_the_archive`.
- Full suite: 484 Python pass.

## Permissions

Read-only except your report. You may run `python -m pytest -q tests/test_replay_api.py tests/test_experiment_server.py`. Do not open `C:\Users\suraj\tanuki-data`, and do not start servers or browsers.
