# Fix-verification packet — M1-avatar-002 round 3 (R06 findings)

**This is a recheck**, and the last iteration `EGM_WORKFLOW.md` §8 allows for
this scope. It carries earlier finding IDs and dispositions.

## Identity

- Checkpoint: `M1-avatar-002`, round 3, focused route, **fix-verification**
- Created: 2026-11-20, Asia/Tokyo
- Reviewer ID and output: `R07`,
  `reviews/M1-avatar-002/goldfish-fix-verification-R07-round-3.md`
- Goal version and sections: `goal.md` v0.3; §5-7, §9, §12
- Under recheck: [R06](goldfish-fix-verification-R06-round-2.md) findings
  `M1-avatar-002-R06-F02` (Major), `F03`, `F04`, `F05` (Minor). R06's report
  is preserved unedited.
- Dispositions, fixes and revert checks: [resolution.md](resolution.md),
  section "Round 2 — R06 fix verification". Rationale: `decisions.md` D10.
- **Scope A (`M1-audio-001`) passed R06 and is complete.** R06-F01 was closed
  with tests only. This review needs only a **narrow regression check** for
  it: that this round's `audio_io.py` changes do not alter
  `run_commit_probe` or the probe loop's behaviour. `preflight.py` and
  `tools/check_audio.py` are byte-identical to the R06 snapshot.

## Readiness question

Are R06-F02 … F05 fixed by the mechanisms described? Would the named tests
fail on revert? Did the fixes introduce anything new, in particular false
stall faults in normal operation or a new path where the mouth is left
parked?

## Snapshot identity

- Repository `C:/Users/suraj/Downloads/Tanuki`, branch `main`.
- Base commit `2b1a6a2` ("changes", by the user). R06 confirmed it records
  exactly the round-2 snapshot it reviewed. **This round's whole change is
  `git diff 2b1a6a2 -- 09_nemotron`.**
- `git status --porcelain` from the repository root, complete and
  unfiltered, at packet assembly:

  ```text
   M 09_nemotron/DEVELOPMENT_STATUS.md
   M 09_nemotron/README.md
   M 09_nemotron/audio_io.py
   M 09_nemotron/decisions.md
   M 09_nemotron/reviews/INDEX.md
   M 09_nemotron/reviews/M1-audio-001/resolution.md
   M 09_nemotron/reviews/M1-avatar-002/resolution.md
   M 09_nemotron/src/clock-adapter.js
   M 09_nemotron/tests/test_audio_io.py
   M 09_nemotron/tests/test_clock_adapter.mjs
   M 09_nemotron/tests/test_preflight.py
   M 09_nemotron/tests/test_snapshot.py
   M 09_nemotron/tools/make_position_trace.py
   M 09_nemotron/tools/verify_snapshot.py
   M 09_nemotron/validation/avatar_clock.md
  ?? 09_nemotron/reviews/M1-avatar-002/goldfish-fix-verification-R06-round-2.md
  ```

  This packet file itself appears as untracked once written. The status,
  index, README and this packet's directory may change during the review
  window. **The digests below are the authority.**

| Path | Change this round | SHA-256 |
|---|---|---|
| `audio_io.py` | stall bound in `position()`; `stop()` keeps a heard clip's audible end; `output_clip_finished` ledger event | `d199512f149f518441ad2ccf4f2fb5dbb27c2ac31a5bb4016e978fb2ebb97262` |
| `src/clock-adapter.js` | `arm({generation})` honours an unseen stated end | `9aeb7bfd64d2772fc66be5a466b72c2b9081fadd79fcb73366e960005333459c` |
| `tools/verify_snapshot.py` | injectable `root` for tests | `0b554c303ccb1388d8659796bd369e8aeef6577037b1de3fbe50b99beb61b44a` |
| `tools/make_position_trace.py` | docstring only | `49191371b7ce53a1f1018fa8c75728594232a42cf58a265c32cf87b1601cf0d1` |
| `tests/test_audio_io.py` | +6 tests (71) | `021cb1f350676753482b3e9b1681f818cab709800f157f35163df8ec3e89c76f` |
| `tests/test_preflight.py` | +2 tests (37) | `bc839bdf3577ecd5980d839558ebaa9f8671fc10c9c74e8b3a61f7aa699e02e5` |
| `tests/test_snapshot.py` | +2 tests (5) | `00edcb8c44c313963a8c5082ac73b5deab96c8e002dac9a34a502bd028e1972a` |
| `tests/test_clock_adapter.mjs` | +2 tests (32) | `89420162e02facd1fb794d62f7f9aa1332186d55ccfa0080a1c7b8619c5e5ef3` |
| `decisions.md` | D10 extended | `f1b87d98d284ceeac3f98baaf01b5fb12acd01ea56edd077a1f0274a5d779de1` |
| `validation/avatar_clock.md` | R06-F05 corrections; new rows and limitations | `44acc1d73163d1b13cdd8dd0db87bebc665a7ea9fd31f93990fa8928cb3e343d` |
| `reviews/M1-avatar-002/resolution.md` | round-2 section | `e893e364d2dfa86c69dceee1ab533433507efaf9e3d0a3f346e73c204dd63a2d` |
| `reviews/M1-audio-001/resolution.md` | outcome section | `388c341f19f15026fe1b83080391a57a0f883319a4d575ad3f4cab848bc5dd7c` |
| `timing.py` | unchanged | `872a4d871e5e95d3739c537c476b2653d02ea15ed6dec36d27e6bcab448e60f4` |
| `preflight.py` | unchanged | `a3d113b4945dcf3fce81ff9cc42842f0786965cce996ce1587a53f1497f9d8c7` |
| `tools/check_audio.py` | unchanged | `f3d683f044f24a0401faa0c636fab36904df4d53dff493e926a0762549831ad1` |
| `tools/avatar_clock_check.html` | unchanged, **NOT RUN** | `19a25ffa4ca8d9580e5f4c6579a7466f0817ee7d9cd4e5a453ccc6afe9d2c1ca` |
| `tests/test_timing.py` | unchanged (77) | `d62b853ebc10dd6a70e93952fab0279b4826b790b7b54def2011241fcda4eb7c` |
| `tests/fixtures/position_trace.json` | unchanged | `b5797c7aebbf2913bde0a540c93f08a4339c216bf9d0f2478323e06ede0943ae` |
| `asset-provenance.json` | unchanged | `a42d4ec30d6bca5fc80917c53f5738d3cf5e374f721db8a6ede73876c864575b` |
| `config/experiment.json` | unchanged | `a1f3b16aceb0139b0e4fbbf7a84efad4913f34d3abd06788ee7fb15efe6c4bce` |
| `src/tanuki-lipsync.js` | baseline, unmodified | `98e9a9a91cde2f4fe12d66784fa78cb4e0ecffe23b8e051d7c3d04a5aa1f5b32` |

The other four renderer sources (`src/body.js`, `bands.js`, `formants.js`,
`quality.js`) and the `validation/*.json` evidence files are unchanged from
the round-2 packet's digests.

## Acceptance checks and actual evidence

Environment: Windows 11 Education 10.0.26300 x64, Python 3.13.9, numpy 2.3.5,
Node v24.14.0, from `09_nemotron`, 2026-11-20. No device was opened.

| Requirement | Check | Status | Result |
|---|---|---|---|
| Python regression | `python -m unittest discover -s tests -p "test_*.py"` | PASS | **190 OK** (77 + 71 + 37 + 5) |
| JS adapter | `node --test tests/test_clock_adapter.mjs` | PASS | **32 pass, 0 fail** |
| Tests fail on revert | scratch reverts listed in `resolution.md` round 2, including R06's A5, A6, B16, B17 | PASS | each fails |
| Fixture still matches the controller | fixture-guard test | PASS | unchanged fixture |
| Snapshot provenance | `python tools/verify_snapshot.py --baseline` | PASS | 23/23, exit 0 |
| Tool honesty | `python tools/check_audio.py` | PASS | 8 PASS, 2 NOT_RUN, `INCOMPLETE` |
| Real-device `preflight.py` / `check_audio.py --commit-trials` | — | **NOT_RUN** | plays a tone; PC reached over TeamViewer |
| Stall bound on real hardware (false positives under real jitter) | — | **NOT_RUN** | fake backend only |
| Bench page, visual and acoustic sync, real transport, real frame loop | — | **NOT_RUN** | as before |
| Microphone capture | — | **BLOCKED** | no default input device |

Failed attempts this round: the ledger test first used a non-existent
`ledger.events` attribute; the API is `TimingLedger.of_kind`.

## Reviewer permissions

Same as round 2:

- Read-only inspection, plus these commands from `09_nemotron`:

  ```text
  python -m unittest discover -s tests -p "test_*.py"
  node --test tests/test_clock_adapter.mjs
  python tools/check_audio.py
  python tools/verify_snapshot.py --baseline
  git status --porcelain
  git diff 2b1a6a2 -- 09_nemotron
  ```

  Set `PYTHONPYCACHEPREFIX` to your own scratch directory.
- Revert experiments only on a copy in your own scratch directory.
- **Do not** run `preflight.py`, `make_position_trace.py`, or
  `check_audio.py` with any device flag. Write nothing inside `09_nemotron`
  except your report.

## Questions this review should answer

1. Is R06-F02 fixed? Answer each of these:
   - Is there still any path where a loaded clip is published as playing
     while its audio clock has stopped?
   - Is the bound (max of 4 blocks, 2× reported latency, 50 ms) sound against
     ordinary callback jitter, a slow first callback after `play()`, and the
     tail?
   - Is the fault recorded once per clip, as fatal, and is it honest?
   - What happens if callbacks resume after a stall was published?
2. Is R06-F03 fixed without reopening R05-F05? A late stop from a *previous*
   clip must still be refused after `arm()`, and an idle snapshot with no
   reason must still be ignored.
3. Is R06-F04 fixed? Check that the audible end survives a stop that cuts
   nothing, is cleared by one that cuts a clip or its tail, and is ledgered
   with an honest `method`.
4. Are R06-F05's four corrections accurate? Does anything in
   `validation/avatar_clock.md`, D10 or `resolution.md` overstate what was
   executed?
5. Scope A regression only: is `run_commit_probe`'s behaviour unchanged by
   this round's `audio_io.py` edits? In particular, could the stall bound or
   the `stop()` change affect the probe loop?

## Still deferred, unchanged

C12, C16 and C18 are deferred to M3 with the developer as owner. Two
relationships are recorded but not enforced, for M3/M4's transport design:
snapshot cadence to `staleAfterMs`, and `stall_bound_s` to `staleAfterMs`.
The research-owned decisions in `goal.md` §14 are unchanged.
