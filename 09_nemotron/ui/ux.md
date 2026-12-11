# Tanuki web UI/UX and interaction-recording specification

## Current study design — updated 2026-12-09

The current development direction is [DEVELOPMENT_PLAN.md](../DEVELOPMENT_PLAN.md): three questions per story; 1.0/1.5/2.0-second encouragement thresholds; one encouragement per question; a large participant **回答を終える / End answer** button, distinct from **実験をやめる / Stop study**; researcher-assisted spoken completion remains available. Use its clean layout, state restrictions, timing/recording rules and validation checklist for new work. The button addition must be reconciled with participant instructions before collection.

**Everything below this notice is the superseded December 5 proposal, retained for history, not the current implementation plan.** In particular, its camera/video options, broad inter-trial recording and whole-trial completion behavior must not be implemented for the December 8 study. That study is Japanese, task-audio only, camera off. Current runtime still needs migration; this notice is not an implementation claim.

*Amended 2026-12-09 (researcher; decisions.md D15): video is optional for each participant, by a separate consent. A session records video only when that consent is ticked and the camera set to Record; in study sessions also only after the amended protocol is approved (config/video_approval.json). Sessions without it stay camera-off as below: no camera request, preview or saved video.* Its camera/video section (§3) describes the restored saved-video mode; its preview-only mode is not used.

---

Date: 2026-12-05. Status: proposed design for researcher review and implementation planning. Requested: capture voice interactions, account for an open camera, and plan the complete web layout. This document does not enable devices, implement recording, collect data, or establish participant-use approval.

## 1. Product and scope

Participant: older adult using Safari on an iPad, with built-in loudspeaker/microphone and no required headphones. Researcher: separate device controlling the session over the local room network. Local server: authenticated HTTPS hosting, protected storage and verified uploads. Use existing experiment/ipad.html and experiment/researcher.html as the implementation starting point.

The current app has trial audio recording, trial controls, uploads, avatar rendering and voice preview. The continuous session interaction recorder, camera preview/recording, ratings/break workflow and full scoring/export workspace below are proposed additions, not completed features. Preserve existing trial timing and recording behavior until separately implemented and tested.

Sources: goal.md sections 3, 6, 8–10; STORY_COMPLETION_AND_EVALUATION_DRAFT.md; Master's Thesis S research distinction between captured information and final communicated information. Camera/video and extended recording beyond trials are changes to the data inventory and protocol scope. goal.md does not currently authorize a video study; this proposal does not silently amend it.

## 2. What “record all interactions” means

Proposed coverage: all task-related voice interaction inside explicitly started, consented recording periods, including practice, story playback, instructions, participant recall, encouragement, overlapping speech, researcher interventions and verbal ratings. Keep the raw microphone signal; distinguish these phases in an event timeline. Never cut off the only recording when the agent begins speaking or when the speech detector reports silence.

Recordings do not automatically distinguish speakers. Participant/researcher attribution is a later manual annotation unless a separate validated method is adopted. The microphone also hears loudspeaker leakage and room sound. A frozen clip plus its playback event identifies intended system speech, but does not replace evidence of audible timing.

Default exclusions: consent discussion, personal introductions, private conversation, rest breaks and post-session conversation. These are deliberately visible recording-off periods. Recording those periods would require an explicit, justified extension of the agreed scope; “all” is not hidden always-on capture. A request to pause/stop is acted on immediately, including during a rating.

| Period | Proposed audio | Proposed camera/video | Analysis |
|---|---|---|---|
| Permission/setup | Off except explicitly started short equipment check | Off; optional labelled local preview after permission | Equipment only; do not retain test capture by default |
| Practice | On after participant agreement | Video only if separately authorized and selected | Procedure check, no score |
| Main story and instruction | On | Same frozen video policy across conditions | Playback and timing markers; not recall scoring |
| Recall and encouragement | Continuous, including overlap | Same policy | Eligible recall scoring and prespecified annotations |
| Ratings/debrief questions | On within agreed task recording period; typed answers also saved | Same policy if this period is in video consent | Ratings and process notes, separate from recall |
| Break/private discussion | Off; close capture tracks | Off; close camera track | Log break boundaries only |
| End/withdrawal | Stop capture immediately; finalize recoverable data | Stop immediately | Apply recorded retention/withdrawal procedure; no automatic restart |

Trial-end and session-end must be distinct. Current trial finalization must not be weakened to keep recording: a future session recorder owns authorized inter-trial segments, while trials retain their exact start/end and terminal reasons. Prefer one microphone acquisition with explicit segment ownership, not competing independent microphone streams. No implementation architecture is claimed tested here.

Proposed explicit transitions (the same rules apply regardless of which device sends Stop):

| Event and phase | Trial handling | All session capture |
|---|---|---|
| Ordinary marked completion during recall | Finalize trial as completion candidate, retain exact scoring boundary | Close task segment; open a labelled ratings segment only if covered by the agreed recording period; otherwise close all tracks |
| Recall cap/timeout | Finalize TIMEOUT, preserve data | Close all microphone/camera tracks and video recording; any later rating capture requires explicit restart |
| Participant **or researcher** Stop during recall | Stop output; finalize ABORTED with reason | Immediately stop trial and session audio, video recorder and camera preview; close all capture tracks; no automatic restart |
| Participant **or researcher** Stop during ratings/inter-trial interaction | Preserve prior trial status; stop output and finalize current interaction segment | Immediately stop session audio, video recorder and camera preview; close all capture tracks; no automatic restart |
| Participant **or researcher** Stop outside recording | No new trial outcome unless a trial is active | Ensure every capture track is closed; cancel pending recording starts |

Both Stop controls remain available during every authorized recording period, not only recall. After a stop, explicit researcher-assisted restart and renewed participant willingness are required; an aborted trial is not resumed. Browser permission remaining granted never means capture should remain active.

## 3. Camera: distinguish preview from saved video

Provide three explicit modes: **Camera off**, **Camera preview only — not saved**, **Video recording — saved**. Camera access and video recording are separate actions, with separate visible state labels. The browser permission prompt alone is not research consent.

The user's request establishes camera planning intent but does not specify that every preview should be saved. Default is off. For a permitted camera workflow, researcher confirms video-specific consent and the approved recording periods before enabling saved video. If video is optional, declining it must not prevent the authorized audio-only study. If the approved protocol makes it required, explain eligibility and stop setup rather than changing modality silently.

Candidate purpose for review: manual coding of visible speaking/turn-taking behavior, not identity recognition, emotion inference or cognitive diagnosis. Define specific observable events and coding reliability before collecting video solely “in case it is useful.” Gaze toward the screen, for example, is not proof of attention or comprehension.

Frame only the agreed participant area, not bystanders or documents. Researcher checks framing during setup. Default participant self-view is hidden during trials to avoid changing behavior; the recording indicator remains visible. Preview-only mode stays on the iPad: it is neither transmitted nor stored, and has no researcher thumbnail. A researcher thumbnail is permitted only in authorized saved-video mode, with its local transmission included in the agreed data flow. Avoid audible monitoring feedback from the researcher device.

Video must not replace the existing microphone audio needed for timing/scoring. Record actual video format, resolution, frame rate, codec, dropped-frame indications and clock mapping. Do not promise sample-accurate audio/video alignment: measure drift on the actual iPad and store alignment uncertainty. Keep optional video processing subordinate to audio timing. A video fault must stop video visibly; whether it ends the trial or permits audio-only continuation is a frozen protocol choice, never a silent fallback.

## 4. Participant page

Design target: calm, predictable, large controls; no technical configuration during recall. Use a warm neutral background, dark text and one restrained accent. Color supplements words/icons; it is never the sole state cue. Proposed touch targets at least 48×48 CSS pixels, body text about 20–24 px, phase text 28–36 px; verify readability and contrast rather than asserting accessibility compliance from sizes alone.

Landscape concept, also reflowable to portrait:

```text
┌──────────────────────────────────────────────┐
│ Tanuki       ● 音声を録音中   カメラ：オフ     │
│                                              │
│                 [Tanuki avatar]              │
│                                              │
│             覚えていることをお話しください     │
│                                              │
│                              [ やめる ]       │
└──────────────────────────────────────────────┘
```

Keep the stop button fixed, always reachable while capture/output is active and effective without a confirmation dialog. It ends the active attempt; it is not a pause/resume control. Do not overlay recording labels on the face. Keep avatar, lighting, animation and nonexperimental prompts consistent across conditions.

Screen states:

| State | Main content | Controls and recording indication |
|---|---|---|
| Welcome/setup | Researcher-assisted explanation in selected language | Explicit “録音を開始する / Start recording” action; camera has its own action; devices initially off |
| Ready | 準備ができました | Exact current capture state, not merely “connected” |
| Story | お話を聞いてください | Avatar, recording status, Stop |
| Recall | 覚えていることをお話しください | Avatar, recording status, Stop; use approved wording |
| Rating | One question at a time, if participant entry is selected | Five fully labelled choices, no default, skip/decline; outside recall only |
| Break | 休憩中です。録音・録画は停止しています。 | Devices actually closed before this message appears; researcher resumes explicitly |
| Saving | 記録を保存しています。 | Capture state remains truthful; do not imply verified save prematurely |
| Finished | ありがとうございました | Recording/camera off; no memory score or diagnostic feedback |
| Fault | 接続または記録に問題が起きました。研究者にお知らせください。 | Stop output/capture as appropriate, retain recoverable data; no automatic replay |

Do not show transcript, story text, seven-unit key, live scores, condition/threshold, elapsed countdown or correctness cues during measured recall. Before collection, finalize all participant-facing Japanese and English separately. A safe design is researcher-administered ratings on the second device; if using participant entry instead, freeze that procedure across conditions.

## 5. Researcher workspace

Separate pages/tabs: **Setup → Session → Review → Score → Export**. Voice Preview/Materials are setup tools outside measured trials. Never put operator secrets or recording downloads in the participant page.

```text
┌ Session P01-S1     iPad connected     Audio ON     Video OFF ┐
│ Trial plan         │ Current trial / phase                  │
│ Practice           │ Story ID · condition · recording health│
│ 1 … 9              │ [Start trial] [Mark completion] [STOP]  │
│                    │                                        │
│                    │ Event timeline · upload status         │
│                    │ [Break after trial] [Record rating]     │
└─────────────────────────────────────────────────────────────┘
```

### Setup

- Research ID/session ID, selected language, approved material and allocation versions; no participant name/contact details.
- Record researcher confirmation that consent is documented separately, including permitted audio/video periods and consent version. Do not store signed consent scans in the app.
- Pin avatar, voice/speed, volume note, device configuration and recording mode for the session. Show audio-only versus video authorization clearly.
- Equipment check: storage capacity, server connection, audio permission, microphone input, output intelligibility, materials/hash verification, optional camera framing. Browser permission failure offers a clear retry outside trials, not repeated unsolicited prompts.
- QR/link opens participant capability only. Verify correct iPad/session before starting. Finish setup before the participant sees measured content.

### Session

- Display actual microphone capture, camera track, video recording, clock health and upload verification as separate states. A green connection badge cannot imply healthy recording.
- Start trial, mark spoken completion, immediate Stop, schedule break, and ratings. Disable unavailable actions with a short reason; acknowledge actions accepted by the iPad, not merely sent by the server.
- Use existing timing precedence for Stop, fault, completion and cap. Mid-trial requests for rest stop the attempt and preserve status; never pause and resume a supposedly uninterrupted trial.
- Operator notes are timestamped and outside the participant view. Researcher speech is annotated as intervention, not automatically credited as participant recall.
- A public-facing browser screenshot must not contain tokens, QR credentials, identifying notes or real participant data.

### Review and score

- Trial list shows completion candidate/aborted/fault/timeout and integrity status independently.
- Protected audio player, optional consented video, waveform/timeline, instruction/recall boundaries, cutoff and audible onset with uncertainty, researcher interventions and rating periods.
- Seven-unit grid: separate independent scorer entries, evidence times, corrections, final score and adjudication. Blind threshold labels in scoring view where feasible; audible prompts prevent full blinding.
- Session interaction audio may include several phases. Score only the approved recall interval; never count researcher-supplied facts, pre-instruction speech or post-completion remarks as ordinary recall.
- Video coding is a separate optional track with its own rubric and inter-rater agreement; not a new component of the 0–7 recall score.

### Export

- Researcher explicitly selects summary tables versus identifiable media. Separate permissions and destinations; no automatic bulk media download.
- Export shows included attempts, missing/corrupt segments, material/scoring versions, synchronization uncertainty and any exclusions.
- “Verified saved” means expected chunks/bytes and digests agree on the server; “uploaded” alone is insufficient. A protected download is not automatically anonymous merely because filenames use research IDs.

## 6. Data to obtain and retain

Collect only the prespecified evidence needed for the research questions. All entries below are design requirements, not collected results.

| Data | Needed purpose | Proposed handling |
|---|---|---|
| Continuous task-period microphone audio | Full interaction, recall, overlap and intervention evidence | Locally buffered, verified transfer to protected local server; explicit recording periods |
| Frozen stimuli and hashes | Identify exactly what the system played | Reference versioned assets; retain playback events |
| Optional video | Prespecified observable interaction coding | Separate consent, restricted access, measured timing alignment |
| Event log | Start/end, speech boundaries, cutoff, prompt, completion, stop, faults | Audio clock is authoritative for trial timing; record mappings for other clocks |
| Recording integrity | Gaps, overlaps, chunk sequence, lost segments, upload verification | Preserve faults; never fill missing audio silently |
| Ratings and researcher interventions | Burden, interruption and procedural deviations | Typed rating plus applicable audio; no-prompt interruption rating is N/A |
| Unit annotations | Primary and secondary information measures | Scorer-specific entries, evidence times and adjudication |
| Configuration | Reproducibility and interpretation | Device/browser version, requested/applied processing settings, volume, modality, versions |

Suggested protected data package (not inside Git):

```text
<approved-data-root>/<research-id>/<session-id>/
  session.json                 # modality, versions, consent confirmation
  interactions/audio/          # ordered segments, not one unbounded file
  interactions/video/          # only when authorized
  attempts/<attempt-id>/       # exact trial boundaries and retained data
  events.jsonl
  integrity.json
  clock-mapping.json
  ratings.csv
  annotations/                 # independent scorers and adjudication
  exports/                     # access-controlled derivatives
```

Reference original audio segments from trials instead of making unmanaged duplicate copies. If derived WAVs are made, record their source/sample ranges and digests. Include schema version, segment IDs, capture start/end, sequence and verification status. Video filenames/extensions must reflect actual encoding, not an assumed MP4 format.

Recording periods must survive network interruption as explicit incomplete segments, not be advertised as continuous. Keep local data until server verification; manage storage/backpressure before capture fails. After verification, remove temporary device copies according to the approved policy. Browser storage persistence and offline recovery remain actual-device test requirements, not guarantees.

Audio/video are identifiable even under pseudonymous IDs. Decide access roles, encryption/backups, retention duration, deletion/withdrawal cutoff and deletion of derivatives before collection. No invented retention period. Include all new media/transmission in the approved data inventory; no cloud upload, analytics trackers or face recognition introduced by this layout.

## 7. Failure and stop behavior

| Event | Required visible behavior |
|---|---|
| Participant or researcher Stop/withdrawal | Immediately stop playback and active recording; close tracks, mark reason, finalize recoverable segments; no “are you sure?” delay |
| Break between trials | Flush and close capture; show recording off only after closure; resume needs a labelled action |
| Microphone/clock failure | Stop trial output, fault the attempt, preserve recoverable data; no silent substitute device |
| Camera denied | Explain off state; proceed audio-only only if allowed by frozen protocol |
| Video failure | Show video fault; apply predetermined modality policy; never label missing video complete |
| Network/control loss | Follow existing trial fault behavior, preserve device buffer; do not continue unsupervised |
| Screen lock/background/reload | Flag interruption, end affected attempt; never silently resume the same exposure |
| Storage pressure | Block new capture/start; if capture fails during a trial, fault and recover; never discard unverified data silently |
| Pending upload at finish | Capture off, saving/pending clearly shown; do not advise closing the page until verified recovery guidance is available |

Do not equate Stop with instant deletion; explain the approved withdrawal/deletion procedure separately. Researcher controls cannot promise immediate remote stopping when the network is unavailable; participant-local Stop remains essential and control-loss detection must be tested.

## 8. Build order and acceptance evidence

1. Finalize screen layouts, recording periods and data inventory with the researcher. Camera recording purpose/consent, modality failure policy and retention are explicit decisions.
2. Implement truthful recording indicators and accessible Stop/break/rating flows; preserve current trial state machine. Test with synthetic data first.
3. Add extended interaction segments and storage verification. Confirm stop and break release devices, and new session data cannot mix with a previous participant.
4. Implement optional camera preview and then saved video as separate changes. Benchmark on the actual iPad with avatar, audio capture, speech detector and uploads active. Measure timing degradation, dropped frames, storage growth and audio/video drift. Select media settings from evidence; do not guess that maximum resolution is needed.
5. Add protected review/scoring/export views and access-control checks. Implement no-prompt/N/A, skipped ratings and unscorable data distinctly.
6. Run a complete synthetic ten-story session, including ratings/breaks, Stop, lock, disconnect, denied permission, storage pressure and interrupted upload. Verify excluded periods are not recorded, camera-off captures no video, preview-only stores/transmits none, and only authorized users can read media.
7. Confirm real spoken playback does not corrupt speech detection, simultaneous participant speech remains in raw audio, and optional video does not compromise deadline behavior. Recheck the frozen conditions on the final iPad.

No test above is claimed executed by writing this file. A full 75–90-minute visit is not automatically a 75–90-minute recording; use the explicitly authorized recording periods. Participant deployment follows applicable research approval and final materials, not a successful UI review alone.

