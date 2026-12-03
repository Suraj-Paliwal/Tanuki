# Resolution — M1-ipad-008

## Round 1 — R21: PASS_FOR_SCOPE, 3 Minors

[R21](goldfish-review-R21-round-1.md) checked the snapshot digests before
and after its review. It reproduced:

- 255 Python tests and 88 JS tests;
- every simulation and re-timing table, verbatim;
- all 21 + 75 reverts;
- every iPad figure, from the 8 JSON files.

It found R20-F01..F03 fixed. It found no regression.

| Finding | Disposition | What changed |
|---|---|---|
| R21-F01: within 6 dB of the threshold the rule still cannot tell a late crossing from an early matched-filter point. Near-threshold and matched-filter-only onsets can be early in passing runs, and the record did not say so | **Option 1 applied: the residual is stated.** Options 2 (look for in-band energy before the crossing) and 3 (take the later of the two onsets, which reverses R19-F02) were put to the user, who chose option 1 | See below |
| R21-F02: the write-ups were less exact than the JSON | Fixed | See below |
| R21-F03: `bench_recheck.mjs` does not re-run the other rules, and nothing tests it | Fixed: it flags what it cannot redo, and has a fixture test | See below |

### R21-F01: what changed

- **`bench_sim.mjs`.** The delay sweep has a −39.0 dBFS row and an "early
  PASS runs" column. The near-threshold click gives 19 / 21 / 13 early
  PASS delays, up to 0.81 / 1.54 / 2.67 ms early. That reproduces R21's
  figures. R21's 2.56 ms was also at −39 dBFS, but with a different
simulation setup: 10 trials against 20, and different noise (R22-F02).
- **The record.** The onset rules now state the residual. A new paragraph,
  "Reflections, near-threshold click", gives the figures. The weak-click
  table says those runs pass. The closing paragraph bounds the error at
  about 4 ms against 18.8 ms of headroom.
- **The `LATE_RULE_MAX_MARGIN_DB` comment and `DEVELOPMENT_STATUS.md`**
  state the residual too.

### R21-F02: what changed

All of these were checked against the 8 files.

- **The comment's margins:** 0.06–0.63 dB, and 12.25–13.89 dB for the kept
  full-volume runs.
- **The bias:** 0.83–1.25 ms everywhere. The non-comparable simulation
  comparison is removed.
- **The order check:** recorded as a new page session. Its context time
  restarted, its `groupId` changed and its output latency changed.
- **The cause of the step:** now "the volume level does not set it; the
  trigger is not identified".
- **Voice processing:** cites `supported_constraints`. Safari ignores the
  `noiseSuppression` and `autoGainControl` requests.

### R21-F03: what changed

- **`recheckRun` is exported.** The command-line output runs only when the
  file is executed directly.
- **The "saved" figure** is the file's own distribution check.
- **Flagging.** A file with a suspect or damaged trial, or a moved onset,
  is marked "re-analysis needed" and gets no "now" figure.
- **A fixture test**, in `tests/test_bench_onset.mjs`, covers:
  - the late rule;
  - a moved onset;
  - a disagreement;
  - suspect and damaged trials;
  - rounding, including an off-grid case at exactly 0.5 ms;
  - non-click files and pre-matched-filter files.

  It fails under each of 6 reverts: the disagreement skip, the rounding,
  the suspect, damaged and moved flags, and the saved figure.
- **Output unchanged.** The re-timing output is the same for all 23 files.
  Every applicable run is "ok", with 0 changes.

### Evidence after the fixes

- **Tests:** 255 Python OK; 89 JS pass (34 + 55).
- **`node tools/bench_sim.mjs`:** only the sweep table changed. The other
  tables are identical.
- **Re-timing:** `node tools/bench_recheck.mjs` output is in the record.

### User decision on R21-F01 (2026-12-02)

The user chose **option 1, document it**. There is no detector change:
neither the in-band check before the crossing nor the later of the two
onsets. The residual is stated in the code comment, the record and the
status, with its size: up to about 2.7 ms early near the threshold and
about 3.75 ms by the matched filter alone, in simulation, against 18.8 ms
of headroom. On this iPad, in its position, the matched filter measured
late. Next: a round-2 fix verification.

## Round 2 — R22: PASS_FOR_SCOPE, 4 Minors

[R22](goldfish-fix-verification-R22-round-2.md) checked the snapshot
digests before and after its review. It reproduced:

- 255 Python tests and 89 JS tests;
- every simulation and re-timing line, verbatim;
- 21 of 21 and 75 of 75 reverts.

It found R21-F01..F03 fixed, and the user's decision on F01 implemented. The
detector is unchanged. It found no regression.

| Finding | Disposition | What changed |
|---|---|---|
| R22-F01: the matched-filter-alone early error was understated (3.75 ms from one seed), and its bound was wrongly attributed to `AGREE_MS` and the shape test | Fixed | `bench_sim.mjs` has a new table, "Early onsets in passing runs", over seeds 1–4 at gains 0.85 and 1.0. It shows 2.98 ms near the threshold (bounded by `AGREE_MS`), and 4.50 ms at gain 0.85 and 7.10 ms at gain 1.0 for the matched filter alone (no rule bounds it). The record's closing paragraph is now a table of these figures. The status matches |
| R22-F02: four inexact statements | Fixed | 193.14 s is the series' last trial. The 12/16 margins are −1.42 to 0.63 dB, which covers 13/16 and perhaps 14/16. The status reads round 3, and the series figures are checked. The 2.56 ms explanation above is corrected |
| R22-F03: the fixture did not pin where "saved" comes from | Fixed | The fixture's `round_trip_ms` now excludes damaged trials, like `analyseTrials`. A case with a literal `[80, 90, 100]` asserts that "saved" comes from the file, on a plain run and on a flagged one. R22's two missed variants (saved over the tool's own trials, and saved absent) now fail |
| R22-F04: the CLI guard failed silently through a junction | Fixed | It compares `realpathSync` of `argv[1]` and of the module. Run through a directory junction, it printed all 22 lines |

### Evidence after the fixes

- **Tests:** 255 Python OK; 89 JS pass.
- **`node tools/bench_sim.mjs`:** 6 minutes. Only the new table was added;
  every other line is identical.
- **`node tools/bench_recheck.mjs`:** output identical to round 2.

Next: round 3, the last fix verification under §8.

# Round 3 — R23: PASS_FOR_SCOPE. `M1-ipad-008` is complete

[R23](goldfish-fix-verification-R23-round-3.md) checked the 12 snapshot
digests at the start and the end, and they matched. It reproduced:

- 255 Python tests and 89 JS tests;
- every simulation line, verbatim, in 354 s;
- the re-timing output;
- 21 of 21 and 75 of 75 reverts;
- 16 of 17 `bench_recheck` reverts. The one miss is a 5-sample tolerance
  change, worth at most 0.08 ms.

It found R22-F01..F04 fixed and no regression. It confirmed that the user's
R21-F01 decision is stated accurately, with the bounds attributed
correctly.

**The base commit moved during the review.** The developer committed the
reviewed working tree as `bd350d1` ("M1:m6", 2026-12-02 02:32 +09:00).
The reviewed content is unchanged. Later packets cite `bd350d1`.

## Minors carried forward to `M1-ipad-009` (owner: developer)

These are wording only, with no code change.

| Finding | Carried fix |
|---|---|
| R23-F01: the record places the iPad's 12/16 runs in the near-threshold case, which `AGREE_MS` bounds at 3 ms. In fact the threshold detector fired in only 4 of their 60 trials, so nearly every kept onset came from the matched filter alone: the case no rule bounds | Reword `ipad_bench.md` "Reflections, near-threshold click" |
| R23-F02: loose phrasings | Several places need rewording: <ul><li>"early or late by a few ms" (the record's tables show up to about 12 ms late);</li><li>the `onset.js` comment's "about 2.7 ms", which also omits the matched-filter-only case;</li><li>the status's 4.5 / 7.1 ms, which are simulation maxima over 4 seeds, not ceilings;</li><li>"under 3 ms", which should be "at most 3 ms".</li></ul> |

