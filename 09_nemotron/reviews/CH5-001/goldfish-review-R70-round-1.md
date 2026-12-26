# Goldfish review — CH5-001 / focused / R70 / round 1

## Provenance and scope
- Fresh context: yes. Separate agent session without the development conversation. It did see the project's two one-line memory index entries (review cadence, iPad pings), the git status and the recent commit titles.
- Snapshot: packet `CH5-001`, base `e997c00` plus uncommitted changes. The packet gives no file hashes, so I hashed the 36 changed/untracked files (directories excluded) at the start and compared again after the main tests: unchanged. SHA-256 prefixes: `questions.js` a0c2ee7e370ab925, `runner.js` 27c4bb5b4d7c5899, `analyse_reference.py` 201c4381796e6e0d, `exposure.py` 651cd17717ad289a, `behavior.py` 2b9359f789106399, `scoring.py` 9b8c0d0a6ba49f04, `behavior.js` 0239435c23bfa576.
- Stage/lenses: focused; live timing and state races, offline parity, scoring and measurement correctness, data integrity and access, test and evidence quality. Question: is this change ready for further synthetic work, without wrong invitations or wrong exported measures?
- Inspected in full or for the changed parts: `questions.js`, `runner.js`, `pause.js`, `analyse_reference.py`, `exposure.py`, `behavior.py`, the changed scoring paths, `ratings.py`, `replay_api.py`, `score_api.py`, `session_store.save_versioned`, `export_results.py`, the server diff, `behavior.{html,js}`, `behavior_core.js`, the `score.js`/`score_core.js` diff, the two new tools, `make_question_parity.mjs`, `review.md`, D16, `EGM_WORKFLOW.md`, and parts of the related tests. Not read in full: `goal.md`, `DEVELOPMENT_PLAN.md`, the `researcher.*` changes, `check_question_flow.mjs`.
- Executed (Windows PC, synthetic only):
  - `test_behavior` 16, `test_exposure` 9, `test_analyse_reference` 10, `test_question_scoring` 22, `test_scoring` 48, `test_ratings` 12, `test_score_api` 17: all pass.
  - `node --test` on `test_questions.mjs` and `test_behavior_core.mjs`: 40 pass.
  - `check_playback_trigger.mjs` at −47, −30 and −18 dBFS: 0/4860 false invitations each, 0 controls missed.
  - Scratch parity fuzz: 600 stories, 1800 answers, both timer origins, 0/30/150 ms late delivery: 0 live/offline deadline mismatches.
  - Scratch reproductions `rep.py`, `rep2.py`, `live.mjs`, `fuzz.mjs`, `cmp.py` in `C:\Users\suraj\AppData\Local\Temp\claude\s\379164194816\scratchpad\r70`.
- NOT_RUN: full suites, browser tools (`check_question_flow.mjs`, `check_behavior_page.mjs`), server, iPad, Safari, microphone, room.

## My understanding
The microphone hears the Tanuki's question, so detected speech that began before the end of the question's words + 0.35 s must not arm the pause timer unless it continues past that point. The offline cuts must apply the same rule using the guard stored in the record; records without one keep the old behaviour. One module decides whether an encouragement's words sounded, and an adjudicated sheet may replace that decision. Scores that depend on an encouragement are blank when none sounded or the record cannot tell. The behaviour record calculates Chapter 5 measures from reviewed intervals; an unknown is blank with a reason, never 0.

## Findings

### CH5-001-R70-F01 — Major — a short answer at the boundary makes the whole story unscorable, with no way to resolve it
- `src/experiment/questions.js:473` (and `:316`), `scoring.py:705-711`. D16 states the cost as no invitation from that speech, "no speech detected", and "a unit credited there asks for review".
- Reproduced: Q1 record `no_speech: true` with a `not_armed` boundary run 9.0–10.3 (answer start 10.0); adjudicated unit evidence at 10.2 and a unit in Q2. Result: `scored=False`, all totals blank. An adjudicated behaviour sheet with `speech_reviewed`, the interval and `completion: answered` changes nothing. No field in either sheet clears the condition, so the only way to score the story is to omit real evidence. All three answers are lost, not one invitation.
- The same happens to an answer starting just after the question (10.05–10.34), which D16's cost paragraph does not mention, and to an answer still `undecided` when End answer arrives (run 9.2–10.45, End at 10.48 or 10.55): recorded `no_speech: true`.
- Fix: distinguish "no detected speech" from "boundary speech not armed / undecided", and let an adjudicated reviewed interval satisfy the check at `scoring.py:705`. Verify with the three cases above; a truly silent answer must still ask for review.

### CH5-001-R70-F02 — Major — resolving an uncertain encouragement gives a wrong `initial_units`
- `scoring.py:751`, `:754-760`, `:798`. Requirement: `question_secondary` counts units "before the story's first audible encouragement"; an unknown stays blank.
- Reproduced with units at 12, 45, 46, an uncertain Q1 encouragement (stopped at 30.0, the answer's end) and a Q2 one at 55.3. Unreviewed: `initial` blank, correct. Adjudicated `cut_short` with no onset (the sheet and page allow this): `initial = 3`, no problem noted. Adjudicated with onset 30.01: also `initial = 3`. The correct value is 1.
- Cause: an exposed status without an onset is not treated as unknown, and an onset outside the answer window is discarded before the story's first prompt is chosen. `uncertain` arises when the stop is at or before the first word and the output delay runs past it, so the true onset is normally at or after the live end: the correct review entry is the one that fails.
- Same cause: an audible Q1 encouragement after a spoken 「以上です」 (completion 20, sound 21.27) is flagged as a deviation, yet `initial` still counts Q2 units up to Q2's prompt (3 instead of 1).
- Fix: choose the story's first prompt from all audible onsets before windowing; treat exposed-without-onset as unknown, with a reason in `problems` and in `behavior.py`'s `unavailable`. Verify with these three cases.

### CH5-001-R70-F03 — Major — `behavior_summary.csv` numerators and denominators are wrong for resumption and overlap
- `behavior.py:539-540`, `:561`. `review.md` §2–3: post-prompt resumptions with answers having a usable onset; show excluded observations.
- Reproduced (a): `cut_short`, no onset, resumption `content`. `resumption_phase` is blank, but the summary gives `resumption_known=1, resumed_after_prompt=1`, because blank is `!= "before"`.
- Reproduced (b): `quality="unusable"`. Corrections and all means exclude the answer (`correction_known=0, wait_n=0`), while `overlap_known=1, overlaps=1, resumption_known=1, resumed_after_prompt=1`.
- Fix: require a known phase for the resumption denominator, count only `during`/`after`, and exclude unusable answers consistently. Verify by hand-calculated summary rows; the `test_behavior.py` cases I read do not cover these combinations.

### CH5-001-R70-F04 — Major — clearing 「以上です」 on the behaviour page is silently undone on save
- `experiment/behavior.js:158` (Clear), `behavior.py:133-134`.
- Mark the phrase's start and end, then press Clear beside "Spoken 「以上です」 starts". Only `completion_onset` becomes null; `closing` stays. The server then sets `completion_onset = closing[0]`. Reproduced with `check_answer`: null + `[60, 61]` is stored as 60.0. `elapsed_s`, `answer_end` and `after_completion_prompt` then use an ending the reviewer removed. `completion_onset=65` with `closing=[60, 61]` is also accepted.
- Fix: clearing or moving the onset must clear or move `closing`; the server should refuse a disagreement. Verify in a page/core test and in `check_sheet`.

### CH5-001-R70-F05 — Major — free-recall sessions do not score as before
- `scoring.py:566`, `exposure.py:43-52`. The packet requires free-recall sessions to score as before.
- Reproduced with the `test_scoring` free-recall fixture, prompt file start 130.0, units at 120 and 130.1. Without a span: initial 1, after 1. With `info.speech_span_s=[0.3, 5]`: initial 2, after 0, onset 130.3. The iPad copies the whole clip manifest entry into `info`, and the voice manifest committed in `37be4f1` (7 December) already had spans, before `questions.js` was added (9 December), so real free-recall records can carry them. `FIXED_RULES["initial_segment_end"]` still describes the old rule.
- Existing fixtures have no span, which is why the suite passes. I did not check whether such saved sessions exist.
- Fix: keep the file-start rule for records without `protocol`, or record a deliberate change in D16 and the rule text. Verify with a free-recall fixture that has a span and one with an early stop.

### CH5-001-R70-F06 — Minor — zeros can be exported where there is no recording
- `behavior.py:370` and the `speaking_s` branch of `_row`. With a file ending at 35 s, Q2 at 40–70, and a sheet saying `speech_reviewed`, `missing_audio`, `unusable`: `speaking_s=0, corrections=0, repetitions=0`, `unavailable` blank. It takes a contradictory entry, but the module promises "never 0", and the recorded spans are available to check. If `quality` is left blank the summary also counts it as a known zero.
- Fix: blank these with a reason when the answer is not covered by the recording or is marked missing/unusable.

### CH5-001-R70-F07 — Minor — places that still disagree about exposure or the ending
- `replay_api.py:66,102` and the matching `score_api.py` fields ignore the adjudicated sheet. Reproduced: export `cut_short`, replay `uncertain`. D16 says the sheet can replace the decision for replay too.
- `exposure.py:128`: a commitment with no play is `committed` (unknown) in scoring, but `played()` returns False, so ratings force "n/a".
- `export_results.py:156`: `prompt_occurred` is False when the status is `uncertain` or `committed`; it should be blank. `onset_method` says "estimate" for a reviewed onset.
- The spoken ending has two sources. With 54.5 only in the behaviour sheet and the sound at 55.3, `speech_behavior.csv` ends the answer at 54.5 and says `after_completion_prompt=True`, but `answers.csv` ends at 70, a unit at 60 is credited as after the prompt, and no `post_completion_prompt` deviation is added.
- Fix: pass reviewed answers to these readers, use one three-valued exposure result, and reconcile or flag differing endings.

### CH5-001-R70-F08 — Minor — a compound unit can be credited before it is complete
- `scoring.py:765`. Parts `[[45], [60]]`, evidence `[45]`, prompt 55.3: the unit counts as initial although its own statement list starts at 60. Evidence `[60]` gives "after". Neither the page nor the server flags the conflict.
- Fix: take the first time from the qualifying statements when parts are marked, or refuse evidence earlier than completion of the parts.

### CH5-001-R70-F09 — Minor — a run already accepted as the participant's can be relabelled `not_armed`
- `questions.js:304-321`. `onBoundaryCheck` accepts at guard + 0.25 s; if the offset then arrives late with an origin inside the guard, the outcome becomes `not_armed`, but `first_speech`, `no_speech=false` and state ANSWERING remain. In the fuzz this occurred in 9 answers with `run_end` and 150 ms late delivery, none at 0 or 30 ms, and in 141 with `last_strong`. No deadline differed from the offline cut.
- Effect: a silent answer can be recorded as containing speech. Fix: revert the acceptance, or keep the outcome and record the late offset.

### CH5-001-R70-F10 — Minor — a half-marked interval carries over to another reviewer's sheet
- `experiment/behavior.js:110`. `load()` replaces the form without clearing `pending` (only `open()` does, `:78`). With a saved S1 sheet, press "Speech starts", change the ID to S2: S2's form shows "Speech ends (from …)" and can store S1's start. Found by reading; not run in a browser.
- Fix: clear `pending` whenever a form is loaded, and treat it as unsaved work.

## Open research decisions / evidence gaps
- **Guard length and answer start** (gate: participant collection). The 0.35 s value rests on clean injected clips plus a bench figure. Room decay, volume and the final voice are untested.
- **Cost of the guard is unmeasured.** The control in `check_playback_trigger.mjs` starts 1 s after the question, so "control missed 0" says nothing about answers within the first 0.35 s. Add controls at the boundary and report how many are not armed.
- **iPad, Safari, room, real microphone, `--video`** (gate: collection): not run, as the packet says.
- **Browser evidence** for the page and full flow is the author's; I did not repeat it.
- **Packet:** no hash manifest, although `EGM_WORKFLOW.md` §6 asks for one with a dirty tree.
- 0.5 s pause-matching tolerance and the rules for fillers, breaths and noise remain with the researcher.

## Verdict
**NEEDS_FIXES** for this checkpoint: F01–F05 are Major. Within the synthetic checks I ran, the main live goal holds: playback alone did not invite, and the offline cut matched the live deadline in every fuzzed answer. The defects are in what happens to boundary answers afterwards, in exposure-dependent scores, in the summary counts and in one page action. Unrelated synthetic work can continue. This verdict does not cover iPad, Safari or room behaviour, the browser pages in use, or participant readiness.
