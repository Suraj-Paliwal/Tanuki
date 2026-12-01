"""M1 audio feasibility checks for the Tanuki experiment controller.

Run from ``09_nemotron``:

    python tools/check_audio.py                       # inventory + synthetic
    python tools/check_audio.py --playback            # also opens the speakers
    python tools/check_audio.py --duplex --allow-microphone
    python tools/check_audio.py --out validation/audio_check.json

Three levels, deliberately separated by what they actually prove:

``inventory``
    Lists host APIs and devices and says whether capture and playback are even
    possible. Opens no stream.

``synthetic``
    Runs the controller's capture/playback state machine on the fake backend
    with a manual clock: no device, fully deterministic. Proves the logic, not
    the hardware.

``playback`` (``--playback``)
    Opens the real output device and plays a short quiet test tone, audibly.
    Measures callback cadence, device-reported latency and the delay between an
    eligibility deadline and the commit that follows it. These are scheduling
    and device-latency figures; the acoustic onset is *not* measured here. A
    microphone and a recorded playback reference are required for that, and
    this tool will not invent it.

``duplex`` (``--duplex --allow-microphone``)
    Opens the microphone. Needs both flags, and refuses if no input device
    exists. Nothing in the default or ``--playback`` path records audio. PASS
    means the capture timeline confirms continuity; a host API that gives no
    device timestamps cannot confirm it and is INCONCLUSIVE, and a drift figure
    is only reported when the capture is long enough to support one.

``acoustic`` (``--acoustic-onset N --allow-microphone``)
    Opens the microphone *and* the output, plays N short sharp clicks through
    the deadline-gated prompt path, and finds each click in the recording. The
    measured onset is the microphone's timestamped first threshold crossing
    relative to the eligibility deadline. It still depends on the input
    stream's own timestamps (the ADC latency the driver reports) and on the
    speaker-to-microphone distance (about 3 ms per metre), which this setup
    cannot separate; an electrical loopback reference would be needed for
    that. The recording is held in a temporary directory and deleted.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

import audio_io  # noqa: E402
from audio_io import (  # noqa: E402
    CAPTURE_RATE,
    DEFAULT_BLOCKSIZE,
    PROBE_COMMITTED_LATE,
    PROBE_STUCK,
    AudioFault,
    ContinuousRecorder,
    FakeBackend,
    OutputPlayer,
    SoundDeviceBackend,
    inventory,
    run_commit_probe,
    silence_clip,
    tone_clip,
)
from dataclasses import replace  # noqa: E402

from timing import (  # noqa: E402
    DEFAULT_PROFILE,
    DetectorProfile,
    ManualClock,
    MonotonicClock,
    PauseTimer,
    PromptCandidate,
    ResampleMap,
    SpeechSegmenter,
    TimingLedger,
    validate_detector_profile,
)

PASS, FAIL, NOT_RUN, BLOCKED = "PASS", "FAIL", "NOT_RUN", "BLOCKED"
#: Ran, but the evidence cannot support a pass or a fail - for example a
#: capture whose timing basis could not have seen a lost block.
INCONCLUSIVE = "INCONCLUSIVE"
INCOMPLETE = "INCOMPLETE"

#: Shortest capture over which a drift figure is reported. Block timestamps
#: jitter by a few milliseconds, which over 2 s alone is >1000 ppm of
#: apparent drift; over 10 s it is a few hundred, still only an upper bound.
DRIFT_MIN_CAPTURE_S = 10.0


def verdict(counts: dict[str, int]) -> str:
    """The report's overall verdict from its status counts.

    A report containing NOT_RUN, INCONCLUSIVE or BLOCKED checks is not a
    pass. Stamping "PASS" on one invites exactly the misreading
    EGM_WORKFLOW.md section 6 forbids: missing evidence is not evidence.
    """
    if counts.get(FAIL):
        return FAIL
    if counts.get(BLOCKED):
        return BLOCKED
    if counts.get(NOT_RUN) or counts.get(INCONCLUSIVE):
        return INCOMPLETE
    return PASS


def _result(name: str, status: str, detail: str, **data) -> dict:
    return {"check": name, "status": status, "detail": detail, **data}


# --- environment --------------------------------------------------------------

def environment() -> dict:
    env = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "numpy": np.__version__,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    for mod in ("sounddevice", "soundfile", "onnxruntime"):
        try:
            env[mod] = __import__(mod).__version__
        except Exception as exc:
            env[mod] = f"unavailable: {type(exc).__name__}"
    return env


# --- synthetic checks ---------------------------------------------------------

def synthetic_checks() -> list[dict]:
    """Device-free end-to-end run of the capture/playback state machine."""
    out: list[dict] = []
    rate, block = CAPTURE_RATE, DEFAULT_BLOCKSIZE
    block_s = block / rate

    # The one named profile, so the tool, the tests and the documented
    # settings cannot drift apart (round-1 finding R02-F08).
    profile = replace(DEFAULT_PROFILE, detector="synthetic-probabilities")
    thresholds = [0.5, 1.0, 2.0]
    try:
        validate_detector_profile(profile, thresholds, decision_budget_s=block_s)
        out.append(_result(
            "detector_profile_serves_shortest_threshold", PASS,
            f"hangover {profile.hangover_ms:.0f} ms + {block_s * 1000:.0f} ms "
            f"decision budget < {min(thresholds):.1f} s"))
    except ValueError as exc:
        out.append(_result("detector_profile_serves_shortest_threshold", FAIL,
                           str(exc)))

    # Pause timing: the configured interval is added once to the real offset.
    for threshold in thresholds:
        seg = SpeechSegmenter(profile, ResampleMap(rate, 16_000),
                              lambda i: i * profile.frame_s)
        timer = PauseTimer(threshold, profile=profile)
        speech_frames = 10
        for event in seg.push_all([0.9] * speech_frames + [0.0] * 8):
            timer.note_event(event)
        expected = speech_frames * profile.frame_s + threshold
        ok = timer.deadline is not None and abs(timer.deadline - expected) < 1e-9
        out.append(_result(
            f"pause_deadline_{threshold}s", PASS if ok else FAIL,
            f"deadline {timer.deadline!r}, expected {expected:.6f} "
            f"(offset {speech_frames * profile.frame_s:.3f}s + {threshold}s)",
            detector_delay_s=profile.hangover_s))

    # Recording + deadline-gated prompt on one shared manual clock.
    clock = ManualClock(0.0)
    backend = FakeBackend(clock, output_latency=0.020)
    ledger = TimingLedger(clock=clock)
    with tempfile.TemporaryDirectory() as tmp:
        rec = ContinuousRecorder(Path(tmp) / "synthetic.wav", backend=backend,
                                 clock=clock, samplerate=rate, blocksize=block,
                                 ledger=ledger)
        player = OutputPlayer(backend=backend, clock=clock, samplerate=rate,
                              blocksize=block, ledger=ledger)
        rec.start()
        player.open()
        mic, speaker = backend.streams[0], backend.streams[1]

        clip = tone_clip(0.6, samplerate=rate, clip_id="synthetic-encouragement")
        player.begin_attempt("synthetic")
        deadline = clock.now() + 0.5
        cand = PromptCandidate(trial_id="synthetic", threshold_s=0.5,
                               deadline=deadline, scheduled_at=clock.now())
        player.arm(clip, cand)

        def speech(frames):
            return (np.ones((frames, 1), np.int16) * 6000)

        backend.pump_all(40, sources={mic: speech})      # 400 ms: before deadline
        early = cand.committed
        backend.pump_all(40, sources={mic: speech})      # past the deadline
        result = rec.finalize()
        player.close()

    out.append(_result("no_prompt_before_deadline", FAIL if early else PASS,
                       "candidate was committed before its deadline" if early
                       else "output stayed silent until the deadline"))
    committed = cand.committed and cand.committed_at is not None
    out.append(_result(
        "prompt_commits_after_deadline", PASS if committed else FAIL,
        f"committed_at - deadline = "
        f"{(cand.committed_at - deadline) * 1000:.2f} ms" if committed
        else "candidate never committed",
        commit_delay_ms=(cand.committed_at - deadline) * 1000 if committed else None,
        audible_onset=cand.audible_onset.as_record() if cand.audible_onset else None))
    out.append(_result(
        "recording_continuous_through_prompt",
        PASS if result.integrity["continuous"] and result.frames == 80 * block
        else FAIL,
        f"{result.frames} frames written, gaps={len(result.integrity['gaps'])}",
        integrity=result.integrity))
    out.append(_result(
        "recording_finalized_atomically", PASS if result.finalized else FAIL,
        f"published={result.finalized} sha256={result.sha256[:16]}..."))
    return out


# --- real device checks -------------------------------------------------------

def playback_check(*, seconds: float = 1.0, amplitude: float = 0.08,
                   device=None, blocksize: int = DEFAULT_BLOCKSIZE) -> list[dict]:
    """Open the real output device and play an audible quiet test tone."""
    out: list[dict] = []
    clock = MonotonicClock()
    ledger = TimingLedger(clock=clock)
    try:
        backend = SoundDeviceBackend(clock)
    except Exception as exc:
        return [_result("playback_stream", BLOCKED,
                        f"sounddevice unavailable: {type(exc).__name__}: {exc}")]

    entries: list[float] = []
    methods: set[str] = set()
    player = OutputPlayer(backend=backend, clock=clock, samplerate=CAPTURE_RATE,
                          blocksize=blocksize, device=device, ledger=ledger)
    original = player._callback

    def instrumented(outdata, timing, status):
        entries.append(timing.entry_time)
        methods.add(timing.method)
        original(outdata, timing, status)

    player._callback = instrumented
    try:
        player.open()
    except Exception as exc:
        return [_result("playback_stream", FAIL,
                        f"could not open output: {type(exc).__name__}: {exc}")]

    try:
        latency = player.latency_s
        clip = tone_clip(seconds, amplitude=amplitude, samplerate=CAPTURE_RATE,
                         clip_id="bench-tone")
        player.begin_attempt("bench")
        deadline = clock.now() + 0.30
        cand = PromptCandidate(trial_id="bench", threshold_s=0.5,
                               deadline=deadline, scheduled_at=clock.now())
        player.arm(clip, cand)
        t_end = clock.now() + 0.30 + seconds + 0.60
        while clock.now() < t_end:
            time.sleep(0.01)
        out.append(_result(
            "playback_stream", PASS,
            f"opened at {CAPTURE_RATE} Hz, blocksize {blocksize}, "
            f"device-reported output latency {latency * 1000:.1f} ms",
            reported_output_latency_ms=latency * 1000,
            block_timing_method=sorted(methods)))
        if cand.committed:
            delay_ms = (cand.committed_at - deadline) * 1000
            onset = cand.audible_onset
            out.append(_result(
                "commit_delay_after_deadline", PASS if delay_ms >= 0 else FAIL,
                f"commit {delay_ms:.2f} ms after the deadline; estimated audible "
                f"onset {(onset.seconds - deadline) * 1000:.2f} ms after it",
                commit_delay_ms=delay_ms,
                estimated_onset_delay_ms=(onset.seconds - deadline) * 1000,
                onset_method=onset.method,
                onset_uncertainty_ms=(onset.uncertainty_s or 0.0) * 1000))
        else:
            out.append(_result("commit_delay_after_deadline", FAIL,
                               "armed prompt never committed"))
        if len(entries) > 2:
            gaps = [b - a for a, b in zip(entries, entries[1:])]
            nominal = blocksize / CAPTURE_RATE
            out.append(_result(
                "callback_cadence", PASS,
                f"{len(entries)} callbacks; interval median "
                f"{statistics.median(gaps) * 1000:.2f} ms "
                f"(nominal {nominal * 1000:.2f} ms), max "
                f"{max(gaps) * 1000:.2f} ms",
                callbacks=len(entries),
                median_interval_ms=statistics.median(gaps) * 1000,
                max_interval_ms=max(gaps) * 1000,
                nominal_interval_ms=nominal * 1000,
                underruns=player.underruns))
        else:
            out.append(_result("callback_cadence", FAIL,
                               f"only {len(entries)} callbacks observed"))
        # The onset above is an estimate from the device latency report; the
        # report's single acoustic_onset entry says how to measure it.
    finally:
        player.stop("bench_complete")
        player.close()
    return out



def survey_outputs(*, blocksize: int = DEFAULT_BLOCKSIZE,
                   seconds: float = 1.0, host_apis=None) -> list[dict]:
    """Open each candidate output device briefly and compare its latency.

    Emits silence only - nothing audible, nothing recorded. The point is the
    device-reported output latency and the callback cadence, because those
    together bound how soon after an eligibility deadline a prompt can become
    audible. The MME default device is not necessarily the right one.
    """
    out: list[dict] = []
    clock = MonotonicClock()
    try:
        backend = SoundDeviceBackend(clock)
        import sounddevice as sd
    except Exception as exc:
        return [_result("output_survey", BLOCKED,
                        f"sounddevice unavailable: {type(exc).__name__}: {exc}")]

    hostapi_names = [a["name"] for a in sd.query_hostapis()]
    wanted = set(host_apis or hostapi_names)
    seen: set[str] = set()
    for index, dev in enumerate(sd.query_devices()):
        if dev["max_output_channels"] < 1:
            continue
        api = hostapi_names[dev["hostapi"]]
        if api not in wanted or api in seen:
            continue          # first output device per host API is enough
        seen.add(api)
        name = str(dev["name"]).replace("\n", " ").strip()
        entries: list[float] = []
        methods: set[str] = set()

        def record_block(outdata, timing, status, _e=entries, _m=methods):
            _e.append(timing.entry_time)
            _m.add(timing.method)

        stream = None
        try:
            stream = backend.open_output(samplerate=CAPTURE_RATE, channels=1,
                                         blocksize=blocksize, device=index,
                                         callback=record_block)
            stream.start()
            deadline = clock.now() + seconds
            while clock.now() < deadline:
                time.sleep(0.01)
            latency = stream.latency
            if isinstance(latency, (tuple, list)):
                latency = latency[-1]
            gaps = [b - a for a, b in zip(entries, entries[1:])]
            out.append(_result(
                f"output_survey[{api}]", PASS if entries else FAIL,
                f"device {index} {name!r}: reported latency "
                f"{float(latency) * 1000:.1f} ms, {len(entries)} callbacks, "
                f"max interval {max(gaps) * 1000:.2f} ms" if gaps else
                f"device {index} {name!r}: no callbacks",
                device_index=index, device_name=name, hostapi=api,
                reported_output_latency_ms=float(latency) * 1000,
                callbacks=len(entries),
                max_interval_ms=(max(gaps) * 1000) if gaps else None,
                median_interval_ms=(statistics.median(gaps) * 1000) if gaps else None,
                block_timing_method=sorted(methods)))
        except Exception as exc:
            out.append(_result(f"output_survey[{api}]", BLOCKED,
                               f"device {index} {name!r}: "
                               f"{type(exc).__name__}: {exc}",
                               device_index=index, hostapi=api))
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
    return out



def _percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return None
    k = max(0, min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1)))))
    return ordered[k]


def commit_distribution(*, trials: int = 30, device=None,
                        blocksize: int = DEFAULT_BLOCKSIZE,
                        clip_s: float = 0.05) -> list[dict]:
    """Arm many prompts on the real output device and report the spread.

    The clips are silent, so this is inaudible. What it measures is the
    scheduling path: how long after an eligibility deadline the controller
    commits, and what audible onset the device's latency report implies. The
    candidate target in goal.md section 7 is a 95th-percentile onset delay of
    at most 100 ms - this check produces a number comparable to it, but from
    device-reported latency, not from sound. The acoustic figure still requires
    a recorded playback reference.
    """
    clock = MonotonicClock()
    try:
        backend = SoundDeviceBackend(clock)
    except Exception as exc:
        return [_result("commit_distribution", BLOCKED,
                        f"sounddevice unavailable: {type(exc).__name__}: {exc}")]
    player = OutputPlayer(backend=backend, clock=clock, samplerate=CAPTURE_RATE,
                          blocksize=blocksize, device=device)
    try:
        player.open()
    except Exception as exc:
        return [_result("commit_distribution", FAIL,
                        f"could not open output: {type(exc).__name__}: {exc}")]

    # A tone with a known leading silence, not a silent clip. A silent clip
    # has no audible onset at all, and an earlier version of this probe added
    # its whole length to every onset estimate as "leading silence" - inflating
    # the reported figures by exactly the clip length.
    # Faintly audible on purpose: a clip quiet enough to be silent has no
    # onset to estimate, so the probe must carry a real one. The 10 ms lead
    # also makes the clip-lead component non-zero and therefore checkable.
    clip = tone_clip(clip_s, amplitude=0.02, lead_silence=0.010,
                     samplerate=CAPTURE_RATE, clip_id="commit-probe")
    if not clip.has_audible_onset:
        return [_result("commit_distribution", FAIL,
                        "probe clip has no detectable onset")]
    commit_delays: list[float] = []
    onset_delays: list[float] = []
    device_offsets: list[float] = []
    leads: list[float] = []
    skipped_no_onset = 0
    early = timed_out = 0
    late = 0
    try:
        for i in range(trials):
            # Shared with the session preflight so the two loops cannot drift
            # apart; its waits are separately bounded and it reports a clip
            # that never finishes instead of arming over it (R05-F01).
            try:
                probe = run_commit_probe(player, clip, f"probe-{i}",
                                         clock=clock, sleep=time.sleep,
                                         threshold_s=0.5, slack_s=0.5)
            except AudioFault as exc:
                return [_result("commit_distribution", FAIL,
                                f"probe {i} raised {type(exc).__name__}: {exc}",
                                failed_trial=i, committed=len(commit_delays),
                                timed_out=timed_out)]
            if probe.outcome == PROBE_STUCK:
                return [_result("commit_distribution", FAIL,
                                f"probe {i}: {probe.detail}", failed_trial=i,
                                committed=len(commit_delays),
                                timed_out=timed_out)]
            if not probe.committed:
                timed_out += 1
                continue
            cand = probe.candidate
            if probe.outcome == PROBE_COMMITTED_LATE:
                late += 1
            delay = (cand.committed_at - probe.deadline) * 1000.0
            if delay < 0:
                early += 1
            commit_delays.append(delay)
            # A probe without an onset estimate is dropped from the onset
            # distribution and counted, never recorded as zero (R03-F10c).
            if (cand.onset_delay_s is None or cand.device_offset_s is None
                    or cand.clip_leading_silence_s is None):
                skipped_no_onset += 1
            else:
                device_offsets.append(cand.device_offset_s * 1000.0)
                leads.append(cand.clip_leading_silence_s * 1000.0)
                onset_delays.append(cand.onset_delay_s * 1000.0)
    finally:
        player.stop("probe_complete")
        player.close()

    if len(commit_delays) < trials:
        return [_result("commit_distribution", FAIL,
                        f"only {len(commit_delays)}/{trials} prompts committed "
                        f"({timed_out} timed out)",
                        committed=len(commit_delays), timed_out=timed_out)]
    out = [_result(
        "no_early_commitment", FAIL if early else PASS,
        f"{early} of {trials} commitments landed before their deadline",
        early=early, trials=trials)]
    out.append(_result(
        "commit_delay_distribution", PASS,
        f"n={trials} commit delay median "
        f"{statistics.median(commit_delays):.2f} ms, p95 "
        f"{_percentile(commit_delays, 0.95):.2f} ms, max "
        f"{max(commit_delays):.2f} ms"
        + (f"; {late} committed only in the timeout race" if late else ""),
        n=trials,
        committed_late=late,
        median_ms=statistics.median(commit_delays),
        p95_ms=_percentile(commit_delays, 0.95),
        max_ms=max(commit_delays),
        min_ms=min(commit_delays)))
    p95 = _percentile(onset_delays, 0.95)
    if not onset_delays:
        out.append(_result(
            "estimated_onset_delay_distribution", NOT_RUN,
            f"no probe produced an onset estimate ({skipped_no_onset} skipped)",
            skipped=skipped_no_onset))
        return out
    out.append(_result(
        "device_offset_distribution", PASS,
        f"n={trials} device offset median "
        f"{statistics.median(device_offsets):.2f} ms, max "
        f"{max(device_offsets):.2f} ms (buffer time minus commit instant)",
        n=trials,
        median_ms=statistics.median(device_offsets),
        max_ms=max(device_offsets),
        method="estimated"))
    out.append(_result(
        "estimated_onset_delay_distribution", PASS,
        f"n={trials} estimated onset delay median "
        f"{statistics.median(onset_delays):.2f} ms, p95 {p95:.2f} ms, max "
        f"{max(onset_delays):.2f} ms = commit delay "
        f"{statistics.median(commit_delays):.2f} + device offset "
        f"{statistics.median(device_offsets):.2f} + clip lead "
        f"{statistics.median(leads):.2f} (medians) - device-latency estimate, "
        f"not acoustic",
        n=len(onset_delays),
        skipped_no_onset=skipped_no_onset,
        median_ms=statistics.median(onset_delays),
        p95_ms=p95,
        max_ms=max(onset_delays),
        components_median_ms={
            "commit_delay": statistics.median(commit_delays),
            "device_offset": statistics.median(device_offsets),
            "clip_leading_silence": statistics.median(leads),
        },
        method="estimated",
        caveat="sum of a scheduling delay, a device-reported latency and a "
               "property of the clip; the acoustic onset is unmeasured"))
    # Reported as its own check so a passing "we measured the spread" cannot be
    # read as "the device meets the target". The 100 ms figure is the candidate
    # engineering target in goal.md section 7, not an approved bound.
    out.append(_result(
        "meets_candidate_onset_target", PASS if p95 <= 100.0 else FAIL,
        f"estimated p95 onset delay {p95:.2f} ms vs the 100 ms candidate "
        f"target (a proposal, not a research-approved tolerance; the acoustic "
        f"onset is still unmeasured)",
        p95_ms=p95, candidate_target_ms=100.0,
        meets_candidate_target=bool(p95 <= 100.0),
        basis="estimated"))
    return out


def _capture_verdict(integrity: dict) -> tuple[str, str]:
    """PASS only for a capture the timeline confirms continuous (R-cap-1).

    Frames alone are not a pass: the integrity record already says whether a
    gap, a clock anomaly or an unverifiable timing basis was seen.
    """
    if integrity.get("empty") or not integrity.get("frames_written"):
        return FAIL, "no frames captured"
    if integrity.get("continuous"):
        return PASS, "continuous on the device clock"
    if not integrity.get("continuity_supported_by_basis"):
        basis = integrity.get("gap_basis")
        what = ("this host API gave no device timestamps"
                if basis == "callback_time" else
                "only some blocks carried device timestamps")
        return INCONCLUSIVE, (
            f"continuity cannot be confirmed: {what} "
            f"(basis {basis}), so a loss under "
            f"{integrity.get('undetectable_gap_s', 0) * 1000:.0f} ms is "
            f"invisible; use a WASAPI input")
    reasons = []
    if integrity.get("gaps"):
        reasons.append(f"{len(integrity['gaps'])} gap(s), "
                       f"~{integrity.get('frames_lost_estimate', 0)} frames "
                       f"estimated lost")
    if integrity.get("clock_anomalies"):
        jumps = [abs(a.get("jump_s", 0.0)) * 1000
                 for a in integrity["clock_anomalies"]
                 if isinstance(a, dict)]
        reasons.append(f"{len(integrity['clock_anomalies'])} clock anomal"
                       f"{'y' if len(integrity['clock_anomalies']) == 1 else 'ies'}"
                       + (f" (largest {max(jumps):.1f} ms)" if jumps else ""))
    if not integrity.get("all_frames_persisted"):
        reasons.append("not every frame reached the file")
    return FAIL, "not continuous: " + "; ".join(reasons or ["see integrity"])


def _drift_report(integrity: dict, captured_s: float) -> tuple[float | None, str]:
    """The drift figure, or why none is reported (R-cap-3)."""
    if integrity.get("gap_basis") != "device_clock":
        return None, "drift not reported: no device timestamps"
    if captured_s < DRIFT_MIN_CAPTURE_S:
        return None, (f"drift not reported: {captured_s:.1f} s captured, "
                      f"{DRIFT_MIN_CAPTURE_S:.0f} s needed for a meaningful "
                      f"figure")
    ppm = integrity.get("drift_ppm")
    if ppm is None:
        return None, "drift not reported: no rate baseline"
    return ppm, f"drift {ppm:+.0f} ppm over {captured_s:.1f} s (an upper bound)"


def duplex_check(*, allow_microphone: bool, seconds: float = 2.0,
                 input_device=None, backend=None, clock=None,
                 sleep: Callable[[float], None] = time.sleep,
                 inventory_fn: Callable[[], dict] = inventory) -> list[dict]:
    if not allow_microphone:
        return [_result("duplex_capture", BLOCKED,
                        "live microphone capture needs --allow-microphone; "
                        "not run")]
    if backend is None:
        info = inventory_fn()
        if input_device is None and not info.get("default_capture_available"):
            return [_result("duplex_capture", BLOCKED,
                            "no default input device; pass --input-device to "
                            "use one of: "
                            + ", ".join(info.get("input_devices", []))
                            if info.get("capture_possible") else
                            "no input-capable device: "
                            + "; ".join(info.get("warnings", [])))]
    clock = clock or MonotonicClock()
    ledger = TimingLedger(clock=clock)
    backend = backend or SoundDeviceBackend(clock)
    with tempfile.TemporaryDirectory() as tmp:
        rec = ContinuousRecorder(Path(tmp) / "duplex.wav", backend=backend,
                                 clock=clock, samplerate=CAPTURE_RATE,
                                 blocksize=DEFAULT_BLOCKSIZE, ledger=ledger,
                                 device=input_device)
        rec.start()
        sleep(seconds)
        result = rec.finalize()
    integrity = result.integrity
    status, why = _capture_verdict(integrity)
    captured_s = result.frames / CAPTURE_RATE
    drift, drift_text = _drift_report(integrity, captured_s)
    return [_result(
        "duplex_capture", status,
        f"{result.frames} frames ({captured_s:.2f} s of {seconds:.1f} s "
        f"requested); {why}; {drift_text}",
        requested_s=seconds, captured_s=captured_s, drift_ppm_reported=drift,
        integrity=integrity)]


# --- acoustic onset -------------------------------------------------------------

def click_clip(*, duration: float = 0.02, freq: float = 2000.0,
               amplitude: float = 0.3, lead_silence: float = 0.010,
               samplerate: int = CAPTURE_RATE) -> audio_io.Clip:
    """A burst that starts at full level, for onset timing.

    ``tone_clip`` fades in over 5 ms, which is right for a bench tone and
    wrong for timing: a threshold crossing would land somewhere inside the
    fade depending on the microphone gain. Only the end is faded.
    """
    lead = int(round(lead_silence * samplerate))
    body = int(round(duration * samplerate))
    t = np.arange(body, dtype=np.float64) / samplerate
    # Cosine phase: the first sample is already at full amplitude.
    wave_f = np.cos(2 * np.pi * freq * t) * amplitude
    fade = min(int(0.005 * samplerate), body // 2)
    if fade > 0:
        wave_f[-fade:] *= np.linspace(1.0, 0.0, fade)
    samples = np.zeros((lead + body, 1), np.int16)
    samples[lead:, 0] = (wave_f * 32767).astype(np.int16)
    return audio_io._clip_from_array("acoustic-click", samples, samplerate)


def detect_onset(samples: np.ndarray, *, noise: tuple[int, int],
                 search: tuple[int, int], k: float = 8.0,
                 floor: float = 300.0,
                 sustain: int = 96) -> tuple[int | None, float]:
    """First sample in ``search`` where the click starts and keeps going.

    The threshold is ``k`` times the RMS of the ``noise`` window, but never
    below ``floor`` (int16 units), so a near-silent room does not set it at the
    level of the noise itself. A crossing only counts if at least a quarter
    of the next ``sustain`` samples (2 ms at 48 kHz) exceed half the
    threshold: the click is 20 ms long, while a tap or a click of the room is
    not, and the first wired run had such transients trigger before the click
    (2026-11-22).
    Returns the index (or ``None``) and the threshold used.
    """
    x = np.abs(samples.astype(np.float64).reshape(-1))
    n0, n1 = max(0, noise[0]), max(0, min(noise[1], x.size))
    rms = float(np.sqrt(np.mean(x[n0:n1] ** 2))) if n1 > n0 else 0.0
    threshold = max(k * rms, floor)
    s0, s1 = max(0, search[0]), min(search[1], x.size)
    if s1 <= s0:
        return None, threshold
    for hit in np.nonzero(x[s0:s1] > threshold)[0]:
        i = int(s0 + hit)
        window = x[i:i + sustain]
        # A sine at or above the threshold spends about two thirds of its
        # time above half of it; a loud 0.2 ms tap covers a tenth of the
        # window. RMS was fooled by a loud tap.
        if window.size == sustain and \
                float(np.mean(window > 0.5 * threshold)) >= 0.25:
            return i, threshold
    return None, threshold


#: A click detected more than this *earlier* than the run's median residual
#: is a suspect: a room transient that crossed the threshold before the click.
#: The real path is stable to a few ms (2026-11-22: 17 of 20 clicks within
#: 5 ms of each other). A *late* outlier is a real observation - an HDMI
#: resync, say - and stays in the distribution and its maximum (R08-F02).
SUSPECT_RESIDUAL_MS = 15.0

#: Detection windows relative to the eligibility deadline ``d``. The search
#: opens before ``d`` so that a detection mapped earlier than the commit - a
#: physically impossible onset, from early input timestamps or a transient -
#: is seen and flagged rather than clamped to the window start (R08-F03).
#: The noise window ends before the search opens.
NOISE_WINDOW_S = (-0.120, -0.055)
SEARCH_FROM_S = -0.050


def _read_wav(path: Path) -> np.ndarray:
    import wave
    with wave.open(str(path), "rb") as w:
        data = w.readframes(w.getnframes())
        ch = w.getnchannels()
    return np.frombuffer(data, dtype=np.int16).reshape(-1, ch)[:, 0]


def acoustic_onset_check(*, allow_microphone: bool, trials: int,
                         device=None, input_device=None,
                         blocksize: int = DEFAULT_BLOCKSIZE,
                         amplitude: float = 0.3, gap_s: float = 0.4,
                         target_ms: float = 100.0,
                         backend=None, clock=None,
                         sleep: Callable[[float], None] = time.sleep
                         ) -> list[dict]:
    """Measure when each prompt click is heard, through the microphone."""
    if not allow_microphone:
        return [_result("acoustic_onset", BLOCKED,
                        "the acoustic measurement records the microphone; it "
                        "needs --allow-microphone")]
    clock = clock or MonotonicClock()
    backend = backend or SoundDeviceBackend(clock)
    click = click_clip(amplitude=amplitude, samplerate=CAPTURE_RATE)
    rows: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        rec = ContinuousRecorder(Path(tmp) / "acoustic.wav", backend=backend,
                                 clock=clock, samplerate=CAPTURE_RATE,
                                 blocksize=blocksize, device=input_device)
        player = OutputPlayer(backend=backend, clock=clock,
                              samplerate=CAPTURE_RATE, blocksize=blocksize,
                              device=device)
        rec.start()
        try:
            player.open()
        except Exception:
            rec.finalize(reason="output_open_failed")
            raise
        try:
            sleep(0.5)                      # both streams settle
            for i in range(trials):
                probe = run_commit_probe(player, click, f"acoustic-{i}",
                                         clock=clock, sleep=sleep,
                                         threshold_s=0.5)
                cand = probe.candidate
                rows.append({
                    "trial": i, "outcome": probe.outcome,
                    "deadline": probe.deadline,
                    "committed_at": cand.committed_at,
                    "estimated_onset": (cand.audible_onset.seconds
                                        if cand.audible_onset else None),
                })
                if not probe.player_reusable:
                    break
                sleep(gap_s)                # let the room go quiet again
            sleep(0.3)
        finally:
            player.close()
            result = rec.finalize()
        samples = _read_wav(Path(result.path)) if result.frames else \
            np.zeros(0, np.int16)

    integrity = result.integrity
    timeline = rec.timeline
    lead_ms = (click.leading_silence_s or 0.0) * 1000
    for row in rows:
        row.update(measured_onset=None, threshold=None, suspect=False,
                   suspect_reason=None, residual_ms=None)
        if row["committed_at"] is None or not result.frames:
            continue
        d = row["deadline"]
        est_delay = ((row["estimated_onset"] - d)
                     if row["estimated_onset"] is not None else 0.0)
        noise = (timeline.time_to_sample(d + NOISE_WINDOW_S[0])[0],
                 timeline.time_to_sample(d + NOISE_WINDOW_S[1])[0])
        search = (timeline.time_to_sample(d + SEARCH_FROM_S)[0],
                  timeline.time_to_sample(d + max(0.6, 3 * est_delay))[0])
        idx, threshold = detect_onset(samples, noise=noise, search=search)
        row["threshold"] = threshold
        if idx is None:
            continue
        row["measured_onset"] = timeline.sample_to_time(idx)
        if row["estimated_onset"] is not None:
            row["residual_ms"] = (row["measured_onset"]
                                  - row["estimated_onset"]) * 1000
        # The click's body cannot sound before the commit that put the clip
        # in the device buffer plus the clip's own leading silence, and a
        # detection on the first sample of the window was already loud when
        # the window opened. Neither is a measured onset (R08-F03, R09-F01).
        if idx <= search[0]:
            row.update(suspect=True, suspect_reason="at_window_start")
        elif row["measured_onset"] < row["committed_at"] + lead_ms / 1000:
            row.update(suspect=True, suspect_reason="before_clip_body")

    requested = trials
    outcomes: dict[str, int] = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    committed = [r for r in rows if r["committed_at"] is not None]
    found = [r for r in committed if r["measured_onset"] is not None]
    # goal.md section 7's target includes "no unintended early trigger". A
    # commit before its deadline is a controller fact, measured without the
    # microphone, so it is counted over every committed trial and fails the
    # target on every path, detected or not (R09-F02, R10-F01).
    early_commits = sum(1 for r in committed
                        if r["committed_at"] < r["deadline"])
    early_trigger = (f"early trigger: {early_commits} commit(s) before the "
                     f"deadline")
    out: list[dict] = []
    # Every requested trial must have run, committed and finished. A stuck
    # probe ends the run early and a timed-out one never played; both are
    # playback failures this tool exists to surface, not a smaller sample
    # (R08-F01). Same rule as commit_distribution.
    shortfall = []
    if len(rows) < requested:
        shortfall.append(f"only {len(rows)} of {requested} trials ran")
    if outcomes.get(PROBE_STUCK):
        shortfall.append(f"{outcomes[PROBE_STUCK]} stuck")
    if len(committed) < len(rows):
        shortfall.append(f"{len(rows) - len(committed)} never committed")
    detect_status = (PASS if not shortfall and committed
                     and len(found) == len(committed) else FAIL)
    detail = (f"click found in {len(found)} of {len(committed)} committed "
              f"trials; {requested} requested; outcomes "
              + ", ".join(f"{k}={v}" for k, v in sorted(outcomes.items())))
    if shortfall:
        detail += " - " + "; ".join(shortfall)
    elif detect_status != PASS:
        detail += (" - check the microphone is near the speaker and the "
                   "volume is up")
    out.append(_result("acoustic_onset_detection", detect_status, detail,
                       requested_trials=requested, outcomes=outcomes,
                       trials=rows))
    if not found:
        if early_commits:
            out.append(_result(
                "meets_candidate_onset_target_acoustic", FAIL,
                early_trigger + "; no click detected to measure the onset",
                early_commits=early_commits))
        return out

    # Early outliers relative to the plausible detections only.
    plausible = [r["residual_ms"] for r in found
                 if not r["suspect"] and r["residual_ms"] is not None]
    centre = statistics.median(plausible) if plausible else None
    for r in found:
        if (not r["suspect"] and centre is not None
                and r["residual_ms"] is not None
                and r["residual_ms"] < centre - SUSPECT_RESIDUAL_MS):
            r.update(suspect=True, suspect_reason="early_outlier")
    kept = [r for r in found if not r["suspect"]]
    suspects = [r for r in found if r["suspect"]]
    cap_status, cap_why = _capture_verdict(integrity)
    dist_status = (PASS if cap_status == PASS and detect_status == PASS
                   and not suspects and kept else INCONCLUSIVE)
    suspect_text = ("; suspect detection(s) left out: " + ", ".join(
        f"trial {r['trial']} {r['suspect_reason']} "
        f"{(r['measured_onset'] - r['deadline']) * 1000:+.1f} ms"
        for r in suspects) if suspects else "")
    cap_text = "" if cap_status == PASS else f"; capture {cap_why}"
    if not kept:
        out.append(_result(
            "acoustic_onset_distribution", INCONCLUSIVE,
            "no plausible detection" + suspect_text + cap_text,
            suspect_detections=len(suspects), capture_integrity=integrity,
            method="measured_microphone_loopback"))
        out.append(_result(
            "meets_candidate_onset_target_acoustic",
            FAIL if early_commits else INCONCLUSIVE,
            (early_trigger + "; " if early_commits else "")
            + "no measured onset to compare with the target",
            early_commits=early_commits))
        return out

    def ms(values):
        return [v * 1000 for v in values]

    measured = ms(r["measured_onset"] - r["deadline"] for r in kept)
    residual = [r["residual_ms"] for r in kept if r["residual_ms"] is not None]
    commit_ms = ms(r["committed_at"] - r["deadline"] for r in kept)
    post_commit = ms(r["measured_onset"] - r["committed_at"] for r in kept)
    med = statistics.median(measured)
    p95 = _p95(measured)
    # A sound measured before the deadline is microphone evidence (R09-F02).
    early_onsets = sum(1 for v in measured if v < 0)
    out.append(_result(
        "acoustic_onset_distribution", dist_status,
        f"n={len(measured)} measured onset of the click after the deadline: "
        f"median {med:.1f} ms, p95 {p95:.1f} ms, min {min(measured):.1f} ms, "
        f"max {max(measured):.1f} ms; early: {early_onsets} sound(s) and "
        f"{early_commits} commit(s) before the deadline "
        f"(the click has {lead_ms:.0f} ms of leading silence; net of it, "
        f"median {med - lead_ms:.1f} ms, p95 {p95 - lead_ms:.1f} ms). "
        f"Components, medians: commit delay "
        f"{statistics.median(commit_ms):.1f} ms, commit to sound "
        f"{statistics.median(post_commit):.1f} ms. Measured minus "
        f"device-latency estimate: median {statistics.median(residual):+.1f} "
        f"ms, range {min(residual):+.1f}..{max(residual):+.1f} ms. "
        f"Microphone path, including its own timestamp error and the "
        f"acoustic distance" + suspect_text + cap_text,
        measured_onset_ms=measured, residual_vs_estimate_ms=residual,
        commit_delay_ms=commit_ms, commit_to_sound_ms=post_commit,
        clip_lead_ms=lead_ms, suspect_detections=len(suspects),
        early_commits=early_commits, early_onsets=early_onsets,
        capture_integrity=integrity,
        method="measured_microphone_loopback"))
    # The target verdict is only as good as the distribution behind it
    # (R08-F02): a PASS or FAIL from an INCONCLUSIVE distribution would
    # outrank the evidence. An early commit fails it regardless, because
    # that does not depend on the microphone at all. A kept sound before the
    # deadline needs one: it is after its commit plus the lead, or it would
    # be a before_clip_body suspect, so the commit was more than the lead
    # early. It is counted and printed, and judged through the commit.
    early_text = ""
    if early_commits:
        target_status = FAIL
        early_text = (f"; {early_trigger}, {early_onsets} sound(s) measured "
                      f"before it")
    elif dist_status != PASS:
        target_status = INCONCLUSIVE
    else:
        target_status = PASS if p95 <= target_ms else FAIL
    out.append(_result(
        "meets_candidate_onset_target_acoustic", target_status,
        f"measured p95 onset delay {p95:.1f} ms vs the {target_ms:.0f} ms "
        f"candidate target, which also requires no early trigger (a "
        f"proposal, not a research-approved tolerance)" + early_text
        + ("" if dist_status == PASS or early_commits else
           "; not judged, the distribution is inconclusive")))
    return out


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1,
                       max(0, int(round(0.95 * (len(ordered) - 1)))))]


# --- main ---------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--playback", action="store_true",
                    help="open the real output device and play an audible test tone")
    ap.add_argument("--commit-trials", type=int, default=0,
                    help="arm this many silent prompts on the real output "
                         "device and report the commit/onset-delay spread")
    ap.add_argument("--survey", action="store_true",
                    help="open one output device per host API (silence only) and "
                         "compare reported latency and callback cadence")
    ap.add_argument("--duplex", action="store_true",
                    help="open the microphone (also needs --allow-microphone)")
    ap.add_argument("--allow-microphone", action="store_true",
                    help="explicit consent to record from the live microphone")
    ap.add_argument("--seconds", type=float, default=None,
                    help="test tone length for --playback (default 1 s) and "
                         "capture length for --duplex (default 2 s; 10 s or "
                         "more for a drift figure)")
    ap.add_argument("--acoustic-onset", type=int, default=0, metavar="N",
                    help="play N clicks and time them through the microphone "
                         "(also needs --allow-microphone)")
    ap.add_argument("--blocksize", type=int, default=DEFAULT_BLOCKSIZE)
    ap.add_argument("--device", default=None,
                    help="output device index or name for --playback")
    ap.add_argument("--input-device", default=None,
                    help="input device index for --duplex (needed when no "
                         "default input exists)")
    ap.add_argument("--out", default=None, help="write the JSON report here")
    args = ap.parse_args(argv)

    device = args.device
    if device is not None and str(device).lstrip("-").isdigit():
        device = int(device)

    report = {
        "tool": "tools/check_audio.py",
        "audio_io_module": str(Path(audio_io.__file__).name),
        "environment": environment(),
        "inventory": inventory(),
        "checks": [],
    }
    report["checks"].extend(synthetic_checks())
    if args.survey:
        report["checks"].extend(survey_outputs(blocksize=args.blocksize))
    if args.commit_trials:
        report["checks"].extend(commit_distribution(
            trials=args.commit_trials, device=device, blocksize=args.blocksize))
    if args.playback:
        report["checks"].extend(playback_check(
            seconds=args.seconds if args.seconds is not None else 1.0,
            device=device, blocksize=args.blocksize))
    else:
        report["checks"].append(_result(
            "playback_stream", NOT_RUN,
            "run with --playback to open the real output device"))
    input_device = args.input_device
    if input_device is not None and str(input_device).lstrip("-").isdigit():
        input_device = int(input_device)
    report["checks"].extend(duplex_check(
        allow_microphone=args.allow_microphone, input_device=input_device,
        seconds=args.seconds if args.seconds is not None else 2.0)
        if args.duplex else
        [_result("duplex_capture", NOT_RUN,
                 "run with --duplex --allow-microphone")])
    if args.acoustic_onset:
        report["checks"].extend(acoustic_onset_check(
            allow_microphone=args.allow_microphone,
            trials=args.acoustic_onset, device=device,
            input_device=input_device, blocksize=args.blocksize))
    else:
        report["checks"].append(_result(
            "acoustic_onset", NOT_RUN,
            "no acoustic measurement: every onset figure above is an "
            "estimate from the device latency report (goal.md section 7). "
            "Run with --acoustic-onset N --allow-microphone"))

    counts: dict[str, int] = {}
    for check in report["checks"]:
        counts[check["status"]] = counts.get(check["status"], 0) + 1
    report["summary"] = counts
    report["verdict"] = verdict(counts)

    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")

    inv = report["inventory"]
    print(f"capture_available={inv.get('capture_available')} "
          f"playback_available={inv.get('playback_available')}")
    for warning in inv.get("warnings", []):
        print(f"  ! {warning}")
    for check in report["checks"]:
        print(f"{check['status']:<8} {check['check']}: {check['detail']}")
    print("summary:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print("verdict:", report["verdict"])
    if args.out:
        print("report:", args.out)
    return 1 if counts.get(FAIL) else 0


if __name__ == "__main__":
    raise SystemExit(main())
