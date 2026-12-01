# Fix-verification packet — M0-platform-004 round 2 (R11 findings)

## Identity

- **Checkpoint:** `M0-platform-004`, round 2: fix verification.
- **Created:** 2026-11-22, Asia/Tokyo.
- **Reviewer ID and output:** `R12`,
  `reviews/M0-platform-004/goldfish-fix-verification-R12-round-2.md`.
- **Under recheck:** [R11](goldfish-review-R11-round-1.md) findings
  `M0-platform-004-R11-F01` … `F08`.
- **Dispositions and mechanisms:** [resolution.md](resolution.md).
- **Unchanged from round 1:** the scopes, the background and the developer's
  choices, all as given in [packet.md](packet.md).

## Readiness questions

1. Are R11-F01 … F08 fixed by the stated mechanisms?
   - F01: after the change, do §6 and §9 agree on what happens when the
     server connection is lost?
   - F02: is the participant iPad's permission now one consistent
     definition?
2. Did a fix add a new contradiction, an overstatement, or a decision that
   the developer did not make?
   - Read `goal.md` 0.4 in full again for this.
   - The F01 fix chose `FAULT` on connection loss. Check that this follows
     from the existing §6 precedence table and §9's no-unsupervised-trial
     rule, and is not a new policy.
3. Scope B: does the F08 assertion fail under its revert, and are scope B's
   other results unchanged?
4. Regression check only: everything R11 passed.

## Snapshot

Base commit `dfd4b5c`. The digests are of the working-tree files.

| Path | Change this round | SHA-256 |
|---|---|---|
| `goal.md` | F01, F02, F03, F06, F07; the secure-context note | `8bcf86f6d5590baece5a54b8a075e197eff211a71b3ba65697e82d792b6dee8e` |
| `decisions.md` | F04, F05 | `7b28edbfbfbd317b1859d6b18305b914a50f4629d0295e42804dca1192a3010f` |
| `DEVELOPMENT_STATUS.md` | F06; active checkpoint | `e4141ec5dcec02498998f81dbb78a59247e770f36c960eb6a13974bb1821dfe3` |
| `tests/test_check_audio.py` | F08 | `74116910935e65aab1a6c19618323b70edb5f2473d04e92f4fb352a19fd3af11` |
| `tools/check_audio.py` | unchanged since round 1 | `7ee1c96b0b9fbb72466b09648d7a5ec0626462abf0d9c36688eee265c7e03b34` |

All other files are as in `packet.md`.

## Evidence

All checks were run from `09_nemotron` on 2026-11-22. No device was opened.

| Check | Status | Result |
|---|---|---|
| Python unittest discover | PASS | 231 OK |
| `node --test tests/test_clock_adapter.mjs` | PASS | 34 pass |
| 32 scratch reverts, including R11-F08 (`if early_commits:` → `if True:` in the no-detection branch) | PASS | every revert fails |

## Reviewer permissions

Unchanged from `packet.md`:

- inspect, read and run commands only;
- no audio device and no web;
- write nothing inside `09_nemotron` except your report.
