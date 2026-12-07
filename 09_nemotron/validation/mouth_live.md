# Boy's 3D teeth, mouth movement, other lip-sync techniques, and live use, 2026-12-05

After LIPSYNC-001, the researcher looked at the Voice Preview on the iPad with Boy's model.
- The voices sound about equally loud.
- The painted teeth looked too artificial. The researcher asked for a more natural mouth.
- The researcher asked to try other lip-sync techniques, and to consider live use in a real room.

## 1. Teeth, gums and tongue in 3D (`experiment/avatar_view.js` `addMouthInside`)

The painted teeth (LIPSYNC-001) are replaced with geometry:
- **Teeth:** two rows of rounded teeth on a curved arch. The upper teeth are larger. The teeth are ivory, darker towards the corners of the mouth, and reflect little light.
- **Gums:** a gum band above and below the teeth.
- **Tongue:** a tongue behind the lower teeth. It rises for い, え and う.
- **Back of the mouth:** a shaded back wall, lighter in the middle and darker at the corners and roof.

How it is drawn:
- **Where it shows.** The gap faces (`uncoveredFaces`) are copied into a small mesh that shares the head's shape-key weights. That mesh marks the stencil buffer, **depth-tested**, so only the part of the gap actually in view marks it. The inside is drawn only there.
  - **R43-F01.** In the first version the gap mesh was not depth-tested. While the mouth was partly open, gap faces still tucked behind the upper lip marked the stencil, and the teeth were drawn over the lip: 4,830 px at A 0.04 in R43's probe. With the new movement, partial openings are the usual case.
  - Thin skin slivers spanning the gap are added to that mesh.
  - A hairline line from lip to lip shows through a front upper tooth and the back of the mouth at full あ and お (R44-F02): about 1 px wide.
    - It comes from the model's own mesh. Merging the helper copy's duplicated vertices (390 to 257) did not remove it.
    - A wireframe pass that hid it also drew teeth over the lip, so it was dropped (R43/R44).
  - The renderer now has a stencil buffer (`stencil: true`).
  - The helper mesh shares the head's weights but has no shape-name dictionary, so a `MorphBinding` made later does not drive the shapes twice more (R43-F02).
- **Repeatable check:** `node tools/check_mouth_inside.mjs`. It renders 54 poses headless and muted, in a 3.2× close-up:
  - openings of A from 0.03 to 1; I, E, O and U at 0.1, 0.3, 0.6 and 1; four vowel mixes;
  - five poses at five small head turns.

  The reference is the head's own gap faces, drawn by a copy of the head, so it does not depend on the stencil helper (R44-F01). For each pose the check counts:
  - pixels of the inside more than 2 px from the gap faces in view (over skin);
  - pixels of the opening in view more than 2 px from any inside (missing).

  It fails above 12 px for either (about 1 px at the iPad's framing), if a closed mouth shows any inside, or if a wide-open one shows almost none.
  - 2026-12-05: **PASS.** The front views show 0–5 px over skin. Small head turns reach up to 11 px, which matches R44's own probe.
  - Two reverts fail it, both checked on temporary edits and then restored:
    - the old, non-depth-tested stencil (45 poses over the limit);
    - a larger polygon offset (−4/−16), which R44 showed draws teeth over skin (51 px).
- **What moves.**
  - The upper teeth follow the middle of the upper lip.
  - The lower teeth, gums and tongue follow the middle of the lower lip, which is the jaw. All of these follow the current shape-key weights, every frame.
  - Nothing is drawn until the mouth is open beyond 8% of the mask's full opening; otherwise specks showed along the closed lips.
- **Cost.** About 9,400 extra triangles on top of the head's 548,608, plus one small stencil pass.

Also checked headless:
- The real viewer (`createAvatarView`) at page size: no errors, and the closed mouth is unchanged.
- At お, the dark strips at the upper-lip corners that R40 noted remain.

Unit tests (`tests/test_mouth_inside.mjs`, Node with three r169) use a synthetic head. They cover:
- the gap found, and the inside built behind it;
- the stencil depth-tested, and the inside drawn only inside it;
- a later `MorphBinding` driving each shape once;
- nothing shown when closed or barely open;
- the jaw parts following the lower lip, and the tongue rising for い.

Each of the F01 and F02 reverts fails them.

**Not yet seen on the iPad, and not yet timed there.**

## 2. Mouth movement (`lipsync_timing.events`; `BOY_MAP`)

The timing was right after LIPSYNC-001, but the movement was not like speech:

1. **No syllable rhythm.** The mouth slid from vowel to vowel. Now a consonant between vowels narrows the mouth to 0.4 of the coming vowel's shape, which it already starts to take. Bilabials still close it fully. Glides (y, w) and h do not narrow it.
2. **Short vowels snapped fully open.** Now a vowel reaches its full shape only if it lasts 0.12 s or longer. A very short one reaches about 0.55 of it (undershoot).
3. **Devoiced vowels** (e.g. す in です) are shaped at half strength.
4. **Boy's お opened wider than his あ.** The lip gap at the middle measured 0.089 against 0.081, while in speech お opens less than あ. Scaled to 0.7: about 0.062.
   - His う (0.057) was not wider than あ; R43-F03 corrected an earlier claim that it was.
   - う is scaled to 0.8 (about 0.046) as a visual choice: in speech う is a small, rounded opening, about as open as い (Boy's い shape, `CDGKNSTXYZ`: 0.047).
   - Both values are open to the researcher's or Boy's view.

Real clips still pass `verify_track`:
- morioki, fumifumi, まお and コハク (instruction and encouragement), and two Nemo voices on S01.
- fumifumi is the closest to the limit: r = 0.416 against 0.35.

Shape agreement against the true timeline (`tools/check_lipsync_timing.py`): see the rerun in section 5.

## 3. Other lip-sync techniques tried

**A trained vowel recogniser with forced alignment.** The prototype is archived in `experiments/lipsync_recogniser/`, with a README on how to rerun it. It is not part of the study pipeline.
- **Training data:** 198 Nemo clips with known timing (9 voices × 11 texts × 2 speeds), labelled per 10 ms frame with eight classes (silence, consonant, ん, a, i, u, e, o).
- **Recogniser:** MFCCs, energy and ±3 frames of context, fed to a small neural network (one hidden layer of 128).
- **Alignment:** the clip's known mora sequence is aligned to the recogniser's output by Viterbi. Pauses may be skipped.
- **Test:** leave-one-voice-out on three voices that are not reference voices (女声2, 女声6, 男声1).

These runs used LIPSYNC-001's mouth movement, before section 2. Each run used a different subset of the held-out clips, so each is compared with the references **on the same clips**:

| Run (clips per held-out voice) | References, DTW (current) | Recogniser | Time per clip on this PC |
|---|---|---|---|
| Linear recogniser (every 2nd clip, 11) | 0.84–0.87; onset error 13–19 ms | 0.71–0.76; 23–37 ms | 0.07–0.12 s |
| Small neural network (every 3rd clip, 8) | 0.83–0.89; 13–19 ms | 0.72–0.79; 23–28 ms | 0.06–0.09 s |
| Median of references and recogniser (every 4th clip, 6) | 0.76–0.83 | together: 0.76–0.85 (0.00–0.03 above references) | as for the references |

Figures are shape agreement, median per voice (range over the three voices), then median vowel-onset error. The references take about 8 s per clip: three syntheses and three alignments.

**Conclusion.**
- For the **prerecorded study clips**, the three-reference alignment stays. It is the most accurate, and its cost is paid once, at render time.
- The recogniser is about 100 times faster. It is the candidate for **live speech** (section 4), but it was trained and tested on Nemo voices only. How it does on AivisSpeech voices is unknown.
- Combining the two gained 0.00–0.03 over the references on the same clips, so it was not adopted.

**Other approaches, considered but not built:**
- Acoustic forced aligners (Julius segmentation kit, Montreal Forced Aligner, wav2vec2 CTC). They need new model downloads and installs.
- Real-time audio-only vowel estimation (uLipSync or OVRLipSync style; `src/formants.js` already holds a formant tracker). It needs no text, but it guesses each frame without knowing what is said.
- Neural audio-to-face systems (e.g. Audio2Face). They are heavy and not local-first on this hardware.

## 4. Live use and the real room

**What the study already has.**
- Clips and tracks are rendered once, before any session.
- The iPad plays the saved WAV, and the mouth follows the track on the page's own audio clock, with the frozen 30 ms lead.
- No voice engine or network is needed during a trial.

**Live speech (later conversation mode).** Each sentence's timing would have to be found between synthesis and playback:

| Voice | Timing source | Added delay per sentence |
|---|---|---|
| Nemo | the engine's own phoneme lengths | none; exact |
| AivisSpeech | one Nemo reference | about 1.3 s, measured on one clip earlier on 2026-12-05 |
| AivisSpeech | three references (current) | about 8 s: too slow for conversation |
| AivisSpeech | the recogniser | about 0.1 s, but less accurate and not tested on AivisSpeech |

**Real-room factors and how they bear on the mouth.**

- **Audio–picture sync.**
  - Speech counts as noticeably out of sync at about 45 ms of audio lead or 125 ms of audio lag (ITU-R BT.1359).
  - The reference-aligned vowel onsets are within a median of about 15 ms, with a 90th percentile of about 40 ms. The frozen 30 ms lead keeps any error on the safer side.
  - The iPad reports an output latency of 8 ms. **It has not been measured acoustically.**
- **Bluetooth speakers or headphones** add roughly 100–300 ms of delay, and the mouth would then run visibly ahead. `goal.md` §5 already requires the iPad's loudspeaker or a wired/USB one, never headphones. A Bluetooth speaker should be ruled out too.
- **Frame rate.**
  - The view is capped at 30 fps, so a mouth change shows up to 33 ms late, and shapes shorter than one frame can be skipped. The undershoot above is meant to keep short vowels small, so that a skipped frame matters less. That effect has not been measured.
  - The iPad bench measured steady 36 ms frames.
  - Low Power Mode or heat over a long session could slow it further. Frame statistics are stored with every attempt, so this would show.
- **Viewing distance and size.** At arm's length, the mouth is only a few centimetres wide on the iPad.
  - Natural shape and colour matter more than detail; the ivory, softly shaded teeth were chosen for that.
  - Older adults' eyesight, and glare from room lighting, are reasons to keep the mouth calm and readable rather than busy.
- **Loudness.** The voices are matched in loudness. The researcher confirmed this on the iPad.
  - The room's loudness and the participant's hearing affect how well the mouth helps, but not the timing.
  - Leakage of the iPad's own speech into its microphone was tested with tones only (validation/experiment_ipad.md). It concerns speech detection, not the mouth.
- **The same view in every condition.** Model, teeth and mouth movement are fixed per session, so all pause conditions see the same Tanuki (goal.md).

## 5. Measurement rerun with the new movement

`python tools/check_lipsync_timing.py`, 50 Nemo clips, with the new movement:

| Method | Shape agreement, median (min–max) | Before the movement change (LIPSYNC-001) |
|---|---|---|
| old | 0.24 (0.12–0.34) | 0.24 |
| reference-aligned | 0.76 (0.51–0.83) | 0.81 |
| engine timing | 0.91 (0.81–0.98) | 0.93 |

- **Vowel onsets** are unchanged: median 15 ms, 90th percentile 37 ms, worst 102 ms. Only the movement changed, not the timing.
- **Why agreement fell.** The true timeline goes through the same new movement. Narrowing at each consonant gives more frames near the 0.3 "open" line, where a few milliseconds of timing error flip a frame between open and closed.
- **This is not a loss of timing accuracy.** The figure measures shape agreement only, not how natural the motion looks.

## What this does not show

- How the 3D teeth and the new movement look to a person on the iPad. That is the next iPad look.
- The GPU cost on the iPad.
- Any live-speech pipeline: none is built.
- The recogniser's accuracy on AivisSpeech voices.

## iPad look, 2026-12-06 (DEV-05 day; Voice Preview with Boy's model)

The researcher listened to morioki, fumifumi, まお · おちつき 0.90× and 女声3 (recall instruction and encouragement).
- **Tongue:** "looks good".
- **3D teeth:** still not good. They were removed: `inside.teeth` and `gum` are null, and only the tongue and the shaded back wall stay. `addMouthInside` still draws teeth when given colours (test: `teeth and gums are drawn only when given colours`). `node tools/check_mouth_inside.mjs`: PASS, 54 poses, nothing over the lips.
- **Voices and lip sync:** they now seem normal.
- **Pace:** the researcher judged morioki best at 0.9×, and asked for the others to be matched.

## Speaking-rate matching (`tools/match_speaking_rate.py --write`)

- **Reference:** morioki ノーマル at 0.9×, 8.45 morae per second of speaking time. That is the articulation rate on the two fixed scripts, with pauses of 0.2 s or more left out.
- **Method:** each installed voice/style was measured at 1.0×. The speed giving the reference rate was computed, measured again, refined once, and rounded to 0.05.
- **Result:** every voice falls within 8.24–8.63 morae/s, i.e. ±3% of the reference.

| Voice | Rate at 1.0× | Default speed |
|---|---|---|
| morioki | 9.08 | 0.90 |
| まお (all six styles) | 9.09–9.23 | 0.90 |
| コハク (four styles) | 8.84–9.02 | 0.95 |
| 男声2 (Nemo) | 8.48 | 1.00 |
| fumifumi | 7.96 | 1.05 |
| みちのくあいり | 8.33 | 1.05 |
| らせつん (two styles) | 8.03–8.09 | 1.05 |
| 女声3 (Nemo) | 7.89 | 1.10 |
| 阿井田 茂 (two styles) | 10.47–10.49 | 0.75 |

- **Where the speeds go:** `config/voice_speeds.json`, which the Voice Preview reads as each voice's default speed. An explicit speed in `voices.REQUESTED` still wins (まお · おちつき 0.90).
- **Status:** these are proposals for listening. The researcher still chooses the study voice and speed.
- **Not shown:** the rate is matched by measurement only. Whether matched rates *sound* equally paced has not been confirmed by ear.

**Limit of the rate measure (R55-F13).** `speaking_time` counts a frame as speech when it is above a fixed −40 dB, on audio as the engine produced it, not normalised. A quieter voice therefore loses more of its soft frames, and its rate reads slightly high. The ±3% match holds only under that measure.

## Voice sets, 2026-12-07 (`tools/render_voice_sets.py`)

The researcher asked to keep every voice available, each at its optimal (rate-matched) speed.
- **Rendered:** 18 of the 19 voice/styles produced a complete, track-checked set of 12 clips in `stimuli/voices/`. Each AivisSpeech set took about 100–130 s and each Nemo set about 20 s.
- **Clip check (`check_materials`):** every set passes, with no clipping (peaks −1.0 to −5.0 dBFS) and no story flagged at ±15% of its voice's median duration. Median story duration ranges from 11.0 s (女声3) to 15.2 s (まお). The articulation rate is matched; pause lengths are not.
- **fumifumi (`aivisspeech-606865152`) is not offered.** Its clips repeatedly fail the lip-sync track check: mouth–speech correlation 0.30–0.35 against the 0.35 floor, and sometimes the mouth stays open in pauses. This happened in 4 renders at its matched 1.05× and 2 at 1.00×. The engine's output varies between renders, and this voice sits at the threshold. The check was not loosened.
