# Fix-verification packet — M1-fixes-003 round 2 (R08 findings)

## Identity

- **Checkpoint:** `M1-fixes-003`, round 2, fix verification.
- **Iteration:** 2 of the 3 that `EGM_WORKFLOW.md` §8 allows.
- **Created:** 2026-11-22, Asia/Tokyo.
- **Reviewer ID and output:** `R09`,
  `reviews/M1-fixes-003/goldfish-fix-verification-R09-round-2.md`.
- **Under recheck:** [R08](goldfish-review-R08-round-1.md) findings
  `M1-fixes-003-R08-F01` (Major) and `F02`…`F06` (Minor). R08's report is
  preserved unedited.
- **Dispositions, mechanisms and revert checks:**
  [resolution.md](resolution.md), section "Round 1 — R08".
- **Already passed in R08, needing only a regression check:**
  - R07-F01..F04;
  - CAP-1..3.

  This round touched `audio_io.py` only in a docstring, the R08-F05
  contract text. It touched `tools/check_audio.py` only in
  `acoustic_onset_check`, `detect_onset`'s docstring and line wrap, the
  module constants, and the mixed-basis wording in `_capture_verdict`.

## Readiness questions

1. Are R08-F01…F06 fixed by the stated mechanisms? Does each guarding test
   fail on revert?
2. Do the new rules have holes of their own? In particular, check:
   - the `before_commit` and `at_window_start` suspect rules;
   - the one-sided early-outlier rule;
   - the shortfall rule;
   - the target gate;
   - whether moving the noise window earlier (−120…−55 ms) can catch the
     previous click's tail.
3. Do the corrected passages in these files match the JSON files in
   `validation/hardware_2026-11-22/`, without new overstatement?
   - `validation/hardware_2026-11-22.md`;
   - D5;
   - `validation/avatar_clock.md`;
   - `README.md`;
   - `DEVELOPMENT_STATUS.md`.
4. Regression check only: did anything this round change behaviour of the
   R07 or CAP items?

## Snapshot identity

- **Repository:** `C:/Users/suraj/Downloads/Tanuki`, branch `main`.
- **Base commit:** `dfd4b5c`, as in round 1. Its contents are described in
  `packet-round-1.md`: it already holds the R07-F03 adapter edit and its two
  JS tests.
- **This round's change:** the difference between the round-1 packet
  digests and the digests below. **The digests are the authority.**
- **`git status --porcelain`** from the repository root, at assembly:

  ```text
   M 09_nemotron/DEVELOPMENT_STATUS.md
   M 09_nemotron/README.md
   M 09_nemotron/audio_io.py
   M 09_nemotron/decisions.md
   M 09_nemotron/preflight.py
   M 09_nemotron/reviews/INDEX.md
   M 09_nemotron/reviews/M1-avatar-002/resolution.md
   M 09_nemotron/tests/test_audio_io.py
   M 09_nemotron/tests/test_preflight.py
   M 09_nemotron/tools/check_audio.py
   M 09_nemotron/validation/avatar_clock.md
  ?? 09_nemotron/reviews/M1-fixes-003/
  ?? 09_nemotron/tests/test_check_audio.py
  ?? 09_nemotron/validation/hardware_2026-11-22.md
  ?? 09_nemotron/validation/hardware_2026-11-22/
  ```

- **Digests:** all are of working-tree files. `core.autocrlf` is `true`, so
  the files are CRLF.

| Path | Change this round | SHA-256 |
|---|---|---|
| `tools/check_audio.py` | F01, F02, F03, F06 cosmetic | `1a761b37d0d0044a2d638bb2e7ef2315b9da365da07e12b1b95a468397572868` |
| `tests/test_check_audio.py` | +7 tests (24) | `6af6df2e8ac84454e25b67d86330613fe6279eedab57d361b4e83a53f3f9da29` |
| `audio_io.py` | F05 docstring only | `80cd35f639c1504a58654ac73f631ded0844a6267ae116c9f32fa26bd0c3be22` |
| `tests/test_audio_io.py` | +1 test (75), F05 | `8f3bf9d45397c555c8ccd34e86afb0e13730e21ba342435425a0a1a96c846119` |
| `decisions.md` | F04 (D5), F05 (D10) | `840aa08819d8805f12f7fa1b6760db92ff1595a4f0c9c8959b60806ecb3c41f0` |
| `validation/hardware_2026-11-22.md` | F04 | `e80b14d5b03d260779172889fa581d094211877b6ae744f89e36d4b73cad3914` |
| `validation/avatar_clock.md` | F04(c), counts | `d467634555ce34f3bb445128b55beaec009b2a116195c21afcfc56c603885b05` |
| `README.md` | F04(a), counts | `6f06e13b920b2d43cb2f8f0e6a1a8471097968f395f73fdb6a878c203b3c2fc9` |
| `preflight.py` | unchanged since round 1 | `70b50a69c3ac3feb9f024f2dcd0dc46d1d7a8cd1e7416a004a4a3fd9570b0ce9` |
| `tests/test_preflight.py` | unchanged since round 1 | `1e6391589ad14a739856ff784e5e6db87317f7a1922b7298cd87fc95fed58b6f` |
| `src/clock-adapter.js` | unchanged since round 1 | `ff59fdc7b19f67e83f992d1f42541b177b97e19b8bdc7c34207e2d53c9a03886` |
| `tests/test_clock_adapter.mjs` | unchanged since round 1 | `c8a7b3660202b9d12f457ea2fdca8277796c01eec71f2f0982f698dda407f911` |
| `timing.py` | unchanged | `872a4d871e5e95d3739c537c476b2653d02ea15ed6dec36d27e6bcab448e60f4` |

The 14 evidence JSON files are unchanged. Their digests are in
`packet-round-1.md`.

## Acceptance checks and actual evidence

- **Where:** from `09_nemotron`, on 2026-11-22.
- **Environment:** the same as round 1.
- **Devices:** no device was opened this round.

| Requirement | Check | Status | Result |
|---|---|---|---|
| Python regression | `python -m unittest discover -s tests -p "test_*.py"` | PASS | **221 OK** (77 + 75 + 40 + 24 + 5) |
| JS adapter | `node --test tests/test_clock_adapter.mjs` | PASS | **34 pass** |
| Tests fail on revert | 23 scratch reverts (15 from round 1 and 8 new), listed in `resolution.md` | PASS | each fails |
| Snapshot provenance | `python tools/verify_snapshot.py --baseline` | PASS | 23/23 |
| Tool honesty, no flags | `python tools/check_audio.py` | PASS | 8 PASS, 3 NOT_RUN, `INCOMPLETE` |
| ACO-1 re-run on hardware with the round-2 rules | — | **NOT_RUN** | Needs the developer present. Runs 13–14 predate the rules; R08 found them unaffected |

## Reviewer permissions

The same as round 1:

- inspect, read and run commands only;
- the allowed commands are those listed there;
- own scratch only, for any copies or experiments;
- **no audio device of any kind;**
- write nothing inside `09_nemotron` except your report.

## Still deferred

- HW-1…HW-5, in the resolution record.
- C12, C16 and C18, deferred to M3.
- The research-owned decisions in `goal.md` §14.
