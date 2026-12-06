# Goldfish review — M5-004 (draft transcription) / fix-verification / R52 / round 2

## Provenance and scope
- **Fresh context:** yes. A subagent started without the development conversation. It read `reviewers/GOLDFISH.md`, `AGENTS.md`, `reviews/M5-004/packet-round-2.md`, the round-1 review (R51) and `resolution.md`. As the packet allows for fix verification, it read R51's finding IDs and the resolution.
- **Snapshot:** the six SHA-256 digests in `resolution.md` (`transcribe.py`, `score_api.py`, `tests/test_transcribe.py`, `tests/test_score_api.py`, `validation/transcription.md`, `SETUP.md`) all matched at the start and again after every check. **Unchanged.** `git status --porcelain` was the same before and after the test run. The base commit `46b8553` does not identify these files, because they are untracked or uncommitted.
- **Stage/lens:** fix verification. The main question is R51-F01: is the fix right, would a revert be caught, and did the fix add a defect? F02–F08 get a brief check: the work folder and sweep, the race re-check, and the model check on each run. Other round-1 items are not reopened.
- **Files inspected:** `transcribe.py` (all of it), `score_api._transcript`, `experiment/score.js` (transcript rendering, `fmt`, `seek`), `tools/experiment_server.py` (`_send` serialization), `tests/test_transcribe.py`, `tests/test_score_api.py` (transcript test), `validation/transcription.md`, the transcription lines in `SETUP.md`, and the R51 probe scripts. I also grepped `session_store.py`, `scoring.py`, `score_api.py` and `tools/export_results.py` for code that walks an attempt folder (none does).
- **Executed** (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r52`):
  1. `probe_r52.py` on temporary data roots under `r52\data`:
     - R51's `--session` probe, plus a session with no attempts, bad `--session` values and a missing data root;
     - malformed records under `main`;
     - `score_api._transcript` on malformed contents;
     - a sweep by an overlapping run;
     - `os.replace` failing;
     - a transcript created during the engine run.

     `main` really hashed the installed model (`engine(verify=True)`). No audio went through the engine in these probes.
  2. `mutate.py`: eight reverts of round-1 fixes, each in a scratch copy of `transcribe.py` and run against the copied `tests/test_transcribe.py`. The copy pointed read-only at the installed `runtime/whisper`, so the model-digest test was exercised.
  3. `python -m unittest tests.test_transcribe tests.test_score_api -v` in the repository, with `PYTHONDONTWRITEBYTECODE=1`: **25 tests OK**. Both engine tests ran and were not skipped, including the float32 instruction-clip test with similarity ≥ 0.95.
- **NOT_RUN:**
  - the full Python and JavaScript suites (the resolution reports 395 and 175);
  - any browser check (the transcript rendering was traced in code);
  - `transcribe.py` on `C:\Users\suraj\tanuki-data` (forbidden).

  Nothing was downloaded.
- **Cleanup and side effects:**
  - No `whisper-cli` process was left running afterwards.
  - No `tanuki-transcribe-*` or `.transcribe-work-*` folder was left in `%TEMP%`.
  - All mutation copies were deleted.
  - One side effect: the test run refreshed the git-ignored cache `tools/__pycache__/export_results.cpython-313.pyc` despite `PYTHONDONTWRITEBYTECODE`. It is a regenerable cache and ignored by `.gitignore:3`.
  - No repository file other than this report was written.

## My understanding
`transcribe.py --data-root <dir> [--session <id>] [--language ja|en] [--overwrite-drafts]` walks `<root>/<session>/trials/<trial>/<attempt>/trial.json`. With `--session`, it restricts the run to that session, and it reports a filter that matches nothing instead of exiting silently. Every console line is `<session>/<trial>/<attempt>: <status>` and never includes speech. For each attempt it:
- converts the recording to 16 kHz in a work folder inside the attempt folder, and sweeps any folder of that kind a killed run left behind;
- runs a whisper.cpp model whose digest was checked once for the run;
- writes `transcript.json` atomically: a synced temporary file with a unique name, then a replace. The replace is skipped if the transcript changed while the engine ran. A corrected transcript is never replaced.

A malformed attempt is reported by error kind, and the run continues. The scoring view treats any non-object transcript as "unreadable", so the attempt can still be opened.

## Fix verification

### R51-F01 (Major): verified fixed
- **Code:** `transcribe.py:283` now takes `sid = tfile.parents[3].name`. For `<root>/<sid>/trials/<tid>/<aid>/trial.json`, `parents[3]` is `<sid>`. Lines 293–295 report a `--session` with no match and return 1.
- **R51's probe, rerun:**

  | Arguments | Exit | Output |
  |---|---|---|
  | (none) | 0 | `P01-S1/t1/a001: skipped: no recording …` and `P02-S1/t1/a001: …`. Each line now names its session. |
  | `--session P01-S1` | 0 | only the `P01-S1/…` line |
  | `--session trials` | 1 | `no attempts found for session trials` (R51 saw it match both sessions) |
  | `--session P03-S1` | 1 | `no attempts found for session P03-S1` |

- **Would a revert be caught?** Yes. Reverting to `parents[2]` fails `test_main_finds_a_session_and_survives_a_bad_attempt`. Removing the `return 1` fails the same test.
- **New defects from the fix?**
  - **A session with no attempts** (a session folder holding only `session.json`) gives exit 1 and `no attempts found for session P04-S1`. The message is accurate and helpful.
  - **A session whose attempts have no recording** gives exit 0 with one `skipped: no recording` line per attempt. That is also correct.
  - **Console output:** the error path prints `ExcType: message[:120]`. Every message I could provoke is clean:
    - `TranscribeError` texts and `UnicodeDecodeError` (byte and position only);
    - `FileNotFoundError` (a path, truncated);
    - JSON decode errors (line and column only).

    None carries transcript text.
  - One untidy edge that predates this round: an invalid `--session` (`../x`, `P01 S1`) raises `StoreError` with a traceback after the model hash, instead of a one-line message. It contains no speech and no data. I mention it, but it is not a finding.
  - Under PowerShell, an empty `--session ""` behaves like no filter. Only drafts are written, so this is benign.
- **Residual:** the same silent "nothing, exit 0" outcome is still possible when the data root itself is wrong. See F01 below.

### Minors F02–F08: brief check
- **F02:** verified.
  - Malformed records under `main`: a string file entry, a string sample rate, a non-object transcript, a `trial.json` that is not UTF-8, and a missing WAV. Each was reported on its own line, the run continued to the later `Z9` attempt, and the exit code was 0.
  - Removing the type validation fails four test cases.
  - **Test gap (not raised as a finding):** narrowing `except Exception` back to the round-1 tuple is **not** caught by any test (all eight selected tests still pass). The validation now turns the known cases into `TranscribeError`, so the broad catch only matters for unexpected errors, for example an odd whisper JSON giving `AttributeError`. A test with a runner that raises `AttributeError` would close the gap.
- **F03:** verified. `[]`, `null`, `"text"`, a string `engine`, a string `segments`, a non-dict segment and a string `start` all return without raising, with times set to `None`. `score.js` `fmt(null)` shows `–`. One residual is raised below as F03.
- **F04 (work folder and sweep):** verified.
  - The work folder is `tempfile.mkdtemp(prefix=".transcribe-work-", dir=attempt_dir)`. It is removed in `finally`.
  - `sweep_work` runs first in every `transcribe_attempt`, including attempts that end up skipped.
  - Reverting to `%TEMP%`, or removing the sweep, fails the test.
  - No other code walks the attempt folder (grep), so the hidden folder cannot confuse scoring or export.
  - **Interaction (noted, not raised):** two runs that overlap on the same attempt can sweep each other's live work folder. Probe 7 shows the result: the first run's attempt fails with `FileNotFoundError`, it is reported as "not transcribed", and nothing is corrupted or left behind. This is acceptable.
- **F05 (race re-check):** verified.
  - The bytes are compared again just before the replace. A correction saved during the run is kept, and the temporary file is removed.
  - The probe also covered the case "no transcript before, one created during the run": the result was skipped, and the corrected file was kept.
  - The temporary file is unique and synced.
  - Removing the second check fails the test.
  - The window left between the re-check and `os.replace` is microseconds, which is acceptable.
  - One interaction with the new unique names is raised below as F02.
- **F06 (model check per run):** verified.
  - `main` calls `engine(verify=True)` once, then passes `eng` to every attempt.
  - A standalone `transcribe_attempt` without a runner verifies on each call.
  - Ignoring `verify` fails `test_a_model_that_does_not_match_its_digest_is_refused`, when the model is installed.
  - The engine test asserts both recorded digests.
  - The executable's digest is recorded but not pinned. That matches what the resolution claims.
- **F07:** `--language ja|en` reaches `-l` and is recorded per transcript. The English limitation is stated in the record and in SETUP. Verified.
- **F08:**
  - The new tests exist and fail on reverts (table above). The F02 catch-narrowing gap is noted under F02.
  - The float32 engine test ran and passed.
  - The record now says the earlier 11-clip check was written as float32. R51 had stated that clip check exercised the 16-bit path. The earlier run cannot be re-verified from here, but the new engine test does exercise float32 on one clip, so the evidence gap is closed going forward.

## Findings

### M5-004-R52-F01 — Minor — a wrong or empty `--data-root` still prints nothing and exits 0
- **Location:** `transcribe.py:280-296`. `seen` and the "no attempts" message apply only when `--session` is given.
- **Requirement:** R51-F01's failure scenario ("nothing is transcribed, nothing is printed and the exit code is 0"), and SETUP's documented command.
- **Evidence:** probe 4 ran `main(["--data-root", "<scratch>\does-not-exist"])` and got exit 0, empty stdout and empty stderr. That run still hashed the 874 MB model.
- **Failure scenario:** the researcher mistypes `--data-root D:\tanuki-dat`, or points at the parent folder: the glob `*/trials/*/*/trial.json` then matches nothing. The console stays silent, the scorers have no drafts, and nothing says why. This is the same silent outcome F01 fixed for the session filter.
- **Fix:** if the root does not exist, or `seen == 0` with no filter, print `no attempts found under <root>` to stderr and return 1. Optionally check `root.is_dir()` before hashing the model.
- **Verification:** extend the main test with a missing root and an empty root, each expecting exit 1 and the message.
- **Scope blocked:** none.

### M5-004-R52-F02 — Minor — a failed replace leaves a uniquely named `.partial` holding transcript text, and nothing ever removes it
- **Location:** `transcribe.py:247-261`. Nothing removes `part` if `_status(target)`, `shutil.copy2` or `os.replace` raises. `sweep_work` (line 203) matches only `.transcribe-work-*`.
- **Requirement:** R51-F04 and R51-F05 (keep speech and transcripts in known places, and clean up work files). The new unique name means each failure leaves a new file, where round 1 had one fixed name that the next run overwrote.
- **Evidence:** probe 8 made `os.replace` raise `PermissionError`, which is what Windows raises when another process holds `transcript.json` open without share-delete. The result:
  - `.transcript.json.27240.c77a412c.partial` remained, and it contains the draft text.
  - The next successful run wrote `transcript.json` but left the `.partial` in place.
- **Failure scenario:** a corrector has `transcript.json` open in a program that holds the file open (or the disk fills up during the history copy). Each `--overwrite-drafts` run reports "not transcribed (PermissionError …)" and leaves another hidden copy of the transcript in the attempt folder. Withdrawal handling or a data inventory that lists `transcript.json` and `transcript-history/` would not know about these copies. They do stay inside the research-data root, so the severity is low.
- **Fix:** wrap lines 253–261 in `try/except BaseException: part.unlink(missing_ok=True); raise`. Also make `sweep_work` remove `.transcript.json.*.partial`.
- **Verification:** a test that makes `os.replace` raise, then asserts that no `.partial` remains. A second test asserts that a stale `.partial` is swept on the next run.
- **Scope blocked:** none.

### M5-004-R52-F03 — Minor (low likelihood) — `NaN`/`Infinity` times in a transcript still stop the attempt from opening
- **Location:** `score_api.py:120` (`num` accepts any float) and `tools/experiment_server.py:406` (`json.dumps` with the default `allow_nan=True`).
- **Requirement:** R51-F03, "a bad transcript must not stop an attempt from being scored".
- **Evidence:** probe 6. `{"status":"machine-draft","segments":[{"start":NaN,"end":Infinity,"text":"a"}]}` is accepted by Python's `json.loads`, and `_transcript` returns `start: nan, end: inf`. `json.dumps(..., allow_nan=False)` rejects that result. The server's default `dumps` would send the literal `NaN`, which the browser's `JSON.parse` rejects. `score.js:98` would then show a fetch error, and the attempt would not open.
- **Failure scenario:** this needs a hand-edited file, or a future correction tool, that writes a non-finite time. It is unlikely, but it is the same failure class R51-F03 was meant to close.
- **Fix:** `num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None`.
- **Verification:** add the NaN/Infinity body to the bad-content loop in `test_the_view_carries_a_transcript_when_there_is_one`, and assert `start is None` and that `json.dumps(view, allow_nan=False)` succeeds.
- **Scope blocked:** none.

## Open research decisions / evidence gaps
These are unchanged from R51 and are not code defects:
- whether scorers see drafts at all (scoring-protocol gate);
- accuracy on older adults' iPad recordings (a gate for relying on drafts beyond navigation);
- English accuracy (English-arm gate).

## Verdict
**PASS_FOR_SCOPE**, for the M5-004 round-2 fix verification of the snapshot above.

- **R51-F01 (Major):** fixed. R51's probe now behaves correctly, a revert to `parents[2]` (or removing the no-match exit) is caught by a test, and the fix added no defect.
- **F02–F08:** fixed as described. Each revert I tried except one (narrowing the per-attempt catch) is caught by a test.
- **New Minors R52-F01 to F03:** edge cases that remain or interact with the fixes: a silent wrong data root, stray `.partial` files after a failed replace, and non-finite times. None blocks this scope. They can be fixed without re-review, per the project's cadence.

**Not covered:** the full test suites, browser rendering, real participant audio or accuracy, and any later edits. This is not a participant-use approval.
