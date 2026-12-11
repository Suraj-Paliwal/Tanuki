# MIC-001 — resolution of R66 (round 1)

R66 (fresh Goldfish, focused) returned **NEEDS_FIXES**: 1 Major, 6 Minor (`goldfish-review-R66-round-1.md`). The Major went to fix verification (R67); the Minors are fixed without re-review.

| Finding | Fix |
|---|---|
| F01 Major | Every ending of a check goes through one `resetMicCheck()`, called from Continue (`endMicCheck`), a Start, `closeAudio` (Stop, break, end) and the enable flow. It re-enables the button, restores its label and clears the verdict colour. A check with no audio arriving ends as `no_input` after 12 s, so it can never hang. `tools/check_question_flow.mjs` now interrupts a check with Continue, then (after a Stop and a re-enable) finds the button enabled with a fresh message and completes a second check. |
| F02 | The server clears `mic_check` when the microphone is turned on again (`audio_enabled`). It applies a check only if it is newer than that opening and newer than the stored one (`seq`). `no_input` gets its own note, and its badge shows no levels. Before a check of the current opening, the badge reads "not done since the microphone was turned on". Server test extended. |
| F03 | `body[data-stage="check"] #phase { visibility: hidden }`: no "please wait" over the instruction to speak. The browser check asserts it. |
| F04 | 'quiet' also needs a voice of at least −50 dBFS (`LIMITS.quiet_speech_dbfs`, under the Tanuki's loudspeaker echo), otherwise 'too_quiet'. The first iPad runs' levels (−56 over −66) and −72 over −85 are both 'too_quiet' (tests). The English text no longer says "usable". |
| F05 | The automatic listening level leaves out the Tanuki's clips inside the answer time (each play plus 0.3 s), in `score_api.listening_copy` and in the replay's `autoBoost`. Test `ListeningWindowTest`: a non-zero `start_frame`, a loud question outside the answer, a loud encouragement inside it, and a quiet voice; the voice sets the gain. |
| F06 | The listening copy lifts the voice by the full gain, and everything else (the story, the questions, the encouragement) only by the gain that keeps its own loud parts under −6 dBFS, with 50 ms fades. A soft limiter above −3 dBFS stays as a safety. The test asserts no samples at full scale and the voice at the target. The scoring page shows each part's own gain. |
| F07 | `tests/test_page_syntax.mjs` gains a negative control: a broken `.js` that plain `node --check` passes on this Node version is reported. `src/bench` and `tools/ipad_bench` (the capture worklet) are added. |

Tests: 489 Python pass; every `tests/*.mjs` passes.

## Round 2 (R67 fix verification)

R67 results:
- **R66-F01:** FIXED.
- **Verdict:** PASS_FOR_SCOPE, with 2 new Minor findings, fixed without re-review.

| Finding | Fix |
|---|---|
| R67-F01 | A retried, older `audio_enabled` clears the check only if it is newer than the stored check (`seq`), so it never wipes a check made after it (server test). |
| R67-F02 | A Tanuki clip with no recorded end lasts until the attempt's end when the listening level is measured (`score_api`), and in the replay's `autoBoost` until its own length or the end of the replay (test: an encouragement cut off by a Stop still does not set the level). |
