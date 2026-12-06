"""analyse_reference.py: offline cuts follow the live controller's rules (trial.js,
pause.js; decisions.md D4) on synthetic detector events."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import analyse_reference as ar  # noqa: E402

ZERO = 100.0
CONFIRM = 0.2          # detector confirmation lag used below


def on(t, lag=CONFIRM):
    return {"kind": ar.ONSET, "event_time": t, "confirmed_time": t + lag}


def off(t, lag=CONFIRM, strong=None):
    e = {"kind": ar.OFFSET, "event_time": t, "confirmed_time": t + lag}
    if strong is not None:
        e["strong_event_time"] = strong
    return e


def trial(*events, origin="run_end", budget=0.05):
    return {"recall_zero": ZERO, "detector_events": list(events),
            "timer": {"origin": origin, "lateness_budget_s": budget}}


class CutTest(unittest.TestCase):
    def test_each_threshold_cuts_at_the_first_pause_long_enough(self):
        # Speech 101-103, pause 0.8 s, speech 103.8-106, pause 1.5 s, speech 107.5-110, silence.
        t = trial(on(101), off(103), on(103.8), off(106), on(107.5), off(110))
        got = {c["threshold_s"]: (c["cut"], c["reason"]) for c in ar.cuts(t, end=200.0)}
        self.assertEqual(got[0.5], (103.5, "pause"), "0.8 s pause > 0.5 s")
        self.assertEqual(got[1.0], (107.0, "pause"), "the 0.8 s pause is too short; the 1.5 s one qualifies")
        self.assertEqual(got[2.0], (112.0, "pause"), "only the final silence is long enough")

    def test_speech_before_recall_zero_does_not_arm_but_speech_in_progress_does(self):
        early = trial(on(95), off(96), off(150))       # a stray offset with no onset after zero
        self.assertEqual(ar.cut(early, 0.5, 200.0)["reason"], "no speech after recall start")
        ongoing = trial(on(99), off(101))               # onset confirmed 99.2, before zero: speaking at zero
        self.assertEqual(ar.cut(ongoing, 0.5, 200.0)["cut"], 101.5)

    def test_resumed_speech_cancels_and_the_next_offset_rearms(self):
        # Pause after 102 lasts 0.6 s but the next onset is only *received* at 102.8 (+0.2): before 103.0.
        t = trial(on(101), off(102), on(102.6), off(104))
        self.assertEqual(ar.cut(t, 1.0, 200.0)["cut"], 105.0)
        # Received after the deadline: the deadline stands even though speech began earlier.
        late = trial(on(101), off(102), on(102.9, lag=0.2), off(104))
        self.assertEqual(ar.cut(late, 1.0, 200.0)["cut"], 103.0)

    def test_a_deadline_already_past_when_known_is_not_eligible(self):
        # Offset at 102 confirmed only at 102.7: for 0.5 s the deadline (102.5) was 0.2 s past.
        t = trial(on(101), off(102, lag=0.7), on(102.7), off(105, lag=0.2))
        self.assertEqual(ar.cut(t, 0.5, 200.0)["cut"], 105.5)
        # 1.0 s: the deadline 103.0 was known in time (102.7) but speech was received again at 102.9.
        self.assertEqual(ar.cut(t, 1.0, 200.0)["cut"], 106.0)

    def test_only_a_cut_before_the_recall_ends_counts(self):
        t = trial(on(101), off(103))
        self.assertEqual(ar.cut(t, 2.0, end=104.0), {"threshold_s": 2.0, "cut": None, "reason": "recall ended before the pause qualified"})
        self.assertEqual(ar.cut(t, 0.5, end=104.0)["cut"], 103.5)
        self.assertEqual(ar.cut(trial(on(101)), 0.5, 200.0)["reason"], "no qualifying pause")
        self.assertEqual(ar.cut({"detector_events": []}, 0.5, 200.0)["reason"], "no recall start")

    def test_the_profile_origin_is_respected(self):
        t = trial(on(101), off(103, strong=102.8), origin="last_strong")
        self.assertEqual(ar.cut(t, 0.5, 200.0)["cut"], 103.3)
        self.assertEqual(ar.cut(trial(on(101), off(103, strong=102.8)), 0.5, 200.0)["cut"], 103.5)


class ReceiveTimeTest(unittest.TestCase):
    """R47-F02: events count from the controller's receive time in the ledger."""

    @staticmethod
    def ledger(*pairs):
        return [{"kind": "observed", "t": t, "event": {"type": "speech", **e}} for e, t in pairs]

    def test_an_onset_confirmed_before_but_received_after_the_deadline_does_not_cancel(self):
        o1, f1, o2 = dict(on(101), frame_index=1), dict(off(102), frame_index=2), dict(on(102.799, lag=0.2), frame_index=3)
        # o2 confirmed 102.999, 1 ms before the 1.0 s deadline (103.0), but received at 103.003.
        t = trial(o1, f1, o2)
        self.assertNotEqual(ar.cut(t, 1.0, 200.0)["cut"], 103.0, "without the ledger it cancels")
        t["ledger"] = self.ledger((o1, 101.2), (f1, 102.2), (o2, 103.003))
        self.assertEqual(ar.cut(t, 1.0, 200.0)["cut"], 103.0)

    def test_receive_lag_can_make_a_last_strong_deadline_too_late(self):
        o1, f1 = dict(on(101), frame_index=1), dict(off(103, lag=0.16, strong=102.7), frame_index=2)
        t = trial(o1, f1, origin="last_strong")
        self.assertEqual(ar.cut(t, 0.5, 200.0)["cut"], 103.2, "known at 103.16: 0.04 s late, within budget")
        t["ledger"] = self.ledger((o1, 101.2), (f1, 103.26))
        self.assertEqual(ar.cut(t, 0.5, 200.0)["reason"], "no qualifying pause", "received 103.26: 0.06 s late")


class ControllerParityTest(unittest.TestCase):
    def test_every_cut_is_where_the_trial_controller_committed(self):
        # tests/fixtures/reference_parity.json: the live controller (trial.js) run as a dialogue
        # trial on synthetic streams at each threshold (tools/make_reference_parity.mjs).
        import json
        cases = json.loads((ROOT / "tests" / "fixtures" / "reference_parity.json").read_text(encoding="utf-8"))["cases"]
        self.assertGreaterEqual(len(cases), 150)
        for c in cases:
            t = {"recall_zero": c["recall_zero"], "detector_events": c["events"],
                 "timer": {"origin": c["origin"], "lateness_budget_s": c["lateness_budget_s"]}}
            got = ar.cut(t, c["threshold_s"], c["end"])["cut"]
            want = c["committed_deadline"]
            with self.subTest(seed=c["seed"], threshold=c["threshold_s"]):
                if want is None:
                    self.assertIsNone(got)
                else:
                    self.assertAlmostEqual(got, want, places=6)


class UnitsBeforeCutsTest(unittest.TestCase):
    def test_units_are_counted_before_each_cut_and_no_cut_keeps_them_all(self):
        detail = [{"unit": 1, "counted": True, "first": 102.0}, {"unit": 2, "counted": True, "first": 104.0},
                  {"unit": 3, "counted": False, "first": None}, {"unit": 4, "counted": True, "first": 108.0}]
        cuts = [{"threshold_s": 0.5, "cut": 103.5, "reason": "pause"}, {"threshold_s": 1.0, "cut": 108.0, "reason": "pause"},
                {"threshold_s": 2.0, "cut": None, "reason": "no qualifying pause"}]
        got = ar.units_before_cuts(detail, cuts, 3)
        self.assertEqual([g["credited_units_first_said_before_cut"] for g in got], [1, 2, 3], "a unit said exactly at the cut is after it")
        self.assertEqual([g["no_cut"] for g in got], [False, False, True])
        self.assertTrue(all(g["credited_units_first_said_before_cut"] is None for g in ar.units_before_cuts(detail, cuts, None)), "unscored: no count")


if __name__ == "__main__":
    unittest.main()
