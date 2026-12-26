# Engineering decision record

Decisions the developer made while implementing `goal.md`, with the alternatives
and what each one costs. These are **engineering** choices. They do not settle
any research-owned decision in `goal.md` section 14, and several of them are
only valid if a research decision later confirms the operational rule they
implement.

Each entry: what was decided, why, what else was considered, and what would
overturn it.

---

## D1 — Commit prompt output at the deadline, never before it

**Decided (M1).** The encouragement clip is *armed* with its eligibility
deadline and is only handed to the device inside an audio callback that
observes `controller_time >= deadline`. Audible onset is therefore
`deadline + output latency + clip leading silence`, i.e. always late, by an
amount that can be bounded and reported.

**Why.** `goal.md` section 13 forbids an unintended early trigger, and
section 7 asks for a bounded delay *after* the deadline. Scheduling the buffer
hand-off early enough for the sound to land exactly on the deadline would make
onset depend on a latency estimate being right, and an overestimate would
produce a prompt before the participant's pause had actually qualified. It also
shortens the window in which resumed speech can still cancel the clip.

**Alternatives considered.** (a) Pre-roll: commit at `deadline - latency` so
onset lands on the deadline. Rejected: early triggers are a protocol violation,
and the cancellation window shrinks to nothing. (b) A timer thread that calls
`play()`. Rejected: timer wake-up jitter is added on top of device latency, and
the decision would not be serialised with the callback that actually moves the
samples.

**Overturned by.** A research decision that the prompt must be audible at the
threshold rather than after it, which would require measured latency
compensation and an accepted early-trigger risk.

## D2 — The output stream stays open for the whole session

**Decided (M1).** One `OutputPlayer` holds a single output stream from session
start to session end and emits silence when idle.

**Why.** Opening a stream per clip puts device initialisation (tens of
milliseconds, variable) inside the prompt's critical path, and the buffer depth
at commit time would differ from the depth during calibration. Keeping it open
makes the commit boundary mean the same thing in every trial.

**Cost.** The output device is held for the session, so it cannot be
reconfigured mid-session. That matches `goal.md` section 12: trial settings are
frozen at session start.

## D3 — Dropped input frames become timeline gaps, not padding

**Decided (M1).** When an input callback arrives later than the capture
timeline predicts (or reports an overflow), the recorder records a
`TimelineGap` with an *estimated* lost-frame count and starts a new timeline
segment. The WAV keeps exactly the frames the device delivered.

**Why.** The two alternatives both corrupt evidence. Inserting silence to keep
one linear sample/time mapping writes audio that never existed into a research
recording. Ignoring the gap makes every later sample index map to the wrong
time, which would silently shift annotated speech boundaries.

**Consequence.** `sample_to_time` is piecewise, and `time_to_sample` returns a
flag when the requested instant falls inside a gap. Any attempt with a gap is
flagged; whether such a trial is analysable is a research decision.

**Extended after review (round 1, findings C2 and C7).** Three changes. A block
the *recorder* dropped (writer backlog or a dead writer) is now recorded the
same way, with an exact `counted` frame count rather than an estimate -
previously such frames were counted as written, which left the file short while
every later sample index mapped to a time earlier than the truth, with
`continuous` still reporting true. Delivered and persisted frame counts are
tracked separately and reconciled at finalisation. And gap detection moved onto
PortAudio own block clock: without it, the only timing available is
callback-entry time, which carries 12-40 ms of scheduling jitter on this PC,
and no threshold on that could separate jitter from a lost 10 ms block; the
device clock does not jitter and a 2 ms tolerance suffices.

**Corrected after round 2 (findings R03-F01, F02, F03).** Three defects in
that mechanism were fixed. The device-clock reference is now dropped whenever
a block arrives without a device time and re-anchored by the next block that
carries one, so a host API that stops and resumes reporting block times (the
survey shows WDM-KS doing this, and WDM-KS is the only host API with an input
device on this PC) no longer reads the whole fallback run as lost audio; a
device-clock jump of a second or more is recorded as a
`device_time_discontinuity` anomaly with the lost count left unknown, rather
than converted into a fabricated number. The device-to-controller offset
estimator was described wrongly: on the real backend the observation is
`entry - currentTime`, both sampled at callback entry, so lateness cancels and
what remains is a slowly drifting epoch difference - it is now tracked
symmetrically and slowly, the derived block time is clamped so the mapping
never runs backwards, a large correction is noted as an `offset_steps` entry
rather than reported as a clock fault, and a device clock that genuinely runs
backwards is still flagged as `device_time_went_backwards`. And `continuous`
now requires the device-clock basis: on the callback-time basis a loss shorter
than the 80 ms tolerance is invisible, and the field says so
(`continuity_supported_by_basis`, `undetectable_gap_s`) instead of asserting
what the evidence cannot support. The fake backend now models the real
asymmetry - in device-time mode the block's controller time is derived from
the device clock plus a stable epoch, so callback lateness reaches
`entry_time` but not `first_frame_time`, exactly as PortAudio behaves.

## D4 — The silence threshold is added to the speech offset, once

**Decided (M1).** `SpeechSegmenter` reports a speech offset at the *end of the
last frame above the speech threshold*, and separately reports when the
detector could confirm it (after the hangover). `PauseTimer` adds the
configured threshold to the offset, never to the confirmation time.

**Why.** `goal.md` section 6 is explicit that the configured waiting interval
must not be added twice through detector hangover plus a second timer. A
participant at the 0.5 s condition must wait 0.5 s of real silence, not
0.5 s + 150 ms.

**Consequence.** The deadline can be in the past by the time the controller
hears about it. `validate_detector_profile` refuses any profile whose hangover
plus decision budget reaches the shortest configured threshold, rather than
letting that configuration run and be late.

**Corrected after review (round 1, finding C6).** That static check bounds only
the *fixed* part of the detector reporting delay. An earlier version of this
entry claimed it guaranteed a timely deadline, which was wrong: how long the
detector dwells in the hysteresis band before giving up on a run is
data-dependent and cannot be bounded from the profile. Two changes close the
gap. First, a frame in the hysteresis band now moves the silence origin, since
it is already being treated as speech - otherwise a participant trailing off
quietly would be dated as silent from the last loud frame and could receive the
prompt after a fraction of the assigned threshold. Second, `PauseTimer` exposes
`discovery_lateness` and refuses to be eligible when the deadline was already
past by more than a configurable budget (default 50 ms); the controller records
that as a `deadline_already_past` deviation and rearms instead of speaking.
Both readings of where speech ended are recorded per event.

**Corrected after round 2 (finding R03-F09).** That choice governs the *live*
deadline during collection, not only the analysis afterwards: the pause timer
consumes whichever origin is configured, and the two differ by the band dwell,
which is silence the participant may or may not have received before the
prompt. It is therefore a research decision about the manipulation, and it is
applied as configuration - `PauseTimer(origin="run_end" | "last_strong")`,
recorded with the trial - rather than by editing code. The engineering default
is `run_end`. The staleness guard (`too_late`) covers a different hazard from
the origin: with a valid profile on a healthy timeline an offset is always
confirmed before its deadline; it can still be discovered late when a capture
gap falls between the last speech frame and the confirming frame, or when a
real detector buffers beyond its nominal hangover, and those are the cases the
50 ms budget bounds (R03-F08).

## D5 — WASAPI, not the Windows default device

**Proposed (M1), pending final-hardware confirmation.** Use the WASAPI host API
for output, pinned by device identity rather than by index.

**Measured on this PC** (`validation/audio_spike.md` Findings 2 and 3; figures
corrected in round 1 of review, see below). Device-reported output latency and
worst callback interval, one second of silence per host API:

| Host API | Reported latency | Worst callback interval |
|---|---|---|
| MME (the Windows default here) | 180.0 ms | 33.5 ms |
| DirectSound | 240.0 ms | 30.0 ms |
| **WASAPI, device 8** | **22.0 ms** | **11.8 ms** |
| WDM-KS (SPDIF) | 40.7 ms | 40.3 ms |

Over 40 armed prompts, the estimated audible-onset delay after the eligibility
deadline, excluding the probe clip own 10 ms lead:

| Device | p95 | Of which device offset |
|---|---|---|
| WASAPI, device 8 | ~20.3 ms | 10.00 ms |
| Default MME | ~181 ms | 171.03 ms |

**Why.** The candidate engineering target in `goal.md` section 7 is a
playback-onset delay after the deadline of at most 100 ms at the 95th
percentile. The Windows default device misses it by nearly a factor of two;
WASAPI clears it with a wide margin. WASAPI also has the tightest callback
cadence, which matters because the commit decision is taken inside a callback.

**Corrected after review (round 1, finding C1).** The first version of this
entry quoted two single-shot figures (10.4 ms on WASAPI, 189 ms on MME) that
`validation/audio_spike.md` itself said must not be quoted, because they were
taken before the device buffer had filled. The spike meanwhile quoted
distribution figures inflated by 50 ms of probe-clip artifact. Both are
superseded by the table above, which separates the scheduling delay, the device
offset and the clip leading silence instead of summing them into one number.

**Not yet established.** These are estimates from PortAudio own latency
reporting, not acoustic measurements, and the two available reports still
disagree on WASAPI: `stream.latency` says 22.0 ms where the per-block DAC
offset says 10.00 ms. Resolving that needs the acoustic reference channel.
When this was written, the PC had no microphone; one was attached on
2026-11-22, and the measurement below is the first result. The device identity must also
be pinned in configuration and re-checked at session start, because PortAudio
indices move when a Bluetooth headset connects - and these measurements were
taken over a TeamViewer session, which can itself redirect or claim audio
endpoints, so they must be repeated at the physical machine with the final
speakers and microphone attached.

**First acoustic measurement (2026-11-22, `M1-fixes-003`).** Measured at the
physical machine with a wired USB microphone
(`validation/hardware_2026-11-22.md`). Clicks played through the
deadline-gated prompt path on the monitor's HDMI speaker were heard:

| Path | Median after the deadline | p95 | Net of the click's 10 ms lead (median / p95) | Estimate was short by |
|---|---|---|---|---|
| VZ239 HDMI, WASAPI | 111.6 ms | 114.9 ms | 101.6 / 104.9 ms | 83–88 ms |
| VZ239 HDMI, MME | 273.7 ms | 274.6 ms | 263.7 / 264.6 ms | 64 ms |

- **WASAPI stands.** On the same speaker it is 140.5 ms faster than MME from
  commit to sound, and 162 ms faster from the deadline, a figure that also
  includes MME's longer commit delay with the microphone open (28.1 ms
  against 6.3 ms).
- **The device-latency estimate is not a usable stand-in for the audible
  onset on this output.** The measured residual mixes output-side delay
  (HDMI transport and the monitor's audio processing are likely) with
  input-timestamp error. This setup cannot say in what proportion; the
  difference between the two host APIs' residuals cannot be assigned to
  either side (HW-2).
- On this speaker, WASAPI misses the 100 ms candidate target by about 5 ms,
  net of the click's lead. Choosing
  the output device is now an open item (HW-3), and each session's onset
  figures need a measured offset for the output actually used.

**Output-stall bound per host API (R07-F04).** `OutputPlayer.stall_bound_s`
is the larger of four blocks, twice the reported latency and 50 ms:

- WASAPI: 50 ms;
- MME: 360 ms;
- DirectSound: 480 ms.

On the last two, a stalled output parks the avatar's mouth for longer than
the adapter's 250 ms staleness limit before the fault stop. The preflight now
warns when that is the case (`output_stall_bound`). It is a further reason
not to fall back from WASAPI.

## D6 — int16 at 48 kHz, written through a queue, published by rename

**Decided (M1).** The preserved recording is 16-bit PCM mono at 48 kHz, written
by a writer thread fed from the audio callback, to `<name>.wav.partial`, renamed
to `<name>.wav` on finalisation. The detector gets a separate normalised 16 kHz
stream with an index map back to the original.

**Why.** 16-bit/48 kHz is standard for speech research and is what `wave` from
the standard library writes without an extra dependency. Disk I/O inside an
audio callback risks underruns, so the callback only copies bytes. The
`.partial` name makes an attempt that never finalised detectable after a crash,
which `goal.md` section 10 requires instead of a file that merely looks
complete.

**Cost.** A full-scale 16-bit recording cannot represent a very quiet signal as
finely as 24-bit or float. Microphone gain must be set during calibration.

**Known limitation, deferred to M3 (finding C12).** The `.partial` file is
detectable after a crash but reports zero frames, because `wave` writes its
header on close. The planned fix is to write the partial as raw PCM with a
sidecar metadata file and convert on finalisation, so a killed attempt is
recoverable rather than merely detectable.

**Also deferred to M3 (finding C18, from R01-F12 via R03-F06).** Publication
by `os.replace` is atomic but not proven durable: nothing flushes or `fsync`s
the file before the rename or the directory after it, so an attempt that was
"published" immediately before a power loss may not survive. The M3 storage
checkpoint owns both this and C12 together; its crash-recovery acceptance must
include a durability check, and until then the M3/M6 crash-recovery gate is
unpassed.

## D7 — A guard callable carries event precedence into the commit instant

**Decided (M1).** `OutputPlayer.arm(clip, candidate, guard=...)` takes a
non-blocking callable that returns a cancellation reason or `None`. It is
evaluated inside the callback, under the player lock, immediately before
commitment; a returned reason (or an exception) cancels the candidate silently.

**Why.** `goal.md` section 6 requires terminal conditions to be re-evaluated
immediately before output commitment, with Stop, fault, completion and timeout
all outranking an eligible encouragement. A guard evaluated at the only instant
that matters is simpler and harder to get wrong than mirroring controller state
into the audio layer.

**Constraint this imposes on M3.** The guard must read already-decided flags
and must not lock, allocate or block. The controller owns the one-prompt
allowance; the device layer only refuses to speak twice at once.

**The same contract applies to `on_fault` and to ledger writes from the audio
path (round 2, finding R03-F06).** `ContinuousRecorder` and `OutputPlayer`
call the controller-supplied `on_fault` synchronously, possibly from inside
the PortAudio callback and (for the player) while holding the player lock.
The handler must not block, take a lock a slow holder might own, do I/O, or
raise; it sets flags and returns, and the controller reads `faults` and the
ledger on its own thread. The ledger itself takes only a short uncontended
lock around the sequence counter and the append. Per-attempt scoping of the
prompt slot is likewise not optional: `arm()` and `play()` refuse to run
outside a `begin_attempt()`, and a candidate whose `trial_id` differs from
the current attempt is refused (R03-F07).

## D8 — Tests run on a fake backend with a manual clock

**Decided (M1).** `FakeBackend` implements the same interface as the PortAudio
backend and is pumped by the test, which advances a `ManualClock`. Every
Python test that touches an audio stream uses it (no count is given here: a
number in this sentence went stale in three consecutive rounds, R04-F05 and
R05-F03), and it models the two clock domains separately: the
device clock advances by exactly one block per block while callback entry can
be delayed, which is what makes the jitter-versus-loss cases testable at all.

**Why.** This PC currently exposes no input device at all, so a device-backed
test suite could not run here. More importantly, timing boundaries ("nothing
audible before the deadline", "the gap is 4800 frames") are only checkable
deterministically.

**Limit, stated wherever it matters.** A fake-backend pass is not hardware
validation. Real device latency, acoustic onset, echo and behaviour under load
are explicitly out of its scope and remain `NOT_RUN` in
`validation/audio_spike.md`.

## D9 — The browser extrapolates from snapshot arrival, not from the controller clock

**Decided (M1, avatar checkpoint).** `src/clock-adapter.js` timestamps each
position snapshot when it arrives and extrapolates from that local instant. It
does not attempt to map `controller_time` into the browser time base.

**Why.** `controller_time` is a `perf_counter` reading inside another process.
`performance.now()` has a different epoch and its own drift, and `goal.md`
section 7 states plainly that browser timing is not authoritative. Estimating
the offset between the two clocks would mean estimating it *across the very
transport whose latency is the unknown* - and getting it wrong moves the mouth
in whichever direction the error points, including early.

**Cost, stated rather than hidden.** The mouth lags by however long a snapshot
took to arrive, L. During a clip's pre-roll it lags by about **2L**:
`pre_roll_s` is stated relative to `controller_time`, but the adapter subtracts
it from an arrival-based age, so at arrival the remaining pre-roll is overstated
by L on top of the arrival lag itself (R05-F12a). On loopback both are
sub-millisecond, but they are real biases, they are never subtracted out, and
`transportBiasNote` on the adapter says so. They are currently unmeasured
because there is no transport yet (M3/M4 own the server).

**Alternatives considered.** (a) Clock-offset estimation with a slow tracker,
as the device offset uses. Rejected for now: the device-offset estimator works
because both of its terms are sampled at the same instant, which is exactly
what a cross-process transport cannot offer. Worth revisiting once the real
transport exists and its jitter can be characterised. (b) Having the browser
drive its own `<audio>` element. Rejected outright: the goal forbids playing
the same clip twice, and it would put protocol-critical timing on the browser.

## D10 — The controller publishes what the renderer cannot infer

**Decided (M1, avatar checkpoint).** `timing.PlaybackPosition` gained two
fields because a cross-language check showed the renderer was guessing at both:

- `pre_roll_s` - seconds until the clip becomes audible. Frames handed to the
  device sit in its output buffer first, so for the first output-latency of a
  clip the audible position is still zero. Extrapolating through that window
  ran the mouth ahead of the sound by the device latency at the start of every
  clip, roughly 20 ms on the bench configuration, and the start of a clip is
  where lip sync is most visible.
- `ended_reason` - why playback stopped. An idle snapshot carries no clip:
  `file_time` and `duration` are both zero whether the clip finished or an
  operator stopped it. The adapter had been inferring completion from
  `file_time` reaching `duration`, which cannot work on an idle snapshot, and
  `goal.md` section 6 requires terminal reasons to stay distinct.

**Why publish rather than infer.** In both cases the controller already knew
the answer and the renderer structurally could not. An inference that happens
to be right on the bench and wrong on real hardware is worse than no
inference: this is the same lesson as D5's latency reports and D3's gap basis.
The adapter now maps an absent `ended_reason` to "stopped" rather than
"completed", because "the clip finished" is the one reading that could be
mistaken for the participant having heard the whole prompt.

**How they were found.** `tools/make_position_trace.py` drives the real
`OutputPlayer` and emits a trace in which only every fifth position is
delivered to the adapter; the rest are assertions the adapter must reach by
extrapolating, with the controller's own position as the expected value. Both
defects failed that check on its first run. Hand-written fixtures on each side
would have agreed with each other and been wrong together.

**Extended after review R05.** The same principle covered three more gaps,
each a case where the controller knew the answer and the published contract
did not say it:

- *A clip that is starting.* Between `play()` and the first callback the
  audible start is unknown, and `position()` used to report that window as
  "not playing", which the adapter correctly read as a stop - for the whole
  clip (R05-F05). It now publishes playing at file time 0, with the stream's
  reported latency as `pre_roll_s` because nothing better is known yet.
- *The audible end* - `audible_end_s`, the symmetric twin of `pre_roll_s`. The
  last block is written one output latency before it is heard. The position
  used to flip to "not playing" at write completion, which closed the mouth
  early and, more seriously, would have handed M3 an "instruction audible end"
  (`goal.md` §6, `recall_cap_origin`) early by the output latency on every
  trial (R05-F06). The position now stays `playing` through the tail and
  `OutputPlayer.audible_end` exposes the controller-time instant. The
  alternative R05 offered - a post-roll field and a deferred stop in the
  adapter - was not taken, because it would leave every other consumer of
  the playing flag with the early end. An explicit stop still reports stopped
  at once: frames already in the device buffer will be heard (`goal.md` §6
  promises no perfect cancellation), but the mouth must not keep animating a
  clip the controller abandoned.
- *The adapter's lifecycle.* `arm()` before every `playTrack`, latched stops,
  a staleness clock that starts at arm, and a required `generation`
  (R05-F04, F08, F09). This is the browser half of the same rule: the adapter
  acts only on what it has been told for *this* clip. When the UI names the
  clip's generation at `arm()`, a stated end of that clip is honoured even if
  no playing snapshot was delivered first (R06-F03).
- *An output stall* (R06-F02). The snapshots are fresh while the audio clock
  behind them has stopped, which the adapter cannot see. The controller can:
  past `OutputPlayer.stall_bound_s` without a callback, a loaded clip is
  published as not-playing with `ended_reason: "output_stall_fault"` and
  recorded once as a fatal `output_stalled` fault. Deferring this to an M3
  output watchdog was the alternative; it was not taken because the published
  position is exactly where the false "playing" came from.
  - **The stall is latched for its generation (R07-F02).** If callbacks
    resume, the clip is not published as playing again: a fatal fault was
    recorded, and a healthy-looking snapshot would invite the UI to re-arm a
    faulted clip. Only `play()`, a commit or `stop()` clears it.
  - **The player does not stop output on a stall; the controller does.** M3's
    `on_fault` handler must call `stop(OUTPUT_STALL_FAULT)` on
    `output_stalled`, or `stop()` with any reason containing "fault". The stop
    starts a new generation, and from then on the published reason is the
    one passed to `stop()`. A plain `stop()` would turn the fault into an
    operator-style stop for every snapshot after the first (R08-F05). The
    handler must not call `close()`, because it runs with the player lock
    held.
  - **The tail is covered.** Normally a tail is shorter than the bound. It
    outlasts the bound when the per-block offset exceeds the reported
    latency, the disagreement D5 records, and a test covers that case
    (R07-F01).
  - **The reason string is a cross-language contract.** The adapter maps a
    reason to a fault only if it contains "fault". The JS tests read the
    constant from `audio_io.py` rather than a copy (R07-F01).
- *An armed generation also guards the start (R07-F03).* With the clip's
  generation named at `arm()`, a newer generation *playing* before any
  snapshot of the armed clip means the armed clip ended unseen. The adapter
  stops as `superseded` rather than drive the old track with the new clip's
  position.

**Still unestablished.** `pre_roll_s` and the audible end inherit the
device-latency uncertainty recorded in D5 (two estimators that disagree by
about 12 ms on WASAPI). Mid-clip both come from the per-block DAC time, not the
reported latency. Visual synchronisation is unverified;
`tools/avatar_clock_check.html` exists to check the adapter against the real
renderer and has not been opened.

---

## D11 — The experiment runs in Safari on the participant's iPad (2026-11-22)

**Decided by the developer**, recorded in `goal.md` 0.4. The participant's
iPad runs the trial controller in the browser: playback, continuous recording,
speech detection, the pause timer and the prompt decision. The intended clock
is one `AudioContext` shared by playback and capture; that this works on the
iPad is a hypothesis for M1, not an established fact. A local server on the room network serves the site over
HTTPS, stores recordings and relays the researcher's actions from a second
device. Output is a loudspeaker: participants are older adults who may not
accept anything worn.

**Why the timing stays on the iPad.** The developer chose an option
described as "the iPad's browser plays, records and times". A design in
which the server decided when the prompt plays was not offered; it would put
Wi-Fi between the pause deadline and the sound. `goal.md`
section 5 already forbade timing-critical playback that depends on Wi-Fi.
Researcher actions still cross the network; their delay is measured, not
assumed (`goal.md` section 9).

**Alternatives considered.**

The developer was offered these in two steps. First, in the coordinator's
reply on 2026-11-22, option A (keep 0.3) or option B (the iPad does
everything); the developer answered "option b as i needed it all to be runned
in an ipad or on a website". Then, in two questions, where it runs and how the
researcher controls it:

- Keep 0.3 (native audio on a Windows PC, the iPad only as a display).
  Rejected, in the developer's words above.
- Everything on the iPad, with no server. Not chosen.
- An internet-hosted website. Not chosen. It would send participant audio off
  the local network and needs approval first.
- For the researcher, a hidden control mode on the participant's iPad. Not
  chosen; the researcher uses a second device.

**What it changes in this record.**

- **D5 (WASAPI) no longer applies to the deployment.** Its measurements
  describe the development PC. The iPad's output delay must be measured on
  the iPad; Safari's reported output latency is an estimate until then.
- **D9 and D10 (network snapshots to the renderer)** were built for a renderer
  in another process. On the iPad the renderer shares the controller's clock,
  so the snapshot transport, its staleness fault and the transport-latency
  bias are not needed for the participant display. They may still serve an
  observer view.
- **D10's lesson carries over, though its transport does not:** a clip is
  audible until one output delay after its scheduled end. Recall time zero is
  the instruction's *audible* end (`goal.md` section 6), so it must add the
  measured output delay to the scheduled end on the iPad too.
- **D1, D3, D4 and D7 carry over as rules**, to be reimplemented on the audio
  clock and re-tested: commit at the deadline and never before it; gaps are
  timeline gaps, not padding; the threshold is added once; precedence is
  re-checked at the commit instant. D3's gap test compared the device clock
  with the frame count; Safari has no direct equivalent of PortAudio's
  device timestamps, so how an `AudioWorklet` capture detects dropped frames
  is an M1 question. In Web Audio a clip is scheduled with
  `start(when)`; where the "last moment to cancel" lies is not documented and
  must be measured, as D1 required for PortAudio.
- **D2, D6 and D8** carry over in spirit: a long-lived output, int16 48 kHz
  storage on the server (the iPad's capture rate must be checked; it may not
  be 48 kHz), and fake-clock tests.

**What would overturn it.** M1 on the iPad showing that Safari cannot hold a
continuous recording for a whole trial, cannot be kept from suspending audio
during a supervised session, or cannot meet the frozen timing tolerance
through any loudspeaker. Also: capture and playback cannot share a usable
clock, or loudspeaker sound reaching the nearby microphone cannot be told
apart from the participant's speech. Any of those returns the platform
question to the developer and the research director.

## D12 — The experiment is bilingual, Japanese and English (2026-12-02)

**Decided by the developer**, recorded in `goal.md` 0.5. Asked what
"bilingual for Japanese and English" should cover, the developer chose
"Whole experiment" over "speech detection only" and "conversation mode
only": a participant can do the experiment in English or in Japanese.

**What it changes.**

- **Materials and protocol:** English stories, rubrics, question wording
  and encouragement are needed, and so is the research approval for an
  English arm. These are research-owned (`goal.md` section 14); until then,
  English material is a development fixture.
- **Voice:** AivisSpeech is Japanese-only, so an English local voice must be
  chosen and matched to the Japanese one.
- **Speech detection:** the detector that sets "where speech ended" must be
  validated on both languages. Prior work suggests Silero VAD may cut
  Japanese sentence endings (a vendor report). That would start the pause
  timer early.
- **D4 (the detector profile is part of the manipulation):** this now holds
  per language. If one profile does not fit both, the threshold must mean
  the same thing in each.

**Conversation mode too** (2026-12-02, R26-F02). Asked whether the later
conversation mode (M7/M8) is also bilingual, the developer said yes. It
listens and replies in Japanese or English, so its speech recognition, its
replies and its voice need both languages. This does not change the order
of delivery: the experiment comes first.

**What would overturn it.** The research director or the ethics review not
approving an English arm, which returns the experiment to Japanese only.
That would not by itself change conversation mode, which is outside the
experimental protocol.

## D13 — Build the whole system from ui/ux.md and the story draft (2026-12-06)

**Decision (researcher, 2026-12-06).** Build the end-to-end system that `ui/ux.md` and `STORY_COMPLETION_AND_EVALUATION_DRAFT.md` describe. Three choices were asked and answered:

1. **Camera: full.** Three modes: off, preview only (never sent or stored), and saved video. Saved video needs its own confirmation of video consent in the session setup. It never replaces the microphone recording used for timing and scoring.
2. **Recording periods: trials and practice.** Audio, and video in saved-video mode, is kept and uploaded only during trial and practice attempts. The ratings are typed by the researcher, and nothing is kept between trials.
   - **Between trials** the microphone stream (and the camera, in saved-video mode) stays **open but unrecorded**, as before, and the iPad label says so.
   - **It is closed** at a break, after any Stop, and at the end of the session (End session).
   - There is no continuous session recorder.
   - *Corrected 2026-12-06 (R57-F11): the first wording said the microphone is "off" between trials, which the system never did.*
3. **Draft materials: load them, marked.** P00 and S07–S09 (texts, units, examples) and the candidate rating wording go into `texts.json` and `config/ratings.json`, labelled as drafts with no native-speaker review. This makes it possible to render clips and run the whole flow.

**Added 2026-12-07 (researcher).**
- **Video retention:** saved videos are kept for **5 years on the local PC**, in the research-data root. The 5 years count from the day the video was saved on the server, when its `video.json` is written with its keep-until date. `tools/retention_report.py` lists the videos that are past that date; nothing is deleted automatically.
- **Voices:** every installed voice whose clips pass the lip-sync track check stays available as a session option, each at its rate-matched speed (`tools/render_voice_sets.py`, `stimuli/voices/`). That is 18 of the 19; fumifumi fails the check (`validation/mouth_live.md`). The Setup form chooses one per session, and it is fixed for the session.

**Not decided by this.**
- **Video protocol and consent:** saved video is outside `goal.md`'s data inventory. Its purpose, consent wording and access are research decisions still open; retention is now set (above). The policy when video fails is chosen per session in Setup. Until the rest is approved, saved video is for development only.
- **Approval of the drafts:** the drafts are not approved materials; native-speaker review and the pilot remain.
- **Other draft rules:** the draft's scoring rules (prefix credit, set accounting, both-trials missingness, the double-scored subset) are implemented as proposals and recorded in every export.

**What would overturn it.** No approval for video, which means the camera stays off. Reviewed wording that differs from the drafts means it replaces them, and the clips are rendered again.

## D14 — Question-based study: method choices for the controller (2026-12-09)

**Context.** `DEVELOPMENT_PLAN.md` (2026-12-09) follows the protocol and consent form revised 2026-12-08 (`Downloads/Ethics/Latest`). In the new design:
- three fixed questions per story;
- thresholds of 1.0, 1.5 and 2.0 s;
- at most one encouragement per question;
- an End answer button (回答を終える) beside the spoken 「以上です」;
- the camera off.

The plan left four choices open before the controller could be built. The researcher settled them on 2026-12-09.

**Decided (researcher).**
1. **All three questions are always asked.** The 180 s story limit is kept by holding back a minimum answer time for each question still to come. Each answer's cap is `min(90, story time left − 30 × questions still to ask)`. The answer period runs from the question's audible end and counts thinking pauses and the encouragement, not story or question playback, nor the between-question pause. The 30 s reserve is an engineering default, recorded with every story; the researcher must confirm it before the allocation is frozen.
2. **The instruction plays in the practice story only.** Main stories go from the story to Q1. The instruction wording is the protocol's (研究計画書 6-1), without the earlier extra sentence 「どこから話しても大丈夫です。」.
3. **A timed-out answer moves on by itself**, through the same between-question screen (「次の質問を聞いてください」) and fixed 2 s pause as End answer. The reason is logged.
4. **Claude drafts the 30 questions**, marked as drafts for Japanese-speaking reviewers (`texts.json` `questions_design`). There are three open wordings, the same in every main story apart from the person's name: they follow the story's order and name no unit's answer.

**Implemented.**
- Controller: `src/experiment/questions.js` (QCTL-001).
- Materials, server and pages: QUI-001.
- Scoring, export and replay: QSCORE-001.

**This supersedes D13 for new sessions.**
- Camera and saved video: the server refuses any camera mode except off. The video routes and the iPad camera code are removed. Videos saved before stay readable.
- The 0.5 s threshold and the free-recall flow.

Sessions made before carry no `protocol` field. They are analysed with their own thresholds and reported apart, never pooled.

**Not decided by this.**
- How encouragements across the three questions add up into the secondary scores. Measures are stored per question; the story sums are marked provisional.
- **No speech in a question-based story** (FIXED_RULES `question_no_speech`, a proposal):
  - a story whose every answer reached its time limit with no speech is the "timeout with no speech" that `no_speech_timeout` governs: excluded by default, never a silent 0;
  - an answer ended by End answer or the mark before any speech is "nothing to add" and is scored as given;
  - a unit marked in an answer where the detector heard no speech needs review.

  The research team decides whether these readings stand.
- The End answer button against the protocol's spoken 「以上です」: the instructions and consent materials must be reconciled before collection.
- The wording of the button and its helper text, and of the 30 questions: they need Japanese-speaking reviewers.
- The frozen allocation.

## D15 — Saved video returns, optional for each participant (2026-12-09)

**Context.** D14 followed the 2026-12-08 protocol, under which no face images or video were collected (研究計画書 8-1). The researcher wants facial expressions available for review, and will amend the protocol and consent form so that video is **optional for each participant, by a separate consent**.

**Decided (researcher, 2026-12-09).**
- Video is optional: a separate consent item, unticked by default.
- People review the video, live or in the replay. There is no automatic expression analysis.

**Implemented.** Restored from before D14 (`git show f030586^`) and adapted:
- **Setup:** a separate video-consent tick; camera "off" or "record"; a failure policy chosen in advance (continue with audio only, or stop the story).
- **Server:** refuses "record" without the video consent. In a **study session** it also requires `config/video_approval.json` to say `approved: true` and to list the session's consent form version. Until then only development sessions (never study data) can record. The approval is copied into the session's setup.
- **iPad:**
  - the camera has its own tap and a plain-Japanese indicator (カメラ オン, ● 録画中);
  - the self-view shows only during setup, for framing;
  - one video file is recorded per story and uploaded and checked like the audio (`video.json`);
  - the failure policy applies if the camera fails.
- **Retention:** the same rule as the other research data (the later of study end + 5 years and final publication + 3 years). Since neither date is known, `video.json` records the rule, not a date. `tools/retention_report.py` shows it. Nothing is deleted automatically.
- **Review:** the replay page shows the video beside the Tanuki and the audio.

**Not decided by this.**
- The amended protocol and consent wording, and their approval: the researcher records it in `config/video_approval.json`.
- Who may view the video, and for which analyses.
- Whether a participant who declines video is handled differently in the analysis. The code treats video as never needed for scoring.

## D16 — The answer boundary, audible exposure and the behaviour record (2026-12-25)

**Context.** `review.md` (25 December 2026) reproduced false invitations from the Tanuki's own question, placed the encouragement's first word up to 0.3 s after the start of its file, and listed the Chapter 5 measures the exports lacked.

**Implemented.**
- **Answer start.** The answer opens when the question's words end (`speech_span_s`), not after the silence closing the file. The raw file times stay in each play.
- **Boundary guard.** A detected run that began before answer start + 0.35 s counts as the participant's only if it goes on past that point. Otherwise it is recorded (`boundary_speech`, flag `boundary_speech_not_armed`) and arms nothing. The offline reference cuts use the guard stored in each record; older records have none and are analysed as they ran.
- **Why 0.35 s.** Over the 540 draft question clips the detector ran on at most 0.156 s after the last word. The iPad bench gives at most about 0.083 s of output plus capture delay. The rest is margin for the room.
- **Exposure.** `exposure.py` makes one decision (none, cancelled, committed, stopped before voice, audible, cut short, uncertain) for scoring, ratings, replay and exports, from the first word. An adjudicated behaviour sheet can replace it; the scoring and behaviour pages keep showing the record's own estimate, so reviewers stay independent. Free-recall sessions keep the rule they were scored with (the file's start). "Heard by the participant" is a separate field.
- **Prompt-dependent scores** are blank, not equal to the full score, when no encouragement was audible or the record cannot tell.
- **Compound units** can carry the times of each required detail; a cut then needs every detail to survive. Cut scores are `provisional` until a sheet says its units were checked.
- **Behaviour record.** `behavior.py` and `experiment/behavior.html`; three new export tables.

**Cost of the guard.** A complete answer that begins over the question and ends within 0.35 s of its last word gets no invitation from that speech, and reads as "no speech detected" unless the participant speaks again. The same holds for one that starts just after the question and ends within that time. The audio is kept. A unit credited there asks for review, which an adjudicated behaviour sheet settles by marking checked speech at that time.

**Alternatives not taken.** Muting the microphone during playback would lose the overlap measure. Echo cancellation would need validating in the room and could remove quiet speech.

**Needs confirming (researcher).** The guard length and answer start, on the final iPad, voice, volume and room; the 0.5 s tolerance matching a reviewed pause to the detected one; the coding rules for fillers, breaths and noise.

---

## Open research decisions these choices depend on

Listed here only to make the dependency visible; the owners and deadlines are
in `goal.md` section 14.

| Engineering decision | Depends on research confirming |
|---|---|
| D1 | That the prompt may be audible shortly *after* the threshold |
| D4 | The detector profile (frame size, hangover) as part of the frozen manipulation; which reading of "where speech ended" the live deadline counts from (`run_end` or `last_strong`), and the lateness budget beyond which a deadline becomes a deviation |
| D5 | Superseded for deployment by D11; kept for the development PC |
| D11 | The final iPad/speaker/microphone configuration, the frozen timing tolerance and the approved data flow |
| D12 | Approval of an English arm and its materials, the English voice, and whether the speech-detector profile must differ by language (`goal.md` section 14) |
| D7 | The event precedence table and the rearming rule in `goal.md` section 6 |
| D9, D10 | Nothing research-owned. Both are engineering choices about where a number is computed; neither changes the manipulation |
