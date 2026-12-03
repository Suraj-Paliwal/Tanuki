"""The JS pause rules are checked against this fixture (tests/test_trial.mjs);
this test keeps the fixture equal to what timing.py produces now, so a change
to the Python reference cannot leave the iPad port silently behind."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import make_pause_parity as mpp  # noqa: E402


class PauseParityFixtureTest(unittest.TestCase):
    def test_fixture_matches_the_python_reference(self):
        self.assertTrue(mpp.FIXTURE.exists(), "run tools/make_pause_parity.py")
        self.assertEqual(mpp.FIXTURE.read_text(encoding="utf-8"), mpp.render())

    def test_the_fixture_exercises_every_rule(self):
        cases = {c["name"]: c for c in mpp.build()["cases"]}
        events = [e for c in cases.values() for e in c["events"]]
        self.assertTrue(any(e["kind"] == "speech_onset" for e in events))
        self.assertTrue(any(e["band_frames"] > 0 for e in events), "no band frames")
        self.assertTrue(cases["too_late"]["too_late"])
        self.assertFalse(cases["default"]["too_late"])
        self.assertGreater(sum(len(c["events"]) for c in cases.values()), 40)


if __name__ == "__main__":
    unittest.main()
