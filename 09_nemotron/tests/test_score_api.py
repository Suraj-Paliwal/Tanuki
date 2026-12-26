"""score_api.py (the scoring workspace) and its server routes (M5-003)."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import wave
import io
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import session_store  # noqa: E402
import score_api  # noqa: E402
import scoring  # noqa: E402
from session_store import SessionStore, StoreError, float_wav  # noqa: E402

SR = 48000
START = 90.0


def make_attempt(store: SessionStore, sid="P1-S1", tid="d1", aid="a001", story="S01", seconds=2.0, threshold=1.0):
    d = store.attempt_dir(sid, tid, aid)
    d.mkdir(parents=True)
    (store.root / sid / "session.json").write_text(json.dumps({"session_id": sid, "plan_kind": "allocation", "plan": [
        {"trial_id": tid, "story_id": story, "type": "dialogue", "threshold_s": threshold}]}), encoding="utf-8")
    x = (0.5 * np.sin(np.arange(int(seconds * SR)) * 0.05)).astype("<f4")
    (d / "microphone.wav").write_bytes(float_wav(x.tobytes(), SR))
    rec = {"trial": {"trial_id": tid, "attempt_id": aid, "story_id": story, "type": "dialogue", "threshold_s": threshold,
                     "recall_zero": START + 0.2, "cap_at": START + 180, "terminal": {"reason": "COMPLETION_CANDIDATE", "t": START + 1.9},
                     "completion_mark_at": START + 1.9, "plays": [], "flags": [], "faults": []},
           "upload": {"sample_rate": SR, "recording_continuous": True, "gaps": [], "upload_complete": True,
                      "files": [{"file": "microphone.wav", "start_frame": int(START * SR), "samples": len(x)}]}}
    (d / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
    return d, x


def sheet(scorer="S1", **kw):
    s = {"schema": scoring.SHEET_SCHEMA, "scorer_id": scorer, "story_id": "S01", "time_basis": scoring.TIME_BASIS,
         "units": [{"unit": u, "credited": u <= 2, "evidence": [START + 0.5 + u * 0.1] if u <= 2 else []} for u in range(1, 8)],
         "completion_onset": START + 1.5}
    s.update(kw)
    return s


class ScoreApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = SessionStore(self.tmp / "data")
        self.dir, self.x = make_attempt(self.store)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_list_is_blind_to_the_pause_condition(self):
        rows = score_api.list_attempts(self.store)["attempts"]
        self.assertEqual(len(rows), 1)
        self.assertNotIn("threshold_s", rows[0])
        self.assertNotIn("1.0", json.dumps(rows))
        view = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")
        self.assertNotIn("threshold_s", json.dumps(view))

    def test_the_view_has_the_story_units_markers_and_files_on_the_clock(self):
        v = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")
        self.assertEqual(len(v["units"]), 7)
        self.assertEqual(v["units"][0], json.loads((ROOT / "stimuli/source/texts.json").read_text(encoding="utf-8"))["stories"]["S01"]["units"][0])
        self.assertEqual(v["files"], [{"index": 0, "start": START, "duration": 2.0}])
        self.assertEqual(v["markers"]["recall_zero"], START + 0.2)
        self.assertEqual(v["time_basis"], "audio_clock")
        dev = score_api._units("dev-a")
        self.assertEqual(dev[0], "unit 1", "a development story has numbered placeholders")
        with self.assertRaises(StoreError):
            score_api.attempt_view(self.store, "P1-S1", "d1", "a999")
        with self.assertRaises(StoreError):
            score_api.attempt_view(self.store, "../x", "d1", "a001")

    def test_the_view_carries_a_transcript_when_there_is_one(self):
        self.assertIsNone(score_api.attempt_view(self.store, "P1-S1", "d1", "a001")["transcript"])
        (self.dir / "transcript.json").write_text(json.dumps({"schema": "tanuki-transcript-1", "status": "machine-draft",
            "engine": {"model": "m"}, "segments": [{"start": 90.5, "end": 91.0, "text": "<b>火曜日</b>"}]}), encoding="utf-8")
        t = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")["transcript"]
        self.assertEqual((t["status"], t["segments"][0]["start"], t["segments"][0]["text"]), ("machine-draft", 90.5, "<b>火曜日</b>"))
        (self.dir / "transcript.json").write_text('{"status": "machine-draft", "segments": [{"start": NaN, "end": Infinity, "text": "a"}]}', encoding="utf-8")
        t = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")["transcript"]
        self.assertEqual((t["segments"][0]["start"], t["segments"][0]["end"]), (None, None), "R52-F03: never non-finite JSON")
        json.dumps(t, allow_nan=False)
        for bad in ("{broken", "[]", "null", '"text"', '{"engine": "m", "segments": [{"start": "x"}]}'):
            (self.dir / "transcript.json").write_text(bad, encoding="utf-8")
            t = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")["transcript"]      # R51-F03: never raises
            self.assertIn(t["status"], ("unreadable", "None"), bad)

    def test_audio_is_served_as_16_bit_pcm_and_the_source_is_unchanged(self):
        before = (self.dir / "microphone.wav").read_bytes()
        body = score_api.audio_pcm16(self.store, "P1-S1", "d1", "a001", 0)
        with wave.open(io.BytesIO(body)) as w:
            self.assertEqual((w.getsampwidth(), w.getframerate(), w.getnframes()), (2, SR, len(self.x)))
            y = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2") / 32767
        self.assertLess(np.abs(y - self.x).max(), 1e-4)
        self.assertEqual((self.dir / "microphone.wav").read_bytes(), before)
        with self.assertRaises(StoreError):
            score_api.audio_pcm16(self.store, "P1-S1", "d1", "a001", 1)

    def test_a_sheet_is_checked_saved_versioned_and_scored(self):
        r = score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet())
        self.assertEqual(r["saved"], "S1.json")
        self.assertIsNone(r["outcome"], "an independent sheet is not an adjudication")
        adj = sheet("A1", outcome="COMPLETE", deviations=[], role="adjudicator")
        r = score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "adjudicated", adj)
        self.assertEqual((r["outcome"], r["scored"], r["full_units"]), ("COMPLETE", True, 2))
        v = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")["sheet_versions"]["S1"]
        score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(note="second look"), replaces=v)
        self.assertEqual(len(list((self.dir / "scores" / "history").glob("S1-*.json"))), 1, "the earlier sheet is kept")
        self.assertEqual(json.loads((self.dir / "scores" / "S1.json").read_text(encoding="utf-8"))["note"], "second look")
        self.assertEqual(score_api.list_attempts(self.store)["attempts"][0]["scorers"], ["S1"])

    def test_bad_sheets_are_refused_and_nothing_is_written(self):
        cases = [("S2", sheet("S1")), ("S1", sheet(story_id="S02")), ("S1", {**sheet(), "time_basis": "file"}),
                 ("../S1", sheet("../S1")), ("adjudicated", sheet("A1"))]   # the last has no outcome
        for name, s in cases:
            with self.subTest(name=name), self.assertRaises(StoreError):
                score_api.save_sheet(self.store, "P1-S1", "d1", "a001", name, s)
        self.assertFalse((self.dir / "scores").exists() and any((self.dir / "scores").glob("*.json")))


class ReviewFindingsTest(unittest.TestCase):
    """M5-003 R48 findings."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = SessionStore(self.tmp / "data")
        self.dir, self.x = make_attempt(self.store)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_f02_names_that_differ_only_in_case_never_replace_each_other(self):
        score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "adjudicated",
                             sheet("A1", outcome="COMPLETE", deviations=[], role="adjudicator"))
        score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet("S1"))
        for name in ("Adjudicated", "ADJUDICATED", "s1"):
            with self.subTest(name=name), self.assertRaises(StoreError) as e:
                score_api.save_sheet(self.store, "P1-S1", "d1", "a001", name, sheet(name))
            if name == "s1":
                # The case-clash guard itself, not the version check behind it (R50-F02).
                self.assertEqual(e.exception.status, 409)
                self.assertIn('type exactly "S1"', str(e.exception))
        self.assertEqual(sorted(f.name for f in (self.dir / "scores").glob("*.json")), ["S1.json", "adjudicated.json"])
        self.assertEqual(score_api.list_attempts(self.store)["attempts"][0]["outcome"], "COMPLETE")

    def test_r49_f01_a_saved_sheet_is_never_replaced_without_its_version(self):
        first = score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(note="units 1 and 2"))
        with self.assertRaises(StoreError) as e:        # a fresh form typed under an existing name
            score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(note="only unit 6"))
        self.assertEqual(e.exception.status, 409)
        self.assertIn("did not open", str(e.exception))
        with self.assertRaises(StoreError):             # a stale version (another tab saved meanwhile)
            score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(), replaces="0" * 64)
        self.assertEqual(json.loads((self.dir / "scores" / "S1.json").read_text(encoding="utf-8"))["note"], "units 1 and 2")
        view = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")
        self.assertEqual(view["sheet_versions"]["S1"], first["version"])
        second = score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(note="replaced on purpose"),
                                      replaces=first["version"])
        self.assertNotEqual(second["version"], first["version"])
        with self.assertRaises(StoreError):             # a version for a sheet that does not exist
            score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S2", sheet("S2"), replaces=first["version"])

    def test_r49_f02_adjudicated_in_any_case_is_refused_even_with_no_adjudication_yet(self):
        for name in ("Adjudicated", "ADJUDICATED", "adjudicateD"):
            with self.subTest(name=name), self.assertRaises(StoreError):
                score_api.save_sheet(self.store, "P1-S1", "d1", "a001", name, sheet(name))
        self.assertFalse((self.dir / "scores").exists() and any((self.dir / "scores").glob("*.json")))

    def test_an_id_with_a_trailing_newline_is_refused(self):
        from session_store import safe_id
        with self.assertRaises(StoreError):
            safe_id("S1\n", "scorer id")
        with self.assertRaises(StoreError):
            score_api.attempt_view(self.store, "P1-S1\n", "d1", "a001")

    def test_f04_the_current_sheet_is_replaced_only_after_the_new_one_is_written(self):
        v = score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(note="first"))["version"]
        import session_store as mod                # save_versioned writes both kinds of sheet
        real = mod.os.fsync
        mod.os.fsync = lambda fd: (_ for _ in ()).throw(OSError("disk full"))
        try:
            with self.assertRaises(OSError):
                score_api.save_sheet(self.store, "P1-S1", "d1", "a001", "S1", sheet(note="second"), replaces=v)
        finally:
            mod.os.fsync = real
        self.assertEqual(json.loads((self.dir / "scores" / "S1.json").read_text(encoding="utf-8"))["note"], "first")

    def test_f05_a_record_without_a_trial_is_a_problem_not_a_failed_request(self):
        d = self.store.attempt_dir("P1-S1", "d2", "a002")
        d.mkdir(parents=True)
        (d / "trial.json").write_text(json.dumps({"trial": None, "upload": {}}), encoding="utf-8")
        out = score_api.list_attempts(self.store)
        self.assertEqual(len(out["attempts"]), 1)
        self.assertTrue(any("d2/a002/trial.json: no trial record" in p for p in out["problems"]))
        with self.assertRaises(StoreError) as e:
            score_api.attempt_view(self.store, "P1-S1", "d2", "a002")
        self.assertEqual(e.exception.status, 409)
        (d / "trial.json").write_text("{not json", encoding="utf-8")
        with self.assertRaises(StoreError):
            score_api.save_sheet(self.store, "P1-S1", "d2", "a002", "S1", sheet())

    def test_f06_the_list_separates_how_it_ended_the_recording_and_the_scoring(self):
        row = score_api.list_attempts(self.store)["attempts"][0]
        self.assertEqual((row["terminal"], row["upload_ok"], row["outcome"]), ("COMPLETION_CANDIDATE", True, None))
        rec = json.loads((self.dir / "trial.json").read_text(encoding="utf-8"))
        rec["upload"]["upload_complete"] = False
        (self.dir / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
        self.assertFalse(score_api.list_attempts(self.store)["attempts"][0]["upload_ok"])
        self.assertIs(score_api.attempt_view(self.store, "P1-S1", "d1", "a001")["upload_complete"], False)

    def test_f07_several_segment_files_are_served_and_placed_on_the_clock(self):
        rec = json.loads((self.dir / "trial.json").read_text(encoding="utf-8"))
        half = len(self.x) // 2
        (self.dir / "microphone-seg00.wav").write_bytes(float_wav(self.x[:half].tobytes(), SR))
        (self.dir / "microphone-seg01.wav").write_bytes(float_wav(self.x[half:].tobytes(), SR))
        rec["upload"]["files"] = [{"file": "microphone-seg00.wav", "start_frame": int(START * SR), "samples": half},
                                  {"file": "microphone-seg01.wav", "start_frame": int((START + 3) * SR), "samples": len(self.x) - half}]
        rec["upload"]["recording_continuous"] = False
        (self.dir / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
        v = score_api.attempt_view(self.store, "P1-S1", "d1", "a001")
        self.assertEqual([f["start"] for f in v["files"]], [START, START + 3])
        with wave.open(io.BytesIO(score_api.audio_pcm16(self.store, "P1-S1", "d1", "a001", 1))) as w:
            self.assertEqual(w.getnframes(), len(self.x) - half)


class ListeningCopyTest(unittest.TestCase):
    """A quiet recording (no automatic gain on the iPad) is amplified for listening only."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = SessionStore(self.tmp / "data")
        d = self.store.attempt_dir("P1-S1", "d1", "a001")
        d.mkdir(parents=True)
        (self.store.root / "P1-S1" / "session.json").write_text('{"session_id": "P1-S1", "plan": []}', encoding="utf-8")
        self.x = (10 ** (-50 / 20) * np.sin(np.arange(SR) * 0.05)).astype("<f4")          # peaks at -50 dBFS
        (d / "microphone.wav").write_bytes(float_wav(self.x.tobytes(), SR))
        (d / "trial.json").write_text(json.dumps({"trial": {}, "upload": {"sample_rate": SR, "files": [
            {"file": "microphone.wav", "start_frame": 0, "samples": len(self.x)}]}}), encoding="utf-8")
        self.raw = (d / "microphone.wav").read_bytes()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def peak(self, body):
        with wave.open(io.BytesIO(body)) as w:
            y = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        return 20 * np.log10(np.max(np.abs(y)) / 32768)

    def test_auto_brings_quiet_speech_up_and_leaves_the_recording_alone(self):
        body, g = score_api.listening_copy(self.store, "P1-S1", "d1", "a001", 0, "auto")
        self.assertAlmostEqual(g, 44.0, delta=0.2)
        self.assertAlmostEqual(self.peak(body), -6.0, delta=0.3)
        body0, g0 = score_api.listening_copy(self.store, "P1-S1", "d1", "a001", 0, None)
        self.assertEqual(g0, 0.0)
        self.assertAlmostEqual(self.peak(body0), -50.0, delta=0.3)
        self.assertAlmostEqual(self.peak(score_api.listening_copy(self.store, "P1-S1", "d1", "a001", 0, 24)[0]), -26.0, delta=0.3)
        with self.assertRaises(StoreError):
            score_api.listening_copy(self.store, "P1-S1", "d1", "a001", 0, 60)
        self.assertEqual((self.store.attempt_dir("P1-S1", "d1", "a001") / "microphone.wav").read_bytes(), self.raw)


class ListeningWindowTest(unittest.TestCase):
    """R66-F05, F06: the automatic level is set by the voice inside the answer, not by the Tanuki's
    clips (an encouragement inside the answer, a question outside it), and those louder clips are
    softly limited, never hard-clipped; samples and times are unchanged."""

    def test_the_voice_sets_the_level_and_the_tanuki_is_limited(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            store = SessionStore(tmp / "data")
            d = store.attempt_dir("P1-S1", "d1", "a001")
            d.mkdir(parents=True)
            (store.root / "P1-S1" / "session.json").write_text('{"session_id": "P1-S1", "plan": []}', encoding="utf-8")
            start = 100.0                                    # the file starts at clock 100 s
            n = int(10 * SR)
            t = np.arange(n) / SR
            x = np.zeros(n, dtype="<f4")
            tone = lambda db, a, b: np.where((t >= a) & (t < b), 10 ** (db / 20) * np.sqrt(2) * np.sin(2 * np.pi * 300 * t), 0)  # noqa: E731
            x += tone(-30, 0.0, 2.0)                         # the question, outside the answer: loud
            x += tone(-56, 3.0, 5.0)                         # the voice, inside the answer: quiet
            x += tone(-46, 6.0, 7.0)                         # an encouragement inside the answer: loud
            x = x.astype("<f4")
            (d / "microphone.wav").write_bytes(float_wav(x.tobytes(), SR))
            rec = {"trial": {"protocol": "question-v1", "questions": [
                       {"index": 1, "status": "answered", "answer_zero": start + 2.5, "ended_at": start + 9.0}],
                   "plays": [{"clip": "question", "audible_start_estimate": start, "audible_end_estimate": start + 2.0},
                             {"clip": "encouragement", "audible_start_estimate": start + 6.0, "audible_end_estimate": start + 7.0}]},
                   "upload": {"sample_rate": SR, "files": [{"file": "microphone.wav", "start_frame": int(start * SR), "samples": n}]}}
            (d / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
            raw = (d / "microphone.wav").read_bytes()
            body, g = score_api.listening_copy(store, "P1-S1", "d1", "a001", 0, "auto")
            # The encouragement with no recorded end (the story stopped during it): still left out (R67-F02).
            rec2 = json.loads(json.dumps(rec))
            rec2["trial"]["plays"][1].pop("audible_end_estimate")
            rec2["trial"]["terminal"] = {"reason": "ABORTED", "t": start + 7.0}
            (d / "trial.json").write_text(json.dumps(rec2), encoding="utf-8")
            self.assertAlmostEqual(score_api.listening_copy(store, "P1-S1", "d1", "a001", 0, "auto")[1], g, delta=0.3)
            (d / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
            self.assertAlmostEqual(g, -6.0 - (-56.0 + 3.0103), delta=0.3,
                                   msg="set by the voice's peak, not by the encouragement or the question")
            with wave.open(io.BytesIO(body)) as w:
                y = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
            self.assertEqual(len(y), n, "every sample kept: times unchanged")
            self.assertLess(np.mean(np.abs(y) >= 32767), 0.001, "the louder clips are not driven to full scale")
            voice = y[int(3.5 * SR):int(4.5 * SR)].astype(float) / 32768
            self.assertAlmostEqual(20 * np.log10(np.max(np.abs(voice))), -6.0, delta=0.5, msg="the voice is lifted to the target")
            self.assertEqual((d / "microphone.wav").read_bytes(), raw)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ScoreRoutesTest(unittest.TestCase):
    def setUp(self):
        import test_experiment_server as tes
        self.t = tes.ServerTest("test_unknown_host_and_foreign_origin_are_refused")
        self.t.setUp()
        self.store = self.t.httpd.RequestHandlerClass.cfg["store"]
        make_attempt(self.store)

    def tearDown(self):
        self.t.tearDown()

    def test_every_scoring_route_needs_the_operator(self):
        q = "session_id=P1-S1&trial_id=d1&attempt_id=a001"
        for path in ("/api/op/score/attempts", f"/api/op/score/attempt?{q}", f"/api/op/score/audio?{q}&file=0"):
            with self.subTest(path=path):
                self.assertEqual(self.t.req("GET", path)[0], 403)
                self.assertEqual(self.t.req("GET", path, op="OP")[0], 200)
        body = {"session_id": "P1-S1", "trial_id": "d1", "attempt_id": "a001", "name": "S1", "sheet": sheet()}
        self.assertEqual(self.t.req("POST", "/api/op/score/sheet", body)[0], 403)
        st, out = self.t.req("POST", "/api/op/score/sheet", body, op="OP")
        self.assertEqual((st, out["saved"]), (200, "S1.json"))
        st, out = self.t.req("POST", "/api/op/score/sheet", {**body, "name": "S9"}, op="OP")
        self.assertEqual(st, 400)
        self.assertEqual(self.t.req("GET", f"/api/op/score/audio?{q}&file=x", op="OP")[0], 400)
        self.assertEqual(self.t.req("GET", f"/api/op/score/audio?{q}&file=0&gain=auto", op="OP")[0], 200)
        self.assertEqual(self.t.req("GET", f"/api/op/score/audio?{q}&file=0&gain=99", op="OP")[0], 400)
        self.assertEqual(self.t.req("GET", "/api/op/score/attempt?session_id=..&trial_id=d1&attempt_id=a001", op="OP")[0], 400)
        # Not with the iPad capability, nor from a foreign origin (goal.md 9; R48-F07).
        cap = self.t.session("S9")
        for path in ("/api/op/score/attempts", f"/api/op/score/attempt?{q}", f"/api/op/score/audio?{q}&file=0"):
            self.assertEqual(self.t.req("GET", path, cap=cap)[0], 403)
        self.assertEqual(self.t.req("POST", "/api/op/score/sheet", body, cap=cap)[0], 403)
        self.assertEqual(self.t.req("POST", "/api/op/score/sheet", body, op="OP", origin="https://evil.example")[0], 403)
        self.assertEqual(self.t.req("POST", "/api/op/score/sheet", body, op="OP", origin=None)[0], 403)
        st, page = self.t.req("GET", "/experiment/score.html")
        self.assertEqual(st, 200)
        self.assertIn(b"Tanuki scoring", page)


if __name__ == "__main__":
    unittest.main()
