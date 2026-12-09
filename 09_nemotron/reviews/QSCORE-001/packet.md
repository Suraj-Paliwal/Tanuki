# Review packet — QSCORE-001 (question study: scoring, reference cuts, export, scoring page, replay; checkpoint D)

- **Reviewer:** `R62`. Report: `reviews/QSCORE-001/goldfish-review-R62-round-1.md`.
- **Context (read first):**
  - `DEVELOPMENT_PLAN.md` (2026-12-09), "Researcher interface and data" and "Implementation checkpoints" step 4:
    - question-level intervals;
    - the seven units are counted once per story across all three answers, with per-question evidence kept;
    - the earlier completion boundary governs, so a delayed tap never extends an answer past a spoken ending;
    - double scoring is a predefined ~20% of main-story material;
    - contrasts are 1.5−1.0 and 2.0−1.0, with the participant as the unit;
    - mixed protocol versions are refused in the pooled analysis, and legacy sessions stay readable.
  - Protocol `C:\Users\suraj\Downloads\Ethics\Latest\2_研究計画書.docx` §6-2 (measures; you may read it).
  - The record a question story produces: `src/experiment/questions.js` `record()`, which has `questions[]` with `answer_zero`, `ended_at`, `end_route`, `candidates` and `prompt`. Plays carry `question`. The controller was reviewed in `reviews/QCTL-001`.
  - Open research decision: how prompts across questions aggregate into secondary scores. The code marks these measures provisional.

## Scope

1. **`scoring.py`.**
   - `PROTOCOL`, `THRESHOLDS` and `LEGACY_THRESHOLDS`.
   - New entries in `FIXED_RULES`.
   - `check_sheet`: `answer_completion_onsets`.
   - `answer_windows`, `_score_questions`, `windows_credited`, `set_accounting_windows`, `question_reference_cuts`.
   - `participant_results`: thresholds per protocol, `group_legacy`, `mixed_protocol_participants`.
   - `double_scoring_subset` for question-v1.
   - Questions to answer:
     - Is a unit counted once?
     - Are units between answers excluded?
     - Does a spoken onset end its answer only when earlier?
     - Are rule-4 checks applied across answers?
     - Can a not-reached question ever become a 0?
     - Are reference cuts per answer, with speech in progress at each answer's start handled?
     - Is the per-answer before/after-prompt accounting right?
2. **`analyse_reference.py`**: the `zero` parameter of `cut`.
3. **`tools/export_results.py`.**
   - The new `answers.csv`.
   - The `protocol` columns.
   - `participants.csv` with the union of thresholds.
   - The summary's `group_differences_legacy`.
   - Annotations for question stories (window-based `initial_credit`).
4. **`tools/select_double_scoring.py`**: the protocol in the plans.
5. **`score_api.py`** (`answers` in `attempt_view`), **`experiment/score_core.js`** (`pageWindows`, `answerOnsets`, `ruleFourProblems` with windows) and **`experiment/score.js` / `score.html`** (per-answer onset marking, answer markers).
6. **`replay_api.py`** (`answers`, play `question`) and **`experiment/replay.js` / `replay.html`** (answer periods and question labels).

Not in scope: the iPad and researcher pages and the server (review QUI-001).

## Evidence

- `tests/test_question_scoring.py` (13), `tests/test_score_core.mjs` (13), and the updated `tests/test_scoring.py`: legacy groups now under `group_differences_legacy`.
- Full suite: 466 Python pass; every `tests/*.mjs` passes.

## Permissions

Read-only except your report. You may run `python -m pytest -q tests/test_question_scoring.py tests/test_scoring.py tests/test_analyse_reference.py tests/test_score_api.py tests/test_replay_api.py` and `node --test tests/test_score_core.mjs` from `09_nemotron`. You may also write throwaway scripts under a scratch folder of your own outside the repository to trace cases. Do not open `C:\Users\suraj\tanuki-data`. Do not start servers or browsers.
