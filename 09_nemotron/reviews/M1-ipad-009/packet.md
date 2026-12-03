# Review packet — M1-ipad-009, round 1

## Identity

- **Checkpoint:** `M1-ipad-009`, round 1.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer ID:** `R24`.
- **Report:** `reviews/M1-ipad-009/goldfish-review-R24-round-1.md`.
- **Base commit:** `bd350d1` ("M1:m6"), the developer's commit of the
  `M1-ipad-008` snapshot. `git diff bd350d1` shows everything under review.
- **Digests:** the authority for this review. They are of working-tree files.

## Scope

Wording only, with no change in behaviour. This checkpoint carries out the
two Minors from `M1-ipad-008`'s last round; see
`reviews/M1-ipad-008/goldfish-fix-verification-R23-round-3.md` and
`reviews/M1-ipad-008/resolution.md`, "Minors carried forward".

1. **R23-F01.** `validation/ipad_bench.md` gains a paragraph, "Where the
   iPad's quieter runs fall". It explains:
   - the four 12/16 runs' level is in the near-threshold band, but the
     threshold detector fired in only 4 of their 80 trials (4 of 60 without
     the "12/12" run);
   - all 80 kept onsets came from the matched filter alone, the case no
     rule bounds.
2. **R23-F02.** The following are reworded:
   - **The record's closing paragraph:** early by a few ms, or late by up
     to about 12 ms. Its table now reads "at most 3 ms", calls its figures
     simulation maxima over 4 seeds rather than ceilings, and names the
     near-threshold row for trials where the threshold detector fired.
   - **The `LATE_RULE_MAX_MARGIN_DB` comment in `src/bench/onset.js`:** at
     most `AGREE_MS` (2.98 ms seen) near the threshold; the
     matched-filter-only case is unbounded (4.5 / 7.1 ms seen).
   - **`DEVELOPMENT_STATUS.md`:** the same; it also says that most 12/16
     onsets are of the matched-filter-only kind.
3. **Records.** The `M1-ipad-008` completion records: its resolution's
   round 3, `reviews/INDEX.md` and the status.

## Readiness questions

1. Is each statement accurate against the JSON files in
   `validation/ipad_runs/` and the output of `node tools/bench_sim.mjs`
   (about 6 minutes)? In particular:
   - 4 of 80 trials, and all 80 onsets from the matched filter;
   - "late by up to about 12 ms" in a passing run;
   - "at most 3 ms".
2. Does any statement elsewhere in the record, the comment, the status or
   the README now contradict these?
3. Do the changes alter behaviour? `onset.js` should differ from
   `bd350d1` in comment lines only.
4. Are the `M1-ipad-008` completion records accurate, including the note
   that the base commit moved during R23?

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `d0cde3d6779fa865d4ae731da1e8f07564d14d1883bcf4a07b0b4bb3952787b7` |
| `validation/ipad_bench.md` | `4c7de9603a5f190c0b0d0bc434e22e32aaf3c088ab51fcfe6487a8010514d808` |
| `DEVELOPMENT_STATUS.md` | `1c69ff3ad022e9ef45b4eceabd855908fbb0ac3882bd8ddbf139c78e8f033475` |

Everything else is as committed in `bd350d1`, except these:

- `reviews/INDEX.md`;
- `reviews/M1-ipad-008/resolution.md`;
- the uncommitted R23 report;
- this packet.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No device was opened.

| Check | Status | Result |
|---|---|---|
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 89 pass |
| Counting threshold firings in the four 12/16 runs (Python, from the JSON) | PASS | 0 + 1 + 3 + 0 = 4 of 80; `matched_filter` 20/20 in each |

## Reviewer permissions

- Inspect only, in a scratch copy, on loopback only.
- Do not open any audio device, and do not use the web.
- Write nothing inside `09_nemotron` except your report.
- Do not start the server on a network address.
