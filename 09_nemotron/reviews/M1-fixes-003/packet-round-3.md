# Fix-verification packet — M1-fixes-003 round 3 (R09 findings)

## Identity

- **Checkpoint:** `M1-fixes-003`, round 3, fix verification.
- **Iteration:** **the last** that `EGM_WORKFLOW.md` §8 allows.
- **Created:** 2026-11-22, Asia/Tokyo.
- **Reviewer ID and output:** `R10`,
  `reviews/M1-fixes-003/goldfish-fix-verification-R10-round-3.md`.
- **Under recheck:** [R09](goldfish-fix-verification-R09-round-2.md)
  findings `M1-fixes-003-R09-F01` … `F04`, all Minor.
- **Background:**
  - R09 returned PASS_FOR_SCOPE on round 2.
  - Its report is preserved unedited.
- **Dispositions, mechanisms and reverts:** [resolution.md](resolution.md),
  section "Round 2 — R09".

## Readiness questions

1. Are R09-F01 … F04 fixed by the stated mechanisms, and does each guarding
   test fail on revert?
2. Is the reasoning sound that removed the `early_onsets` target branch?
   That reasoning is: a kept sound before the deadline implies an early
   commit.
3. Do the new rules create a new false FAIL, or a new path to a false PASS?
   The rules are:
   - `before_clip_body`;
   - the early-commit FAIL.

   Check them against the recorded runs 13–14, whose per-trial rows are in
   the JSON.
4. Regression check only: everything R08 and R09 passed.

## Snapshot identity

- **Base commit:** `dfd4b5c`. Rounds 1 and 2 describe it.
- **Digests:** the authority. They are of working-tree files, CRLF.
- **`git status --porcelain` at assembly:** the same 15 lines as in round 2.

| Path | Change this round | SHA-256 |
|---|---|---|
| `tools/check_audio.py` | F01, F02 | `1dee03bb9a742df8535021286a07f600ae0f968289da7c866b0949f13fc84b52` |
| `tests/test_check_audio.py` | +7 tests (31); one reason name updated | `abd1adbcd53e3cfd632d3e3e6bea14ea7cd5054a1b1ebed9ac57107b3e3f6978` |
| `decisions.md` | F04: D5 sentence dated | `279f29f7e973328f0fae6b6d707083e8b417a68693dd197f8378c1a6aafd3e78` |
| `DEVELOPMENT_STATUS.md` | F04: ledger row, gates, Next action; counts | `142661bcc21c48beae482c0d2b021cd40ee62140983c1b32934f2003abab9f9a` |
| `README.md` | counts | `a92e1d024155324cd577078b0940a517b36c6b230b0a596dbb8065f47843190b` |
| `validation/avatar_clock.md` | counts | `268b4696e155e12011aa8bbed51760f47dba580a5e3b5d9aa2c547d2ad3964d8` |
| `audio_io.py` | unchanged since round 2 | `80cd35f639c1504a58654ac73f631ded0844a6267ae116c9f32fa26bd0c3be22` |
| `tests/test_audio_io.py` | unchanged since round 2 | `8f3bf9d45397c555c8ccd34e86afb0e13730e21ba342435425a0a1a96c846119` |
| `validation/hardware_2026-11-22.md` | unchanged since round 2 | `e80b14d5b03d260779172889fa581d094211877b6ae744f89e36d4b73cad3914` |
| `preflight.py` | unchanged since round 1 | `70b50a69c3ac3feb9f024f2dcd0dc46d1d7a8cd1e7416a004a4a3fd9570b0ce9` |
| `src/clock-adapter.js` | unchanged since round 1 | `ff59fdc7b19f67e83f992d1f42541b177b97e19b8bdc7c34207e2d53c9a03886` |

All other digests are as in `packet-round-2.md`, and the evidence JSON files
are as in `packet-round-1.md`.

## Acceptance checks and actual evidence

- **Where:** from `09_nemotron`, on 2026-11-22.
- **Devices:** none were opened.

| Requirement | Check | Status | Result |
|---|---|---|---|
| Python regression | unittest discover | PASS | **228 OK** (77 + 75 + 40 + 31 + 5) |
| JS adapter | `node --test` | PASS | **34 pass** |
| Tests fail on revert | 29 scratch reverts, in `resolution.md` | PASS | each fails |
| Snapshot provenance | `verify_snapshot.py --baseline` | PASS | 23/23 |
| Tool honesty, no flags | `check_audio.py` | PASS | `INCOMPLETE` |
| ACO-1 re-run on hardware with the current rules | — | **NOT_RUN** | needs the developer present |

## Reviewer permissions

These are unchanged from round 1:

- inspect, read and run commands only;
- the allowed commands are those listed there;
- own scratch only, for any copies or experiments;
- **no audio device of any kind;**
- write nothing inside `09_nemotron` except your report.

## Still deferred

- HW-1 … HW-5.
- C12, C16 and C18, deferred to M3.
- The research-owned decisions in `goal.md` §14.
