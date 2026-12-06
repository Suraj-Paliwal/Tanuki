# Goldfish review — M5-002 / focused + critic / R47 / round 1

## Provenance and scope
- Fresh context: yes. A fresh subagent with no development-chat history. Inputs were `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet and the files it references. No other reviewer's verdict was read.
- Snapshot: all nine SHA-256 digests in `reviews/M5-002/packet.md` matched at the start and again before this report was written, so the snapshot is unchanged. The repository files are untracked, so no commit hash covers them.
- Stage and lenses: correctness of the offline reference cuts against the live controller (`trial.js` and `pause.js`), the units counted before each cut and how they are exported, the parity evidence and its freshness check, and whether the tests catch a revert.
- Files inspected:
  - `analyse_reference.py`;
  - `scoring.py` (`scored_interval`, `score_attempt`, `load_attempts`);
  - `tools/export_results.py`, `tools/check_reference_cuts.py` and `tools/make_reference_parity.mjs`;
  - `tests/test_analyse_reference.py`, `tests/test_reference_parity.mjs`, `tests/test_scoring.py` (reference test) and `tests/fixtures/reference_parity.json`;
  - `src/experiment/trial.js`, `src/experiment/pause.js`, `src/experiment/runner.js` and `src/experiment/capture.js` (`DetectorFeed`);
  - `experiment/ipad.js` (how `detector_events` and the receive times are produced);
  - `goal.md` §3 and §8, and `STORY_COMPLETION_AND_EVALUATION_DRAFT.md` (reference-cutoff accounting).
- Executed. All scratch work went to `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r47`. No process was left running, and nothing was written to the repository or the data root except this report.
  - `node tools/make_reference_parity.mjs --check`: "fixture up to date".
  - `node --test tests/test_reference_parity.mjs`: 1 of 1 passed.
  - `python -m pytest tests/test_analyse_reference.py tests/test_scoring.py`: 42 passed.
  - `python tools/check_reference_cuts.py --data-root C:\Users\suraj\tanuki-data` (read only): PASS, 3 of 3. All three cases are at 0.5 s.
  - A mutation run of `analyse_reference.py` in scratch (`mutate.py`): 14 mutants, of which 12 were caught. The two missed mutants are discussed under F03.
  - A ledger replay (`replay.mjs` and `compare.py`). Each real attempt's recorded `observed` ledger inputs (speech at their real receive times, real quantum ticks, terminal events) were fed through a fresh dialogue `TrialController` at 0.5, 1.0 and 2.0 s. Its committed deadline was compared with `analyse_reference.cut` up to the attempt's terminal time. Result: 30 of 30 (attempt, threshold) pairs matched across 10 attempts with a recall start, 6 of them reference attempts.
  - A synthetic export in scratch (`tail_demo.py` writing to `demo/export`), used for F01.
- NOT_RUN: the full 367 Python and 168 JavaScript suites; I ran only the files listed above. No iPad run, microphone or browser was used.

## My understanding
A reference trial plays no encouragement, so the recall runs uninterrupted. For each dialogue threshold (0.5, 1.0 and 2.0 s), the analysis finds where the iPad controller would have committed an encouragement on that recording:
- it uses the same detector events the iPad recorded live, and the controller's rules: arming, the offset origin, the lateness budget, cancellation by resumed speech, and the end of the recall;
- it reports either that deadline or an explicit no-cut with a reason, and never alters the audio.

For scored reference attempts, scoring then counts the credited units first evidenced before each cut. With no cut, it counts all of them. It writes `reference_cuts.csv`. This is a truncation analysis, not a simulation of what a prompt would do to the participant.

## Findings

### M5-002-R47-F01 — Minor — for unscored reference attempts, the cut can fall after the recall ended
- **Location:**
  - `scoring.py:503`, the fallback `end = ... scored_interval(trial, None)`;
  - `scoring.scored_interval` (lines 212–228), which adds a terminal end only for ABORTED, FAULT or TIMEOUT;
  - the comment at `scoring.py:501–502`, which says "so a cut is never placed after the recall ended".
- **Requirement:** the cut is where the iPad would have committed (`analyse_reference.py` docstring). The live controller never commits after its terminal: `guard()` returns `'terminal'`. `goal.md` §8 asks for all three cut positions to be reported.
- **Evidence:** the normal ending of a reference trial is `COMPLETION_CANDIDATE` at the researcher's completion mark. Until an attempt is adjudicated, and also when it is adjudicated as not scored (UNSCORABLE, ABORTED, FAULT, or COMPLETE without an onset, which needs review), `end` falls back to `cap_at`. The terminal time is ignored. `detector_events` also contains the tail recorded after the terminal (`ipad.js` keeps feeding the detector until `finalize`).
- **Reproduction:** `tail_demo.py` in scratch, run through `export_results.export`.
  - Setup: recall zero 100, completion mark and terminal `COMPLETION_CANDIDATE` at 110, speech 101–103 and 103.8–109.5.
  - The resulting `reference_cuts.csv` rows: 1.0 s gives cut 110.5 with reason `pause`; 2.0 s gives cut 111.5 with reason `pause`.
  - Both cuts are after the recall ended. The live controller would have committed nothing, and the correct reason is "recall ended before the pause qualified".
  - `units_before` is blank because the attempt is not scored, so the group statistics are not affected. However, the exported cut position and reason are wrong, and the code comment claims the opposite.
- **Fix:**
  - When the attempt is not scored, cap `end` at the earliest of `cap_at`, the terminal `t` for any terminal reason (including `COMPLETION_CANDIDATE`), and `completion_mark_at`.
  - Consider adding the `end` used and its reason to `reference_cuts.csv`, so each row states its own horizon.
- **Verification:** a test that exports an unadjudicated reference attempt like the one above. It expects no cut at 1.0 and 2.0 s, with the reason "recall ended before the pause qualified".

### M5-002-R47-F02 — Minor — the "received" time is the detector's confirmation, not the controller's receive time, and the deadline-tie window is not documented
- **Location:** `analyse_reference.py:43–45` (`_received`), lines 69 and 72, and the module docstring.
- **Requirement:** reproduce the live lateness and cancellation rules. In `trial.js:219–222`, the deadline becomes knowable at `max(confirmed_time, e.t)`, where `e.t` is when the controller received the event (R32-F04). The runner dates speech events at `decided_at` (`runner.speech(ev, info.decided_at)`). It applies them on the first quantum tick at or after that time, and a tick refuses commitment while an already-decided onset is pending (`onsetPending`).
- **Evidence:**
  - Offline, `_received` uses `confirmed_time`, which ignores the decision lag. The lag is recorded: each ledger `observed` entry carries the receive time `t`, and `integrity.detector.decision_lag_s` summarises it. On the real dev data the lag has a median of 0.6 ms and a maximum of 16.6 ms. The feed faults only beyond 250 ms.
  - The commit happens on a quantum tick (128 frames, about 2.7 ms), not at the deadline itself.
  - So within roughly the lag plus one quantum around the deadline, the two sides can disagree in either direction.
- **Failure scenario 1:** resumed speech is confirmed at deadline − 1 ms but decided at deadline + 2.3 ms (about the p95 lag). The tick whose quantum ends just after the deadline is processed before the inference resolves, so `onsetPending` is false and the live controller commits at that deadline. Offline treats the onset as received before the deadline, cancels, and moves the cut to a later pause or reports none.
- **Failure scenario 2:** this one applies with `origin: last_strong`. Say the strong origin is 0.3 s before the run end because of band frames, the threshold is 0.5 s, and the offset is confirmed at run end + 0.16 s. With 0.1 s of decision lag, the live lateness is 0.06 s, over the 0.05 s budget, so the live controller marks `deadline_already_past`. Offline sees a lateness of 0 and places a cut. With `run_end`, the lateness rule cannot fire at 0.5 s or above below the 250 ms backlog fault.
- **Documentation:** the generator's comment states the tie exclusion ("within 20 ms ... tick granularity decides"). It is not in `analyse_reference.py`, `RULES_VERSION`, `README` or the CSV documentation. On the packet's question: excluding ties from the fixture is acceptable, because the outcome there depends on runner and scheduling timing rather than on the rule. However, it should be stated as a known limit of the offline cut.
- **Fix:**
  - Where the record has them, use the ledger's `observed` receive times for speech events: match by kind, `event_time` and `frame_index`, and fall back to `confirmed_time`. Apply `max(confirmed_time, received)` as `trial.js` does.
  - Document the residual window of one quantum, from tick timing and `onsetPending`, in the docstring and in `RULES_VERSION`.
- **Verification:**
  - A unit test with an onset confirmed 1 ms before the deadline but received 3 ms after it: the cut stays at the deadline.
  - A `last_strong` lateness case driven by the receive time.
  - The ledger replay below still passing.

### M5-002-R47-F03 — Minor — the parity fixture misses the most common arming path and never binds the end
- **Location:** `tools/make_reference_parity.mjs` (`lcg`, `stream`, `live`) and `tests/fixtures/reference_parity.json`.
- **Requirement:** the fixture is the evidence that the offline rules match the controller (packet item 3: is the stream generator realistic, and are there controller paths it never reaches).
- **Evidence:**
  - The LCG's first output is almost linear in a small seed. As a result, `t = ZERO - 3 + r() * 4` lands at 97.95–98.06 for all 60 seeds used (1–73). Every stream therefore starts about 2 s before recall zero.
  - Of the 60 streams, 42 are speaking at zero, 18 have early speech that ended before zero, and 4 have an onset that straddles zero. None has no speech before recall zero, which is the ordinary case.
  - 177 of 180 cases commit. "No commit" occurs only 3 times.
  - The streams end by about 147 s, well before `cap_at` 160, so the end never binds: "recall ended before the pause qualified" never occurs in the fixture, and there are no stop, fault or completion events.
  - `last_strong` is never used.
  - The generator drives `TrialController` directly with `t = confirmed_time` and 5 ms ticks. There is no `TrialRunner`, no decision lag and no `onsetPending` (see F02).
- **Mutation evidence:**
  - With `armed = True` at recall zero, the parity fixture still passes. Only the unit test `test_speech_before_recall_zero_does_not_arm_but_speech_in_progress_does` catches it.
  - Mutations of the end boundary (`deadline >= end` changed to `>`) and of the sort key (`event_time` instead of the received time) are caught by nothing. The second is harmless while the detector reports in order.
  - Every other rule mutation is caught by both the parity test and the unit tests: receive time = event time, no lateness rule, never arming on speech in progress, the D4 revert, cancellation on `event_time`, no cancellation, ignoring `last_strong`, and ignoring the end.
- **Fix:**
  - Discard the first few LCG outputs, or hash the seed, so starts actually span 97–101.
  - Add streams with no speech before zero.
  - Give some streams a stop, fault or completion before their last pause.
  - Add `last_strong` cases with `strong_event_time`.
  - Optionally drive the controller through `TrialRunner` with a nonzero decision lag.
- **Verification:**
  - Classify the fixture's streams (as above) and assert that every class is present, along with some "recall ended" and some no-commit cases.
  - The `armed = True` mutant must then fail the parity test.

### M5-002-R47-F04 — Minor — `check_reference_cuts.py` checks only one side and few cases; the record supports a full replay
- **Location:** `tools/check_reference_cuts.py`. Also `DEVELOPMENT_STATUS.md` ("3 of 3 committed encouragements are reproduced").
- **Requirement:** real-data evidence that the offline rules match the live controller (packet item 3).
- **Evidence:**
  - The tool tests only dialogue attempts in which a prompt was committed, and only that one deadline. On the data root that is 3 cases, all at 0.5 s.
  - It cannot detect an offline false positive: a dialogue attempt where the iPad never committed before its terminal, but offline would place a cut.
  - It cannot test cancelled candidates either: `speech_resumed` and `deadline_already_past` are recorded in `candidates`.
  - It does not exercise 1.0 s, 2.0 s or reference recordings.
  - The trial record already holds every input needed for a much stronger check. The ledger's `observed` entries hold the speech events with their receive times, every quantum tick and the terminal events.
- **Replay result:** replaying them through a dialogue `TrialController` at each threshold (`replay.mjs` in scratch) gave 30 of 30 matches with the offline cuts, up to each attempt's terminal. This covers the reference attempts, all three thresholds and both no-cut reasons that occur in the data ("no speech after recall start", and "recall ended before the pause qualified" for DEV-01 practice at 2.0 s).
- **Fix:**
  - Add the ledger replay to `check_reference_cuts.py` for every attempt with a recall start, at every threshold.
  - Keep the committed-deadline check as a second, independent check.
  - Report how many cases there are per threshold.
- **Verification:** the tool reports per-threshold counts, and fails on an injected mismatch, for example a fixture copy whose ledger drops one onset.

### M5-002-R47-F05 — Minor — `units_before` is not the reference-cutoff accounting in the evaluation draft, and its label does not say so
- **Location:** `analyse_reference.units_before_cuts`, and the `reference_cuts.csv` documentation in `tools/export_results.py`.
- **Requirement:** `STORY_COMPLETION_AND_EVALUATION_DRAFT.md` (reviewed under STORY-DRAFT-001; a proposal pending researcher acceptance) defines, for each reference cutoff:
  - C = the units credited when scoring only the prefix, including corrections available by the cutoff;
  - |F − C|, |C − F| and |F| − |C|, reported separately.
- **Evidence:** the implementation counts finally credited units whose first evidence is before the cut, that is, F intersected with first evidence before the cut.
  - It cannot represent "initially credited, finally lost" (correct → incorrect gives loss 1 in the draft; this implementation gives nothing).
  - It disagrees with the draft's own worked case. For correct → incorrect → correct with the cutoff after the middle, incorrect answer, the draft gives C = 0 (gain 1). Here the unit counts as before the cut (gain 0), because its first evidence is the earlier correct answer.
  - The sheet format (one `credited` flag and evidence times) cannot carry prefix credit, so this is a scope and labelling issue rather than a coding slip.
- **Fix:**
  - Label the column precisely, for example "finally credited units first evidenced before the cut; not the prefix score".
  - Record in `FIXED_RULES` or the export note that the draft's prefix-set accounting is not implemented and is gated on the research decision.
- **Verification:** the documentation states this, and the export's `fixed_rules` names the definition.

## Open research decisions / evidence gaps
- **Reference-cutoff accounting:** whether to adopt the draft's prefix-set accounting (C, gain, loss and net per threshold) needs researcher acceptance. If adopted, it needs a sheet format with prefix credit (F05). This gates the reference analysis release, not synthetic development.
- **Boundary asymmetry:** the reference cut is the deadline (the initial cutoff), while the dialogue `initial_units` ends at the prompt's audible-start estimate. `goal.md` §8 asks for the two boundaries to be kept separate, and the initial-segment boundary is research-owned. Comparing reference `units_before` with dialogue `initial_units` mixes two different boundaries, which differ by the commit delay, the commit lead and the output latency.
- **Recall end:** when a scored attempt is COMPLETE, its end is the annotated completion onset, which is earlier than the researcher's mark where the live controller would stop. This is documented, and it is reasonable because units after the onset are not counted. It is still a deliberate departure from "where the iPad would have committed" between the onset and the mark.
- **Real-data coverage:** the only real-data evidence is a few dev sessions, with `run_end` origin only and small decision lags. There is no `last_strong` evidence and no slow-device lag evidence.

## Verdict
**PASS_FOR_SCOPE**

`analyse_reference.cut` reproduces the controller's rules: arming (including speech in progress at recall zero and early speech), the D4 offset origin (including `last_strong`), the lateness budget measured from confirmation, cancellation by resumed speech, the end of the recall, and ordering. This holds on the synthetic fixture (180 cases) and on a full ledger replay of the real dev records (30 of 30). The only residual differences are within roughly one detector-decision lag plus one audio quantum of a deadline (F02).

The two-sided freshness check is sound: the JavaScript test regenerates the fixture from the live controller, and the Python test requires the offline cuts to match it. The tests catch reverts of every substantive rule except arming at recall zero, which only a unit test catches (F03).

All five findings are Minor:
- F01 wrongly places cuts after the recall ended for unscored attempts. It does not affect the group statistics.
- F02 to F05 cover fidelity and documentation limits and gaps in the evidence.

This verdict covers only the snapshot above. It does not cover the full test suites (NOT_RUN), iPad behaviour, the research acceptance of the reference-cutoff accounting, or later edits.
