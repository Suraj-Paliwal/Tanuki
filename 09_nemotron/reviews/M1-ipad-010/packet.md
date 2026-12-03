# Review packet — M1-ipad-010, round 1

## Identity

- **Checkpoint:** `M1-ipad-010`, round 1.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer ID:** `R26`.
- **Report:** `reviews/M1-ipad-010/goldfish-review-R26-round-1.md`.
- **Base commit:** `bd350d1` ("M1:m6").
  - `git diff bd350d1` and the untracked files show everything since then.
  - That also includes `M1-ipad-009`, which is complete, and the
    `M1-ipad-008` completion records. Both are out of scope here, except
    for regression.
- **Digests:** the authority for this review. They are of working-tree
  files.

## Background

- **The request.** The developer asked to move on to the speech detector
  ("VAD cost", `goal.md` M1). The developer also asked that prior work on
  the internet be checked, and that the work cover Japanese and English.
- **The developer's decisions.** Asked what "bilingual" covers, the
  developer chose **the whole experiment**: `decisions.md` D12 and
  `goal.md` 0.5. The developer also approved downloading pinned copies of
  ONNX Runtime Web and Silero VAD, and reading TEN VAD's licence to decide
  whether to compare it.

## Scope

1. **D12 and `goal.md` 0.5.**
   - Change note: whole experiment bilingual. The protocol, English
     materials and English voice are research-owned.
   - Three new rows in section 14.
   - The section text is not yet rewritten, and the change note says so.
2. **Prior work and plan:** `validation/vad_probe.md`. It gives sourced
   findings on:
   - iOS WebAssembly failures;
   - Silero clipping Japanese sentence endings (a vendor report);
   - older adults' speech;
   - the post-speech hold.

   It also gives the consequences for the plan, and the TEN VAD licence
   reading.
3. **Pinned assets.**
   - `tools/vad_assets.json`: 16 files, URLs and SHA-256.
   - `tools/fetch_vad_assets.py`: download, verify, `--check`.
   - Everything goes into gitignored `vendor/`.
4. **Server** (`tools/bench_server.py`).
   - Three probe routes.
   - `vendor_routes()`: only `.mjs`, `.js`, `.wasm` and `.onnx` files, only
     under `vendor/`, and only if their SHA-256 matches at start.
   - `bench_digests` records the manifest's digest.
   - `main()` prints the probe URL and any refused asset.
5. **Probe page** (`tools/ipad_bench/vad.html`, `vad.js`).
   - No microphone.
   - A 30 s synthetic signal through Silero (ONNX Runtime 1.31.1 or 1.22.0)
     and through TEN VAD.
   - Load and per-call timing, and a sanity check.
   - Failures are saved too.
   - `?auto=1` runs both probes on load.
6. **`src/bench/vad_core.js`:**
   - 48 → 16 kHz FIR, or plain decimation;
   - framing with context;
   - int16 conversion;
   - timing summary;
   - the probe signal.
7. **Tests:** `tests/test_vad_core.mjs` (9) and `tests/test_vad_assets.py`
   (6).

## Readiness questions

1. **Decision record.** Do D12 and `goal.md` 0.5 record the developer's
   choice accurately? Do they keep research-owned items research-owned, and
   avoid overstating what has been done? Is anything in the goal now
   contradicted and not flagged?
2. **Prior work.** Are the sources cited fairly, with vendor claims
   labelled and nothing overstated? You have no web access, so judge only
   internal consistency and labelling. Say which claims you could not
   check.
3. **Assets and supply chain.**
   - Are the pins sound: versions, commits, no branch URLs?
   - Can a tampered or missing file reach the iPad?
   - Is the "at least two weeks old" rule respected? Silero v6.3 is 9 days
     old, so v6.2.3 was taken.
   - Is the TEN VAD licence reading reasonable and flagged for the
     university?
4. **Server.**
   - Does serving `vendor/` widen what can be fetched beyond the listed
     files?
   - Are content types right for module and WebAssembly loading in Safari?
   - Is hashing about 60 MB at start acceptable?
   - Is the per-GET hash of a 15 MB file a problem?
5. **Probe page.** Will it measure what it claims?
   - Per-call time around an `await`ed `session.run`, which includes
     microtask scheduling.
   - Yielding every 50 or 100 calls.
   - `numThreads = 1`.
   - The Silero tensor shapes and the state carried between calls.
   - The TEN heap reads.
   - Does a failure at each stage get saved?
   - Is the sanity check honestly described as not accuracy?
6. **`vad_core.js`.** Are the filter, the index map
   (`inputIndexOf = 3k − 31`) and the framing correct, and are the tests
   strong enough? Revert a few key lines and check that the tests fail.
7. **Regression only.** Do the existing bench page and the server's
   earlier guarantees still hold? Run R14–R25's suites:
   - `reverts_bench.py`, at the path in
     `reviews/M1-ipad-005/packet.md`. Note that 3 of its reverts were
     retargeted in M1-ipad-008.
   - `m008\reverts_008.py`.

## Snapshot

| Path | SHA-256 |
|---|---|
| `goal.md` | `640ef983d42e18e7ed44287b09f80906219eb750d25b801e11c670c9a7ee8e80` |
| `decisions.md` | `0df0d62ad8452e59dcaf8ff0c53123c32ccb07c9cc0f08b2130f615a3740a413` |
| `tools/bench_server.py` | `9b5b7e0d7bf4402e7a049528958c8229a18dbea42e69f38b1738e91515230dd4` |
| `tools/fetch_vad_assets.py` | `ec8098b26562cced4a12736706f4097bb6f0fcc509885d38a338fef948c9c0b0` |
| `tools/vad_assets.json` | `d311bc593686b6e2d6e12c0898753ac9cbba5905a74bb67a4275667ba2cf8942` |
| `tools/ipad_bench/vad.html` | `8979a7fa432c4584f6ce16b13d6c7a439b1d56f60289053ba3045dd97baec381` |
| `tools/ipad_bench/vad.js` | `ba961e7609162fe2c35eceb51ca72023ca8169b222e62d19ed40336817a8e245` |
| `src/bench/vad_core.js` | `4d04de8f00a00be34e9ddb3c4e419644a933b3c36093f08e85a3c2397a14f1d6` |
| `tests/test_vad_core.mjs` | `de29c46026397d888e31944e71747b8eced7d863b363b0bae13ccead6ad6bd0d` |
| `tests/test_vad_assets.py` | `7b79051062e75b91a08280a19a6e209ce4e74e94f5b308ac4197fe8a40b19c4c` |
| `validation/vad_probe.md` | `c7fe133692791593cc4677943c3fe926b6624006f26cd9314589198453244a07` |
| `DEVELOPMENT_STATUS.md` | `9ab34b6d1d5b98c2fd9c1794c6f475bc27ee7783cc9a05978c14b1f28cf65ea3` |
| `README.md` | `46f4ef9c6697df7bb1d00d4384d982c2ae5b573febc03b97875ab7ba9c7ee339` |

`vendor/` holds the 16 downloaded files. They are gitignored;
`python tools/fetch_vad_assets.py --check` verifies them against the
manifest.

## Evidence

All checks were run from `09_nemotron` on 2026-12-02. No audio device was
opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 261 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs` | PASS | 98 pass |
| `python tools/fetch_vad_assets.py --check` | PASS | 16 of 16 ok |
| Probe page in headless Edge against a loopback HTTP server, `?auto=1`, both ONNX Runtime versions | PASS, functional only | both detectors run; results saved. The clock is frozen under virtual time, so the timings are 0 |
| On the iPad | **NOT_RUN** | |

The headless check is reproducible:

- the server script is at
  `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\m008\hl_server.py`;
- run Edge with
  `--headless=new --virtual-time-budget=60000 --dump-dom "http://127.0.0.1:8099/bench/vad.html?t=hl&auto=1"`.

## Reviewer permissions

- Inspect only, in a scratch copy, on loopback only.
- Do not open any audio device.
- Do not use the web. The prior-work sources are cited, not for you to
  fetch.
- Write nothing inside `09_nemotron` except your report.
- You may run headless Edge or Chrome against a loopback server, with
  scratch profile and output directories.
