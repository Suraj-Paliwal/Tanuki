# Review packet — M1-ipad-005, round 1

## Identity

- **Checkpoint:** `M1-ipad-005`, the first iPad audio bench under `goal.md`
  0.4.
- **Round:** 1.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer ID and output:** `R14`,
  `reviews/M1-ipad-005/goldfish-review-R14-round-1.md`.
- **Base commit:** `dfd4b5c`. Everything since then is uncommitted.
- **Digests:** the authority. They are taken of the working-tree files.

## What was built and why

`goal.md` 0.4 moved the experiment to Safari on the participant's iPad.
`decisions.md` D11 records the decision. M1 must now measure audio on the
iPad itself. The developer gave the target:

- iPad (A16), model MD4A4J/A, iPadOS 27.2.1;
- the built-in speaker and microphone, with an external loudspeaker only if
  needed;
- as room server, this PC or the developer's Lenovo Legion.

This checkpoint is the measurement tooling. **It has not run on the iPad.**
`validation/ipad_bench.md` describes the bench, the meaning and limits of
each figure, and the run procedure.

- `src/bench/onset.js` holds the pure analysis, tested in Node: the click,
  the detector, a gap-aware capture buffer, the trial analysis and the
  verdict. It is ported from `tools/check_audio.py`, so iPad and PC figures
  are made the same way, including R08–R10's suspect rules and the
  early-trigger rule.
- `tools/ipad_bench/` is the page (`index.html`, `bench.js`) and the
  AudioWorklet (`capture-processor.js`). The microphone opens only on a tap.
- `tools/bench_server.py` is a local HTTPS server. It serves an allowlist of
  files, saves analysis JSON only, requires a per-launch token, checks Host
  and Origin, and limits a request to 2 MB. `--make-cert` creates a
  name-constrained local CA and a server certificate.

Claim to check: the click figure is output delay plus capture delay. The
analysis argues that this sum, not output delay alone, is the participant's
extra silence beyond the pause threshold, because the pause timer sees speech
through the same capture path. The argument is in `validation/ipad_bench.md`
and the header of `onset.js`.

## Readiness questions

1. **Port fidelity.** Does `onset.js` implement the same click, detector
   (threshold, floor, sustain), windows, suspect rules (`at_window_start`,
   `before_clip_body`, `early_outlier`), shortfall rule, early-trigger rule and
   p95 as `check_audio.py`? Where it differs, is the difference intended and
   stated? Examples: the early-trigger rule is on the scheduled start, and the
   lead is measured from the scheduled start.
2. **The round-trip argument.** Is it sound? Is it stated with its
   assumptions, and not overstated? Could the shared-clock timeline place
   captured samples *earlier* than they were heard? If so, a PASS would be
   false.
3. **Capture integrity.** Are frame gaps listed and left as holes, never
   shifted or padded (D3)? Are the zero-run heuristic and its blind spot stated
   honestly? Does a damaged trial window keep that trial out of the figures?
4. **The page (`bench.js`, `capture-processor.js`).** Look for logic errors
   that the Node tests cannot reach:
   - the order of scheduling and timing in both modes;
   - how `startAt` is recorded when a timer fires late;
   - fault handling when the context stops mid-run;
   - whether any path posts audio, opens the microphone without the tap, or
     routes the microphone to the speaker.
5. **The server.** Check the allowlist, the token, Host and Origin, the size
   limit, JSON-only, and filenames that cannot collide or escape the output
   directory. Check the certificate properties (name constraints, EKU,
   lifetime). Can anything outside the allowlist be read? Can anything be
   written outside `validation/ipad_runs/`?
6. **Records.** Does `validation/ipad_bench.md` or `DEVELOPMENT_STATUS.md`
   claim anything that has not run?

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `84e989a4bf64cbc7b67d3d5d6e514d2dc7152a364a4a81277ac7374d1efb29af` |
| `tools/ipad_bench/index.html` | `67a0a337f3b68342e6da5ef2950a3af383a7ed448fad178ff6bd7a115f1b2709` |
| `tools/ipad_bench/bench.js` | `0b146d51b7e27d3f54c4f71ab2280e5f3d31950576eb7dfcbf809c8649510f04` |
| `tools/ipad_bench/capture-processor.js` | `13703128cdbf29d818f609d4fc89f3773d35b957c54503fbde0ff73169ab1be8` |
| `tools/bench_server.py` | `97d66ca83b2add96c042e54b3be9342d9078746febac07e87e21a3edbc73720f` |
| `tests/test_bench_onset.mjs` | `52e11d0e21f1e31b2516515ddf99b929f9356de525a9dac1d0c448481b23200c` |
| `tests/test_bench_server.py` | `71e52afec08a959f34602f8534f24e2667484c60048ed8a7e83d9a06af5a07e3` |
| `validation/ipad_bench.md` | `7a08d3edfbe77207f6340201e4c2f5558fabce684658f5749cdcea792a187ab7` |
| `DEVELOPMENT_STATUS.md` | `32b9aa17888dbc40d8cb7e8df15cc64a205f24a685d01fd86779efbe41cfa2d2` |
| `README.md` | `c1796f06bb1399d79a8c812ebaac815b28c4db6270e04aa0573cd971b9357468` |
| `.gitignore` | `e4c9910739b3c396ae66c2c315fbc5689cce26125c1b3d63faddcf2537e8c8a9` |

The reference files below are unchanged since `M0-platform-004`:

- `tools/check_audio.py`, the port source;
- `goal.md` 0.4;
- `decisions.md`.

## Evidence

Run from `09_nemotron` on 2026-12-01. No audio device was opened.

| Check | Status | Result |
|---|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | PASS | 239 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 51 pass |
| `node --check` on `bench.js` and `capture-processor.js` | PASS | parses |
| Revert script (`reverts_bench.py`, path below) | PASS | 26 of 26 reverts make their suite fail; the size-limit revert by a timeout, because the server waits for a body that never comes |
| TLS smoke test on loopback with a throwaway certificate: a client verifying against the generated CA, GET `/bench/`, then POST a result | PASS | both succeed |
| On the iPad | **NOT_RUN** | needs the developer |

The revert script is at
`C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\reverts_bench.py`.

Earlier misses, now fixed:

- **p95 rounding.** A JS p95 that used `Math.round` passed every test. It
  also differed from Python at n = 31, 71, …, where Python rounds the rank
  half to even. The port now uses half-to-even, and a test pins n = 31.
- **Two removed rules.** Removing the damaged-window exclusion went
  undetected, and so did removing the capture-integrity gate on the
  distribution. Both now have assertions.

## Reviewer permissions

- You may inspect, read and run commands: the tests, `node --check`, `git`
  read commands, hashing, and Python or Node in your own scratch copy.
- **Do not open any audio device.** Do not start `bench_server.py` on a
  network address; loopback in a scratch copy is fine.
- Do not use the web.
- Write nothing inside `09_nemotron` except your report.

## Still deferred

- R13-F01 and R13-F02, which go to M3.
- In-page VAD, M3's controller, and the avatar on the iPad.
- Every research-owned decision in `goal.md` §14.
