# Resolution — LIPSYNC-001

## Round 1 (R41: NOT_READY, 1 Major, 4 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R41-F01: Nemo adds a 0.15 s rising mora at 「？」 that `timeline` left out, so every later mora was about 150 ms late | Major | Fixed in `lipsync_timing.timeline` (`upspeak=True`, as the engine's default). It adds a mora repeating the last vowel when the phrase is a question and its last mora is voiced (pitch > 0), before any pause. Live, on three test sentences, the timeline's end came within 6–24 ms of the audio's end, against 144–323 ms without it. The reference voices are timed the same way. The check script now has a question line (10 more clips; `reference` 0.71–0.87 on it). Test: `test_a_question_gets_the_rising_mora_that_the_engine_adds`, including the devoiced case and `upspeak=False`. |
| R41-F02: no test failed if the new `verify_track` rules were turned off | Minor | Fixed. `test_the_track_check_rules_each_catch_their_case`: a mouth 80 ms late is caught as out of step; one open for a quarter of each run is caught as weak (and only as weak). Making that test also changed the step rule: a regular rhythm matched itself one syllable later, so a correct track failed. Now a shift of 70–300 ms must beat no shift by more than 0.05. |
| R41-F03: `dtw_path` memory (0.9 GB at 15 s); an alignment error escaped `synthesize` | Minor | The distances are now built in float32 from dot products: two frames × frames matrices, no features axis. An alignment error (ValueError or MemoryError) falls back to the labelled `audio-aligned-estimate`, which study renders refuse. Tests: `test_a_failed_alignment_falls_back_to_the_labelled_estimate` (one reference reads one mora short) and `test_dtw_frame_distances_are_euclidean` (cost equals a brute-force DTW). |
| R41-F04: "within 10 ms at 1.0" overstated | Minor | The record now gives R41's −33 to +59 ms. |
| R41-F05: `check_stimuli` accepted rendered clips that were not phoneme-timed | Minor | `check_stimuli` now refuses non-synthetic sets whose tracked clips have a `track_timing` other than `engine-phoneme-timing` or `reference-aligned`, including none. Test: `test_rendered_clips_must_be_phoneme_timed`. |

The measurement was rerun with the question line: 50 clips, 0.24 / 0.81 / 0.93, onset error 15 / 37 / 102 ms. The record is updated.

Snapshot after the fixes, for the round-2 check of F01:

| Path | SHA-256 |
|---|---|
| `lipsync_timing.py` | `430b300ab5b92b175d38dcc541bfeb9e0afc1c86bada5c856950f568e1c4e625` |
| `voices.py` | `0fc09eab0a00dd45598b1c318967700c65861a21ed3b19ab393c59dfee8d855d` |
| `tools/check_lipsync_timing.py` | `e421e35d00a742427ae312327b73ff814b810baa7f9d79d1ef2043922af06e71` |
| `tools/experiment_server.py` | `c7506c5dc1e4ff0d3d73488904b1c6f80f1841ec5ec3c366efd3a1d1f73f00e7` |
| `tests/test_lipsync_timing.py` | `2f76ce7398a2d0e30d35644715559c1b9bbaf6c8b81d39ecc2d3ed02e15fc6f1` |
| `tests/test_voices.py` | `3b59f95caae0f40b1b78d0db3e2dd231c64f3148c7f70d97191ba22fe65242ad` |
| `tests/test_experiment_server.py` | `73499c72f4020154a9605ce45090968d6bf233b3a31199fbaea86b32ab25b2bf` |
| `validation/lipsync_timing.md` | `9694a2fa85c968d75b727193867e4866fc66bbfc9cd222bbe96d213f8ad38878` |

Tests: 323 Python and 163 JavaScript pass.

## Round 2 (R42: PASS_FOR_SCOPE for R41-F01, 1 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| LIPSYNC-001-R42-F01: no test caught `upspeak=False` where `make_track` or `nemo_references` call `timeline` | Minor | Fixed. `test_a_nemo_question_clip_and_its_references_carry_the_rising_mora` checks the track and every reference. Each revert fails it (checked on temporary edits, file restored). |

**LIPSYNC-001 is complete.** Tests: 324 Python and 163 JavaScript pass.
