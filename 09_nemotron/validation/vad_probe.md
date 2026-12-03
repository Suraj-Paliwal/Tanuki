# Speech detector on the iPad: prior work and the load-and-cost probe (M1-ipad-010)

Under `goal.md` 0.5 (bilingual, D12). M1 still lists "in-page VAD cost" as
unmeasured on the iPad. `goal.md` section 5 names Silero VAD through ONNX
Runtime Web as the initial choice, to be verified on the target iPad before
it is pinned. This record covers the first step: can the detector load and
run in Safari on this iPad at all, and how long does each call take?

## Prior work (searched 2026-12-02)

These are sources, not measurements made here. Vendor claims are labelled
as such.

**Whether it runs on iOS.**

- A WebKit report says Safari 26.2 on iOS enters a WebAssembly memory-leak
  state that can end in out-of-memory crashes. Per the reporter, many ONNX
  Runtime Web models that worked on iOS 18 fail on iOS 26
  ([WebKit 304810](https://bugs.webkit.org/show_bug.cgi?id=304810)).
- onnxruntime-web 1.19.0 ran out of memory on iOS and iPadOS 17.6.1 where
  1.18.0 worked. A maintainer called it a Safari bug fixed in iOS 18.0
  ([onnxruntime #22086](https://github.com/microsoft/onnxruntime/issues/22086)).
- A JS Silero library's README claims ONNX Runtime WebAssembly has been
  "broken on iOS Safari since iOS 16.4+". This is an unverified vendor
  claim
  ([silvero-vad-js](https://www.pkgstats.com/pkg:@jorastechnologies/silvero-vad-js)).

The target runs iPadOS 27.2.1, so whether the detector runs at all is the
first question. The probe tests two ONNX Runtime versions.

**Japanese, and the end of speech.**

- A vendor case study (Agora, which develops TEN VAD) reports a Japanese
  captioning app that dropped Silero because it "often cut off sentence
  endings", and switched to TEN VAD
  ([Agora blog](https://www.agora.io/es/blog/the-open-source-vad-upgrade-that-benefits-billions-of-live-stream-viewers)).
  This matters here: the pause timer starts from the end of speech (`goal.md`
  section 7). A clipped sentence-final particle would start it early.
- I found no independent benchmark of Silero on Japanese.
- A diarization system had to lower Silero's threshold for Hindi, a
  language missing from its training data
  ([DISPLACE 2023](https://arxiv.org/pdf/2406.15516)). An Italian study
  found Silero generally better than WebRTC VAD
  ([IJCoL](https://journals.openedition.org/ijcol/2261)).

**Older adults.**

- A 2025 study of a care-home robot found that deep-learning VAD (Silero)
  misses speech in noise or music, where rule-based VAD over-detects. Noise
  suppression before the detector helped
  ([ICAIIT 2025](https://opendata.uni-halle.de/bitstream/1981185920/121165/1/1-1-ICAIIT_2025_13%281%29.pdf)).
- Older speakers' hesitations and irregular pauses are documented for ASR
  ([Berkeley AgeVoice](https://www.ischool.berkeley.edu/projects/2025/agevoice-evaluating-voice-ai-aging-place)).
- I found no study that checks VAD speech-end boundaries against human
  annotation for older adults.

**Delay.** A browser VAD write-up treats the post-speech hold ("redemption"
or hangover) as the largest delay under the developer's control
([Micdrop](https://micdrop.dev/blog/voice-activity-detection-browser)). That
is why the detector's own delay and the hold setting are measured
separately (D4: the threshold is added once).

## Consequences for the plan

1. **First, can it run.** The probe in this checkpoint answers that. It
   loads both detectors and times them on synthetic audio, without the
   microphone.
2. **Compare at least two detectors.** Silero VAD v6.2.3 (MIT) is the goal's
   choice. TEN VAD is an alternative with a browser build, under Apache 2.0
   with additional conditions.
   - Condition 2 allows use "solely to create and enable deployment of your
     Application(s) solely for your benefit and the benefit of your direct
     End Users". Condition 1 excludes competing with Agora.
   - A university study's own app appears to fit. But this is not a
     standard open-source licence, so the university should confirm it
     before TEN VAD is chosen for deployment. Comparing it in development
     is within these terms.
3. **Accuracy in both languages, offline.** This is a later checkpoint. The
   same ONNX Runtime Web build and model run under Node 24 on the PC, so
   labelled Japanese and English speech can be scored with exactly the
   runtime the iPad uses. `node tools/vad_reference.mjs` on this PC gave
   (R26-F09):
   - Silero session creation: 253 ms (1.31.1) and 234 ms (1.22.0);
   - Silero per call: 0.344 ms and 0.312 ms on average;
   - identical Silero outputs on the two runtime versions;
   - TEN VAD: 0.100 ms per hop.

   These timings are for this PC only, not the iPad.
   - The corpora must have licences that permit research use.
   - Where each detector places the end of speech matters most: soft
     Japanese sentence endings, and quiet or hesitant speech.

## Assets (pinned)

`tools/vad_assets.json` lists 16 files with URL and SHA-256.
`python tools/fetch_vad_assets.py` downloads them into `vendor/`, which is
gitignored, and rejects any mismatch. `--check` verifies without
downloading.

| Asset | Version | Pin | Licence |
|---|---|---|---|
| onnxruntime-web | 1.31.1 (2026-10-26) | npm via jsdelivr; hashes from jsdelivr's package listing, matched on download | MIT (`package.json`) |
| onnxruntime-web, fallback | 1.22.0 (2025-05-09), the version the common `vad-web` wrapper documents | same | MIT |
| Silero VAD model | v6.2.3 (2026-09-23), tag commit `5cd79456` | SHA-256 at first download | MIT (`LICENSE`) |
| TEN VAD web build | commit `877d9cfa` (2025-12-02) | SHA-256 at first download | Apache 2.0 with additional conditions (`LICENSE`, `NOTICES`) |

**Pinning rule.** Take only releases at least two weeks old, and pin
each file by version, tag commit or commit, never by branch. Silero v6.3
(2026-11-23) was less than two weeks old, so v6.2.3 was taken. Release
dates were read from npm and GitHub; this review cannot recheck them, as it
has no web access.

**Licences in deployment.** The choice of detector and TEN VAD's licence
are a `goal.md` section 14 decision, for the university and the developer
(R26-F03). That includes TEN's BSD notices, which must ship with it.

Only `.mjs`, `.js`, `.wasm` and `.onnx` files are served. The bench server
serves each only if its SHA-256 matched the manifest when the server
started. It checks the file again each time it serves it: a file changed
after start is refused with HTTP 500 (R26-F04). Anything else is listed as
"not served" at start.

Each result records:

- the manifest's digest;
- the digest of every file as it was served;
- when each file was served (`bench_files_served_at_utc`). The served
  record covers the server session, so the times tell which page load a
  result belongs to.

## The probe (`/bench/vad.html`)

**What it does.**

- It does not open the microphone. It feeds a deterministic 16 kHz
  synthetic signal (`vad_core.probeSignal`): alternating quiet seconds and
  seconds of a modulated harmonic tone. It is not speech.
- **Silero:** ONNX Runtime Web on the WebAssembly backend, with
  `numThreads = 1`, so no cross-origin isolation is needed. Each call is
  64 context samples + 512 new ones (32 ms), with the recurrent state
  carried between calls, as in Silero's own wrapper.
- **TEN VAD:** its WebAssembly module, with int16 hops of 256 samples
  (16 ms). The build exports only raw heap views, not the `getValue` or
  `UTF8ToString` its `.d.ts` declares, so the page reads memory directly.

**Each run has two parts** (R26-F06):

- **Burst:** every call back to back over the 30 s signal. This gives the
  cost per call.
- **Paced:** one call per frame of audio at the live pace, for 30 s, or
  5 minutes in run 3 ("Silero, 5 minutes"). It records how late each call
  starts and the mean call time per minute, so a leak or throttling that
  builds up is visible.

**What it records.**

- import, model-fetch and session-create times;
- **the first 5 calls, reported separately.** The steady figures exclude
  them: median, p95, maximum, calls over their audio budget, and the mean.
  In the burst part, the mean is exact even when the clock is too coarse
  to time one call, because the calls run back to back. In the paced part
  it is not (R29-F01): see "iPad results".
- the measured clock step of `performance.now()`;
- WebAssembly SIMD support, tested with a module that uses a SIMD
  instruction;
- every error and the stage where it failed. A failure is saved too,
  because it is the key result. Each download's HTTP status is checked, so
  a missing model fails at "model fetch" with its status (R26-F05).

**Crash breadcrumb** (R26-F05). If Safari kills the page, for example out
of memory, nothing can be posted at the time. The stage reached is kept in
`localStorage`, and the next load of the page posts an `INTERRUPTED`
result naming it.

**Reference check** (R26-F07). Every output is compared with
`src/bench/vad_reference.json`, which `node tools/vad_reference.mjs
--write` computes from the same pinned assets under Node. A run passes only
if every output matches within 10⁻³. A test shows that resetting Silero's
state on every call fails this check, where a mean of quiet and active
seconds would not catch it.

**Screen** (R27-F01). The page holds a screen wake lock during a run and
records every visibility change, `pagehide` and wake-lock event in the
result. The release the page asks for at the end of a run is marked
`end_of_run` (R28-F01). A run during which the page was hidden, or the lock
was released before the end, does not PASS; Safari releases the lock when
the page is hidden. Without a wake lock at all, the run shows and records a warning
rather than failing, since a screen lock would still hide the page and fail
it (R29-F02). The page tells the developer to set Auto-Lock to Never.

**Options.** `?ort=1.22.0` selects the fallback runtime. `?auto=1` runs both
detectors (30 s paced) after the page loads.

**Plumbing for the live stage** (`src/bench/vad_core.js`, tested in Node):

- a streaming 48 → 16 kHz converter. The default is a 63-tap low-pass
  (cutoff 7.2 kHz) before keeping every third sample, with an index map
  back to the capture. In tests, tones at 300 Hz, 1 kHz and 3 kHz pass
  within 3%, and a 12 kHz tone, which plain decimation folds to 4 kHz, is
  removed.
  Silero's own plain decimation is kept as an option, to compare. Tests
  pin the cutoff (5 kHz passes, 10 kHz is removed), the exact index map at
  the filter's 31-sample delay, and phase across chunks in both modes
  (R26-F08).
- framing with context;
- int16 conversion;
- timing summaries.

## Evidence

| Check | Status | Result |
|---|---|---|
| `node --test tests/test_vad_core.mjs` | PASS | 12 tests, including the stored reference reproduced from the pinned assets and the state-reset bug failing it |
| `python -m unittest tests.test_vad_assets` | PASS | 10 tests: the manifest and its pin pattern, fetch and `--check`, the server's vendor routes, a running server refusing a file changed after start without recording it as served, and the start-up printout |
| `python tools/fetch_vad_assets.py --check` | PASS | 16 of 16 match |
| `node tools/vad_reference.mjs` | PASS | figures above (this PC) |
| Probe page in headless Edge, loopback server, `?auto=1` | PASS, functional only | both detectors run burst and paced. Outputs match the reference within 5×10⁻⁶. Headless virtual time freezes the clock, so its timings mean nothing. The clock step read 0.1 ms in the first run and `null` in the second, once virtual time had frozen it (R28-F03) |
| The same, with the model file withheld | PASS | Silero fails at "model fetch" with "HTTP 404"; TEN VAD still passes |
| Wake lock (R28-F01, headless, 2026-12-02) | PASS | the end-of-run release is marked `end_of_run: true`, and both detectors pass. With the page patched to release the lock 50 ms into the run (then restored), both detectors fail with "the screen wake lock was released before the run ended" |
| No wake lock (R29-F02, headless, 2026-12-02) | PASS | with the wake-lock request patched out (then restored), both detectors pass and the result carries, and the screen shows, "warning: no screen wake lock…". Not covered by an automated test |
| Crash breadcrumb | PASS (R27, headless) | a run cut off mid-probe was reported as `INTERRUPTED` at stage "paced" on the next load. A real out-of-memory kill on the iPad is not exercised. Since R28-F01 and R29-F03 the breadcrumb also records whether and when the page was hidden (`hidden_during_run`, `hidden_at_iso`) and whether it was then unloaded (`unloaded`), which a reload or a closed tab also causes. Since R30-F02 these marks are carried over when a later stage rewrites the breadcrumb. R29 and R30 exercised them headless with patched pages: a simulated hide sets the hidden flag, and a reload reports `INTERRUPTED` with `unloaded: true`. Whether Safari on the iPad fires `pagehide` on a screen lock or an app switch is not known, so on the iPad "hidden without `unloaded`" is not shown to occur |
| On the iPad | **PASS**, 4 of 4 runs | see "iPad results" below |

## iPad results (2026-12-02)

The developer ran the probe page on the iPad in Safari 27.2. The user agent
reports itself as desktop Safari, which is normal for iPadOS. Auto-Lock was
set to Never. The page reported 4 hardware threads, WebAssembly SIMD
present, no cross-origin isolation, and a clock step of 1 ms for
`performance.now()`.

The iPad was served `vad.html` `da2b5d27…` and `vad.js` `be616311…`, the
M1-ipad-010 versions. Both changed afterwards under R28-F01 (the end-of-run
mark, the breadcrumb's visibility and the Auto-Lock line), so these runs
predate them. `vad_core.js`, `vad_reference.json`, `vad_assets.json`, the
server and every vendor file it served match the current files byte for
byte.
In every run, the page stayed visible and the wake lock was released only
at the end of the run, about 30 s (or 300 s) after it was taken. The page
did not yet mark that end-of-run release (R28-F01, fixed after these runs),
so this was read from the timestamps.

| Run (result file in `validation/ipad_runs/`) | Status | Load | Steady mean per call, burst / paced | Paced: slowest call; start lateness | Reference |
|---|---|---|---|---|---|
| Silero, ORT 1.31.1, 30 s (`20261202T021241Z`) | PASS | import 25 ms, model fetch 78 ms, session 367 ms | 0.19 / 2.02 ms of a 32 ms frame | 3 ms; 3 ms (max 3) | max diff 5.0×10⁻⁶ |
| TEN VAD, 30 s (`20261202T021334Z`) | PASS | import 35 ms, module 44 ms | 0.096 / 0.98 ms of a 16 ms hop | 1 ms; 4 ms (max 5) | max diff 5.0×10⁻⁶ |
| Silero, ORT 1.31.1, 5 minutes (`20261202T022001Z`) | PASS | session 49 ms (second load in the same page) | 0.17 / 2.00 ms | 3 ms; 3 ms (max 9) | max diff 5.0×10⁻⁶ |
| Silero, ORT 1.22.0, 30 s, after reload (`20261202T022201Z`) | PASS | import 30 ms, model fetch 80 ms, session 345 ms | 0.18 / 1.73 ms | 2 ms; 5 ms (max 5) | max diff 5.0×10⁻⁶ |

No call in any run went over its frame budget, and no call started more
than one frame late. There were no page errors.

**What this shows.**

- Both detectors load and run on this iPad under Safari 27.2, on both ONNX
  Runtime versions, and give the same outputs as Node on the PC.
- **Back to back,** Silero takes 0.17–0.19 ms per 32 ms frame and TEN VAD
  0.096 ms per 16 ms hop, under 1% of the frame either way. These means
  are not biased by the 1 ms clock; their sampling error is about
  ±0.02 ms (R31-F01).
- **At the live pace** the cost is still small, but only bounded, not
  measured (R29-F01, R30-F01, below). The true time of a call lies within
  1 ms of its reading, so:
  - **on average**, Silero takes at most 3.02 ms of each 32 ms frame
    (9.4%), and TEN VAD at most 1.98 ms of each 16 ms hop (12.4%);
  - **the slowest call** read 3 ms for Silero, so it took under 4 ms
    (12.5%), and 1 ms for TEN VAD, so under 2 ms (12.5%).
- Over 5 minutes, Silero's paced per-minute means read 2.00, 2.00, 2.00,
  2.01 and 2.00 ms, and no call read over 3 ms. A slowdown of a whole
  millisecond or more would have shown; a smaller one might not.

**What it does not show.**

- **The clock step is 1 ms**, so a single call cannot be timed below that.
  The medians and maxima are in whole milliseconds.
- **The paced means are not exact** (R29-F01). Averaging a 1 ms clock over
  many calls is exact only if the calls start at random points within a
  clock tick. Back to back they do. A paced call starts from a timer, and
  here it seems to start at the same point in the tick every time. In the
  first run, start lateness had median, p95 and maximum all 3 ms, so at
  least half the calls started exactly 3 ms late (the files keep only these
  summaries). Three of the four paced means are within 0.03 ms of a whole
  number (2.021, 0.979, 2.001). So a paced call's true time is only known
  to lie within 1 ms of its reading, and a paced mean within 1 ms of its
  reading: Silero's between 1.02 and 3.02 ms on ORT 1.31.1 (2.02 read) and
  between 0.73 and 2.73 ms on 1.22.0 (1.73 read); TEN VAD's between 0 and
  1.98 ms (0.98 read). Paced calls may be slower than back-to-back ones,
  for example because the CPU idles between them, but by how much is not
  known.
- **Before the live stage plans with a paced figure, it must be measured
  in a way the clock cannot bias.** One way: time a group of back-to-back
  calls in each slot, so that each timing spans many clock steps. Whether
  the audio thread's own clock is fine enough in Safari is not known and
  would need checking first.
- **Start lateness** of 3–5 ms is Safari's timer scheduling, not detector
  cost. The live stage takes audio from the audio thread, not from
  `setTimeout`, so this figure does not carry over.
- **Memory is not measured.** Safari gives the page no memory figure. The
  reported iOS memory leak with WebAssembly would show as a crash or an
  `INTERRUPTED` result; none happened in about 7 minutes of runs, but a
  45-minute session is longer than that.
- **The input is synthetic, not speech, and no microphone was used.** Live
  microphone cost, end-of-speech delay and accuracy in Japanese and English
  are later checkpoints.
- **This is one iPad on one day.**
