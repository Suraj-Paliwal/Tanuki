"""Allocation table checks (allocation.py, goal.md 8) and sessions made from it."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import allocation  # noqa: E402
import allocation_report  # noqa: E402


class AllocationTest(unittest.TestCase):
    def setUp(self):
        self.t = allocation_report.candidate()

    def test_the_candidate_keeps_every_section_8_rule_and_says_it_is_a_candidate(self):
        r = allocation.check(self.t)
        self.assertEqual(r["errors"], [])
        self.assertEqual(sorted(r["orders"].values()), [2] * 6, "two participants per order of first appearance")
        self.assertEqual(self.t["status"], "candidate")
        self.assertEqual(allocation.plan_kind(self.t), "allocation-candidate", "never a study session")
        self.assertTrue(any("residual imbalance" in w for w in r["warnings"]), "imbalance reported, not hidden")

    def test_each_broken_rule_is_an_error(self):
        cases = {
            "repeated": lambda t: t["participants"]["P01"].__setitem__(1, {**t["participants"]["P01"][0]}),
            "eight": lambda t: t["participants"]["P02"].pop(),
            "threshold": lambda t: t["participants"]["P03"][1].__setitem__("threshold_s", 1.5),
            "unknown story": lambda t: t["participants"]["P04"][0].__setitem__("story_id", "S10"),
            "frozen without date": lambda t: t.__setitem__("status", "frozen"),
        }
        for name, change in cases.items():
            t = copy.deepcopy(self.t)
            change(t)
            self.assertTrue(allocation.check(t)["errors"], name)

    def test_a_session_plan_starts_with_the_unscored_practice(self):
        plan = allocation.session_plan(self.t, "P03")
        self.assertEqual(plan[0], {"trial_id": "practice", "story_id": "P00", "type": "reference", "practice": True})
        self.assertEqual([p["trial_id"] for p in plan[1:]], [f"p{i}" for i in range(1, 10)])
        with self.assertRaises(allocation.AllocationError):
            allocation.session_plan(self.t, "P99")


class AllocationSessionTest(unittest.TestCase):
    import test_experiment_server as _tes
    setUp, tearDown = _tes.ServerTest.setUp, _tes.ServerTest.tearDown
    req = _tes.ServerTest.req

    def write(self, table):
        p = self.tmp / "allocation.json"
        p.write_text(json.dumps(table), encoding="utf-8")
        self.httpd.RequestHandlerClass.cfg["allocation_path"] = p

    def make(self, sid, pid="P02"):
        return self.req("POST", "/api/op/session", {"session_id": sid, "use_allocation": True,
                                                     "setup": {"participant_id": pid}}, op="OP")

    def test_a_candidate_table_makes_a_candidate_session_with_the_participants_row(self):
        self.write(allocation_report.candidate())
        st, out = self.make("C1")
        self.assertEqual(st, 200, out)
        rec = json.loads((self.tmp / "data" / "C1" / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["plan_kind"], "allocation-candidate")
        self.assertEqual(rec["participant_id"], "P02")
        self.assertEqual(len(rec["plan"]), 10)
        self.assertTrue(rec["plan"][0]["practice"])
        self.assertEqual(rec["allocation"]["status"], "candidate")
        self.assertEqual(self.make("C2", "P99")[0], 404)
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "C3", "use_allocation": True}, op="OP")[0], 400)

    def test_a_frozen_table_needs_study_clips_and_the_consent_confirmation(self):
        t = allocation_report.candidate()
        t.update(status="frozen", frozen_at="2027-01-10")
        self.write(t)
        st, out = self.make("F1")
        self.assertEqual(st, 409, "development tones never make a study session")
        self.assertIn("study clips", out["error"])
        bad = copy.deepcopy(t)
        bad["participants"]["P01"].pop()
        self.write(bad)
        self.assertEqual(self.make("F2")[0], 409, "a table breaking goal.md 8 makes no session")


if __name__ == "__main__":
    unittest.main()
