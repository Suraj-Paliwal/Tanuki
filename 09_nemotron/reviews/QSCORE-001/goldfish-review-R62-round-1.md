# Goldfish review — QSCORE-001 / critic / R62 / round 1

## Provenance and scope
- **Fresh context:** yes. I was started as a subagent with no development-chat history, and I read only the packet, the project instructions, the referenced code, tests and sources. I can't verify isolation beyond that.
- **Snapshot:** packet `reviews/QSCORE-001/packet.md`. The packet has **no file/hash manifest and no base commit**, which `EGM_WORKFLOW.md` §6 requires. I recorded my own SHA-256 manifest of the 15 reviewed files when I started and checked it again at the end (`sha256sum -c`). All 15 matched, so the snapshot was **unchanged** for the reviewed scope. HEAD is `18612eb`, with a dirty working tree and `tests/test_question_scoring.py` untracked. During the review, other files changed in the working tree: `experiment/ipad.js`, `tools/experiment_server.py`, `DEVELOPMENT_STATUS.md`, `decisions.md` and `tests/test_experiment_server.py`. They belong to QUI-001 and are out of scope. I read `experiment/ipad.js` for context only (how `plays` and `detector_events` reach `trial.json`), so that context may be stale.
  - Start hashes (abbreviated): scoring.py 0a144c79…, analyse_reference.py d30d706a…, tools/export_results.py 46fd59e6…, tools/select_double_scoring.py 785403ed…, score_api.py cf2c50cc…, experiment/score_core.js 7714a5de…, experiment/score.js a3ec0f7e…, experiment/score.html 1ea3726d…, replay_api.py 3d33d668…, experiment/replay.js 2aaaac22…, experiment/replay.html a9292f1b…, src/experiment/questions.js 034fc402…, tests/test_question_scoring.py e0f6ca1e…, tests/test_score_core.mjs b2cf1b9f…, tests/test_scoring.py 804ba41a….
- **Stage/lenses:** critic. Lenses:
  - scoring correctness against the protocol and DEVELOPMENT_PLAN.md: unit dedup, answer windows, completion boundaries, rule 4, not-reached never 0;
  - reference-cut parity with the live controller per answer;
  - separating the analysis by protocol;
  - export faithfulness;
  - parity between the scoring page and Python;
  - test adequacy.

  **Readiness question:** does checkpoint D (step 4: scoring, replay and export) implement question-level scoring, reference cuts and export correctly for synthetic work?
- **Files inspected:**
  - Scoring and analysis: `scoring.py` (full), `analyse_reference.py` (full), `tools/export_results.py` (full), `tools/select_double_scoring.py` (full).
  - APIs: `score_api.py` and `replay_api.py` (diffs).
  - Pages: `experiment/score_core.js` (relevant parts), `experiment/score.js` and `score.html` (diffs), `experiment/replay.js` and `replay.html` (diffs).
  - Controller and runner: `src/experiment/questions.js` (full), `src/experiment/runner.js` (lines 36–193), `src/experiment/pause.js` (`PauseTimer`).
  - Allocation: `allocation.py` (`session_plan`).
  - Tests: `tests/test_question_scoring.py` (full), the `tests/test_score_core.mjs` diff, and the `Root` helper in `tests/test_scoring.py`.
  - Documents: `DEVELOPMENT_PLAN.md`, `EGM_WORKFLOW.md` §5–8, `goal.md` (no-speech lines). From the protocol `2_研究計画書.docx` I read §6-1, §6-2 and §6-3, extracted as text into my scratch folder.
- **Tools and tests executed:** Python 3.13.9 and Node v24.14.0, with `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, and TMP/TEMP set to my scratch folder.
  - `python -m pytest -q tests/test_question_scoring.py tests/test_scoring.py tests/test_analyse_reference.py tests/test_score_api.py tests/test_replay_api.py`: **PASS, 91 passed**.
  - `node --test tests/test_score_core.mjs`: **PASS, 13/13**.
  - Throwaway traces in `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r62\scripts\`:
    - `trace1.py`: synthetic scoring and export cases.
    - `sim.mjs` and `parity.py`: drive the real `QuestionTrialController` through a three-answer dialogue story and compare its committed deadlines per answer with `analyse_reference.cut(…, zero=answer_zero)`.
- **NOT_RUN:** the full 466-test suite (not permitted), servers, browsers, the iPad.

## My understanding
A question-v1 story has one adjudicated sheet. Its seven units are credited once for the whole story, and only from evidence that lies inside one of the three answer windows. Each window opens at its question's audible end. It closes at the earliest of these: the spoken 「以上です」 onset annotated for that answer, the live end (End answer, the researcher's mark, or the time limit), and a stop or fault. So a late tap never extends an answer, and nothing said between answers counts. Rule 4 (the final clear version counts; an unresolved contradiction earns 0) is applied over the statements in all three windows together. A story that was stopped, that faulted, or that has a question not reached is never scored, and so never becomes 0. Reference stories are cut offline, per answer, with the live controller's pause rules, starting from that answer's start; speech already in progress at that start arms the timer. Participants are analysed with the thresholds of their own protocol. Question-v1 participants get the 1.5−1.0 and 2.0−1.0 paired contrasts; legacy sessions are reported apart, and participants with mixed protocols are left out of every pool. The export, the scoring page and the replay all show the three answer periods.

What holds (verified):
- A unit is counted once (trace D/E; the test passes).
- Evidence between answers is excluded.
- A spoken onset ends its answer only when it is earlier than the live end.
- Rule 4 is applied across answers.
- A stopped story is never 0.
- `pageWindows` and `ruleFourProblems` in score_core.js mirror `answer_windows` and the rule-4 checks in `_score_questions`.
- The live controller and the offline cut give the **same** deadline in every answer I simulated. I tested thresholds 1.0, 1.5 and 2.0. Q2's speech began during the question and was still going at answer zero. Q3's onset straddled answer zero. In one run, End came before the deadline, and the offline result was no cut, matching the live controller.

## Findings

### QSCORE-001-R62-F01 — Major — answers.csv (and AttemptScore.answers) leave out every question story that is not fully scored, so not-reached questions, stops and button use never reach the export
- **Location:**
  - `scoring.py` `_score_questions` L681–683: `a.answers` is filled only on the final successful path. Every early `return` (TIMEOUT, terminal ≠ COMPLETE, missing window, no upload, times outside the recording, rule-4 review) leaves it `[]`. Stories that are not adjudicated, or are adjudicated ABORTED or FAULT, never reach `_score_questions` at all.
  - `tools/export_results.py` L178–181 builds `answers.csv` only from `a.answers`.
  - `answer_windows` (L527–530) does not carry `not_reached_reason`, the live `ended_at`, or `cap_reason`. The live end and `cap_s` are computed but left out of `ANSWER_FIELDS`.
- **Requirement:** DEVELOPMENT_PLAN.md:
  - "If a limit or Stop prevents subsequent questions, mark them not reached with a reason";
  - "log the route so button use can be reported by condition";
  - required check "replay/export identifies all question boundaries".

  Protocol §6-2 says 回答時間, 完遂率, 欠測と中止 are to be reported.
- **Evidence:** `trace1.py` case A builds a question-v1 dialogue story that was stopped in Q3: Q1 and Q2 were answered, Q3 has status not_reached, and the adjudicated outcome is ABORTED. `export()` writes **zero rows** to answers.csv for it. attempts.csv shows ABORTED with a blank interval. Case C (the same story, not yet adjudicated) also gives `a.answers == []`. The not-reached status and its reason, the boundaries of the answered questions, and the routes therefore appear nowhere in the export. Two more gaps:
  - **Biased route reporting.** The routes in answers.csv describe only fully scored stories, so any report of button use by condition is biased towards stories that ran to the end.
  - **Lost tap time.** When a spoken onset ends an answer, `end` becomes the onset and the tap/mark time is lost. The secondary measure 回答時間, which depends on the live end, cannot be rebuilt from the export.
- **Proposed fix:**
  1. For every question-v1 attempt, build the per-question rows from `answer_windows(trial, onsets)` before any early return. Leave the measure columns (units_first, before_prompt, after_prompt) blank when the story is not scored.
  2. Add `not_reached_reason`, the live `ended_at`, `cap_s` and `cap_reason` to the rows and to `ANSWER_FIELDS`.
  3. Keep the `scored` column so analysts can filter.
- **Verification:**
  - Export a story stopped during Q3. It should give three rows: two with their windows and the route `stopped` (or the button), and one not_reached row with its reason and blank units.
  - An unadjudicated story should give three rows with blank measures.
  - A spoken-onset case should keep the button time in its own column.
- **Scope blocked:** export faithfulness for checkpoint step 4, and reporting of completion rate and button use.

### QSCORE-001-R62-F02 — Major — no-speech handling is not carried over to question-v1: the `no_speech_timeout` setting has no effect, and a story with no speech at all is scored 0
- **Location:**
  - `scoring.py` `_score_questions` (L581–684): it never reads the per-question `no_speech`, never sets `a.no_speech`, and has no equivalent of the R46-F03 cross-check at L412–417.
  - `_trial_status` L765 tests only `a.no_speech and a.outcome == "TIMEOUT"`, and question-v1 refuses TIMEOUT.
  - `RULES["no_speech_timeout"]` (value "exclude") is still recorded in every export's settings and digest.
- **Requirement:**
  - goal.md §6 / line 161: "No speech before the cap is a timeout, not a successful zero-score completion".
  - The `no_speech_timeout` setting.
  - Protocol §6-2: 欠測を0点に置き換えない (missing data is never replaced by 0).
  - EGM matrix M5: "Missing not zero".
- **Evidence:** `trace1.py` case B builds a question-v1 story whose three answers all ended at `answer_cap`, each with `no_speech: true`, and the adjudicator credits nothing. The result is `scored=True, full_units=0, no_speech=False`, and `_trial_status` returns `SCORED`. So the story enters the condition mean as 0, while the export says the rule `no_speech_timeout = exclude` was applied. There is a second gap: if a question has `no_speech: true` (the detector heard nothing) but the sheet credits a unit with evidence inside that answer, no review is raised. The legacy path treats that disagreement between detector and scorer as an entry or record error (R46-F03).
- **Proposed fix:**
  1. Define question-v1 no-speech in FIXED_RULES, and add it to the open decisions below if research must choose. For example: a story in which **every** answer ended by its time limit with `no_speech` is the "timeout with no speech" that `no_speech_timeout` governs. An End-answer or mark with no speech is the plan's allowed "nothing to add" (state explicitly whether that is a 0).
  2. Set `a.no_speech` accordingly, and let `_trial_status` apply the setting to it, without requiring outcome TIMEOUT.
  3. Add the per-answer cross-check: `no_speech` and a counted unit first evidenced in that answer → NEEDS_REVIEW.
- **Verification:**
  - Under the default setting, case B gives `TIMEOUT_NO_SPEECH` or excluded, never 0. Under `zero`, it gives 0.
  - A credited unit inside a `no_speech` answer gives NEEDS_REVIEW.
  - attempts.csv `no_speech` shows true for case B.
- **Scope blocked:** the primary analysis rows for the current protocol (affects the pooled condition means).

### QSCORE-001-R62-F03 — Minor — reference-cut reasons per answer can be wrong, and the `cut` column is always blank for question-v1
- **Location:**
  - `analyse_reference.cut`, L84–107, when called with `zero=` from `scoring.question_reference_cuts` L694.
  - `question_reference_cuts` L696 (`"cut": None`).
- **Requirement:** export faithfulness (reference_cuts.csv `reason`), and FIXED_RULES "question_cuts": each answer is cut "from its own start" within its own window.
- **Evidence:** `cut()` scans every detector event after the answer's zero, including those after the window's end. Take a reference story in which Q1 is silent and Q2 has speech from 41 to 43. Q1's result is then `{'cut': None, 'reason': 'recall ended before the pause qualified'}` (verified). The true reason is "no speech after recall start" in that answer, because Q2's offset armed Q1's scan. The cut value itself is right (None). For question-v1 rows, the CSV `cut` column is always blank and `no_cut` is false, so an analyst reading the legacy columns sees "no cut time" next to "a cut happened". Only `cut_per_question` carries the values.
- **Proposed fix:** pass the window end to `cut()` and ignore events received after it when deciding armed/no-speech (or at least when choosing the reason). For question-v1 rows, document that `cut` is not applicable or leave the column out, and point to `cut_per_question`.
- **Verification:** a unit test in which a silent Q1 is followed by speech in Q2. Q1's reason should be "no speech after recall start" at every threshold, and the deadlines for Q2 and Q3 should be unchanged.

### QSCORE-001-R62-F04 — Minor — a protocol value other than question-v1 or none is silently dropped from every group
- **Location:** `scoring.py` `participant_results` L790–828.
- **Requirement:** "mixed protocol versions are refused in the pooled analysis" (refused visibly, not lost); missing data is never hidden.
- **Evidence:** trace case G. A participant whose sessions all carry `protocol: "question-v2"` gets `protocol="question-v2"`. They are left out of `current`, `legacy` and `mixed_protocol_participants`, with no problem recorded, so they vanish from every group summary. A future protocol bump would lose participants without anyone noticing.
- **Proposed fix:** list any protocol other than {PROTOCOL, None} under an explicit key (or under `mixed_protocol_participants`/problems) and report it in summary.json.
- **Verification:** a test with one "question-v2" participant, who should appear in the refused/unknown list.

### QSCORE-001-R62-F05 — Minor — the tests miss the cases the packet asks about
- **Location:** `tests/test_question_scoring.py`.
- **Requirement:** test adequacy for "reference cuts per answer, with speech in progress at each answer's start handled" and for parity with the live controller; the required check "replay/export identifies all question boundaries".
- **Evidence:**
  - No question-v1 reference-cut test has speech in progress at an answer's zero. All onsets in the fixture follow the zero.
  - No fixture checks `cut(…, zero=)` against the actual `QuestionTrialController`. The expected values are worked out by hand.
  - No export test covers a stopped or unadjudicated question story (see F01).

  My own simulation (scratch `sim.mjs`/`parity.py`) shows parity holds for in-progress, straddling and ended-before-deadline answers, so this gap is about coverage, not a known defect.
- **Proposed fix:** add a reference fixture with an onset in Q2's question playback that continues past answer zero. Add a recorded parity fixture generated from `questions.js` (as the legacy parity fixture does for trial.js). Add the F01 export cases.
- **Verification:** the new tests pass and fail when `armed` initialisation is broken (mutation check).

## Open research decisions / evidence gaps
- **Prompt aggregation across questions** (already declared open; gate: secondary-measure freeze before collection). As implemented:
  - `initial_units` covers only what came before the story's *first* audible prompt, and `after_response_units` only what came after an answer's *own* prompt. So a unit first said in an unprompted Q3 after Q2's prompt belongs to neither (trace F: full 3, initial 1, after 1).
  - Per answer, `before_prompt` also counts units in answers that had no prompt.
  - The protocol §6-2 wording (最初の継続促しより前の区間, 継続促しが聞こえ始めてから初めて伝えられた情報) fits the story-level `initial_units` definition, but how to define "after" across questions needs a decision.
- **"Prefix" for multi-answer stories** (FIXED_RULES "question_cuts"). Cut answers are combined with uncut answers that ran to their ends, so later answers that follow an earlier answer's prompt fall inside the "prefix". This is an interpretation for the research team (gate: the reference-cut analysis plan), not a code defect.
- **No-speech semantics** (with F02). It is undecided whether an End-answer before any speech is a genuine 0 for that answer or story. Time-limit no-speech should follow goal.md §6. Gate: analysis freeze.
- **Double scoring.** Protocol §6-2: 採点者と対象範囲は収集開始前に固定する (the scorers and the scope are fixed before collection starts). The rule (2 of 9 stories from a hash of the participant ID) is deterministic, but that rule and the scorer names need to be recorded as frozen before collection. The rule also does not balance the picks across reference and dialogue stories or thresholds. Gate: collection start.
- **Timer accounting and timeout progression** are still pending (DEVELOPMENT_PLAN). The scoring takes the live `ended_at` and caps as given.
- **Packet gap:** no hash manifest or base commit (EGM §6). This reviewer supplied its own manifest (above).

## Verdict
**NEEDS_FIXES.** Scope: the question-v1 scoring, reference cuts, export, scoring page and replay listed in the packet, as of the hashes above.
- Core scoring passes the packet's questions: dedup, exclusion between answers, the earlier spoken boundary, rule 4 across answers, never scoring a not-reached story, and offline-to-live cut parity in my simulated cases.
- Two Major defects remain:
  - **F01:** the export loses every question story that is not fully scored, including not-reached questions and routes.
  - **F02:** `no_speech_timeout` and the no-speech cross-check are not applied to question-v1, so a story with no speech can enter the analysis as 0.

This verdict does not cover:
- the iPad, researcher pages or server (QUI-001), or the files changed concurrently;
- on-device timing, or anything in the full 466-test suite beyond the five Python files and one Node file I ran;
- any research approval.
