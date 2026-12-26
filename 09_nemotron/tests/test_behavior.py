"""The behaviour record (behavior.py; review.md 2). Expected values are worked out by hand."""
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

import behavior  # noqa: E402
import export_results  # noqa: E402
import scoring  # noqa: E402
from session_store import SessionStore, StoreError  # noqa: E402
from test_question_scoring import off, on, qsheet, qtrial, score  # noqa: E402
from test_scoring import Root, read_csv  # noqa: E402


def sheet(*answers, reviewer="S1", story="S01"):
    return {"schema": behavior.SCHEMA, "reviewer_id": reviewer, "story_id": story, "time_basis": "audio_clock", "answers": list(answers)}


def q2(**kw):
    # Q2 runs 40-70. The participant speaks 42-54, the encouragement sounds 55.3-60.3 (deadline 55.0).
    return {"question": 2, "speech_reviewed": True, "speech": [[42.0, 54.0]], **kw}


def row(answer, *, rec=None, evidence=None, onsets=None):
    rec = rec or qtrial(prompt_q2=55.3, cutoff_q2=55.0)
    sheets = {"adjudicated": behavior.check_sheet(sheet(answer), adjudicator=True)} if answer else {}
    a = score(rec, qsheet(evidence or {1: [47.0]}, onsets=onsets))
    return behavior.rows(rec["trial"], rec["upload"], a, sheets)[1]


class MeasureTest(unittest.TestCase):
    def test_wait_silence_and_times(self):
        r = row(q2(speech=[[42.0, 50.0], [49.0, 54.0]]))                 # overlapping marks are one interval
        self.assertEqual((r["elapsed_s"], r["speaking_s"]), (30.0, 12.0))
        self.assertAlmostEqual(r["wait_s"], 1.3)                         # 55.3 - 54.0
        self.assertAlmostEqual(r["wait_error_s"], 0.3)                   # against the assigned 1.0 s
        self.assertAlmostEqual(r["uninterrupted_silence_s"], 1.3)
        self.assertAlmostEqual(r["deadline_to_onset_s"], 0.3)
        self.assertEqual(r["overlap"], "none")

    def test_a_return_before_the_sound_shortens_the_silence_and_is_ongoing_overlap(self):
        # Back at 55.1, after the 55.0 deadline and before the 55.3 sound, still speaking at it.
        r = row(q2(speech=[[42.0, 54.0], [55.1, 57.0]]))
        self.assertAlmostEqual(r["uninterrupted_silence_s"], 1.1)
        self.assertAlmostEqual(r["wait_s"], 1.3)
        self.assertEqual(r["overlap"], "ongoing_at_onset")

    def test_speech_starting_during_the_invitation_is_a_different_overlap(self):
        self.assertEqual(row(q2(speech=[[42.0, 54.0], [56.0, 58.0]]))["overlap"], "starts_during")
        self.assertEqual(row(q2(speech=[[42.0, 54.0], [61.0, 63.0]]))["overlap"], "none")

    def test_missing_is_blank_with_a_reason_never_zero(self):
        r = row(None)
        self.assertEqual((r["speaking_s"], r["wait_s"], r["corrections"], r["overlap"]), (None,) * 4)
        self.assertIn("no adjudicated behaviour sheet", r["unavailable"])
        half = row(q2(speech_reviewed=False))
        self.assertEqual((half["speaking_s"], half["corrections"]), (None, None), "unchecked marks are no duration and no zero")
        far = row(q2(speech=[[42.0, 51.0]]))
        self.assertIsNone(far["wait_s"])
        self.assertIn("no reviewed speech offset within", far["unavailable"])
        self.assertEqual(row(q2(speech=[]))["speaking_s"], 0.0, "reviewed and silent is a real zero")

    def test_the_answer_ends_at_the_spoken_completion_and_the_phrase_is_not_speaking_time(self):
        r = row(q2(speech=[[42.0, 54.0], [64.0, 65.0]], closing=[64.0, 65.0]))
        self.assertEqual((r["answer_end"], r["answer_end_reason"], r["live_ended_at"]), (64.0, "spoken_completion", 70.0))
        self.assertEqual((r["elapsed_s"], r["speaking_s"]), (24.0, 12.0))
        late = row(q2(completion_onset=54.5))
        self.assertTrue(late["after_completion_prompt"])

    def test_revisions_and_resumption(self):
        rev = [{"at": 62.0, "kind": "within_answer", "unit": None, "old": "赤", "new": "青"},
               {"at": 63.0, "kind": "repetition", "unit": 1}, {"at": 63.5, "kind": "across_questions", "unit": 2}]
        r = row(q2(speech=[[42.0, 54.0], [61.0, 64.0]], resumption="content", resumption_at=61.0, revisions=rev))
        self.assertEqual((r["corrections"], r["repetitions"], r["changes_across_questions"]), (1, 1, 1))
        self.assertEqual((r["resumption"], r["resumption_phase"]), ("content", "after"))

    def test_a_reviewed_status_reaches_the_score(self):
        rec = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        ans = behavior.reviewed_answers({"adjudicated": behavior.check_sheet(sheet(q2(prompt_status="stopped_before_voice")), adjudicator=True)})
        a = scoring.score_attempt("Q1-S1", rec["trial"], {"adjudicated": scoring.check_sheet(qsheet({1: [60.0]}), adjudicator=True)},
                                  rec["upload"], reviewed=ans)
        self.assertEqual((a.full_units, a.initial_units, a.after_response_units), (1, None, None))

    def test_a_stop_is_never_an_empty_answer(self):
        rec = qtrial(terminal="ABORTED")
        rec["trial"]["questions"][1].update(status="interrupted", end_route="stopped", no_speech=True)
        rec["trial"]["questions"][2].update(status="not_reached", answer_zero=None, ended_at=None, end_route=None)
        a = scoring.score_attempt("Q1-S1", rec["trial"], {}, rec["upload"])
        rs = behavior.rows(rec["trial"], rec["upload"], a, {})
        self.assertEqual([r["completion"] for r in rs], ["answered", "stopped", "not_reached"])
        self.assertIsNone(rs[2]["elapsed_s"])


class SheetTest(unittest.TestCase):
    def test_contradictions_are_refused(self):
        for bad in (dict(question=4), q2(speech=[[5.0, 4.0]]), q2(prompt_onset=55.0), q2(resumption="none", resumption_at=60.0),
                    q2(resumption="content"), q2(heard="yes", prompt_status="none"), q2(completion="fine"),
                    q2(revisions=[{"at": 1.0, "kind": "x"}]), q2(prompt_status="audible", prompt_onset=56.0, prompt_end=55.0)):
            with self.subTest(bad=bad), self.assertRaises(behavior.BehaviorError):
                behavior.check_sheet(sheet(bad))
        with self.assertRaises(behavior.BehaviorError):
            behavior.check_sheet(sheet(q2(), q2()))

    def test_agreement_is_on_boundaries_and_categories(self):
        x = behavior.check_answer(q2(speech=[[42.0, 54.0], [60.0, 61.0]], heard="yes"))
        y = behavior.check_answer(q2(speech=[[42.1, 53.8]], heard="no"))
        g = behavior.agreement([(x, y)])
        self.assertEqual((g["speech_intervals"]["matched"], g["speech_intervals"]["unmatched"]), (1, 1))
        self.assertAlmostEqual(g["speech_intervals"]["offset"]["max_abs_s"], 0.2)
        self.assertEqual(g["heard"]["agreement"], 0.0)


    def test_a_removed_or_moved_ending_is_never_restored_from_the_phrase(self):
        self.assertEqual(behavior.check_answer(q2(closing=[60.0, 61.0]))["completion_onset"], 60.0)
        for on_ in (None, 65.0):
            with self.assertRaises(behavior.BehaviorError):
                behavior.check_answer(q2(closing=[60.0, 61.0], completion_onset=on_))


class NoOpportunityTest(unittest.TestCase):
    """reviews/CH5-001 F03 and F06: a count needs something that could be observed."""

    def summary(self, **kw):
        rec = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        a = score(rec, qsheet({1: [47.0]}))
        a.behavior = behavior.rows(rec["trial"], rec["upload"], a, {"adjudicated": behavior.check_sheet(sheet(q2(**kw)), adjudicator=True)})
        plan = {"Q1": [{"session_id": a.session_id, "trial_id": a.trial_id, "type": "dialogue", "threshold_s": 1.0, "protocol": "question-v1"}]}
        return a.behavior[1], behavior.summary([a], plan, {})[0]

    def test_resumption_and_overlap_denominators(self):
        speech = [[42.0, 54.0], [56.0, 58.0]]
        _, s = self.summary(speech=speech, resumption="content", resumption_at=56.0)
        self.assertEqual((s["overlap_known"], s["overlaps"], s["resumption_known"], s["resumed_after_prompt"]), (1, 1, 1, 1))
        _, s = self.summary(speech=speech, resumption="content", resumption_at=56.0, quality="unusable")
        self.assertEqual((s["overlap_known"], s["overlaps"], s["resumption_known"], s["resumed_after_prompt"]), (0, None, 0, None))

    def test_no_known_return_without_a_time_or_a_recording(self):
        kw = {"speech": [[42.0, 54.0], [56.0, 58.0]], "resumption": "content", "resumption_at": 56.0}
        self.assertEqual(self.summary(**kw, completion="missing_audio")[1]["resumption_known"], 0)
        a = q2(**kw, prompt_status="cut_short")
        rec = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        rec["trial"]["plays"][-1]["audible_start_estimate"] = None
        r = row(a, rec=rec)
        self.assertEqual((r["prompt_status"], r["prompt_onset"], r["resumption_phase"], r["overlap"]), ("cut_short", None, None, None))

    def test_no_zero_without_a_usable_recording(self):
        for kw in ({"quality": "unusable"}, {"completion": "missing_audio"}):
            r, s = self.summary(speech=[], **kw)
            self.assertEqual((r["speaking_s"], r["corrections"], s["correction_known"]), (None, None, 0))
            self.assertIn("the audio is marked", r["unavailable"])
        rec = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        f = rec["upload"]["files"][0]
        f["samples"] = int(60 * rec["upload"].get("sample_rate", 48000)) - f["start_frame"]
        a = score(rec, qsheet({1: [47.0]}))
        r = behavior.rows(rec["trial"], rec["upload"], a, {"adjudicated": behavior.check_sheet(sheet(q2(speech=[])), adjudicator=True)})[1]
        self.assertIsNone(r["speaking_s"])
        self.assertIn("does not cover", r["unavailable"])


class CompoundTest(unittest.TestCase):
    """review.md "Compound detail in a reference story": place in Q1, day in Q2 at 43 s."""

    def cuts(self, place, *, reviewed=True):
        r = qtrial("r1", "S01", "reference", events=[on(12), off(14), on(17), off(20), on(41), off(47), on(82), off(87)])
        sh = qsheet({1: [43.0]})
        sh["units"][0]["parts"] = [[place], [43.0]]
        sh["parts_reviewed"] = reviewed
        a = score(r, sh)
        self.assertEqual(a.full_units, 1, a.problems)
        return scoring.question_reference_cuts(a, r["trial"])

    def test_a_cut_that_removes_one_part_removes_the_unit(self):
        self.assertEqual([(c["prefix_units"], c["retained"], c["credited_units_first_said_before_cut"]) for c in self.cuts(18.0)], [(0, 1, 0)] * 3)
        self.assertEqual([(c["prefix_units"], c["retained"], c["credited_units_first_said_before_cut"]) for c in self.cuts(13.0)], [(1, 0, 1)] * 3)

    def test_unchecked_units_leave_the_cut_provisional(self):
        self.assertEqual({c["cut_scores"] for c in self.cuts(13.0)}, {"checked"})
        self.assertTrue(all(c["cut_scores"].startswith("provisional") for c in self.cuts(13.0, reviewed=False)))

    def test_parts_with_a_wrong_version(self):
        # Place 13, day 43 (whole at 43), wrong at 45, right again at 46.
        u = {"unit": 1, "evidence": [43.0, 46.0], "wrong_times": [45.0], "parts": [[13.0], [43.0]], "statements": []}
        self.assertTrue(scoring.windows_credited(u, [(10, 30), (40, 44)]))
        self.assertFalse(scoring.windows_credited(u, [(10, 30), (40, 45.5)]))
        self.assertTrue(scoring.windows_credited(u, [(10, 30), (40, 70)]))
        with self.assertRaises(scoring.ScoringError):
            sh = qsheet({1: [43.0]}); sh["units"][0]["parts"] = [[43.0]]
            scoring.check_sheet(sh, adjudicator=True)


class StoreAndExportTest(unittest.TestCase):
    def setUp(self):
        self.root = Root()
        self.addCleanup(shutil.rmtree, self.root.dir, True)
        plan = [{"trial_id": "d1", "story_id": "S01", "type": "dialogue", "threshold_s": 1.0},
                {"trial_id": "d2", "story_id": "S02", "type": "dialogue", "threshold_s": 1.0}]
        self.root.session("Q1-S1", plan, "Q1", "allocation")
        f = self.root.dir / "Q1-S1" / "session.json"
        f.write_text(json.dumps({**json.loads(f.read_text(encoding="utf-8")), "protocol": "question-v1"}), encoding="utf-8")
        self.root.attempt("Q1-S1", qtrial(prompt_q2=55.3, cutoff_q2=55.0), {"adjudicated": qsheet({1: [47.0]})})
        self.store = SessionStore(self.root.dir)

    def save(self, name, sh, replaces=None):
        return behavior.save(self.store, "Q1-S1", "d1", "a001", name, sh, replaces)

    def test_saving_is_versioned_and_checked(self):
        v = self.save("S1", sheet(q2()))["version"]
        with self.assertRaises(StoreError):
            self.save("S1", sheet(q2()))
        self.save("S1", sheet(q2(heard="no")), v)
        d = self.store.attempt_dir("Q1-S1", "d1", "a001") / "behavior"
        self.assertEqual(len(list((d / "history").glob("S1-*.json"))), 1)
        for bad in (sheet(q2(), story="S09"), sheet(q2(speech=[[500.0, 501.0]])), sheet(q2(), reviewer="S2")):
            with self.assertRaises(StoreError):
                self.save("S1", bad)

    def test_the_export_joins_and_counts_with_denominators(self):
        self.save("S1", sheet(q2()))
        self.save("S2", sheet(q2(speech=[[42.0, 54.1]]), reviewer="S2"))
        self.save("adjudicated", sheet(q2(heard="yes", resumption="none")))
        out = export_results.export(self.root.dir, self.root.dir / "out")
        rows = read_csv(out / "speech_behavior.csv")
        self.assertEqual(len(rows), 3)
        self.assertEqual((rows[1]["participant_id"], rows[1]["heard"], rows[1]["overlap"]), ("Q1", "yes", "none"))
        self.assertAlmostEqual(float(rows[1]["wait_s"]), 1.3)
        ev = read_csv(out / "behavior_events.csv")
        # The originals stay beside the adjudication.
        self.assertEqual({(e["reviewer"], e["role"]) for e in ev if e["type"] == "speech"},
                         {("S1", "reviewer"), ("S2", "reviewer"), ("S1", "adjudicator")})
        s = read_csv(out / "behavior_summary.csv")[0]
        self.assertEqual((s["stories_assigned"], s["stories_attempted"], s["stories_scored"], s["ratings_missing"]), ("2", "1", "1", "2"))
        self.assertEqual((s["answers_with_audible_prompt"], s["overlap_known"], s["overlaps"], s["resumed_after_prompt"]), ("1", "1", "0", "0"))
        summ = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summ["behavior_agreement"]["answers_compared"], 1)

    def test_replay_and_export_use_the_adjudicated_status(self):
        import replay_api
        view = lambda: replay_api.replay_view(self.store, "Q1-S1", "d1", "a001")["answers"][1]["prompt_status"]   # noqa: E731
        def prompted():
            rows = read_csv(export_results.export(self.root.dir, self.root.dir / f"out{len(list(self.root.dir.glob('out*')))}") / "annotations.csv")
            return {(r["prompt_occurred"], r["audible_onset_s"]) for r in rows}
        self.assertEqual((view(), prompted()), ("audible", {("True", "55.3")}))
        v = self.save("adjudicated", sheet(q2(prompt_status="uncertain")))["version"]
        self.assertEqual((view(), prompted()), ("uncertain", {("", "")}), "unknown is not 'no'")
        self.save("adjudicated", sheet(q2(prompt_status="stopped_before_voice")), v)
        self.assertEqual((view(), prompted()), ("stopped_before_voice", {("False", "")}))

    def test_a_zero_needs_an_opportunity(self):
        self.root.attempt("Q1-S1", qtrial("d2", "S02"), {"adjudicated": qsheet({1: [47.0]})})
        shutil.rmtree(self.root.dir / "Q1-S1" / "trials" / "d1")
        s = read_csv(export_results.export(self.root.dir, self.root.dir / "out") / "behavior_summary.csv")[0]
        self.assertEqual((s["answers_with_audible_prompt"], s["overlaps"], s["resumed_after_prompt"], s["corrections"]), ("0", "", "", ""))


if __name__ == "__main__":
    unittest.main()
