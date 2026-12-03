# Resolution — M1-ipad-010

## Round 1 — R26: PASS_FOR_SCOPE, 9 Minors

[R26](goldfish-review-R26-round-1.md) matched all 13 digests at the start
and the end. It reproduced:

- the 261 Python and 98 JS tests;
- the asset check;
- the headless runs, on both runtimes;
- Silero's outputs, against Silero's own wrapper logic in Python ONNX
  Runtime;
- 21 of 21 and 75 of 75 earlier reverts.

It recommended fixing F05 and F06 before the iPad run. All 9 are addressed
before it.

| Finding | Disposition | What changed |
|---|---|---|
| F01: goal 0.5's affected sections, §14 row gaps, D12 missing from the dependency table, "informed by M1-ipad-010" | Fixed | Sections 5 and 8 added, and section 11 if conversation is bilingual. The §14 row names the recall instruction, the completion phrase that replaces 「以上です」 and allocation within each language. D12 is in the dependency table. The detector-profile row now points to the accuracy checkpoint after M1-ipad-010 |
| F02: is conversation mode (M7/M8) bilingual? | **Put to the developer** | Recorded as open in `goal.md` 0.5's change note. Decided "Yes" on 2026-12-02 (D12; recorded under M1-ipad-011) |
| F03: TEN licence and BSD notices only in the record; the two-week rule written nowhere | Fixed | New §14 row: which detector to deploy and its licence, for the university and the developer. The pinning rule is written in `validation/vad_probe.md` |
| F04: vendor files checked only at start; the served record is per session | Fixed | Each vendor file is rehashed when served; a mismatch gets HTTP 500. Results carry `bench_files_served_at_utc`. Tested on a running loopback server |
| F05: a missing model was mis-staged; a crash saved nothing; 30 s cannot show a leak | Fixed | HTTP status is checked per download: headless, a withheld model fails at "model fetch" with HTTP 404. A `localStorage` breadcrumb is reported as `INTERRUPTED` on the next load. A paced run is added, with a 5-minute soak and per-minute means. The breadcrumb is read only, not exercised |
| F06: no clock step, warm-up in the figures, back-to-back only, a weak SIMD field | Fixed | Clock step recorded. The first 5 calls are reported apart, and the steady statistics and the mean exclude them. A paced run at the live pace with start lateness. SIMD is tested with a v128 module |
| F07: the sanity check had no criterion and could not catch wiring bugs | Fixed | `tools/vad_reference.mjs --write` stores every output from the pinned assets under Node. The page must match within 10⁻³. A test shows a per-call state reset fails it. A NaN bug in the comparison was found and fixed on the way: a later normal value overwrote it |
| F08: test gaps | Fixed | Tests now pin: <ul><li>the cutoff: 5 kHz passes, 10 kHz is removed;</li><li>the exact index at a reachable position (3k − 31);</li><li>decimate phase across chunks;</li><li>vendor routes on a running server;</li><li>the "not served" printout;</li><li>`--check` never downloading.</li></ul> The docstring is corrected. `fetch_vad_assets.main()` bound its paths at definition time, which the new test exposed; fixed |
| F09: the Node evidence had no script | Fixed | `tools/vad_reference.mjs` prints it. Figures are in the record |

### Evidence after the fixes

- 264 Python OK, three repeat runs clean; 100 JS pass.
- `fetch_vad_assets.py --check`: 16 of 16.
- Headless Edge `?auto=1`: both detectors PASS on burst and paced, outputs
  within 5×10⁻⁶ of the reference.
- With the model withheld: Silero fails at "model fetch" with HTTP 404.

Next: a round-2 fix verification.

## Round 2 — R27: PASS_FOR_SCOPE, 4 Minors

[R27](goldfish-fix-verification-R27-round-2.md) matched all 15 digests at
the start and the end. It reproduced:

- the tests;
- the reference, three times byte-identical, and independently in native
  Python ONNX Runtime to 5.4×10⁻⁶;
- the headless runs, including a state-carry bug failing (0.786) and the
  crash breadcrumb reporting `INTERRUPTED`;
- the revert suites.

It found R26-F01, F03–F07 and F09 fixed, F08 partly fixed and F02 open as
recorded. Its revert run stopped on one stale `reverts_bench.py` entry,
R18-F09, whose target line round 2 rewrote. That entry is retargeted, with
the same meaning, to the new line.

| Finding | Disposition | What changed |
|---|---|---|
| F01: no wake lock on the probe page; visibility seen only at the start | Fixed | Each run holds a screen wake lock. Every `visibilitychange`, `pagehide`, `pageshow` and wake-lock event goes into the result, and a run during which the page was hidden does not PASS. Headless results now show `wake_lock_held` and `wake_lock_released` |
| F02: R26-F08 only partly fixed | Fixed | Changes: <ul><li>A ramp-input test pins every output's index exactly, in both modes and two chunk sizes.</li><li>The pin test rejects `/master/`, `/HEAD/`, `/main/` and `@latest`.</li><li>The saved `bench_files_served_at_utc` is asserted.</li><li>The `vad_reference.json` route is asserted.</li><li>The delay comment's sign is corrected.</li></ul> That test exposed a server crash: saving a result failed when a bench file was missing. `bench_digests` now records "missing" |
| F03: the clock-step loop could return null on a 1 ms clock | Fixed | It reads until 5 ticks or 50 ms, capped at 5 million reads. The first version of the fix hung headless Edge, whose virtual time freezes the clock, and the cap was added for that. Headless, the first run records 0.1 ms; the second records `null`, because virtual time has frozen the clock by then (corrected under R28-F03) |
| F04: goal §12–13; breadcrumb "not exercised" | Fixed | The 0.5 note names §11–13 as depending on F02. The record says R27 exercised the breadcrumb headless, and that a real out-of-memory kill is not exercised |

### Evidence after the fixes

- Python: 264 OK. JS: 101 pass.
- Headless Edge `?auto=1`: both PASS, with outputs within 5×10⁻⁶ and the
  wake-lock events recorded.

Next: round 3, the last under §8.

# Round 3 — R28: PASS_FOR_SCOPE. `M1-ipad-010` is complete

[R28](goldfish-fix-verification-R28-round-3.md) matched all 15 digests at
the start and the end. It reproduced:

- 264 Python tests and 101 JS tests;
- 21 of 21 and 75 of 75 reverts;
- the clock-step loop on 1 ms, 0.1 ms and frozen clocks;
- headless Edge: the page passes, and a hidden page fails.

It found R27-F01..F04 fixed and no regression. Nothing has run on the iPad.

## Minors carried forward to `M1-ipad-011` (owner: developer)

| Finding | Carried fix |
|---|---|
| R28-F01: <ul><li>a wake lock released while the page stays visible still passes, and its event looks like the normal end-of-run release;</li><li>the breadcrumb does not record whether the page was hidden;</li><li>the page does not say "set Auto-Lock to Never".</li></ul> | Mark the end-of-run release, and fail on an earlier one. Store visibility in the breadcrumb. Add the Auto-Lock line to the page. Until then the developer is told to set Auto-Lock to Never before the run |
| R28-F02: the URL pin check is a deny-list (`@1.31/` passes); no test catches a refused (HTTP 500) file being recorded as served | Use an allow-list pattern of exact versions and commits; add the test |
| R28-F03: `vad_probe.md` says 11 tests (it is 12); "clock step 0.1 ms" was Silero's run only, while TEN's recorded `null` | Correct both |
