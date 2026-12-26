"""One decision on whether the encouragement was audible (exposure.py; review.md 1)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import exposure  # noqa: E402
import ratings  # noqa: E402
import scoring  # noqa: E402
from test_question_scoring import qsheet, qtrial, score  # noqa: E402


def play(**kw):
    # File heard from 55.30; words 0.27-2.0 s into it: first word 55.57, last 57.30 (review.md "File timing").
    return {"clip": "encouragement", "question": 2, "audible_start_estimate": 55.30, "audible_end_estimate": 57.40,
            "output_delay_estimate_s": 0.02, "stopped_at": None, "info": {"speech_span_s": [0.27, 2.0]}, **kw}


class StatusTest(unittest.TestCase):
    def test_each_status_from_the_stop_time(self):
        for stop, status in ((None, "audible"), (55.40, "stopped_before_voice"), (55.55, "stopped_before_voice"),
                             (55.56, "uncertain"), (55.57, "uncertain"), (55.60, "cut_short"), (57.35, "audible")):
            with self.subTest(stop=stop):
                e = exposure.of_play(play(stopped_at=stop))
                self.assertEqual(e["status"], status)
                self.assertEqual(e["onset"], 55.57 if status in exposure.EXPOSED else None)

    def test_no_play_is_told_from_the_candidates(self):
        def trial(cands, plays=()):
            return {"protocol": "question-v1", "questions": [{"index": 2, "candidates": cands}], "plays": list(plays)}
        self.assertEqual(exposure.of_question(trial([]), 2)["status"], "none")
        self.assertEqual(exposure.of_question(trial([{"committed_at": None, "cancelled_at": 5.0}]), 2)["status"], "cancelled")
        self.assertEqual(exposure.of_question(trial([{"committed_at": 5.0}]), 2)["status"], "committed")
        self.assertEqual(exposure.of_question({"questions": []}, 2)["status"], "uncertain", "no play record")

    def test_a_reviewer_replaces_the_estimate_which_is_kept(self):
        t = {"protocol": "question-v1", "plays": [play(stopped_at=55.57)], "questions": [{"index": 2, "candidates": []}]}
        e = exposure.of_question(t, 2, {"prompt_status": "cut_short", "prompt_onset": 55.52, "prompt_end": 55.6})
        self.assertEqual((e["status"], e["onset"], e["estimated"]["status"]), ("cut_short", 55.52, "uncertain"))


class SameDecisionTest(unittest.TestCase):
    """The review's boundary fixtures: scoring and ratings can no longer disagree."""

    def case(self, stop):
        r = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        r["trial"]["plays"][-1] = play(stopped_at=stop)
        if stop is not None:
            r["trial"]["questions"][1]["ended_at"] = stop
        return r

    def test_a_stop_before_the_first_word_is_no_prompt_everywhere(self):
        r = self.case(55.4)
        a = score(r, qsheet({1: [55.35]}))
        self.assertFalse(ratings.encouragement_played(r["trial"]))
        self.assertEqual((a.full_units, a.initial_units, a.after_response_units), (1, None, None))
        self.assertIn("Q2:stopped_before_voice", a.prompt_status)

    def test_a_detail_before_the_first_word_is_before_the_prompt(self):
        a = score(self.case(None), qsheet({1: [55.35]}))
        self.assertEqual((a.initial_units, a.after_response_units, a.between_cutoff_and_sound), (1, 0, 1))

    def test_an_undecidable_stop_is_unknown_in_both(self):
        r = self.case(55.57)
        a = score(r, qsheet({1: [47.0]}))
        self.assertIsNone(ratings.encouragement_played(r["trial"]))
        self.assertEqual((a.full_units, a.initial_units, a.after_response_units), (1, None, None))
        self.assertTrue(any("cannot tell" in p for p in a.problems))

    def test_details_between_deadline_and_sound_are_counted(self):
        # Deadline 55.0, sound 55.3: 55.1 between, 55.5 after, 85 in unprompted Q3.
        a = score(qtrial(prompt_q2=55.30, cutoff_q2=55.0), qsheet({1: [55.1], 2: [55.5], 3: [85.0]}))
        self.assertEqual((a.full_units, a.initial_units, a.after_response_units, a.between_cutoff_and_sound), (3, 1, 1, 1))
        self.assertEqual(a.answers[1]["between_cutoff_and_sound"], 1)

    def test_prompt_fields_are_filled_before_adjudication(self):
        r = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        a = scoring.score_attempt("Q01", r["trial"], {}, r["upload"])
        self.assertEqual((a.answers[1]["prompt_status"], a.answers[1]["prompt_audible"], a.answers[1]["cutoff"]), ("audible", 55.3, 55.0))
        self.assertIsNone(a.answers[1]["units_first"])

    def test_a_prompt_after_the_spoken_ending_is_a_deviation(self):
        a = score(qtrial(prompt_q2=55.3, cutoff_q2=55.0), qsheet({1: [47.0]}, onsets={"2": 54.0}))
        self.assertIn("post_completion_prompt", a.deviations)
        self.assertIsNone(a.answers[1]["prompt_audible"], "outside the scored answer")


class ReviewR70Test(unittest.TestCase):
    """Regressions for reviews/CH5-001, round 1."""

    def two_prompts(self, stop, **q1):
        # Q1 8-31 (qtrial), an encouragement in it stopped at `stop`; Q2's sounds at 55.3.
        r = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        q = r["trial"]["questions"][0]
        q["candidates"] = [{"deadline": 20.0, "committed_at": 20.0}]
        r["trial"]["plays"].insert(0, {"clip": "encouragement", "question": 1, "audible_start_estimate": q["ended_at"] - 0.27,
                                       "audible_end_estimate": q["ended_at"] + 2, "output_delay_estimate_s": 0.02,
                                       "stopped_at": stop or q["ended_at"], "info": {"speech_span_s": [0.27, 2.0]}, **q1})
        return r, q["ended_at"]

    def scored(self, r, reviewed=None, **kw):
        sh = scoring.check_sheet(qsheet({1: [12.0], 2: [45.0], 3: [46.0]}, **kw), adjudicator=True)
        return scoring.score_attempt("Q01", r["trial"], {"adjudicated": sh}, r["upload"], reviewed=reviewed)

    def test_f02_a_resolved_encouragement_at_the_live_end_is_the_first_one(self):
        r, end = self.two_prompts(None)
        self.assertIsNone(self.scored(r).initial_units, "uncertain")
        a = self.scored(r, {1: {"prompt_status": "cut_short"}})
        self.assertIsNone(a.initial_units, "audible, but no time")
        self.assertTrue(any("no time" in p for p in a.problems))
        self.assertEqual(self.scored(r, {1: {"prompt_status": "cut_short", "prompt_onset": end + 0.01}}).initial_units, 1)

    def test_f02_one_after_the_spoken_ending_still_precedes_later_answers(self):
        r, _ = self.two_prompts(None, audible_start_estimate=21.0, audible_end_estimate=23.0)
        a = self.scored(r, onsets={"1": 20.0})
        self.assertIn("post_completion_prompt", a.deviations)
        self.assertEqual(a.initial_units, 1)

    def test_f01_reviewed_speech_settles_an_undetected_answer(self):
        r = qtrial()
        r["trial"]["questions"][0]["no_speech"] = True
        a = self.scored(r)
        self.assertFalse(a.scored)
        speech = {1: {"speech_reviewed": True, "speech": [[11.0, 12.1]]}}
        a = self.scored(r, speech)
        self.assertEqual((a.scored, a.full_units), (True, 3))
        self.assertFalse(self.scored(r, {1: {"speech_reviewed": True, "speech": [[15.0, 16.0]]}}).scored, "speech elsewhere")
        self.assertFalse(self.scored(r, {1: {"speech_reviewed": False, "speech": [[11.0, 12.1]]}}).scored, "not checked")

    def test_f05_free_recall_keeps_the_file_start(self):
        t = {"plays": [{"clip": "encouragement", "audible_start_estimate": 130.0, "audible_end_estimate": 135.0,
                        "info": {"speech_span_s": [0.3, 5.0]}}], "terminal": {"t": 200.0}}
        self.assertEqual(scoring._prompt_audible_start(t), 130.0)
        self.assertEqual(exposure.of_question(t)["onset"], 130.0)
        t["plays"][0]["stopped_at"] = 130.1
        self.assertTrue(exposure.played(t))
        self.assertEqual(scoring._prompt_audible_start({**t, "protocol": "question-v1"}), None)

    def test_f07_a_commitment_without_a_play_is_unknown_to_the_ratings_too(self):
        r = qtrial(prompt_q2=55.3, cutoff_q2=55.0)["trial"]
        r["plays"] = [p for p in r["plays"] if p.get("clip") != "encouragement"]
        r["questions"][1]["candidates"] = [{"deadline": 55.0, "committed_at": 55.0}]
        self.assertIsNone(exposure.played(r))

    def test_f07_different_spoken_endings_are_reported(self):
        a = self.scored(qtrial(), {2: {"completion_onset": 60.0}})
        self.assertTrue(any("spoken ending at 60.000" in p for p in a.problems))

    def test_f08_a_compound_unit_is_first_said_at_its_last_part(self):
        r = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        for evidence in ([45.0], [60.0]):
            sh = qsheet({1: evidence})
            sh["units"][0]["parts"] = [[45.0], [60.0]]
            a = score(r, sh)
            self.assertEqual((a.initial_units, a.after_response_units), (0, 1), a.problems)


class ReviewR71Test(unittest.TestCase):
    """Regressions for reviews/CH5-001, round 2."""

    def q2(self, reviewed):
        r = qtrial(prompt_q2=55.3, cutoff_q2=55.0)
        r["trial"]["plays"][-1] = play(stopped_at=55.57)
        sh = scoring.check_sheet(qsheet({1: [45.0], 2: [60.0]}), adjudicator=True)
        a = scoring.score_attempt("Q01", r["trial"], {"adjudicated": sh}, r["upload"], reviewed=reviewed)
        q = a.answers[1]
        return q["units_first"], q["before_prompt"], q["after_prompt"], a.between_cutoff_and_sound

    def test_f01_an_unknown_time_leaves_the_answer_counts_blank(self):
        self.assertEqual(self.q2(None), (2, None, None, None))
        self.assertEqual(self.q2({2: {"prompt_status": "cut_short"}}), (2, None, None, None))
        self.assertEqual(self.q2({2: {"prompt_status": "cut_short", "prompt_onset": 55.57}}), (2, 1, 1, 0))

    def test_f02_speech_marked_outside_the_answer_does_not_end_its_silence(self):
        r = qtrial()
        for q in r["trial"]["questions"]:
            q.update(no_speech=True, end_route="answer_cap")
        sh = {"adjudicated": scoring.check_sheet(qsheet({}), adjudicator=True)}
        def silent(span):
            return scoring.score_attempt("Q01", r["trial"], sh, r["upload"], reviewed={2: {"speech_reviewed": True, "speech": [span]}}).no_speech
        self.assertTrue(silent([36.0, 38.0]))
        self.assertFalse(silent([42.0, 44.0]))

    def test_f03_after_is_blank_when_the_only_encouragement_followed_the_answer(self):
        a = score(qtrial(prompt_q2=55.3, cutoff_q2=55.0), qsheet({1: [47.0]}, onsets={"2": 54.0}))
        self.assertEqual((a.initial_units, a.after_response_units), (1, None))

    def test_f04_part_times_are_checked_in_a_silent_answer(self):
        r = qtrial()
        r["trial"]["questions"][0]["no_speech"] = True
        sh = qsheet({1: [85.0]})
        sh["units"][0]["parts"] = [[12.0], [85.0]]
        self.assertTrue(score(r, sh).needs_review)


if __name__ == "__main__":
    unittest.main()
