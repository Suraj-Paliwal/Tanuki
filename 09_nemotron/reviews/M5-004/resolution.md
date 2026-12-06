# Resolution — M5-004

## Round 1 (R51: NOT_READY, 1 Major, 7 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R51-F01: `--session` took the session ID from the wrong folder level, so it transcribed nothing, silently, and every console line lost the session | Major | Fixed: `tfile.parents[3]` (`<root>/<session>/trials/<trial>/<attempt>`). `--session` with no match now says so and exits 1. Test: `test_main_finds_a_session_and_survives_a_bad_attempt`; reverting to `parents[2]` fails it. |
| R51-F02: one malformed record or a whisper timeout aborted the whole run | Minor | `_files` checks the record's types: file entries, sample rate, names. A timeout becomes a `TranscribeError`. `main` catches any error per attempt and prints its kind and a short message, never the content. A transcript that is valid JSON but not an object counts as unreadable. Tests: `test_malformed_records_are_refused_one_by_one`, and the main test (a bad S2 attempt does not stop S1). |
| R51-F03: a transcript that is not an object stopped the attempt from opening for scoring | Minor | `score_api._transcript` returns "unreadable" for any non-object, takes `engine` and `segments` only of the right type, and turns non-numeric times into null. The test covers five malformed contents. |
| R51-F04: participant audio and transcript text were staged in the system `%TEMP%` | Minor | The work folder is inside the attempt folder (`.transcribe-work-*`), deleted after each attempt, and stale ones are swept at the next run. Test: `test_work_files_stay_inside_the_attempt_folder_and_are_swept`; staging in `%TEMP%` again fails it. Recorded in `validation/transcription.md`. |
| R51-F05: the "corrected" status was not checked again after the engine run; no fsync; fixed temporary name | Minor | The new transcript is written to a uniquely named file and synced. The target is read again and the write skipped if it changed during the run. Test: `test_a_correction_saved_while_the_engine_runs_is_kept`; removing the second check fails it. |
| R51-F06: the recorded model digest was a constant, never checked | Minor | `engine(verify=True)` hashes the model once per run and refuses a mismatch. Each transcript records that digest and the executable's digest. Tests: a mismatch is refused, and the engine test asserts both digests. |
| R51-F07: Japanese was hard-coded | Minor | `--language ja|en` is recorded per transcript. English accuracy is stated as not measured, in the record and in SETUP: a gate for the English arm. |
| R51-F08: risky paths untested; the float32 path not exercised by the evidence | Minor | Tests added for `main`, `--session`, the error paths, work-folder placement and the race. The engine test now transcribes a cached synthesized instruction written as a float32 WAV and requires a similarity of at least 0.95 to the script; it is skipped when the engine or the clips are missing. The record says the earlier check also used the float32 path. |

Open (research), from R51:
- whether scorers see machine drafts at all, including on the independently scored subset;
- accuracy on older adults' speech recorded through the iPad;
- English.

Snapshot after the fixes, for the round-2 check of F01:

| Path | SHA-256 |
|---|---|
| `transcribe.py` | `9e1c741cae3e424e125c028c7ba2873ca7aa4521c82dda430345b5ed75a2d738` |
| `score_api.py` | `d79629e121be468f6b3d255a5b6ecba168657da8f5fbc546f5847cd59e69026d` |
| `tests/test_transcribe.py` | `74095077bf0a82da5f9bd601cc8f4a950128def39b9a8f3bb73e7b80a832ab49` |
| `tests/test_score_api.py` | `ca4d09ac61ca83d3a1910f0bd647901056bbf9668d3824557617ffeda71f21ab` |
| `validation/transcription.md` | `d75e4d9cca879925b7aaabe56b5ca276615bcc02c6b2fd55bf97fb89b04d185d` |
| `SETUP.md` | `8f6397083fbc61433a12847de457299d318bcdad9183635509f5a4edfd80ea25` |

Tests: 395 Python and 175 JavaScript pass.

## Round 2 (R52: PASS_FOR_SCOPE for R51-F01, 3 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| M5-004-R52-F01: a wrong, missing or empty `--data-root` printed nothing and exited 0 | Minor | A missing data root prints "no such data root" (exit 2). No attempts at all prints "no recorded attempts under …" (exit 1). An invalid `--session` (R52 note) prints "not a session ID" (exit 2), not a traceback. Tested. |
| M5-004-R52-F02: a failed final replace left a `.partial` file holding draft text | Minor | The partial file is removed when the replace fails, and stray ones are swept at the start of each attempt. Tested with a replace that raises, and with a stray file. |
| M5-004-R52-F03: NaN or Infinity times reached the response and broke the JSON | Minor | `_transcript` keeps finite numbers only. The test checks the view serialises with `allow_nan=False`. |
| R52 note: narrowing the per-attempt catch was untested | — | The main test now drives a runner that raises `RuntimeError`: reported per attempt, and the run completes. |

**M5-004 is complete.** Tests: 404 Python and 175 JavaScript pass (the count includes the break/ratings tests of the next checkpoint).

| Path (after round 2) | SHA-256 |
|---|---|
| `transcribe.py` | `f771933138eb7a12c721c609676239684a9494fe20ab6133632ad17522c45066` |
| `score_api.py` | `2213929790a6783f1c1f0f3a01eafed19bbd6914cfcc22d3b5dcc4ed28ef53bc` |
| `tests/test_transcribe.py` | `d4f66cd7106c0f3f864d5dc5e52b135b8c5308f45fa61e5e02d14eaabd2f81a9` |
| `tests/test_score_api.py` | `7168e5d0066eca2759cd453e75fa8a1dd41ef2d783005fabbee012d7b7711681` |
