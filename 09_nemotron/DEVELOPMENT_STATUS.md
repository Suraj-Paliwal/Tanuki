# Development status

Updated: 2026-11-22 (Japan time).

## Current state

- **Platform change, 2026-11-22.** `goal.md` is now version 0.4: the
  experiment runs in Safari on the participant's iPad (playback, recording and
  every timing decision on one audio clock), with a local server on the room
  network for the site, the recordings and the researcher's second device.
  Loudspeaker output, no headphones. The developer chose this; it is recorded
  in `decisions.md` D11 and is under review as `M0-platform-004`.
- **Everything below about M1 describes the Windows-native layer built under
  `goal.md` 0.3.** It stays as tested reference rules (D1, D3, D4, D7) and
  measurement methods. Its device figures describe the development PC and do
  not transfer to the iPad.
- Research-owned decisions in `goal.md` §14 remain open, with one added: the
  0.4 data flow (audio held briefly on the iPad and sent over the room
  network).
- **M1 device/timing layer implemented and through two review rounds.** Round
  1 (R01/R02) found eight Majors, all fixed; round 2 (R03) verified seven of
  them, found the device-clock gap detector partially fixed with three new
  Majors plus a snapshot-drift process fault, all now fixed. Round 3 (R04) is
  the final iteration of the bounded loop.
- **Session preflight implemented** (`preflight.py`, `config/experiment.json`):
  the start-of-session validation and measurement step required by `goal.md`
  §6, now part of the application rather than a bench script.
- **The avatar clock adapter and renderer snapshot now exist**
  (`M1-avatar-002`): the piece `goal.md` §7 requires, whose absence R01, R02
  and R03 all gave as the reason M1 could not be complete.
- **`M1-audio-001` is complete.** Fresh review R06 returned PASS_FOR_SCOPE
  on 2026-11-20. Its one Minor was closed with tests only. Real-device runs
  after the probe refactor are still NOT_RUN.
- **`M1-avatar-002` is complete.** Fresh review R07 returned PASS_FOR_SCOPE
  on 2026-11-20, after three iterations: R05, R06, R07. Its four Minors
  (R07-F01..F04) were fixed in `M1-fixes-003`.
- **`M1-fixes-003` is complete** (R10 PASS_FOR_SCOPE, 2026-11-22). It also
  covers the microphone-check fixes and the first acoustic onset
  measurement.
- **R05 returned NEEDS_FIXES on both scopes; all 13 findings are fixed**
  (`reviews/M1-avatar-002/resolution.md`). Scope A: the probe loop is now one
  shared helper (`audio_io.run_commit_probe`) with loop-level tests. Scope B:
  the adapter has an explicit `arm()` lifecycle with latched stops and a
  staleness clock that starts at arm; the controller publishes a starting clip
  as playing and keeps publishing playing through the audible tail
  (`audible_end_s`, `OutputPlayer.audible_end`); the cross-language fixture
  is guarded against drift. The user chose one more fix cycle for scope A
  despite the bounded-loop cap.
- **309 tests pass**: 245 Python (77 timing, 75 audio I/O, 40 preflight,
  34 check_audio, 14 bench server, 5 snapshot) and 64 JavaScript (34 avatar
  clock adapter, 30 iPad bench analysis; Node's test runner), as of
  `M1-ipad-005` round 3 (2026-12-01, in review).
  Every R05 fix was also reverted in a scratch copy and its test failed.
  Executed evidence is in `validation/audio_spike.md`,
  `validation/avatar_clock.md` and `validation/preflight_wasapi.json`.
- The user committed `b4fd62f M1-audio-001` and `0198546 M1-fix`; the
  coordinator has made no commits. Round-2 code is inside `0198546`; the
  evidence and record edits after it are uncommitted.

### Files that exist

| Path | What it is |
|---|---|
| `timing.py` | Clocks, capture timeline, speech segmenter, pause timer, playback position, event ledger |
| `audio_io.py` | Device inventory, PortAudio and fake backends, continuous recorder, output player with the deadline-gated prompt slot |
| `preflight.py` | Session preflight: device pinning, timing measurement, disk, stimulus hashes, optional capture check |
| `config/experiment.json` | Development configuration; every proposal is labelled as one |
| `tools/check_audio.py` | Bench tool: inventory, synthetic checks, host-API survey, commit-timing distributions, microphone capture check, acoustic onset measurement |
| `validation/hardware_2026-11-22.md` | First real-device runs since the probe refactor, and the first acoustic onset measurement |
| `requirements.txt` | Exact pins (`numpy==2.3.5`, `sounddevice==0.5.5`) |
| `decisions.md` | Engineering decisions D1-D11 with alternatives and dependencies; D11 is the iPad platform |
| `src/clock-adapter.js` | Browser clock adapter: drives `playTrack` from the controller's playback clock, with a stale-update fault and `stop()` on every ending |
| `src/` + `model/` + `vendor/` | Minimal renderer snapshot copied from the baseline; `asset-provenance.json` (tracked) records source paths and hashes, the 21 MB of assets are gitignored |
| `tools/verify_snapshot.py` | Verifies the snapshot against its provenance record |
| `tools/make_position_trace.py` | Records a real `OutputPlayer` trace so the JS adapter is checked against actual controller output |
| `tools/avatar_clock_check.html` | Bench harness for the real renderer. **Not yet opened** |
| `src/bench/onset.js`, `tools/ipad_bench/`, `tools/bench_server.py` | iPad audio bench (`M1-ipad-005`): click and capture tests in Safari, analysis module, local HTTPS server with a name-constrained bench CA. **Not yet run on the iPad** |
| `validation/ipad_bench.md` | What the bench measures, its limits, and the run procedure; results go here |
| `tests/` | 309 tests: 245 Python on the fake backend with a manual clock or loopback HTTP/HTTPS, 64 JavaScript on an injected clock or simulated captures |
| `validation/` | Executed evidence, including what was NOT_RUN and why |

### Measured facts about this PC, not worked around

- **No input device is attached.** PortAudio reports
  `default_input_device = -1` for MME, DirectSound and WASAPI; the only
  input-capable endpoints are two Bluetooth hands-free headsets on WDM-KS,
  which are unsuitable for a study that measures speech-offset boundaries.
  Capture is therefore `BLOCKED` and every microphone-side behaviour is
  verified only on the fake backend.
- **The Windows default output device misses the candidate timing target.**
  Estimated onset delay p95 ≈ 191 ms on MME against ≈ 30 ms on WASAPI
  (device 8), where the 100 ms figure in `goal.md` §7 is a proposal. WASAPI is
  the proposed output path (`decisions.md` D5).
- **These measurements were taken over a TeamViewer session,** which can
  redirect or claim audio endpoints. They must be repeated at the physical
  machine with the final speakers and microphone attached.
- An earlier version of this file and of `validation/audio_spike.md` reported
  onset figures inflated by 50 ms by a probe-clip artifact that independent
  review caught. The corrected figures are above; the superseded ones are kept
  and marked in the spike record.

## Active checkpoint

None in review. **`M1-ipad-005` is complete** (R16 PASS_FOR_SCOPE,
2026-12-01). R14 and R15 had each found a Major in which a stopped or
sleeping capture passed; both are fixed. The record is
`reviews/M1-ipad-005/resolution.md`.

Carried forward to the next checkpoint, where the first iPad results are
recorded: R16-F01..F04, all Minor. **F01 (late context-state events) and F04
(wording of "continuous") must be fixed before the screen-lock result is
interpreted.**

- **Target:** iPad (A16) MD4A4J/A, iPadOS 27.2.1, built-in speaker and
  microphone. The room server is this PC or the developer's Lenovo Legion;
  the bench uses this PC.
- **Built:**
  - `src/bench/onset.js`: the click, the detector, a gap-aware capture
    buffer and the trial analysis, ported from `check_audio.py`;
  - `tools/ipad_bench/`: the page and its AudioWorklet;
  - `tools/bench_server.py`: an HTTPS server with an allowlist, a token,
    Host/Origin checks and a name-constrained local CA.
- **Checks:** 45 of 45 scratch reverts fail. The p95 port was corrected to
  Python's half-to-even rounding; JavaScript's `Math.round` picked a
  different rank at n = 31, 71, ….
- **Not run on the iPad.** No iPad figure exists yet. The pass covers the
  tooling only.

`M0-platform-004` is complete (R13). R13-F01 and R13-F02 are carried forward
to M3.

## Next action

1. **On the iPad, with the developer present**, follow
   `validation/ipad_bench.md` "How to run it": certificate, click tests in
   both modes, a 30 s capture, then a capture with a screen lock. Record the
   results in that file. The microphone opens only on the developer's tap on
   the iPad.
2. Fix R16-F01..F04 in the checkpoint that records those results. Then,
   depending on the figures: an external loudspeaker if the built-in
   one misses the target or leaks too strongly into the microphone, and the
   in-page VAD cost measurement.

Do not install Nemotron; M7/M8 come after the experiment's engineering
acceptance.

## Avatar clock adapter behaviour

- The renderer plays **no audio**. The controller owns playback; the browser
  gets position snapshots and drives `playTrack(track, getTime)`, which is
  audio-free by design.
- `getTime` returns **file time** — seconds from the start of the complete WAV
  including its leading silence — because that is how the mouth track is
  indexed.
- The adapter extrapolates from **snapshot arrival**, not from the
  controller's clock, because the two processes do not share a time base
  (`decisions.md` D9). The cost is a mouth that lags by the transport latency;
  that bias is stated and never subtracted out.
- A **stale clock is a fault**: past 250 ms with no update the adapter stops
  and reports it, rather than extrapolating forever and holding the mouth open
  on a silent Tanuki. An external-clock track has no end event of its own.
- The controller publishes two things the renderer cannot infer
  (`decisions.md` D10): `pre_roll_s`, so the mouth does not move during the
  output latency before a clip is audible, and `ended_reason`, so clip end is
  distinguishable from an operator stop on an idle snapshot where `file_time`
  and `duration` are both zero. Both were found by the cross-language trace
  check, not by inspection.
- **Visual synchronisation is unverified and NOT_RUN.** Nothing here plays
  audio, so no claim about the mouth matching speech follows from any test
  passing.

## Session preflight behaviour

Implements the recorded operating decision: **measure the configuration at the
start of every session, store the measurements with the session, and let
development proceed** rather than waiting for a frozen tolerance.

- Devices are pinned by identity (`DeviceIdentity.key()`), never by index. A
  pinned device that is absent or ambiguous **blocks** the session; the
  preflight does not fall back to another device, because a session's timing is
  a property of its devices.
- Timing worse than the configured target records a `WARN`, surfaces to the
  operator and goes into the session record — it does not refuse the session.
  `timing_policy.blocking` flips that for participant collection once a
  tolerance is frozen.
- `no_early_output`, the detector profile, disk space, stimulus hashes and a
  missing data root are blocking checks.
- **The microphone is not opened unless `preflight.check_capture` is explicitly
  enabled.** It is off in `config/experiment.json`. A disabled check reports
  `NOT_RUN`, never `PASS`.
- A report containing any `NOT_RUN` or `BLOCKED` check never calls itself a
  pass; `verdict` and `may_start` are separate questions.
- `acoustic_onset` is permanently `NOT_RUN` until a reference channel exists,
  and no code path can label a value `measured`.

Run it with:

```text
python preflight.py --config config/experiment.json --out <report.json>
python preflight.py --config config/experiment.json --check-capture   # opens the mic
```

## Milestone ledger

| Milestone | Status | Evidence / pending condition |
|---|---|---|
| M0 specification/review | `goal.md` 0.4 (iPad platform) reviewed: `M0-platform-004` complete (R13); research-owned decisions open | `goal.md`, `decisions.md` D11, historical design review |
| M1 audio feasibility | **Restarted for the iPad under 0.4.** iPad bench built and reviewed (`M1-ipad-005` complete, R16), not yet run on the iPad. The Windows-native layer (device/timing layer, preflight, avatar adapter) is built and reviewed, and is now PC reference only | `validation/audio_spike.md`, `validation/avatar_clock.md`, `validation/hardware_2026-11-22.md`, `reviews/`; capture FAIL on WASAPI (HW-1); acoustic onset measured on one output through the microphone path, without an electrical reference (HW-2); visual synchronisation NOT_RUN |
| M2 materials/tooling | Candidate text only | No final ten-story manifest, frozen recordings or approved allocation. The preflight will hash-verify a manifest once one exists |
| M3 controller | Not started | Device layer, guard contract and preflight now exist for it to build on; C12 and C16 land here |
| M4 interface | Not started for new system | Reusable baseline exists in `08_avisspeech` |
| M5 analysis/export | Not started | No implementation evidence |
| M6 experiment validation | Not started | Final-hardware tests and research gates pending |
| M7 model feasibility | Not started | RTX 2080 Ti compatibility/performance unverified |
| M8 conversation | Not started | No local conversation pipeline |

## Open gates

`goal.md` §14 is the decision list. Sharpened or added by M1 evidence and by
round-1 review:

- **iPad, speaker and microphone.** The iPad model, iPadOS/Safari version,
  and built-in or external loudspeaker and microphone are not chosen.
  Headphones are ruled out. Developer + research director, M1/M6. (The PC
  findings HW-1..HW-5 are history under 0.4.)
- **The 0.4 data flow.** Audio is buffered on the iPad and streamed over the
  room network to the local server. Research director/university, before
  collection.
- **Measured timing tolerance and calibration method.** Onset figures are
  estimates from PortAudio latency reporting, except the microphone-loopback
  measurement of 2026-11-22 (`validation/hardware_2026-11-22.md`). That
  measurement still lacks an electrical reference, so output and input error
  cannot be separated (HW-2) before any tolerance can be verified. The preflight now
  accumulates per-session measurements that a tolerance could be frozen from.
- **Detector profile** (`timing.DEFAULT_PROFILE`: 32 ms frames, 96 ms minimum
  speech, 150 ms hangover). Shapes where a speech offset lands; part of the
  frozen manipulation.
- **Which reading of "where speech ended" the live deadline counts from** —
  `run_end` (the in-speech run including hysteresis-band frames) or
  `last_strong` (the last frame above the speech threshold). This is now a
  `PauseTimer` configuration option recorded with each trial, default
  `run_end`. Both readings are recorded per event; they differ by the band
  dwell, which directly changes how much silence a participant received before
  the prompt. It governs the manipulation, not only the analysis.
- **The lateness budget** beyond which a deadline becomes a
  `deadline_already_past` deviation rather than a prompt (engineering default
  50 ms).
- **Whether a trial containing a counted recorder-side gap is analysable.**

Final materials and allocation, operational policies, scoring boundaries, data
governance and reconciled research approvals remain as in §14. None of these
block unrelated synthetic engineering. Live conversation is a later milestone
and cannot alter experiment behaviour.

## Resume contract

On each handoff update this file with the active checkpoint, actual changed
files, checks run (including failures), review packet/verdict, unresolved
finding IDs, owned running processes and the exact next action. Re-read actual
files before trusting a stale status entry. Preserve history in
review/validation records rather than appending duplicate status prose here.

No long-running process is owned by this session: every check is a short-lived
command that exited on its own. No file outside `09_nemotron` has been
modified; `08_avisspeech` is untouched.
