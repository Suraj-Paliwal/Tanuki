# Fix-verification packet — M1-ipad-011 round 2 (R29 findings)

## Identity

- **Checkpoint:** `M1-ipad-011`, round 2, fix verification.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R30`. Write the report to
  `reviews/M1-ipad-011/goldfish-fix-verification-R30-round-2.md`.
- **Under recheck:** [R29](goldfish-review-R29-round-1.md) findings
  `M1-ipad-011-R29-F01` … `F04`.
- **Dispositions:** [resolution.md](resolution.md).
- **Base commit:** `bd350d1`.
- **Earlier packet:** [packet.md](packet.md). Its scope and permissions
  still apply.

## Readiness questions

1. **F01.** Is the paced-cost wording in `validation/vad_probe.md` and
   `DEVELOPMENT_STATUS.md` now supported by the result files, without
   overstating or understating? Are the bounds right? Is the requirement
   for the live stage stated clearly enough to act on?
2. **F02.** Is a warning, rather than a failure, a sound choice when no
   wake lock is available? Is it visible on screen and saved?
3. **F03.** Are the breadcrumb fields correct? Can `markCrumb` throw or
   corrupt the breadcrumb? Is the meaning of `unloaded` stated honestly,
   including what is not exercised?
4. **F04.** Are the counts and lists now accurate?
5. **Regression only.** Do R14–R29's guarantees still hold? In particular,
   do R28-F01's early-release failure and the hidden-page failure still
   work after the `vad.js` change?

## Snapshot

| Path | SHA-256 |
|---|---|
| `tools/ipad_bench/vad.js` | `a540d4b3b1b746195008a9dec81ebf792128a66059c693bbe2280d2a96d8dd67` |
| `tools/ipad_bench/vad.html` (unchanged) | `b74b01f9c2899bb66cf6feb56a0118e80bb3f8f4b0798beb8a13d14898f093f1` |
| `tests/test_vad_assets.py` (unchanged) | `d8e56c6973d08aa846067375b71fb1bd8ec3ebaf5767516226688f7fe898abd6` |
| `validation/vad_probe.md` | `0c0c911964dbba2c1c3726b571019ab88525064122444a96a984dda597bcffbc` |
| `goal.md` (unchanged) | `5cf5e276007fa559bf8a36e9736bf2e978efc09e9508a1e966076693a4c04cbb` |
| `decisions.md` (unchanged) | `cd2946e6f057a718bbef36ac9a94f84d5d8f86954258732697bea5f8ddb83ee7` |
| `DEVELOPMENT_STATUS.md` | `74f7703d1a70a59d5282f2d9795a53862d0f0b4ff98b913eec59eb4c1d7ef2d5` |
| `README.md` | `af542a7356906fb8b17a76de93ea2c38d81f3b8873ca0d11f8b8b4323a2b5b1f` |
| `reviews/M1-ipad-010/resolution.md` | `39ee455a08ba4bfe274505fe31d0c9021b86ecfa7fe0eee4bfe6fb4264a19258` |

The other files in `packet.md`'s snapshot are unchanged. That includes
`tools/bench_server.py`, `src/bench/vad_core.js`, the reference, the
manifest and the four iPad result files.

## Evidence

The evidence is in [resolution.md](resolution.md), round 1. The headless
outputs are in the scratch folders `m008\hl_out7`, for the normal run, and
`m008\hl_out8`, for the run with no wake lock. Both are under
`C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\`.
The fix script is `m011\p_r29.py`. It already ran, so do not run it again.
