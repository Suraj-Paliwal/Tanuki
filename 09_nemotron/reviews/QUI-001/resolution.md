# QUI-001 — resolution of R61 (round 1)

R61 (fresh Goldfish, critic stage) returned **PASS_FOR_SCOPE**: no Blocker or Major, 7 Minor (`goldfish-review-R61-round-1.md`). Under the lighter cadence the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 | The enable flow ("Turn on microphone and sound") has a generation token, and every `closeAudio` (Stop, break, end) bumps it. After each wait the flow checks the token. A cancelled flow closes only what it opened, never reports `audio_enabled`, and reports `enable_failed` with `cancelled_by_stop`. A Stop while the flow is running cancels it even before the microphone exists (`stopCapture`). `startAttempt` is wrapped: a start that throws is reported as `start_refused`, or the attempt is faulted if it had begun, so the server's `active` never sticks. |
| F02 | The iPad sends `answer_open` and `answer_closed` with retries (`reportReliably`; `answer_closed` now carries `version`). The server applies an `answer_open` only when it is newer than the last version applied. An `answer_closed` closes the open answer when it names that answer, or a newer one. A close that arrives before its open is never reopened. A mark the iPad did not apply (`completion_applied.accepted: false`) appears as a researcher-page note. The `trial_terminal` question summary is bound to that attempt. Tests: `test_retried_answer_reports_never_rebind_the_mark_to_an_older_answer_r61_f02`. |
| F03 | `ratings.encouragement_played` ignores an encouragement whose `stopped_at` is at or before its audible start (test `..._r61_f03`). |
| F04 | The INSTRUCTION phase now reads 「説明を聞いてください」. The practice wording (Q2 「お店では」, and the differences from the main template) is added to `questions_design.to_review` for the Japanese reviewers. It is not changed now: all 18 voice sets were being re-rendered from the current text, and the wording is the reviewers' decision. |
| F05 | `decisions.md` D14 records the researcher's 2026-12-09 decisions and the engineering defaults still awaiting confirmation. `DEVELOPMENT_PLAN.md` gets dated notes, the status paragraph is corrected, and the `voice_lab.py` docstring updated. |
| F06 | The browser driver is now in the repository: `tools/check_question_flow.mjs` (basic flow, and `--speech <wav>` for the encouragement flow). It starts its own throwaway server, uses muted headless Edge with fake devices, and prints diagnostics on failure. New server tests cover `question_keys` with the wrong length or duplicate keys, and voice sets without question clips. |
| F07 | `check_stimuli` lists a voice set without three question clips for every story as needing attention, so it is no longer offered (test `..._r61_f07`). |

**Found while re-running the browser check.**
- Three of six runs failed intermittently, for three different reasons:
  - a story ended between Q1 and Q2;
  - an answer never opened;
  - a re-enable failed with "Failed to fetch".
- All three fit refused connections: Python's default listen backlog of 5, on a busy machine (the voice render was running). A refused heartbeat ends a trial as a lost connection.
- `TLSThreadingHTTPServer.request_queue_size` is now 64 (`tools/bench_server.py`). After that, 4 of 4 runs passed. This is consistent with the cause but does not prove it.
- The same server runs with the iPad, so this matters there too. It is worth watching in the iPad run.
