# Development plan — question-based experiment

Updated 2026-12-09. Planning only: these changes are not yet implemented or validated. No participant-use approval is asserted.

## Current requirements and authority

Use the research protocol and explanation/consent revised 2026-12-08 in C:/Users/suraj/Downloads/Ethics/Latest, plus the user's 2026-12-09 request for a participant End answer button and simpler elderly-adult UX. The button is a proposed procedural addition to the documents' spoken completion method; reconcile the instructions and research materials before collection. It does not establish automatic speech recognition of 「以上です」.

This plan supersedes conflicting older free-recall, 0.5-second, bilingual-study and camera proposals for this study. Existing runtime behavior and historical reviews remain historical evidence, not proof the new design is implemented.

Confirmed design:

*Amended 2026-12-09 (researcher; decisions.md D15): video is optional for each participant, by a separate consent. A session records video only when that consent is ticked and the camera set to Record; in study sessions also only after the amended protocol is approved (config/video_approval.json). Sessions without it stay camera-off as below: no camera request, preview or saved video.* The camera-off statements below apply to sessions without video consent.

- Japanese study; one practice and nine main stories, each with three fixed questions in a fixed order. Main stories remain seven scored units each across all answers, not seven per question.
- Three reference stories; six dialogue stories, two at each threshold: 1.0, 1.5 and 2.0 seconds. Allocate conditions before recruitment.
- A qualifying silence triggers encouragement, never automatic answer termination. At most one encouragement per question; reset its allowance at the next question. References receive none.
- Keep recording through encouragement and further answers. Camera off throughout this study: no permission request, preview or saved video.
- End answer finishes the current answer only. Stop study ends participation/capture immediately. Researcher completion remains an accessible fallback for spoken 「以上です」.
- Per-answer cap 90 seconds; per-story cap 180 seconds. Answer-period accounting (including thinking pauses and encouragement, excluding question/instruction playback) is the recommended interpretation discussed with the user, but exact timer origins and exhausted-budget handling need explicit confirmation before implementation/freeze.
- Instruction frequency and transition after a question timeout remain pending. Do not silently encode these as final protocol choices. Three questions each receiving a guaranteed 90 seconds would exceed the story cap.
- *Update 2026-12-09 (researcher; decisions.md D14):* timer accounting, instruction frequency and timeout progression are now decided: every question is asked with cap = min(90 s, story time left − 30 s × questions still to ask), counting pauses and the encouragement but not playback; the instruction plays in practice only; a timed-out answer moves on through the same between-question pause. The 30 s reserve and the 2 s pause are engineering defaults to confirm before the allocation is frozen. Multi-question secondary scores remain open (stored per question, story sums marked provisional).

## Participant End answer control

Primary button: **「回答を終える」** (End answer). Proposed helper: 「話し終わったら、このボタンを押してください。」 Confirm wording with Japanese-speaking reviewers and use the same standardized instructions for every condition.

Enable only after the current question/instruction playback has finished and the answer period is active. Also allow completion before any speech if the participant has nothing to add; record this without inventing a recall score or detector event. No completion during story/question playback. Keep the active button reachable while encouragement plays.

On tap:

1. Apply the action on the controlling iPad immediately using its audio clock. Record session, attempt, story, question, event ID, time and source `participant_button`.
2. Suppress any pending encouragement and stop encouragement already playing. Completion takes precedence over a simultaneous prompt deadline; Stop/fault take precedence over completion.
3. Seal the answer interval, show 「回答を受け付けました」 and disable repeated taps. Preserve continuous task audio and its question markers; do not stop the study or erase previously captured speech.
4. Enter an explicit between-question state. Show 「次の質問を聞いてください」 before the next fixed question starts. Do not replay the story. Transition pacing must be standardized and reviewed before release, not an improvised conversational reply.
5. After Q3, finalize the story and move to its ratings. If a limit or Stop prevents subsequent questions, mark them not reached with a reason, never completed or silently scored zero.

Recording-period proposal retains the December 7 operating choice of trial/practice audio and typed ratings: capture spans the story and all three question/answer intervals, then closes at Q3 completion or earlier terminal event. Ratings and the following inter-story interval are recording off; the researcher enters ratings on the second device. The next story starts a new explicitly indicated task recording period. Breaks are off. Finalize this scope against the current participant explanation before collection; do not extend capture into ratings simply because the page remains open.

Researcher mark completion uses source `researcher_mark`; retain spoken completion annotations separately. The earlier eligible completion boundary governs according to the finalized scoring policy, so a delayed researcher tap must not extend recall after a spoken ending. The participant need not both speak the completion phrase and tap. Explain and practice both permitted routes consistently; log the route so button use can be reported by condition. A motor action may influence measured durations; do not describe a button timestamp as speech offset.

Duplicate taps, delayed messages and stale completion for Q1 must never complete Q2. Bind actions to question ID and lifecycle version; accept each event once. An accidental tap must not silently resume the answer or replay exposure: researcher records a deviation and applies the prespecified recovery rule.

## Clean participant layout

```text
┌──────────────────────────────────────────┐
│ Tanuki                     ● 録音中      │
│                                          │
│              [Tanuki avatar]             │
│                                          │
│     覚えていることをお話しください         │
│                                          │
│           [ 回答を終える ]                │
│                                          │
│ [ 実験をやめる ]                         │
└──────────────────────────────────────────┘
```

- One prominent End answer action during recall; a visually distinct but clearly visible Stop study button, in a separate fixed location. Stop is never hidden in a menu or blocked by confirmation.
- Proposed body text 22–26 CSS px, phase text 28–36 px, button height at least 56 px. These are design targets to test on the actual iPad, not a claim of accessibility compliance.
- Plain Japanese, generous spacing, high-contrast text, words with icons rather than icons alone, no blinking or decorative moving backgrounds. Color must not be the only distinction between actions.
- No countdown, threshold/condition, score, live transcript, hints, question text or story text during measured answering. The spoken question remains the standardized stimulus. A repeat-question function is not added without a protocol decision because it changes exposure.
- Preserve zoom, logical focus, accessible button names and keyboard/switch operation; test on-device. Avoid automatic spoken UI announcements over participant recall or recorded stimuli.
- Keep recording status factual in every state. Break/finished screens show recording off only after tracks close. Camera controls are absent from this study's UI.
- Researcher manages setup, technical errors, ratings and breaks on the second device. Participants are not asked to operate technical settings.
- Practice explicitly teaches the difference: End answer moves on within the task; Stop study stops the activity. Record any difficulty operating either control; spoken completion with researcher assistance remains available without penalty.

## Researcher interface and data

Show current story and Q1/Q2/Q3, completion source, separate answer/story timers, remaining story budget and recording health. Participant screen never shows the countdown. Reject completion before an answer period and after its closure. Keep Stop available outside trials too.

Record question IDs, fixed asset versions/hashes, playback boundaries, answer boundaries, first speech, prompt eligibility/commit/audible onset with uncertainty, completion route, timeout reason, not-reached questions and operator interventions. Replay must reconstruct three question intervals without requiring video. Scoring deduplicates the seven units across all three answers; retain per-question evidence and corrections.

Define secondary measures per question and story before collection: pre-first-encouragement information, first post-audible-onset information, speech duration, overlap count and completion. Do not equate cutoff and audible onset or imply every later detail was caused by the prompt. How repeated prompts across questions aggregate remains a scoring decision to finalize.

Ratings after each story: burden, and interruption only if an encouragement was heard. Missing, declined and not applicable remain distinct. Independent double scoring is a predefined approximately 20% of main-story material, replacing the previous 48/108 proposal. Primary contrasts become 1.5−1.0 and 2.0−1.0, with participant as analysis unit.

Research audio stays on the university central server with lab NAS backup; temporary iPad copies persist only until verified recovery/transfer. Retention follows the later of study end +5 years or final publication +3 years, including backups. Consent/withdrawal documents remain separately stored for ten years after study end. Separate optional secondary-use permissions for analysis data and audio default to not permitted when unselected. Preserve existing historical data; do not automatically migrate/delete prior recordings under this design change.

## Implementation checkpoints

1. **Requirements/materials:** reconcile goal.md and study instructions with the latest sources; settle outstanding timers, timeout progression and scoring boundaries. Prepare three non-leading questions per story, update fixed instruction wording, render versioned audio/tracks and revalidate allocation. No extra pilot participants under the current protocol; synthetic checks and authorized practice remain available.
2. **Question controller:** add nested answer states, per-question encouragement allowance, answer/story caps and question-bound completion. Add participant-button capability narrowly; it cannot start arbitrary trials, alter allocation or access research data.
3. **Participant/researcher UI:** implement the above layout, button, acknowledgement, speech fallback and explicit transitions. Enforce camera-off and Japanese study profile on both client and server, not only by hiding controls.
4. **Scoring/replay/export:** add question-level intervals, final story aggregation, updated comparisons, approximately 20% double-scoring selection, consent fields, retention/backup and deletion tracking. Reject mixed protocol versions in pooled study analysis; keep legacy sessions readable.
5. **Validation:** synthetic state-machine, permissions, scoring and recovery tests; fresh checkpoint review; actual-iPad audio and usability checks. Obtain research-director readiness decision before collection. Historical tests do not certify this new flow.

Required checks include: three questions/no repeated story; completion before speech; prompt-deadline versus tap; tap during encouragement; double-tap; stale Q1 action during Q2; spoken completion then late tap; researcher fallback; accidental tap deviation; 90-second limit; exhausted 180-second budget; Stop at every phase; no prompt in references; three questions with at most one prompt each; microphone captures overlap; camera never opens; no duplicate information credit; replay/export identifies all question boundaries. Verify older-adult readability/reachability and the two-button distinction without representing unperformed participant testing as evidence.

## Next action

Review the proposed button wording and confirm timer accounting, instruction frequency, timeout advancement and the multi-question secondary-score definitions. Then implement the controller checkpoint. This document records the requested development direction; runtime changes remain pending. *Update 2026-12-09: checkpoints A–D are implemented (reviews QCTL-001, QUI-001, QSCORE-001; DEVELOPMENT_STATUS.md); the actual-iPad checks and the Japanese review of the questions and button wording remain.*
