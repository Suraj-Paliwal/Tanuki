# Goldfish review — M2-001 / fix-verification / R38 / round 2

## Provenance and scope
- Fresh context: yes. Separate subagent with no development-chat history. I read GOLDFISH.md, AGENTS.md, `packet-round-2.md`, R36's round-1 report, `resolution.md`, and the files in the packet.
- Snapshot: all 7 SHA-256 values in `packet-round-2.md` match the files on disk (checked with `sha256sum` before the review). The snapshot is unchanged.
- Stage: fix-verification of F01–F03 (Majors), with brief checks of F04–F05 and of the new `tools/install_voices.py`. I did not reopen round 1.
- Files inspected:
  - `tools/experiment_server.py` (lines 173–192, 462–603, 628–690)
  - `voices.py` (lines 250–315)
  - `tools/voice_lab.py` (lines 90–210 and the handler)
  - `experiment/voice_lab.js` (speed box)
  - `experiment/researcher.js` (lines 140–160)
  - the new tests in `tests/test_voices.py` and `tests/test_experiment_server.py`
  - `tools/install_voices.py`, `.gitignore`, `runtime/` (listing only)
  - `experiment/ipad.js`: a grep for `sha256` only, read-only. R37 owns this file.
- Executed. Scratch is `...\scratchpad\r38\`. AivisSpeech 1.2.0 (10101) and Nemo 0.26.0 (50121) were already running and were left running. I used port 8815 for an in-process server, which stopped when the script exited.
  - `t3.py`: rendered 12 clips with `voice_lab.Lab` (Mao おちつき 0.9×, 59.8 s, every track ok, minimum r = 0.68). The voice_lab copy put S01–S04 text into P00 and S07–S09. The script then ran the R36 tamper demonstration, a corrupted-manifest case, and a re-render while the server was running.
  - Revert experiments on a copy of the tree at `r38\copy\` (excluding `runtime/`, `.git`, `.preparation/`). The unmodified copy passed 37/37 tests in `tests.test_voices` and `tests.test_experiment_server`. I then reverted one fix at a time and reran both modules.
  - `install_voices.py`: compared the downloaded asset's SHA-256 with the digest GitHub publishes, and checked with `git check-ignore`. I did not run the script, so nothing was downloaded or installed.
- NOT_RUN:
  - The full 306-test Python and 159-test JavaScript suites (only the two affected modules were run).
  - Browser drive of `voice_lab.html` and `researcher.html`, so the F05 page behaviour was checked by reading the code only.
  - Anything on an iPad.
  - Running `install_voices.py` itself.

## My understanding
The experiment server must refuse to create a session unless every manifest-listed WAV and track is present and matches its hash when the session is created. A file that is missing after startup must give a clean 404, not a dropped connection. Each session freezes its manifest, and the iPad rejects any byte mismatch against it. Typed plans are recorded as `development` until a frozen allocation exists. `verify_track` must reject a dead (never-opening) mouth. The voice lab must refuse non-finite or out-of-range speeds before saving them. The installer must fetch only from AivisHub (through the engine) and the official Nemo GitHub release, check the Nemo digest, and leave Git-tracked paths untouched.

## Per-finding verification
| R36 finding | Rerun result | Revert caught by tests? | Status |
|---|---|---|---|
| F01 (Major) | **Executed.** The R36 demonstration was rerun on a fresh render (session A was created while the files were clean, then S03.wav was changed and `encouragement.track.json` deleted). Creating a session then returned **409**. For session A's iPad, S03 returned **500** ("changed") and the missing track a clean **404** (previously the connection dropped). After the files were restored, creation returned 200. `check_stimuli` over 12 clips took 23 ms warm and 210 ms cold. It runs only on the researcher page's one load call and on session creation, so the hashing cost is negligible. | Removing the POST recheck makes the test fail. Removing the `OSError` catch makes the test error. Removing the GET `/api/op/sessions` recheck is **not caught** (R38-F03). | **Closed** |
| F02 (Major) | **Executed.** A session over a `study-draft` set is stored and served with `plan_kind: development`, in both `session.json` and `/api/ipad/session`. | **Not caught.** Restoring the old `kind == "development-synthetic"` expression still passes 37/37, because the test fixture is `development-synthetic` (R38-F03). | **Closed** (test gap) |
| F03 (Major) | **Executed by tests and reasoning.** `mouth.max() < 0.2` now adds "the mouth never opens", and a non-finite `corr` fails. The fresh render passed every track at r = 0.68–0.75, so there are no false rejections on real clips. | Removing the "never opens" check makes the test fail. Removing only `isfinite` is not caught. That gap is harmless: a mouth closed at both ends can only have a constant (NaN-producing) curve if it is all zero, and the "never opens" check already rejects that. | **Closed** |
| F04 (Minor) | `check_speed` rejects bool, non-numbers, non-finite values and values outside 0.5–1.5. It is called in `preview`, `select` (as LabError) and `render`, and the handler maps `ValueError` to 400. Covered by tests. | — | Closed |
| F05 (Minor) | `voice_lab.js:118-120` resets the box and shows a message. The cache key (`voice_lab.py:100-102`) now includes model and speaker versions and `PROCESSING_VERSION` (`voices.py:301`). Checked by reading only. | — | Closed |

`tools/install_voices.py`:
- AivisSpeech: it only POSTs `api.aivis-project.com/v1/aivm-models/<uuid>/download` (AivisHub) to the local engine's `/aivm_models/install`. The engine stores models in its own app data.
- Nemo: it downloads from the GitHub API release `VOICEVOX/voicevox_nemo_engine` 0.26.0. It checks the file against `asset["digest"]`, deletes the file on a mismatch, and stops. **Executed:** the local `runtime/nemo-download/…7z.001` hash is `68ec74b4…ba50b`, which equals GitHub's published digest. The release is a single volume (7-Zip log: `Volumes = 1`), so downloading only `.001` is complete.
- Write locations: everything goes under `runtime/`. **Executed:** `git check-ignore` confirms `.gitignore:12 runtime/`, and `git ls-files runtime` is empty.
- No defect found. Note: the digest comes from the same GitHub channel as the file, so it proves integrity, not independent authenticity. That is acceptable for an official release.

## New findings

### M2-001-R38-F01 — Minor — an unreadable or malformed `manifest.json` drops the session-create connection and shows "bad query"
- Location: `tools/experiment_server.py:635` (`json.loads` in `check_stimuli`), called from `_recheck_stimuli` at `:569` (POST) and `:479` (GET).
- Evidence (executed, `t3.py`): I cut the last 50 bytes off `manifest.json`. `POST /api/op/session` then failed with **RemoteDisconnected**: an uncaught `JSONDecodeError` reached the handler and no response was sent. `GET /api/op/sessions` returned **400 "bad query"**. The researcher page swallows that error (`researcher.js:159`), so it shows no warning and leaves the Create button enabled. The same applies to a `KeyError` from a manifest without `clips`. By reasoning, it also applies to a `FileNotFoundError` if `render_study` renames the directory (`voice_lab.py:198`) between `m.exists()` and `read_text`.
- Impact: the failure is safe, because no session is created. However, the researcher gets a network error instead of the "stimulus files need attention" message this fix was meant to give.
- Fix: in `check_stimuli`, catch `(OSError, ValueError, KeyError, TypeError)` and return `None, ["manifest.json unreadable: …"]`.
- Test: corrupt the manifest, then expect 409 with the problem listed from POST, and the problem shown by GET sessions.

### M2-001-R38-F02 — Minor — `/stimuli/` is checked against the server's current manifest, not the requesting session's frozen manifest
- Location: `tools/experiment_server.py:527-546`. `_stimulus` uses `self.cfg["stimuli"]`, which `_recheck_stimuli` replaces after a re-render.
- Evidence (executed): I re-rendered (style 888753762) while session A existed. Session A's capability then got **200** for `S01.wav` containing the *new* audio. A's frozen SHA-256 starts `c7df52c1…`; the served file's starts `89362faa…`. The iPad does reject this (`ipad.js:169,175` compares against the session manifest; grep only, R37 scope), so the system fails closed. The rejection happens on the participant device, though, and the server is the layer that knows the mismatch.
- Fix: for a capability request, look up the clip in `store.session(sid)["stimuli"]` and return 409 "stimuli re-rendered since this session was created" on a hash mismatch. Operator requests can keep using the current manifest.
- Test: create a session, replace a file and its manifest entry, then expect a non-200 for that session's capability.

### M2-001-R38-F03 — Minor — two of the round-1 fixes are not guarded by their regression tests
- `tests/test_experiment_server.py:331-333` (F02): the server fixture comes from `make_dev_stimuli` (`kind: development-synthetic`), so restoring the old expression still passes. **Executed:** 37/37 OK on the reverted copy. Fix: in that test, rewrite the fixture manifest's `kind` to `study-draft` (and update its hash use, if any) before creating the session.
- GET `/api/op/sessions` recheck (`:479`): removing it is not caught. **Executed:** 37/37 OK. The only test of the problems list sets `cfg["stimuli_problems"]` by hand (`:345`). Fix: tamper with a file after startup and assert that GET sessions lists the problem.

### M2-001-R38-F04 — Minor — concurrent rechecks can pair one check's manifest with another check's problems; the researcher page's stimulus line is never refreshed
- Race (reasoning only, not reproduced): at `experiment_server.py:525`, the tuple assignment writes `cfg["stimuli"]` and then `cfg["stimuli_problems"]` as two separate stores, with no lock, on the threading server. The POST at `:570-576` then reads both values back from the shared `cfg`, not from its own check. Two overlapping requests during a file change can therefore make a decision from another thread's results. The impact is small because the iPad's hash check remains.
  - Fix: `man, probs = check_stimuli(d)` into locals under a lock. Decide from the locals and pass `stimuli=man` to `relay.create`.
- Stale page (code reading): `researcher.js:150` calls `/api/op/sessions` only once, at page load. If the researcher re-renders after opening the page, it still shows the old voice and style, while the next session is silently created with the new set. The resolution says "every researcher-page read"; in practice that is one read per page load.
  - Fix: refresh the stimulus line before Create. Alternatively, have the server return the voice and `rendered_at` in the create response, and have the page show them.

## Open research decisions / evidence gaps
Unchanged from R36:
- P00 and S07–S09 texts and the allocation table are still missing.
- On-device acceptance has not been done.

## Verdict
**PASS_FOR_SCOPE.** I reran all three Majors (F01–F03) and each is closed, with no new Major and no false rejection on a real 12-clip render. F04–F05 are fixed. `install_voices.py` fetches only from AivisHub and the official Nemo release, checks the Nemo digest (which matches), and writes only to the Git-ignored `runtime/`. R38-F01 to F04 are Minor. Under the project's lighter cadence, they can be fixed without another review round, but the F03 test gaps should be closed so that a revert would be caught.

This verdict does not cover `experiment/ipad.js` or the avatar files (R37), the full test suites, the browser pages, or any iPad or participant use.
