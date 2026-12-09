"""scoring.py and tools/export_results.py on a synthetic research-data root whose
results are worked out by hand (goal.md 13: expected unit/participant calculations
match fixtures; missing is not zero)."""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import scoring  # noqa: E402
import export_results  # noqa: E402

# The hand-worked fixtures below have one dialogue trial per condition and participant, so
# they run under the single-trial rule (the export's sensitivity analysis). The primary
# rule, both planned trials (min 2), is tested in StoryDraftScoringTest.
_PRIMARY_MIN = scoring.RULES["min_trials_per_condition"]["value"]


def setUpModule():
    scoring.RULES["min_trials_per_condition"]["value"] = 1


def tearDownModule():
    scoring.RULES["min_trials_per_condition"]["value"] = _PRIMARY_MIN


RECALL_ZERO, CAP = 100.0, 280.0
PROMPT = 130.0            # encouragement audible start, when one played


REC_START, REC_END, SR = 90.0, 290.0, 48000


def trial(tid, story, typ, th=None, *, terminal="COMPLETION_CANDIDATE", t_end=150.0, prompt=False, attempt="a001",
          prompt_at=PROMPT, flags=(), no_speech=False, gaps=(), segments=((REC_START, REC_END),), upload_complete=True,
          mark=None, faults=()):
    plays = [{"clip": "instruction", "audible_start_estimate": 98.0, "audible_end_estimate": RECALL_ZERO}]
    if prompt:
        plays.append({"clip": "encouragement", "audible_start_estimate": prompt_at, "audible_end_estimate": prompt_at + 6})
    term = {"reason": terminal, "t": t_end}
    if no_speech:
        term["no_speech"] = True
    return {"trial": {"trial_id": tid, "attempt_id": attempt, "story_id": story, "type": typ, "threshold_s": th,
                      "recall_zero": RECALL_ZERO, "cap_at": CAP, "terminal": term, "plays": plays,
                      "flags": [{"name": f, "t": 120.0} for f in flags], "faults": [{"kind": f, "t": 140.0} for f in faults],
                      **({"completion_mark_at": mark} if mark is not None else {})},
            "upload": {"sample_rate": SR, "recording_continuous": not gaps, "gaps": list(gaps),
                       "upload_complete": upload_complete,
                       "files": [{"file": f"microphone-seg{i:02d}.wav", "start_frame": int(a * SR), "samples": int((b - a) * SR)}
                                 for i, (a, b) in enumerate(segments)]}}


def sheet(scorer, credited_at, *, outcome=None, onset=None, story=None, deviations=()):
    """credited_at: {unit: evidence time}; other units not credited."""
    s = {"schema": scoring.SHEET_SCHEMA, "scorer_id": scorer, "story_id": story, "time_basis": scoring.TIME_BASIS,
         "units": [{"unit": u, "credited": u in credited_at, "evidence": [credited_at[u]] if u in credited_at else []}
                   for u in range(1, 8)],
         "completion_onset": onset}
    if outcome:
        s.update(role="adjudicator", outcome=outcome, deviations=list(deviations))
    return s


def units(n, t0=110.0):
    """n credited units, evidenced one second apart from t0."""
    return {u: t0 + u for u in range(1, n + 1)}


class Root:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp())

    def session(self, sid, plan, participant=None, kind="allocation"):
        d = self.dir / sid
        d.mkdir()
        rec = {"session_id": sid, "plan": plan, "plan_kind": kind}
        if participant:
            rec["participant_id"] = participant
        (d / "session.json").write_text(json.dumps(rec), encoding="utf-8")

    def attempt(self, sid, rec, sheets):
        t = rec["trial"]
        d = self.dir / sid / "trials" / t["trial_id"] / t["attempt_id"]
        (d / "scores").mkdir(parents=True)
        (d / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
        for name, s in sheets.items():
            (d / "scores" / f"{name}.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")


def plan(*dialogue):
    """Six dialogue trials (two per threshold, as given) and three reference trials."""
    out = [{"trial_id": f"d{i}", "story_id": f"S0{i}", "type": "dialogue", "threshold_s": th} for i, th in enumerate(dialogue, 1)]
    out += [{"trial_id": f"r{i}", "story_id": f"S0{6 + i}", "type": "reference"} for i in range(1, 4)]
    return out


def complete(n, onset=150.0, **kw):
    return {"adjudicated": sheet("ADJ", units(n), outcome="COMPLETE", onset=onset, **kw)}


THS = (0.5, 0.5, 1.0, 1.0, 2.0, 2.0)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def build(root: Root):
    """P1: 0.5 -> 4, 6; 1.0 -> 3, 5; 2.0 -> 6, 6.     means 5, 4, 6;   diffs +1, +2
    P2: 0.5 -> 5, missing; 1.0 -> 3, aborted; 2.0 -> timeout 5, unadjudicated.
                                                   means 5, 3, 5;   diffs +2, +2
    P3: 0.5 -> 2, 2; 1.0 -> unscorable, faulted; 2.0 -> 4, 4. means 2, -, 4; diffs -, -"""
    root.session("P1-S1", plan(*THS), participant="P1")
    for i, n in enumerate((4, 6, 3, 5, 6, 6), 1):
        root.attempt("P1-S1", trial(f"d{i}", f"S0{i}", "dialogue", THS[i - 1]), complete(n))
    root.session("P2-S1", plan(*THS), participant="P2")
    root.attempt("P2-S1", trial("d1", "S01", "dialogue", 0.5), complete(5))
    root.attempt("P2-S1", trial("d3", "S03", "dialogue", 1.0), complete(3))
    root.attempt("P2-S1", trial("d4", "S04", "dialogue", 1.0, terminal="ABORTED", t_end=120.0),
                 {"adjudicated": sheet("ADJ", {}, outcome="ABORTED")})
    root.attempt("P2-S1", trial("d5", "S05", "dialogue", 2.0, terminal="TIMEOUT", t_end=CAP),
                 {"adjudicated": sheet("ADJ", units(5, t0=200.0), outcome="TIMEOUT")})
    root.attempt("P2-S1", trial("d6", "S06", "dialogue", 2.0), {"S1": sheet("S1", units(4))})
    root.session("P3-S1", plan(*THS), participant="P3")
    for i, n in ((1, 2), (2, 2), (5, 4), (6, 4)):
        root.attempt("P3-S1", trial(f"d{i}", f"S0{i}", "dialogue", THS[i - 1]), complete(n))
    root.attempt("P3-S1", trial("d3", "S03", "dialogue", 1.0), {"adjudicated": sheet("ADJ", {}, outcome="UNSCORABLE")})
    root.attempt("P3-S1", trial("d4", "S04", "dialogue", 1.0, terminal="FAULT", t_end=105.0),
                 {"adjudicated": sheet("ADJ", {}, outcome="FAULT")})


class SheetTest(unittest.TestCase):
    def test_a_credited_unit_needs_evidence_and_all_seven_units_once(self):
        s = sheet("S1", units(2))
        self.assertEqual(scoring.check_sheet(s)["units"][0]["evidence"], [111.0])
        bad = json.loads(json.dumps(s)); bad["units"][0]["evidence"] = []
        with self.assertRaisesRegex(scoring.ScoringError, "needs an evidence time"):
            scoring.check_sheet(bad)
        bad = json.loads(json.dumps(s)); bad["units"] = bad["units"][:6]
        with self.assertRaisesRegex(scoring.ScoringError, "1..7"):
            scoring.check_sheet(bad)
        bad = json.loads(json.dumps(s)); bad["units"][2]["credited"] = "yes"
        with self.assertRaisesRegex(scoring.ScoringError, "true or false"):
            scoring.check_sheet(bad)
        with self.assertRaisesRegex(scoring.ScoringError, "outcome"):
            scoring.check_sheet(s, adjudicator=True)
        with self.assertRaisesRegex(scoring.ScoringError, "not a"):
            scoring.check_sheet({**s, "schema": "other"})

    def test_a_file_position_maps_to_the_audio_clock(self):
        self.assertAlmostEqual(scoring.file_to_clock(2.5, {"start_frame": 48000 * 100}, 48000), 102.5)


class IntervalTest(unittest.TestCase):
    def score(self, trial_rec, adj):
        return scoring.score_attempt("S", trial_rec["trial"], {"adjudicated": scoring.check_sheet(adj, adjudicator=True)},
                                     trial_rec.get("upload"))

    def test_only_recall_between_instruction_end_and_spoken_completion_counts(self):
        # unit 1 before the instruction ended (early speech), 2-4 inside, 5 after the onset.
        adj = sheet("ADJ", {1: 99.0, 2: 101.0, 3: 120.0, 4: 149.0, 5: 151.0}, outcome="COMPLETE", onset=150.0)
        a = self.score(trial("d1", "S01", "dialogue", 0.5, t_end=160.0), adj)
        self.assertEqual(a.interval, (RECALL_ZERO, 150.0, "completion"))
        self.assertEqual(a.full_units, 3)
        self.assertEqual(sum("no evidence inside the scored interval" in p for p in a.problems), 2)
        # The late completion mark (t_end 160) does not extend the interval.

    def test_initial_segment_and_after_response(self):
        adj = sheet("ADJ", {1: 110.0, 2: 125.0, 3: 131.0, 4: 140.0}, outcome="COMPLETE", onset=150.0)
        a = self.score(trial("d1", "S01", "dialogue", 0.5, prompt=True), adj)
        self.assertEqual((a.full_units, a.initial_units, a.after_response_units), (4, 2, 2))
        no_prompt = self.score(trial("d1", "S01", "dialogue", 0.5), adj)
        self.assertEqual((no_prompt.initial_units, no_prompt.after_response_units), (4, None))

    def test_a_timeout_ends_at_the_cap_and_a_stop_at_its_time(self):
        adj = sheet("ADJ", {1: 200.0, 2: 279.0, 3: 281.0}, outcome="TIMEOUT")
        a = self.score(trial("d1", "S01", "dialogue", 0.5, terminal="TIMEOUT", t_end=CAP), adj)
        self.assertEqual((a.interval[1], a.interval[2], a.full_units), (CAP, "cap", 2))
        stopped = self.score(trial("d1", "S01", "dialogue", 0.5, terminal="ABORTED", t_end=120.0),
                             sheet("ADJ", {1: 110.0}, outcome="ABORTED"))
        self.assertFalse(stopped.scored, "an aborted attempt is not a score")
        self.assertIsNone(stopped.full_units)

    def test_complete_needs_an_annotated_onset_and_the_right_story(self):
        a = self.score(trial("d1", "S01", "dialogue", 0.5), sheet("ADJ", units(3), outcome="COMPLETE"))
        self.assertFalse(a.scored)
        self.assertIn("without an annotated completion onset", a.problems[0])
        b = self.score(trial("d1", "S01", "dialogue", 0.5), sheet("ADJ", units(3), outcome="COMPLETE", onset=150.0, story="S02"))
        self.assertFalse(b.scored)
        self.assertIn("sheet is for story S02", b.problems[0])


class ReviewFindingsTest(unittest.TestCase):
    """M5-001 R45 findings, one or more cases each."""

    def score(self, trial_rec, adj):
        return scoring.score_attempt("S", trial_rec["trial"], {"adjudicated": scoring.check_sheet(adj, adjudicator=True)},
                                     trial_rec.get("upload"))

    def test_f01_file_positions_entered_without_conversion_need_review_not_a_zero(self):
        inverted = self.score(trial("d1", "S01", "dialogue", 0.5), sheet("ADJ", units(3), outcome="COMPLETE", onset=45.0))
        self.assertTrue(inverted.needs_review)
        self.assertFalse(inverted.scored)
        self.assertIn("outside the recording", inverted.problems[0])
        filepos = self.score(trial("d1", "S01", "dialogue", 0.5), sheet("ADJ", units(3, t0=10.0), outcome="COMPLETE", onset=148.0))
        self.assertTrue(filepos.needs_review)
        self.assertIsNone(filepos.full_units)
        # Inside the recording but before recall: the interval is inverted.
        early = self.score(trial("d1", "S01", "dialogue", 0.5), sheet("ADJ", units(2, t0=91.0), outcome="COMPLETE", onset=95.0))
        self.assertTrue(early.needs_review)
        self.assertIn("empty or inverted", early.problems[0])

    def test_f02_a_no_speech_timeout_follows_its_rule(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.attempt("P1-S1", trial("d3", "S03", "dialogue", 1.0), complete(4))
            root.attempt("P1-S1", trial("d4", "S04", "dialogue", 1.0, terminal="TIMEOUT", t_end=CAP, no_speech=True),
                         {"adjudicated": sheet("ADJ", {}, outcome="TIMEOUT")})
            attempts, plan_, kinds, _ = scoring.load_attempts(root.dir)
            r = scoring.participant_results(attempts, plan_, scoring.RULES, kinds)
            row = next(t for t in r["trials"] if t["trial_id"] == "d4")
            self.assertEqual((row["status"], row["full_units"]), ("TIMEOUT_NO_SPEECH", None))
            self.assertEqual(r["participants"]["P1"]["means"][1.0], 4.0, "not averaged in as 0")
            zero = json.loads(json.dumps(scoring.RULES)); zero["no_speech_timeout"]["value"] = "zero"
            r2 = scoring.participant_results(attempts, plan_, zero, kinds)
            self.assertEqual(r2["participants"]["P1"]["means"][1.0], 2.0, "under 'zero' it counts as 0")
            self.assertTrue(next(a for a in attempts if a.trial_id == "d4").no_speech)
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_f03_controller_flags_and_gaps_are_deviations_and_reach_the_export(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5, flags=["speech_overlaps_prompt"],
                                        gaps=[{"start_frame": 1, "frames": 10}]), complete(4))
            attempts, plan_, kinds, _ = scoring.load_attempts(root.dir)
            a = attempts[0]
            self.assertEqual(a.deviations, ["recording_not_continuous", "speech_overlaps_prompt"])
            self.assertTrue(any("not continuous" in p for p in a.problems))
            excl = json.loads(json.dumps(scoring.RULES)); excl["deviations"]["value"] = "exclude"
            r = scoring.participant_results(attempts, plan_, excl, kinds)
            self.assertEqual(next(t for t in r["trials"] if t["trial_id"] == "d1")["status"], "EXCLUDED_DEVIATION")
            out = export_results.export(root.dir)
            row = read_csv(out / "attempts.csv")[0]
            self.assertEqual((row["flags"], row["recording_continuous"], row["gaps"]), ("speech_overlaps_prompt", "False", "1"))
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_f04_the_outcome_must_fit_how_the_trial_ended(self):
        stopped = self.score(trial("d1", "S01", "dialogue", 0.5, terminal="ABORTED", t_end=120.0),
                             sheet("ADJ", units(3), outcome="TIMEOUT"))
        self.assertTrue(stopped.needs_review)
        self.assertIn("adjudicated TIMEOUT, but the trial ended ABORTED", stopped.problems[0])
        # COMPLETE on a trial that faulted at 140 with the onset annotated at 150 (also R45-F09 mut1).
        faulted = self.score(trial("d1", "S01", "dialogue", 0.5, terminal="FAULT", t_end=140.0),
                             sheet("ADJ", {1: 145.0}, outcome="COMPLETE", onset=150.0))
        self.assertTrue(faulted.needs_review)
        self.assertIn("ended at the fault", faulted.problems[0])
        # A completion said before the stop is fine, and the stop does not extend it.
        fine = self.score(trial("d1", "S01", "dialogue", 0.5, terminal="ABORTED", t_end=160.0),
                          sheet("ADJ", {1: 145.0}, outcome="COMPLETE", onset=150.0))
        self.assertEqual((fine.scored, fine.interval[2]), (True, "completion"))

    def test_f05_a_malformed_or_non_utf8_sheet_is_reported_and_the_export_completes(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5), complete(4))
            root.attempt("P1-S1", trial("d2", "S02", "dialogue", 0.5), complete(4))
            bad = sheet("S1", units(2)); bad["units"][1]["unit"] = "2"
            (root.dir / "P1-S1/trials/d1/a001/scores/S1.json").write_text(json.dumps(bad), encoding="utf-8")
            (root.dir / "P1-S1/trials/d2/a001/scores/S2.json").write_bytes(json.dumps({"note": "メモ"}, ensure_ascii=False).encode("cp932"))
            out = export_results.export(root.dir)
            s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(any("d1/a001/scores/S1.json: units must be" in p for p in s["problems"]))
            self.assertTrue(any("d2/a001/scores/S2.json: cannot be read" in p for p in s["problems"]))
            self.assertEqual(len(read_csv(out / "attempts.csv")), 2)
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_f06_after_response_is_not_applicable_when_the_prompt_came_after_the_recall(self):
        adj = sheet("ADJ", units(3), outcome="COMPLETE", onset=150.0)
        late = self.score(trial("d1", "S01", "dialogue", 0.5, prompt=True, prompt_at=152.0), adj)
        self.assertEqual((late.initial_units, late.after_response_units), (3, None))
        # R45-F09 mut2: a unit first evidenced exactly at the prompt's audible start is after it.
        at = self.score(trial("d1", "S01", "dialogue", 0.5, prompt=True), sheet("ADJ", {1: 120.0, 2: PROMPT}, outcome="COMPLETE", onset=150.0))
        self.assertEqual((at.initial_units, at.after_response_units), (1, 1))

    def test_f07_a_replacement_attempt_is_marked_and_follows_its_rule(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5, terminal="ABORTED", t_end=110.0),
                         {"adjudicated": sheet("ADJ", {}, outcome="ABORTED")})
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5, attempt="a005"), complete(5))
            attempts, plan_, kinds, _ = scoring.load_attempts(root.dir)
            row = next(t for t in scoring.participant_results(attempts, plan_, scoring.RULES, kinds)["trials"] if t["trial_id"] == "d1")
            self.assertEqual((row["status"], row["attempts"], row["replacement"], row["full_units"]), ("SCORED", 2, True, 5))
            excl = json.loads(json.dumps(scoring.RULES)); excl["replacements"]["value"] = "exclude"
            row = next(t for t in scoring.participant_results(attempts, plan_, excl, kinds)["trials"] if t["trial_id"] == "d1")
            self.assertEqual(row["status"], "EXCLUDED_REPLACEMENT")
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_f08_the_export_names_no_absolute_path_records_inputs_and_keeps_development_apart(self):
        root = Root()
        try:
            build(root)
            root.session("DEV-1", plan(*THS), kind="development")
            root.attempt("DEV-1", trial("d1", "S01", "dialogue", 0.5), complete(7))
            out = export_results.export(root.dir)
            text = (out / "summary.json").read_text(encoding="utf-8")
            s = json.loads(text)
            self.assertNotIn(str(root.dir.resolve()), text)
            self.assertNotIn(str(root.dir.resolve()).replace("\\", "\\\\"), text)
            self.assertEqual(s["data_root_name"], root.dir.name)
            self.assertEqual(s["participants"], {"study": 3, "other": 1})
            # These sessions have no protocol field: the free-recall design, reported apart (question-v1, 2026-12-09).
            self.assertEqual(s["group_differences_legacy"]["study"]["0.5-1.0"]["participants"], 3, "development session left out")
            self.assertEqual(s["group_differences_legacy"]["non_study"]["0.5-1.0"]["participants"], 1)
            self.assertEqual(s["group_differences"]["1.5-1.0"]["participants"], 0, "never pooled with question-v1")
            paths = {i["path"] for i in s["inputs"]}
            self.assertIn("P1-S1/trials/d1/a001/scores/adjudicated.json", paths)
            self.assertIn("P1-S1/session.json", paths)
            self.assertEqual(s["code"]["scoring.py"], scoring.code_digest())
            kinds = {r["participant"]: r["kind"] for r in read_csv(out / "participants.csv")}
            self.assertEqual(kinds["DEV-1"], "development")
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_f10_settings_are_validated_and_fixed_rules_are_not_settings(self):
        bad = json.loads(json.dumps(scoring.RULES)); bad["deviations"]["value"] = "exclude post_completion_prompt only"
        with self.assertRaisesRegex(scoring.ScoringError, "rule deviations"):
            scoring.participant_results([], {}, bad)
        self.assertEqual(set(scoring.RULES), {"deviations", "no_speech_timeout", "replacements", "controller_deviations",
                                              "min_trials_per_condition"})
        self.assertIn("initial_segment_end", scoring.FIXED_RULES)
        changed = json.loads(json.dumps(scoring.RULES)); changed["deviations"]["status"] = "edited text"
        self.assertEqual(scoring.rules_digest(changed), scoring.rules_digest(), "only applied values move the digest")


class FixVerificationFindingsTest(unittest.TestCase):
    """M5-001 R46 findings (round 2), one or more cases each."""

    def score(self, trial_rec, adj, rules=scoring.RULES, upload="from trial"):
        up = trial_rec.get("upload") if upload == "from trial" else upload
        return scoring.score_attempt("S", trial_rec["trial"], {"adjudicated": scoring.check_sheet(adj, adjudicator=True)}, up, rules)

    def test_r46_f01_a_sheet_must_declare_its_time_basis_and_an_onset_after_the_mark_is_checked(self):
        bare = sheet("S1", units(2)); del bare["time_basis"]
        with self.assertRaisesRegex(scoring.ScoringError, "time_basis"):
            scoring.check_sheet(bare)
        late = self.score(trial("d1", "S01", "dialogue", 0.5, mark=148.0), sheet("ADJ", units(2), outcome="COMPLETE", onset=150.0))
        self.assertTrue(late.needs_review)
        self.assertIn("after the researcher's completion mark", late.problems[0])
        ok = self.score(trial("d1", "S01", "dialogue", 0.5, mark=150.5), sheet("ADJ", units(2), outcome="COMPLETE", onset=150.0))
        self.assertTrue(ok.scored)

    def test_r46_f02_early_speech_is_not_a_deviation_unless_the_setting_says_so(self):
        rec = trial("d1", "S01", "dialogue", 0.5, flags=["early_speech", "speech_overlaps_prompt"])
        a = self.score(rec, sheet("ADJ", units(2), outcome="COMPLETE", onset=150.0))
        self.assertEqual(a.deviations, ["speech_overlaps_prompt"])
        self.assertEqual(a.flags, ["early_speech", "speech_overlaps_prompt"], "still exported as flags")
        all_ = json.loads(json.dumps(scoring.RULES)); all_["controller_deviations"]["value"] = "all"
        self.assertEqual(self.score(rec, sheet("ADJ", units(2), outcome="COMPLETE", onset=150.0), all_).deviations,
                         ["early_speech", "speech_overlaps_prompt"])

    def test_r46_f03_credited_units_on_a_no_speech_timeout_need_review(self):
        a = self.score(trial("d1", "S01", "dialogue", 0.5, terminal="TIMEOUT", t_end=CAP, no_speech=True),
                       sheet("ADJ", units(2, t0=200.0), outcome="TIMEOUT"))
        self.assertTrue(a.needs_review)
        self.assertIn("no speech detected, but units are credited", a.problems[0])

    def test_r46_f04_a_reload_recovery_is_a_fault_of_its_trial_and_makes_the_rerun_a_replacement(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            d = root.dir / "P1-S1" / "trials" / "d1" / "a001"
            d.mkdir(parents=True)
            rec = trial("d1", "S01", "dialogue", 0.5)
            (d / "trial.json").write_text(json.dumps({"trial": {"recovered_after_reload": True, "chunks_held": 3},
                                                      "upload": rec["upload"]}), encoding="utf-8")
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5, attempt="a002"), complete(5))
            attempts, plan_, kinds, _ = scoring.load_attempts(root.dir)
            rec_a = next(a for a in attempts if a.attempt_id == "a001")
            self.assertEqual((rec_a.trial_id, rec_a.terminal), ("d1", "FAULT"))
            self.assertIn("recovered_after_reload", rec_a.deviations)
            row = next(t for t in scoring.participant_results(attempts, plan_, scoring.RULES, kinds)["trials"] if t["trial_id"] == "d1")
            self.assertEqual((row["status"], row["replacement"]), ("SCORED", True))
            excl = json.loads(json.dumps(scoring.RULES)); excl["replacements"]["value"] = "exclude"
            row = next(t for t in scoring.participant_results(attempts, plan_, excl, kinds)["trials"] if t["trial_id"] == "d1")
            self.assertEqual(row["status"], "EXCLUDED_REPLACEMENT")
            # An earlier attempt that never finished (no terminal at all) still means the story was heard again.
            unfinished = trial("d2", "S02", "dialogue", 0.5)
            del unfinished["trial"]["terminal"]
            root.attempt("P1-S1", unfinished, {})
            root.attempt("P1-S1", trial("d2", "S02", "dialogue", 0.5, attempt="a002"), complete(4))
            attempts, plan_, kinds, _ = scoring.load_attempts(root.dir)
            row = next(t for t in scoring.participant_results(attempts, plan_, scoring.RULES, kinds)["trials"] if t["trial_id"] == "d2")
            self.assertEqual((row["status"], row["replacement"]), ("SCORED", True))
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_r46_f05_no_upload_record_needs_review_and_an_incomplete_upload_is_a_deviation(self):
        adj = sheet("ADJ", units(2), outcome="COMPLETE", onset=150.0)
        none = self.score(trial("d1", "S01", "dialogue", 0.5), adj, upload=None)
        self.assertTrue(none.needs_review)
        self.assertIn("no upload record", none.problems[0])
        part = self.score(trial("d1", "S01", "dialogue", 0.5, upload_complete=False), adj)
        self.assertTrue(part.scored)
        self.assertIn("upload_incomplete", part.deviations)
        self.assertTrue(any("upload incomplete" in p for p in part.problems))

    def test_r46_f06_times_in_any_recording_segment_count_and_times_in_a_gap_do_not(self):
        segs = ((REC_START, 120.0), (125.0, REC_END))
        gap = [{"start_frame": int(120 * SR), "frames": int(5 * SR)}]
        later = self.score(trial("d1", "S01", "dialogue", 0.5, segments=segs, gaps=gap),
                           sheet("ADJ", {1: 110.0, 2: 130.0}, outcome="COMPLETE", onset=150.0))
        self.assertEqual((later.scored, later.full_units), (True, 2), "the second segment is part of the recording")
        self.assertIn("recording_not_continuous", later.deviations)
        in_gap = self.score(trial("d1", "S01", "dialogue", 0.5, segments=segs, gaps=gap),
                            sheet("ADJ", {1: 122.0}, outcome="COMPLETE", onset=150.0))
        self.assertTrue(in_gap.needs_review, "nothing was recorded at 122 s")

    def test_r46_f06_f07_export_columns_and_the_reason_for_an_exclusion(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5, flags=["speech_overlaps_prompt"], mark=150.5,
                                        faults=["page_hidden"]), complete(4))
            root.attempt("P1-S1", trial("d2", "S02", "dialogue", 0.5, terminal="TIMEOUT", t_end=CAP, no_speech=True),
                         {"adjudicated": sheet("ADJ", {}, outcome="TIMEOUT")})
            excl = json.loads(json.dumps(scoring.RULES)); excl["deviations"]["value"] = "exclude"
            out = export_results.export(root.dir, rules=excl)
            rows = {r["trial_id"]: r for r in read_csv(out / "attempts.csv")}
            self.assertEqual((rows["d1"]["faults"], rows["d1"]["completion_mark_at"]), ("page_hidden", "150.5"))
            self.assertEqual(rows["d2"]["no_speech"], "True")
            planned = {r["trial_id"]: r for r in read_csv(out / "planned_trials.csv")}
            self.assertEqual((planned["d1"]["status"], planned["d1"]["deviations"]), ("EXCLUDED_DEVIATION", "speech_overlaps_prompt"))
            self.assertEqual(planned["d1"]["full_units"], "", "excluded: no value")
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)


class ParticipantTest(unittest.TestCase):
    def setUp(self):
        self.root = Root()
        build(self.root)
        attempts, plan_, self.kinds, self.problems = scoring.load_attempts(self.root.dir)
        self.res = scoring.participant_results(attempts, plan_, scoring.RULES, self.kinds)

    def results(self, rules=scoring.RULES):
        attempts, plan_, kinds, _ = scoring.load_attempts(self.root.dir)
        return scoring.participant_results(attempts, plan_, rules, kinds)

    def tearDown(self):
        shutil.rmtree(self.root.dir, ignore_errors=True)

    def test_condition_means_and_paired_differences_match_the_hand_calculation(self):
        p = self.res["participants"]
        self.assertEqual(p["P1"]["means"], {0.5: 5.0, 1.0: 4.0, 2.0: 6.0})
        self.assertEqual(p["P1"]["differences"], {"0.5-1.0": 1.0, "2.0-1.0": 2.0})
        self.assertEqual(p["P2"]["means"], {0.5: 5.0, 1.0: 3.0, 2.0: 5.0})
        self.assertEqual(p["P2"]["n_per_condition"], {0.5: 1, 1.0: 1, 2.0: 1})
        self.assertEqual(p["P3"]["means"], {0.5: 2.0, 1.0: None, 2.0: 4.0})
        self.assertEqual(p["P3"]["differences"], {"0.5-1.0": None, "2.0-1.0": None}, "no baseline: missing, not zero")

    def test_group_differences_with_t_intervals(self):
        g = self.res["group_legacy"]["study"]["0.5-1.0"]          # P1 +1, P2 +2; P3 missing (free-recall sessions)
        self.assertEqual((g["n"], g["mean"], g["participants_missing"]), (2, 1.5, 1))
        sd = math.sqrt(0.5)
        half = 12.706204736174703 * sd / math.sqrt(2)     # t(0.975, df 1)
        self.assertAlmostEqual(g["sd"], sd)
        self.assertAlmostEqual(g["ci_low"], 1.5 - half, places=6)
        self.assertAlmostEqual(g["ci_high"], 1.5 + half, places=6)
        self.assertEqual(self.res["group_legacy"]["study"]["2.0-1.0"]["mean"], 2.0)   # P1 +2, P2 +2
        self.assertEqual(self.res["group_legacy"]["study"]["2.0-1.0"]["sd"], 0.0)

    def test_every_planned_trial_has_a_status_and_none_is_a_zero(self):
        status = {(r["participant"], r["trial_id"]): (r["status"], r["full_units"]) for r in self.res["trials"]}
        self.assertEqual(len(status), 18, "six dialogue trials for each of three participants")
        self.assertEqual(status[("P2", "d2")], ("MISSING", None))
        self.assertEqual(status[("P2", "d4")], ("UNSCORED: ABORTED", None))
        self.assertEqual(status[("P2", "d5")], ("SCORED", 5), "a timeout is scored up to the cap")
        self.assertEqual(status[("P2", "d6")], ("UNSCORED: UNADJUDICATED", None))
        self.assertEqual(status[("P3", "d3")], ("UNSCORED: UNSCORABLE", None))
        self.assertEqual(status[("P3", "d4")], ("UNSCORED: FAULT", None))
        self.assertNotIn(0, [v for _, v in status.values()])

    def test_rules_are_recorded_and_change_the_result_when_changed(self):
        self.assertTrue(all("proposal" in r["status"] for r in scoring.RULES.values()))
        self.assertEqual(self.res["rules"]["deviations"], "include")
        strict = json.loads(json.dumps(scoring.RULES))
        strict["min_trials_per_condition"]["value"] = 2
        r2 = self.results(strict)
        self.assertIsNone(r2["participants"]["P2"]["means"][0.5], "one trial is not enough under the strict rule")
        self.assertNotEqual(r2["rules_digest"], self.res["rules_digest"])

    def test_two_scored_attempts_of_one_trial_are_flagged_not_averaged(self):
        self.root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5, attempt="a009"), complete(1))
        r = self.results()
        row = next(t for t in r["trials"] if t["participant"] == "P1" and t["trial_id"] == "d1")
        self.assertEqual(row["status"], "SEVERAL_SCORED_ATTEMPTS")
        self.assertEqual(r["participants"]["P1"]["means"][0.5], 6.0)

    def test_deviations_follow_the_rule(self):
        self.root.attempt("P3-S1", trial("d7", "S07", "dialogue", 1.0),
                          complete(3, deviations=["post_completion_prompt"]))
        p = json.loads((self.root.dir / "P3-S1" / "session.json").read_text())
        p["plan"].append({"trial_id": "d7", "story_id": "S07", "type": "dialogue", "threshold_s": 1.0})
        (self.root.dir / "P3-S1" / "session.json").write_text(json.dumps(p))
        self.assertEqual(self.results()["participants"]["P3"]["means"][1.0], 3.0)
        excl = json.loads(json.dumps(scoring.RULES)); excl["deviations"]["value"] = "exclude"
        r = self.results(excl)
        self.assertIsNone(r["participants"]["P3"]["means"][1.0])
        self.assertIn(("P3", "d7", "EXCLUDED_DEVIATION"), [(t["participant"], t["trial_id"], t["status"]) for t in r["trials"]])


class AgreementTest(unittest.TestCase):
    def test_kappa_matches_the_hand_calculation(self):
        # 10 units: both yes 4, both no 3, A yes B no 2, A no B yes 1.
        pairs = [(True, True)] * 4 + [(False, False)] * 3 + [(True, False)] * 2 + [(False, True)]
        r = scoring.agreement(pairs)
        po, pe = 0.7, 0.6 * 0.5 + 0.4 * 0.5
        self.assertEqual(r["agreement"], 0.7)
        self.assertAlmostEqual(r["kappa"], round((po - pe) / (1 - pe), 4))

    def test_double_scored_attempts_are_found(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS))
            a = sheet("S1", units(4)); b = sheet("S2", units(3))
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5), {"S1": a, "S2": b, **complete(4)})
            r = scoring.scorer_agreement(root.dir)
            self.assertEqual((r["double_scored_attempts"], r["units"], r["agreement"]), (1, 7, round(6 / 7, 4)))
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.root = Root()
        build(self.root)

    def tearDown(self):
        shutil.rmtree(self.root.dir, ignore_errors=True)

    def test_the_export_writes_every_table_and_leaves_missing_blank(self):
        out = export_results.export(self.root.dir)
        self.assertEqual(out.parent, self.root.dir.resolve() / "exports")
        for f in ("attempts.csv", "units.csv", "planned_trials.csv", "participants.csv", "summary.json"):
            self.assertTrue((out / f).is_file(), f)
        rows = read_csv(out / "planned_trials.csv")
        missing = next(r for r in rows if r["participant"] == "P2" and r["trial_id"] == "d2")
        self.assertEqual((missing["status"], missing["full_units"]), ("MISSING", ""))
        people = {r["participant"]: r for r in read_csv(out / "participants.csv")}
        self.assertEqual(people["P1"]["diff_0.5-1.0"], "1.0")
        self.assertEqual(people["P3"]["diff_0.5-1.0"], "")
        s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(s["group_differences_legacy"]["study"]["0.5-1.0"]["n"], 2)
        self.assertEqual(s["rules_digest"], scoring.rules_digest())
        self.assertTrue(any("not adjudicated" in p for p in s["problems"]))
        self.assertFalse(any(out.rglob("*.wav")), "summary tables only")

    def test_an_export_never_overwrites_or_lands_in_the_repository(self):
        out = export_results.export(self.root.dir, self.root.dir / "x")
        with self.assertRaises(FileExistsError):
            export_results.export(self.root.dir, out)
        with self.assertRaises(SystemExit):
            export_results.export(self.root.dir, ROOT / "exports-test")
        self.assertFalse((ROOT / "exports-test").exists())

    def test_reference_trials_get_offline_cuts_and_units_before_each(self):
        # r1: speech 101-103, pause 0.8 s, speech 103.8-106, then silence; units said at 102, 104.5, 105.
        ev = lambda k, t: {"kind": k, "event_time": t, "confirmed_time": t + 0.2}
        rec = trial("r1", "S07", "reference", terminal="COMPLETION_CANDIDATE", t_end=160.0)
        rec["trial"]["detector_events"] = [ev("speech_onset", 101), ev("speech_offset", 103), ev("speech_onset", 103.8),
                                           ev("speech_offset", 106)]
        rec["trial"]["timer"] = {"origin": "run_end", "lateness_budget_s": 0.05}
        self.root.attempt("P1-S1", rec, {"adjudicated": sheet("ADJ", {1: 102.0, 2: 104.5, 3: 105.0}, outcome="COMPLETE", onset=107.5)})
        out = export_results.export(self.root.dir)
        rows = [r for r in read_csv(out / "reference_cuts.csv") if r["trial_id"] == "r1"]
        got = {r["threshold_s"]: (r["cut"], r["no_cut"], r["credited_units_first_said_before_cut"]) for r in rows}
        self.assertEqual(got["0.5"], ("103.5", "False", "1"), "0.8 s pause qualifies at 0.5 s: one unit before")
        self.assertEqual(got["1.0"], ("107.0", "False", "3"), "the final silence: all three before")
        self.assertEqual(got["2.0"], ("", "True", "3"), "recall ended (107.5) before 108.0: no cut, all units")
        self.assertEqual(next(r for r in rows if r["threshold_s"] == "2.0")["reason"], "recall ended before the pause qualified")

    def test_an_unscored_reference_trial_is_cut_no_later_than_its_completion_mark(self):
        # R47-F01: marked complete at 110 s, not yet adjudicated; a pause after 110 must not be a cut.
        ev = lambda k, t: {"kind": k, "event_time": t, "confirmed_time": t + 0.2}
        rec = trial("r2", "S08", "reference", terminal="COMPLETION_CANDIDATE", t_end=110.0)
        rec["trial"]["detector_events"] = [ev("speech_onset", 101), ev("speech_offset", 109.8)]
        rec["trial"]["timer"] = {"origin": "run_end", "lateness_budget_s": 0.05}
        self.root.attempt("P1-S1", rec, {})
        out = export_results.export(self.root.dir)
        rows = {r["threshold_s"]: r for r in read_csv(out / "reference_cuts.csv") if r["trial_id"] == "r2"}
        self.assertEqual(rows["0.5"]["cut"], "", "109.8 + 0.5 = 110.3 is after the mark")
        self.assertEqual(rows["0.5"]["reason"], "recall ended before the pause qualified")

    def test_a_broken_sheet_is_reported_not_used(self):
        d = self.root.dir / "P1-S1" / "trials" / "d1" / "a001" / "scores"
        (d / "adjudicated.json").write_text('{"schema": "tanuki-score-1"', encoding="utf-8")
        attempts, _, _, problems = scoring.load_attempts(self.root.dir)
        self.assertTrue(any("P1-S1/d1/a001/scores/adjudicated.json" in p for p in problems))
        a = next(x for x in attempts if x.session_id == "P1-S1" and x.trial_id == "d1")
        self.assertFalse(a.scored)



class StoryDraftScoringTest(unittest.TestCase):
    """STORY_COMPLETION_AND_EVALUATION_DRAFT.md: corrections, unscorable units, per-unit set
    accounting, the primary missingness rule, the double-scored subset."""

    def adj(self, units_, onset=150.0):
        s = sheet("ADJ", {}, outcome="COMPLETE", onset=onset)
        for u in s["units"]:
            u.update(units_.get(u["unit"], {}))
        return scoring.check_sheet(s, adjudicator=True)

    def live(self, **kw):
        t = trial("d1", "S01", "dialogue", 1.0, prompt=True, prompt_at=PROMPT)
        t["trial"]["candidates"] = [{"deadline": 125.0, "committed_at": 125.01}]
        t["trial"].update(kw)
        return t

    def test_the_hand_worked_one_unit_checks(self):
        # Cutoff after the first answer (at 112): correct->incorrect, incorrect->correct, c->i->c.
        cases = {
            "correct->incorrect": ({"credited": False, "evidence": [111.0], "wrong": [115.0]}, (1, 0, 1, -1)),
            "incorrect->correct": ({"credited": True, "evidence": [115.0], "wrong": [111.0]}, (0, 1, 0, 1)),
            "c->i->c": ({"credited": True, "evidence": [111.0, 118.0], "wrong": [115.0]}, (1, 0, 0, 0)),
        }
        for name, (u, (prefix, gain, loss, net)) in cases.items():
            t = trial("r1", "S07", "reference")
            a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj({1: u})}, t["upload"])
            acc = scoring.set_accounting(a.unit_detail, 112.0)
            self.assertEqual((acc["prefix"], acc["retained"], acc["lost"], acc["net"]), (prefix, gain, loss, net), name)
        # c->i->c with the cutoff after the middle incorrect answer: gain 1, loss 0, net +1.
        t = trial("r1", "S07", "reference")
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj({1: cases["c->i->c"][0]})}, t["upload"])
        acc = scoring.set_accounting(a.unit_detail, 116.0)
        self.assertEqual((acc["retained"], acc["lost"], acc["net"]), (1, 0, 1))
        self.assertEqual(a.corrections, 2)

    def test_the_illustrative_live_example(self):
        # 3 units before the cutoff (125), 1 between cutoff and sound (130), 2 after, 1 never.
        times = {1: 110.0, 2: 112.0, 3: 120.0, 4: 127.0, 5: 135.0, 6: 140.0}
        adj = self.adj({u: {"credited": True, "evidence": [t]} for u, t in times.items()})
        adj["units"][0]["evidence"].append(141.0)                 # a repetition adds no information
        t = self.live()
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": adj}, t["upload"])
        self.assertEqual((a.full_units, a.prefix_units, a.retained_after_cutoff, a.lost_after_cutoff), (6, 3, 3, 0))
        self.assertEqual((a.between_cutoff_and_sound, a.after_response_units), (1, 2))
        self.assertEqual((a.live_cutoff, a.prompt_audible, a.repetitions), (125.0, PROMPT, 1))

    def test_no_prompt_measures_are_not_applicable_not_zero(self):
        t = trial("d1", "S01", "dialogue", 1.0)
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj({1: {"credited": True, "evidence": [110.0]}})},
                                  t["upload"])
        self.assertEqual(a.full_units, 1)
        for v in (a.live_cutoff, a.prefix_units, a.retained_after_cutoff, a.between_cutoff_and_sound, a.after_response_units):
            self.assertIsNone(v)

    def test_an_unscorable_unit_makes_the_attempt_incomplete_never_zero(self):
        t = trial("d1", "S01", "dialogue", 1.0)
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj({3: {"unscorable": True}})}, t["upload"])
        self.assertEqual(a.unscorable_units, [3])
        self.assertFalse(a.scored)
        self.assertTrue(any("unscorable" in p for p in a.problems))
        with self.assertRaises(scoring.ScoringError):
            self.adj({3: {"unscorable": True, "credited": True, "evidence": [110.0]}})
        with self.assertRaises(scoring.ScoringError):
            self.adj({3: {"wrong": ["x"]}})

    def test_reference_cuts_carry_gain_loss_and_net(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            t = trial("r1", "S07", "reference")
            # Speech 100.2-104, pause, resumes 106: the 0.5 s and 1.0 s rules cut at 104.5 / 105.0.
            t["trial"]["detector_events"] = [{"kind": "speech_onset", "event_time": 100.2}, {"kind": "speech_offset", "event_time": 104.0},
                                             {"kind": "speech_onset", "event_time": 106.0}, {"kind": "speech_offset", "event_time": 148.0}]
            s = sheet("ADJ", {1: 103.0, 2: 120.0}, outcome="COMPLETE", onset=150.0)
            s["units"][2].update(wrong=[103.5], evidence=[], credited=False)          # said wrong before the cut, never fixed
            root.attempt("P1-S1", t, {"adjudicated": s})
            attempts, *_ = scoring.load_attempts(root.dir)
            cuts = {c["threshold_s"]: c for c in attempts[0].reference_cuts}
            self.assertEqual(cuts[0.5]["cut"], 104.5)
            self.assertEqual((cuts[0.5]["prefix_units"], cuts[0.5]["retained"], cuts[0.5]["lost"], cuts[0.5]["net"]), (1, 1, 0, 1))
            self.assertEqual(cuts[2.0]["no_cut"], True)
            self.assertEqual((cuts[2.0]["retained"], cuts[2.0]["net"]), (0, 0))
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_primary_rule_needs_both_trials_and_the_export_adds_the_sensitivity_analysis(self):
        self.assertEqual(_PRIMARY_MIN, 2, "primary: both planned trials scorable")
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            for i, n in enumerate((4, 6, 3, 5, 6), 1):                 # d6 missing: 2.0 s has one trial
                root.attempt("P1-S1", trial(f"d{i}", f"S0{i}", "dialogue", THS[i - 1]), complete(n))
            primary = json.loads(json.dumps(scoring.RULES)); primary["min_trials_per_condition"]["value"] = 2
            attempts, plan_, kinds, _ = scoring.load_attempts(root.dir)
            r = scoring.participant_results(attempts, plan_, primary, kinds)
            self.assertEqual(r["participants"]["P1"]["means"], {0.5: 5.0, 1.0: 4.0, 2.0: None})
            out = export_results.export(root.dir, rules=primary)
            summ = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summ["group_differences_legacy"]["study"]["2.0-1.0"]["n"], 0)
            self.assertEqual(summ["group_differences_sensitivity_single_trial"]["group_legacy"]["study"]["2.0-1.0"]["mean"], 2.0)
            ann = read_csv(out / "annotations.csv")
            self.assertEqual(len(ann), 5 * 7, "one row per attempt, unit and sheet")
            self.assertEqual(ann[0]["trial_position"], "1")
            for col in ("prefix_units", "retained_after_cutoff", "repetitions", "unscorable_units"):
                self.assertIn(col, read_csv(out / "attempts.csv")[0])
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_double_scoring_subset_is_one_per_threshold_and_one_reference_rotating(self):
        p = {f"P{i:02d}": [{**t, "session_id": f"P{i:02d}-S1"} for t in plan(*THS)] for i in range(1, 13)}
        p["P01"].insert(0, {"trial_id": "practice", "story_id": "S99", "type": "reference", "practice": True,
                            "session_id": "P01-S1"})
        sub = scoring.double_scoring_subset(p)
        self.assertEqual(len(sub), 48, "four per participant: 48 for twelve")
        self.assertNotIn("practice", [r["trial_id"] for r in sub])
        self.assertEqual(len({r["trial_id"] for r in sub if r["threshold_s"] == 0.5}), 2, "rotates over both trials")
        self.assertEqual(sub, scoring.double_scoring_subset(p), "deterministic")
        # Adding participants never changes an earlier choice (R55-F05).
        few = scoring.double_scoring_subset({k: p[k] for k in ("P01", "P02")})
        self.assertEqual(few, [r for r in sub if r["participant"] in ("P01", "P02")])

    def test_the_subset_tool_adds_new_participants_and_never_redraws(self):
        import select_double_scoring
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.session("D1-S1", plan(*THS), participant="D1", kind="development")
            self.assertEqual(select_double_scoring.main(["--data-root", str(root.dir)]), 0)
            f = root.dir / "double_scoring_subset.json"
            first = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(first["participants"], ["P1"], "study sessions only")
            root.session("P2-S1", plan(*THS), participant="P2")
            select_double_scoring.main(["--data-root", str(root.dir)])
            second = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(second["trials"][:4], first["trials"], "earlier rows unchanged")
            self.assertEqual(second["participants"], ["P1", "P2"])
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_r55_rule_4_unresolved_pairs_and_inconsistent_credit(self):
        t = trial("r1", "S07", "reference")
        # Wrong then correct with no explicit correction: marked unresolved, earns 0 everywhere (F02).
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj(
            {1: {"credited": False, "evidence": [115.0], "wrong": [111.0], "unresolved": True}})}, t["upload"])
        self.assertFalse(a.needs_review, a.problems)
        self.assertEqual(scoring.set_accounting(a.unit_detail, 120.0)["prefix"], 0)
        self.assertEqual(scoring.set_accounting(a.unit_detail, 112.0)["prefix"], 0, "only the wrong one yet")
        with self.assertRaises(scoring.ScoringError):
            self.adj({1: {"credited": True, "evidence": [115.0], "wrong": [111.0], "unresolved": True}})
        with self.assertRaises(scoring.ScoringError):
            self.adj({1: {"credited": False, "evidence": [115.0], "unresolved": True}})
        # Credited although the last version is wrong (F03), and corrected but not credited.
        for u, why in (({"credited": True, "evidence": [111.0], "wrong": [115.0]}, "last version in the interval is wrong"),
                       ({"credited": False, "evidence": [115.0], "wrong": [111.0]}, "not credited")):
            a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj({1: u})}, t["upload"])
            self.assertTrue(a.needs_review)
            self.assertIn(why, a.problems[-1])
        # A wrong time outside the recording needs review too (F04).
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj(
            {1: {"credited": True, "evidence": [115.0], "wrong": [5.0]}})}, t["upload"])
        self.assertTrue(a.needs_review)

    def test_r56_the_export_keeps_unresolved_at_0_and_practice_has_no_reference_cuts(self):
        root = Root()
        try:
            p = plan(*THS)
            p.insert(0, {"trial_id": "practice", "story_id": "P00", "type": "reference", "practice": True})
            root.session("P1-S1", p, participant="P1")
            t = trial("d1", "S01", "dialogue", 0.5, prompt=True)
            t["trial"]["candidates"] = [{"deadline": 125.0, "committed_at": 125.01}]
            s = sheet("ADJ", {}, outcome="COMPLETE", onset=150.0)
            s["units"][0].update(credited=False, evidence=[120.0], wrong=[110.0], unresolved=True)
            root.attempt("P1-S1", t, {"adjudicated": s})
            root.attempt("P1-S1", trial("practice", "P00", "reference"), complete(2))
            out = export_results.export(root.dir)
            ann = [r for r in read_csv(out / "annotations.csv") if r["unit_id"] == "1" and r["story_id"] == "S01"]
            self.assertEqual((ann[0]["initial_credit"], ann[0]["final_credit"], ann[0]["unresolved"]), ("False", "False", "True"))
            self.assertIn("unresolved", read_csv(out / "units.csv")[0])
            self.assertEqual([r["trial_id"] for r in read_csv(out / "reference_cuts.csv")], [], "practice is unscored")
            # An unresolved unit whose wrong version lies after the completion onset needs review.
            s["units"][0].update(wrong=[155.0])
            a = scoring.score_attempt("P", t["trial"], {"adjudicated": scoring.check_sheet(s, adjudicator=True)}, t["upload"])
            self.assertTrue(a.needs_review)
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

    def test_r55_a_first_statement_exactly_at_the_cutoff_is_in_the_prefix_only(self):
        adj = self.adj({1: {"credited": True, "evidence": [125.0]}})
        t = self.live()
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": adj}, t["upload"])
        self.assertEqual((a.prefix_units, a.between_cutoff_and_sound), (1, 0))

    def test_r55_unscorable_trials_have_their_own_status(self):
        t = trial("d1", "S01", "dialogue", 0.5)
        a = scoring.score_attempt("P", t["trial"], {"adjudicated": self.adj({3: {"unscorable": True}})}, t["upload"])
        self.assertEqual(scoring._trial_status([a], scoring.RULES)[0], "INCOMPLETE_UNSCORABLE")

    def test_agreement_reports_the_table_and_trial_differences(self):
        root = Root()
        try:
            root.session("P1-S1", plan(*THS), participant="P1")
            root.attempt("P1-S1", trial("d1", "S01", "dialogue", 0.5),
                         {"A": sheet("A", units(4)), "B": sheet("B", units(2))})
            root.session("D1-S1", plan(*THS), participant="D1", kind="development")
            u = sheet("B", units(2)); u["units"][6]["unscorable"] = True
            root.attempt("D1-S1", trial("d1", "S01", "dialogue", 0.5), {"A": sheet("A", units(2)), "B": u})
            r = scoring.scorer_agreement(root.dir)
            self.assertEqual(r["table_2x2"], {"both_credited": 2, "first_only": 2, "second_only": 0, "neither": 3})
            self.assertEqual(r["trial_score_abs_difference"]["values"], [2])
            self.assertEqual(r["double_scored_attempts"], 1, "development sessions apart (R55-F09)")
            self.assertEqual((r["non_study"]["units"], r["non_study"]["units_unscorable_by_either"]), (6, 1))
        finally:
            shutil.rmtree(root.dir, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
