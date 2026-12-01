# Review packet — M0-platform-004

## Identity

- **Checkpoint:** `M0-platform-004`, round 1.
- **Created:** 2026-11-22, Asia/Tokyo.
- **Reviewer ID and output:** `R11`,
  `reviews/M0-platform-004/goldfish-review-R11-round-1.md`.
- **Base commit:** `dfd4b5c`. Everything since then is uncommitted, including
  the complete `M1-fixes-003` checkpoint. The digests below are the
  authority. They are of the working-tree files, with whatever line endings
  are on disk.

## Scope A — platform specification change (documentation review)

On 2026-11-22 the developer changed the platform. The experiment now runs in
Safari on the participant's iPad, and a local server on the room network
serves the site, stores the recordings and relays the researcher's controls
from a second device. The output is a loudspeaker, with no headphones.

The developer chose this from options the coordinator offered:

- **Hosting.** Offered: "all on the iPad", "local server, iPad as screen" and
  "online website". Chosen: **"local server, iPad as screen"**, which was
  described as: *"A laptop/PC on the same room network serves the site. The
  iPad's browser plays, records and times, then uploads recordings to that
  machine. Needs HTTPS on the local network."*
- **Researcher control.** Offered: a second device or a hidden mode on the
  same iPad. Chosen: **second device**.
- **Headphones.** The developer ruled them out: older adults may not accept
  anything worn.

Targets: `goal.md` 0.4 and `decisions.md` D11. `DEVELOPMENT_STATUS.md` is
supporting.

Readiness questions:

1. Does `goal.md` 0.4 record the developer's choice faithfully, without
   adding decisions the developer did not make? Check especially that the
   timing stays on the iPad, as chosen.
2. Is it internally consistent? Look for leftover 0.3 statements that now
   contradict it: native PC audio, loopback-only binding, a PC-owned clock,
   the WASAPI path, and the network snapshot transport to the renderer.
3. Does it overstate anything? In particular:
   - claims about Safari or iPadOS behaviour presented as fact rather than as
     things M1 must test;
   - claims that PC evidence transfers to the iPad.
4. Are the research-owned gates preserved? Look for a weakened acceptance
   criterion, and check that the new data flow is added to §14 rather than
   assumed acceptable.
5. Does D11 fairly state what carries over from D1–D10 and what does not?

## Scope B — R10-F01 and R10-F02 fixes (code)

| ID | Fix | Guarding tests |
|---|---|---|
| R10-F01 | `early_commits` is counted over all committed rows before either early return in `acoustic_onset_check`. It fails the target on every path: no detection (a target result now appears only when commits were early), no kept detection (FAIL instead of INCONCLUSIVE), and the distribution path as before | `test_an_early_commit_fails_the_target_when_nothing_is_heard`, `test_an_early_commit_fails_the_target_when_no_detection_is_kept`, `test_no_kept_detection_without_early_commits_is_inconclusive` |
| R10-F02 | `validation/avatar_clock.md`: the "this PC has no input device" gaps row now points at the hardware record. `validation/hardware_2026-11-22.md`: a bullet states the round-3 rules and what they make of runs 13–14 | re-read |

The description of R10-F01 is in `reviews/M1-fixes-003/resolution.md`, round
3, under "Open Minors carried forward".

Readiness questions:

1. Is R10-F01 fixed, and does each guarding test fail when its fix is
   reverted? There are two new reverts:
   - the no-detection branch `if early_commits:` changed to `if False:`;
   - `FAIL if early_commits else INCONCLUSIVE` changed to `INCONCLUSIVE`.
2. Does the refactor change any earlier behaviour? Earlier reviewers passed
   the target text, the early-commit FAIL and the distribution path.
3. Is the R10-F02 wording accurate against the JSON in
   `validation/hardware_2026-11-22/`? This includes the claim that run 14
   (MME) has no device timestamps.

## Snapshot

| Path | Scope | SHA-256 |
|---|---|---|
| `goal.md` | A | `1aef73a81b21a1a2fa170c4e1ab6d43b85a8880fa0999987b1e5b44cd0e9b661` |
| `decisions.md` | A | `23648a8b73e79b70dcd4dd354e3fa088159e3b501724414fd2c4b7e21d8ed048` |
| `DEVELOPMENT_STATUS.md` | A, supporting | `bd225f1e7d207cadef5334fac2c6228e137972aba6eb35a28085b072bfa408bd` |
| `README.md` | B, test count | `883a6f6124f6b939f1e273795347da7ac464a6fb468ce7228dd5cc95fe9cf774` |
| `tools/check_audio.py` | B | `7ee1c96b0b9fbb72466b09648d7a5ec0626462abf0d9c36688eee265c7e03b34` |
| `tests/test_check_audio.py` | B | `eff62baa010d8ef5a5fc98315aca841bd0d86da3b1ecac50de84161cac3b41fd` |
| `validation/avatar_clock.md` | B | `312f0beb983d8c7649532227d6069af16970ca09f5697a4a7045bfaaeb8a6e56` |
| `validation/hardware_2026-11-22.md` | B | `f6d3bbfd73e4dde3e8ac283f148ea668581a3d1975770b706c946206e35f5569` |

All other files are as in `reviews/M1-fixes-003/packet-round-3.md`.

## Evidence

All checks were run from `09_nemotron` on 2026-11-22. No device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 231 OK |
| `node --test tests/test_clock_adapter.mjs` | PASS | 34 pass |
| 31 scratch reverts (the 29 from `M1-fixes-003` plus 2 for R10-F01) | PASS | every revert makes the suite fail |
| Scope A against an actual iPad | **NOT_RUN** | no iPad has been tested; 0.4 is a specification |

## Reviewer permissions

- Inspect, read and run commands only. The allowed commands are the tests
  above, `git` read commands, hashing, and Python or Node in your own scratch
  directory, for example for revert experiments on a copy.
- **Do not open any audio device.**
- Write nothing inside `09_nemotron` except your report at the path above.
- Do not research the web. The main test for a Safari claim is whether the
  spec labels it as something to verify. If you believe a claim is wrong, say
  so and give your confidence.

## Still deferred

- C12, C16 and C18, deferred to M3.
- HW-1 … HW-5: history from the development PC under 0.4.
- Every research-owned decision in `goal.md` §14.
