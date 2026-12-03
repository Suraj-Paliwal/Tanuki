# Fix-verification packet — M1-ipad-009 round 2 (R24 findings)

## Identity

- **Checkpoint:** `M1-ipad-009`, round 2, fix verification.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R25`. Write the report to
  `reviews/M1-ipad-009/goldfish-fix-verification-R25-round-2.md`.
- **Under recheck:** [R24](goldfish-review-R24-round-1.md) findings
  `M1-ipad-009-R24-F01` and `F02`.
- **Dispositions:** [resolution.md](resolution.md).
- **Base commit:** `bd350d1`.
- **Earlier packet:** [packet.md](packet.md).

## Readiness questions

1. **R24-F01.** Are the margin ranges in "Where the iPad's quieter runs
   fall" right against the JSON files?
2. **R24-F02.** Are the commit-state statements in `DEVELOPMENT_STATUS.md`
   now true? Check them against `git log` and `git status`.
3. **Regression only.** Is `onset.js` unchanged since round 1? Did the
   edits introduce any new inaccuracy?

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `d0cde3d6779fa865d4ae731da1e8f07564d14d1883bcf4a07b0b4bb3952787b7` |
| `validation/ipad_bench.md` | `b617c5483a10276e88a77bb4900a005d644d81511b2c9be644d23311ab7ef9c1` |
| `DEVELOPMENT_STATUS.md` | `da75ec8e27c3fd088e846d805bcd052ab62a063fee253f50d93b39577a0c36d4` |

No code changed in this round. The tests were not rerun.

## Reviewer permissions

These are unchanged from `packet.md`.
