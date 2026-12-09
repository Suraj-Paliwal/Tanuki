# Goldfish review — REPLAY-002 / focused / R64 / round 1

## Provenance and scope
- Fresh context: yes. I was started as a separate subagent with no development-chat history. I read only the packet, `reviewers/GOLDFISH.md`, the DEVELOPMENT_STATUS entry the packet cites, the changed files and the code they depend on. I did not see any other reviewer's report.
- Snapshot: packet `reviews/REPLAY-002/packet.md`. Base commit `6c2a8f0`, with the changes uncommitted in the working tree. SHA-256 values recorded at the start and checked again at the end. All were **unchanged**:
  - `.gitignore` 12d7c863…
  - `experiment/replay.js` 39717aec…
  - `replay_api.py` b9f8ab2d…
  - `tools/experiment_server.py` b6bde53e…
  - `tools/render_voice_sets.py` 2e4a756e…
  - `tests/test_replay_api.py` aafcdc4e…
  - `tests/test_experiment_server.py` ea07ce91…
  - `tools/voice_lab.py` df240da7…
  - `packet.md` d1edc784…
- Stage and lenses: focused. The lenses are data integrity of stimuli (never serve a clip that differs from the session's frozen manifest, never lose an old set), access control (operator-only routes, iPad capability) and replay page robustness.
- Files inspected:
  - The `git diff` of all eight changed files.
  - `tools/render_voice_sets.py` (whole file).
  - `tools/voice_lab.py`: `render_study` and `LabHandler.render`.
  - `replay_api.py`: `clip_bytes` and `list_attempts`.
  - `tools/experiment_server.py`: `check_voice_sets`, `_rescan_sets`, `_stimulus`, the replay and score GET routes, `check_stimuli` and `main`.
  - `score_api.list_attempts`.
  - `session_store._now_iso`.
  - `tools/approve_stimuli.py`: its write paths only.
  - `experiment/replay.js` (whole file).
  - The new tests, and `test_every_replay_route_needs_the_operator`.
  - A directory listing of `stimuli/` and `stimuli/voices/`. There is no `_archive`, no `*.previous` and no `stimuli/study` at present.
  - Not opened: `C:\Users\suraj\tanuki-data`.
- Executed: `python -m pytest -q tests/test_replay_api.py tests/test_experiment_server.py` gave **63 passed in 47.34 s**. The only scratch file is a hash list in the session scratchpad.
- NOT_RUN:
  - the full suite (the claim of 484 Python tests is not verified);
  - every JavaScript test;
  - any browser or replay page run;
  - any real render.

## My understanding
A session freezes the manifest of the clips it uses: file names, SHA-256 of each WAV and lip-sync track, and the voice set key. A re-render of a set gives different bytes. So before `render_voice_sets.py` replaces a set, it must copy the old version into `stimuli/voices/_archive/<set>/<rendered_at>/`, and nothing may ever overwrite or delete that copy.

The replay route (`replay_api.clip_bytes`) and the iPad route (`_stimulus`) look for the file in several places: the session's set, the default clips, the development tones and the archived versions. They serve a file only if its hash equals the frozen digest. They answer 409 when some copy exists but differs, and 404 when no copy exists.

The replay page must keep working when a clip cannot be loaded: the microphone and video still play, a note names what is missing, and the attempt list comes, newest session first, from a new operator-only route.

## Findings

### REPLAY-002-R64-F01 — Major
- **Where:**
  - `tools/voice_lab.py` `render_study`, lines 212–219: it deletes `<out>.previous` and then swaps the new set in.
  - `tools/voice_lab.py` `LabHandler.render`, line 149: the Voice Preview renders into `stimuli/study`.
  - `replay_api.clip_bytes` and `experiment_server._stimulus`: both look in the archive only `if key` / `and set_key`.
  - The DEVELOPMENT_STATUS entry says the loss is "Fixed so it cannot recur".
- **Requirement:** never lose an old set, and keep a session's own clips replayable.
- **Evidence:** the archive step was added only to `render_voice_sets.main` (line 93). The function that actually replaces and deletes sets is the shared `voice_lab.render_study`. It still deletes the `.previous` copy on every call, with no archive.
  - The Voice Preview calls it for `stimuli/study`. That folder is the server's default `--stimuli` (`experiment_server.main`, `STUDY_STIMULI`), and a session created without a chosen voice set uses it.
  - Concrete failure:
    1. Render study clips in the Voice Preview.
    2. Create a session with no voice set.
    3. Render in the Voice Preview twice more.
  - Result: the session's clips are permanently gone, the same way P01-S01's were. Both lookups also skip the archive for set-less sessions, so even a manual copy would not be found.
  - A second case, also inside `render_study`: any `<set>.previous` folder made before this change, or by the Voice Preview, is deleted by the next `render_voice_sets` run without being archived. None exist today, so this only matters for the future.
- **Proposed fix:**
  - Do the archiving inside `render_study`, before the swap, so every caller gets it.
  - Archive `.previous` instead of deleting it, or stop keeping `.previous` at all.
  - Give set-less sessions an archive key, for example `_archive/<default_dir.name>/`, and let both `clip_bytes` and `_stimulus` look there.
  - If the default path is deliberately left out, say so in DEVELOPMENT_STATUS instead of "cannot recur".
- **Verification:** with a fake engine, call `render_study` on a temporary `study` folder twice. Then check that a set-less session created between the two renders still gets 200 with the original bytes from both `clip_bytes` and `/stimuli/<clip>`.
- **Scope blocked:** the claim "cannot recur" for the default study clips.

### REPLAY-002-R64-F02 — Major
- **Where:** `tools/render_voice_sets.py` `archive()`, lines 40–49, and the call site, lines 93–95.
- **Requirement:** the old set is always kept before it is replaced.
- **Evidence:** `archive()` decides a version is already kept if the destination folder merely exists (`if not dest.exists(): shutil.copytree(...)`). It never checks that the copy is complete.
  - `copytree` is not atomic. It can stop part-way: the disk fills (each full run of 18 sets adds roughly a set's worth of WAVs per voice, and the archive is never pruned), a Windows file lock, or Ctrl-C.
  - When it stops, the exception escapes `main` (the call is outside the per-voice `try`), so that run replaces nothing, which is safe. The partial `dest` is left behind, though.
  - On the next run, `dest.exists()` is true. `archive()` returns it, prints "the current set is kept in …", and `render_study` then replaces the set. The clips that were never copied are lost silently.
  - Related: a manifest without `rendered_at` gets the stamp `unknown`. A second such set is then never archived, because `unknown` already exists, so the same silent skip happens.
  - Related, not a data loss: a malformed `manifest.json` makes `json.loads` raise outside the per-voice `try`. That aborts every remaining voice, which contradicts the comment "one voice failing never stops the others".
- **Proposed fix:**
  - Copy into `<stamp>.partial` and `rename` it to `<stamp>` only after every file in the archived manifest is checked against its `sha256`/`track_sha256` (for example by reusing `experiment_server.check_stimuli` or the same hashing).
  - If `<stamp>` exists, verify it in the same way, and never treat an unverified folder as kept.
  - If the content differs, or the stamp is `unknown`, use a unique stamp (for example add a hash of the manifest) rather than skipping.
  - Move the `archive()` call inside the per-voice `try`, and skip the render when archiving failed.
- **Verification:** tests that would fail today:
  1. Make a partial `dest` that is missing one WAV, run `archive()` and then a fake render, and check the original WAV is still recoverable, or that the render is refused.
  2. Two sets with no `rendered_at` both end up archived.
  3. A bad manifest on one voice does not stop the others, and that voice is not rendered.
- **Scope blocked:** the claim "never loses an old set" for `render_voice_sets.py`.

### REPLAY-002-R64-F03 — Minor
- **Where:** `tools/experiment_server.py` `_stimulus`, lines 877–879.
- **Requirement:** the iPad gets the session's exact clips from the archive, the same way the replay does.
- **Evidence:** when the session's `stimuli_set` key is not in `cfg["stimulus_sets"]`, `base` is `None` and the route returns 404 "this session's voice set is not on this server" before it reaches the archive fallback.
  - `replay_api.clip_bytes` handles the same case correctly: it filters out `None` and still searches `_archive/<key>`. So the two routes give different answers for the same session.
  - Trigger: the set folder is gone at server start. One way is a crash in `render_study` between `out.rename(old)` and `tmp.rename(out)` followed by a restart. Another is a set renamed or removed by hand.
  - The archive holds a hash-identical copy, but the iPad cannot get it.
- **Proposed fix:** do not return early when `base` is `None` and `set_key` is set. Treat the current file as absent and let the archive loop run. Better still, share one candidate-folder helper with `clip_bytes` so the two routes cannot drift apart.
- **Verification:** a server test in which the session's set is removed from `cfg["stimulus_sets"]` and a matching archive exists. Check that `/stimuli/<clip>` returns 200 with the original bytes, and still returns 404 when there is no archive.
- **Scope blocked:** none.

### REPLAY-002-R64-F04 — Minor
- **Where:** `experiment/replay.js` `loadAttempt`, lines 326–339, and `updateMouth`, lines 170–176.
- **Requirement:** a missing clip does not stop the replay, and the page says clearly what is missing.
- **Evidence:** the failure is cached per WAV, but the track fetch is not skipped.
  - The first play of a file whose WAV fails sets `buffers[file] = null` and never fetches the track.
  - A later play of the same file (for example a repeated encouragement) sees `p.file in buffers`, skips the decode, and then still fetches the track. If that succeeds, `p.trackData` is set while `p.buffer` is `null`.
  - With a logged `p.end`, `activePlay` covers that play, so the mouth then moves with no voice for the second play but not for the first. The reconstruction is inconsistent within one attempt.
  - The opposite case: the WAV decodes but the track fails. The page then says "The Tanuki's voice is missing", but only the mouth is missing.
  - There is no automated test of the `p.buffer === null` path. Its timeline, `schedule` and `activePlay` guards are correct by inspection only.
- **Proposed fix:**
  - Skip the track fetch whenever `p.buffer` is null, or fetch it on purpose for every play and say so.
  - Word the note per kind: "voice missing" versus "mouth movement missing".
- **Verification:** a headless check, or a small unit test with `api` and `decode` stubbed. Two plays of one file whose WAV returns 404 and whose track returns 200 should behave the same and leave `view.quiet()` in place. A failing track should produce a mouth-specific note.
- **Scope blocked:** none.

### REPLAY-002-R64-F05 — Minor
- **Where:** `tests/test_replay_api.py`, `test_every_replay_route_needs_the_operator`, line 165.
- **Requirement:** `/api/op/replay/attempts` is operator-only.
- **Evidence:** by inspection the route is correct. It sits after the `self._operator()` check in the `/api/op/replay/` branch, at lines 790–795. But the route is not in the test's `paths` tuple, and no other test requests it through the server (`grep "/api/op/replay"`). A later reordering of the handler could expose the attempt list, which contains session IDs, to an iPad capability or to anyone, and no test would catch it.
- **Proposed fix:** add `/api/op/replay/attempts` to `paths`. That checks 403 with no credential, 403 with an iPad capability and 200 with the operator credential.
- **Verification:** the extended test passes, and fails if the route is moved above the operator check.
- **Scope blocked:** none.

### Checked with no finding
- `clip_bytes`:
  - Every candidate is hash-checked before it is served. A mismatching file is never returned.
  - 409 means some copy exists but differs; 404 means no copy exists. Both match the packet.
  - The development-tone fallback is gated on the frozen manifest's `kind`, and is hash-checked as well.
- `_stimulus` archive fallback:
  - It searches only `_archive/<the session's own set_key>` and only accepts the session's frozen digest, so it cannot serve another session's set or a different file.
  - The 409 and 500 paths are kept.
- `_archive` is never picked up as a voice set. It has no `manifest.json`, and its leading `_` is checked against `SAFE_ID`.
- `.gitignore` covers `stimuli/voices/_archive/`.
- `list_attempts` sorts by `created_at`. That value is always written in UTC ISO format (`_now_iso`), so string order is time order. Sessions whose record cannot be read sort last. Trials inside a session are also listed newest first; I am noting this, not reporting it.
- The start-up message lists the ready sets and no longer says "no session can be created" when usable sets exist.

## Open research decisions / evidence gaps
- The full 484-test suite and all JavaScript tests were NOT_RUN by me.
- The replay page has never been run in a browser against a session with missing clips. This affects the claim that the replay keeps playing.
- The archive has no size or retention policy, and it grows with every full re-render. This is an operational decision about disk on the room PC, which makes the partial-copy case in F02 more likely. It affects the readiness of a participant session, not synthetic work.
- P01-S01's lost clips cannot be recovered. This is recorded and outside this review.

## Verdict
**NEEDS_FIXES**

Scope: the REPLAY-002 changes under the three lenses, at the snapshot above.
- **Serving rule:** sound. No mismatched clip can be served by either route.
- **"Never lose an old set":** not yet met.
  - The shared `render_study` path (the Voice Preview and the default study set) has no archive and still deletes `.previous` (F01).
  - The archive step treats a partial or colliding destination as already kept (F02).
- **Replay page:** robust against missing clips. Its remaining issues are Minor (F03–F05).

This verdict does not cover the full test suite, the browser behaviour of the replay page, or any participant use.
