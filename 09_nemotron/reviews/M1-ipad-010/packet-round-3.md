# Fix-verification packet — M1-ipad-010 round 3 (R27 findings)

## Identity

- **Checkpoint:** `M1-ipad-010`, round 3, fix verification. This is **the
  last** iteration that `EGM_WORKFLOW.md` §8 allows. Anything found now is
  carried forward with an owner.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R28`. Write the report to
  `reviews/M1-ipad-010/goldfish-fix-verification-R28-round-3.md`.
- **Under recheck:** [R27](goldfish-fix-verification-R27-round-2.md)
  findings `M1-ipad-010-R27-F01` … `F04`.
- **Dispositions:** [resolution.md](resolution.md), section "Round 2".
- **Base commit:** `bd350d1`.
- **Earlier packets:** [packet.md](packet.md),
  [packet-round-2.md](packet-round-2.md).

## Readiness questions

1. **R27-F01, the wake lock and visibility.**
   - Does each run hold a lock and record the events?
   - Does a hidden page fail the run?
   - Is "Safari releases the lock when the page is hidden, so a hidden page
     is the test" sound, or can a lock be released while the page stays
     visible (for example by power saving), and go unnoticed?
2. **R27-F02.**
   - Does the ramp test catch a one-sample shift in both modes?
   - Do the `/master/`, served-at and reference-route tests fail on revert?
   - Is the server's new "missing" digest a safe change? It is recorded
     instead of crashing a save. Could it hide a real problem in a result?
3. **R27-F03.** Is the clock-step loop correct on 1 ms, 0.1 ms and frozen
   clocks, and bounded in time on each?
4. **R27-F04.** Are the record changes accurate?
5. **Regression only.** Do R14–R27's guarantees still hold?
   `reverts_bench.py`'s R18-F09 entry was retargeted to
   `self.cfg["served"][path] = digest`.

## Snapshot

| Path | SHA-256 |
|---|---|
| `goal.md` | `67aada35affbf1c11ee13b14b5d5d79ee6ddb0c9536c97a80e51ec2bd2f1c369` |
| `decisions.md` | `a24de45ac7b4bba90141f13d860b5c2fa368aceb016985634d38cf7bb513c5c0` |
| `tools/bench_server.py` | `c6ad1b42024ac30edbd7fc31f69e95cf7b4bbfb57a1623422db1b919e551b7fd` |
| `tools/fetch_vad_assets.py` | `1fde3c7bd556e81dd902c392da879359819be5cfc060de337693c723c7f95d16` |
| `tools/vad_assets.json` | `d311bc593686b6e2d6e12c0898753ac9cbba5905a74bb67a4275667ba2cf8942` |
| `tools/vad_reference.mjs` | `5d3caf7cadbaa47fa02d2027fd8522c0b93e13b71602e5bbaac1136fe5df7809` |
| `tools/ipad_bench/vad.html` | `da2b5d27494ee27f14cb7e013b047a96cebe7c6a5ff6c0aa8102a93381a85997` |
| `tools/ipad_bench/vad.js` | `be616311cccb82f4c7485eb5fb87a9034e2c0403003cdefa3bd5166dec8fbc73` |
| `src/bench/vad_core.js` | `8455f5cd925a8b3a2ab95ec92914fe762abea8faeef28b9bfd662e7703220821` |
| `src/bench/vad_reference.json` | `0cdb3eff5253ade2f7e020906bc625707d05fa779c7aed41f65554e3846d5c71` |
| `tests/test_vad_core.mjs` | `543612410717bcd85c19b811006938bdabf1ca80884c69aa1218d3d3eb75fe31` |
| `tests/test_vad_assets.py` | `cf60331a788d7b1ab736939e35e424a8f2389bf5dfb7e2a40d457a93f9175079` |
| `validation/vad_probe.md` | `40d47a37335d2bd56678bb65affb1b8d79a8f58627a0bf4b0babb52c45b105f7` |
| `DEVELOPMENT_STATUS.md` | `5f65002921bcb7b55f195d02eea62b8367484ea0b3a09af12ddc4941299a318e` |
| `README.md` | `0e9006f1e6b9f859a0513b18b517b52e7ebe3f48200578fe4ce31f4080f5e56b` |

`vendor/` is unchanged: 16 files.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No audio device was
opened.

| Check | Status | Result |
|---|---|---|
| Python suite | PASS | 264 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs` | PASS | 101 pass |
| `reverts_bench.py` | PASS | 75 of 75 fail; both baselines pass |
| Headless Edge `?auto=1` (scratch `m008\hl_server4.py`, port 8096) | PASS | both PASS; outputs within 5×10⁻⁶; events include `wake_lock_held`; clock step 0.1 ms |
| On the iPad | **NOT_RUN** | |

## Reviewer permissions

These are unchanged from `packet.md`. Use loopback ports other than
8096–8099.
