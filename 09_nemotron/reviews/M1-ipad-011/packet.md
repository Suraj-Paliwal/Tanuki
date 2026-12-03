# Review packet — M1-ipad-011 round 1

## Identity

- **Checkpoint:** `M1-ipad-011`, round 1.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R29`. Write the report to
  `reviews/M1-ipad-011/goldfish-review-R29-round-1.md`.
- **Base commit:** `bd350d1`. Nothing since it is committed.
- **Earlier checkpoint:** [M1-ipad-010](../M1-ipad-010/resolution.md),
  complete. Its R28 Minors F01–F03 are carried here.

## Scope

1. **R28-F01..F03 fixes:**
   - **F01:** the probe page now marks the wake-lock release it asks for
     at the end (`end_of_run: true`), and fails a run on any other
     release. The breadcrumb records `visibility` and `hidden_during_run`,
     and a hidden page rewrites the breadcrumb. `vad.html` gains an
     Auto-Lock line.
   - **F02:** the URL pin test is an allow-list (`PINNED_URL`), with a
     test of loose versions it must reject. The running-server test checks
     that a refused (HTTP 500) file leaves the served record unchanged.
   - **F03:** corrected test counts and clock-step wording in
     `validation/vad_probe.md` and `reviews/M1-ipad-010/resolution.md`.
2. **The iPad results:** the "iPad results (2026-12-02)" section of
   `validation/vad_probe.md`, against the four result files below. Check
   every figure, and whether any claim goes beyond the evidence.
3. **The decision that conversation mode is bilingual** (R26-F02). The
   developer answered "Yes" on 2026-12-02. Check that it is recorded
   accurately in `goal.md` 0.5 and D12 in `decisions.md`, and that
   `DEVELOPMENT_STATUS.md` is consistent. Do not decide anything
   research-owned.

## Readiness questions

1. Does each fix work by the stated mechanism, and does each new test fail
   when its fix is reverted? The wake-lock check is in the page, not a unit
   test. Is the headless mutation evidence below enough? Is awaiting
   `lock.release()` in `finally` correct, and could the `release` event
   still arrive after `run()` slices the events?
2. Is the breadcrumb change correct? It is not exercised, because a
   headless page cannot be hidden. Can `markCrumbHidden` corrupt a
   breadcrumb or throw?
3. Is `PINNED_URL` tight enough and not over-tight for the 16 real URLs?
4. Are the iPad figures in `validation/vad_probe.md` exactly those in the
   result files? Are the "What it does not show" limits complete? For
   example: one device; a 1 ms clock; paced against burst; memory; a
   synthetic signal.
5. **Regression only.** Do R14–R28's guarantees still hold? Run the
   earlier revert suites:
   - scratch `reverts_bench.py`;
   - `m008\reverts_008.py`.

## Snapshot

| Path | SHA-256 |
|---|---|
| `tools/ipad_bench/vad.js` | `8090b61ca43972c366ea04ee1d29d8a27be0a65659bb4fab49d07f851e866987` |
| `tools/ipad_bench/vad.html` | `b74b01f9c2899bb66cf6feb56a0118e80bb3f8f4b0798beb8a13d14898f093f1` |
| `tests/test_vad_assets.py` | `d8e56c6973d08aa846067375b71fb1bd8ec3ebaf5767516226688f7fe898abd6` |
| `validation/vad_probe.md` | `066203661a31034447121886cb238ae6677899ea59b7124b3cb59a878be04822` |
| `goal.md` | `5cf5e276007fa559bf8a36e9736bf2e978efc09e9508a1e966076693a4c04cbb` |
| `decisions.md` | `cd2946e6f057a718bbef36ac9a94f84d5d8f86954258732697bea5f8ddb83ee7` |
| `DEVELOPMENT_STATUS.md` | `f7b43fcff35a35d8e2d01471b1fb2bd384f6582f5b1569e462b65eeaf2fccd48` |
| `reviews/M1-ipad-010/resolution.md` | `cf81bc6afb0f3b188692e904e592ec556ec708d8f9e2dcc256186e2be57110e3` |
| `tools/bench_server.py` (unchanged) | `c6ad1b42024ac30edbd7fc31f69e95cf7b4bbfb57a1623422db1b919e551b7fd` |
| `src/bench/vad_core.js` (unchanged) | `8455f5cd925a8b3a2ab95ec92914fe762abea8faeef28b9bfd662e7703220821` |
| `src/bench/vad_reference.json` (unchanged) | `0cdb3eff5253ade2f7e020906bc625707d05fa779c7aed41f65554e3846d5c71` |
| `tools/vad_assets.json` (unchanged) | `d311bc593686b6e2d6e12c0898753ac9cbba5905a74bb67a4275667ba2cf8942` |
| `validation/ipad_runs/20261202T021241Z-ipad_vad_probe.json` | `1d05f9268054abdbee9cd41a23fe90873324df42f995b3d06417339c4c50fea0` |
| `validation/ipad_runs/20261202T021334Z-ipad_vad_probe.json` | `236ec13748c2188ae095b0d9c7f5bebc48674ecad4579544e91d10ac999ccbaf` |
| `validation/ipad_runs/20261202T022001Z-ipad_vad_probe.json` | `6ee89c0062a22db5d368d8b5fb0919acee7d4d806a3f9e0fdcf9416a4eae3871` |
| `validation/ipad_runs/20261202T022201Z-ipad_vad_probe.json` | `d6d5357b9af7d8af020f72641298dd9ace7b4856ea03058a04470271eb4e3e49` |

The iPad was served `vad.js` `be616311…` and `vad.html` `da2b5d27…`. These
are the M1-ipad-010 versions, before the F01 change.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No audio device was
opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests` | PASS | 265 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs` | PASS | 101 pass |
| `python -m unittest tests.test_vad_assets` with the served record moved before the 500 check (then restored; server digest re-verified `c6ad1b42…`) | FAIL, as intended | 1 failure |
| Headless Edge `?auto=1` (scratch `m008\hl_server.py`, port 8099, `--virtual-time-budget=200000`) | PASS | both detectors PASS; events end with `wake_lock_released`, `end_of_run: true` |
| The same with `vad.js` patched to call `lock.release()` 50 ms into the run (restored; digest re-verified `8090b61c…`) | FAIL, as intended | both detectors FAIL with "the screen wake lock was released before the run ended"; the event has `end_of_run: false` |
| iPad (developer, Safari 27.2, Auto-Lock Never) | PASS | 4 of 4 runs; see `validation/vad_probe.md` |

The headless outputs are in the scratch folder
`C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\m008\hl_out5`.
The mutated run's results are there too: the earlier test server was still
bound to port 8099.

## Reviewer permissions

- Inspect only, in a scratch copy, on loopback only.
- Do not open any audio device.
- Do not use the web.
- Write nothing inside `09_nemotron` except your report.
- You may run headless Edge or Chrome against a loopback server, with
  scratch profile and output directories, and Python and Node.
