# Goldfish review — LIPSYNC-001 / fix-verification / R42 / round 2

## Provenance and scope

- **Fresh context:** yes. I was launched as a fresh subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `reviews/LIPSYNC-001/packet-round-2.md`, R41's round-1 report and `resolution.md`, then the files below.
- **Snapshot:** I checked all eight SHA-256 digests in `resolution.md` with `sha256sum` before starting. All match: `lipsync_timing.py`, `voices.py`, `tools/check_lipsync_timing.py`, `tools/experiment_server.py`, `tests/test_lipsync_timing.py`, `tests/test_voices.py`, `tests/test_experiment_server.py` and `validation/lipsync_timing.md`. The base is commit `f5b360b` plus working-tree changes. This review covers the hashed files, not the commit. Status: unchanged.
- **Stage/lenses:** fix verification of R41-F01 (Major) in depth, and a brief check of F02–F05, as the packet sets out. I did not reopen other round-1 items.
- **Files inspected:**
  - `lipsync_timing.py` (all of it);
  - `voices.py` (`nemo_references`, `make_track`, `verify_track`, `synthesize`);
  - `tools/check_lipsync_timing.py`;
  - `tools/experiment_server.py` `check_stimuli`;
  - the new tests in `tests/test_lipsync_timing.py`, `tests/test_voices.py` and `tests/test_experiment_server.py`;
  - `validation/lipsync_timing.md`.
- **Executed.** Scratch folder: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r42`. Scripts `t1.py`–`t6.py`, `mem.py` and `mutate.py`, with outputs `t1.out`–`t4.out` and `mut.out`.
  - I ran live Nemo (50121, v0.26.0) and AivisSpeech (10101, v1.2.0) queries and syntheses. All audio was decoded in memory only, and nothing was played.
  - I ran mutation tests on a scratch copy of the project (`r42/mut`), never on the repository. Each mutation ran `pytest tests/test_lipsync_timing.py tests/test_voices.py tests/test_experiment_server.py`. Unmutated, the copy passed 54/54. After each run, the mutated file was restored and checked with `cmp` against the repository file.
  - I measured DTW memory with `tracemalloc`.
  - No browser, HTTP server or microphone was used. Every Python process I started has exited. I did not touch the voice engines or `tanuki-data`.
- **NOT_RUN:**
  - the full Python and JS suites (the resolution's 323 / 163 counts were not re-verified);
  - a full rerun of `tools/check_lipsync_timing.py` (the 50-clip figures were not reproduced);
  - an iPad check.

## My understanding

A Nemo clip's lip-sync track should be read from the clip's audio query. The one thing the query leaves out is the rising mora VOICEVOX inserts at a 「？」. That mora repeats the last vowel for 0.15 s, scaled by speed, before any pause. It is inserted only when the phrase is interrogative and its last mora is voiced. `timeline` now inserts the same mora, so every later mora lands where it is heard. The AivisSpeech route times three Nemo reference syntheses with the same `timeline`, so the references should still match their own audio. The Minor fixes do four things:
- give each `verify_track` rule a test that fails without it;
- make the DTW use n×m float32 memory;
- make an alignment failure fall back to the labelled estimate;
- make `check_stimuli` refuse study sets whose tracks are not phoneme-timed.

## F01 verification (in depth)

**1. The rule matches the engine exactly.** `t1.py` covered:
- 4 Nemo voices (女声2, 女声5, 男声1, and the reference voice 女声1);
- 11 texts;
- speeds ×1.0, ×0.9 and ×1.2;
- 132 clips in total.

For each clip, the script wrote the rising mora explicitly into the query (last vowel, 0.15 s, pitch +0.3), under the same conditions `timeline` uses. It synthesised that query with `enable_interrogative_upspeak=false` and compared the result with the engine's own upspeak synthesis. The two were **identical in length with r = 1.0000 in all 132 cases**. `t6.py` confirms `np.allclose` sample identity. The engine therefore does exactly what `timeline` models. The texts covered these cases:
- a single question;
- a question followed by more speech;
- two questions in one line, and four (`なに？だれ？どこ？いつ？`);
- questions before 「、」 pauses (`ほんとう？、それで？、いいの？`);
- endings in ん, ー and っ;
- `ですか？！`;
- the check script's question line.

**2. Audio length against the timeline end.** Measured as audio length minus (timeline end + post):
- with the fix: −43 to +41 ms over all 132 clips;
- without it: +107 to +677 ms, growing with the number of questions (about +600 ms for four questions).

The −43 to +41 ms range is the same as the non-question spread R41 measured.

**3. Pauses after a question.** The silence onsets in the audio sit at −124 to +68 ms from the timeline's 「、」 starts. The usual value is −20 to −60 ms, which is the decay of the vowel under the silence threshold. The offset stays the same after a question, so there is no cumulative drift.

**4. R41's demonstration rerun** (`t6.py`, `voices.synthesize`, Nemo 女声2, R41's text). The shipped track was compared with a truth track built from the explicit-mora query, whose audio is sample-identical to the clip:

| Speed | Before the first 「？」 | After it | Pre-fix timeline, after it | End error, fixed | End error, pre-fix | Timing label | Verify |
|---|---|---|---|---|---|---|---|
| ×1.0 | 0.870 | **0.899** | 0.122 | −47 ms | +253 ms | `engine-phoneme-timing` | ok |
| ×0.9 | 0.883 | **0.913** | 0.120 | −23 ms | +311 ms | `engine-phoneme-timing` | ok |

R41 measured 0.136 after the 「？」. Agreement after the question is now the same as before it. Its remaining distance from 1.0 comes from the loudness gate.

**5. Devoiced endings.**
- `ですか？` and `きく？` keep the last mora voiced, as the engine marks them; the devoiced vowel comes earlier.
- `あっ？` (cl, pitch 0): the engine adds no mora, and neither does `timeline`. The end error is identical with and without the fix.
- A query with the last vowel forced to devoiced `A` and pitch 0: the engine adds nothing, with upspeak on or off (both −7 ms), and `timeline` adds nothing either.

**6. Would a revert be caught?** These mutations each fail `test_a_question_gets_the_rising_mora_that_the_engine_adds`:
- the default set to `upspeak=False` (M1);
- the block disabled (M2);
- the pitch condition dropped (M3).

A change at the call site of the Nemo route is not caught (M4): see F01 below.

**7. Did the fix add a defect on the AivisSpeech route?** No (`t2.py`, `t3.py`).
- AivisSpeech 1.2.0 never sets `is_interrogative`. I tried fumifumi, morioki and まお on 7 question texts. All came back `false`. AivisSpeech writes 「？」 as an in-phrase mora (`text "?"`, `vowel "pau"`, length 0). So the upspeak rule never fires for today's AivisSpeech queries, and the reference route behaves exactly as before.
- Reference mora counts were equal across the three reference voices in all 21 cases.
- With `is_interrogative` forced on (simulating a future engine), counts were still equal across the three voices, and each reference's timeline end matched its own audio within −29 to +28 ms. The references stay consistent in either case.
- End to end, `voices.synthesize` on fumifumi and morioki with a two-question line gave `reference-aligned`, verify ok (r = 0.52 / 0.87, lag 0 / 10 ms).

## Brief checks F02–F05

- **F02, `verify_track`.**
  - The tests: reverting the 0.05 margin (M6) and the 0.35 threshold (M7) each fail `test_the_track_check_rules_each_catch_their_case`.
  - Live (`t4.py`), on Nemo 女声2, fumifumi and まお, each on S01 and the question line: own tracks pass (r 0.44–0.88). Shifts of +50, +80, +120, +200, −80 and −150 ms all fail, through out-of-step or weak correlation.
  - fumifumi's own S01 track (r = 0.435) is still close to the 0.35 threshold, as R41 noted. This is not a new defect.
- **F03, DTW.**
  - Memory: `tracemalloc` peak 0.03 / 0.11 / **0.43 GB** at 1500 / 3000 / 6000 frames, taking 0.3 / 0.8 / 2.6 s. R41 extrapolated about 15 GB at 6000.
  - The brute-force cost test passes.
  - Removing the `synthesize` fallback (M8) fails `test_a_failed_alignment_falls_back_to_the_labelled_estimate`. The fallback re-raises when there were no references, so a silent clip still errors as before.
- **F04, the record.** "−33 to +59 ms at ×1.0" agrees with R41. My question runs fall in the same range.
- **F05, `check_stimuli`.**
  - The new rule applies to non-synthetic sets with a track, and a missing track is still reported separately.
  - Disabling the rule fails `test_rendered_clips_must_be_phoneme_timed`.

## Findings

### LIPSYNC-001-R42-F01 — Minor — no test covers a question on the Nemo route as `make_track` and `nemo_references` actually call it

- **Location:**
  - `voices.py` line 272, `lt.timeline(query)` in `make_track`;
  - line 252, `lt.timeline(ref)` in `nemo_references`;
  - `tests/test_lipsync_timing.py` `TrackSourceTest`.
- **Requirement:** the resolution says a revert of the F01 fix would be caught (packet item 1, third question).
- **Evidence:** in mutation M4 (`r42/mutate.py`), changing line 272 to `lt.timeline(query, upspeak=False)` leaves all 54 tests passing. The same holds for line 252 (M5). The F01 test covers only `timeline` itself, and the `make_track` tests use a query with no interrogative phrase.
- **Failure scenario:** someone later passes `upspeak=False` at the call site, for example while adding an option to switch upspeak off in synthesis. Every Nemo question clip again gets a track that is a mora late after the 「？」, labelled `engine-phoneme-timing`, and `verify_track` still passes it (as R41 showed). Nothing in the suite fails.
  - M5 alone has no effect today, because AivisSpeech never marks phrases interrogative (see 7 above).
- **Proposed fix:**
  - In `test_engine_lengths_are_used_when_the_engine_gives_them`, or in a sibling test, make one phrase `is_interrogative` with a voiced pitch. Assert that `track["moras"]` includes the `ー` and that the vowel after it opens after the rising mora.
  - Optionally have the `FakeNemo` reference test check the same for `nemo_references`.
- **Verification:** repeat M4 (and M5). Each must fail a test.
- **Scope blocked:** none.

No other actionable findings within the reviewed scope.

## Open research decisions / evidence gaps

- The resolution's "within 6–24 ms on three test sentences" is accurate for its sample. Over 132 clips the range is −43 to +41 ms. The record could quote the wider range, but this is not a defect.
- The record does not say that AivisSpeech writes 「？」 as a zero-length `pau` mora and never sets `is_interrogative`. That means the F01 fix does not change the AivisSpeech route, and any rise AivisSpeech itself puts on a question is left to the DTW. This is unmeasured, like the rest of AivisSpeech accuracy, and it gates the same claim R41 named.
- Carried over from round 1, unchanged: AivisSpeech accuracy has no ground truth, and the appearance on the iPad has not been judged.

## Verdict

**PASS_FOR_SCOPE.**

- **F01 is fixed.** The rule reproduces the engine's upspeak sample for sample in every case tried: single and multiple questions, a question before a pause, ん, ー and っ endings, devoiced endings, and three speeds. The track after a 「？」 now agrees as well as before it, and the change does not alter or break the AivisSpeech reference route.
- **F02–F05 are fixed** as claimed, and each has a test that fails on revert.
- **One new Minor (R42-F01):** a test gap at the call sites. It can be fixed without re-review, under the lighter cadence.

This verdict does not cover:
- the full Python and JavaScript suites;
- a rerun of the 50-clip measurement;
- AivisSpeech accuracy;
- the iPad appearance;
- any round-1 item outside the packet's scope;
- any edit after the hashed snapshot.
