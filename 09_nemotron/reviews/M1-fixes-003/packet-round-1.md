# Review packet — M1-fixes-003 round 1

## Identity

- **Checkpoint:** `M1-fixes-003`, round 1. Focused route: implementation
  review plus fix verification.
- **Created:** 2026-11-22, Asia/Tokyo.
- **Reviewer ID and output:** `R08`,
  `reviews/M1-fixes-003/goldfish-review-R08-round-1.md`.
- **Goal version and sections:** `goal.md` v0.3, §§5–7, 9 and 12.
- **Dispositions, mechanisms, reverts and design notes:**
  [resolution.md](resolution.md).
- **Scope:**
  - R07-F01..F04, from
    `reviews/M1-avatar-002/goldfish-fix-verification-R07-round-3.md`;
  - CAP-1..3, defects in `check_audio.py`'s microphone check;
  - ACO-1, the new `--acoustic-onset` measurement;
  - the hardware evidence record `validation/hardware_2026-11-22.md`.

## Readiness questions

1. Are R07-F01..F04 fixed by the stated mechanisms? Do the guarding tests fail
   on revert?
2. Does the stall latch (R07-F02) introduce a new problem? In particular:
   - a clip published as stalled when it is not;
   - a latch that survives a new clip;
   - an effect on `run_commit_probe`, the probe loop or `audible_end`.
3. Is CAP-1..3 fixed? Is the new INCONCLUSIVE status handled consistently in
   `verdict()` and in the printed output?
4. Is ACO-1 sound as a measurement? Check:
   - the sample↔time mapping;
   - the noise and search windows;
   - the sustain test;
   - the suspect rule.

   Does it overstate what it measures? Could it report a PASS distribution
   that is wrong?
5. Does `validation/hardware_2026-11-22.md`, or the D5/D10 additions, claim
   more than the JSON reports support? Check each figure against the JSON
   files.

## Snapshot identity

- **Repository:** `C:/Users/suraj/Downloads/Tanuki`, branch `main`.
- **Base commit:** `dfd4b5c`, the developer's commit, made at 14:04 on
  2026-11-22, **partway through this round**. It contains:
  - the R07-reviewed snapshot and its records;
  - **plus this round's first two edits:**
    - the R07-F03 change to `src/clock-adapter.js`;
    - the two new tests at the end of `tests/test_clock_adapter.mjs`.
- **This round's whole change is therefore:**
  - `git diff dfd4b5c -- 09_nemotron`;
  - plus the untracked files below;
  - plus, for those two JS files, their difference from the round-3 snapshot
    (`reviews/M1-avatar-002/packet-round-3.md` digests `9aeb7bfd…` and
    `89420162…`). That difference is exactly:
    - in `src/clock-adapter.js`, the `const newer = …` block in `accept()`,
      marked `R07-F03`, which replaced the single
      `if (this.generation !== null && g > this.generation)` condition;
    - the last two tests in `tests/test_clock_adapter.mjs`, from
      `the controller's stall reason, read from audio_io.py` to the end of
      the file.

    `git diff 2b1a6a2 dfd4b5c -- 09_nemotron/src/clock-adapter.js` shows
    round 3 and F03 together. The F03 hunk is the one carrying the `R07-F03`
    comment.
- **`git status --porcelain`** from the repository root, at packet assembly,
  before this packet's directory and the status, index and resolution edits
  were written:

  ```text
   M 09_nemotron/README.md
   M 09_nemotron/audio_io.py
   M 09_nemotron/decisions.md
   M 09_nemotron/preflight.py
   M 09_nemotron/tests/test_audio_io.py
   M 09_nemotron/tests/test_preflight.py
   M 09_nemotron/tools/check_audio.py
   M 09_nemotron/validation/avatar_clock.md
  ?? 09_nemotron/tests/test_check_audio.py
  ?? 09_nemotron/validation/hardware_2026-11-22.md
  ?? 09_nemotron/validation/hardware_2026-11-22/
  ```

- **Edits after assembly:** `reviews/M1-fixes-003/`,
  `reviews/INDEX.md`, `DEVELOPMENT_STATUS.md` and the open-Minors note in
  `reviews/M1-avatar-002/resolution.md`. None of them is a target. **The
  digests are the authority.**
- **`src/clock-adapter.js` and `tests/test_clock_adapter.mjs`** do not show
  as modified, because this round's edits to them are inside `dfd4b5c` (see
  above). `git diff dfd4b5c` on them is empty.
- **All digests are of working-tree files.** `core.autocrlf` is `true`, so
  they are CRLF, and they differ from the LF blob hashes `git show` would
  give.

| Path | Change | SHA-256 |
|---|---|---|
| `audio_io.py` | stall latch; docstrings (F01, F02, F04); comment (F04a) | `b742800b08292bd2d2e823d6c62b01eeadafff79c8dac06cca3b92b15a73914d` |
| `src/clock-adapter.js` | F03 supersede before the first snapshot | `ff59fdc7b19f67e83f992d1f42541b177b97e19b8bdc7c34207e2d53c9a03886` |
| `preflight.py` | `output_stall_bound` check, `ADAPTER_STALE_AFTER_MS` | `70b50a69c3ac3feb9f024f2dcd0dc46d1d7a8cd1e7416a004a4a3fd9570b0ce9` |
| `tools/check_audio.py` | CAP-1..3, `verdict()`, ACO-1 | `3aab53ea2de370dc97540035013db3b30ccd9f7df7f81a1f70fda8c5d359458c` |
| `tests/test_audio_io.py` | +3 tests (74) | `f3db0a9241fdbe44b370f9a40bc372341aeb35bedf7c4ba968b277fff4c9a155` |
| `tests/test_preflight.py` | +3 tests (40) | `1e6391589ad14a739856ff784e5e6db87317f7a1922b7298cd87fc95fed58b6f` |
| `tests/test_check_audio.py` | new, 17 tests | `be6c3d9b29c5286026f194d8938d07b19d612978b2869c8953e36b55cbb9baf5` |
| `tests/test_clock_adapter.mjs` | +2 tests (34) | `c8a7b3660202b9d12f457ea2fdca8277796c01eec71f2f0982f698dda407f911` |
| `decisions.md` | D5 acoustic and per-host-API bound; D10 latch and F03 | `6efeb32575fb285e75a959f7302ccea7bf45e3c64fdb17468580b54bcf14a76b` |
| `validation/avatar_clock.md` | stall wording, new rows, limitations, 247 total | `9efc99fbaee7dde41cd776763d8e73359ea412b5b3af2e5e2914c389e1ce65e0` |
| `validation/hardware_2026-11-22.md` | new evidence record | `7f9b080e038ddd7051a7eca314849a21358a922bacba7b1c515fd0b63d57a52a` |
| `README.md` | counts; hardware facts | `a8586e98caebc9fcdedc611dd2df4810626233990c6929013ab18c96de0f8650` |
| `timing.py` | unchanged | `872a4d871e5e95d3739c537c476b2653d02ea15ed6dec36d27e6bcab448e60f4` |
| `tests/test_timing.py` | unchanged (77) | `d62b853ebc10dd6a70e93952fab0279b4826b790b7b54def2011241fcda4eb7c` |
| `tests/fixtures/position_trace.json` | unchanged | `b5797c7aebbf2913bde0a540c93f08a4339c216bf9d0f2478323e06ede0943ae` |
| `tools/make_position_trace.py` | unchanged | `49191371b7ce53a1f1018fa8c75728594232a42cf58a265c32cf87b1601cf0d1` |
| `tools/verify_snapshot.py` | unchanged | `0b554c303ccb1388d8659796bd369e8aeef6577037b1de3fbe50b99beb61b44a` |
| `src/tanuki-lipsync.js` | baseline, unmodified | `98e9a9a91cde2f4fe12d66784fa78cb4e0ecffe23b8e051d7c3d04a5aa1f5b32` |

**Evidence JSON files** in `validation/hardware_2026-11-22/`. These are
reports only; no audio was kept.

| File | SHA-256 |
|---|---|
| `acoustic_mme_run1.json` | `b15a824d61a250ae86de3addf4fd028d8c6a55e5e8ad33578df30084ff8ac9ba` |
| `acoustic_mme_run2.json` | `79faa5e16ef8d572bf3162b79b08d57ddaa9215761613e76970bde5bf314cc2d` |
| `acoustic_wasapi_run1.json` | `c789cc8074e55e391cf6b6945b1a3a8d21b6fc2d5a736d98b7278b21a77f0113` |
| `acoustic_wasapi_run2.json` | `99d3cf9658053f7be03d39313ea121cf06df8380761c949fa5264274c641441b` |
| `earbuds_commit_mme.json` | `3d5cc8931b0c6b7c9da7053e49b292f6d83e67df3a72c0ec29a69cbf072fa05b` |
| `earbuds_commit_wasapi.json` | `9bd1c8ac6d1d87c6bb43a43ebbb7258e53b88769ad89374b4b121ffcf3b40224` |
| `earbuds_preflight_mme.json` | `06477f22a83dfa74da2f0c8eca7568f54b4734c5bc1fd7c6eb627afe0bd7f265` |
| `earbuds_preflight_wasapi.json` | `31ddd7c5eb1ebdb6f39d741761513483d27893207455879a7840359604aab2f5` |
| `earbuds_survey.json` | `f2ed72fe35a21148107e13c7989e43c3dbd0e37d7f4d25966ebedd3d2f177fc9` |
| `mic_capture_mme_2s_oldtool.json` | `cb0623aeddbcdb8daa771e9e854ce9e73456287f26deae25c53b4b506a537d44` |
| `mic_capture_wasapi_12s.json` | `af4a706bbf458394c12a674b9a058701f1af3f265352164a05edfdfdeddcc751` |
| `mic_capture_wasapi_2s_oldtool.json` | `11fb9663d39c2f91c34070aae05d6708f7185d8e3df35f52525a280366e2c1c9` |
| `speaker_playback_commit_mme.json` | `9d7f7b475516ca2266f1f6c0cbc0fe7576e72e87ec5ecb3769e77b07e8b0c979` |
| `speaker_playback_commit_wasapi.json` | `480622554e985397f6c5a4a421d1b294e7dc8505a69e8e3df0e37957dc24284f` |

## Acceptance checks and actual evidence

- **Environment:** Windows 11 Education 10.0.26300 x64, Python 3.13.9,
  numpy 2.3.5, Node v24.14.0.
- **Where:** from `09_nemotron`, on 2026-11-22.

| Requirement | Check | Status | Result |
|---|---|---|---|
| Python regression | `python -m unittest discover -s tests -p "test_*.py"` | PASS | **213 OK** (77 + 74 + 40 + 17 + 5) |
| JS adapter | `node --test tests/test_clock_adapter.mjs` | PASS | **34 pass, 0 fail** |
| Tests fail on revert | 15 scratch reverts, listed in `resolution.md` | PASS | each fails |
| Snapshot provenance | `python tools/verify_snapshot.py --baseline` | PASS | 23/23, exit 0 |
| Tool honesty, no flags | `python tools/check_audio.py` | PASS | 8 PASS, 3 NOT_RUN, `INCOMPLETE` |
| Real-device probe path | runs 1–7 in the hardware record | PASS | 120/120 committed, 0 early |
| Acoustic onset | runs 13–14 | **measured** | WASAPI p95 114.9 ms; distribution INCONCLUSIVE because the capture is not continuous |
| Mic capture continuity on WASAPI | run 12 | **FAIL** | HW-1, open |
| Stall bound under real jitter | — | **NOT_RUN** | the tools never poll `position()` |
| Bench page, visual sync, real transport | — | **NOT_RUN** | — |

## Reviewer permissions

You may only inspect, read and run commands. From `09_nemotron`, these
commands are allowed:

```text
python -m unittest discover -s tests -p "test_*.py"
node --test tests/test_clock_adapter.mjs
python tools/check_audio.py
python tools/verify_snapshot.py --baseline
git status --porcelain
git diff dfd4b5c -- 09_nemotron
```

- Set `PYTHONPYCACHEPREFIX` to your own scratch directory.
- Run revert experiments only on a copy in your own scratch directory.
- **Do not** open any audio device:
  - no `preflight.py`;
  - no `check_audio.py` with a device flag (`--playback`, `--commit-trials`,
    `--survey`, `--duplex`, `--acoustic-onset`);
  - no `make_position_trace.py`.
- Write nothing inside `09_nemotron` except your report.

## Still deferred, unchanged

- C12, C16 and C18 remain deferred to M3.
- The research-owned decisions in `goal.md` §14 are unchanged.
- The 100 ms onset target remains a proposal.
