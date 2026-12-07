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

    def test_a_frozen_table_records_reference_roles_and_accepts_its_imbalance(self):
        t = copy.deepcopy(self.t)
        t.update(status="frozen", frozen_at="2027-01-10")
        errs = " ".join(allocation.check(t)["errors"])
        self.assertIn("reference_roles", errs)
        self.assertIn("accepted_imbalance", errs)
        t.update(reference_roles="rotating", accepted_imbalance={"by": "research director", "at": "2027-01-09"})
        self.assertEqual(allocation.check(t)["errors"], [])
        t["reference_roles"] = "fixed"
        self.assertTrue(allocation.check(t)["errors"], "must match the table")
        t2 = copy.deepcopy(self.t)
        t2["participants"]["P01"][3] = "S04"
        self.assertTrue(allocation.check(t2)["errors"], "a malformed entry is an error, not a crash")
        t2 = copy.deepcopy(self.t)
        t2["practice"] = "S01"
        self.assertTrue(allocation.check(t2)["errors"])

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

    def frozen(self):
        t = allocation_report.candidate()
        t.update(status="frozen", frozen_at="2027-01-10", reference_roles="rotating",
                 accepted_imbalance={"by": "research director", "at": "2027-01-09", "note": "9 stories, 12 people"})
        return t

    def study_clips(self, kind="study"):
        # The served manifest's kind, without re-reading the development files from disk.
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["stimuli_dir"] = None
        cfg["stimuli"] = {**cfg["stimuli"], "kind": kind}

    def test_a_frozen_table_needs_approved_clips_consent_japanese_and_one_session_per_row(self):
        self.write(self.frozen())
        st, out = self.make("F1")
        self.assertEqual(st, 409, "development tones never make a study session")
        self.assertIn("study clips", out["error"])
        self.study_clips("study-draft")
        self.assertEqual(self.make("F1")[0], 409, "draft clips are not approved (R57-F07)")
        self.study_clips()
        self.assertEqual(self.make("F1")[0], 400, "a study session needs the consent confirmation")
        consent = {"confirmed": True, "version": "v1", "audio": True}
        body = lambda sid, **kw: {"session_id": sid, "use_allocation": True,                    # noqa: E731
                                  "setup": {"participant_id": "P02", "consent": consent, **kw}}
        self.assertEqual(self.req("POST", "/api/op/session", body("F2", language="en"), op="OP")[0], 409, "English not approved")
        st, out = self.req("POST", "/api/op/session", body("F3"), op="OP")
        self.assertEqual(st, 200, out)
        rec = json.loads((self.tmp / "data" / "F3" / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["plan_kind"], "allocation")
        self.assertEqual(self.req("POST", "/api/op/session", body("F4"), op="OP")[0], 409, "one study session per row")
        bad = copy.deepcopy(self.frozen())
        bad["participants"]["P01"].pop()
        self.write(bad)
        self.assertEqual(self.make("F2")[0], 409, "a table breaking goal.md 8 makes no session")


if __name__ == "__main__":
    unittest.main()
