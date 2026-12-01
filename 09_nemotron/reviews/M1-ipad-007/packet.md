# Review packet — M1-ipad-007, round 1

## Identity

- **Checkpoint:** `M1-ipad-007`, round 1.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer ID:** `R18`.
- **Report:** `reviews/M1-ipad-007/goldfish-review-R18-round-1.md`.
- **Base commit:** `e446b0c`, the developer's commit "ipad functionality
  test", made 2026-12-01 at 15:19 +09:00. Everything after it is
  uncommitted.
- **Digests:** the authority for this review. They are of working-tree files.

## Background

- `M1-ipad-006` passed R17 with 8 Minors, carried here. See
  `reviews/M1-ipad-006/resolution.md`.
- The developer then ran step 2 on the iPad: 11 result files from 07:16Z to
  07:59Z.
- Below full volume, the click detector ported from `check_audio.py` found
  no clicks, although the developer heard them faintly.
- In the later runs the volume was changed during a run, and nothing
  recorded the volume.

## Scope

1. **Matched-filter detector** (`src/bench/onset.js`).
   - `clickTemplates` builds the click body and its quadrature partner.
   - `matchedOnset` finds the onset by quadrature correlation. Its criterion
     is the larger of 6× the noise-window envelope RMS and 1.5× its maximum.
     It scans at stride 4, then refines at stride 1.
   - `windowLevels` reports the levels in each window.
   - `analyseTrials` now uses the matched filter for the onset. The threshold
     detector remains as a cross-check, and its result is reported per trial
     and in summary.
   - Every trial records levels and margins, found or not.
2. **Page.** A typed volume is required before a click run. The volume and
   optional notes are saved as `operator`. Capture runs record them too.
   This is in `tools/ipad_bench/index.html` and `bench.js`.
3. **Server.**
   - `SERVER_SHA256` is taken at import and saved in each result (R17-F06).
   - The certificate page has a read timeout (F07).
   - New tests cover the certificate page serving only its two paths,
     `main()` using `make_token()`, and the TLS socket being closed when a
     handler raises (F08).
4. **Record.** In `validation/ipad_bench.md`:
   - R17-F01 to F05: the bound and conditional wording, the 256-frame
     observation, the interruption pattern, the stability qualifier, and
     output delay as an open measurement;
   - the morning runs' server identity, stated as a gap (F06);
   - the step-2 write-up;
   - the matched-filter section, including its simulated sensitivity.

   `DEVELOPMENT_STATUS.md` covers F04 and the status.

## Readiness questions

1. **Matched filter: correctness and false detections.**
   - Is the criterion sound, and can noise or a non-click sound produce a
     detection?
   - Is the onset definition (the best-match lag means the body starts
     there) right, given the click's fade and a real room's reflections?
   - Do the safety rules still apply to the matched-filter onset, unchanged:
     `at_window_start`, `before_clip_body`, `early_outlier`, early trigger,
     shortfall, coverage and basis?
   - Could the stride-and-refine search miss the true peak?
2. **Cost on the iPad.** Is the computation reasonable on a mobile CPU?
   Estimate it: 20 trials, each with a 650 ms search window and a 960-sample
   template.
3. **The record.** Is every step-2 claim supported by the 11 JSON files? The
   step-2 files are those after `20261201T065113Z…`. In particular, does it
   keep developer-reported volumes apart from data? Is the simulated
   sensitivity labelled as simulation, and stated correctly? You can rerun
   that simulation with
   `scratchpad\mf_sens.mjs`, at
   `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\mf_sens.mjs`;
   it imports `onset.js` by absolute path.
4. **R17-F01 to F08.** Is each one fixed, and does each guard fail on revert?
5. **Regression check.** Does everything R14 to R17 passed still hold?

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `d0ce3d71268bb84ea67624ed93a42928631ad4eea29fc793be4438f2f41de112` |
| `tools/ipad_bench/bench.js` | `e43769271ef2f472157554c41bea99cadbccbd730c1d1df48c989f43794452d2` |
| `tools/ipad_bench/index.html` | `2ccf7d4f209d8a3c6d2205ecae0bcab45807327770197ace93a9bbf848d3bfd7` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `tools/bench_server.py` | `d7ef64ea3568306b24115a15e3795d439efc7c9d950cdfe8876d924d0a1caef1` |
| `tests/test_bench_onset.mjs` | `f5410f43be36af94e5de95a1c03ee5643e2d4985f8e2c62b09d7780534169c77` |
| `tests/test_bench_server.py` | `46c3ed96b668126d5f36440e06460168a4e0e0c408c7c515cbe3eb278e4443f4` |
| `validation/ipad_bench.md` | `14f6d2e150ff3ab8457a7c980d3c43e467dc83ac817474f16e9f074dcd11c8bc` |
| `DEVELOPMENT_STATUS.md` | `a2ba1c304ab337660a439cfc1f703cd7f9c603a28ade05a0dbdcc9ccc25dce3b` |
| `README.md` | `64501555136f98cd511b7349d552289f5abb5b64e65e1e42a7fadb06f686cd9b` |

The 15 files in `validation/ipad_runs/` are unchanged since they were saved.
The first four are listed with digests in `reviews/M1-ipad-006/packet.md`.

## Evidence

Checks were run from `09_nemotron` on 2026-12-01. No device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 253 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 71 pass |
| `node --check tools/ipad_bench/bench.js` | PASS | parses |
| Revert script, `reverts_bench.py` (path in `reviews/M1-ipad-005/packet.md`) | PASS | 62 of 62 fail: 53 earlier and 9 new |
| Matched filter on the iPad | **NOT_RUN** | needs the developer |

The 9 new reverts:

- threshold detector primary again;
- no criterion;
- cosine-only matching;
- no refinement;
- levels not measured;
- no server digest;
- certificate page without a timeout;
- certificate page serving anything;
- `main()` ignoring `make_token`.

A cosine-only filter placed a phase-shifted arrival 6 samples off. The test
allows 3, the quadrature filter's own ripple.

The page logic (the volume gate and the `operator` field) cannot be reached
from Node. Check it by reading.

## Reviewer permissions

- Inspect only, in a scratch copy, on loopback only.
- Do not open any audio device, and do not use the web.
- Write nothing inside `09_nemotron` except your report.
- Do not start the server on a network address.
