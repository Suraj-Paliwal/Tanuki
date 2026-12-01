# iPad audio bench — M1 under goal.md 0.4

Checkpoint `M1-ipad-005`, opened 2026-12-01. **Nothing in this record has
run on the iPad yet.** It describes the bench, what each figure means, and
how to run it. Results will be added below as they arrive, each with the JSON
file the server saved.

## Target configuration (developer, 2026-12-01)

- **iPad:** iPad (A16), model number MD4A4J/A, iPadOS 27.2.1. The Safari
  version is read from the page's user agent and recorded with each result.
- **Audio:** the iPad's built-in speaker and microphone. An external
  loudspeaker is added only if the built-in one proves unsuitable. No
  headphones (`goal.md` 0.4).
- **Room server:** this PC (DESKTOP-8T0BN7E) or the developer's Lenovo
  Legion laptop. The bench uses this PC. Each machine needs its own
  certificate for its own address.

## What the bench measures

Files:

- `tools/ipad_bench/index.html`, `bench.js` and `capture-processor.js`: the
  page and its AudioWorklet;
- `src/bench/onset.js`: the analysis, tested in Node;
- `tools/bench_server.py`: the local HTTPS server.

1. **Click test**, in two modes. A 2 kHz click with 10 ms of leading silence
   (the same as `tools/check_audio.py`) plays through the speaker. The page
   finds it in the microphone capture, using the same detector rules.
   - **Scheduled ahead:** `start(deadline)` is called 100 ms early.
   - **Started at the deadline:** the main thread waits for the deadline,
     then calls `start()`. This adds the main thread's timer lateness.
2. **Capture test.** Records for N seconds and checks the capture for frame
   gaps and for runs of exact zeros. It logs page and audio-context events:
   visibility, state changes, track mute and end. Lock the screen or switch
   apps during the run to see what Safari does.

### What the click figure is

Playback and capture share one `AudioContext` clock. The measured onset is
therefore:

> output delay + capture delay (+ the speaker-to-microphone distance)

It is **not** output delay alone. The pause timer sees the participant's
speech through the same capture path, so their speech end is also seen late
by the capture delay. The measured figure is the extra silence a participant
gets beyond the configured threshold. That is the quantity the 100 ms
candidate target is about (`decisions.md` D11).

This depends on two assumptions:

- the click and the participant's speech share the capture path;
- the capture timeline places samples by the context frame at which the
  worklet received them.

Neither has been confirmed on the iPad yet.

The second assumption needs the worklet to number its frames from the audio
thread's `currentFrame`. If the worklet must count frames itself, samples can
be placed earlier than they were heard. In simulation that turned a true
130 ms into 80 ms. A run on counted frames is therefore never better than
INCONCLUSIVE (R14-F02).

**The target is judged net of the click's 10 ms lead.** The lead is a
property of this test clip; the study's prompt brings its own (an M2 asset
property). `tools/check_audio.py` judges its gross p95, which is stricter by
the lead. Every result gives both figures (R14-F03). **When M2 freezes the
study prompt, its own leading silence must be added** before comparing with
the same target: the participant hears the prompt's first sound, not the
start of its file.

**For M3:** the round-trip argument holds only if the pause timer computes
the deadline from the capture-frame label of the speech end, the same
labelling this bench uses. A deadline taken from a main-thread timer or the
wall clock would not share the capture delay, and the figure here would not
apply.

### Its limits

- **Dropouts and suspension.** A capture counts as continuous only if all of
  these hold:
  - it has no frame gaps;
  - the worklet received input on every quantum;
  - it covers the whole run at both ends, to within 0.1 s;
  - the audio clock kept pace with the wall clock, to within 0.25 s. The
    wall clock is the larger of `performance.now()` and `Date.now()`, because
    `performance.now()` may stop while an Apple device sleeps (R15-F01). This
    is what catches a screen lock that suspends the context;
  - no event during the run says the audio or the microphone stopped:
    context suspended, interrupted or closed, track muted or ended, page
    hidden by `pagehide`, Stop, or a run fault;
  - it has no run of exact zeros of 10 ms or longer after its first 200 ms.

  How Safari behaves when the microphone stops is **unverified**: it might
  stop the worklet, pass no input, or pass zeros. The zero-run rule covers the
  last case only as a heuristic. A dropout that Safari fills with low noise
  rather than zeros would not be seen (R14-F01).
- **Voice processing.** Safari's echo cancellation, noise suppression and
  automatic gain are requested **off**. What was actually applied is in each
  result's `track_settings`; read that, do not assume it.
- **Output latency.** Safari's reported `outputLatency` and `baseLatency` are
  recorded for comparison. They are estimates, not measurements.
- **The context-versus-wall-clock rate** in the capture test is
  informational. It is not a calibrated drift measurement.

## Data handling

- No audio leaves the iPad. The page keeps the capture in memory for the
  analysis and discards it, and the server accepts only JSON objects under
  2 MB.
- Results are saved in `validation/ipad_runs/`, with the SHA-256 digests of
  the bench files that produced them.
- The local CA key in `.bench-cert/` is gitignored. Remove the certificate
  profile from the iPad when bench work ends.

## How to run it (developer present)

1. On this PC, once: `python tools/bench_server.py --make-cert`. It prints
   the CA's SHA-256 fingerprint. Run it again if the PC's address changes,
   then reinstall the certificate.
2. Start the server. The first time, use
   `python tools/bench_server.py --serve-ca`; after that, leave out
   `--serve-ca`. It prints the addresses and, with `--serve-ca`, the
   fingerprint. Windows may ask to allow Python on the network: allow it for
   **private** networks only.
3. On the iPad, the first time only:
   - open the printed `http://…:8080/` address in Safari, and download
     `ca.crt`;
   - Settings > General > VPN & Device Management: open the profile and tap
     **More Details**. **Check that its SHA-256 fingerprint matches the one
     the PC printed.** The download is not protected. If the fingerprints
     differ, another machine on the network substituted its own CA: delete
     the profile and stop (R14-F06). If they match, install it;
   - Settings > General > About > Certificate Trust Settings: turn on full
     trust for "Tanuki bench local CA".
4. On the iPad, open the printed `https://…:8443/bench/?t=…` address. Tap
   **Start audio and microphone** and allow the microphone. The red
   "MICROPHONE ON" label shows while it is on.
5. Set the iPad volume to the study level. Keep the room quiet. Run
   **Clicks: scheduled ahead**, then **Clicks: started at the deadline**.
   Each takes about 22 s.
6. Run **Capture** for 30 s. Run it again, locking the screen for about 5 s
   in the middle.
7. Tap **Stop**. Stop the server with Ctrl+C. Stop is safe during a run:
   the run ends as a fault and saves what it has.

If the iPad cannot reach the PC, the network may isolate its clients. Many
campus and guest Wi-Fi networks do. A phone hotspot or a small router shared
by both devices avoids that.

## Results

None yet.
