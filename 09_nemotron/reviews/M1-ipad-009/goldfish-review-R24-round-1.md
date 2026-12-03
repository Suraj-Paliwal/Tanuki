# Goldfish review — M1-ipad-009 / review / R24 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md` §8 (and §10 for the records), `reviews/M1-ipad-009/packet.md`, R23's round-3 report (also as the format model) and the round-3 section of `reviews/M1-ipad-008/resolution.md`. I did not read the Elephant's scratch scripts.
- **Snapshot:** `packet.md`, base `bd350d1` ("M1:m6") plus the uncommitted working tree.
  - The 3 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `git status --short` showed the same 5 modified and 2 untracked paths at the start and at the end. I made no Git changes.
  - `validation/ipad_runs/`: 23 files, byte-identical (`cmp`) to R23's copy in `…\scratchpad\r23\proj`.
  - `tools/bench_sim.mjs`, `tools/bench_recheck.mjs`, `tests/test_bench_onset.mjs` and `README.md` have R23's digests (`bd42217c…`, `1d022147…`, `6b94d708…`, `b627c6c1…`).
- **Stage and lenses:** a focused, wording-only review of the R23-F01/F02 fixes and the `M1-ipad-008` completion records. Lens: whether each statement is exact against the JSON files and the simulation. Kept proportionate to the scope.
- **Files inspected:** `git diff bd350d1` (all 5 files); `validation/ipad_bench.md:495-660`, `:676-690`, `:728-770`, `:806-822`; `src/bench/onset.js:55-80`, `:395-432`; `tools/bench_sim.mjs:1-92`, `:200-226`; `DEVELOPMENT_STATUS.md:1-5`, `:45-60`, `:110-165`; `reviews/INDEX.md:34-38`; `resolution.md` round 3.
- **Executed** in a full copy of the project at `…\scratchpad\r24\proj` (no `.git`). No audio device, no web, no server, no installs. Node v24.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs`: **89 pass, 0 fail**.
  - `node tools/bench_sim.mjs`: exit 0, 446 s. Output **byte-identical** to R23's `r23\sim_out.txt`. All 70 table lines appear verbatim in the working-tree `ipad_bench.md` (0 missing).
  - `node tools/bench_recheck.mjs validation/ipad_runs`: exit 0, byte-identical to R23's output; 0 onsets changed in every run.
  - `r24\count.mjs` (my own, read-only): per run, threshold firings, kept trials and their `onset_method`, and margins, from the 8 JSON files of 2026-12-01T16 (UTC).
  - `r24\proj\tools\r24_method.mjs` (scratch copy of `bench_sim.mjs:1-91`, with the row map extended by `thr: r.threshold_onset != null`): the "Early onsets in passing runs" sweep split by whether the threshold detector fired, and the fixed reflection cases over seeds 1–5 with the run verdict. **This is simulation.**
  - `git show bd350d1:<file>` digests (with CRLF conversion where the working tree is CRLF) for the 12 files in R23's snapshot.
- **NOT_RUN:** the Python suite (no Python file changed since R23, which ran it: 255 OK); anything on the iPad or in Safari.

## My understanding

The bench times a 2 kHz click. `chooseOnset` (`onset.js:416-428`) uses the matched filter's point when the threshold detector finds nothing (no rule bounds its error), and otherwise sets a trial aside if the two differ by more than `AGREE_MS` (3 ms, `>` so exactly 3 ms is kept). The user decided to document, not fix, the early-onset residual under strong reflections (R21-F01). R23 found the record placed the iPad's 12/16 runs in the `AGREE_MS`-bounded case (F01) and left loose phrasings (F02). This checkpoint rewords the record, one code comment and the status, and records `M1-ipad-008`'s completion.

## Answers to the readiness questions

### Q1. Is each statement accurate against the JSON files and `bench_sim.mjs`?

**"4 of 80 trials" and "all 80 kept onsets from the matched filter": accurate.** From `count.mjs`:

| Run | Volume | Margins dB | Threshold fired | Kept | Method of kept |
|---|---|---|---|---|---|
| `160554Z` | 12/16 | −0.92..−0.32 | 0 / 20 | 20 | `matched_filter` 20 |
| `160722Z` | 12/16 | −0.94..0.63 | 1 / 20 | 20 | `matched_filter` 20 |
| `161230Z` | 12/16 | −1.42..0.13 | 3 / 20 | 20 | `matched_filter` 20 |
| `161412Z` | "12/12" | −2.78..−1.19 | 0 / 20 | 20 | `matched_filter` 20 |

- 0 + 1 + 3 + 0 = **4 of 80**; 4 of 60 without "12/12". All 80 trials kept, all `matched_filter`. `bench_recheck` with the current detector changes 0 onsets, so the saved methods stand.
- The record's wording (`ipad_bench.md:602`, "came from the matched filter", then "nearly every onset is in the matched-filter-alone case … Only the 4 trials where the threshold fired are in the near-threshold case") is exact. (The packet's own summary says "from the matched filter alone" for all 80, which is loose: in 4 trials the threshold fired and the late rule chose the matched point. The record does not repeat that.)
- It agrees with `:683` ("0 and 1 of 20 in the two 12/16 runs") and `:814` ("fired only in 4 trials at 12/16").
- **One mismatch:** the same sentence gives "the four 12/16 runs" the margins "−1.42 to 0.63 dB", which is the range of three of them. See F01.

**"Late by up to about 12 ms" in a passing run: accurate** (simulation). In `r24_method.mjs`, the −50.5 dBFS click with a 12.1 ms reflection at gain 1 and −1 gives a **passing** run on 5 of 5 seeds, with kept onsets up to 12.02 and 12.12 ms late. The only larger late error in the tables, 14.58 ms (5 ms × −1), is in a run that fails (0 of 5 seeds pass), as `:616` says. "In these tables" correctly scopes it.

**"At most 3 ms": accurate, and correctly attributed** (simulation plus code reading).
- Code: `onset.js:422` sets aside `|diff| > AGREE_MS`, so a matched point at most 3 ms before a crossing is kept; a crossing cannot precede the first arrival absent noise.
- Attribution check, which the "Early onsets" table alone cannot show (it does not split by method): at −39.0 dBFS, gain 0.85, seeds 1–4, all **1040** early (> 0.25 ms) kept trials in passing runs had the threshold detector fire; worst −2.98 ms (5.75 ms, seed 3), as the table row "Near-threshold click, threshold detector fired" says. At −50.5 dBFS every early trial was matched-filter-alone: 860 trials, worst −4.50 (gain 0.85) and 201 trials, worst −7.10 (gain 1.0), as the "Matched filter alone" row says.
- "Simulation maximum over seeds 1–4 … not a ceiling" (`:633`) and "4.5 / 7.1 ms … simulation maxima over 4 seeds, not ceilings" (`onset.js:78-80`) are exact.

### Q2. Does anything elsewhere now contradict these?

- I grepped `ipad_bench.md`, `DEVELOPMENT_STATUS.md`, `README.md`, `onset.js` and `bench_sim.mjs` for "2.7 ms", "2.67", "under 3 ms", "few ms", "4.5 ms", "7.1 ms", "12/16", "AGREE_MS", "up to 3 ms". The old "about 2.7 ms" and "under 3 ms" are gone. `:595`'s "2.67 ms" is the seed-1 sweep figure and is labelled as such. `README.md` has none of these.
- The status (`DEVELOPMENT_STATUS.md:128-132`) matches the record: at most 3 ms where the threshold fires, no bound for the matched filter alone, 4.5 / 7.1 ms as worst seen over 4 seeds, most 12/16 onsets of that kind.
- `bench_sim.mjs:202-204`'s comment ("Near the threshold AGREE_MS (3 ms) bounds it") is consistent.
- "Early by a few ms" (`:628`) sits right above a table showing 7.1 ms; I read that as acceptable, not a contradiction.
- No contradiction of the new statements found. The one inconsistency is within the new paragraph (F01). Stale provenance lines in the status are in F02.

### Q3. Do the changes alter behaviour?

**No.** `git diff bd350d1 -- src/bench/onset.js` has one hunk, `:73-80`, entirely inside the `/** … */` comment that ends before `export const LATE_RULE_MAX_MARGIN_DB = 6;`. `diff` against R23's copy shows the same. The 89 JS tests pass, and the simulation and re-timing outputs are byte-identical to R23's.

### Q4. Are the `M1-ipad-008` completion records accurate?

- **`resolution.md` round 3:** every figure matches R23's report: 12 digests start and end; 255 Python and 89 JS; every simulation line verbatim in 354 s; 21/21 and 75/75; 16 of 17 `bench_recheck` reverts, the miss a 5-sample tolerance worth at most 0.08 ms; R22-F01..F04 fixed. The carried-Minor table matches R23-F01/F02.
- **The base-commit note: accurate.** `git log` gives `bd350d1 2026-12-02 02:32:07 +0900 M1:m6`. For all 12 files in R23's snapshot, the `bd350d1` blob (CRLF-converted where the working tree is CRLF) has R23's digest, so `bd350d1` holds exactly the reviewed content.
- **`INDEX.md`:** the R23 row (base `e446b0c`, committed during review as `bd350d1`; PASS_FOR_SCOPE; 2 Minors carried) and the `M1-ipad-009` row ("in review") are accurate.
- **`DEVELOPMENT_STATUS.md`:** "complete (R23 PASS_FOR_SCOPE)" and the next action are accurate; the "uncommitted" line is incomplete (F02).

## Findings

### M1-ipad-009-R24-F01 — Minor — "the four 12/16 runs" are given the margin range of only three of them

- **Where:** `validation/ipad_bench.md:599-601`: "The four 12/16 runs have margins of −1.42 to 0.63 dB, so their level is in this band. But the threshold detector fired in only 4 of their 80 trials (4 of 60 without the "12/12" run)."
- **Requirement:** packet Q1 (each statement accurate against the JSON files).
- **Evidence:** `count.mjs` above. The 80-trial count includes `161412Z` ("12/12"), whose margins are −2.78..−1.19 dB (its peak is about 2 dB lower, `:743`). Over all four runs the range is **−2.78 to 0.63 dB**; −1.42 to 0.63 is the three runs typed 12/16. The sentence mixes the two sets.
- **Failure scenario:** a reader checks the range against the four runs and finds a run 1.4 dB below it, or takes the "12/12" run's level to be as high as the others. No conclusion changes: −2.78 dB is still within 6 dB of the threshold, and the matched filter was measured directly on this iPad.
- **Proposed fix:** "The four 12/16 runs have margins of −2.78 to 0.63 dB (−1.42 to 0.63 dB without the "12/12" run), so their level is in this band."
- **Verification:** re-read against `count.mjs` output (min/max per run above).

### M1-ipad-009-R24-F02 — Minor — the status's commit-state lines are incomplete or stale

- **Where:** `DEVELOPMENT_STATUS.md:160-161` (edited this checkpoint): "The R23 report and the completion records after it are uncommitted." Also, unchanged: `:3` "Updated: 2026-11-22", and `:56-58` "the evidence and record edits after it [`0198546`] are uncommitted".
- **Requirement:** EGM §10: the status gives the current state; packet Q4 (records accurate).
- **Evidence:** `git status --short` shows `src/bench/onset.js`, `validation/ipad_bench.md` and `DEVELOPMENT_STATUS.md` modified for `M1-ipad-009` as well, and `reviews/M1-ipad-009/` untracked; `:161` mentions only the R23 report and completion records. `:3`'s date predates the 2026-12-02 entries in the same file. `:56-58` predates later commits (`e446b0c`, `bd350d1`) that include those edits.
- **Failure scenario:** someone resuming from the status believes the `M1-ipad-009` wording edits are committed, or reads the file as last updated 2026-11-22. Bounded: `git status` corrects it immediately.
- **Proposed fix:** `:161`: "The R23 report, the completion records and the `M1-ipad-009` edits are uncommitted." Update `:3` to 2026-12-02. Either delete `:56-58`'s last clause or say it was superseded by later commits.
- **Verification:** compare the sentence with `git status --short`.

## Open research decisions / evidence gaps

Unchanged from R23: the early-onset residual is simulation only; on this iPad, in its position, the matched filter read 0.83–1.25 ms late; intermediate volumes (13–15/16) were not run, so "13/16, and perhaps 14/16, would put the click in this band … more trials would see the threshold fire" (`:604-606`) is an inference from about 3.5 dB per step, not a measurement.

## Verdict

**PASS_FOR_SCOPE** for `M1-ipad-009` round 1, on this snapshot.

- R23-F01 and R23-F02 are fixed: "4 of 80 / 4 of 60", "all 80 from the matched filter", "late by up to about 12 ms" in a passing run, "at most 3 ms" and the per-case attribution of 2.98 / 4.50 / 7.10 ms all reproduce from the JSON files and from simulation (run by me, output byte-identical to R23's).
- `onset.js` differs from `bd350d1` in comment lines only; 89 JS tests pass; no behaviour change.
- The `M1-ipad-008` completion records are accurate, including the base-commit move to `bd350d1`.
- The user's R21-F01 decision stands; the detector is unchanged.
- No Blocker or Major. Two Minors, wording only: F01 (margin range of three runs given for four) and F02 (status commit-state lines).
- Not covered: the detector beyond the 8 iPad runs; the page in Safari; any acoustic claim beyond simulation and the 23 JSON files.

## Snapshot

Verified with `sha256sum` at the start and the end; all match the packet.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `d0cde3d6779fa865d4ae731da1e8f07564d14d1883bcf4a07b0b4bb3952787b7` |
| `validation/ipad_bench.md` | `4c7de9603a5f190c0b0d0bc434e22e32aaf3c088ab51fcfe6487a8010514d808` |
| `DEVELOPMENT_STATUS.md` | `1c69ff3ad022e9ef45b4eceabd855908fbb0ac3882bd8ddbf139c78e8f033475` |

## Evidence

All checks were run in `…\scratchpad\r24\proj` on 2026-12-02. No device was opened.

| Check | Status | Result |
|---|---|---|
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 89 pass |
| `node tools/bench_sim.mjs` | PASS | 446 s; byte-identical to R23's output; 70/70 table lines in the record |
| `node tools/bench_recheck.mjs validation/ipad_runs` | PASS | byte-identical to R23's; 0 onsets changed |
| `count.mjs` on the 8 2026-12-01T16 runs | PASS | 0+1+3+0 = 4 of 80 fired; 80/80 kept `matched_filter`; margins as in Q1 |
| `r24_method.mjs` (simulation) | PASS | −39 dBFS: 1040 early trials, all threshold-fired, worst −2.98; −50.5 dBFS: all matched-alone, worst −4.50 / −7.10; 12.1 ms × ±1 at −50.5 dBFS passes 5/5 seeds, up to 12.02 / 12.12 ms late |
| `bd350d1` blobs vs R23's 12 digests | PASS | 12/12 match |
| Python suite | NOT_RUN | no Python change since R23 (255 OK there) |

## Reviewer permissions

Unchanged from `packet.md`. I wrote nothing inside `09_nemotron` except this report.
