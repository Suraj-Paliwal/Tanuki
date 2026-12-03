# Goldfish review — M1-ipad-009 / fix-verification / R25 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md` §8 (and §10), `reviews/M1-ipad-009/packet-round-2.md`, `packet.md`'s reviewer permissions, R24's round-1 report, `resolution.md`, and R23's round-3 report's headings as the format model.
- **Snapshot:** `packet-round-2.md`, base `bd350d1` ("M1:m6") plus the uncommitted working tree.
  - The 3 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `git status --short` showed the same 5 modified paths and 2 untracked entries (`reviews/M1-ipad-008/goldfish-fix-verification-R23-round-3.md`, `reviews/M1-ipad-009/`) at the start and the end. I made no Git changes.
- **Stage and lens:** a proportionate, wording-only fix verification of R24-F01 and R24-F02. Lens: does each edited statement agree exactly with the JSON files and with `git log` / `git status`?
- **Files inspected:** `git diff bd350d1` for `validation/ipad_bench.md`, `DEVELOPMENT_STATUS.md`, `src/bench/onset.js`, `reviews/INDEX.md`; `validation/ipad_bench.md:580-612`; `DEVELOPMENT_STATUS.md:1-6`, `:49-58`, `:124-170`; the 8 `validation/ipad_runs/20261201T16*` JSON files.
- **Executed (read-only):** a one-off `node -e` over the 8 2026-12-01T16 (UTC) JSON files: per run, `operator.volume`, verdict, min/max `levels.peak_margin_db`, threshold firings (`threshold_onset != null`), kept trials and their `onset_method`. Output saved to `…\scratchpad\r25\margins.txt`. `git log` (dates, authors, trailers), `git ls-files --others`, `git diff --stat`.
- **NOT_RUN:** the JS and Python suites, `bench_sim.mjs` and `bench_recheck.mjs`. No code changed this round (`onset.js` digest equals R24's), and R24 ran them on that code. No audio device, no web, no server.

## My understanding

R24 passed `M1-ipad-009` round 1 with two wording Minors: F01, the margin range of three runs was given for four; F02, the commit-state lines in the status were incomplete or out of date. The resolution reports both fixed, with no code change. This round checks those two edits and that nothing else moved.

## Answers to the readiness questions

### Q1. R24-F01: are the margin ranges right against the JSON files?

**Yes.** From my JSON pass:

| Run | `operator.volume` | Margins dB (min..max) | Threshold fired | Kept, method |
|---|---|---|---|---|
| `160554Z` | 12/16 | −0.92..−0.32 | 0 / 20 | 20 `matched_filter` |
| `160722Z` | 12/16 | −0.94..0.63 | 1 / 20 | 20 `matched_filter` |
| `161230Z` | 12/16 | −1.42..0.13 | 3 / 20 | 20 `matched_filter` |
| `161412Z` | 12/12 | −2.78..−1.19 | 0 / 20 | 20 `matched_filter` |

- "The three runs typed 12/16 have margins of −1.42 to 0.63 dB": exact (union of the first three rows).
- "the "12/12" run −2.78 to −1.19 dB": exact.
- "4 of their 80 trials (4 of 60 without the "12/12" run)" and "All 80 kept onsets came from the matched filter": exact (0+1+3+0; 80/80 `matched_filter`).
- "in or near this band": fair. The band paragraph is the −39.0 dBFS near-threshold case ("within 6 dB of the threshold"); runs whose peaks sit 0.6 dB above to 2.8 dB below the threshold are reasonably called in or near it. The added clause "but only in trials where the threshold detector fires" (`:597`) is consistent with the next paragraph and with R24's simulation split.
- The other 4 runs of that hour (16/16 ×3, 8/16) are as the record says elsewhere (16/16: all `threshold_leading_edge`; 8/16: 0 fired), so nothing nearby contradicts the new paragraph.

### Q2. R24-F02: are the commit-state statements now true?

**Yes.**

- `:3` "Updated: 2026-12-02": matches the newest entries in the file and today's date.
- `:56-57` "The user has made every commit, the coordinator none. The latest is `bd350d1` ("M1:m6")": `git log -1` is `bd350d1 2026-12-02 02:32:07 +0900 M1:m6`. All 13 commits touching `09_nemotron` have the same author identity (`unknown <…developer@…>`), and none carries a Claude `Co-Authored-By` trailer. I cannot prove from Git who typed each commit, but nothing contradicts the statement. (The repository root, `Tanuki`, has two commits by others — a 2026-09-11 "lip sync" commit and its merge — touching `06_web` only, not this project.)
- `:158-165` "HEAD is the developer's `bd350d1` … Everything after it is uncommitted": `git diff bd350d1 --stat` lists exactly `DEVELOPMENT_STATUS.md`, `reviews/INDEX.md`, `reviews/M1-ipad-008/resolution.md`, `src/bench/onset.js`, `validation/ipad_bench.md`; untracked are the R23 report and `reviews/M1-ipad-009/{packet.md, packet-round-2.md, goldfish-review-R24-round-1.md, resolution.md}`. The bullet list covers these: "the R23 report and the `M1-ipad-008` completion records" (R23 report, `M1-ipad-008/resolution.md`, the R23 `INDEX.md` row) and "all of `M1-ipad-009`" (record, `onset.js`, status, packets, R24 report, resolution, its `INDEX.md` rows). It names "its packet" in the singular and does not name `packet-round-2.md` or `INDEX.md`, but "all of `M1-ipad-009`" covers them; I read this as true, not incomplete.
- The R24-flagged stale clause ("the evidence and record edits after it [`0198546`] are uncommitted") is gone, replaced by a pointer to "Active checkpoint". `b4fd62f` and `0198546` still exist in `git log`; their removal from the status loses nothing a reader needs.

### Q3. Regression

- **`onset.js` is unchanged since round 1:** its digest `d0cde3d6…` equals the packet's and R24's. `git diff bd350d1 -- src/bench/onset.js` is one hunk inside the `/** … */` comment above `LATE_RULE_MAX_MARGIN_DB`, as R24 found.
- **`ipad_bench.md` and `DEVELOPMENT_STATUS.md`:** the only differences from R24's text are the two fixes above (digests moved from R24's `4c7de960…` / `1c69ff3a…` to the packet's `b617c548…` / `da75ec8e…`). I grepped both files for "−1.42", "0.63 dB", "2.78" and "12/16": no other place states the old four-run range. `DEVELOPMENT_STATUS.md:136`'s "12/16 with Guided Access" names the "12/12" run by its intended volume, consistent with the record's "typed" wording.
- **No new inaccuracy found** in the edited lines. One observation below, not a finding.

## Findings

None.

### Observation (no finding)

`DEVELOPMENT_STATUS.md:168` "Next action: 1. `M1-ipad-009` (in review, R24): the two carried wording fixes" still names R24 although R24 is finished and its fixes are made; the actual state is round-2 verification (R25). This line predates round 2 and was not part of R24-F02. It will be overtaken when the Elephant records this round's result, so I do not raise it; it should be updated then (as should the `INDEX.md` R25 row, currently "in review").

## Open research decisions / evidence gaps

Unchanged from R24: the early-onset residual is simulation only; on this iPad the matched filter read 0.83–1.25 ms late; "13/16, and perhaps 14/16, would put the click in this band" is an inference from about 3.5 dB per step, not a measurement.

## Verdict

**PASS_FOR_SCOPE** for `M1-ipad-009` round 2, on this snapshot.

- R24-F01 fixed: both margin ranges, "4 of 80 / 4 of 60" and "all 80 from the matched filter" match the JSON files exactly.
- R24-F02 fixed: the date, latest commit and uncommitted list agree with `git log` and `git status`.
- `onset.js` unchanged since round 1; no behaviour change; tests not rerun (no code change).
- No Blocker, Major or Minor findings. One observation: the "Next action" line still names R24; update it when recording this result.
- Not covered: anything beyond the wording of these two fixes; the detector's behaviour (R24 covered it on identical code).

## Snapshot

Verified with `sha256sum` at the start and the end; all match the packet.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `d0cde3d6779fa865d4ae731da1e8f07564d14d1883bcf4a07b0b4bb3952787b7` |
| `validation/ipad_bench.md` | `b617c5483a10276e88a77bb4900a005d644d81511b2c9be644d23311ab7ef9c1` |
| `DEVELOPMENT_STATUS.md` | `da75ec8e27c3fd088e846d805bcd052ab62a063fee253f50d93b39577a0c36d4` |

## Evidence

| Check | Status | Result |
|---|---|---|
| Packet digests, start and end | PASS | 3/3 match |
| JSON pass over the 8 2026-12-01T16 runs | PASS | margins, firings and methods as in Q1 |
| `git log` / `git status` / `git diff bd350d1 --stat` / untracked list | PASS | as in Q2 |
| `git diff bd350d1 -- src/bench/onset.js` | PASS | comment-only hunk; digest equals R24's |
| JS / Python suites, simulation, re-timing | NOT_RUN | no code change since R24, which ran them |

## Reviewer permissions

Unchanged from `packet.md`. Inspect only; no audio device, no web, no server, no installs, no Git changes. I wrote nothing inside `09_nemotron` except this report; scratch output is in `…\scratchpad\r25\`.
