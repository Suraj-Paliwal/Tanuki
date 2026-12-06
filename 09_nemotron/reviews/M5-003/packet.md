# Review packet — M5-003 (scoring page)

- **Reviewer:** `R48`. Report: `reviews/M5-003/goldfish-review-R48-round-1.md`.
- **Context:**
  - `goal.md` §8 (scorer entries, evidence timestamps, adjudication; no scoring during recall), §9 (security: operator credential; Host and Origin checks; no generic file server for the research data), §10 (data: never expose the research-data directory through a generic file server; avoid speech in logs).
  - `ui/ux.md` §5 "Review and score".
  - `M5-001` (`scoring.py`) and `M5-002` are complete and reviewed.

## Scope

1. **Security** (`tools/experiment_server.py` routes `/api/op/score/*`; `score_api.py`).
   - Is every route operator-only?
   - Path handling: `safe_id` on session, trial and attempt; the file index; the file name taken from the record.
   - Could any request read or write outside the attempt folder, or overwrite a sheet without keeping the earlier one?
   - Can the iPad capability reach these routes?
   - Origin and Host checks on the POST.
   - Body size.
   - Does anything leak in logs or responses that should not?
2. **Correctness.**
   - `attempt_view`: units, markers, files on the clock.
   - `audio_pcm16` conversion: format checks, channels, a file with gaps (several segment files).
   - `save_sheet`:
     - checks (`check_sheet`, scorer ID against the name, story);
     - the atomic write and history;
     - the returned scores against `scoring.score_attempt`.
   - The page (`score.js`):
     - clock conversion from the player position;
     - several segment players;
     - loading an existing sheet;
     - the adjudicator flow;
     - XSS: everything is set with `textContent`.
   - Blinding: is the pause condition shown anywhere?
3. **Tests** (`tests/test_score_api.py`) and the `SETUP.md` §5b instructions.
   - You may drive the page headless with the server from `make_server` (scratch harness in `scratchpad\scoreui\`: `srv.py`, `drive.mjs`; copy it and change its ports).

## Rules

- Inspect and report only.
- Scratch goes in a new `r48/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r48`.
- Use ports 8850–8854 and CDP 9349. Any headless browser must run with `--mute-audio`. Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only; never run the server on it for writing. Use a temporary data root.
- No microphone.

## Snapshot

| Path | SHA-256 |
|---|---|
| `score_api.py` | `53c817d51580c84ae7162ae255ac2f6ae13d3ffa35427976209704e5eb178964` |
| `experiment/score.html` | `2181c6ac0a7aa7474aba09ed06a80e1e93dc542e344ad6fc16abdde64acd9385` |
| `experiment/score.js` | `75501d0eba328b68551fdaddbaba8e285bd16e85165361e1273bb7a3f35fbef7` |
| `tools/experiment_server.py` | `58d01ddb4397620a753da7133c2ce2ec1bad455ce33a53664215a285da6c3e84` |
| `tests/test_score_api.py` | `96ee82c791bca234a804695d87c9de79479be4d745bd02bfbed7b9e4fbf89287` |
| `SETUP.md` | `9d53ac02202358f4f2547eb5e3aec0137b0cf5ffb62658b79099624dfc8abc49` |

These files will not change while you review. Tests: 376 Python and 168 JavaScript pass.

## Report

Write the report to `reviews/M5-003/goldfish-review-R48-round-1.md` in the usual Goldfish format:
- a verdict;
- findings `R48-F01…`, each with a severity, evidence and a concrete failure scenario.
