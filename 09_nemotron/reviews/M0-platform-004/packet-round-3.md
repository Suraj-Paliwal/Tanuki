# Fix-verification packet — M0-platform-004 round 3 (R12 findings)

## Identity

- **Checkpoint:** `M0-platform-004`, round 3, fix verification. This is
  **the last** iteration that `EGM_WORKFLOW.md` §8 allows.
- **Created:** 2026-11-22, Asia/Tokyo.
- **Reviewer ID and output:** `R13`,
  `reviews/M0-platform-004/goldfish-fix-verification-R13-round-3.md`.
- **Under recheck:** [R12](goldfish-fix-verification-R12-round-2.md)
  findings `M0-platform-004-R12-F01` … `F04`, all Minor, and R12's two notes.
- **Background:** R12 returned PASS_FOR_SCOPE on both scopes.
- **Dispositions:** [resolution.md](resolution.md), section "Round 2".
- **Scopes and the developer's choices:** as in [packet.md](packet.md).

## Readiness questions

1. Is each of R12-F01 … F04, and each of the two notes, fixed by the stated
   change?
2. Do the new rules create a contradiction elsewhere in `goal.md` 0.4? Check
   these two in particular:
   - the end-of-session upload rule and its "refuse a new session" rule in
     §10;
   - the events-versus-actions rule for the iPad's state reports in §9.
3. Does any fix decide something that is the research director's to decide?
   The connection timeout was added to §14 as open, not set.
4. Regression check only: everything R11 and R12 passed.

## Snapshot

The base commit is `dfd4b5c`. The SHA-256 digests below are of the
working-tree files.

| Path | Change this round | SHA-256 |
|---|---|---|
| `goal.md` | F01 (§14), F02 (§9), F04 (§10), line 3 | `d0504f70d5440db1155bf8c3355eeba806eb0a2fac5a2d4d9c19f46c05e2b392` |
| `decisions.md` | F03 (D11), D4 row merged | `f760964fef6ec77907135678f236d7123a605eb450649161b46e2e3eea518913` |
| `DEVELOPMENT_STATUS.md` | active checkpoint | `97a0543dd94ce99e71d0cdc7992565add1c2c30e6c80628de8195ccbd157950c` |

Code and tests are unchanged since round 2, as are all other files:

- `tests/test_check_audio.py`: `74116910935e65aab1a6c19618323b70edb5f2473d04e92f4fb352a19fd3af11`
- `tools/check_audio.py`: `7ee1c96b0b9fbb72466b09648d7a5ec0626462abf0d9c36688eee265c7e03b34`

## Source for R12-F03

R12 had only the packet's summary of the options offered. The coordinator's
reply on 2026-11-22 offered the developer:

- "Option A, keep the plan": the PC runs the audio and the iPad shows Tanuki.
- "Option B, the iPad does everything".

The developer's answer, verbatim, was: "option b as i needed it all to be
runned in an ipad or on a website". The two questions recorded in
`packet.md` followed. D11 now quotes this answer.

## Evidence

No code changed in this round. Re-run the tests only to confirm that nothing
regressed: the expected result is 231 Python and 34 JS tests, all passing.

## Reviewer permissions

Unchanged from `packet.md`:

- inspect, read and run commands only;
- no audio device and no web;
- write nothing inside `09_nemotron` except your report.
