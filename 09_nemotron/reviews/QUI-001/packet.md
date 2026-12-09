# Review packet — QUI-001 (question study: materials, server, iPad and researcher pages; checkpoints B and C)

- **Reviewer:** `R61`. Report: `reviews/QUI-001/goldfish-review-R61-round-1.md`.
- **Context (read first):**
  - `DEVELOPMENT_PLAN.md` (2026-12-09): "Participant End answer control", "Clean participant layout", "Researcher interface and data", "Required checks".
  - The approved implementation plan's decisions, recorded in the header of `src/experiment/questions.js`:
    - all three questions are always asked;
    - the instruction plays in the practice story only;
    - a timeout moves on automatically;
    - Claude drafts the 30 questions, marked as drafts.
  - The controller itself was reviewed in `reviews/QCTL-001` (R60 PASS_FOR_SCOPE; fixes in `resolution.md`). It is in scope here only where the pages use it.
  - The protocol, `C:\Users\suraj\Downloads\Ethics\Latest\2_研究計画書.docx` §6-1 and §8, which you may read:
    - instruction and encouragement wording;
    - thresholds 1.0/1.5/2.0 s;
    - 90 s per answer, 180 s per story;
    - no face images or video;
    - retention.

## Scope

1. **Materials (checkpoint B).**
   - `stimuli/source/texts.json`: the instruction wording, `questions_design`, and three questions per story. Are they non-leading? Do any of them name or hint at a unit's answer?
   - `tools/voice_lab.py`: `question_ids`, `clip_text`, `missing_texts`, and `render_study` (42 clips, `manifest.questions`).
   - `tools/check_materials.py`: the question rows.
   - `tools/make_dev_stimuli.py`: the question clips.
   - `allocation.py` (`THRESHOLDS`), `tools/allocation_report.py`, and the regenerated `config/allocation.json` (a development candidate).
2. **Server** (`tools/experiment_server.py`, `session_store.py`).
   - `validate_setup`:
     - camera off only;
     - `ja` only;
     - consent `secondary_use`, where not ticked means not permitted.
   - `question_keys`, and the refusal of a session without question clips.
   - `protocol` and `retention` in the session record.
   - `completion_mark` bound to the open answer. Is it refused before and after an answer?
   - Stop with no trial running.
   - The `answer_open` / `answer_closed` / `trial_terminal` reports are reflected in `state` as `questions`, `answer_elapsed_s` and `budget_used_s`.
   - The video upload routes are removed, the store's video writers are removed, and `src/experiment/video.js` is gone.
   - Can the iPad capability now do anything it could not before? Can any route still store video?
3. **iPad page** (`experiment/ipad.js`, `ipad.html`).
   - The question controller wiring: `questionKeys`/`clipKey` and `stopClip`.
   - 回答を終える:
     - enabled only while an answer is open;
     - one tap per answer;
     - the acknowledgement;
     - reported with source `participant_button`.
   - The researcher mark is passed through with `question_id`, `version` and `attempt_id`.
   - 実験をやめる works between trials, and a start that is still waiting is refused.
   - No camera code remains.
   - A session from before the change is refused.
   - Phase texts and the layout targets.
   - Anything that could:
     - complete the wrong answer;
     - record outside a story;
     - leave the microphone open while the page says off;
     - leave the server's `active` stuck?
4. **Researcher page** (`experiment/researcher.js`, `researcher.html`).
   - Setup without the camera, plus the secondary-use choices.
   - The question status and the approximate answer timer.
   - The mark button enabled only while an answer is open.
   - Stop outside a trial.
   - The Q1·Q2·Q3 column.

Not in scope: scoring, export and replay for questions (checkpoint D, not started); real iPad behaviour.

## Evidence

- `python -m pytest -q tests/`: 454 pass. Every `tests/*.mjs` passes: `test_questions.mjs` 34, `test_runner.mjs` 26, and the others unchanged.
- `validation/question_flow_synthetic.md` and `_raw.txt`: two headless runs, muted, with fake devices only.

## Permissions

Read-only except your report. You may run `python -m pytest -q tests/test_experiment_server.py tests/test_check_materials.py tests/test_voices.py tests/test_allocation.py` and `node --test tests/test_questions.mjs tests/test_runner.mjs` from `09_nemotron`. Do not start servers or browsers. Do not open `C:\Users\suraj\tanuki-data`. The voice sets under `stimuli/voices/` are being re-rendered while you review: do not rely on their state.
