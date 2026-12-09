# Review packet — QSCORE-001 round 2 (R63 fix verification of R62-F01 and F02)

- **Reviewer:** `R63`. Report: `reviews/QSCORE-001/goldfish-fix-verification-R63-round-2.md`.
- **Read:** `goldfish-review-R62-round-1.md` (the findings) and `resolution.md` (the fixes and tests).
- **Verify:**
  - **R62-F01:** `scoring.answer_rows` / `answer_windows` and `score_attempt` (rows set before any return); `_score_questions`; `tools/export_results.py` (`ANSWER_FIELDS`, `answer_rows`). Does every question-v1 attempt now produce three rows whatever its scoring state, with not-reached reasons, live ends, routes and limits, and blank measures unless scored?
  - **R62-F02:** FIXED_RULES `question_no_speech`; `_score_questions` (`a.no_speech`, the review of a credited unit in a silent answer); `_trial_status`. Check:
    - Is a story silent to every time limit never a silent 0 under the default rule?
    - Is a "nothing to add" End answer scored as given?
    - Does the new no-speech path interact badly with the legacy path (`a.outcome == "TIMEOUT"`), or with stories where only some answers were silent?
  - Also look at the interactions with the Minor fixes: `analyse_reference.cut` with `zero` now drops events after the answer's end (the legacy path must be unchanged); `unknown_protocol_participants`; the parity fixture `tests/fixtures/question_parity.json` from `tools/make_question_parity.mjs`.
- **Permissions:** read-only except your report. You may run `python -m pytest -q tests/test_question_scoring.py tests/test_scoring.py tests/test_analyse_reference.py`. Do not run `tools/make_question_parity.mjs`: it rewrites the fixture in the repository. You may use a scratch folder of your own outside the repository. Do not open `C:\Users\suraj\tanuki-data`, and do not start servers or browsers.
