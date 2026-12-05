# Goldfish review — LIPSYNC-001 / focused (critic + evidence) / R41 / round 1

## Provenance and scope

- **Fresh context:** yes. Launched as a fresh subagent with no development-chat history; read only `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet, the files it names and their direct dependencies (`lib/jp_lipsync.py` `tracks`, `tools/experiment_server.py` `check_stimuli`). No other reviewer's report was read.
- **Snapshot:** all ten SHA-256 digests in `reviews/LIPSYNC-001/packet.md` verified with `sha256sum` before review: all match. Base commit `c6cb294` plus uncommitted working-tree changes; the review covers the hashed files, not the commit. Unchanged.
- **Stage/lenses:** focused review of timing correctness, `verify_track`, the study-render refusal, the Boy teeth/tongue shader, tests and evidence (packet items 1–5).
- **Files inspected:** `lipsync_timing.py`; `voices.py` (diff and `nemo_references`, `make_track`, `verify_track`, `synthesize`); `tools/voice_lab.py` (diff); `tools/check_lipsync_timing.py`; `src/experiment/avatar.js` (diff); `experiment/avatar_view.js` (diff); `tests/test_lipsync_timing.py`; diffs of `tests/test_voices.py` and `tests/test_avatar.mjs`; `validation/lipsync_timing.md`; `lib/jp_lipsync.py` `tracks`; `tools/experiment_server.py` `check_stimuli`.
- **Executed** (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r41`; scripts `t1.py`–`t8.py`, `mem.py`, `web/experiment/r41.html`):
  - Live Nemo (50121, v0.26.0) and AivisSpeech (10101, v1.2.0) queries/syntheses, decoded in memory only; nothing played.
  - Brute-force comparison of `dtw_path` with a plain O(nm) DTW on 300 random cases.
  - DTW memory/time with `tracemalloc`.
  - `verify_track` on own, shifted and foreign tracks (Nemo 女声2, AivisSpeech fumifumi and まお; S01/S02).
  - Mutation testing on a scratch copy of the project (`r41/mut`), never the repository: 10 single-line reverts, `pytest tests/test_lipsync_timing.py tests/test_voices.py` each.
  - Headless Edge (`--headless=new --mute-audio`, SwiftShader, own profile under `r41/edgeprof`), page served from a scratch copy by `python -m http.server 8830`: Boy's model loaded with three r169, `markMouthInterior` applied, poses rendered and compared with the same model without it.
  - `python tools/check_lipsync_timing.py` rerun (≈5 min); results under Evidence check below.
  - All processes I started (HTTP server, Edge, Python scripts) were stopped; the voice engines were not touched. No microphone; `tanuki-data` not touched.
- **NOT_RUN:** the full JS test suite (`node --test`) and full Python suite (the packet's counts were not re-verified); no iPad check.

## My understanding

Each spoken clip gets a lip-sync track whose vowel shapes should follow when each mora is actually heard. VOICEVOX Nemo reports per-mora consonant/vowel lengths and synthesises exactly them, so a Nemo clip's track is built straight from its query (`engine-phoneme-timing`). AivisSpeech reports zeros, so Nemo synthesises the same accent phrases with three fixed reference voices, each reference is aligned to the clip by MFCC DTW, its known timeline is warped onto the clip, and the per-mora median is used (`reference-aligned`); if Nemo is unavailable the old loudness-warped estimate is used, labelled, and refused for study renders. `verify_track` was relaxed to r ≥ 0.35 plus a best lag within ±60 ms. Separately, Boy's model gets painted teeth, tongue and lip rim in the uncovered mouth gap, driven per frame by vowel weights, with the closed mouth unchanged.

## Findings

### LIPSYNC-001-R41-F01 — Major — questions: VOICEVOX's upspeak mora is missing from `timeline`, so every mora after a 「？」 is ~150 ms late in the track

- **Location:** `lipsync_timing.py` `timeline` (lines 41–63); used by `voices.make_track` for `engine-phoneme-timing`, and for each reference in `voices.nemo_references` (line 252, `lt.timeline(ref)`).
- **Requirement:** the module docstring and validation claim Nemo "synthesises exactly that (lengths are divided by the speed scale)" and the track follows that timeline.
- **Evidence:** VOICEVOX `/synthesis` has `enable_interrogative_upspeak` on by default; for an accent phrase with `is_interrogative: true` it inserts an extra mora (the last vowel, 0.15 s) that is not in the query. `timeline` ignores it. Measured with Nemo 女声2 (`r41/t2.py`), audio length minus (timeline end + post):
  - `ほんとうですか。` −7 ms; `ほんとうですか？` +142 ms (upspeak on) vs −7 ms (upspeak off).
  - `ほんとうですか？ぱっと見て、すぐ分かります。` +107 ms vs −43 ms with upspeak off.

  Effect on the shipped track (`r41/t3.py`, `voices.synthesize` on Nemo 女声2, text `ほんとうですか？ぱっと見て、すぐ分かります。それでいいですか？はい、そうしましょう。`), compared with a truth timeline that includes the 0.15 s/speed mora (whose end matches the audio length within 47/22 ms, while the shipped timeline ends 253/311 ms early):
  - shape agreement before the first 「？」: 0.868 (×1.0), 0.882 (×0.9);
  - after it: **0.136 / 0.135** — worse than the old method's 0.25 median;
  - `verify_track`: **ok = True** (r = 0.69, best lag 0 ms), because the mouth envelope is gated by the clip's own loudness, so a wrong vowel order inside speech is invisible to it.
- **Failure scenario:** any Nemo voice speaking a text with 「？」 (the four unwritten story texts P00, S07–S09, a changed instruction, or later conversation) gets a track labelled `engine-phoneme-timing` whose vowels are a mora behind for the rest of the clip; the render passes all checks. The current `texts.json` has no 「？」 or 「?」, so today's materials are not affected. The reference route inherits the same omission whenever the AivisSpeech query marks a phrase interrogative (the three AivisSpeech queries I tried, including `ほんとう？`, came back `is_interrogative: false`, so this part is not demonstrated).
- **Proposed fix:** mirror the engine in `timeline`: after the last mora of a phrase with `is_interrogative` (and when upspeak is enabled, and the last vowel is a real vowel, as VOICEVOX checks), add a mora with the last vowel and `vowel_length` 0.15 before the pause. Alternatively pass `enable_interrogative_upspeak=false` to every Nemo `/synthesis` (clip and references), which changes the audio. Either way, have `check_lipsync_timing.py` include a question line.
- **Verification:** a unit test with an `is_interrogative` phrase; and the live check above: (timeline end + post) within ~50 ms of the audio length for question texts, and agreement after the 「？」 comparable to before it.

### LIPSYNC-001-R41-F02 — Minor — the new `verify_track` rules have no test that fails when they are reverted

- **Location:** `voices.py` `verify_track` (r ≥ 0.35, `abs(best_lag) > 6`); `tests/test_voices.py`.
- **Evidence:** mutation runs on a scratch copy (`r41/mut`):
  - `elif abs(best_lag) > 6:` → `elif False:` — 17 passed;
  - `corr < 0.35` → `corr < 0.0` — 17 passed;
  - both together — 17 passed. The existing 0.25 s shift test still fails the track through `open_in_silence`, not through the correlation or lag rule.

  For comparison, other reverts are caught: no speed division, no bilabial closure, mean instead of median, refusal removed, devoiced vowels dropped, pauses ignored (1–2 failures each). The midpoint rule in `carry` (`mid = t_clip[first]` instead of the midpoint) is also not caught.
- **Live behaviour is sound (no defect claimed):** on real clips, own tracks pass (r 0.70, 0.40, 0.75); shifts of 80–200 ms and −150 ms, and an S02 track on S01 audio, fail for all three voices (`r41/t5.py`). The margin is thin for fumifumi: own track r = 0.403, foreign track r = 0.301 against the 0.35 threshold.
- **Failure scenario:** a later edit that weakens or removes the lag/correlation rule goes unnoticed by the suite.
- **Proposed fix:** a test with a correctly timed track whose correlation is between 0.35 and 0.5 (passes), and one shifted ~100 ms with the mouth closed in pauses (fails with "out of step"), so each rule has its own failing case.
- **Verification:** repeat the two mutations; each must fail a test.

### LIPSYNC-001-R41-F03 — Minor — DTW memory is ~15 GB at `MAX_FRAMES`, and a long or failed alignment crashes synthesis instead of falling back

- **Location:** `lipsync_timing.py` `dtw_path` line 125; `voices.synthesize` (the `try` covers only `nemo_references`; `make_track` → `carry` runs outside it).
- **Evidence:**
  - `a[:, None, :] - b[None, :, :]` makes an n × m × 26 float64 array (plus its square). `tracemalloc` peak (`r41/mem.py`): 1500 × 1500 frames (15 s) **0.94 GB**, 0.6 s; 3000 × 3000 (30 s) **3.74 GB**, 2.5 s. Scaled to the 6000-frame limit, about 15 GB. The comment "the DTW cost matrix is frames^2" understates this by 26 × 2.
  - Today's texts are 51–78 characters (8–13 s); this PC has 64 GB. Not a current failure.
  - `dtw_path`'s "clip longer than 60 s" `ValueError`, a `MemoryError`, and `median_timeline`'s "timelines of different readings" `ValueError` all propagate out of `synthesize`. A preview or render then fails with an unexplained error instead of the labelled `audio-aligned-estimate`, or the render's clear "start VOICEVOX Nemo" refusal. Before this change, long clips synthesised.
- **Failure scenario:** a 40–60 s story clip on a smaller machine (e.g. a 16 GB laptop) exhausts memory three times per clip; any clip over 60 s cannot be previewed at all.
- **Proposed fix:** compute distances as `|a|² + |b|² − 2abᵀ` in float32 (n × m only, ~144 MB at 6000²), or in row chunks; move the reference alignment (carry + median) into the guarded block, or catch its errors in `make_track`, and record why it fell back.
- **Verification:** `tracemalloc` peak below ~0.5 GB at 6000 × 6000; a test where `carry` raises gives `audio-aligned-estimate` (preview) and a clear refusal (study render).

### LIPSYNC-001-R41-F04 — Minor — `validation/lipsync_timing.md` overstates how exactly Nemo's audio matches its lengths

- **Location:** `validation/lipsync_timing.md` §1 "What was wrong": "The audio length matched the sum within 10 ms at speed 1.0, and within about 30 ms at 0.9 and 1.2".
- **Evidence:** audio length minus (timeline end + post), Nemo 女声5 (`r41/t6.py`):
  - ×1.0: instruction −33 ms, encouragement −22, S01 **+59**, S02 −13, S03 +13, S04 +23, S05 +27, S06 +13;
  - ×0.9: −30 to +17 ms.

  With 女声2 at ×1.0: −12, −7 and −43 ms (`t1.py`, `t2.py`, no 「？」). The match is good enough for lip-sync, but not "within 10 ms". The method of the original measurement (which voices and texts) is not recorded. F01 adds another +110–150 ms per 「？」.
- **Proposed fix:** restate as measured (voices, lines, range), e.g. "within ±60 ms over 8 lines × 2 speeds, 女声5", and note the upspeak exception.
- **Verification:** the record cites the command and its output.

### LIPSYNC-001-R41-F05 — Minor — the experiment server does not check `track_timing`, so the study-only refusal holds only at render time

- **Location:** `tools/experiment_server.py` `check_stimuli` (lines 634–670); `tools/voice_lab.py` `render_study`.
- **Evidence:**
  - The refusal in `render_study` is complete for its path: every failure of `nemo_references` becomes `audio-aligned-estimate`, and that is refused (mutation M8 fails a test).
  - The new manifest fields are additive. `check_stimuli` reads only `file`, `sha256`, `track`, `track_sha256`, the roles and `stories`, so the new manifest is accepted (as the RenderTest exercises).
  - However, a non-synthetic manifest whose clips lack `track_timing`, or say `audio-aligned-estimate` (e.g. a set rendered before PROCESSING_VERSION 2, or assembled by hand), is accepted equally. No study set exists yet (`stimuli/` holds only `source/`), so nothing is affected today.
- **Proposed fix:** in `check_stimuli`, for `kind != "development-synthetic"`, report a clip whose `track_timing` is not `engine-phoneme-timing` or `reference-aligned`.
- **Verification:** a test with such a manifest gives a problem and blocks session creation.

## Checks that found no defect

- **`timeline`**: pre-phoneme silence, consonant/vowel lengths, pauses, っ (`cl`), ん (`N`) and devoiced capitals are handled. Speed division of everything including `prePhonemeLength` matches VOICEVOX (prepost silence is added before the speed scale). Live `pauseLength` = null and `pauseLengthScale` = 1.0, so ignoring them is correct for current queries.
- **`events`**: lips closed through m/b/p consonants, pauses, っ and ん; vowel holds with blend; time-ordered.
- **`dtw_path`**: path cost equals the brute-force optimum in 300/300 random cases; endpoints (0,0)/(n−1,m−1); unit monotone steps (`r41/t8.py`).
- **`carry`**: run midpoints are computed correctly (`np.unique` first indices over a monotone path); `np.interp` clamps outside the range.
- **`median_timeline`**: rejects unequal lengths, and `tv` is clamped into [t0, t1].
- **Mora counts**: `/mora_data` kept the AivisSpeech mora count for S01 (91 → 91 × 3), and for texts with ヴァ, ティ/フィ/ウィ, ー and 「？　！」.
- **AivisSpeech S01**: `reference-aligned`, verify ok (r = 0.424), 9.5 s per clip.
- **Shader (three r169, SwiftShader, muted)**:
  - no shader compile or link error (`onShaderError` never fired; 2 programs; `glGetError` 0);
  - the global `float mouthRough = 1.0;` written in `mouthInside` is valid (constant initialiser);
  - the view-space normal override sits after `normal_fragment_maps`, before lighting;
  - `mouthInterior` faces: 244;
  - **closed pose: max pixel difference 0** against the same model without the interior;
  - pixels changed at A, I, O and U: 243, 166, 116 and 74;
  - uniforms: tongueLift 0 / 0.8 / 0 / 0.3 and mouthRound 0 / 0 / 1 / 1 for A / I / O / U;
  - at rest, both uniforms are 0.

  The existing model has no `mouthInterior`, so `markMouthInterior` never runs for it.

## Evidence check: `tools/check_lipsync_timing.py` rerun

Rerun completed (exit 0, output `r41/check.out`). It reproduces the record exactly:
- **40 clips.** Shape agreement, median (min–max):
  - old 0.25 (0.12–0.34);
  - reference 0.80 (0.54–0.87);
  - engine 0.93 (0.83–0.98).
- **Reference onset error:** median of the clip medians 16 ms; median of the clip p90s 42 ms; worst p90 102 ms.

The table and onset figures in `validation/lipsync_timing.md` are accurate for this script. None of the four lines contains a 「？」, so the script cannot show F01.

## Open research decisions / evidence gaps

- AivisSpeech timing accuracy is unmeasured (no true timeline); the Nemo-on-Nemo figures are a proxy, as the record says. This gates the claim that AivisSpeech study clips are "phoneme-timed", not synthetic development.
- How the timed mouth and the painted teeth look against the sound on the iPad has not been judged (record says so). This is the next iPad look's gate.
- `verify_track` checks the mouth envelope, not vowel identity or order. F01 shows a mora-late track passing. It is not evidence of vowel timing.

## Verdict

**NEEDS_FIXES** (packet vocabulary: NOT_READY), for F01 only.

F01 is a correctness defect in the timing source labelled as exact. It does not affect today's texts, but it will silently affect any question in the stories still to be written, and no check catches it. F02–F05 are Minor and may be fixed without re-review, under the lighter cadence. Apart from F01, the timing implementation, the DTW, the render refusal, the manifest compatibility and the shader are sound within the reviewed snapshot.

This verdict does not cover:
- the iPad appearance;
- AivisSpeech accuracy;
- the full Python and JavaScript suites (not rerun);
- earlier checkpoints.
