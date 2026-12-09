# Goldfish review — QUI-001 / critic / R61 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a newly started subagent and did not inherit the development conversation. I received only the GOLDFISH.md prompt and the dispatcher's packet path, stage, lenses, output path and permissions. I did not read any other reviewer's QUI-001 report; none existed in `reviews/QUI-001/` when I started. I read QCTL-001's `resolution.md` only as background on the controller, as the packet points to it.
- **Snapshot:** packet `reviews/QUI-001/packet.md`.
  - Base commit `18612eb` (HEAD). The reviewed code is committed in `f030586`, and `18612eb` adds the validation files.
  - The packet has no hash manifest. I recorded SHA-256 hashes of these 15 in-scope files at the start and checked them again at the end: `stimuli/source/texts.json`, `tools/voice_lab.py`, `tools/check_materials.py`, `tools/make_dev_stimuli.py`, `allocation.py`, `tools/allocation_report.py`, `config/allocation.json`, `tools/experiment_server.py`, `session_store.py`, `experiment/ipad.js`, `experiment/ipad.html`, `experiment/researcher.js`, `experiment/researcher.html`, `src/experiment/questions.js`, `src/experiment/runner.js`. **All 15 were unchanged.**
  - Example hashes: `ipad.js` 316d8ddb…, `experiment_server.py` 21a56eee…, `texts.json` aa3ab228….
  - **Concurrent changes outside the reviewed scope** appeared while I worked: `scoring.py`, `score_api.py`, `replay_api.py`, `tools/export_results.py`, `experiment/score*.{js,html}`, `experiment/replay.{js,html}`, `analyse_reference.py`, `tests/test_scoring.py`, `tests/test_score_core.mjs`, a new untracked `tests/test_question_scoring.py`, and voice-set track/manifest files. These are checkpoint D or voice work, and the packet excludes them. `ratings.py`, which F03 relies on, is unmodified against HEAD.
- **Stage/lenses:** critic.
  - Research invariants (question binding, camera off, recording scope, Stop).
  - Operator and iPad authority.
  - UI state truthfulness.
  - Materials (non-leading question wording).
  - Test adequacy.
  - Readiness question as I read it: do checkpoints B (materials) and C (server, iPad page, researcher page) implement DEVELOPMENT_PLAN.md and the recorded decisions correctly enough to continue synthetic development?
- **Files inspected:**
  - Planning documents: `DEVELOPMENT_PLAN.md`, `EGM_WORKFLOW.md`, `AGENTS.md`.
  - Protocol: `2_研究計画書.docx` (text extracted read-only: §6-1, §8, §11).
  - Materials and allocation: `stimuli/source/texts.json`, `tools/voice_lab.py`, `tools/check_materials.py`, `tools/make_dev_stimuli.py`, `allocation.py`, `tools/allocation_report.py`, `config/allocation.json`.
  - Server and store: `tools/experiment_server.py` (all of it), `session_store.py` (diff from `f030586^`).
  - Pages: `experiment/ipad.js`, `ipad.html`, `researcher.js`, `researcher.html`.
  - Controller and runner: `src/experiment/questions.js`, `runner.js`.
  - Also read: `ratings.py` (`encouragement_played`), `reviews/QCTL-001/resolution.md`, and the `DEVELOPMENT_STATUS.md` and `decisions.md` greps.
  - Validation: `validation/question_flow_synthetic.md` and `_raw.txt`.
  - Tests: the relevant parts of `tests/test_experiment_server.py`, `tests/test_check_materials.py`, `tests/test_voices.py` and the `tests/test_questions.mjs` test list.
  - I also compared against the earlier versions of `ipad.js`, `experiment_server.py` and `researcher.js` at `f030586^`.
- **Sources unavailable:** the headless browser driver `scratchpad\ws\q.mjs` and `q2.mjs` cited in the validation record. It is not in the repository (see F06).
- **Tools and tests actually executed** (from `09_nemotron`; Python 3.13.9, Node v24.14.0):
  - `python -m pytest -q -p no:cacheprovider tests/test_experiment_server.py tests/test_check_materials.py tests/test_voices.py tests/test_allocation.py`
    - Environment: `PYTHONDONTWRITEBYTECODE=1`, with TMP/TEMP pointed at my scratchpad.
    - Result: **73 passed** in 76 s. These tests start an in-process HTTP server on 127.0.0.1:0 with temporary directories, which the packet permits.
  - `node --test tests/test_questions.mjs tests/test_runner.mjs`: **60 passed** (34 + 26).
  - One read-only Python one-liner tallied the story × condition counts in `config/allocation.json`.
  - Nothing else was run. **NOT_RUN:** the full `tests/` suite (454 claimed), any browser or headless run, any server, any microphone. I did not open `C:\Users\suraj\tanuki-data`.

## My understanding

- **Story sequence.** Each story attempt runs on the iPad as a question-v1 controller:
  - the story plays once;
  - in the practice only, the fixed instruction plays;
  - three fixed questions follow, one at a time.
- **Answer periods.** Each answer opens at the question's estimated audible end. It closes by one of three routes:
  - the participant's 回答を終える (`participant_button`), applied immediately on the iPad clock;
  - the researcher's mark (`researcher_mark`). The server refuses it unless the iPad has reported an open answer, and binds it to that answer's question_id and version;
  - a cap of up to 90 s, further limited so the story's answers stay within 180 s.

  A fixed 2 s pause ("次の質問を聞いてください") follows each answer before the next question.
- **Encouragement.** Dialogue stories get at most one encouragement per question; reference stories get none.
- **Stop.** Stop (participant or researcher) ends the story at once. Questions not reached are recorded as such. Stop also works between stories, where it closes the iPad microphone.
- **Recording.** Audio is kept only from the story start to the end of the last answer, plus a 0.5 s tail. No camera code, video route or video store remains.
- **Setup and records.** Setup is Japanese-only and camera-off. The two secondary-use permissions default to "not permitted". The session records `protocol: question-v1` and the 研究計画書 8-3 retention text. A pre-change session is refused on the iPad.
- **Materials.** Each story has three non-leading draft questions (one template for all main stories), rendered as 30 extra clips for 42 in total. The thresholds are 1.0, 1.5 and 2.0 s.

## Findings

No Blocker or Major findings. The central invariants hold in the code I traced:

- **Question binding:** the controller checks the question_id, version and attempt_id; the server refuses a mark before or after an answer; the iPad passes the binding through.
- **Camera off:**
  - server: no video route, store writer or `video.js`;
  - setup: camera-off only, and video consent is refused;
  - page: an audio-only `getUserMedia` call.
- **Recording scope:** chunks are kept only while `attempt && !closing`.
- **Stop:** it has the highest priority in the controller, works between trials, and refuses a pending start.
- **iPad capability:** it gained no new route. Its new `answer_open` report only tells the researcher's mark which answer to name, and the iPad's own controller checks that binding again.

The findings below are edge cases, gaps in truthfulness and records, and test or documentation gaps.

### QUI-001-R61-F01 — Minor — A Stop during "Turn on microphone and sound" is not honoured by the enable flow still in progress

- **Location:** `experiment/ipad.js`
  - L738–785: the `enable` handler, especially L773–777, the avatar wait followed by `ready = true`.
  - L148: Stop is enabled as soon as `stream` exists.
  - L606–620 and L714–725: the Stop branches with no running trial, which call `stopCapture`/`closeAudio` (L525–540).
  - L367: `detector.reset()` in `startAttempt`.
- **Requirement:** DEVELOPMENT_PLAN.md "Stop study ends participation/capture immediately"; "Keep recording status factual in every state"; the packet's question "leave the server's `active` stuck?". This path is new in this checkpoint. At `f030586^`, Stop was disabled between trials (old L484), so it could not reach the enable flow.
- **Evidence and failure case.** Nothing cancels the enable handler when a Stop closes capture:
  1. The researcher taps Turn on on the iPad. `getUserMedia` resolves, `showMic()` runs, and 実験をやめる becomes enabled.
  2. The handler awaits `loadDetector`, `loadClips`, then `await avatarLoading`. The avatar wait can last up to 30 s when the boot load failed and is retried (L774), or while a slow first load finishes.
  3. During that wait the participant taps 実験をやめる, or the researcher presses Stop, which the server now relays with no trial. `stopCapture` → `closeAfterStop` → `closeAudio` stops the tracks and sets `ctx = stream = detector = null`. It then sends `capture_closed_after_stop` (seq k).
  4. The avatar wait ends. The handler continues to `ready = true`, sends `audio_enabled` (seq k+1, so the server does not treat it as stale) and shows "Ready…". The server sets `ipad_ready = true` and `mic_open = true`, so the researcher page shows "iPad ready" and "Microphone: open" while the microphone is closed.
  5. The researcher presses Start. The server accepts it (`ipad_ready`). On the iPad, `startAttempt` passes its `ready` check and throws at `detector.reset()` on null. The exception propagates out of `applyAction` into `pollLoop`'s `catch`, which only logs "poll failed". No `start_refused` is sent.
  6. **Result:** the server's `active` stays `{started: false}`. The researcher sees "Running p1" with Start, Break and End disabled.
  7. Recovery is only a researcher Stop. That Stop clears `active` through `stop_without_running_trial`. But `stopCapture` returns early because `stream` is null, so `mic_open` stays true on the researcher page.

  A related variant: a researcher Stop that arrives before `getUserMedia` resolves finds `stream === null` and does nothing on the iPad. The microphone then opens anyway. The researcher page shows this truthfully, but the Stop had no effect.
- **Proposed fix:**
  - Give the enable flow a generation token or a `cancelEnable` flag that every Stop and `closeAudio` sets. After each `await` in the handler, abort if it is set: close anything newly opened, report `enable_failed` (reason "stopped"), and never set `ready` or send `audio_enabled`.
  - A Stop that arrives while `enablingAudio` is true should cancel the enable even before `stream` exists.
  - Wrap `startAttempt`'s body in `try/catch` and report `start_refused` with the error, so no exception can leave the server's `active` stuck.
- **Verification:** headless fake-device runs (or a page-logic unit test):
  - delay the avatar load, start Enable, and trigger a Stop mid-way. Assert:
    - the page never reaches Ready;
    - there is no `audio_enabled` after `capture_closed_after_stop`;
    - the server shows `mic_open` false and `ipad_ready` false.
  - A forced `startAttempt` exception yields `start_refused`, and the server's `active` clears.
- **Scope blocked:** none. This is an edge case, recoverable by a researcher Stop.

### QUI-001-R61-F02 — Minor — Answer-state reports that the mark binding depends on are sent once, and an ignored mark is not shown to the researcher

- **Location:**
  - `experiment/ipad.js` L344 (`answer_open`) and L332 (`answer_closed`): both use the one-try `report()` (L154).
  - `ipad.js` L635: `completion_applied` with `accepted`.
  - `tools/experiment_server.py` L559–572 (answer and terminal handling) and L512 (matching of `completion_applied`).
  - `experiment/researcher.js` `act()`: shows "completion_mark sent".
- **Requirement:** DEVELOPMENT_PLAN.md "Researcher completion remains an accessible fallback"; "Show … completion source"; "Keep recording status factual".
- **Evidence and failure cases:**
  - The server enables and binds the researcher's mark only from `active.answer`, which it sets from the iPad's `answer_open` report. If that single POST fails, every mark during that answer is refused with 409 "no answer is open" while the participant is answering. The spoken-以上です fallback is then lost for that answer.
  - If `answer_closed` is lost, the binding stays stale, and the next mark is ignored on the iPad.
  - The iPad's `completion_applied {accepted:false}` is stored but never shown. The server adds no note, and the researcher page says "completion_mark sent (action N)". The researcher cannot tell an applied mark from an ignored one, except by noticing that the Q column or answer box does not change.
  - Making these reports reliable needs ordering protection. The server accepts any `answer_open` for the current attempt, so a retried Q1 `answer_open` arriving after Q2's would rebind the mark to Q1.
  - Similarly, `trial_terminal` writes `questions[trial_id]` without checking it against the active attempt (L569).
- **Proposed fix:**
  - Send `answer_open` and `answer_closed` with retries.
  - Have the server apply `answer_open` only when its `version` is newer than the last one applied for that attempt.
  - Have the server apply `answer_closed` only for the same question_id and version.
  - Add a researcher-visible note when `completion_applied.accepted` is false (for example, "mark not applied: answer already closed").
  - Bind the `trial_terminal` question summary to the active or recorded attempt.
- **Verification:** server tests for a retried or out-of-order `answer_open` (an older version does not rebind) and for an older `answer_closed` arriving after a newer open. Check the note for a rejected mark.
- **Scope blocked:** none.

### QUI-001-R61-F03 — Minor — The interruption rating counts an encouragement stopped before it became audible as "played"

- **Location:** `ratings.py` L59–73, `encouragement_played`. It compares an encouragement's `audible_start_estimate` only with the terminal time.
- **Requirement:** DEVELOPMENT_PLAN.md "Ratings after each story: burden, and interruption only if an encouragement was heard".
- **Evidence:**
  - In question-v1, an answer can now close mid-story while its encouragement is committed but not yet audible. End answer, the mark or the cap can each do this within the commit lead (10 ms) plus the output latency.
  - The controller and runner record `stopped_at` for that play (`runner.js` execute `stop_prompt`), and `stopClip` stops the source before it starts. But `ratings.py` ignores `stopped_at`.
  - This is plausible in practice: a participant who has finished reaches for 回答を終える during the same silence that triggers the encouragement.
  - The result: the researcher is required to ask the interruption question (`n/a` is not offered) about an encouragement nobody heard.
- **Proposed fix:** treat a play as not heard when `stopped_at` is not null and `stopped_at <= audible_start_estimate`.
- **Verification:** a unit test with a question-v1 record whose encouragement has `stopped_at` before `audible_start_estimate`. Expect `encouragement_played` False, and the form to offer only `n/a`.
- **Scope blocked:** none. This sits between the researcher-page scope and checkpoint D, and is listed here because the researcher page enforces it.

### QUI-001-R61-F04 — Minor — The practice questions differ from the main template, and P00 Q2 names the practice destination's category; the INSTRUCTION phase text is inaccurate

- **Location:**
  - `stimuli/source/texts.json`: P00 `questions`; `questions_design.templates.practice` ("お店では、どんなことがありましたか。", "そのあとは、どうしましたか。").
  - `experiment/ipad.js` L285: `INSTRUCTION: 'お話を聞いてください'`.
- **Requirement:**
  - 研究計画書 §6-1: questions contain no cue that directly reveals a scoring unit, and the practice prepares participants for the task.
  - DEVELOPMENT_PLAN.md "Practice explicitly teaches…".
  - The packet's question "Do any of them name or hint at a unit's answer?"
- **Evidence:**
  - **Main stories pass.** I checked all 27 main questions against all 63 units. Each wording is "{name}さんが出かけたときのことを教えてください。 / 着いてから、どんなことがありましたか。 / 帰りには、どんなことがありましたか。". None names a day, time, transport, destination, companion, activity, object or attribute. The names are correct for every story, and the cues (出かけた, 着いてから, 帰りには) only segment the story. The repository test checks the main stories only.
  - **The practice question does not pass.** P00's story is "…近くのパン屋へ歩いて行きました。店で丸いパンを二つ買いました…". Its Q2 "お店では" gives the destination category, which would be a unit answer in a main story, and repeats the story's own word 店. The practice is unscored, so no score is affected.
  - **Exposure effect.** The practice is where participants learn what the questions sound like. It uses a Q2 that names the place and a Q3 shaped differently from every main story. `questions_design.rule` claims non-leadingness only for main stories, and `to_review` does not mention the practice.
  - **Phase text.** During the practice instruction the participant reads "お話を聞いてください" (listen to the story), but the clip is the instruction, not the story.
- **Proposed fix:**
  - Add the practice wording to `questions_design.to_review`, or align it with the main pattern (for example, Q2 "着いてから、どんなことがありましたか。"). Reviewers decide the final wording.
  - Extend the answer-word test to P00 with its own story words.
  - Use a distinct phase text for INSTRUCTION (for example 「説明を聞いてください」), subject to the same Japanese review.
- **Verification:** reviewer sign-off recorded in texts.json; the test covers P00.
- **Scope blocked:** none. This is draft material and needs Japanese review regardless.

### QUI-001-R61-F05 — Minor — The decisions this checkpoint encodes are not recorded where a fresh implementer looks, and the governing documents still say "pending" or "runtime unchanged"

- **Location:**
  - `DEVELOPMENT_PLAN.md` L19 ("Instruction frequency and transition after a question timeout remain pending. Do not silently encode these as final protocol choices") and L90 ("runtime changes remain pending").
  - `DEVELOPMENT_STATUS.md` L181 ("documentation only; the runtime still uses the prior trial model").
  - `decisions.md`: no 2026-12-09 entry.
  - `tools/voice_lab.py` L14 docstring ("12 WAV files").
- **Requirement:**
  - AGENTS.md: "Update DEVELOPMENT_STATUS.md, relevant validation records and reviews/INDEX.md when a checkpoint changes".
  - DEVELOPMENT_PLAN.md: "Do not silently encode these as final protocol choices".
- **Evidence:**
  - The packet says four decisions are approved and recorded in the `questions.js` header: all three questions are always asked, the instruction plays in practice only, a timeout moves on automatically, and Claude drafts the questions. The header describes the behaviour, but does not record these as decisions with an owner and date.
  - The only attributed record is `texts.json.scripts_source`: "The instruction plays in the practice story only (researcher, 2026-12-09)".
  - The 30 s per-question reserve and the 2 s between-question pause are labelled "engineering default, to be confirmed" in code only.
  - §6-1's "回答前の教示は「…」とし" can plausibly be read as an instruction before each answer. Practice-only is therefore an interpretation of the protocol, and the ethics record needs its source.
  - A fresh implementer reading DEVELOPMENT_PLAN.md and STATUS would conclude that the runtime still has these questions open.
- **Proposed fix:**
  - Add a `decisions.md` entry (owner, date, source) for each 2026-12-09 decision and for each engineering default still awaiting confirmation.
  - Update DEVELOPMENT_PLAN.md "Confirmed design" and the STATUS current-priority paragraph.
  - Fix the `voice_lab.py` docstring.
- **Verification:** documentation consistency review.
- **Scope blocked:** none.

### QUI-001-R61-F06 — Minor — The iPad page's new control logic has no repeatable test, and the browser evidence cannot be re-run from the repository

- **Location:**
  - `experiment/ipad.js`: `showAnswerButton`, the `endAnswer` handler, the `tapped` and `lastTapClosed` acknowledgement, `applyAction` Stop with no running trial plus `pendingStart` refusal, the participant Stop between trials, the protocol refusal at boot, `startAttempt`'s question-clip refusal, and `reportAnswers`.
  - `validation/question_flow_synthetic.md` ("Driver: `scratchpad\ws\q.mjs` and `q2.mjs`").
- **Requirement:** EGM_WORKFLOW.md §3 and §6 (evidence with commands, reproducible by reviewers) and the "Required checks" in DEVELOPMENT_PLAN.md (double-tap, Stop at every phase, camera never opens, stale action).
- **Evidence:**
  - Controller and runner behaviour is well covered: 34 + 26 node tests, which I ran and saw pass. Server binding is covered by `test_the_completion_mark_is_bound_to_the_open_answer`, `test_stop_is_available_outside_a_trial` and `test_no_route_stores_video`.
  - The page wiring is exercised only by two headless runs whose driver scripts live in the author's scratchpad. They are not in the packet or the repository, so the validation record is not re-runnable.
  - The record also says End answer during the encouragement, and the 90 s and 180 s limits, were not run in a browser.
  - Missing server tests:
    - an older `answer_closed` after a newer `answer_open`;
    - a `question_keys` list of the wrong length;
    - a manifest whose question keys are not distinct. The controller constructor would throw in `startAttempt` with no report, which is F01's stuck path.
- **Proposed fix:**
  - Commit the headless driver (fake devices, muted, temporary data root) under `tools/` or `tests/`, with its command recorded in the validation note.
  - Or extract the page's gating and Stop decisions into a small importable module with node tests.
  - Add the server cases above.
- **Verification:** the driver or tests run from a clean checkout.
- **Scope blocked:** none for synthetic work. The actual-iPad checks remain separately required.

### QUI-001-R61-F07 — Minor — Voice sets without question clips are offered as usable on the researcher page

- **Location:** `tools/experiment_server.py` L1056–1093, `check_stimuli`. It checks the instruction, encouragement and story clips, but not `manifest.questions`. The refusal happens only later in `Relay.create` via `question_keys`.
- **Requirement:** UI state truthfulness; the packet's "refusal of a session without question clips".
- **Evidence:**
  - A pre-question voice set has no `questions`. 15 of the 18 committed set folders under `stimuli/voices/` (not counting `.previous` and `.rendering`) currently have 13 tracked files (manifest plus 12 tracks).
  - Such a set produces no problems in `check_stimuli`, so the researcher page lists it as a normal option (`o.disabled = v.problems.length > 0`).
  - The researcher fills the setup, presses Create and only then gets 409 "…no three question clips…".
  - The refusal is correct; the option list is misleading.
  - I did not rely on the voice sets' current state, which the packet says is changing.
- **Proposed fix:** in `check_stimuli`, when the manifest's protocol is question-v1 or the server's protocol requires it, report "no question clips for <story>" for each story missing three valid keys. The page then disables those sets.
- **Verification:** a server test in which a set lacking `questions` appears in `voice_sets` with a problem, and its option is disabled.
- **Scope blocked:** none.

## Open research decisions / evidence gaps

These are not code defects. Each is listed with the gate it affects.

- **Question wording (gate: material freeze and participant use).** All 30 questions are Claude drafts, and texts.json says so. I found the main-story wording non-leading under §6-1. The three `to_review` items are genuine open points: 着いてから presupposing a destination, how older adults read どんなことがありましたか, and 帰りには echoing the story. Japanese-speaking reviewers decide them, along with F04's practice wording.
- **Instruction frequency, timeout auto-advance, the 30 s reserve and the 2 s between pause (gate: protocol freeze).** The code applies the 2026-12-09 decision and engineering defaults. Each needs the attributed record described in F05, and reconciliation with §6-1's "回答前の教示".
- **Completion instructions versus the button (gate: before collection).**
  - The instruction and encouragement (verbatim from §6-1) tell participants to say 「以上です」, while the page offers 回答を終える with the helper line 「話し終わったら、このボタンを押してください」.
  - In main stories the instruction is not replayed, so participants learn about the button only in the practice.
  - DEVELOPMENT_PLAN.md already requires reconciling the participant instructions; this remains open.
- **Allocation (gate: allocation freeze, goal.md §14).**
  - `config/allocation.json` is a correctly labelled candidate (`candidate-dev-2`, 1.0/1.5/2.0 s, three references and two at each threshold per participant). Every story is a reference four times.
  - But story × threshold counts are very uneven: for example S01 is at 1.0 s once and at 2.0 s five times, and S07 is the reverse.
  - `allocation.check` warns about this, and a frozen table needs explicit acceptance. The research director's schedule is still pending.
- **Evidence not covered by this review:** real iPad audio, layout and reach; whether older adults can tell the two buttons apart; loudspeaker leakage from the short question clips; the final voice sets. All need the actual-iPad run.

## Verdict

**PASS_FOR_SCOPE**

- **Scope:** checkpoints B and C as listed in the packet: materials and render tooling, server setup, binding, Stop and the video removal, the iPad page and the researcher page, for synthetic development. This is the snapshot at `18612eb`, with the 15 file hashes above unchanged during the review.
- **Why:** I found no Blocker or Major. Question binding, camera-off (client and server), recording scope, Stop between trials, operator and iPad authority, and the refusal of a pre-change session are implemented and consistent with DEVELOPMENT_PLAN.md. The permitted tests pass (73 Python, 60 node).
- **Not covered by this verdict:**
  - the seven Minors (F01–F07);
  - checkpoint D (scoring, export, replay), including the concurrent changes noted above;
  - real-iPad behaviour, older-adult usability and the button wording;
  - material freeze, protocol decisions and allocation freeze, all research-owned gates;
  - the full `tests/` suite, which I did not run;
  - any participant-use approval.
