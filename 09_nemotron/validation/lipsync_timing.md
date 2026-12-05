# Lip-sync timing and Boy's teeth and tongue, 2026-12-05

After the second iPad look (DEV-04), the researcher reported:
- Boy's open mouth now looks dark and natural;
- the mouth should have teeth and a tongue, like the chart in `../Boy/Tanukiimplemetationboy.pdf`, page 2;
- the lip sync still looked odd.

## 1. Lip-sync timing

### What was wrong

The track came from `lib/jp_lipsync.py` `build` and `lib/align.py` `align` (08_avisspeech):
- the reading's moras were spread evenly over the speech;
- then they were warped towards the loudness envelope.

Loudness shows when the voice is on, not which vowel is sounding. `verify_track` only checked that the mouth was open when there was sound, so the drift went unnoticed.

- **VOICEVOX Nemo** reports each mora's consonant and vowel length, and synthesises those lengths, divided by the speed. The old track ignored them.
  - The audio length differs from the sum of the lengths by −33 to +59 ms at ×1.0 (R41's measurement; R41-F04 corrected an earlier "within 10 ms").
  - At a 「？」, Nemo adds a 0.15 s rising mora that is not in the query (R41-F01). `timeline` now adds it, as the engine does. On three test sentences with one or two questions, the timeline's end then came within 6–24 ms of the audio's end, against 144–323 ms without it.
- **AivisSpeech** reports no lengths: every `consonant_length` and `vowel_length` is 0.

### Change (`lipsync_timing.py`, `voices.make_track`)

Each track records its source in `timing`. The sources, best first:

1. `engine-phoneme-timing`: the query's own lengths (Nemo), plus the rising mora at a question.
2. `reference-aligned` (AivisSpeech):
   - Nemo synthesises the same reading from the AivisSpeech query's own accent phrases (`/mora_data`), with three fixed voices: 女声1, 男声2 and 女声3 (`voices.REFERENCE_VOICES`).
   - The clip is aligned to each reference by dynamic time warping on MFCCs.
   - Each reference's timeline is carried onto the clip, and the median is taken per mora.
   - This costs about 8 s per clip on this PC.
3. `audio-aligned-estimate`: the old method. Used when Nemo is not running, or when the alignment itself fails (too long, out of memory, references of another reading; R41-F03). **Study renders refuse it** (`tools/voice_lab.py render_study`). `tools/experiment_server.py check_stimuli` also refuses a rendered set whose clips are not phoneme-timed or do not say (R41-F05).

The alignment's distance matrix is built in float32 from dot products, not as a frames × frames × features array. R41 measured the earlier version at 0.9 GB for a 15 s clip.

`verify_track` was also changed:
- The old check was "mouth–voice correlation ≥ 0.5".
- The new check: correlation ≥ 0.35, and no shift of 70–300 ms may make the correlation more than 0.05 better than no shift.
  - The 0.05 margin is there because a regular rhythm matches itself one syllable later: a test with evenly spaced bursts picked a 200 ms shift as best for a correct track.
  - Each rule has a test that fails without it (R41-F02).
- The reason: a correct timed track closes the lips on voiced m, b and ん. Real fumifumi tracks scored r = 0.47–0.49 and failed the old threshold, while their best shift was 0 ms.
- A track shifted by 0.25 s still fails, both in the tests and on all 8 real clips tried (morioki, fumifumi, まお and コハク; instruction and encouragement).

`PROCESSING_VERSION` is now 2, so cached previews are rebuilt.

### Measurement (`python tools/check_lipsync_timing.py`)

Nemo clips have a true timeline, so each method can be compared with it.
- Voices: 女声2, 女声5, 女声6, 男声1 and 男声3 (none of them a reference voice).
- Lines: instruction, encouragement, S01, S02, and a question line with two 「？」 (added after R41-F01).
- Speeds: 1.0 and 0.9.
- 50 clips in total.

For `reference`, the clip's own lengths were hidden, so it was timed the way an AivisSpeech clip is.

**Shape agreement** is the share of frames, where either track has the mouth open, in which both tracks show the same vowel.

| Method | Shape agreement, median (min–max) |
|---|---|
| old (`audio-aligned-estimate`) | 0.24 (0.12–0.34) |
| `reference-aligned` (AivisSpeech route) | 0.81 (0.54–0.87) |
| `engine-phoneme-timing` (Nemo route) | 0.93 (0.83–0.98) |

- **`reference-aligned` vowel onsets.** Median error 15 ms (median of the clip medians). 90th percentile 37 ms (median of the clip p90s). Worst clip p90: 102 ms (女声6, encouragement, ×0.9).
- The first run, before the question line, gave 40 clips: 0.25 / 0.80 / 0.93, and 16 / 42 / 102 ms. R41 reproduced it exactly.
- The question line alone: `reference` 0.71–0.87.
- **`engine-phoneme-timing`.** Below 1.0 because of the loudness gate applied to every track: it closes the mouth during quiet frames, such as devoiced vowels.
- **Single reference against the median of three.** Checked on 女声5, 女声6 and 男声3 with two lines at ×0.9. The median of three matched or beat the best single reference in 5 of 6 cases. In the sixth (女声6, first line) it scored 0.658 against a best single of 0.678. One reference voice alone sometimes did much worse (0.49).

The full per-clip output of the run is kept with the session notes. The script reproduces it with Nemo running.

### What this does not show

- **AivisSpeech accuracy is not measured,** because there is no true timeline. The Nemo-on-Nemo figures above are a proxy.
  - On real AivisSpeech clips, three references agreed with each other on 0.57–0.84 of frames for morioki and fumifumi.
  - For まお · おちつき at ×0.9, the female and male references agreed on only 0.30 of frames. The median of three is meant to outvote such a reference.
- **How the mouth looks against the sound** has been judged by no one yet. The next iPad look covers that.
- Consonant shapes: Boy's model has `BMP`, `FV`, `L`, `R`, `SH,J` and `H`, but the track still drives vowels only, with lips closed for m, b, p, pauses, っ and ん. Driving his consonant shapes would need consonant channels in the track and in the 08_avisspeech driver. Not done.

## 2. Boy's teeth and tongue

Boy's model has no teeth, tongue or mouth inside. The gap faces that `uncoveredFaces` marks are now painted in the style of the chart:
- an upper and a lower row of teeth;
- a tongue low in the middle;
- a dark-red lip edge around the opening;
- dark elsewhere.

How it works:
- `src/experiment/avatar.js` `mouthCoords` gives each gap vertex its place, computed once at load:
  - across the mouth (u);
  - up the opening (v), within its own slice of the curved opening, under the `A,E,I` shape.
- `experiment/avatar_view.js` paints from these in the fragment shader.
- The gap is lit as if it faced the viewer, so the stretched lip faces show no streaks.
- **The tongue rises with the vowels** (`teeth.lift`): い 0.8, え 0.45, う 0.3; あ and お leave it low.
- **Rounded vowels (お, う) cover most of the teeth** (`teeth.round`).

Checked headless (Edge, SwiftShader, muted) at fixed poses: closed, A, E, I, O and U. Closed is unchanged; every open vowel shows teeth, tongue and lip edge.

Remaining:
- the teeth edges are jagged in close-up, because v is interpolated over coarse faces;
- at お, the strips that R40 noted on the upper lip still show beside the teeth.

**Not yet seen on the iPad.**
