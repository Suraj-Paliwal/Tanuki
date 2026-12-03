# iPad audio bench — M1 under goal.md 0.4

Checkpoint `M1-ipad-005` built and reviewed the bench (R16 PASS_FOR_SCOPE).
The first iPad runs were made on 2026-12-01 and are recorded under
"Results" below, each with the JSON file the server saved.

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

It is **not** output delay alone. The 100 ms candidate target is about
playback-onset delay, which can be no larger than this round trip. So the
figure is **an upper bound for the target**.

It also has a second, conditional reading. If the pause timer reads the
participant's speech end from the same capture labels, that end is seen late
by the same capture delay, and the figure is then the extra silence beyond
the threshold. That excludes the speech detector's own delay, which
`goal.md` §7 measures separately (`decisions.md` D11, R17-F01, R18-F04).
This reading depends on two assumptions:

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

- **Dropouts and suspension.** Two levels of check apply.

  The capture's own `capture_integrity.continuous` is true only if all of
  these hold:
  - it has no frame gaps;
  - the worklet received input on every quantum;
  - it covers the whole run at both ends, to within 0.1 s;
  - the audio clock kept pace with the wall clock, to within 0.25 s. The
    wall clock is the larger of `performance.now()` and `Date.now()`, because
    `performance.now()` may stop while an Apple device sleeps (R15-F01). This
    is what catches a screen lock that suspends the context. A forward step
    of the system clock during a run would also trip it; that errs towards
    FAIL;
  - it has no run of exact zeros of 10 ms or longer after its first 200 ms.

  The **run's verdict** also fails on any event during the run that says the
  audio or the microphone stopped: any AudioContext state change, whatever
  state it names (a change delivered late may already read `running`,
  R16-F01), a track muted or ended, `pagehide`, Stop, or a run fault. These
  are listed in the result's `problems`. A run can therefore be FAIL while
  its `capture_integrity.continuous` is true: the samples were continuous,
  but the run was interrupted (R16-F04).

  How Safari behaves when the microphone stops is **unverified**: it might
  stop the worklet, pass no input, or pass zeros. The zero-run rule covers the
  last case only as a heuristic. A dropout that Safari fills with low noise
  rather than zeros would not be seen (R14-F01).
- **Voice processing.** Safari's echo cancellation, noise suppression and
  automatic gain are requested **off**. What was actually applied is in each
  result's `track_settings`; read that, do not assume it.
- **Output latency.** Safari's reported `outputLatency` and `baseLatency` are
  recorded for comparison. They are estimates, not measurements.
- **The clock-lag check** fails a run, as above. It compares the audio
  clock with the page's wall clocks to detect suspension. It is not a
  calibrated drift measurement of either clock.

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
2. Both server modes use **port 8080**. On the first room network, 8443 did
   not get through from the iPad's Wi-Fi to this PC; 8080 did. Use `--port`
   only if a network needs another port. Windows may ask to allow Python on
   the network. This PC's network is classed **Public**, and the existing
   rule allows `python.exe` there. Remove that rule when bench work ends if it
   is not otherwise wanted.
3. On the iPad, the first time only:
   - on this PC, run `python tools/bench_server.py --serve-ca`. It serves
     **only** the certificate page, and prints the fingerprint;
   - open the printed `http://…:8080/` address in Safari, and download
     `ca.crt`;
   - Settings > General > VPN & Device Management: open the profile and tap
     **More Details**. **Check that its SHA-256 fingerprint matches the one
     the PC printed.** The download is not protected. If the fingerprints
     differ, another machine on the network substituted its own CA: delete
     the profile and stop (R14-F06). If they match, install it;
   - Settings > General > About > Certificate Trust Settings: turn on full
     trust for "Tanuki bench local CA";
   - stop the certificate page on this PC (Ctrl+C).
4. Start the bench: `python tools/bench_server.py`. On the iPad, open the
   printed `https://…:8080/bench/?t=…` address. The token has 12 characters
   with no look-alikes. Check that the page's Log does **not** say "no
   token". After the first run, the Log must say "saved on the server". Tap
   **Start audio and microphone** and allow the microphone. The red
   "MICROPHONE ON" label shows while it is on.
5. Set the iPad volume to the study level. Keep the room quiet. Run
   **Clicks: scheduled ahead**, then **Clicks: started at the deadline**.
   Each takes about 22 s.
6. Set Auto-Lock to Never. Run **Capture** for 30 s without touching the
   iPad. To test an interruption, run it again and lock the screen for about
   5 s in the middle.
7. Tap **Stop**. Stop the server with Ctrl+C. Stop is safe during a run:
   the run ends as a fault and saves what it has.

If the iPad cannot reach the PC, the network may isolate its clients. Many
campus and guest Wi-Fi networks do. A phone hotspot or a small router shared
by both devices avoids that.

## Results — first iPad runs, 2026-12-01

The developer was present and started each run on the iPad. The server was
this PC (DESKTOP-8T0BN7E, 172.17.69.63, Ethernet). The iPad was on the
"apex master" Wi-Fi as 172.17.69.71.

The iPad loaded exactly the reviewed page files, which are the
`M1-ipad-005` round-3 snapshot. Each result JSON records their SHA-256:

| File | SHA-256 |
|---|---|
| `onset.js` | `7f30a0b0…` |
| `bench.js` | `d5528288…` |
| `capture-processor.js` | `13703128…` |
| `index.html` | `67a0a337…` |

The server differed from that snapshot in three operational ways (see
"Deviations"). None of them touches the analysis. **The exact server code
that served these four runs is not identifiable** (R17-F06). It was a working
copy edited during the session: not the round-3 version, not the version in
the developer's commit `e446b0c` (made at 15:19:43 +09:00, before the first
saved run), and not the later `M1-ipad-006` version. It was not preserved,
and the JSON did not record a server digest. Since `M1-ipad-007`, each result
records `server.server_sha256`, taken when the server started.

### Environment, as Safari reported it

- **User agent:** "Macintosh … Version/27.2 Safari/605.1.15". iPadOS Safari
  presents itself as desktop Safari, and the model is not in the string.
- **AudioContext:** 48 kHz. `baseLatency` was 2.7 ms and `outputLatency`
  8.6 ms.
- **Microphone track settings:** `echoCancellation: false`, `sampleRate`
  48000, `volume` 1. **`noiseSuppression` and `autoGainControl` were not
  reported**, so whether Safari applied them is unknown. That is a recorded
  limitation, not a confirmed off.
- **Frame basis:** `currentFrame` in every run, so samples were placed by the
  audio thread's own frame numbers.

### Click tests: built-in speaker and microphone, 20 trials each

| Run (file) | Detected | Round trip from deadline, median / p95 / max | Net of the 10 ms lead, p95 | `start()` call vs deadline | Target |
|---|---|---|---|---|---|
| Scheduled ahead (`20261201T062420Z-ipad_clicks_scheduled.json`) | 20 / 20 | 87.3 / 87.3 / 87.3 ms | **77.3 ms** | −93.3 ms (called ahead; the start is at the deadline) | PASS |
| Started at the deadline (`20261201T062445Z-ipad_clicks_at_deadline.json`) | 20 / 20 | 92.6 / 92.6 / 92.7 ms | **82.6 ms** | +5.3 ms: exactly 256 frames in 19 of 20 trials (0 in the first) | PASS |

Both captures were continuous: no gap, no zero run, full coverage, and a
clock lag under 1 ms. No suspect detections. Each detection threshold was the
floor (300/32768).

What this shows:

- **On this iPad, through its own speaker and microphone, output plus
  capture delay measures 77.3 ms p95 (scheduled ahead) or 82.6 ms (started
  at the deadline), net of the click's lead.** Playback-onset delay, which
  is what the 100 ms candidate target is about, can be no larger than this
  round trip. So **both are under the candidate target as an upper bound**.
  The target is a proposal, not a research-approved tolerance (R17-F01).
- **Reading it as the participant's extra silence beyond the threshold is
  conditional.** That reading holds only if the pause timer reads speech end
  from the same capture labels, and the two assumptions above are confirmed.
  Even then it excludes the speech detector's own delay, which `goal.md` §7
  measures separately (R17-F01).
- **The figure is extremely stable.** The scheduled-ahead run gave 87.3 ms in
  all 20 trials. The at-deadline run gave 87.2–87.4 ms from its actual start
  in every trial, but its offsets from the deadline spread 5.46 ms, because
  its first trial started at the deadline and the rest 256 frames after it
  (R17-F04). One shared sample clock predicts this stability. It also means
  these runs give no estimate of variation across sessions or restarts.
- **The +5.3 ms is exactly 256 frames in 19 of 20 trials.** That points to
  the granularity at which `currentTime` advances, not to timer lateness;
  the cause is not established (R17-F02). Scheduling ahead avoids it either
  way. That bears on M3's design (D1, D11): schedule the prompt at the
  deadline, then cancel it if speech resumes, rather than waiting on a
  timer.
- **Safari's reported latencies (2.7 + 8.6 ms) account for only a small part
  of the 77 ms.** The rest is capture delay and output delay the browser does
  not report, in unknown proportion. As on the PC, a reported latency is not
  a measurement.

What this does **not** show:

- the speaker-to-microphone distance and the mic's position relative to a
  seated participant: the iPad lay on a table;
- behaviour at other volumes, with an external speaker, or over a long
  session;
- how the delay splits between output and capture. **Output delay alone is
  still unmeasured on the iPad**, and two things need it:
  - recall time zero, which is the instruction's *audible* end (`goal.md`
    §6, D10, D11);
  - the avatar's mouth timing (M4).

  It is an open measurement (R17-F05).

### Capture tests

| Run (file) | Verdict | What happened |
|---|---|---|
| `20261201T062525Z-ipad_capture.json` | **FAIL** | Two `context_interrupted` events, each with the page going hidden and then visible again. The audio clock advanced 19.3 s while the wall clocks advanced 30.0 s, so 10.7 s was lost. **The frame stream showed no gap at all:** the timeline simply paused. Only the clock-lag check (R14-F01, R15-F01) and the event check caught it |
| `20261201T065113Z-ipad_capture.json` | **PASS** | 30.0 s untouched; reported: Auto-Lock set to Never (not in the data). No gap, no zero run, no event, and full coverage. Clock lag was −1.7 ms |

**The cause of the two interruptions is not established.** The events give
the pattern. About 7 s after the tap that started the run, the page went
hidden with the context interrupted, and about 5 s later it came back by
itself. This happened twice. That rules out auto-lock, which is not that
fast and does not undo itself. The two interruptions account for 10.645 s of
the 10.657 s lag (R17-F03).

**In this run** the interruption paused the audio clock rather than leaving
a gap. A trial that relied on frame gaps alone would have been silently
shortened. Whether every iPadOS interruption behaves this way is not shown
by one run. The second capture shows that an uninterrupted capture is
continuous for 30 s. This bears on `goal.md` §5 (Guided Access, Auto-Lock)
and on M3's fault rules.

### Deviations from the reviewed procedure

1. **The secure page ran on port 8080, not 8443.** On this network, from the
   iPad's Wi-Fi to this PC's Ethernet, port 8443 never arrived: no TCP
   connection was seen, even after the server began logging failed
   handshakes. Port 8080 did arrive, so the CA page was turned off and the
   bench was served over HTTPS on 8080 (`--port 8080`). Windows Firewall
   allows `python.exe` on the Public profile, which this network uses, so the
   block is in the network.
2. **The server now logs failed TLS handshakes.** Before, it dropped them
   silently, which hid the problem above.
3. **The link token is now 12 characters from an alphabet without
   look-alikes.** The first full set of runs was lost: the token was typed by
   hand with "1" for "l" and "0" for "O", and the server rightly refused all
   four results (403).

All three changes are in `tools/bench_server.py`, made after R16's review.
`M1-ipad-006` makes them permanent and tests them:

- port 8080 is now the default for both modes, and `--serve-ca` serves only
  the certificate page;
- the handshake logging is tested;
- the token alphabet is tested.

## Results — step 2, 2026-12-01 afternoon

These runs were made with the developer at the iPad, on the same network as
the morning runs. Their identity:

- **Page files:** the `M1-ipad-006` snapshot (`onset.js` `a570f0f3…`,
  `bench.js` `85ca316f…`), as recorded in each JSON.
- **Server:** `tools/bench_server.py` `04d81f9e…`, the `M1-ipad-006` reviewed
  snapshot, started by the coordinator after R17's digests were taken. That
  is the coordinator's record, not a field in the JSON: the digest field
  came only in `M1-ipad-007`.

The 11 step-2 files and their SHA-256, recorded on 2026-12-01 after the
runs (R18-F09):

| File | SHA-256 |
|---|---|
| `20261201T071603Z-ipad_capture.json` | `04890e2d7ddd2502840bad0f694c707bcb6e3be10b2bafef957a89c119e93611` |
| `20261201T074912Z-ipad_clicks_scheduled.json` | `13073b68610bef6646a4981e72f098830697be80d91958c7e757f900937e4eb6` |
| `20261201T075005Z-ipad_clicks_at_deadline.json` | `8e30ae64ef1aa9b3c5b9a035f4ca29064c71432f1db90e559fba83a991cb2230` |
| `20261201T075335Z-ipad_clicks_scheduled.json` | `95681ca4d9edf387d800913bbf0b22b76b8322acf0b46d9de0ecf979f9d06965` |
| `20261201T075358Z-ipad_clicks_at_deadline.json` | `5c5ea292c198a8abc2bf8a2ca89b6b8af82a0ad60c1600bcf2796e80ad500999` |
| `20261201T075539Z-ipad_clicks_scheduled.json` | `98fd7acce62f98e727d9467c0bc09d97ae107b6c0d73fc4281818a2c189d8814` |
| `20261201T075605Z-ipad_clicks_scheduled.json` | `f37b7642adbb384eb4065fc8e3b1ad4e3dcf45c4ed9f06d27e88b622e9535181` |
| `20261201T075636Z-ipad_clicks_at_deadline.json` | `4ae3618a91fbe7a105f66fa82f1f7dd36b06fbeda8037d9a51085fe4b790aac4` |
| `20261201T075754Z-ipad_clicks_scheduled.json` | `1d3e185a0534b80500565430d1812b6a9b02338524ad6bf20296ea1332ff97ec` |
| `20261201T075846Z-ipad_clicks_scheduled.json` | `a9206f35ff360aad906b53e2130ce77b3aa672f4e0879d184336df9f3335111a` |
| `20261201T075907Z-ipad_clicks_at_deadline.json` | `caf81b91a5b3f0c912582da73fadf8cb79ba97e059dae6baae3a059a144c1cc2` |

**About the page digests in these and the morning's files.** The page
digests were taken when each result was saved, not when the page was
served. They show the files the iPad loaded only if nothing was edited
between load and save. By the coordinator's record, no page file was
edited during either set of runs. The server was edited between the
morning's runs; see "Deviations". From `M1-ipad-007` the server also records each file's
digest at the moment it serves it, in `bench_files_served_sha256`.

**The iPad's volume during each run is not in the data.** The page could not
read it, and in the later runs the developer changed the volume during a run.
Volumes below are what the developer reported. Since `M1-ipad-007` the page
requires a typed volume note before a click run.

| Run (file `20261201T…Z-ipad_…`) | Conditions (developer's report) | Clicks found | Result |
|---|---|---|---|
| `071603…capture` | 300 s; reported: Guided Access on, Auto-Lock off, untouched (not in the data) | — | **PASS**: continuous, no events, clock lag −3.3 ms |
| `074912…clicks_scheduled`, `075005…clicks_at_deadline` | reported: about half volume (8 of 16 steps down), Guided Access on, clicks heard faintly | 0 / 20 each | FAIL: nothing detected |
| `075335…clicks_scheduled`, `075358…clicks_at_deadline` | reported: about three-quarters, Guided Access on | 0 / 20 each | FAIL: nothing detected |
| `075539…clicks_scheduled` | reported: Guided Access off; volume not recorded | 0 / 20 | FAIL |
| `075605…clicks_scheduled` | reported: Guided Access off, volume raised | 20 / 20 | INCOMPLETE: 19 kept at 87.2–87.4 ms; one early outlier at 55.3 ms was set aside |
| `075636…clicks_at_deadline` | same | 20 / 20 | **PASS**: 92.6 / 95.3 ms gross (82.6 / 85.3 net), median / p95; 17 trials at 87.2–87.4 ms from start, 3 at 89.9–90.1 ms |
| `075754…`, `075846…`, `075907…` | reported: volume changed during the runs | 1, 8, 1 / 20 | FAIL; not interpretable. The isolated detections came late (101.8, 124.9 ms), never early |

What this shows:

- **A 5-minute capture is continuous.** The developer reports it ran under
  Guided Access; the data do not record that.
- **In the runs the developer reports as below full volume, the threshold
  detector found nothing,** although the developer heard the clicks faintly.
  Its floor (300/32768, about −41 dBFS) evidently sat above the captured
  click. That is a limit of the instrument, not of the iPad, and the volumes
  are as reported, not measured. `M1-ipad-007` adds a matched filter.
- **Whether Guided Access lowers the output** is not settled. Three-quarters
  volume found nothing both with and without it, but the volume of the run
  without it is not certain.
- **When the click was found, the morning's figure reproduced:** 87.2–87.4 ms
  from the start, hours later.
- **A new observation:** 3 trials at the deadline measured 2.65–2.79 ms
  longer than the median of the other 17 (127–134 frames), about one render
  quantum of 128 frames. The cause is not established.
- **Start offsets in the at-deadline runs** (R18-F06). Each figure is a
  `startAt` minus the deadline, in frames:

  | Run | Offsets |
  |---|---|
  | morning `062445` | 0 (×1), 256 (×19) |
  | `075005` | 256 (×20) |
  | `075358` | 0 (×5), 128 (×14), 256 (×1) |
  | `075636` | 128 (×8), 256 (×11), 384 (×1) |
  | `075907` | 256 (×20) |

  They are whole render quanta (128 frames), but not always 256. That
  weakens the morning's reading of a fixed 256-frame `currentTime`
  granularity. The likelier reading is that `currentTime`, as the main thread
  sees it, advances in steps of one or more render quanta. The cause is not
  established. Scheduling ahead removes the offset in every run: all
  scheduled runs started at the deadline exactly.
- **The detector's rules held.** No weak run passed. The early transient was
  set aside, and the isolated detections in weak runs came late, never
  early.

## Matched-filter detector (M1-ipad-007)

**Whether the click is there** is decided by a matched filter.

- **The match.** It correlates the capture with the click body in
  quadrature, so the phase at which the click arrives does not matter.
- **The threshold.** The match must exceed whichever is largest: 6× the RMS
  of the noise window's match, 1.5× its maximum, or a small absolute floor.
- **The shape.** The match must also be click-shaped. Its correlation with
  the click body is measured against the window's in-band energy: a 2nd-order
  band-pass at 2 kHz, Q 2. It must be at least 0.7.

Measured by simulation, 40 seeds × 20 trials per case, in the last table
below:

- real clicks at −60 dBFS, in −60 dBFS noise, score 0.912 or more, with or
  without hum;
- noise 3× louder, a knock and a 2.1 kHz tone score at most 0.584.

On the iPad, every kept trial in the 2026-12-02 runs scored 0.995 or more.
These rules came from R18-F02 and R19-F01. The figures are printed by
`tools/bench_sim.mjs` itself (R20-F02).

**Where it starts** comes from the two detectors together:

- **They agree within 3 ms**, and the threshold detector's crossing is no
  more than 0.5 ms later than the matched filter's point. The onset is the
  threshold detector's leading edge. Reflections cannot make a first
  arrival early.
- **They agree within 3 ms, the crossing is more than 0.5 ms later, and the
  click is near the threshold** (peak less than 6 dB over it). Near its
  floor, a slowly rising click crosses the threshold late, so the matched
  filter's point stands. The trial records `threshold_late_ms` (R19-F02).
  The rule cannot tell this from a strong reflection that moved the matched
  filter's point early, so here the onset can be early (R21-F01; see
  "Reflections, near-threshold click" below).
- **They agree within 3 ms, the crossing is more than 0.5 ms later, and the
  click is 6 dB or more over the threshold.** A loud click crosses within
  its first samples, so here it is the matched filter's point that is
  early. A strong reflection can cancel the later part of the click body
  and do that. The leading edge stands, and the trial records
  `matched_early_ms` (R20-F01).
- **Only the matched filter finds the click.** Its point is the onset.
- **They disagree by more than 3 ms.** The trial is set aside as
  `methods_disagree`, and the run cannot PASS.

Every trial records which rule applied.

Every trial, found or not, also records:

- the noise level, the peak level and the threshold margin;
- the matched filter's peak, criterion, SNR, coherence, uncapped in-band
  ratio (`band_ratio`) and margin;
- the reason for any rejection.

### Simulation, not measurement

The tables below are produced by `node tools/bench_sim.mjs`. It is
deterministic: five seeds × 20 trials per row unless stated, white Gaussian
noise at the stated true RMS, and idealised sounds. A real room is neither
white nor idealised (R18-F01). "Coherence" is the shape-test range over
every trial the matched filter scored, found or not. The run takes about
6 minutes.

#### Sensitivity: click peak vs Gaussian noise RMS (100 trials each, 5 seeds x 20)
| click peak dBFS | noise RMS (dBFS) | found | \|err\| p95 ms | err range ms | leading edge | matched only | coherence |
|---|---|---|---|---|---|---|---|
| -30.5 | 0.0003 (-70.5) | 100/100 | 0.00 | -0.00..0.00 | 100 | 0 | 1.000..1.000 |
| -40.0 | 0.0003 (-70.5) | 100/100 | 0.00 | -0.00..0.00 | 100 | 0 | 1.000..1.000 |
| -50.5 | 0.0003 (-70.5) | 100/100 | 0.00 | -0.00..0.00 | 0 | 100 | 1.000..1.000 |
| -60.0 | 0.0003 (-70.5) | 100/100 | 0.02 | -0.04..0.00 | 0 | 100 | 0.997..1.000 |
| -30.5 | 0.001 (-60.0) | 100/100 | 0.00 | -0.00..0.00 | 100 | 0 | 1.000..1.000 |
| -40.0 | 0.001 (-60.0) | 100/100 | 0.21 | -0.00..0.25 | 100 | 0 | 1.000..1.000 |
| -50.5 | 0.001 (-60.0) | 100/100 | 0.04 | -0.06..0.02 | 0 | 100 | 0.995..1.000 |
| -60.0 | 0.001 (-60.0) | 100/100 | 0.35 | -0.52..0.96 | 0 | 100 | 0.918..0.975 |
| -30.5 | 0.003 (-50.5) | 100/100 | 0.00 | -0.00..0.02 | 100 | 0 | 1.000..1.000 |
| -40.0 | 0.003 (-50.5) | 100/100 | 0.02 | -0.04..0.00 | 0 | 100 | 0.997..1.000 |
| -50.5 | 0.003 (-50.5) | 100/100 | 0.35 | -0.52..0.96 | 0 | 100 | 0.918..0.975 |
| -60.0 | 0.003 (-50.5) | 19/100 | 2.00 | -1.54..2.75 | 0 | 19 | 0.518..0.858 |

#### False detections (100 trials each)
| case | detections | coherence |
|---|---|---|
| Gaussian noise only, RMS 0.0003 | 0/100 | 0.337..0.543 |
| Gaussian noise only, RMS 0.001 | 0/100 | 0.337..0.543 |
| Gaussian noise only, RMS 0.003 | 0/100 | 0.337..0.543 |
| Gaussian noise only, RMS 0.01 | 0/100 | 0.337..0.543 |
| noise 1.5x louder in the search window | 0/100 | 0.317..0.572 |
| noise 2x louder in the search window | 0/100 | 0.301..0.556 |
| noise 3x louder in the search window | 0/100 | 0.285..0.555 |
| knock: broadband burst, 0.05 peak, 4 ms decay | 0/100 | 0.136..0.370 |
| 2.1 kHz tone burst, 20 ms, 0.01 peak (-40.0 dBFS) | 0/100 | 0.197..0.379 |
| 2.1 kHz tone burst, 20 ms, 0.003 peak (-50.5 dBFS) | 0/100 | 0.186..0.427 |

#### Real clicks under other conditions (100 trials each)
| case | found | \|err\| p95 ms | err range ms | leading edge | matched only | coherence |
|---|---|---|---|---|---|---|
| click -60.0 dBFS under hum (50 Hz -50.5 dBFS + 150 Hz -54 dBFS) | 100/100 | 1.15 | -1.10..1.15 | 0 | 100 | 0.918..0.975 |
| click -38.4 dBFS rising over 4 ms | 100/100 | 1.21 | 1.19..1.21 | 0 | 100 | 0.981..0.982 |
| click -30.5 dBFS rising over 4 ms | 100/100 | 1.46 | 1.23..1.48 | 100 | 0 | 0.981..0.982 |

#### Reflections (100 trials each, noise RMS 0.001)
| click peak | reflection | kept | \|err\| p95 ms | err range ms | leading edge | matched only | set aside (disagree) | coherence |
|---|---|---|---|---|---|---|---|---|
| -30.5 dBFS | 5 ms x 0.5 | 100/100 | 0.00 | -0.00..0.00 | 100 | 0 | 0 | 0.983..0.984 |
| -30.5 dBFS | 5 ms x 1 | 100/100 | 0.00 | -0.00..0.00 | 100 | 0 | 0 | 0.978..0.980 |
| -30.5 dBFS | 5 ms x -1 | 0/100 | - | - | 0 | 0 | 0 | 0.563..0.684 |
| -30.5 dBFS | 5.25 ms x 0.85 | 99/100 | 0.00 | -0.00..0.00 | 99 | 0 | 0 | 0.699..0.710 |
| -30.5 dBFS | 12.1 ms x 1 | 13/100 | 0.00 | -0.00..0.00 | 13 | 0 | 87 | 0.887..0.938 |
| -30.5 dBFS | 12.1 ms x -1 | 67/100 | 0.00 | -0.00..0.00 | 67 | 0 | 33 | 0.859..0.920 |
| -50.5 dBFS | 5 ms x 0.5 | 100/100 | 0.94 | -0.02..1.19 | 0 | 100 | 0 | 0.976..0.986 |
| -50.5 dBFS | 5 ms x 1 | 95/100 | 3.44 | 1.44..3.46 | 0 | 95 | 5 | 0.970..0.984 |
| -50.5 dBFS | 5 ms x -1 | 5/100 | 14.58 | 12.50..14.58 | 0 | 5 | 0 | 0.524..0.742 |
| -50.5 dBFS | 5.25 ms x 0.85 | 39/100 | 3.25 | -4.50..-1.23 | 0 | 39 | 0 | 0.639..0.741 |
| -50.5 dBFS | 12.1 ms x 1 | 100/100 | 12.00 | -0.00..12.02 | 0 | 100 | 0 | 0.881..0.945 |
| -50.5 dBFS | 12.1 ms x -1 | 100/100 | 12.10 | -0.06..12.12 | 0 | 100 | 0 | 0.844..0.927 |

#### Reflection delay sweep (1-12 ms in 0.25 ms steps, 20 trials per delay, noise RMS 0.001)
| click peak | reflection gain | delays | kept | most negative err ms (at delay) | most positive err ms (at delay) | leading edge | matched only | set aside (disagree) | early PASS runs (worst err ms) |
|---|---|---|---|---|---|---|---|---|---|
| -30.5 dBFS | 0.6 | 45 | 900/900 | -0.00 (1 ms) | 0.00 (1 ms) | 900 | 0 | 0 | 0 |
| -30.5 dBFS | 0.7 | 45 | 900/900 | -0.00 (1 ms) | 0.00 (1 ms) | 900 | 0 | 0 | 0 |
| -30.5 dBFS | 0.85 | 45 | 740/900 | -0.00 (1 ms) | 0.00 (1 ms) | 740 | 0 | 0 | 0 |
| -39.0 dBFS | 0.6 | 45 | 900/900 | -0.81 (3.75 ms) | 0.00 (1 ms) | 776 | 124 | 0 | 19 (-0.81) |
| -39.0 dBFS | 0.7 | 45 | 900/900 | -1.54 (3.25 ms) | 0.00 (1 ms) | 499 | 401 | 0 | 21 (-1.54) |
| -39.0 dBFS | 0.85 | 45 | 745/900 | -2.67 (5.25 ms) | 0.00 (1 ms) | 460 | 285 | 0 | 13 (-2.67) |
| -50.5 dBFS | 0.6 | 45 | 900/900 | -1.75 (2.75 ms) | 1.23 (5.5 ms) | 0 | 900 | 0 | 22 (-1.75) |
| -50.5 dBFS | 0.7 | 45 | 900/900 | -2.17 (2.25 ms) | 2.69 (6 ms) | 0 | 900 | 0 | 22 (-2.17) |
| -50.5 dBFS | 0.85 | 45 | 730/900 | -3.75 (5.75 ms) | 3.46 (7 ms) | 0 | 730 | 0 | 10 (-3.75) |

#### Early onsets in passing runs (delays 1-12 ms in 0.25 ms steps, seeds 1-4, 20 trials each, noise RMS 0.001)
| click peak | reflection gain | runs | passing runs with an onset > 0.25 ms early | most negative err ms in a passing run (delay, seed) |
|---|---|---|---|---|
| -39.0 dBFS | 0.85 | 180 | 52 | -2.98 (5.75 ms, seed 3) |
| -39.0 dBFS | 1 | 180 | 0 | - |
| -50.5 dBFS | 0.85 | 180 | 43 | -4.50 (6.75 ms, seed 4) |
| -50.5 dBFS | 1 | 180 | 18 | -7.10 (8.25 ms, seed 4) |

#### Shape-test coherence, 40 seeds x 20 trials (noise RMS 0.001)
| case | coherence min | median | max | found |
|---|---|---|---|---|
| click -60.0 dBFS (at the noise RMS) | 0.913 | 0.943 | 0.975 | 800/800 |
| click -60.0 dBFS under hum | 0.912 | 0.944 | 0.975 | 800/800 |
| noise 3x louder in the search window | 0.281 | 0.415 | 0.584 | 0/800 |
| knock | 0.109 | 0.263 | 0.370 | 0/800 |
| 2.1 kHz tone, -40.0 dBFS | 0.190 | 0.338 | 0.380 | 0/800 |
| 2.1 kHz tone, -50.5 dBFS | 0.172 | 0.304 | 0.460 | 0/800 |

### What the simulation shows

**Sensitivity.** Clicks are found and timed to under 1 ms down to the noise
RMS: 100 of 100 at −60 dBFS in −60 dBFS noise, and at −50.5 dBFS in
−50.5 dBFS noise. The old threshold detector stops at its −41 dBFS floor.
Detection becomes partial only below the noise: 19 of 100 for a click
9.5 dB under it (−60 dBFS in −50.5 dBFS noise), up to 2.75 ms off. Such a
run fails detection, because not every click is found (R20-F02).

**False detections.** None of these produced a detection:

- noise alone;
- noise up to 3× louder in the search window;
- a knock;
- a 2.1 kHz tone at −40 or −50.5 dBFS.

The in-band shape test now rejects the tone (R19-F01). In R18's round, a
near-pitch tone was its weak point. Over 40 seeds the highest score among
these was 0.584, against the 0.7 threshold. The lowest real click scored
0.912.

**Hum.** A −60 dBFS click under louder 50 Hz and 150 Hz hum is found every
time, to within 1.2 ms.

**Slowly rising clicks.** A click whose body rises over 4 ms is placed
1.2–1.5 ms after the ramp begins. This happens with either onset method,
because such a click has no sharp start. The error is late.

**Reflections, loud click** (threshold detector's leading edge):

- **Kept trials are exact.** In the fixed cases and in the delay sweep
  (1–12 ms, gain 0.6–0.85), every kept onset of the −30.5 dBFS click is
  exact. Before R20-F01's fix, the 0.5 ms rule replaced it with a
  matched-filter point up to 2.5 ms early. The rule now applies only within
  6 dB of the threshold. R21 found every onset exact from −34.5 dBFS up.
- **Set aside.** Where a strong reflection moves the matched filter's
  point more than 3 ms, the trial is set aside rather than mis-timed.
- **Rejected by the shape test.** A reflection that cancels the click's
  shape gets the trial rejected, and the run then fails detection. That
  happens with an equal reflection in anti-phase (5 ms × −1: 0 of 100
  kept), and in some delays at gain 0.85 (740 of 900 kept).

**Reflections, near-threshold click** (−39.0 dBFS, within 6 dB of the
threshold: leading edge or matched filter). Here the rule still applies,
and it cannot tell a late crossing from an early matched-filter point. With
a reflection of gain 0.6 / 0.7 / 0.85, 19 / 21 / 13 of 45 delays give a run
that **passes** with onsets up to 0.81 / 1.54 / 2.67 ms early (R21-F01).
Over seeds 1–4 at gain 0.85, the worst is 2.98 ms. `AGREE_MS` bounds this
case at 3 ms, but only in trials where the threshold detector fires.

**Where the iPad's quieter runs fall** (R23-F01). The three runs typed
12/16 have margins of −1.42 to 0.63 dB, and the "12/12" run −2.78 to
−1.19 dB, so their level is in or near this band (R24-F01). But the
threshold detector fired in only 4 of their 80 trials (4 of 60 without the
"12/12" run). All 80 kept onsets came from the matched filter. So for these
runs, nearly every onset is in the matched-filter-alone case below, which
no rule bounds. Only the 4 trials where the threshold fired are in the
near-threshold case. At about 3.5 dB per volume step, 13/16, and perhaps
14/16, would put the click in this band (R22-F02). There, more trials
would see the threshold fire.

**Reflections, weak click** (matched filter alone):

| Reflection | Onset error |
|---|---|
| Half strength, 5 ms later | up to 1.2 ms late |
| Equal strength, 5 ms later, in phase | up to 3.5 ms late |
| Equal strength, 12.1 ms later | about 12 ms late |
| Equal strength, 5 ms later, opposite phase | most trials rejected by the shape test; 5 of 100 kept, about 14 ms late, in a run that fails detection |
| 0.85 strength, 5.25 ms later | 39 of 100 kept, 1.2–4.5 ms **early**; the rest rejected, so the run fails detection |
| Delay sweep 1–12 ms, gain 0.6 / 0.7 / 0.85 | from 1.75 / 2.17 / 3.75 ms early to 1.23 / 2.69 / 3.46 ms late; 22 / 22 / 10 of 45 delays give a run that **passes** with an early onset |

**What makes a reflection cancel the click.** At 2 kHz the period is
0.5 ms. Any reflection whose delay ends in a quarter period, such as
5.25 ms, arrives in anti-phase, inverted or not. So polarity is no reason
to think it unlikely. What makes it unlikely is strength. A reflection of
0.6 or more of the direct sound is not expected on the iPad's own
speaker-to-microphone path.

**Under a strong reflection, an onset that is not a loud click's leading
edge can be early by a few ms, or late by up to about 12 ms in these
tables, and the run can still pass** (R20-F01, R21-F01, R22-F01, R23-F02). The detector cannot correct this. Near the
threshold it cannot tell a late crossing from an early matched-filter
point, and without a leading edge it has nothing to check against.

| Onset | Worst early error seen in a passing run (simulation maximum over seeds 1–4, "Early onsets in passing runs"; not a ceiling) | What bounds it |
|---|---|---|
| Near-threshold click, threshold detector fired | 2.98 ms at gain 0.85 | `AGREE_MS`: at most 3 ms, since both detectors fire |
| Matched filter alone | 4.50 ms at gain 0.85; 7.10 ms at gain 1.0 | No rule. Only the size of the reflection: the shape test rejected many of these trials, but not all |

A reflection of 0.85 or more of the direct sound is not expected on the
iPad's own path. The largest early error seen, 7.1 ms, is well inside the
worst iPad p95's 18.8 ms of headroom. On this iPad the bias was measured instead; see the next
paragraph.

**How it was checked on this iPad.** Full volume gives leading-edge onsets
and lower volumes matched-filter onsets, so the volume series measures the
matched filter's bias on this setup directly. It was run on 2026-12-02; see
the next sections. The matched filter's point is 0.83–1.25 ms **after**
the leading edge within full-volume runs, and 1.25 ms after it across runs
in one alignment state. So on this iPad, in this position, it reads late,
not early. A different position, such as next to
a wall, could change that. A setup should be checked the same way.

## Results — volume series, 2026-12-02 (JST)

Run with the M1-ipad-007 bench. Each file's `server` block shows the bench
files' digests, and they match the reviewed snapshot (`onset.js`
`60fdf7a844de`, `bench.js` `ed21e96e28ed`, `index.html` `428359e87f9e`,
`bench_server.py` `936747905b1f`). The iPad was on the desk in the office,
using the built-in speaker and microphone. All runs were Clicks: scheduled
ahead, 20 trials each.

| File (SHA-256, first 12) | Volume | Verdict | Onset method | Peak dBFS | Gross median / p95 | Net p95 |
|---|---|---|---|---|---|---|
| `20261201T160435Z` (`58e0c665d1e7`) | 16/16 | PASS, **excluded** | — | — | — | — |
| `20261201T160518Z` (`3b6ba72e0c92`) | 16/16 | PASS | leading edge, 20/20 | −27.8 … −26.9 | 87.3 / 87.4 ms | 77.4 ms |
| `20261201T160554Z` (`a7c201273498`) | 12/16 | PASS | matched filter, 20/20 | −41.7 … −41.1 | 91.0 / 91.2 ms | 81.2 ms |
| `20261201T160636Z` (`6938cc4e82a6`) | 8/16 | PASS | matched filter, 20/20 | −55.9 … −54.8 (trial 0: −41.6) | 90.9 / 91.1 ms | 81.1 ms |
| `20261201T160722Z` (`92284b21d404`) | 12/16, Guided Access on | PASS | matched filter, 20/20 | −41.7 … −40.1 | 91.0 / 91.2 ms | 81.2 ms |

- **Excluded run.** The operator reported changing the volume partway
  through `160435Z`. Its levels agree: trial 5 was at −31.3 dBFS and trial 6
  at −38.3 dBFS, against about −27 dBFS for the rest.
- **Conditions are reported, not data.** The page records the volume the
  operator typed. Guided Access for the last run follows the planned order.
  Its note field still reads "off", because the notes box is not cleared
  between runs.
- **Integrity.** Every run was continuous, with no gaps, zero runs or
  stopping events. The only event was `wake_lock_held`.
- **Shape and margin.** The shape-test coherence was 0.997–1.000 in every
  trial, well above 0.7. The matched filter's margin over its criterion was
  at least 28.9 dB at 8/16.
- **Volume steps.** Each 4 steps of volume took about 14 dB off the click:
  −27, −41, then −55 dBFS. The threshold detector's floor is near −41 dBFS,
  so it found 0 of 20 at 8/16 and 0 and 1 of 20 in the two 12/16 runs.
- **8/16, trial 0.** It played at the 12/16 level. Either the volume change
  had not settled, or it was made after the run started. A matched-filter
  onset is not affected by level, and this trial's time matches the others.
- **Guided Access.** At 12/16, Guided Access made no measurable difference
  to level or timing. It did not reproduce the earlier impression that
  Guided Access lowers the volume.

### The 3.7 ms step between volumes

The matched-filter point, measured from the scheduled start, was:

| Volume | Matched-filter point | In frames at 48 kHz |
|---|---|---|
| 16/16 | 88.23–88.50 ms | 4235–4248 |
| 12/16 and 8/16 | 90.92–91.17 ms | 4364–4376 |

The step is **128 frames, one Web Audio render quantum** (2.67 ms).

- **Detector bias.** At full volume the leading edge came 0.83–1.25 ms
  before the matched-filter point. That is this setup's bias for a loud
  click. No simulation row is directly comparable.
- **Not detector bias.** The matched filter is unaffected by level in a
  linear path, and coherence was 0.997 or more at every volume. A bias
  would not land on exactly one quantum. The gross figure therefore
  combines an onset-method difference of about 1.1 ms with a real pipeline
  difference of one quantum. Earlier step-2 runs also showed offsets in
  whole quanta.
- **Cause.** In this series volume and run order were confounded, because
  both full-volume runs came first. The order check below shows that the
  volume level does not set it. It does not show what triggered it.

**For the 100 ms candidate target.** Every kept run passes. The worst net
p95 is 81.2 ms, 18.8 ms inside the target. That is still a round-trip upper
bound on playback-onset delay, not output delay alone.

### Order check: 12/16, then 16/16, then 12/16

Run about 5 minutes after the series, on the same bench, in a **new page
session**. The served digests are the same: server `936747905b1f`,
`onset.js` `60fdf7a844de`, `bench.js` `ed21e96e28ed`. But in these files:

- the first trial is at context time 4.45 s, against 193.14 s for the
  series' last trial, so the audio context restarted;
- the microphone's `groupId` changed from `C680D7…` to `99F109…`;
- the reported `output_latency_s` changed from 0.008000 to 0.008604.

So this is a repetition in a new session, not a continuation of the same
one. As reported, all three runs had Guided Access on, and the
notes field reads "order check".

| File (SHA-256, first 12) | Volume, as typed | Peak dBFS | Onset method | Matched-filter point (frames) | Gross median / p95 | Net p95 |
|---|---|---|---|---|---|---|
| `20261201T161230Z` (`c33b7d2c6ddb`) | 12/16 | −42.2 … −40.6 | matched filter, 20/20 | 4247–4248 | 88.5 / 88.5 ms | 78.5 ms |
| `20261201T161324Z` (`2112821b9cb8`) | 16/16 | −28.5 … −26.9 | leading edge, 20/20 | 4237–4248 | 87.3 / 87.4 ms | 77.4 ms |
| `20261201T161412Z` (`9b2abcf715a8`) | "12/12" | −43.5 … −42.0 | matched filter, 20/20 | 4236–4248 | 88.5 / 88.5 ms | 78.5 ms |

- **Verdicts.** All three PASS and are continuous, with no suspect trials.
  Coherence was at least 0.995.
- **The "12/12" label** is what was typed and is presumably meant as 12/16.
  The level is about 2 dB below the first run. The volume may not have been
  exactly 12/16, but that does not affect timing.
- **Late crossings.** In the first run, the threshold detector crossed in 3
  trials, each 2.3 ms after the matched filter's point. The 0.5 ms rule
  correctly kept the matched filter's onset (`threshold_late_ms`).

**What this shows.**

1. **The volume level does not set the quantum.** At 12/16 the
   matched-filter point is 4247–4248 frames, the same as at 16/16 in both
   sessions. The 4364–4376 frames seen at 12/16 and 8/16 in the series did
   not recur. The step is a change in the playback path's render-quantum
   alignment between runs. Its trigger is not identified (R21-F02).
   - In the first session it appeared at the first volume change and
     persisted.
   - In the new session, two volume changes produced none.
   - A volume change or a session event remains possible as the trigger.

   Earlier results showed offsets in whole quanta too, so the alignment can
   vary from run to run.
2. **The matched filter's bias on this iPad.** Within one alignment state,
   the matched filter's point at 12/16 (88.5 ms) is 1.25 ms after the
   leading edge at 16/16 (87.25 ms). That agrees with the 0.83–1.25 ms
   measured inside the full-volume runs. So an onset found by the matched
   filter alone reads 0.83–1.25 ms late on this setup, in this position,
   which is conservative.
3. **For the target.** Across all kept runs, the round trip net of the lead
   is 77.4–81.2 ms p95. The spread is one render quantum plus the matched
   filter's bias.

## Saved results re-timed under R20-F01's rule (M1-ipad-008)

`node tools/bench_recheck.mjs` re-applies the current choice between the
two detectors' onsets (`chooseOnset` in `src/bench/onset.js`) to every saved
click run. It uses the onsets and margin each trial saved, without the
audio. It does not re-run the suspect rules or the damaged-window exclusion.
So it flags any file it cannot reproduce exactly, with a suspect or damaged
trial or a moved onset, as "re-analysis needed" (R21-F03). The "saved"
figure is the file's own distribution check, gross from the deadline. For
runs before M1-ipad-007 it is listed for reference only.

| file | volume (typed) | trials | status | trials re-checked | onsets changed | gross median / p95 saved ms | gross median / p95 now ms | notes |
|---|---|---|---|---|---|---|---|---|
| 20261201T062420Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | 87.25 / 87.25 | - | no matched-filter onsets saved |
| 20261201T062445Z-ipad_clicks_at_deadline.json | - | 20 | not applicable | - | - | 92.58 / 92.58 | - | no matched-filter onsets saved |
| 20261201T074912Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | - | - | no matched-filter onsets saved |
| 20261201T075005Z-ipad_clicks_at_deadline.json | - | 20 | not applicable | - | - | - | - | no matched-filter onsets saved |
| 20261201T075335Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | - | - | no matched-filter onsets saved |
| 20261201T075358Z-ipad_clicks_at_deadline.json | - | 20 | not applicable | - | - | - | - | no matched-filter onsets saved |
| 20261201T075539Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | - | - | no matched-filter onsets saved |
| 20261201T075605Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | 87.40 / 87.40 | - | no matched-filter onsets saved |
| 20261201T075636Z-ipad_clicks_at_deadline.json | - | 20 | not applicable | - | - | 92.60 / 95.27 | - | no matched-filter onsets saved |
| 20261201T075754Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | 101.81 / 101.81 | - | no matched-filter onsets saved |
| 20261201T075846Z-ipad_clicks_scheduled.json | - | 20 | not applicable | - | - | 88.53 / 93.56 | - | no matched-filter onsets saved |
| 20261201T075907Z-ipad_clicks_at_deadline.json | - | 20 | not applicable | - | - | 130.21 / 130.21 | - | no matched-filter onsets saved |
| 20261201T160435Z-ipad_clicks_scheduled.json | 16/16 | 20 | ok | 20 | 0 | 87.25 / 87.67 | 87.25 / 87.67 | - |
| 20261201T160518Z-ipad_clicks_scheduled.json | 16/16 | 20 | ok | 20 | 0 | 87.25 / 87.40 | 87.25 / 87.40 | - |
| 20261201T160554Z-ipad_clicks_scheduled.json | 12/16 | 20 | ok | 20 | 0 | 90.96 / 91.17 | 90.96 / 91.17 | - |
| 20261201T160636Z-ipad_clicks_scheduled.json | 8/16 | 20 | ok | 20 | 0 | 90.94 / 91.15 | 90.94 / 91.15 | - |
| 20261201T160722Z-ipad_clicks_scheduled.json | 12/16 | 20 | ok | 20 | 0 | 90.96 / 91.17 | 90.96 / 91.17 | - |
| 20261201T161230Z-ipad_clicks_scheduled.json | 12/16 | 20 | ok | 20 | 0 | 88.50 / 88.50 | 88.50 / 88.50 | - |
| 20261201T161324Z-ipad_clicks_scheduled.json | 16/16 | 20 | ok | 20 | 0 | 87.25 / 87.40 | 87.25 / 87.40 | - |
| 20261201T161412Z-ipad_clicks_scheduled.json | 12/12 | 20 | ok | 20 | 0 | 88.50 / 88.50 | 88.50 / 88.50 | - |

- **No onset changes**, so every saved figure stands. The rule was written
  to catch a matched-filter point that is early for a loud click. That
  never happened on the iPad.
  - In the full-volume runs, every trial's leading edge was within
    0.5 ms of the matched filter's point, or before it, so the late rule
    never fired. One trial in the excluded run `160435Z` was 0.02 ms after;
    the rest were 0.83–1.25 ms before.
  - It fired only in 4 trials at 12/16 (runs `160722Z` and `161230Z`).
    There the crossing was 2.06–2.33 ms late, on clicks 0.06–0.63 dB over
    the threshold. That is the near-threshold case it is meant for.
- **Runs before M1-ipad-007** saved no matched-filter onsets, so the rule
  does not apply to them. Their figures came from the threshold detector
  alone.

## Voice processing, as Safari reports it

Every saved result from 2026-12-02 has `track_settings.echoCancellation:
false`. The page also asks for `noiseSuppression: false` and
`autoGainControl: false` (`tools/ipad_bench/bench.js`). Safari lists neither
in `supported_constraints`, so it ignores both requests (R21-F02). What
remains unknown is whether Safari applies any processing of its own by
default.

The clicks' coherence of 0.995 or more suggests the click reached the
capture unaltered in shape. It does not show that the level was not
adjusted.

