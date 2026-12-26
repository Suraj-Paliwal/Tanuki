"""Scoring, reference cuts, the double-scored subset and the export for question-based stories
(protocol question-v1, DEVELOPMENT_PLAN.md 2026-12-09). Expected values are worked out by hand
in each test's comments."""
from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import scoring  # noqa: E402
import export_results  # noqa: E402
from test_scoring import Root, read_csv  # noqa: E402

SR = 48000
# Answers: Q1 10-30 (button at 30), Q2 40-70 (button at 70), Q3 80-100 (time limit at 100).
WINDOWS = ((10.0, 30.0, "participant_button"), (40.0, 70.0, "participant_button"), (80.0, 100.0, "answer_cap"))


def qtrial(tid="d1", story="S01", typ="dialogue", th=1.0, *, terminal="COMPLETE", prompt_q2=None, cutoff_q2=None,
           windows=WINDOWS, events=(), not_reached=False):
    questions = []
    for i, (s, e, route) in enumerate(windows, 1):
        q = {"index": i, "question_id": f"{story}_Q{i}", "status": "answered", "answer_zero": s, "ended_at": e,
             "end_route": route, "no_speech": False, "cap_s": 90, "candidates": [], "prompt": None}
        if i == 2 and cutoff_q2 is not None:
            q["candidates"] = [{"index": 0, "deadline": cutoff_q2, "committed_at": cutoff_q2 + 0.003}]
        questions.append(q)
    if not_reached:
        questions[2].update(status="not_reached", answer_zero=None, ended_at=None, end_route=None)
    plays = [{"clip": "story", "audible_start_estimate": 0.5}]
    for i, (s, _, _) in enumerate(windows, 1):
        plays.append({"clip": "question", "question": i, "audible_start_estimate": s - 2, "audible_end_estimate": s})
    if prompt_q2 is not None:
        plays.append({"clip": "encouragement", "question": 2, "question_id": f"{story}_Q2",
                      "audible_start_estimate": prompt_q2, "audible_end_estimate": prompt_q2 + 5})
    return {"trial": {"protocol": "question-v1", "trial_id": tid, "attempt_id": "a001", "story_id": story, "type": typ,
                      "threshold_s": th if typ == "dialogue" else None, "questions": questions, "plays": plays,
                      "terminal": {"reason": terminal, "t": windows[-1][1]}, "flags": [], "faults": [],
                      "detector_events": list(events), "timer": {"origin": "run_end", "lateness_budget_s": 0.05}},
            "upload": {"sample_rate": SR, "recording_continuous": True, "gaps": [], "upload_complete": True,
                       "files": [{"file": "microphone.wav", "start_frame": 0, "samples": 110 * SR}]}}


def qsheet(evidence, *, outcome="COMPLETE", onsets=None, wrong=None, scorer="ADJ"):
    """evidence: {unit: [times]}; credited when it has times."""
    s = {"schema": scoring.SHEET_SCHEMA, "scorer_id": scorer, "story_id": None, "time_basis": scoring.TIME_BASIS,
         "units": [{"unit": u, "credited": bool(evidence.get(u)), "evidence": evidence.get(u, []),
                    "wrong": (wrong or {}).get(u, [])} for u in range(1, 8)],
         "completion_onset": None, "answer_completion_onsets": onsets or {}}
    if outcome:
        s.update(role="adjudicator", outcome=outcome, deviations=[])
    return s


def score(rec, sh):
    return scoring.score_attempt("Q1-S1", rec["trial"], {"adjudicated": scoring.check_sheet(sh, adjudicator=True)},
                                 rec["upload"])


class QuestionScoringTest(unittest.TestCase):
    def test_a_unit_said_in_two_answers_counts_once_and_is_reported_under_the_first(self):
        # unit 1 in Q1 and again in Q3; unit 2 in Q2; unit 3 in Q3. Full 3; repetitions 1.
        a = score(qtrial(), qsheet({1: [12.0, 85.0], 2: [45.0], 3: [90.0]}))
        self.assertTrue(a.scored, a.problems)
        self.assertEqual((a.full_units, a.repetitions), (3, 1))
        self.assertEqual([q["units_first"] for q in a.answers], [1, 1, 1])
        self.assertEqual({u["unit"]: u["first_question"] for u in a.unit_detail if u["counted"]}, {1: 1, 2: 2, 3: 3})

    def test_speech_between_answers_is_not_counted(self):
        # 35.0 lies between Q1 (ends 30) and Q2 (starts 40): heard during the question, not an answer.
        a = score(qtrial(), qsheet({1: [35.0], 2: [45.0]}))
        self.assertEqual(a.full_units, 1)
        self.assertTrue(any("no evidence inside an answer" in p for p in a.problems))

    def test_a_spoken_completion_before_the_tap_ends_the_answer(self):
        # Q2 spoken 「以上です」 at 50; the button came at 70. Unit 2 at 60 is after the spoken end.
        a = score(qtrial(), qsheet({1: [12.0], 2: [60.0]}, onsets={"2": 50.0}))
        self.assertEqual(a.full_units, 1)
        self.assertEqual(a.answers[1]["end"], 50.0)
        self.assertEqual(a.answers[1]["end_reason"], "spoken_completion")
        # A spoken onset outside its own answer is an entry error.
        bad = score(qtrial(), qsheet({1: [12.0]}, onsets={"1": 55.0}))
        self.assertTrue(bad.needs_review)

    def test_encouragement_measures_are_per_answer_and_from_the_first_prompt(self):
        # Prompt in Q2 at 55: unit 2 at 45 is before it, unit 3 at 60 after it; unit 4 in Q3 at 85
        # is after the story's first prompt but in an answer without its own prompt.
        a = score(qtrial(prompt_q2=55.0, cutoff_q2=54.0), qsheet({1: [12.0], 2: [45.0], 3: [60.0], 4: [85.0]}))
        self.assertEqual((a.full_units, a.initial_units, a.after_response_units), (4, 2, 1))
        self.assertEqual([(q["before_prompt"], q["after_prompt"]) for q in a.answers], [(None, None), (1, 1), (None, None)],
                         "not applicable in an answer without its own encouragement (review.md 3, D16)")
        self.assertEqual([q["units_first"] for q in a.answers], [1, 2, 1])
        # Live cut in Q2 at 54: the cut story keeps Q1, Q2 up to 54 and all of Q3 -> units 1, 2, 4.
        self.assertEqual((a.live_cutoff, a.prefix_units, a.retained_after_cutoff, a.lost_after_cutoff), (54.0, 3, 1, 0))

    def test_rule_4_applies_across_answers(self):
        # Unit 5: correct in Q1, contradicted (wrong) in Q3 and never corrected: credited is an error.
        a = score(qtrial(), qsheet({5: [12.0]}, wrong={5: [88.0]}))
        self.assertTrue(a.needs_review)
        self.assertIn("last version in the answers is wrong", a.problems[-1])

    def test_a_story_with_a_question_not_reached_is_not_scored_complete(self):
        a = score(qtrial(not_reached=True, windows=WINDOWS), qsheet({1: [12.0]}))
        self.assertTrue(a.needs_review)
        aborted = score(qtrial(terminal="ABORTED"), qsheet({1: [12.0]}, outcome="ABORTED"))
        self.assertFalse(aborted.scored)
        self.assertFalse(aborted.needs_review)
        timeout = score(qtrial(), qsheet({1: [12.0]}, outcome="TIMEOUT"))
        self.assertTrue(timeout.needs_review, "an answer's limit is part of a COMPLETE story, not a TIMEOUT")

    def test_sheet_answer_onsets_are_validated(self):
        with self.assertRaises(scoring.ScoringError):
            scoring.check_sheet(qsheet({}, onsets={"4": 1.0}), adjudicator=True)
        with self.assertRaises(scoring.ScoringError):
            scoring.check_sheet(qsheet({}, onsets={"1": "soon"}), adjudicator=True)


def on(t):
    return {"kind": "speech_onset", "event_time": t, "confirmed_time": t}


def off(t):
    return {"kind": "speech_offset", "event_time": t, "confirmed_time": t}


class QuestionDataRootTest(unittest.TestCase):
    def setUp(self):
        self.root = Root()

    def tearDown(self):
        shutil.rmtree(self.root.dir, ignore_errors=True)

    def session(self, sid, plan, participant, kind="allocation"):
        self.root.session(sid, plan, participant, kind)
        f = self.root.dir / sid / "session.json"
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec["protocol"] = "question-v1"
        f.write_text(json.dumps(rec), encoding="utf-8")

    def test_reference_cuts_are_per_answer_and_combined_for_the_story(self):
        # Speech in Q1 12-14 then silence to 30: at 1.0 s cut 15.0, at 1.5 s 15.5, at 2.0 s 16.0.
        # Q2: speech 41-43, again at 43.8 (0.8 s gap), to 50: cuts at 51.0 / 51.5 / 52.0.
        # Q3: speech 82-99 to the limit: no qualifying pause.
        ev = [on(12.0), off(14.0), on(41.0), off(43.0), on(43.8), off(50.0), on(82.0)]
        rec = qtrial("r1", "S07", "reference", events=ev)
        # Units: 1 at 13 (before every Q1 cut), 2 at 15.2 (after the 1.0 s cut only), 3 at 46, 4 at 51.2 (after 1.0)
        self.session("Q1-S1", [{"trial_id": "r1", "story_id": "S07", "type": "reference"}], "Q1")
        self.root.attempt("Q1-S1", rec, {"adjudicated": qsheet({1: [13.0], 2: [15.2], 3: [46.0], 4: [51.2]})})
        attempts, *_ = scoring.load_attempts(self.root.dir)
        a = attempts[0]
        self.assertTrue(a.scored, a.problems)
        cuts = {c["threshold_s"]: c for c in a.reference_cuts}
        self.assertEqual(sorted(cuts), [1.0, 1.5, 2.0])
        self.assertEqual(cuts[1.0]["cut_per_question"], "Q1:15.0;Q2:51.0;Q3:-")
        self.assertEqual((cuts[1.0]["prefix_units"], cuts[1.0]["lost"], cuts[1.0]["retained"]), (2, 0, 2))
        self.assertEqual(cuts[1.0]["credited_units_first_said_before_cut"], 2)
        self.assertEqual(cuts[2.0]["cut_per_question"], "Q1:16.0;Q2:52.0;Q3:-")
        self.assertEqual(cuts[2.0]["prefix_units"], 4)

    def test_participants_use_the_question_thresholds_and_legacy_stays_apart(self):
        plan = [{"trial_id": f"d{i}", "story_id": f"S0{i}", "type": "dialogue", "threshold_s": th, "position": i}
                for i, th in enumerate((1.0, 1.0, 1.5, 1.5, 2.0, 2.0), 1)]
        for person, base in (("P1", 2), ("P2", 3)):
            self.session(f"{person}-S1", plan, person)
            for t in plan:
                n = base + {1.0: 0, 1.5: 1, 2.0: 2}[t["threshold_s"]]
                rec = qtrial(t["trial_id"], t["story_id"], "dialogue", t["threshold_s"])
                self.root.attempt(f"{person}-S1", rec, {"adjudicated": qsheet({u: [11.0 + u] for u in range(1, n + 1)})})
        # A free-recall session (no protocol): legacy, never pooled.
        self.root.session("OLD-S1", [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 0.5}], "P9")
        out = export_results.export(self.root.dir, self.root.dir / "out")
        summ = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        g = summ["group_differences"]
        self.assertEqual((g["1.5-1.0"]["mean"], g["2.0-1.0"]["mean"], g["1.5-1.0"]["participants"]), (1.0, 2.0, 2))
        self.assertNotIn("0.5-1.0", g)
        self.assertEqual(summ["group_differences_legacy"]["study"]["0.5-1.0"]["participants"], 1)
        people = {r["participant"]: r for r in read_csv(out / "participants.csv")}
        self.assertEqual((people["P1"]["protocol"], people["P1"]["diff_1.5-1.0"], people["P9"]["protocol"]),
                         ("question-v1", "1.0", ""))
        answers = read_csv(out / "answers.csv")
        self.assertEqual(len(answers), 2 * 6 * 3)
        self.assertEqual({r["route"] for r in answers}, {"participant_button", "answer_cap"})

    def test_double_scoring_is_two_main_stories_per_participant(self):
        plan = [{"trial_id": "practice", "story_id": "P00", "type": "reference", "practice": True}] + \
               [{"trial_id": f"p{i}", "story_id": f"S0{i}", "type": "dialogue" if i % 3 else "reference",
                 "threshold_s": 1.0 if i % 3 else None, "position": i} for i in range(1, 10)]
        subset = scoring.double_scoring_subset({p: [{**t, "session_id": f"{p}-S1", "protocol": "question-v1"} for t in plan]
                                                for p in [f"P{k:02d}" for k in range(1, 13)]})
        self.assertEqual(len(subset), 24, "2 of 9 main stories for each of 12 participants: 24/108 = 22%")
        self.assertFalse(any(r["trial_id"] == "practice" for r in subset))
        per = {}
        for r in subset:
            per.setdefault(r["participant"], []).append(r["trial_id"])
        self.assertTrue(all(len(set(v)) == 2 for v in per.values()))
        again = scoring.double_scoring_subset({"P01": [{**t, "session_id": "P01-S1", "protocol": "question-v1"} for t in plan]})
        self.assertEqual([r["trial_id"] for r in again], per["P01"], "depends only on the participant's own ID")

    def test_the_scoring_page_gets_the_three_answers(self):
        import score_api
        from session_store import SessionStore
        self.session("Q1-S1", [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 1.0}], "Q1")
        self.root.attempt("Q1-S1", qtrial(prompt_q2=55.0), {})
        v = score_api.attempt_view(SessionStore(self.root.dir), "Q1-S1", "d1", "a001")
        self.assertEqual(v["protocol"], "question-v1")
        self.assertEqual([(w["index"], w["start"], w["end"], w["route"]) for w in v["answers"]],
                         [(1, 10.0, 30.0, "participant_button"), (2, 40.0, 70.0, "participant_button"), (3, 80.0, 100.0, "answer_cap")])
        self.assertEqual([w["encouragement"] for w in v["answers"]], [None, 55.0, None])

    def test_the_replay_shows_the_question_clips_and_answers(self):
        import replay_api
        from session_store import SessionStore
        self.session("Q1-S1", [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 1.0}], "Q1")
        rec = qtrial(prompt_q2=55.0)
        for p in rec["trial"]["plays"]:
            p["info"] = {"file": f"{p['clip']}{p.get('question') or ''}.wav", "key": p["clip"]}
        self.root.attempt("Q1-S1", rec, {})
        v = replay_api.replay_view(SessionStore(self.root.dir), "Q1-S1", "d1", "a001")
        self.assertEqual([(p["clip"], p["question"]) for p in v["plays"]],
                         [("story", None), ("question", 1), ("question", 2), ("question", 3), ("encouragement", 2)])
        self.assertEqual([(w["index"], w["start"], w["end"]) for w in v["answers"]], [(1, 10.0, 30.0), (2, 40.0, 70.0), (3, 80.0, 100.0)])

    def test_the_subset_tool_reads_the_protocol(self):
        import select_double_scoring
        plan = [{"trial_id": f"p{i}", "story_id": f"S0{i}", "type": "reference", "position": i} for i in range(1, 10)]
        self.session("Q1-S1", plan, "Q1")
        select_double_scoring.main(["--data-root", str(self.root.dir)])
        doc = json.loads((self.root.dir / "double_scoring_subset.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["trials"]), 2, "question-v1: two main stories, not one per threshold plus a reference")


class R62Test(unittest.TestCase):
    """QSCORE-001 R62: rows for every question story, no speech, per-answer cut reasons,
    unknown protocols, and parity of the offline per-answer cut with the live controller."""

    def setUp(self):
        self.root = Root()

    def tearDown(self):
        shutil.rmtree(self.root.dir, ignore_errors=True)

    def session(self, sid, plan, participant, protocol="question-v1"):
        self.root.session(sid, plan, participant)
        f = self.root.dir / sid / "session.json"
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec["protocol"] = protocol
        f.write_text(json.dumps(rec), encoding="utf-8")

    def test_f01_every_question_story_has_its_rows_scored_or_not(self):
        stopped = qtrial("d1", terminal="ABORTED")
        q3 = stopped["trial"]["questions"][2]
        q3.update(status="not_reached", answer_zero=None, ended_at=None, end_route=None, not_reached_reason="stopped")
        stopped["trial"]["questions"][1]["end_route"] = "stopped"
        stopped["trial"]["questions"][1]["status"] = "interrupted"
        plan = [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 1.0},
                {"trial_id": "d2", "story_id": "S02", "type": "dialogue", "threshold_s": 1.0},
                {"trial_id": "d3", "story_id": "S03", "type": "dialogue", "threshold_s": 1.0}]
        self.session("Q1-S1", plan, "Q1")
        self.root.attempt("Q1-S1", stopped, {"adjudicated": qsheet({1: [12.0]}, outcome="ABORTED")})
        self.root.attempt("Q1-S1", qtrial("d2", "S02"), {})                                   # not adjudicated
        self.root.attempt("Q1-S1", qtrial("d3", "S03"), {"adjudicated": qsheet({1: [12.0]}, onsets={"2": 50.0})})
        out = export_results.export(self.root.dir, self.root.dir / "out")
        rows = read_csv(out / "answers.csv")
        by = {(r["trial_id"], r["question"]): r for r in rows}
        self.assertEqual(len(rows), 9, "three rows for every story, scored or not")
        self.assertEqual((by["d1", "3"]["status"], by["d1", "3"]["not_reached_reason"], by["d1", "3"]["units_first"]),
                         ("not_reached", "stopped", ""))
        self.assertEqual((by["d1", "2"]["route"], by["d1", "2"]["outcome"], by["d1", "2"]["scored"]), ("stopped", "ABORTED", "False"))
        self.assertEqual((by["d2", "1"]["outcome"], by["d2", "1"]["start"], by["d2", "1"]["route"]),
                         ("UNADJUDICATED", "10.0", "participant_button"))
        # A spoken onset ends Q2 at 50 for scoring; the tap time stays in ended_at.
        self.assertEqual((by["d3", "2"]["end"], by["d3", "2"]["ended_at"], by["d3", "2"]["end_reason"]),
                         ("50.0", "70.0", "spoken_completion"))

    def test_f02_a_story_silent_to_every_time_limit_is_not_a_zero(self):
        rec = qtrial()
        for q in rec["trial"]["questions"]:
            q.update(no_speech=True, end_route="answer_cap")
        a = score(rec, qsheet({}))
        self.assertTrue(a.no_speech)
        self.assertTrue(a.scored)
        status, _, _ = scoring._trial_status([a], scoring.RULES)
        self.assertEqual(status, "TIMEOUT_NO_SPEECH", "excluded by default, never a silent 0")
        zero = json.loads(json.dumps(scoring.RULES))
        zero["no_speech_timeout"]["value"] = "zero"
        self.assertEqual(scoring._trial_status([a], zero)[0], "SCORED")
        # Nothing to add, by the button: scored as given.
        rec2 = qtrial()
        for q in rec2["trial"]["questions"]:
            q["no_speech"] = True
        self.assertFalse(score(rec2, qsheet({})).no_speech)
        # A unit credited where the detector heard nothing needs review.
        rec3 = qtrial()
        rec3["trial"]["questions"][1]["no_speech"] = True
        self.assertTrue(score(rec3, qsheet({2: [45.0]})).needs_review)

    def test_f03_a_silent_answer_reads_no_speech_whatever_follows(self):
        import analyse_reference
        rec = qtrial("r1", "S07", "reference", events=[on(41.0), off(43.0)])
        for th in scoring.THRESHOLDS:
            c = analyse_reference.cut(rec["trial"], th, 30.0, zero=10.0)
            self.assertEqual((c["cut"], c["reason"]), (None, "no speech after recall start"), th)
            self.assertEqual(analyse_reference.cut(rec["trial"], th, 70.0, zero=40.0)["cut"], 43.0 + th)

    def test_f04_an_unknown_protocol_is_listed_not_dropped(self):
        plan = [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 1.0}]
        self.session("V2-S1", plan, "P5", protocol="question-v2")
        out = export_results.export(self.root.dir, self.root.dir / "out")
        summ = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summ["unknown_protocol_participants"], ["P5"])

    def test_f05_offline_answer_cuts_match_the_live_controller(self):
        import analyse_reference
        fx = json.loads((ROOT / "tests" / "fixtures" / "question_parity.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(fx["scenarios"]), 5)
        for sc in fx["scenarios"]:
            t = sc["trial"]
            for q, live in zip(t["questions"], sc["live_commits"]):
                with self.subTest(scenario=sc["name"], question=q["index"]):
                    c = analyse_reference.cut(t, sc["threshold_s"], q["ended_at"], zero=q["answer_zero"])
                    self.assertEqual(c["cut"], live)
        running = fx["scenarios"][0]["trial"]["flags"]
        self.assertTrue(any(f["name"] == "speech_in_progress_at_answer_zero" for f in running),
                        "the fixture holds speech already running at an answer's start")


class R63Test(unittest.TestCase):
    """QSCORE-001 R63 (fix verification) Minors."""

    def test_f01_unscored_stories_have_no_unit_measures_and_a_rejected_onset_shapes_no_row(self):
        sh = qsheet({1: [12.0]})
        sh["units"][2].update(unscorable=True)
        a = score(qtrial(), sh)
        self.assertFalse(a.scored)
        self.assertTrue(all(r["units_first"] is None for r in a.answers))
        bad = score(qtrial(), qsheet({1: [12.0]}, onsets={"1": 55.0}))          # outside Q1: rejected
        self.assertTrue(bad.needs_review)
        self.assertEqual([(r["start"], r["end"]) for r in bad.answers][0], (10.0, 30.0), "the live window, not inverted")

    def test_f02_a_recovered_record_takes_the_sessions_protocol_and_reports_three_rows(self):
        root = Root()
        try:
            root.session("Q1-S1", [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 1.0}], "Q1")
            f = root.dir / "Q1-S1" / "session.json"
            rec = json.loads(f.read_text(encoding="utf-8")); rec["protocol"] = "question-v1"
            f.write_text(json.dumps(rec), encoding="utf-8")
            d = root.dir / "Q1-S1" / "trials" / "d1" / "a001"
            d.mkdir(parents=True)
            (d / "trial.json").write_text(json.dumps({"trial": {"recovered_after_reload": True, "chunks_held": 3},
                                                      "upload": {"sample_rate": SR, "files": []}}), encoding="utf-8")
            attempts, *_ = scoring.load_attempts(root.dir)
            a = attempts[0]
            self.assertEqual(a.protocol, "question-v1")
            self.assertEqual([r["status"] for r in a.answers], ["unknown: recovered after a reload"] * 3)
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_f03_f04_any_version_in_a_silent_answer_needs_review_before_counting(self):
        rec = qtrial()
        rec["trial"]["questions"][2]["no_speech"] = True
        a = score(rec, qsheet({1: [12.0, 85.0]}))           # first said in Q1, said again in silent Q3
        self.assertTrue(a.needs_review)
        self.assertEqual(a.unit_detail, [], "nothing counted for a story that needs review")
        b = score(rec, qsheet({2: [45.0]}, wrong={2: [90.0]}))
        self.assertTrue(b.needs_review, "a wrong version in a silent answer too")

    def test_f05_no_speech_is_known_before_scoring(self):
        rec = qtrial()
        for q in rec["trial"]["questions"]:
            q.update(no_speech=True, end_route="answer_cap")
        a = scoring.score_attempt("Q1-S1", rec["trial"], {}, rec["upload"])         # not adjudicated
        self.assertTrue(a.no_speech)


if __name__ == "__main__":
    unittest.main()
