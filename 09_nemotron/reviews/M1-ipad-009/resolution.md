# Resolution — M1-ipad-009

## Round 1 — R24: PASS_FOR_SCOPE, 2 Minors

[R24](goldfish-review-R24-round-1.md) checked the packet's 3 digests at the
start and the end. It reproduced:

- the 89 JS tests;
- `bench_sim.mjs`, byte-identical to R23's output;
- the re-timing output, byte-identical to R23's.

It confirmed the following:

- **4 of 80 trials**, with all 80 onsets from the matched filter.
- **"Late by up to about 12 ms"** in a passing run, in simulation.
- **"At most 3 ms"**: the set-aside test is `>` 3 ms. A simulation split
  by whether the threshold detector fired puts each figure in its case.
- **Behaviour is unchanged.** `onset.js` differs from `bd350d1` only
  inside a comment.
- **The `M1-ipad-008` completion records** are accurate, including the
  base-commit note.

| Finding | Disposition | What changed |
|---|---|---|
| R24-F01: "the four 12/16 runs" were given margins of −1.42 to 0.63 dB. That range is only the three runs typed 12/16; the "12/12" run is −2.78 to −1.19 dB | Fixed | `ipad_bench.md` now gives both ranges and says "in or near this band". The margins were rechecked from the JSON in the M1-ipad-008 round |
| R24-F02: the commit-state lines in `DEVELOPMENT_STATUS.md` were incomplete or out of date | Fixed | "Updated" is now 2026-12-02. The old commit line now says the user has made every commit and points to "Active checkpoint". The uncommitted list now includes all of `M1-ipad-009` |

No code changed.

## Round 2 — R25: PASS_FOR_SCOPE, no findings. `M1-ipad-009` is complete

[R25](goldfish-fix-verification-R25-round-2.md) checked the following:

- the 3 digests, at the start and the end;
- the margins, the 4-of-80 count and the 80/80 matched-filter onsets,
  against the JSON files;
- the commit-state lines, against `git log` and `git status`;
- that `onset.js` differs from `bd350d1` only inside a comment.

No findings are carried forward.
