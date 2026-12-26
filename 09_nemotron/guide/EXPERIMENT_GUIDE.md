# Running the Tanuki experiment

For the researcher. Annotators get [ANNOTATOR_GUIDE.md](ANNOTATOR_GUIDE.md) only: this file describes the conditions.
Written 2026-12-26 for protocol `question-v1`. The research plan and the consent form decide if this guide disagrees with them.

## 1. The experiment in one page

One visit, 75–90 minutes with breaks. One practice story, then nine main stories. For each story:

1. The Tanuki tells a short story once.
2. It asks three fixed questions, one at a time.
3. The participant says what they remember and finishes with 「以上です」.
4. You ask one or two ratings (1–5).

| Trial type | Stories | What the Tanuki does during an answer |
|---|---|---|
| Reference | 3 | Nothing |
| Dialogue, 1.0 s | 2 | At the first silence of 1.0 s after speech, gives one fixed encouragement |
| Dialogue, 1.5 s | 2 | The same, after 1.5 s |
| Dialogue, 2.0 s | 2 | The same, after 2.0 s |

At most one encouragement per question. An answer lasts at most 90 s and a story's answers at most 3 minutes together. After an answer closes, there is about 2 s before the next question.

The practice story also plays the instruction. It is never scored.

## 2. Every button

### Researcher page: Setup

| Control | What it does |
|---|---|
| Participant research ID | A code such as `P01`. Never a name. With the allocation table, it must be listed there |
| Session ID | Names the folder the data goes into. Use a new one each time |
| Voice | The Tanuki's voice for the whole session. "Server default clips" works only if `stimuli/study` exists |
| Tanuki model | Which Tanuki is shown. Keep it the same for everyone |
| Consent boxes | Record what the signed form says. Tick only what was agreed |
| Camera | Off, or record the face. **Keep it Off**: the present consent form says 「動画は撮りません」 |
| From the allocation table | Uses the ten stories planned for that ID. Use this for a full rehearsal and for the study |
| Development plan | Uses the list you paste. For short tests only; never study data |
| Create session | Makes the session and shows the iPad link and QR code. Nothing is recorded yet |

### Researcher page: during the session

| Button | What it does | When to press it |
|---|---|---|
| Start (in each row) | Plays that story and its questions, and starts recording | When the participant is ready |
| Completion mark 「以上です」 | Ends the **current answer only** and moves on | As soon as the participant says 「以上です」 and has not pressed the iPad button. **The app does not recognise the phrase itself** |
| Stop | Ends the whole story at once and closes the microphone. That story cannot be resumed | Rest during a story, distress, withdrawal or a fault. Choose the reason **first** |
| Start break / End break | Closes the microphone and shows a rest screen; ends the rest | Between stories only. Afterwards, tap **Turn on microphone and sound** on the iPad again |
| End session | Closes the microphone and finishes the visit. Nothing more can run | After the last rating, once every row says `saved` |
| Ratings | Stores the answers: 1–5, skipped, or n/a | After each story |
| Add note | Stores a time-stamped note, not seen by the participant | Anything unusual |
| Export results tables | Writes the CSV tables into the data folder's `exports`. No audio is copied | After scoring |

The **Recording** column says `uploading…`, then `saved`. `saved · gaps` means part of the audio is missing. `not saved yet: keep the iPad page open` means the iPad is still trying: do not close or reload it.

### iPad

| Button | What it does |
|---|---|
| Turn on microphone and sound | **Turns the microphone on.** The researcher taps it once at the start and after each break or Stop |
| カメラをオンにする | Appears only if the session records video |
| マイクのチェック | Measures 2 s of quiet and then 5 s of voice. Saves only the levels |
| Continue | Leaves the check. It works even after a poor result, so read the result first |
| 回答を終える | The participant ends the current answer |
| 実験をやめる | The participant stops the story at once; the microphone closes |

### Pages used afterwards

| Page | Use |
|---|---|
| Review · Score | Which of the seven story details were recalled |
| Behaviour | When the participant spoke, paused, overlapped or corrected themselves |
| Replay | Watch a rebuilt version of one story to understand what happened. It writes nothing |

## 3. Full dry run, with a colleague as the participant

Record a colleague only if they agree. Use the test folder, never `tanuki-data`.

**The day before**
- [ ] Start the server: `python tools/experiment_server.py --data-root C:\Users\suraj\tanuki-dev-data`
- [ ] The researcher page opens on the PC and lists the voices.
- [ ] The iPad is charged and on the same network. Auto-Lock is Never, Silent mode is off, notifications are off.
- [ ] Enough free disk space. A story takes roughly 30 MB without video.

**Set up (10 min)**
1. ID `P01`, a new session ID such as `DRY-P01-1`, your voice, camera **Off**, **From the allocation table**. Press **Create session**.
2. Check the badge **Candidate allocation: not study data** and ten rows: the practice and nine stories.
3. Close old Tanuki tabs on the iPad, scan the QR code and open it in Safari.

**Welcome (10 min)**
4. Explain and take consent as in the approved form. In a dry run, say the words but sign nothing.
5. Show the demo video if its use is approved (section 7). Ask whether anything is unclear.
6. Tap **Turn on microphone and sound**. Seat the participant about 40–50 cm away.
7. Run **マイクのチェック**. **Continue only at 「よく聞こえています」.** Otherwise move closer and repeat.

**Practice (5 min)**
8. Press **Start** on the practice row. Check that the volume is comfortable and that they finish with 「以上です」. Answer questions now, not during the main stories.

**Nine stories (about 45 min)**
9. Press **Start**. Stay silent. Do not nod, prompt or confirm an answer.
10. At each 「以上です」, press **Completion mark** promptly unless they pressed the button.
11. After the story, ask the rating questions. Ask about interruption only if an encouragement played.
12. Wait for `saved`, then go on. Offer a break after about every three stories.

**Finish (5 min)**
13. Check that all rows say `saved`. Press **End session** and see ありがとうございました on the iPad.
14. Only then stop the server (Ctrl+C). **A stopped server forgets its open sessions**: unsaved audio on the iPad could then no longer be sent.

**Also rehearse once, in separate throwaway sessions:** 実験をやめる in the middle of a story; a break; an answer of silence; Wi-Fi off for 30 s.

**The dry run passes if**
- the Tanuki never gives an encouragement before the participant has spoken, and never in a reference story;
- no spoken answer is listed as "no speech";
- all recordings say `saved` without gaps, and the voices are clear on Replay;
- the visit fits into 90 minutes.

## 4. What happens by itself

While a story runs, the iPad:
1. plays the story and question, and records without a break, including while the Tanuki talks;
2. detects speech; the Tanuki's own question is ignored;
3. after the participant has spoken, measures each silence;
4. gives the encouragement when the silence reaches the assigned wait, unless speech resumes or the answer ends first;
5. moves on after the button, the completion mark or the time limit;
6. sends the audio in 2-second pieces to this PC. Nothing goes to the internet.

## 5. After the visit

1. **Same day.** Listen to a few seconds of each story on Replay. Write down faults. Back up the data folder to the lab NAS.
2. **Draft transcripts**, on this PC only: `python transcribe.py --data-root <folder>`
3. **Choose the double-scored stories before any scoring:** `python tools/select_double_scoring.py --data-root <folder>` picks two of nine per participant.
4. **Annotators** score independently (see their guide).
5. **Adjudicate.** The two compare, agree, and one saves the final sheet with **Adjudicate** ticked, on both the Score and Behaviour pages. Every story needs this: only adjudicated sheets count.
6. **Export results tables**, then `python tools/check_reference_cuts.py --data-root <folder>`.
7. **Analyse** the exported tables as the research plan says.

## 6. Who decides what

| Question | iPad, during | PC, afterwards | Annotator | You / supervisor |
|---|---|---|---|---|
| When to encourage | ✔ from the assigned wait | | | set the waits |
| When an answer ends | button, mark or time limit | | marks where 「以上です」 was really said | |
| What was said | | draft transcript only, can be wrong | ✔ listens | |
| Whether each of the 7 details is correct | | **never** | ✔ | set the rules |
| When the participant spoke | first detection | copies it as a starting point | ✔ corrects it | |
| Overlap, correction, return to the story | | | ✔ marks it | |
| Was the encouragement audible | estimate | shows the estimate | ✔ confirms | |
| Score 0–7, pause lengths, speaking time, counts | | ✔ calculated from the adjudicated marks | | |
| "What would be lost at 1.0 / 1.5 / 2.0 s" in reference stories | | ✔ calculated | | |
| Final decision when two annotators differ | | | ✔ adjudicator | |
| Leaving a story out, missing data | | lists reasons, never fills in 0 | proposes | ✔ rules fixed in advance |

You run the sessions and are also a scorer, so you may remember a condition. The pages hide the wait time but cannot remove that; mention it as a limitation.

## 7. Demo video for participants (draft)

`demo/out/tanuki_demo.mp4`, 2 min 8 s, Japanese speech and captions. English subtitles: `tanuki_demo.en.srt`.

It shows the five steps, an example answer, one encouragement and how to stop. The cat story in it is not one of the ten stories. All voices are synthetic.

Before showing it to a participant:
- [ ] a Japanese speaker checks the wording and pace;
- [ ] the supervisor agrees, and the ethics application covers it: it is new participant material;
- [ ] decide whether participants may press 回答を終える. The video mentions both ways; the consent form mentions only 「以上です」;
- [ ] make it again with the final voice: `python demo/build_audio.py --voice-set <voice>` (both voice engines running, SETUP.md 3), then `node demo/render.mjs`;
- [ ] remove the 「確認用の下書き」 label in `demo/scene.html`.

Everyone must see the same video, or nobody.

## 8. Before real participants

- [ ] Ethics approval received
- [ ] Voice chosen; Japanese texts, questions and ratings reviewed; clips approved with `tools/approve_stimuli.py`
- [ ] Allocation frozen (it is a candidate now)
- [ ] Microphone check reaches "good" at the real seat and volume
- [ ] Timing checked in the room (`review.md`)
- [ ] A full dry run passed
- [ ] Encrypted storage and the NAS backup tested, including a restore
- [ ] Server started on the real data folder, not the test one

## 9. Problems

| You see | Do this |
|---|---|
| "… is not in the allocation" | Use a listed ID (P01…), or select **Development plan** |
| `uploading…` for more than a minute | Keep the iPad page open and check the Wi-Fi |
| `not saved yet: keep the iPad page open` | Do not reload: the timing log exists only in that page |
| "Audio from an earlier session is still on this iPad" | Open that earlier session's link again, with the same server still running |
| "No speech", but they spoke | The voice was too quiet. Repeat the microphone check, move closer |
| Certificate warning on the iPad | The PC's address changed. See SETUP.md 2 |
| Distress or a wish to stop | **Stop** at once. Nothing needs to be finished |
