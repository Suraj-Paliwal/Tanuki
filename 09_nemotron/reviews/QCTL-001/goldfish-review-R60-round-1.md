# Goldfish review — QCTL-001 / critic / R60 / round 1

## Provenance and scope
- Fresh context: yes. Spawned as a subagent with no development-chat history; I saw only the packet, the referenced sources and the code. I saw no other reviewer's report.
- Snapshot: packet `reviews/QCTL-001/packet.md`. The packet has no file or hash manifest, so I recorded my own. Base commit `fef2a88`. Target files, hashed at the start and again at the end, were unchanged:
  - `src/experiment/questions.js` (untracked) `cfb25f43fc07bdb274978289a2aec111181ecfae00ac9df2b4607464f9ad1988`
  - `src/experiment/runner.js` (modified) `8061ba4064e1076c68c54156214b2c9864c519b9c0d745d0d3c10dc50b2170a9`
  - `tests/test_questions.mjs` (untracked) `7dbe3d91fae9419feb85a9a83b085d06d1daaa701ebc62808391ce3562e06cd2`
  - Dependencies: `src/experiment/pause.js` `e36f1f6d…6eb6`, `src/experiment/trial.js` `26eca2a0…eb6`.
  - By the end of the review, `git status` showed other modified files that were not in the snapshot at session start: allocation, voices, materials tools and README/SETUP. They are outside this packet's scope and do not touch the reviewed files. This review does not cover them.
- Stage/lenses: critic, covering state machine and timing, research invariants (the DEVELOPMENT_PLAN.md "Required checks") and test adequacy. Readiness question: is the question controller (checkpoint A) correct and adequately tested for synthetic work?
- Files inspected: packet.md, GOLDFISH.md, EGM_WORKFLOW.md, DEVELOPMENT_PLAN.md, questions.js, runner.js (including the diff), trial.js, pause.js, test_questions.mjs, the decisions.md index (D1/D4/D7 as referenced in code comments), and `experiment/ipad.js` lines 330–380 and 650–690 to see how the legacy page binds actions to attempts. All referenced sources were available.
- Executed:
  - `node --test tests/test_questions.mjs` from 09_nemotron: 22/22 PASS.
  - `node --test tests/test_runner.mjs`: 26/26 PASS.
  - A throwaway trace script `%TEMP%\r60\trace.mjs` imported questions.js, runner.js and pause.js by absolute URL. Its outputs are quoted in the findings below.
  - NOT_RUN: the iPad, real audio, the server, the browser.

## My understanding
One controller runs one story attempt. It plays the story once, plays the instruction only in practice, then asks three fixed questions in order. Each answer opens at the question's audible end and closes by End answer (`participant_button`), a researcher mark (`researcher_mark`) or the cap. A completion counts only if it names the open answer's question_id and lifecycle version. The cap is min(90, story budget left − 30 × questions still to ask), counted from the question's audible end, so all three questions are asked and total answer time stays within 180 s. A dialogue story may get at most one encouragement per question, committed on a tick at or after offset + threshold after a full guard re-check; a reference story gets none. A completion or cap during the encouragement stops only that clip, and the study moves on through a fixed between-question pause. Stop or fault ends the story at once: the open answer becomes `interrupted` and questions not yet asked become `not_reached`, never 0. The runner delivers `question_ended` with the question index, carries out `stop_prompt` on the encouragement clip only, and otherwise leaves the legacy `TrialController` path as it was.

I confirmed the main invariants by reading the code and by traces:
- Completion binding within one controller holds.
- Cap and commit ordering at the same instant is correct (cap at priority 4 runs before commit at 6, so a deadline after the cap never plays).
- No path gives a second encouragement or one in a reference story: once `a.prompt` is set, `onSpeech` returns early, the guard refuses `allowance_used`, and reference stories never create candidates.
- Budget accounting cannot exceed 180 s, because each charge is bounded by `cap_at`.
- `not_reached` and `interrupted` are assigned on every Stop or fault phase I traced.
- No state lacks an exit, given ticks and clip-end events. QUESTION exits only on a matching `question_ended`, which the runner always supplies.
- The legacy path differs only by an extra `time_basis` key and an extra `undefined` argument to `play`/`clipInfo`.

## Findings

### QCTL-001-R60-F01 — Minor
- **Location:** `src/experiment/questions.js` `onCompletion` (lines 354–364) and `closeAnswer` (lines 372–392).
- **Requirement:** DEVELOPMENT_PLAN.md: "90-second limit" and a sealed answer interval. The header says answers "never exceed story_budget_s". The record must show how the answer actually ended.
- **Evidence:** the cap is checked only on ticks, but a completion is applied immediately at its own `t`, with no check against `cap_at` or `answer_zero`.
  - Trace: answer opens at 12 (`cap_at` = 102), the last tick is at 101.99, then `end_answer` arrives at t = 102.5. Result: route `participant_button`, `ended_at` 102.5, `budget_used_s` 90. The answer ran past its cap and is recorded as a participant ending, while the budget charge is clipped to 90, so the record contradicts itself. In normal running the window is up to one quantum; it is longer when ticks stall.
  - A completion dated earlier than already-applied events is also accepted:
    - `completion_mark` at t = 14.5 after a prompt was committed at 15.001 gives `prompt = { committed_at: 15.001, stopped_at: 14.5, ended_at: 14.5 }`.
    - `end_answer` at t = 11 for an answer whose `answer_zero` is 12 gives `ended_at` 11.
  - Legacy `trial.js` logged a note when a mark came after the prompt was committed. That note is gone here.
- **Fix:**
  - In `onCompletion`, if `e.t >= a.cap_at`, close with `ANSWER_CAP` at `a.cap_at`, or close as the cap and log the late completion as an ignored observation.
  - Reject or clamp a completion time earlier than `answer_zero` or than the last applied event, and log it.
  - Restore a note when the completion comes after the prompt was committed.
- **Verification:**
  - A tap at `cap_at` + ε before the next tick records the route as `answer_cap`.
  - A completion dated before `answer_zero` or before `prompt.committed_at` is never recorded with `ended_at`/`stopped_at` earlier than those times.

### QCTL-001-R60-F02 — Minor
- **Location:** `src/experiment/questions.js` `closeAnswer` (lines 383–387) with `src/experiment/runner.js` `urgent` and the `stop_prompt` branch (lines 130–134).
- **Requirement:** the plan asks to record prompt audible onset/end and whether an encouragement was heard (the interruption rating is asked "only if an encouragement was heard"). The time basis must be honest.
- **Evidence:** `prompt_ended` is a timed event released only by a tick, and `urgent()` does not release due timed events. A tap shortly after the encouragement's audible end, but before the next tick, is therefore treated as stopping a prompt that has already finished.
  - Trace: prompt `audible_end_estimate` 10.83267, tap at 10.83317. Controller: `prompt.stopped_at` = `ended_at` = 10.83317. Runner: `play.stopped_at` = null, because `scheduled_end` < t.
  - The record therefore says the encouragement was cut off by End answer, with a late `ended_at`, while the play record says it was not stopped.
  - The same split occurs throughout the output-latency window (`scheduled_end` < t < audible end), where `stopClip` cannot affect samples already queued.
- **Fix:**
  - Have `urgent()` release the `timed` events whose `at` ≤ t into the batch, as `tick()` does, or let the controller compare against the prompt's estimated audible end.
  - Make the controller's `stopped_at` and the runner's `play.stopped_at` use one rule.
- **Verification:** a runner test where End answer arrives between the prompt's audible end estimate and the next tick records a completed prompt (`stopped_at` null) and emits no `stop_prompt`.

### QCTL-001-R60-F03 — Minor
- **Location:** `src/experiment/runner.js` `urgent` (line 89: `{ type, ...fields, t }`), `endAnswer` and `completion` (lines 99–101). Also `questions.js` `onCompletion` line 356 (`source: e.source ?? route`).
- **Requirement:** the plan requires the record to show the completion source, either `participant_button` or `researcher_mark`, so button use can be reported by condition.
- **Evidence:** caller-supplied `extra` is spread after `type`, so it can replace the event type. The `source` field is also taken from the caller rather than derived from the route.
  - `r.endAnswer(t, { type: 'completion_mark', … })` is recorded as route `researcher_mark`.
  - `r.completion(t, { type: 'stop', … })` ended the story ABORTED.
  - `completion_mark` with `source: 'participant_button'` gives `answer_closed` with route `researcher_mark` and source `participant_button`.
  - A page that forwards a relayed message object as `extra` would silently mislabel or abort the story. The new page is not written yet, so this is defensive.
- **Fix:**
  - Build the event as `{ ...fields, type, t }`, or whitelist the fields (`question_id`, `version`, `event_id`, `action_id`).
  - Derive `source` from the route, or reject a mismatch.
- **Verification:** tests showing that `extra.type` and `extra.source` cannot change the route or event type.

### QCTL-001-R60-F04 — Minor
- **Location:** `src/experiment/questions.js` lines 27–29 and 106/244 (`version` restarts at 1 in every controller).
- **Requirement:** the plan says to "Bind actions to question ID and lifecycle version" and to record "session, attempt, story, question, event ID". The header says a stale or duplicated completion "is ignored".
- **Evidence:**
  - Within one controller, the version is one-to-one with the question index, so it adds nothing beyond `question_id`.
  - Across attempts of the same story, for example a re-run after a fault, the new controller's Q1 is again `S01_Q1` v1. Trace: a mark carrying attempt 1's `{S01_Q1, v1}`, delivered to attempt 2's controller, closed attempt 2's Q1 (`researcher_mark`).
  - The legacy page filters by `attempt_id` before calling the runner (`ipad.js` around line 668), so this is safe only if the future page does the same. The controller does not state that dependency.
- **Fix:** include `trial_id`/`attempt_id` in the binding: accept the completion only if `e.trial_id` matches `cfg.trial_id` and `e.attempt_id` matches, or seed `version` from a globally unique attempt ID. Otherwise, document in the header that attempt filtering is the page's responsibility and test it in checkpoint C.
- **Verification:** a mark naming a different trial or attempt is ignored and logged.

### QCTL-001-R60-F05 — Minor (test adequacy)
- **Location:** `tests/test_questions.mjs`.
- **Requirement:** the DEVELOPMENT_PLAN.md "Required checks", and the packet's request to check that tests test what they claim.
- **Evidence:**
  - The test header claims coverage of "spoken completion then a late tap". The test that exists covers a researcher mark followed by a late participant tap. The controller has no spoken-completion input; the plan keeps spoken completion as a separate annotation. The claim overstates the coverage.
  - Paths that were not exercised (none failed when I traced them):
    - (a) the cap ending an answer while the encouragement plays, which emits `stop_prompt` from the cap path. Traced OK, untested at both controller and runner level;
    - (b) Stop or fault during the encouragement: `interrupted`, `prompt.stopped_at` set, `stop_output` only;
    - (c) completion and cap at the same t, where completion (priority 3) should beat cap (4);
    - (d) fault versus completion at the same t;
    - (e) all three questions each receiving exactly one encouragement in one story. The existing test stops after Q2;
    - (f) `question_ended` naming the wrong question index is ignored;
    - (g) at the runner level, Stop during BETWEEN and QUESTION, and the plays record (`question_id`/`stopped_at`) for a cap-stopped prompt.
  - The "one encouragement per question" test passes through `onSpeech`'s early return, so it never exercises the guard's `allowance_used` refusal. That is acceptable, but it should be noted.
- **Fix:** correct the header claim and add tests (a)–(f), plus (g) in the runner section.
- **Verification:** the new tests fail when the relevant line is removed, for example the `stop_prompt` branch in `closeAnswer` or the precedence entry for `end_answer`.

### QCTL-001-R60-F06 — Minor
- **Location:** `src/experiment/runner.js` `record()` `time_basis` (lines 174–182) and `schedule()` (line 154).
- **Requirement:** goal.md section 7 / R32-F12: say how each time was obtained.
- **Evidence:**
  - For the question study, `time_basis` still says `recall_zero: instruction scheduled end…` and `cap_at: recall_zero + cap_s`. Here `cap_at` is per question, `answer_zero + cap_s`, and no `recall_zero` exists.
  - Legacy records now also carry an `answer_zero` key that does not apply to them. This is the only output change on the legacy path.
  - Plays for `commit_prompt` record `question_id: null`, because the action has no `question_id`.
- **Fix:**
  - Choose the `time_basis` entries by controller, or move them into each controller's `record()`.
  - Add `question_id` to the `commit_prompt` action.
- **Verification:** record snapshot tests for both controllers.

No Blocker or Major defect was found. I traced the packet's four scope questions and found:
- no event sequence that completes the wrong question within an attempt (across attempts, see F04);
- no event sequence that gives two encouragements in one question or any in a reference story;
- no sequence that charges more than 180 s;
- no sequence that scores an unasked question;
- no tick-driven state without an exit.

## Open research decisions / evidence gaps
- **An encouragement cut by the cap.** A prompt committed shortly before `cap_at` plays briefly and is then stopped, followed by the between screen. Traced: committed at 101, stopped at 102. Should commitment be refused when less than the clip length (plus some margin) remains? How does a cut prompt count for the "encouragement heard" rating? Gate: protocol freeze, the ratings and scoring checkpoint.
- **Time-budget rule.** The answer period runs from the question's audible end, the encouragement is included, and the reserve is 30 s. The plan says this still needs explicit confirmation. Gate: protocol freeze.
- **A question stopped during playback** is recorded `not_reached` (with the reason "while the question played") although part of it was heard. Gate: the scoring/export definition.
- **An accidental End answer tap.** The plan calls for a researcher deviation record and a prespecified recovery rule; nothing in this checkpoint represents it. This is expected in the UI or researcher checkpoint, not a defect here.
- **Evidence gap.** No acoustic measurement exists, as expected for this checkpoint. All times come from fake clocks.

## Verdict
PASS_FOR_SCOPE. This covers `questions.js`, the runner changes and `test_questions.mjs` at the hashes above, for synthetic development, with Minor findings F01–F06 to fix or record. The tests that exist pass and test what they claim, except for the header overstatement in F05. The verdict does not cover:
- the iPad and researcher pages or the cross-attempt binding they must enforce (F04);
- real audio timing or output latency;
- materials, scoring, export or the server;
- the files modified concurrently outside the snapshot.

It is not participant-use approval.
