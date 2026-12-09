# Question-based study: synthetic sessions on the PC, 2026-12-09

**What ran.**
- The rewritten iPad page (`QuestionTrialController`, 回答を終える, no camera) ran in headless Microsoft Edge on this PC, with `--mute-audio` and Edge's fake media devices only. No real microphone or camera was used.
- The server ran over plain HTTP on 127.0.0.1, with development tone clips (`tools/make_dev_stimuli.py`, now with three question clips) and a throwaway data root in the session scratchpad.
- Researcher actions went through the operator API.
- Driver: first `scratchpad\ws\q.mjs` and `q2.mjs`; now in the repository as `tools/check_question_flow.mjs` (run 1: `node tools/check_question_flow.mjs`; run 2: `node tools/check_question_flow.mjs --speech <wav>`). Raw output: `question_flow_synthetic_raw.txt`.
- **Run 1** used Edge's default fake microphone. Its beeps were never detected as speech, so every answer is `no_speech`.
- **Run 2** fed the fake microphone a looped file: 2.2 s of a synthesized instruction clip (TTS, not a person), then 3 s of silence, repeated.

| Check (DEVELOPMENT_PLAN.md "Required checks") | Seen |
|---|---|
| Camera never opens | A setup with saved video was refused (400). There are no camera elements on the page. The only `getUserMedia` call was `{"audio": {…}}` (run 2). No video file was stored. |
| Japanese study profile | An English setup was refused (400). |
| Three questions, no repeated story | Practice: story → instruction → Q1 → Q2 → Q3. Main stories: story → Q1 → Q2 → Q3, with no instruction, as decided on 2026-12-09. |
| Completion before speech | The practice Q1 ended by the button with no speech: `no_speech=true`, and no detector event was invented. |
| Double tap | Two clicks gave one `answer_closed`. The button then read 「回答を受け付けました」 and was disabled. |
| Between questions | The phase read 「次の質問を聞いてください」, then the next question played after the fixed 2 s pause. |
| Researcher fallback | The practice Q2 ended by the researcher mark (`researcher_mark`). |
| Mark refused outside an answer | During the story: 409 "no answer is open". After Q2 had closed: 409. |
| Stop during an answer | d1, Stop pressed on the iPad during Q2: `ABORTED`. Q1 was answered, Q2 `interrupted` (stopped), and Q3 `not_reached`. The microphone closed. |
| Stop outside a story | The researcher's Stop with no story running closed the iPad microphone. |
| One encouragement per question | Run 2 (dialogue, 1.0 s): each of Q1, Q2 and Q3 committed exactly one encouragement after speech and a pause. Each play is recorded with its question_id. |
| End answer while the encouragement plays | Not hit in the browser: the development encouragement lasts 0.8 s. Covered by unit and runner tests (`tests/test_questions.mjs`). |
| 90 s answer limit, 180 s story budget | Not run in the browser (too long). Covered by unit tests. |
| Uploads | Every attempt was complete and continuous. There were no faults and no page exceptions. |

**Seen, and expected with a looped fake microphone.** In run 2, `early_speech` was flagged during question playback, and `speech_in_progress_at_answer_zero` at Q1 and Q3. The file plays regardless of the clips, so these flags are the design working, not a fault.

**Not shown here.**
- Real iPad audio, readability and reach.
- The difference between the two buttons for older adults.
- Loudspeaker leakage with the new short question clips.
- Real study voices: they were being re-rendered during this run.

These need the iPad run.

**Re-runs after the R61 fixes (`tools/check_question_flow.mjs`, the same day).**
- Three of six basic runs failed intermittently: a story ended between Q1 and Q2, an answer never opened, and a re-enable failed with "Failed to fetch". The voice render was running at the time.
- The server's listen backlog was then raised from Python's default of 5 to 64. After that, 4 of 4 basic runs passed. (The `--speech` run, before the change, passed: one encouragement per question.)
- This is consistent with refused connections under load, but does not prove it. Watch for lost-connection faults in the iPad run.
