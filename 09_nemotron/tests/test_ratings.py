"""ratings.py, the break and stop-reason actions, and the ratings in the export (goal.md 3, 9;
ui/ux.md 5, 7)."""
from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import ratings  # noqa: E402
from session_store import SessionStore, StoreError  # noqa: E402


def attempt(store: SessionStore, tid="d1", aid="a001", *, prompt=True, sid="P1-S1"):
    sdir = store.root / sid
    sdir.mkdir(parents=True, exist_ok=True)
    if not (sdir / "session.json").exists():
        (sdir / "session.json").write_text(json.dumps({"session_id": sid, "plan_kind": "allocation", "plan": []}),
                                           encoding="utf-8")
    d = store.attempt_dir(sid, tid, aid)
    d.mkdir(parents=True)
    plays = [{"clip": "story"}, {"clip": "instruction"}] + ([{"clip": "encouragement", "audible_start_estimate": 0.2, "audible_end_estimate": 0.9}] if prompt else [])
    (d / "trial.json").write_text(json.dumps({"trial": {"trial_id": tid, "attempt_id": aid, "plays": plays,
                                                        "terminal": {"reason": "COMPLETION_CANDIDATE", "t": 1}}}),
                                  encoding="utf-8")
    return d


class RatingRulesTest(unittest.TestCase):
    def test_values_follow_whether_an_encouragement_played(self):
        self.assertEqual(ratings.check_values({"burden": 3, "interruption": 4}, True), {"burden": 3, "interruption": 4})
        self.assertEqual(ratings.check_values({"burden": "skipped", "interruption": "skipped"}, True)["burden"], "skipped")
        self.assertEqual(ratings.check_values({"burden": 2, "interruption": "n/a"}, False)["interruption"], "n/a")
        bad = [({"burden": 3, "interruption": "n/a"}, True),      # the prompt played: n/a is wrong
               ({"burden": 3, "interruption": 2}, False),         # no prompt: a number is wrong
               ({"burden": "n/a", "interruption": "n/a"}, False), # burden always applies
               ({"burden": 0, "interruption": "n/a"}, False), ({"burden": 6, "interruption": "n/a"}, False),
               ({"burden": True, "interruption": "n/a"}, False), ({"burden": 2.5, "interruption": "n/a"}, False),
               ({"burden": 3}, True), ({"burden": 3, "interruption": 3, "extra": 1}, True), ([3, 3], True)]
        for values, played in bad:
            with self.subTest(values=values), self.assertRaises(StoreError):
                ratings.check_values(values, played)

    def test_an_encouragement_stopped_before_its_sound_was_not_heard_r61_f03(self):
        # Question-based story: End answer 4 ms after commitment, before the audible start.
        unheard = {"clip": "encouragement", "question": 2, "audible_start_estimate": 55.02, "stopped_at": 55.016}
        heard = {"clip": "encouragement", "question": 3, "audible_start_estimate": 80.0, "stopped_at": 81.0}
        self.assertFalse(ratings.encouragement_played({"plays": [unheard], "terminal": {"t": 100.0}}))
        self.assertTrue(ratings.encouragement_played({"plays": [unheard, heard], "terminal": {"t": 100.0}}))

    def test_whether_the_encouragement_played_is_read_carefully(self):
        play = {"clip": "encouragement", "audible_start_estimate": 130.0}
        self.assertTrue(ratings.encouragement_played({"plays": [play], "terminal": {"t": 150.0}}))
        self.assertFalse(ratings.encouragement_played({"plays": [play], "terminal": {"t": 129.99}}),
                         "stopped before it became audible")
        self.assertFalse(ratings.encouragement_played({"plays": [{"clip": "story"}], "terminal": {"t": 1}}))
        self.assertIsNone(ratings.encouragement_played({"recovered_after_reload": True}), "a recovered record cannot tell")
        # Unknown: numbers, skipped and n/a are all accepted for the interruption question.
        for v in (3, "skipped", "n/a"):
            self.assertEqual(ratings.check_values({"burden": 2, "interruption": v}, None)["interruption"], v)

    def test_the_questions_are_the_marked_draft_wording(self):
        q = ratings.questions()
        self.assertEqual((q["status"], q["version"]), ("draft", "draft-2026-12-05"), "not approved: still marked")
        self.assertEqual([x["id"] for x in q["questions"]], ["burden", "interruption"])
        for x in q["questions"]:
            self.assertEqual(len(x["anchors_ja"]), 5, "every point labelled (STORY_COMPLETION draft)")
            self.assertTrue(all(x["anchors_ja"]))


class RatingStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = SessionStore(self.tmp / "data")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_rating_is_saved_versioned_and_never_replaced_unseen(self):
        d = attempt(self.store)
        first = ratings.save(self.store, "P1-S1", "d1", "a001", {"burden": 2, "interruption": 3}, "fine")
        doc = json.loads((d / "rating.json").read_text(encoding="utf-8"))
        self.assertEqual((doc["values"], doc["questions_status"]), ({"burden": 2, "interruption": 3}, "draft"))
        with self.assertRaises(StoreError) as e:                 # a second page that did not open it
            ratings.save(self.store, "P1-S1", "d1", "a001", {"burden": 5, "interruption": 5})
        self.assertEqual(e.exception.status, 409)
        ratings.save(self.store, "P1-S1", "d1", "a001", {"burden": 4, "interruption": "skipped"}, replaces=first["version"])
        self.assertEqual(len(list((d / "rating-history").glob("*.json"))), 1)
        self.assertEqual(json.loads((d / "rating.json").read_text(encoding="utf-8"))["values"]["burden"], 4)
        self.assertTrue(any(e.get("kind") == "rating_recorded" for e in self.store.events("P1-S1")))

    def test_the_list_shows_each_attempt_and_whether_the_interruption_question_applies(self):
        attempt(self.store, "d1", "a001", prompt=True)
        attempt(self.store, "r1", "a002", prompt=False)
        r = ratings.attempts(self.store, "P1-S1")
        rows = {x["trial_id"]: x for x in r["attempts"]}
        self.assertEqual((rows["d1"]["encouragement_played"], rows["r1"]["encouragement_played"]), (True, False))
        self.assertIsNone(rows["d1"]["rating"])
        self.assertEqual(r["status"], "draft")
        with self.assertRaises(StoreError):
            ratings.attempts(self.store, "P9-S9")
        with self.assertRaises(StoreError):
            ratings.save(self.store, "P1-S1", "d9", "a009", {"burden": 1, "interruption": "n/a"})
        with self.assertRaises(StoreError):
            ratings.save(self.store, "P1-S1", "d1", "a001", {"burden": 1, "interruption": 1}, "x" * 2001)

    def test_ratings_reach_the_export_as_recorded(self):
        import export_results
        d1 = attempt(self.store, "d1", "a001", prompt=True)
        d2 = attempt(self.store, "r1", "a002", prompt=False)
        attempt(self.store, "d2", "a003", prompt=True)
        ratings.save(self.store, "P1-S1", "d1", "a001", {"burden": 2, "interruption": "skipped"})
        ratings.save(self.store, "P1-S1", "r1", "a002", {"burden": 5, "interruption": "n/a"})
        out = export_results.export(self.store.root, self.tmp / "out")
        with open(out / "attempts.csv", encoding="utf-8", newline="") as f:
            rows = {r["trial_id"]: r for r in csv.DictReader(f)}
        self.assertEqual((rows["d1"]["rating_burden"], rows["d1"]["rating_interruption"]), ("2", "skipped"))
        self.assertEqual((rows["r1"]["rating_burden"], rows["r1"]["rating_interruption"]), ("5", "n/a"))
        self.assertEqual((rows["d2"]["rating_burden"], rows["d2"]["rating_interruption"]), ("", ""), "not recorded: blank")
        self.assertEqual(rows["d1"]["rating_questions"], "draft-2026-12-05 (draft)")


class BreakAndStopTest(unittest.TestCase):
    def setUp(self):
        import test_experiment_server as tes
        self.t = tes.ServerTest("test_unknown_host_and_foreign_origin_are_refused")
        self.t.setUp()
        self.cap = self.t.session("S1")
        self.t.claim(self.cap)

    def tearDown(self):
        self.t.tearDown()

    def act(self, kind, **kw):
        return self.t.req("POST", "/api/op/action", {"session_id": "S1", "kind": kind, **kw}, op="OP")

    def state(self):
        return self.t.req("GET", "/api/op/state?session_id=S1", op="OP")[1]

    def test_a_break_is_between_trials_and_blocks_a_start(self):
        self.assertEqual(self.act("break_end")[0], 409, "not on a break")
        st, a = self.act("break_start")
        self.assertEqual((st, a["kind"]), (200, "break_start"))
        self.assertTrue(self.state()["on_break"])
        st, out = self.act("break_end")
        self.assertEqual(st, 409, "R54-F01: not before the iPad confirms")
        self.assertIn("not yet confirmed", out["error"])
        self.ev({"kind": "break_shown", "action_id": a["id"], "capture_closed": True})
        self.assertEqual(self.act("break_start")[0], 409, "already on a break")
        st, out = self.act("start_trial", trial_id=self.state()["plan"][0]["trial_id"])
        self.assertEqual(st, 409)
        self.assertIn("end the break first", out["error"])
        self.assertEqual(self.act("break_end")[0], 200)
        self.assertFalse(self.state()["on_break"])
        # The iPad closed its microphone for the break: no trial until it is turned on again (R53-F02).
        st, out = self.act("start_trial", trial_id=self.state()["plan"][0]["trial_id"])
        self.assertEqual(st, 409)
        self.assertIn("has not enabled audio", out["error"])
        self.ev({"kind": "audio_enabled"})
        st, _ = self.act("start_trial", trial_id=self.state()["plan"][0]["trial_id"])
        self.assertEqual(st, 200)
        self.assertEqual(self.act("break_start")[0], 409, "never during a trial")
        events = [e.get("action", {}).get("kind") for e in self.t.httpd.RequestHandlerClass.cfg["store"].events("S1")
                  if e.get("kind") == "operator_action"]
        self.assertEqual(events[:3], ["break_start", "break_end", "start_trial"])

    def ev(self, event, inst="pA"):
        return self.t.req("POST", "/api/ipad/event", {"instance": inst, "event": event}, cap=self.cap)

    def test_the_break_is_confirmed_only_when_the_ipad_closed_capture(self):
        _, a = self.act("break_start")
        st = self.state()
        self.assertEqual((st["on_break"], st["break_confirmed"], st["ipad_ready"]), (True, False, False))
        self.ev({"kind": "audio_enabled"})                       # a late enable during the break
        self.assertFalse(self.state()["ipad_ready"], "not ready while on a break")
        self.ev({"kind": "break_shown", "action_id": a["id"]})   # no capture_closed: not confirmed
        self.assertFalse(self.state()["break_confirmed"])
        self.ev({"kind": "break_shown", "action_id": a["id"] - 1, "capture_closed": True})   # another action
        self.assertFalse(self.state()["break_confirmed"], "only the current break's confirmation counts")
        self.ev({"kind": "break_shown", "action_id": a["id"], "capture_closed": True})
        self.assertTrue(self.state()["break_confirmed"])
        # A reload during the break: the new page must confirm again, and learns it is on a break.
        self.t.clock.t += 60                                     # the first page has gone quiet
        st, claim = self.t.claim(self.cap, "pB", enable=False)
        self.assertEqual(st, 200)
        self.assertEqual((claim["on_break"], claim["break_action"]), (True, a["id"]), "R54-F02: with the claim")
        self.assertFalse(self.state()["break_confirmed"])
        st, sess = self.t.req("GET", "/api/ipad/session", cap=self.cap)
        self.assertEqual((sess["on_break"], sess["break_action"]), (True, a["id"]))

    def test_a_stop_carries_its_reason(self):
        self.act("start_trial", trial_id=self.state()["plan"][0]["trial_id"])
        self.assertEqual(self.act("stop", reason="nap")[0], 400)
        st, a = self.act("stop", reason="rest")
        self.assertEqual((st, a["reason"]), (200, "rest"))

    def test_a_stop_without_a_reason_is_a_researcher_stop(self):
        self.act("start_trial", trial_id=self.state()["plan"][0]["trial_id"])
        st, a = self.act("stop")
        self.assertEqual((st, a["reason"]), (200, "researcher"))

    def test_the_rating_routes_are_operator_only(self):
        store = self.t.httpd.RequestHandlerClass.cfg["store"]
        attempt(store, "d1", "a001", sid="S1")
        body = {"session_id": "S1", "trial_id": "d1", "attempt_id": "a001", "values": {"burden": 3, "interruption": 2}}
        self.assertEqual(self.t.req("POST", "/api/op/rating", body)[0], 403)
        self.assertEqual(self.t.req("POST", "/api/op/rating", body, cap=self.cap)[0], 403)
        self.assertEqual(self.t.req("GET", "/api/op/ratings?session_id=S1", cap=self.cap)[0], 403)
        st, out = self.t.req("POST", "/api/op/rating", body, op="OP")
        self.assertEqual((st, out["saved"]), (200, True))
        st, out = self.t.req("GET", "/api/op/ratings?session_id=S1", op="OP")
        self.assertEqual((st, out["attempts"][0]["rating"]["values"]["burden"]), (200, 3))
        self.assertEqual(self.t.req("POST", "/api/op/rating", body, op="OP", origin="https://evil.example")[0], 403)
        st, out = self.t.req("POST", "/api/op/rating", {**body, "replaces": "0" * 64}, op="OP")
        self.assertEqual(st, 409, "a stale version is refused")


if __name__ == "__main__":
    unittest.main()
