"""Tests for tools/check_audio.py's microphone checks, on the fake backend.

No device is opened. What these cover: that the capture check reports PASS
only for a capture its own timeline confirms continuous, honours the requested
length and withholds a drift figure it cannot support (the three bugs the
2026-11-22 wired run exposed); and that the acoustic-onset measurement finds a
click in a simulated speaker-to-microphone loopback at exactly the delay the
simulation put there. What they do not cover: a real room, a real microphone,
or the accuracy of a real input stream's timestamps.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import check_audio  # noqa: E402
from audio_io import (  # noqa: E402
    CAPTURE_RATE, DEFAULT_BLOCKSIZE, PROBE_STUCK, PROBE_TIMED_OUT,
    FakeBackend, ProbeResult,
)
from timing import ManualClock, PromptCandidate  # noqa: E402

RATE = CAPTURE_RATE
BLOCK = DEFAULT_BLOCKSIZE
BLOCK_S = BLOCK / RATE


def _streams(backend, kind):
    return [s for s in backend.streams if s.kind == kind and s.active]


class CaptureCheckTest(unittest.TestCase):
    def _run(self, seconds, *, method="device_time", gap_at=None):
        clock = ManualClock(100.0)
        backend = FakeBackend(clock)

        def sleep(s):
            stream = _streams(backend, "input")[0]
            blocks = int(round(s / BLOCK_S))
            for i in range(blocks):
                gap = 0.05 if gap_at is not None and i == gap_at else 0.0
                stream.pump(1, method=method, gap_s=gap)

        return check_audio.duplex_check(
            allow_microphone=True, seconds=seconds, backend=backend,
            clock=clock, sleep=sleep)[0]

    def test_a_continuous_capture_on_the_device_clock_passes(self):
        result = self._run(2.0)
        self.assertEqual(result["status"], check_audio.PASS)
        self.assertTrue(result["integrity"]["continuous"])

    def test_frames_alone_are_not_a_pass_when_a_gap_was_seen(self):
        """Bug 1: any frames used to be a PASS, even with continuous: false."""
        result = self._run(2.0, gap_at=50)
        self.assertGreater(result["integrity"]["frames_written"], 0)
        self.assertFalse(result["integrity"]["continuous"])
        self.assertEqual(result["status"], check_audio.FAIL)
        self.assertIn("gap", result["detail"])

    def test_a_capture_with_no_device_timestamps_is_inconclusive(self):
        """MME gives no device timestamps, so continuity is unverifiable."""
        result = self._run(2.0, method="fallback")
        self.assertEqual(result["status"], check_audio.INCONCLUSIVE)
        self.assertIn("cannot be confirmed", result["detail"])
        self.assertIsNone(result["drift_ppm_reported"])

    def test_the_requested_length_is_captured(self):
        """Bug 2: --seconds was ignored and the capture was always 2 s."""
        result = self._run(5.0)
        self.assertAlmostEqual(result["captured_s"], 5.0, delta=2 * BLOCK_S)

    def test_no_drift_figure_from_a_short_capture(self):
        """Bug 3: a 2 s capture printed ~10,000 ppm from timestamp jitter."""
        short = self._run(2.0)
        self.assertIsNone(short["drift_ppm_reported"])
        self.assertIn("drift not reported", short["detail"])
        # The fake pumps faster than real time, so the writer thread needs a
        # queue deeper than the 512 blocks a real-time capture ever uses.
        import functools
        deep = functools.partial(check_audio.ContinuousRecorder,
                                 max_queue_blocks=10_000)
        with mock.patch.object(check_audio, "ContinuousRecorder", deep):
            long = self._run(check_audio.DRIFT_MIN_CAPTURE_S + 1)
        self.assertEqual(long["status"], check_audio.PASS)
        self.assertIsNotNone(long["drift_ppm_reported"])
        self.assertLess(abs(long["drift_ppm_reported"]), 1.0)

    def test_no_drift_figure_without_device_timestamps_however_long(self):
        """R08-F06: the basis rule, not only the length rule."""
        import functools
        deep = functools.partial(check_audio.ContinuousRecorder,
                                 max_queue_blocks=10_000)
        with mock.patch.object(check_audio, "ContinuousRecorder", deep):
            result = self._run(check_audio.DRIFT_MIN_CAPTURE_S + 1,
                               method="fallback")
        self.assertIsNone(result["drift_ppm_reported"])
        self.assertIn("no device timestamps", result["detail"])

    def test_the_command_line_passes_seconds_to_the_capture(self):
        with mock.patch.object(check_audio, "duplex_check",
                               return_value=[check_audio._result(
                                   "duplex_capture", check_audio.INCONCLUSIVE,
                                   "x")]) as dc, \
                mock.patch("builtins.print"):
            code = check_audio.main(["--duplex", "--allow-microphone",
                                     "--seconds", "10"])
        self.assertEqual(dc.call_args.kwargs["seconds"], 10.0)
        self.assertEqual(code, 0)

    def test_an_inconclusive_check_makes_the_report_incomplete(self):
        self.assertEqual(check_audio.verdict({check_audio.PASS: 5,
                                              check_audio.INCONCLUSIVE: 1}),
                         check_audio.INCOMPLETE)
        self.assertEqual(check_audio.verdict({check_audio.PASS: 5}),
                         check_audio.PASS)
        self.assertEqual(check_audio.verdict({check_audio.INCONCLUSIVE: 1,
                                              check_audio.FAIL: 1}),
                         check_audio.FAIL)

    def test_a_mixed_timing_basis_is_described_as_mixed(self):
        """R09-F03(c): some blocks had device timestamps; the message must
        not say none did."""
        status, why = check_audio._capture_verdict({
            "frames_written": 100, "continuous": False,
            "continuity_supported_by_basis": False, "gap_basis": "mixed",
            "undetectable_gap_s": 0.08})
        self.assertEqual(status, check_audio.INCONCLUSIVE)
        self.assertIn("only some blocks", why)
        self.assertNotIn("gave no device timestamps", why)

    def test_the_microphone_is_not_opened_without_consent(self):
        backend = mock.Mock()
        result = check_audio.duplex_check(allow_microphone=False,
                                          backend=backend)[0]
        self.assertEqual(result["status"], check_audio.BLOCKED)
        backend.open_input.assert_not_called()


class DetectOnsetTest(unittest.TestCase):
    def test_the_first_crossing_is_found_exactly(self):
        x = np.zeros(10_000, np.int16)
        x[6_000:6_100] = 5_000
        idx, _ = check_audio.detect_onset(x, noise=(0, 4_000),
                                          search=(5_000, 10_000))
        self.assertEqual(idx, 6_000)

    def test_the_threshold_scales_with_the_noise(self):
        rng = np.random.default_rng(1)
        x = rng.normal(0, 400, 10_000)
        t = np.arange(1_000) / 48_000
        x[6_000:7_000] += 8_000 * np.cos(2 * np.pi * 2_000 * t)
        x = x.astype(np.int16)
        idx, threshold = check_audio.detect_onset(x, noise=(0, 4_000),
                                                  search=(5_000, 10_000))
        self.assertGreater(threshold, 2_000)
        self.assertEqual(idx, 6_000)

    def test_a_short_transient_before_the_click_is_skipped(self):
        x = np.zeros(10_000, np.int16)
        x[5_500:5_510] = 20_000                     # a tap: 0.2 ms
        x[6_000:7_000] = 5_000                      # the click
        idx, _ = check_audio.detect_onset(x, noise=(0, 4_000),
                                          search=(5_000, 10_000))
        self.assertEqual(idx, 6_000)

    def test_nothing_above_the_threshold_is_none(self):
        x = np.zeros(10_000, np.int16)
        idx, _ = check_audio.detect_onset(x, noise=(0, 4_000),
                                          search=(5_000, 10_000))
        self.assertIsNone(idx)


class AcousticOnsetTest(unittest.TestCase):
    """A simulated room: the microphone hears the output's DAC signal
    ``travel`` seconds later, plus a little noise."""

    def _run(self, *, travel=0.004, gain=0.5, trials=4, allow=True,
             skew=0.0):
        """``skew`` makes the microphone's timestamps early by that many
        seconds while the room still uses the true time (R08-F03)."""
        clock = ManualClock(200.0)
        backend = FakeBackend(clock, input_latency=0.010,
                              output_latency=0.020)
        rng = np.random.default_rng(7)
        state = {"true_epoch": None}

        def loopback(frames):
            mic = _streams(backend, "input")[0]
            out = _streams(backend, "output")
            noise = rng.normal(0, 20, frames)
            if not out or not out[0].emitted:
                return noise.astype(np.int16)
            spk = out[0]
            signal = spk.emitted_samples()[:, 0].astype(np.float64)
            # deliver() has already advanced the input device clock.
            first = state["true_epoch"] + mic._device_time - mic.block_s
            start = int(round((first - travel - spk._epoch) * RATE))
            block = np.zeros(frames)
            lo, hi = max(0, start), min(signal.size, start + frames)
            if hi > lo:
                block[lo - start:hi - start] = signal[lo:hi] * gain
            return (block + noise).astype(np.int16)

        def sleep(s):
            mic = _streams(backend, "input")
            if not mic:
                clock.advance(s)
                return
            if state["true_epoch"] is None:
                state["true_epoch"] = mic[0]._epoch
                mic[0]._epoch -= skew
            blocks = max(1, int(round(s / BLOCK_S)))
            backend.pump_all(blocks, sources={mic[0]: loopback})

        return check_audio.acoustic_onset_check(
            allow_microphone=allow, trials=trials, backend=backend,
            clock=clock, sleep=sleep)

    def _check(self, results, name):
        for r in results:
            if r["check"] == name:
                return r
        self.fail(f"no {name} in {[r['check'] for r in results]}")

    def test_the_measured_onset_is_the_estimate_plus_the_acoustic_path(self):
        travel = 0.004
        results = self._run(travel=travel)
        self.assertEqual(self._check(results, "acoustic_onset_detection")
                         ["status"], check_audio.PASS)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["status"], check_audio.PASS)
        self.assertEqual(len(dist["residual_vs_estimate_ms"]), 4)
        for r in dist["residual_vs_estimate_ms"]:
            # The fake device's reported latency is its true latency, so the
            # only difference left is the simulated distance.
            self.assertAlmostEqual(r, travel * 1000, delta=0.1)
        self.assertEqual(dist["method"], "measured_microphone_loopback")
        self.assertEqual(self._check(
            results, "meets_candidate_onset_target_acoustic")["status"],
            check_audio.PASS)

    def test_a_longer_acoustic_path_is_measured_not_assumed(self):
        dist = self._check(self._run(travel=0.150, trials=2),
                           "acoustic_onset_distribution")
        for r in dist["residual_vs_estimate_ms"]:
            self.assertAlmostEqual(r, 150.0, delta=0.1)

    def test_a_detection_far_from_the_rest_is_a_suspect_not_a_figure(self):
        """A transient that passes the sustain test still cannot move the
        distribution: it is counted as a suspect and left out."""
        real = check_audio.detect_onset
        calls = [0]

        def early_once(samples, **kw):
            idx, thr = real(samples, **kw)
            calls[0] += 1
            if calls[0] == 2 and idx is not None:
                idx -= int(0.05 * RATE)             # 50 ms too early
            return idx, thr

        with mock.patch.object(check_audio, "detect_onset", early_once):
            results = self._run(trials=5)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["suspect_detections"], 1)
        self.assertEqual(len(dist["residual_vs_estimate_ms"]), 4)
        self.assertEqual(dist["status"], check_audio.INCONCLUSIVE)
        self.assertIn("suspect", dist["detail"])

    def test_a_microphone_that_hears_nothing_fails_detection(self):
        results = self._run(gain=0.0, trials=2)
        self.assertEqual(self._check(results, "acoustic_onset_detection")
                         ["status"], check_audio.FAIL)
        self.assertNotIn("acoustic_onset_distribution",
                         [r["check"] for r in results])
        # R11-F08: with no early commit there is nothing to judge, so no
        # target result, and in particular no "early trigger: 0" FAIL.
        self.assertNotIn("meets_candidate_onset_target_acoustic",
                         [r["check"] for r in results])

    def _with_probe(self, override, **kw):
        """Run with ``run_commit_probe`` replaced for some trials."""
        real = check_audio.run_commit_probe

        def probe(player, clip, trial_id, **pk):
            result = real(player, clip, trial_id, **pk)
            return override(int(trial_id.split("-")[1]), result)

        with mock.patch.object(check_audio, "run_commit_probe", probe):
            return self._run(**kw)

    def test_a_run_cut_short_by_a_stuck_probe_fails(self):
        """R08-F01: a stuck probe on trial 3 of 10 ended the run with three
        PASS checks over n=3."""
        def stuck(i, r):
            return (ProbeResult(r.trial_id, PROBE_STUCK, r.candidate,
                                r.deadline, "stuck") if i == 2 else r)

        results = self._with_probe(stuck, trials=10)
        det = self._check(results, "acoustic_onset_detection")
        self.assertEqual(det["status"], check_audio.FAIL)
        self.assertIn("10 requested", det["detail"])
        self.assertIn("stuck", det["detail"])
        for r in results:
            self.assertNotEqual(r["status"], check_audio.PASS, r["check"])

    def test_timed_out_probes_fail_detection(self):
        def timeout(i, r):
            if i not in (1, 3):
                return r
            fresh = PromptCandidate(trial_id=r.trial_id, threshold_s=0.5,
                                    deadline=r.deadline,
                                    scheduled_at=r.deadline - 0.08)
            return ProbeResult(r.trial_id, PROBE_TIMED_OUT, fresh,
                               r.deadline, "timed out")

        results = self._with_probe(timeout, trials=6)
        det = self._check(results, "acoustic_onset_detection")
        self.assertEqual(det["status"], check_audio.FAIL)
        self.assertIn("2 never committed", det["detail"])
        for r in results:
            self.assertNotEqual(r["status"], check_audio.PASS, r["check"])

    def test_a_late_onset_stays_in_the_distribution(self):
        """R08-F02: a click 60 ms late is a real observation, not a suspect;
        it must reach the maximum and the p95."""
        real = check_audio.detect_onset
        calls = [0]

        def late_once(samples, **kw):
            idx, thr = real(samples, **kw)
            calls[0] += 1
            if calls[0] == 2 and idx is not None:
                idx += int(0.06 * RATE)
            return idx, thr

        with mock.patch.object(check_audio, "detect_onset", late_once):
            results = self._run(trials=6)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["suspect_detections"], 0)
        self.assertEqual(len(dist["measured_onset_ms"]), 6)
        others = sorted(dist["measured_onset_ms"])[:-1]
        self.assertGreater(max(dist["measured_onset_ms"]), max(others) + 50)

    def test_onsets_from_early_input_timestamps_are_not_a_pass(self):
        """R08-F03: input timestamps 40 ms or 48 ms early put the onset
        before its own commit; that is not a measured onset, whatever its
        spread."""
        for skew in (0.040, 0.048):
            results = self._run(travel=0.004, trials=3, skew=skew)
            dist = self._check(results, "acoustic_onset_distribution")
            self.assertEqual(dist["status"], check_audio.INCONCLUSIVE, skew)
            self.assertIn("before_clip_body", dist["detail"])
            target = self._check(results,
                                 "meets_candidate_onset_target_acoustic")
            self.assertNotEqual(target["status"], check_audio.PASS, skew)

    def test_a_non_continuous_capture_does_not_judge_the_target(self):
        """R08-F06 and F02: a capture the recorder cannot confirm continuous
        makes the distribution and the target verdict inconclusive, however
        clean the detections. The capture verdict itself is tested in
        CaptureCheckTest; this pins the gate."""
        clean = self._run(trials=4)
        self.assertEqual(self._check(clean, "acoustic_onset_distribution")
                         ["status"], check_audio.PASS)
        with mock.patch.object(check_audio, "_capture_verdict",
                               return_value=(check_audio.FAIL,
                                             "not continuous: 1 gap(s)")):
            results = self._run(trials=4)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["suspect_detections"], 0)
        self.assertEqual(dist["status"], check_audio.INCONCLUSIVE)
        self.assertIn("not continuous", dist["detail"])
        self.assertEqual(self._check(
            results, "meets_candidate_onset_target_acoustic")["status"],
            check_audio.INCONCLUSIVE)

    def test_the_detection_windows_are_placed_around_the_deadline(self):
        """R08-F06: the noise window lies wholly before the search, and the
        search opens 50 ms before the deadline."""
        seen = []
        real = check_audio.detect_onset

        def spy(samples, **kw):
            idx, thr = real(samples, **kw)
            seen.append((kw["noise"], kw["search"], idx))
            return idx, thr

        with mock.patch.object(check_audio, "detect_onset", spy):
            results = self._run(trials=2)
        rows = self._check(results, "acoustic_onset_detection")["trials"]
        self.assertEqual(len(seen), 2)
        for (noise, search, idx), row in zip(seen, rows):
            onset_t = row["measured_onset"]
            d = row["deadline"]

            def t_of(i):
                return onset_t - (idx - i) / RATE

            self.assertAlmostEqual(t_of(search[0]) - d, -0.050, delta=0.001)
            self.assertAlmostEqual(t_of(noise[0]) - d, -0.120, delta=0.001)
            self.assertAlmostEqual(t_of(noise[1]) - d, -0.055, delta=0.001)
            self.assertLess(noise[1], search[0])

    def test_onsets_inside_the_click_lead_are_not_a_pass(self):
        """R09-F01: timestamps 30 ms early on the fake's 34 ms path put the
        click body 4 ms after its commit - inside the click's own 10 ms
        lead, so still impossible."""
        results = self._run(travel=0.004, trials=3, skew=0.030)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["status"], check_audio.INCONCLUSIVE)
        self.assertIn("before_clip_body", dist["detail"])
        self.assertNotEqual(self._check(
            results, "meets_candidate_onset_target_acoustic")["status"],
            check_audio.PASS)

    def test_an_early_commit_fails_the_target(self):
        """R09-F02: a prompt committed 60 ms before its deadline sounds
        before it; goal.md section 7's target forbids that."""
        def early(i, r):
            if i != 1:
                return r
            return ProbeResult(r.trial_id, r.outcome, r.candidate,
                               r.deadline + 0.060, r.detail)

        results = self._with_probe(early, trials=6)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["early_commits"], 1)
        self.assertEqual(dist["early_onsets"], 1)
        self.assertIn("min -", dist["detail"])
        target = self._check(results, "meets_candidate_onset_target_acoustic")
        self.assertEqual(target["status"], check_audio.FAIL)
        self.assertIn("early trigger", target["detail"])

    def test_a_slightly_early_commit_fails_the_target_though_heard_late(self):
        """R09-F02: a commit ~5 ms early (the fake commits ~10 ms after the
        deadline; the deadline is reported 15 ms later) is still heard after it,
        so only the commit count can catch it."""
        def early(i, r):
            if i != 1:
                return r
            return ProbeResult(r.trial_id, r.outcome, r.candidate,
                               r.deadline + 0.015, r.detail)

        results = self._with_probe(early, trials=4)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["early_commits"], 1)
        self.assertEqual(dist["early_onsets"], 0)
        target = self._check(results, "meets_candidate_onset_target_acoustic")
        self.assertEqual(target["status"], check_audio.FAIL)
        self.assertIn("early trigger", target["detail"])

    @staticmethod
    def _early_second(i, r):
        """Trial 1's deadline is reported 15 ms late, so its commit, ~10 ms
        after the true deadline, is ~5 ms early."""
        if i != 1:
            return r
        return ProbeResult(r.trial_id, r.outcome, r.candidate,
                           r.deadline + 0.015, r.detail)

    def test_an_early_commit_fails_the_target_when_nothing_is_heard(self):
        """R10-F01: no detection at all must not hide an early commit, which
        needs no microphone to establish."""
        results = self._with_probe(self._early_second, trials=3, gain=0.0)
        self.assertNotIn("acoustic_onset_distribution",
                         [r["check"] for r in results])
        target = self._check(results, "meets_candidate_onset_target_acoustic")
        self.assertEqual(target["status"], check_audio.FAIL)
        self.assertEqual(target["early_commits"], 1)
        self.assertIn("early trigger", target["detail"])

    def test_an_early_commit_fails_the_target_when_no_detection_is_kept(self):
        """R10-F01: every detection a suspect must not hide an early commit
        either."""
        with mock.patch.object(check_audio, "detect_onset",
                               lambda samples, **kw: (kw["search"][0], 300.0)):
            results = self._with_probe(self._early_second, trials=3)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["status"], check_audio.INCONCLUSIVE)
        self.assertIn("no plausible detection", dist["detail"])
        target = self._check(results, "meets_candidate_onset_target_acoustic")
        self.assertEqual(target["status"], check_audio.FAIL)
        self.assertIn("early trigger", target["detail"])

    def test_no_kept_detection_without_early_commits_is_inconclusive(self):
        with mock.patch.object(check_audio, "detect_onset",
                               lambda samples, **kw: (kw["search"][0], 300.0)):
            results = self._run(trials=3)
        target = self._check(results, "meets_candidate_onset_target_acoustic")
        self.assertEqual(target["status"], check_audio.INCONCLUSIVE)
        self.assertEqual(target["early_commits"], 0)

    def test_a_probe_stuck_on_the_last_trial_fails(self):
        """R09-F03(a): stuck on trial 4 of 4 leaves no shortfall in the
        count, so only the stuck condition catches it."""
        def stuck(i, r):
            return (ProbeResult(r.trial_id, PROBE_STUCK, r.candidate,
                                r.deadline, "stuck") if i == 3 else r)

        results = self._with_probe(stuck, trials=4)
        det = self._check(results, "acoustic_onset_detection")
        self.assertEqual(det["status"], check_audio.FAIL)
        self.assertIn("1 stuck", det["detail"])
        for r in results:
            self.assertNotEqual(r["status"], check_audio.PASS, r["check"])

    def test_an_early_transient_on_a_long_path_is_an_early_outlier(self):
        """R09-F03(b): 20 ms early on a 100 ms path is after the commit and
        the lead, so only the one-sided outlier rule can catch it."""
        real = check_audio.detect_onset
        calls = [0]

        def early_once(samples, **kw):
            idx, thr = real(samples, **kw)
            calls[0] += 1
            if calls[0] == 2 and idx is not None:
                idx -= int(0.02 * RATE)
            return idx, thr

        with mock.patch.object(check_audio, "detect_onset", early_once):
            results = self._run(travel=0.100, trials=5)
        dist = self._check(results, "acoustic_onset_distribution")
        self.assertEqual(dist["suspect_detections"], 1)
        self.assertIn("early_outlier", dist["detail"])
        self.assertEqual(dist["status"], check_audio.INCONCLUSIVE)

    def test_the_detail_states_the_lead_and_the_components(self):
        """R09-F03(c): the corrected record relies on these being printed."""
        dist = self._check(self._run(trials=2), "acoustic_onset_distribution")
        self.assertEqual(dist["clip_lead_ms"], 10.0)
        for text in ("10 ms of leading silence", "net of it",
                     "commit delay", "commit to sound"):
            self.assertIn(text, dist["detail"])

    def test_it_needs_consent_to_open_the_microphone(self):
        results = self._run(allow=False)
        self.assertEqual(results[0]["status"], check_audio.BLOCKED)


if __name__ == "__main__":
    unittest.main()
