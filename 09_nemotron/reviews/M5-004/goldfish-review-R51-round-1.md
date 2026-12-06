# Goldfish review — M5-004 (draft transcription) / focused + critic / R51 / round 1

## Provenance and scope
- **Fresh context:** yes. A subagent started without the development conversation. It read `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet, the cited goal sections and the code. It saw no other reviewer's verdict.
- **Snapshot:** packet `reviews/M5-004/packet.md`. All ten SHA-256 digests matched at the start and again before this report was written, so the snapshot is unchanged. The base commit is `46b8553`, but the files under review are uncommitted or untracked, so the commit alone does not identify them.
- **Stage/lenses:** focused and critic. Areas: installer integrity, transcription correctness, overwrite and history rules, privacy (no speech in logs, temporary files), the scoring-page integration, and evidence.
- **Files inspected:**
  - in scope: `tools/install_whisper.py`, `transcribe.py`, `score_api.py`, `experiment/score.html`, `experiment/score.js`, `tests/test_transcribe.py`, `tests/test_score_api.py` (transcript test), `validation/transcription.md`, `SETUP.md` §5 and the whisper row, `requirements.txt`;
  - context: `goal.md` (0.5 header, §8, §10 data layout, §13 checklist), `decisions.md` D12, `session_store.py` (layout, `float_wav`), `tools/experiment_server.py` (`do_GET` error handling), `.gitignore`, `stimuli/source/texts.json` (the scripts).
- **Executed** (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r51`):
  1. `python -m unittest tests.test_transcribe tests.test_score_api -v`: 19 tests OK, including the engine test, which ran because the engine is installed.
  2. Checks against the official sources: release metadata from the public GitHub API and a HEAD request to Hugging Face. Nothing was downloaded again (details under Install below).
  3. Local SHA-256 of `runtime/whisper/whisper-blas-bin-x64-b5454.zip` and `models/ggml-large-v3-turbo-q8_0.bin`: both match the pins.
  4. `probe.py` and `probe_session.py`: malformed-input and `--session` probes on synthetic data roots in scratch.
  5. `rerun_clips.py`: the 11 cached clips, copied into scratch attempts (start frame 10 s) and run through `transcribe_attempt` with the real engine.
- **NOT_RUN:**
  - The full Python and JavaScript suites; the packet reports 389 and 175 passing.
  - Any browser check of the scoring page. Its handling was traced in code.
  - `transcribe.py` on `C:\Users\suraj\tanuki-data`, which the packet forbids.
- No processes were left running. No `tanuki-transcribe-*` folders were left in `%TEMP%`. No repository file was changed apart from this report.

## My understanding
- An optional, offline post-session step turns each attempt's recorded WAV files into a machine-draft Japanese transcript with a pinned whisper.cpp build and model.
- Segment times go on the attempt's audio clock: the file's `start_frame / sample_rate` plus whisper's offset.
- The result is written atomically to `<attempt>/transcript.json`. A transcript a person has corrected (status not `machine-draft`) is never replaced. A draft is replaced only with `--overwrite-drafts`, and the old one is kept in `transcript-history/`.
- The source audio is only read. The console prints counts, never text.
- The scoring page shows the transcript, collapsed and labelled as a machine draft, as clickable lines that seek the player. It must never act as a score, and a bad transcript must not stop an attempt from being scored.

## Verified without findings
- **Install:**
  - **Binary:** the GitHub release `b5454` asset `whisper-blas-bin-x64.zip` has published digest `sha256:b1158bd1…ffbf3` and size 21715607, uploaded by `github-actions[bot]`. Its commit `d1be6fde…` is identical to tag `v1.9.5` (compare status `identical`), so "b5454 (v1.9.5)" is accurate. The release is flagged as a prerelease, but it is the same commit as v1.9.5.
  - **Model:** Hugging Face `ggerganov/whisper.cpp` reports `X-Linked-ETag` `317eb69c…e259a1` and `X-Linked-Size` 874188075. Both are the official sources and match the pins.
  - **Download:** the hash is checked on a `.partial` file before `replace`, so nothing is extracted or used unverified. Zip extraction is safe: the code checks for absolute and `..` paths, and `zipfile` also strips drive letters and `..`. Everything is written under `runtime/whisper/`, which `.gitignore:12 runtime/` covers (`git check-ignore` confirmed this for `.partial`, `.extracting` and `models/`).
- **WAV and resampling:**
  - Float32 (format 3) and 16-bit PCM both read correctly. Multichannel input is averaged to mono.
  - 48 kHz becomes 16 kHz at ratio 1:3, and 44.1 kHz at 160:441. A 44.1 kHz 16-bit stereo 440 Hz tone came out as 16000 frames at 16 kHz, peak 0.500, dominant frequency 440.0 Hz.
  - Each segment file goes on its own clock (unit test). Rerun clips placed at 10 s produced segment starts of 10.0.
- **whisper-cli invocation:** the call is `-l ja -oj -of <prefix> -np`. stdout and stderr are captured and thrown away, so the transcript whisper prints is never echoed. Failures report only the exit code. Offsets are read from `offsets.from/to` in milliseconds.
- **Overwrite rules:** a corrected transcript is skipped, an existing draft is skipped unless the flag is given, an unreadable transcript is skipped, and history is copied before the replace. Covered by the unit test.
- **Source audio and temporary folder:** source audio is unchanged (unit test; in the rerun all 11 copies and originals had identical hashes). The temporary folder is removed in `finally` (none were left after 12 engine runs).
- **Scoring page:**
  - All transcript text, status and times are set with `textContent`. The test value `<b>火曜日</b>` is passed through as text.
  - The transcript is collapsed (`<details>`), titled "Transcript (machine draft, N line(s))", with a "not a score… score what you hear" note.
  - The view is operator-only, behind the existing `/api/op/score/` check.
- **Evidence:** the rerun reproduces the record.

  | Clips | Similarity | Time per clip |
  |---|---|---|
  | 7 instruction clips | 1.000 | 4.9–5.3 s |
  | 4 encouragement clips | 0.967 (the only difference is ほか → 他) | 4.7–4.8 s |

  The record gives 4.9–5.1 s and 4.8 s. The small difference is normal run-to-run variation.

## Findings

### M5-004-R51-F01 — Major — `--session` never matches, and console lines lose the session
- **Location:** `transcribe.py:183-187` (`sid = tfile.parents[2].name`).
- **Requirement:** the documented interface `transcribe.py --data-root <dir> [--session <id>]` (docstring line 3) and usable per-attempt status across a data root.
- **Evidence:** for `<root>/<sid>/trials/<tid>/<aid>/trial.json`, `parents[2]` is the literal folder `trials`; the session ID is `parents[3]`. `probe_session.py` built a root with sessions `P01-S1` and `P02-S1`:
  - no filter → `trials/t1/a001: skipped: no recording …` twice;
  - `--session P01-S1` → no output at all, exit 0;
  - `--session trials` → both sessions processed.
- **Failure scenario:**
  - After session P07-S1 the researcher runs `python transcribe.py --data-root D:\tanuki-data --session P07-S1`. Nothing is transcribed, nothing is printed and the exit code is 0. Scorers then work without drafts.
  - Without the filter, every line reads `trials/<trial>/<attempt>: …`. When trial and attempt IDs repeat across sessions, a "not transcribed (…)" line cannot be traced to its session.
- **Fix:** use `sid = tfile.parents[3].name` (or `tfile.relative_to(root).parts[0]`). If `--session` matches no attempt, say so and exit non-zero.
- **Verification:** a unit test calling `main([...,'--session', X])` on a two-session root, with the engine stubbed or attempts that have no recording, asserting that only X's lines appear and start with `X/`.

### M5-004-R51-F02 — Minor — one malformed record or a timeout aborts the whole data-root run
- **Location:** `transcribe.py:189-192` catches only `TranscribeError, OSError, ValueError, KeyError`; `transcribe.py:134`, `:144-150`, `:109`.
- **Requirement:** the packet's "error handling across a data root". One attempt's problem should be reported and the run should continue, as `scoring.load_attempts` does for problems.
- **Evidence:** `probe.py` §3. Each malformed attempt was followed by a valid one, and the run **aborted** with a traceback before printing anything:
  - `upload.files = ["microphone.wav"]` → `TypeError: string indices must be integers`;
  - `upload.sample_rate = "48000"` → `TypeError: unsupported operand type(s) for /`;
  - an existing `transcript.json` containing `[]` → `AttributeError: 'list' object has no attribute 'get'` (line 134 `old.get`).

  Also, by reading the code: `subprocess.run(..., timeout=3600)` raises `subprocess.TimeoutExpired`, which is not caught. A long or stuck file stops the whole run. The tracebacks contain no speech.
- **Failure scenario:** a hand-edited or truncated record early in the sorted order stops transcription for every later session in the root.
- **Fix:** catch `Exception` per attempt in `main` and print the exception type and a short message (no text content), or validate types explicitly. Also treat a non-dict `old` as "unreadable".
- **Verification:** run `main` on a root holding each malformed case followed by a valid attempt; the valid attempt must still be reported.

### M5-004-R51-F03 — Minor — a valid-JSON but non-object transcript stops the attempt from opening for scoring
- **Location:** `score_api.py:114-120`.
- **Requirement:** the packet asks "Does an unreadable transcript break the view?". goal §10 says `transcript.json` is "generated then human-corrected", so hand edits are expected.
- **Evidence:** `probe.py` §1 called `score_api._transcript` on:
  - `[]`, `null` and `"text"` → `AttributeError` (`doc.get`);
  - `{"engine": "whisper.cpp", "segments": []}` → `AttributeError` (`(doc.get("engine") or {}).get`).

  `experiment_server.do_GET` catches only `StoreError` and `ValueError` (lines 516-519). The exception therefore escapes the handler, the connection closes without a response, and `score.js:98` shows a fetch failure in `listMsg`. Only `{broken` (invalid JSON) is tested, and it is handled.
- **Failure scenario:** a corrector writes `"engine": "whisper.cpp"` instead of an object, or saves `null`. That attempt can no longer be opened on the scoring page (no players, no sheet) until someone finds and fixes the file. The message the scorer sees does not name the cause.
- **Fix:** return `{"status": "unreadable", "segments": []}` when `doc` is not a dict. Read `engine` with an `isinstance` check. Optionally coerce `start`/`end` to numbers or `None`.
- **Verification:** extend `test_the_view_carries_a_transcript_when_there_is_one` with `[]`, `null` and a string-valued `engine`.

### M5-004-R51-F04 — Minor — participant audio and transcript text are staged in the system `%TEMP%`, outside the research-data root
- **Location:** `transcribe.py:141` (`tempfile.mkdtemp(prefix="tanuki-transcribe-")`).
- **Requirement:**
  - goal §10: authoritative files live in the research-data directory.
  - goal §10: withdrawal handling must locate recordings and transcripts.
  - goal §10: avoid speech and transcripts outside approved places.
- **Evidence:** each run writes `part<i>.wav` (16 kHz participant speech) and whisper's `part<i>.json` (transcript text) to `%TEMP%`. Removal relies on `finally`. A hard kill does not run `finally`: Task Manager, power loss, or closing the console while whisper runs (Windows gives the process about 5 s). In those cases the files stay in the user profile's temporary folder. That location is not in the data inventory and is not searched by withdrawal handling.
- **Failure scenario:** the PC loses power during a 3-minute transcription. Participant speech and a draft transcript remain in `C:\Users\<user>\AppData\Local\Temp\tanuki-transcribe-xxxx\` indefinitely.
- **Fix:** put the work folder inside the data root, for example `<data-root>/.transcribe-work/` or the attempt folder. Sweep stale work folders at startup. Record the location in `validation/transcription.md` and the data inventory.
- **Verification:** a test with a runner that raises, checking that no work folder remains, plus a check that the work folder sits under the data root.

### M5-004-R51-F05 — Minor — the write path re-checks nothing after the engine run and does not fsync
- **Location:** `transcribe.py:129-137` (status check) against `:163-169` (history and replace).
- **Requirement:** "corrected transcripts never overwritten; atomic write" (packet scope 2).
- **Evidence:**
  - The corrected-status check runs before an engine run that can take minutes. The replace runs afterwards without checking again. A correction saved in that window is replaced: it survives only in `transcript-history/`, so the rule "a corrected transcript is never overwritten" is broken.
  - `part.write_bytes(body)` has no `flush`/`fsync` before `os.replace`, unlike the pattern `score_api.save_sheet` adopted for R48-F04. After a crash the file can be empty or partly written, and from then on `transcribe.py` reports "skipped: an unreadable transcript exists".
  - The fixed `transcript.json.partial` name collides if two runs overlap.
- **Failure scenario:** a researcher hand-corrects an attempt while a colleague runs `--overwrite-drafts` across the root. The corrected file is silently swapped for a new draft.
- **Fix:** read the target again immediately before the history copy and replace, and skip if its status is no longer `machine-draft` or its bytes changed. Fsync the temporary file. Use a unique temporary name.
- **Verification:** a unit test whose runner changes the transcript to `"status": "corrected"` mid-run; the result must be "skipped" and the file unchanged.

### M5-004-R51-F06 — Minor — each transcript records a model digest that was not checked when it was produced
- **Location:**
  - `transcribe.py:58-63`: `engine()` checks only that the files exist.
  - `transcribe.py:156-158`: `model_sha256` is the constant `MODEL_SHA256`.
- **Requirement:** `AGENTS.md`: "keep evidence with … file identity". The installer's promise is "checked against its published SHA-256 before it is used".
- **Evidence:** the digest is verified only at download (`install_whisper.fetch`) and in a skippable unit test. If `models/ggml-large-v3-turbo-q8_0.bin` were replaced or corrupted later, every transcript would still claim `317eb69c…`. The executable is not identified at all.
- **Fix:** hash the model once per `main()` run (about 1–2 s for 874 MB) and refuse on a mismatch, or record the measured digest. Optionally record the `whisper-cli.exe` digest.
- **Verification:** a test with a stub model file of different content: `main` must refuse, or the recorded digest must differ.

### M5-004-R51-F07 — Minor — Japanese is hard-coded although goal 0.5 requires transcription in both languages, and the record omits this
- **Location:**
  - `transcribe.py:107` (`-l ja`) and `:158` (`"language": "ja"`);
  - `validation/transcription.md` "What this does not show".
- **Requirement:** `goal.md` 0.5 header and engineering consequences: "the later transcription must handle both [Japanese and English]"; decision D12.
- **Evidence:** there is no language option and no per-session language field to read. An English attempt would be decoded with Japanese forced, which typically gives a Japanese rendering or translation rather than English text. The limitation is not listed in the validation record.
- **Failure scenario:** once an English arm is approved, English recall drafts are wrong in a way that does not look like an error. The language is recorded as `ja`, but only someone who reads the JSON would notice.
- **Fix:** add `--language {ja,en}` (or take it from the session record when one exists) and store it per transcript. Until then, state the Japanese-only limit in the record and in SETUP. This is a gate for the English arm, not for Japanese use.
- **Verification:** a unit test that the flag reaches the command line, and a later English clip check.

### M5-004-R51-F08 — Minor — tests and evidence leave the risky paths unexercised
- **Location:** `tests/test_transcribe.py:89-101`; `validation/transcription.md`.
- **Requirement:** `AGENTS.md`: "Test observable behavior and failure modes".
- **Evidence:**
  - `test_the_installed_engine_transcribes_japanese` runs on a sine tone and asserts only `status == "written"`. It exercises no Japanese and no segment parsing, since the result can have zero segments.
  - No automated test covers:
    - `main` (F01 slipped through);
    - the error path across a data root (F02);
    - an existing unreadable transcript;
    - the 16-bit read path;
    - removal of the temporary folder.
  - The clip check is the only evidence of parsing real whisper output. All 11 cached clips are 16-bit PCM at 48 kHz, so that check exercised the 16-bit path, not the float32 path real recordings use. The record does not say so.
- **Fix:**
  - Rename the engine test, or give it a short synthetic Japanese clip generated at test time (no repository fixture is needed).
  - Add `main` tests with a stub runner. The runner can be made injectable through `main` or `transcribe_attempt`.
  - Note the WAV format of the clip check in the record, or convert one clip to float32 and rerun it.
- **Verification:** the new tests fail against the current snapshot for F01 and F02.

## Open research decisions / evidence gaps
- **Showing drafts to scorers (scoring-protocol gate).** Should scorers see a machine draft while scoring at all, including on the predefined independently scored subset? A draft could anchor credit decisions (for example 他 against ほか, or a misheard unit). goal §8 forbids generated grades but does not settle this; the scoring protocol should state it.
- **No accuracy evidence on target speech (gate for relying on drafts beyond navigation).** There is none on older adults' spontaneous speech, iPad room recordings, or leakage of the Tanuki's voice. The record states this correctly.
- **English transcription (English-arm gate, D12).** See F07.

## Verdict
**NOT_READY**, for the M5-004 scope and the snapshot listed above.

- **Blocking:** F01 (Major). The documented `--session` mode silently does nothing, and every console line names the wrong session component.
- **Minors:** F02–F08 are robustness, provenance and evidence issues. Each has a small, testable fix.
- **What passed:**
  - The installer's sources and digests are the official ones and are checked before use.
  - WAV reading, resampling, clock placement, protection of the source audio, removal of the temporary folder on normal exit, the absence of speech in console output, and XSS safety on the scoring page all hold.
  - The cached-clip results reproduce.
- **Not covered:**
  - real participant audio and accuracy;
  - browser rendering of the transcript box (traced in code only);
  - the full test suites;
  - earlier checkpoints.

After F01 is fixed and covered by a test, and F02–F03 are fixed, this scope would be expected to pass. This is not a participant-use approval.
