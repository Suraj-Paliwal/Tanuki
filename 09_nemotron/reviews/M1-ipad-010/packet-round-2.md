# Fix-verification packet — M1-ipad-010 round 2 (R26 findings)

## Identity

- **Checkpoint:** `M1-ipad-010`, round 2, fix verification.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R27`. Write the report to
  `reviews/M1-ipad-010/goldfish-fix-verification-R27-round-2.md`.
- **Under recheck:** [R26](goldfish-review-R26-round-1.md) findings
  `M1-ipad-010-R26-F01` … `F09`.
- **Dispositions:** [resolution.md](resolution.md). F02 was put to the
  developer: is conversation mode bilingual? It is recorded as open.
- **Base commit:** `bd350d1`.
- **Earlier packet:** [packet.md](packet.md).

## Readiness questions

1. Is each of R26-F01 and F03–F09 fixed by the stated mechanism? Does each
   new test fail when its fix is reverted? In particular:
   - the serve-time recheck;
   - HTTP status per download;
   - the crash breadcrumb (read only);
   - warm-up excluded from the steady figures;
   - the paced run and its lateness;
   - the SIMD test;
   - the reference check and its NaN fix;
   - the filter, index and decimate tests;
   - the CLI and `--check` tests.
2. **The reference.** Is `src/bench/vad_reference.json` reproducible with
   `node tools/vad_reference.mjs --write`? Is 10⁻³ a sound tolerance for
   Safari against Node with the same WebAssembly runtime? Could the reference
   hide a bug shared by the page and the reference script? Both use
   `vad_core`'s `Framer` and `probeSignal`.
3. **The paced run.** Is `setTimeout` scheduling at 16 or 32 ms a fair proxy
   for the live pace? Is start lateness meaningful under Safari's timer
   clamping?
4. **The records.** Are the goal, decisions and record changes accurate,
   with no overstatement? Is the breadcrumb's "not exercised" honest?
5. **Regression only.** Do R14–R26's guarantees still hold? In particular,
   `vendor_routes` now returns 3-tuples. Run the earlier revert suites.

## Snapshot

| Path | SHA-256 |
|---|---|
| `goal.md` | `1aa3615957373ed2ef9e52e27be73875cfe5f18d9de5e1e1ba3f041cc394ddfc` |
| `decisions.md` | `a24de45ac7b4bba90141f13d860b5c2fa368aceb016985634d38cf7bb513c5c0` |
| `tools/bench_server.py` | `27f4e030d9bf95e6607ee22cced8243800aee58e0172516e2fa2addb59683846` |
| `tools/fetch_vad_assets.py` | `1fde3c7bd556e81dd902c392da879359819be5cfc060de337693c723c7f95d16` |
| `tools/vad_assets.json` | `d311bc593686b6e2d6e12c0898753ac9cbba5905a74bb67a4275667ba2cf8942` |
| `tools/vad_reference.mjs` | `5d3caf7cadbaa47fa02d2027fd8522c0b93e13b71602e5bbaac1136fe5df7809` |
| `tools/ipad_bench/vad.html` | `da2b5d27494ee27f14cb7e013b047a96cebe7c6a5ff6c0aa8102a93381a85997` |
| `tools/ipad_bench/vad.js` | `efd920db0808486b442f883b398c1f20b4ebfcff505ab839cceba653bc61844f` |
| `src/bench/vad_core.js` | `2af63917472bad8de3e39334ee7659c613b484d7c6a381f8d0fe74b5efc7ad6e` |
| `src/bench/vad_reference.json` | `0cdb3eff5253ade2f7e020906bc625707d05fa779c7aed41f65554e3846d5c71` |
| `tests/test_vad_core.mjs` | `0fcce8e0be34cbf382d7633569b3b4951818ae57583eebc9f054b2ba428c0c74` |
| `tests/test_vad_assets.py` | `c2b26874b272de577a54e49a4415ba334e6c0d12831e2b9eaa62fe97a559e705` |
| `validation/vad_probe.md` | `f69bfc62632c3d59d7e152e0286debad9a0494d591b46c2e1935cae23a051c68` |
| `DEVELOPMENT_STATUS.md` | `6533fd61817fdb57ba1c93d37e6019e3cc4bc093f994ed03e96116628f313679` |
| `README.md` | `0f791f73a215310fc43deb4fc9abb0af94b5f9ec616dc7ef98072208a33083f4` |

`vendor/` is unchanged: 16 files, which `fetch_vad_assets.py --check`
verifies.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No audio device was
opened.

| Check | Status | Result |
|---|---|---|
| Python suite | PASS | 264 OK; three repeat runs clean |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs` | PASS | 100 pass |
| Headless Edge `?auto=1` (scratch `m008\hl_server.py`, port 8099; virtual-time budget 200000) | PASS | both detectors pass burst and paced; reference within 5×10⁻⁶ |
| The same with the model withheld (scratch `m008\hl_server2.py`, port 8098, last argument the route without its leading slash) | PASS | "model fetch: HTTP 404"; TEN still passes |
| On the iPad | **NOT_RUN** | |

The scratch scripts are under
`C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\m008\`.

## Reviewer permissions

These are unchanged from `packet.md`.
