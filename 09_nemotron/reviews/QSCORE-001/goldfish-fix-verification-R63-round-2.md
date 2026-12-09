# Goldfish review — QSCORE-001 / fix-verification / R63 / round 2

## Provenance and scope
- **Fresh context:** yes. I started as a subagent with no development-chat history. I read only `reviewers/GOLDFISH.md`, the round-2 packet, R62's report, `resolution.md`, the project instructions (AGENTS.md) and the code, tests and fixture they cite. Fix verification allows reading R62's findings, so I did.
- **Snapshot:** packet `reviews/QSCORE-001/packet-round-2.md`. The packet has no hash manifest; HEAD is `64265b2` with a dirty working tree, and the fixture and generator are untracked. My SHA-256 manifest (first 16 hex) at the start and again at the end: scoring.py `21f21b4ef0ab0b18`, analyse_reference.py `72f285ec17c8dc72`, tools/export_results.py `b7a43880fc19490b`, tests/test_question_scoring.py `2e3a483db8967d5f`, tests/fixtures/question_parity.json `1d386b13564e798f`, tools/make_question_parity.mjs `dc53d69a8d40c78d`, src/experiment/questions.js `034fc402b579ceb2` (the same as R62's), decisions.md `6dc7245e5e300a07` (unmodified against HEAD). **Unchanged** during the review.
- **Stage and lenses:** fix verification. Lenses:
  - scoring correctness for R62-F01 and R62-F02 and how they interact;
  - missing is not zero;
  - export faithfulness.

  **Question:** are R62-F01 and R62-F02 fixed, without regressing the legacy path or the Minor fixes (F03 cut filter, F04, F05 fixture)?
- **Files inspected:**
  - Code: `scoring.py` (full), `tools/export_results.py` (full), `analyse_reference.py` (diff and `cut`), `src/experiment/questions.js` (L225–475: how `no_speech`, `end_route`, `not_reached_reason` and `cap_reason` are set), `tests/test_question_scoring.py` (full), and the summary of `tests/fixtures/question_parity.json`.
  - Context only: `experiment/ipad.js` L845–865 (the recovered-after-reload record), `tools/experiment_server.py` L560–600 and L805–825, and `decisions.md` D14 and the open-decisions table.
  - Uses of `answer_windows` and `no_speech` in `score_api.py` and `replay_api.py` (grep).
- **Executed:** Python, with `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, and TMP/TEMP set to my scratch folder.
  - `python -m pytest -q tests/test_question_scoring.py tests/test_scoring.py tests/test_analyse_reference.py`: **PASS, 76 passed**.
  - Throwaway trace `…\scratchpad\r63\scripts\trace.py` (outside the repository). It imports the test helpers and calls `score_attempt`, `_trial_status` and `export_results.export` on a temporary `Root()`, which it deletes afterwards. It covers cases A–J below.
- **NOT_RUN:**
  - `tools/make_question_parity.mjs` (forbidden by the packet). So I could not confirm that the fixture is reproducible from the current `questions.js`; I only checked that the controller file is unchanged since R62.
  - Node tests, the full suite, servers, browsers and the iPad.
  - `C:\Users\suraj\tanuki-data` was not opened.

## My understanding
1. Every question-v1 attempt, whatever its state, should export three per-question rows to answers.csv. The states include unadjudicated, stopped, faulted, needing review and scored. Each row carries:
   - the status and the not-reached reason;
   - the live end time and route;
   - the time limit and why it was set;
   - the per-answer no-speech flag;
   - the window used for scoring.

   The unit measures stay blank unless the story is scored, and a spoken 「以上です」 that ends the scoring window must not hide the live tap time.
2. A question-v1 story in which every answer ran to its time limit with no speech detected is the "timeout with no speech" governed by `no_speech_timeout`. By default it is excluded (`TIMEOUT_NO_SPEECH`), so it is never a silent 0; with `zero` it is 0.
3. An answer ended by End answer or the mark before any speech is "nothing to add" and is scored as given.
4. A unit credited in an answer where the detector heard nothing is an entry or record conflict and needs review.
5. The legacy free-recall path keeps its TIMEOUT-based rule unchanged.

## Verification of the R62 Majors

### R62-F01 — FIXED (with Minor residuals F01–F02 below)
- **Rows built before any return.** `score_attempt` L369–371 builds `a.answers = answer_rows(answer_windows(trial, onsets))` for every `protocol == "question-v1"` record. That happens before the "not adjudicated" return and before every other return, including the story_id mismatch (trace H: 3 rows) and the non-scored outcomes.
- **Overwrite only on success.** `_score_questions` replaces `a.answers` only on its final success path (L716). The rows are copied dicts, so the windows mutated at L664–669 never leak into the blank rows of a story that later needs review. Trace E: the measures stay `[None, None, None]`.
- **Row contents.** `answer_windows` (L540–545) now carries `not_reached_reason`, `route`, `no_speech`, `cap_s`, `cap_reason` and the live `ended_at`, separate from the scoring `end`/`end_reason`. `ANSWER_ROW_KEYS` and `ANSWER_FIELDS` include all of them, plus `outcome` and `scored`. The controller sets each field (questions.js L248–251, L402–404, L449–456), and a record always holds all three answers (L119–122), so three rows come out whenever the record has `protocol`.
- **Test.** `test_f01_every_question_story_has_its_rows_scored_or_not` passes. It covers:
  - a story stopped in Q3 (route `stopped`, not_reached with reason `stopped`, blank units);
  - an unadjudicated story;
  - a spoken onset with `end` 50 and `ended_at` 70.

  Trace J independently gives 9 rows for 3 stories: silent-excluded, needs-review and unadjudicated.
- **Not fully closed:** records without a `protocol` field (F02 below), and the measure columns of the unscorable-units case (F01 below).

### R62-F02 — FIXED for its stated verification (with Minor residuals F03–F05 below)
- **Silent to every limit is never a silent 0 under the default.**
  - `_score_questions` L632 sets `a.no_speech` only when every one of the three windows has `no_speech is True` and route `answer_cap`.
  - `_trial_status` L798 now applies `no_speech_timeout` when `a.protocol == PROTOCOL`.
  - Trace A: `no_speech=True`, `TIMEOUT_NO_SPEECH` under the default and `SCORED` (0) under `zero`.
  - Export (trace J d1): planned_trials `TIMEOUT_NO_SPEECH` with a blank full_units; attempts.csv `no_speech=True`.
  - `participant_results` uses a value only when the status is `SCORED` (L832), so the story never enters a condition mean or the single-trial sensitivity analysis.
- **"Nothing to add" by End answer is scored as given.** Test rec2: three button-ended silent answers give `no_speech=False` and are scored. The same holds for the mixture in trace B (two silent time limits, then a silent button press): scored 0. That follows the FIXED rule as written; see the open decisions.
- **A credited unit in a silent answer needs review.**
  - L699–704: a counted unit whose *first* evidence is in a `no_speech` answer gives NEEDS_REVIEW (test rec3; trace E).
  - It does not catch later statements inside a silent answer (F03 below).
- **No regression on the legacy path.**
  - For records without a protocol, the `_trial_status` condition still requires `outcome == "TIMEOUT"`, as before. `a.no_speech` there still comes from `terminal.no_speech` (L350).
  - For question-v1, `a.no_speech` is recomputed on the scoring path before any status decision. `_score_questions` refuses an adjudicated TIMEOUT (L608) before L632, so the two routes cannot combine.
  - `tests/test_scoring.py`, including `test_f02_a_no_speech_timeout_follows_its_rule` and `test_r46_f03_…`, passes unchanged.
- **Stories where only some answers were silent** are scored normally; the silent answers simply add no units (trace B, D). No interaction defect, apart from F03 below.
- **Interactions with the Minor fixes.**
  - `analyse_reference.cut`: the new filter (L87–90) applies only when `zero` is passed explicitly, so the legacy `cuts()` path, which passes no `zero`, is byte-for-byte the same logic.
  - The filter changes no cut **value**. A cut needs `deadline < end`, and any resumption onset that could cancel it has `rec ≤ deadline < end`, so that onset is kept. Only the no-cut reason can change, which was the intent.
  - `test_f03` and `test_f05` (5 scenarios, one of them with speech in progress at answer zero) pass.
  - `unknown_protocol_participants` is in both `participant_results` and summary.json.

## Findings (new, all Minor)

### QSCORE-001-R63-F01 — Minor — answers.csv shows unit measures for an unscorable story, and a window built from a rejected onset
- **Location:**
  - `scoring.py` `_score_questions` L659–662, then L716.
  - `score_attempt` L371.
- **Requirement:** FIXED_RULES `answer_rows`: "the unit measures are blank unless the story is scored … the window used for scoring".
- **Evidence:**
  - **Unscorable units.** When a unit is unscorable, `a.unscorable_units` is set but the code goes on to L716 and fills `units_first`, `before_prompt` and `after_prompt`, while `a.scored` is False. Trace F: `scored=False`, rows `[(1,1),(1,1),(0,0)]`.
  - **Rejected onset.** When an onset is rejected as outside its answer (L620–625), the exported row still uses it. Trace G: Q1 shows `start 10.0, end 5.0, end_reason spoken_completion`, an inverted window that was never used for scoring.
- **Proposed fix:**
  - Blank the measure keys in `a.answers` whenever `not a.scored` at the end of `_score_questions`. Alternatively, make the rule say "blank unless fully counted".
  - For the pre-scoring rows, either build them from the live ends only (onsets=None), or keep the adjudicated onset in its own column and mark the window "unchecked" until validation passes.
- **Verification:** an export test with an unscorable unit (blank measures, `scored=False`), and one with an out-of-range onset (no inverted window, or a clearly labelled unchecked one).

### QSCORE-001-R63-F02 — Minor — a question-v1 attempt recovered after a reload gets no answer rows and a blank protocol
- **Location:**
  - `experiment/ipad.js` L858: the recovered record is `{recovered_after_reload, chunks_held}`, with no `protocol` and no `questions`.
  - `scoring.load_attempts` L914–916 adds defaults for `trial_id` and `attempt_id` only.
  - `score_attempt` L369 builds rows only when the record has `protocol == PROTOCOL`.
- **Requirement:** R62-F01 / FIXED_RULES `answer_rows` ("every attempt has one row per question … whatever its scoring state"), and the protocol §6-2 reporting of 欠測と中止.
- **Evidence:** trace I. A recovered record gives `terminal FAULT` and **0** answer rows. In attempts.csv its `protocol` is blank although its session is question-v1, so the FAULT is labelled as if it were a free-recall attempt, and per-question completion counts from answers.csv miss reload faults.
- **Proposed fix:**
  - In `load_attempts`, `trial.setdefault("protocol", session.get("protocol"))`.
  - When a question-v1 record has no `questions`, emit three rows with status `not_recorded` and reason `recovered_after_reload`, or the routes the server logged in `rt["questions"]` if they can be read from the event log.
- **Verification:** a test with a recovered record in a question-v1 session. It should give three rows, and attempts.csv should show protocol question-v1.

### QSCORE-001-R63-F03 — Minor — the silent-answer cross-check looks only at a unit's first evidence
- **Location:** `scoring.py` L699–704.
- **Requirement:** FIXED_RULES `question_no_speech`: "A unit credited in an answer where the detector heard no speech needs review". This is the question-v1 analogue of R46-F03, the conflict between the detector and the scorer.
- **Evidence:**
  - Trace D: unit 1 at 12 (Q1, speech) and 45 (Q2, `no_speech: true`). No review; scored; `repetitions=1` counts the impossible statement.
  - Trace D2: unit 2 correct in Q1, **wrong** in Q2, correct again at 85 in Q3 (`no_speech: true`). No review, and the unit is credited. Its rule-4 credit rests entirely on a statement inside an answer where the detector heard nothing.
  - Wrong times in a silent answer are never checked either.
- **Proposed fix:** raise NEEDS_REVIEW when any evidence or wrong time of any unit lies inside an answer with `no_speech is True`, not only the first evidence of a counted unit.
- **Verification:** the D and D2 cases give NEEDS_REVIEW, and the existing rec3 case still does.

### QSCORE-001-R63-F04 — Minor — the silent-answer review comes after the unit detail is filled, so a NEEDS_REVIEW story exports counted units
- **Location:** `scoring.py` L672–698 fill `a.prompt_audible`, `a.unit_detail`, `a.windows` and `a.interval`; the return at L702–704 comes after them.
- **Requirement:** export faithfulness. Every other review path returns before `unit_detail` is filled, so a NEEDS_REVIEW attempt has no counted units.
- **Evidence:** trace E and J (d2). attempts.csv shows `needs_review=True` with `prompt_audible=55.0`, and units.csv has `counted=True` rows for units 1 and 2 of that attempt. Anyone summing `counted` per unit or per story from units.csv picks up an attempt that was not analysed.
- **Proposed fix:** do the no-speech cross-check, which needs only the windows and the sheet, before L663. Alternatively, clear `unit_detail` and `prompt_audible` on that return.
- **Verification:** for a NEEDS_REVIEW attempt from the silent check, units.csv has no counted rows and attempts.csv has a blank `prompt_audible`.

### QSCORE-001-R63-F05 — Minor — the story-level no_speech is false for unadjudicated and needs-review stories, and the decision is not recorded as open
- **Location:**
  - `scoring.py` L350 and L632.
  - `decisions.md` D14 "Not decided by this", and the open-decisions table.
- **Requirement:**
  - Export faithfulness: attempts.csv `no_speech`.
  - resolution.md F02 says the rule is "a proposal, listed as open in decisions.md D14".
- **Evidence:**
  - Trace J (d3): an unadjudicated story silent to every time limit gives attempts.csv `no_speech=False`. The same happens for any review return before L632. Only the per-question rows in answers.csv carry the truth.
  - `grep -n -i "no_speech|no speech|nothing to add|R62" decisions.md` finds nothing, and decisions.md is unmodified against HEAD. So the claim in resolution.md that the rule is listed in D14 is not borne out.
- **Proposed fix:**
  - Compute the story-level no_speech from the questions next to the rows in `score_attempt`, before any return.
  - Add the `question_no_speech` proposal, including the mixed case in the open decisions below, to D14 "Not decided by this", or to the table that links it to goal.md §14.
- **Verification:** attempts.csv shows `no_speech=True` for the unadjudicated silent story, and decisions.md names the open choice.

## Open research decisions / evidence gaps
- **Mixed silent stories** (gate: analysis freeze). Two answers run silent to their limit and the participant presses End answer on the third without speaking (trace B). Under the current FIXED rule this is a **scored 0**, because "every answer at its time limit" fails. Whether a story with no detected speech in any answer is a real 0, whatever route closed its last answer, is a research call under 欠測を0点に置き換えない. The per-answer `no_speech` and `route` in answers.csv let it be re-derived either way.
- **Missing per-answer `no_speech`.** A missing (`null`) `no_speech` counts as speech (trace C: three time limits with `no_speech: null` give SCORED 0). The controller always writes a boolean when an answer closes (questions.js L404 and L450), so this only matters for malformed or hand-edited records. I note it as a coverage limit, not a defect.
- **The F05 fixture** was not regenerated or re-derived by me (generator NOT_RUN). The parity claim rests on the fixture as committed in the working tree and on `questions.js` being unchanged since R62.
- **Packet gap:** no hash manifest or base commit (EGM §6). This reviewer supplied its own (above).

## Verdict
**PASS_FOR_SCOPE** for the two Majors.
- **R62-F01: FIXED.** Every question-v1 record with a `protocol` exports three rows whatever its scoring state. The rows carry the not-reached reasons, live ends, routes, limits and the tap time separately from a spoken ending, and the measures are blank on every not-scored path except the unscorable-units case (R63-F01).
- **R62-F02: FIXED** against its stated verification:
  - a story silent to every time limit is `TIMEOUT_NO_SPEECH` by default and 0 only under `zero`;
  - an End-answer silence is scored as given;
  - a unit credited with first evidence in a silent answer needs review;
  - the legacy TIMEOUT path is unchanged.
- **Five new Minors (R63-F01 to F05):**
  - F01: row and measure consistency;
  - F02: recovered records lose their protocol and rows;
  - F03: the cross-check sees only first evidence;
  - F04: the review is placed after the unit detail is filled;
  - F05: the story-level no_speech is false before scoring, and decisions.md does not record the open rule.

  None of them puts a missing story into a condition mean as 0.

This verdict does not cover:
- the Node tests or the full suite;
- regenerating the parity fixture;
- the scoring page, replay or iPad behaviour;
- any research approval of the no-speech or mixed-silence rules.
