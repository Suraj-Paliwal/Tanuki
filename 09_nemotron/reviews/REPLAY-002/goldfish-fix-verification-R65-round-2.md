# Goldfish review — REPLAY-002 / fix-verification / R65 / round 2

## Provenance and scope
- Fresh context: yes. I was started as a separate subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `packet-round-2.md`, R64's round-1 report and `resolution.md`, then the code and tests below. I saw no other round-2 verdict.
- Snapshot: packet `reviews/REPLAY-002/packet-round-2.md`. Base commit `6c2a8f0`; the changes are staged but not committed (`git diff` of the working tree against the index is empty for the files below). SHA-256 recorded at the start and checked again at the end with `sha256sum -c`. All were **unchanged**:
  - `stimulus_archive.py` 969bc1d8…
  - `tools/voice_lab.py` 6c19dc27…
  - `tools/render_voice_sets.py` 85e7c93a…
  - `replay_api.py` 1bed8ee3…
  - `tools/experiment_server.py` d511bac3…
  - `tests/test_replay_api.py` f39db120…
  - `tests/test_voices.py` 951b9229…
  - `tests/test_experiment_server.py` ad44bc14…
  - `packet-round-2.md` bb109977…, `resolution.md` 47a7931c…
- Stage and lens: fix verification of R64-F01 and R64-F02. Lens: stimulus data integrity. Never lose an old clip set, and never serve a clip that differs from the session's frozen manifest.
- Files inspected:
  - `stimulus_archive.py` (whole file).
  - `tools/voice_lab.py`: `Lab.render` and `render_study`.
  - `tools/render_voice_sets.py` (whole file).
  - `replay_api.py`: `session_clip_dirs` and `clip_bytes`.
  - `tools/experiment_server.py`: `_rescan_sets`, `_stimulus`, the replay clip route, and the cfg keys `stimuli_dir` and `voice_sets_dir`.
  - `tools/make_dev_stimuli.py` `build` (deterministic tones).
  - `.gitignore` (the archive and leftover-folder entries).
  - The staged diff of all four production files.
  - The new tests: `test_rendering_again_archives_the_set_a_session_used_r64_f01`, `test_an_interrupted_or_foreign_archive_never_counts_as_kept_r64_f02`, `test_a_set_rendered_again_still_replays_…`, and `test_a_set_rendered_again_during_a_session_serves_…_from_the_archive`.
  - I searched the whole tree for every `rmtree`, `unlink`, `rename`, `replace`, `copytree` and `write_bytes`, to find other paths that change a set.
  - A listing of `stimuli/` and `stimuli/voices/`: 18 sets, with no `_archive`, `*.previous` or `study` folder at present.
  - Not opened: `C:\Users\suraj\tanuki-data`.
- Executed: `python -m pytest -q tests/test_replay_api.py tests/test_voices.py tests/test_experiment_server.py` gave **77 passed in 67.85 s**. The only scratch file is the hash list in the session scratchpad.
- NOT_RUN:
  - the full suite (the claim of 486 Python tests is not verified);
  - every JavaScript test (F04 is out of scope here);
  - any server, browser, render or voice engine.

## My understanding
Every clip set (the Voice Preview's `stimuli/study`, which is the server default, and each `stimuli/voices/<set>`) is replaced only by `voice_lab.render_study`. Before that function replaces anything, it must copy the current set, and any leftover `.previous` folder, into `<parent>/_archive/<set>/<rendered_at>-<digest>/`. It must check the copy file by file, and it must refuse to render if the copy cannot be completed and checked. An archived version is never overwritten or deleted. The replay route and the iPad route both build their search list with `replay_api.session_clip_dirs`: the session's set as it is now (or the default clips), then that set's archived versions, and the development tones for the replay only. They serve a file only when its SHA-256 equals the session's frozen digest. They answer 409 when some copy of that name exists but none matches, and 404 when no copy exists.

## Fix status

### R64-F01 — FIXED
- `render_study` now calls `stimulus_archive.archive_set(out)` before anything else (voice_lab.py lines 167–173). An `ArchiveError` becomes a `LabError` before the `.rendering` folder is created, so nothing is swapped.
- Both callers go through `render_study`:
  - `Lab.render` (the Voice Preview, `stimuli/study`), under `self.lock`;
  - `render_voice_sets.main`, line 80.
  The search found no other code that replaces or deletes a set.
  - `approve_stimuli.py` rewrites only `manifest.json`, through `os.replace`. Clip and track bytes are untouched, and sessions keep their own frozen manifest.
  - `make_dev_stimuli.py` writes deterministic tones to `.dev-stimuli`.
- A leftover `.previous` folder is archived before the `rmtree` at line 225. The final `rmtree(old)` at line 229 deletes only the set that was archived at the top of the same call.
- Set-less sessions: `session_clip_dirs` uses `default_dir`, which is `cfg["stimuli_dir"]` (default `STUDY_STIMULI` = `stimuli/study`, the same folder as voice_lab's `STUDY`). `clip_dirs` then adds `stimuli/_archive/study/`, which is exactly where `archive_root(stimuli/study)` writes. `.gitignore` has both `stimuli/_archive/` and `stimuli/voices/_archive/`.
- Crash windows:
  - A crash between `out.rename(old)` and `tmp.rename(out)` leaves the set missing. It was already archived at the top of that call, and both routes now find the archive with no live set: `session_clip_dirs` falls back to `voice_sets/<key>`, and `_stimulus` no longer returns early.
  - A partial `rmtree(old, ignore_errors=True)` leaves a fragment, which the next run archives. That is harmless.
- The test `test_rendering_again_archives_the_set_a_session_used_r64_f01` renders `study` three times with a fake engine. It then finds the first render's exact bytes for a set-less session through `session_clip_dirs`. It passed.
- Residual: a pre-existing `.previous` is kept, but it is filed where neither route looks. See R65-F01 below. That is a lookup gap, not a loss.

### R64-F02 — FIXED
- `archive_set` copies into `<name>.partial`. It checks every file against the source with `_same_tree` (bytes compared by SHA-256), and only then renames the copy to `<name>`.
  - A leftover `.partial` is removed and redone.
  - An existing `<name>` counts as kept only if `_same_tree(set_dir, dest)` holds; otherwise `ArchiveError` is raised and nothing is replaced.
  - An `OSError` during the copy becomes an `ArchiveError`.
  - `archived_versions` never lists `.partial` folders.
- Collisions:
  - The name is `<stamp>-<12 hex of a digest over every relative path and its file hash>`. Two undated versions (`unknown`, `no-manifest`, `unreadable-manifest`) no longer share a folder.
  - A 48-bit collision would fail `_same_tree` and so refuse the render. It would never skip the archive.
- Malformed manifest:
  - Invalid JSON gives the stamp `unreadable-manifest`, with no exception.
  - Valid JSON that is not an object raises `AttributeError`, and an unreadable file raises `OSError`, outside the `try`. Both propagate out of `render_study` before the swap, and `render_voice_sets` catches them per voice.
  - So one bad set never stops the others and is never rendered over.
- Test coverage is somewhat thinner than the claim. The `.partial` step in `test_an_interrupted_or_foreign_archive_never_counts_as_kept_r64_f02` creates a `.partial` for a version that is already archived, so the "redo a leftover partial of the same version" branch is checked by inspection only. No test shows `render_study` refusing to swap after an `ArchiveError`. Both are correct by inspection (stimulus_archive.py lines 77–82; voice_lab.py lines 172–173 run before `tmp` exists), so I am not raising a separate finding.

### Packet questions
- **Can any path still replace or delete a clip set without a verified archive copy?** No, within the code reviewed.
- **Can either route serve a file that differs from the frozen SHA-256?** No.
  - `find_clip` returns bytes only when `sha256(body) == digest`. A missing digest is `None` and never matches.
  - `_stimulus` checks the hash again before it sends.
  - Development tones are added only for `kind == "development-synthetic"` and only on the replay route (`dev_tones=False` in `_stimulus`).
- **Does the iPad route still refuse a changed clip when no exact copy is kept?** Yes. With no match and some copy of that name present (`found is None`, `other is True`), `body` becomes `b""`, the hash check fails, and the route answers 409 for a session (500 with no session). With no copy at all it answers 404. The server test covers 200 from the archive, 200 with the set removed, and 404 once the archive is deleted.

## Findings

### REPLAY-002-R65-F01 — Minor
- **Where:** `tools/voice_lab.py` `render_study`, lines 170–172 (`stimulus_archive.archive_set(old)`), and `stimulus_archive.archive_root` / `clip_dirs`.
- **Requirement:** R64-F01 asked that a session's own clips stay replayable, and that a leftover `.previous` be archived rather than deleted.
- **Evidence:**
  - `archive_root(set_dir)` is `set_dir.parent / "_archive" / set_dir.name`. For `old = stimuli/voices/<set>.previous` it gives `stimuli/voices/_archive/<set>.previous/…`, and for `stimuli/study.previous` it gives `stimuli/_archive/study.previous/…`.
  - Both routes search only `archive_root(<set>)`, that is `_archive/<set>/`, through `clip_dirs(cur)`.
  - Failure case:
    1. A `.previous` folder from a render made before this change holds the clips a session used, and that version was never archived under `_archive/<set>/`.
    2. The next render archives it into `_archive/<set>.previous/` and deletes it.
    3. The replay and the iPad route then answer 409 or 404 for that session, although a hash-exact copy is on disk.
  - The data is not lost, so the lens's "never lose" holds. It only needs recovery by hand.
  - No `.previous` folder exists today, so this matters only if one appears. A `.previous` left by a crash under the new code is a copy of a version already archived under `_archive/<set>/`, so it is unaffected.
- **Proposed fix:** file the leftover under the live set's archive root. One way is an optional `root` (or `name`) parameter on `archive_set`, so that `archive_set(old, root=archive_root(out))` writes `_archive/<set>/<stamp>-<digest>/`. Its digest name keeps it distinct from the live set's version. Another way is for `archived_versions` to also scan `_archive/<set>.previous/`.
- **Verification:** with a fake engine, put a hand-made `study.previous` holding a clip into a temporary `study` parent, and freeze that clip's digest in a set-less session record. Call `render_study` once. Check that `find_clip(..., session_clip_dirs(rec, {}, tmp/"study"))` returns the original bytes, and that `study.previous` is gone.
- **Scope blocked:** none.

## Open research decisions / evidence gaps
- A set-less session does not record which default folder it was created from. Its clips are looked up under whatever `--stimuli` the server is running with now. If the server runs with `--dev-stimuli` or another `--stimuli` at replay time, a real `stimuli/study` session gets 404 or 409. Nothing wrong is ever served and nothing is lost, so this is operational and only noted here. Recording the source folder in `session.json` would remove it.
- The archive has no size or retention policy, as R64 already noted. A full disk now makes a render refuse to swap (safe), rather than silently skipping the archive.
- The full Python suite and the JavaScript tests were NOT_RUN by me.

## Verdict
**PASS_FOR_SCOPE**

Scope: fix verification of R64-F01 and R64-F02 under the stimulus data-integrity lens, at the snapshot above.
- Both Majors are fixed.
- Every set replacement goes through a checked archive step that refuses to render on failure.
- Neither route can serve a clip whose hash differs from the session's frozen digest.
- The iPad route still refuses a changed clip with 409 when no exact copy is kept.
- One Minor remains: a legacy `.previous` is archived but not findable (R65-F01).

This verdict does not cover the R64 Minors F03–F05 beyond their effect on the serving rule, the full test suite, the replay page in a browser, real renders, or any participant use.
