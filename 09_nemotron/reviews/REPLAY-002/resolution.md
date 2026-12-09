# REPLAY-002 — resolution of R64 (round 1)

R64 (fresh Goldfish, focused) returned **NEEDS_FIXES**: 2 Major, 3 Minor (`goldfish-review-R64-round-1.md`). The Majors went to fix verification (R65); the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 Major | Archiving moved into the one function that replaces sets, `voice_lab.render_study`, through the new `stimulus_archive.py`. So the Voice Preview's `stimuli/study` (the server default) and every voice set are kept before any replacement. A leftover `.previous` folder is archived before it is removed. Sessions without a voice set look in `stimuli/_archive/study/`. Test `test_rendering_again_archives_the_set_a_session_used_r64_f01`: render twice with a fake engine; a session frozen after the first render still finds its exact clip. |
| F02 Major | `stimulus_archive.archive_set` copies into `<name>.partial`, checks every file against the source and only then renames it. A folder that already exists counts as kept only if it holds the same files; otherwise an `ArchiveError` is raised and the render does not replace anything. Names are `<rendered_at>-<digest of every file>`, so versions with the same or no date never collide. Because archiving now happens inside `render_study`, under `render_voice_sets`' per-voice `try`, one bad set no longer stops the others. Test `test_an_interrupted_or_foreign_archive_never_counts_as_kept_r64_f02`. |
| F03 | One list of places to look, `replay_api.session_clip_dirs`, now serves both the replay and the iPad route. A set missing from the server still serves the session's clips from its archive. The repository's development tones are used only by the replay, never by the iPad route, which still refuses a changed clip. Server test: archive copy served, set removed, then 404 with no archive. |
| F04 | `replay.js` fetches each file once. A play whose voice is missing gets no mouth movement either, and the notes say "voice missing" or "mouth movement missing" separately. |
| F05 | `/api/op/replay/attempts` is in the operator-only route test. |

Tests: 486 Python pass.

## Round 2 (R65 fix verification)

R65 results:
- **R64-F01 and F02:** FIXED.
- **Verdict:** PASS_FOR_SCOPE, with 1 new Minor, fixed without re-review.

| Finding | Fix |
|---|---|
| R65-F01 | `archive_set(..., root=...)`: `render_study` now archives a leftover `<set>.previous` under the live set's archive folder, where both lookups search. Test: a hand-made `study.previous` is rendered over, and its clip is still found. |

Noted by R65, not a finding: a session without a voice set does not record which default clip folder it used. If the server is later started with a different `--stimuli`, its replay returns 404 or 409, never a wrong clip.
