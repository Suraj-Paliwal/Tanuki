"""transcribe.py: draft transcripts on the audio clock, never over a corrected one (M5)."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import transcribe as tr  # noqa: E402
from session_store import float_wav  # noqa: E402

SR = 48000


def attempt(tmp: Path, parts=((100.0, 2.0),)) -> Path:
    d = tmp / "S1" / "trials" / "t1" / "a001"
    d.mkdir(parents=True)
    files = []
    for i, (start, dur) in enumerate(parts):
        x = (0.3 * np.sin(np.arange(int(dur * SR)) * 0.03)).astype("<f4")
        name = f"microphone-seg{i:02d}.wav"
        (d / name).write_bytes(float_wav(x.tobytes(), SR))
        files.append({"file": name, "start_frame": int(start * SR), "samples": len(x)})
    (d / "trial.json").write_text(json.dumps({"trial": {"trial_id": "t1"}, "upload": {"sample_rate": SR, "files": files}}),
                                  encoding="utf-8")
    return d


def fake_runner(calls):
    def run(wav16: Path, prefix: Path):
        with wave.open(str(wav16)) as w:
            calls.append((w.getframerate(), w.getsampwidth(), w.getnchannels(), w.getnframes()))
        return [{"start": 0.5, "end": 1.0, "text": f"part {len(calls) - 1}"}]
    return run


class TranscribeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_segments_are_placed_on_the_audio_clock_per_recording_file(self):
        d = attempt(self.tmp, ((100.0, 2.0), (105.0, 1.0)))
        before = (d / "microphone-seg00.wav").read_bytes()
        calls = []
        r = tr.transcribe_attempt(d, runner=fake_runner(calls))
        self.assertEqual((r["status"], r["segments"]), ("written", 2))
        self.assertEqual(calls, [(16000, 2, 1, 32000), (16000, 2, 1, 16000)], "16 kHz 16-bit mono per file")
        doc = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["status"], "machine-draft")
        self.assertEqual(doc["time_basis"], "audio_clock")
        self.assertEqual([(s["start"], s["end"], s["file"]) for s in doc["segments"]], [(100.5, 101.0, 0), (105.5, 106.0, 1)])
        self.assertEqual((d / "microphone-seg00.wav").read_bytes(), before, "the recording is never changed")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["microphone-seg00.wav", "microphone-seg01.wav", "transcript.json", "trial.json"])

    def test_a_corrected_transcript_is_never_overwritten_and_a_draft_only_on_request(self):
        d = attempt(self.tmp)
        tr.transcribe_attempt(d, runner=fake_runner([]))
        self.assertEqual(tr.transcribe_attempt(d, runner=fake_runner([]))["status"], "skipped: draft exists")
        r = tr.transcribe_attempt(d, overwrite_drafts=True, runner=fake_runner([]))
        self.assertEqual(r["status"], "written")
        self.assertEqual(len(list((d / "transcript-history").glob("*.json"))), 1)
        doc = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
        doc["status"] = "corrected"
        (d / "transcript.json").write_text(json.dumps(doc), encoding="utf-8")
        r = tr.transcribe_attempt(d, overwrite_drafts=True, runner=fake_runner([]))
        self.assertEqual(r["status"], "skipped: corrected by a person")
        self.assertEqual(json.loads((d / "transcript.json").read_text(encoding="utf-8"))["status"], "corrected")

    def test_a_bad_file_name_in_the_record_is_refused(self):
        d = attempt(self.tmp)
        rec = json.loads((d / "trial.json").read_text(encoding="utf-8"))
        rec["upload"]["files"][0]["file"] = "../../session.json"
        (d / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
        with self.assertRaises(tr.TranscribeError):
            tr.transcribe_attempt(d, runner=fake_runner([]))
        self.assertFalse((d / "transcript.json").exists())

    def test_work_files_stay_inside_the_attempt_folder_and_are_swept(self):
        d = attempt(self.tmp)
        seen = []
        def runner(wav16, prefix):
            seen.append(wav16.parent)
            return []
        tr.transcribe_attempt(d, runner=runner)
        self.assertEqual(seen[0].parent, d, "R51-F04: inside the research-data root")
        self.assertTrue(seen[0].name.startswith(tr.WORK_PREFIX))
        self.assertFalse(seen[0].exists())
        stale = d / (tr.WORK_PREFIX + "killed")
        stale.mkdir()
        (stale / "part0.wav").write_bytes(b"x")
        tr.transcribe_attempt(d, overwrite_drafts=True, runner=runner)
        self.assertFalse(stale.exists(), "a work folder left by a killed run is swept")

    def test_a_correction_saved_while_the_engine_runs_is_kept(self):
        d = attempt(self.tmp)
        tr.transcribe_attempt(d, runner=fake_runner([]))
        def runner(wav16, prefix):
            doc = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
            doc["status"] = "corrected"
            (d / "transcript.json").write_text(json.dumps(doc), encoding="utf-8")
            return [{"start": 0, "end": 1, "text": "new"}]
        r = tr.transcribe_attempt(d, overwrite_drafts=True, runner=runner)
        self.assertEqual(r["status"], "skipped: the transcript changed while the engine ran")
        self.assertEqual(json.loads((d / "transcript.json").read_text(encoding="utf-8"))["status"], "corrected")
        self.assertFalse(list(d.glob(".transcript.json.*.partial")))

    def test_a_failed_final_replace_leaves_no_draft_text_behind(self):
        d = attempt(self.tmp)
        real = tr.os.replace
        tr.os.replace = lambda a, b: (_ for _ in ()).throw(PermissionError("locked"))
        try:
            with self.assertRaises(PermissionError):
                tr.transcribe_attempt(d, runner=fake_runner([]))
        finally:
            tr.os.replace = real
        self.assertEqual(list(d.glob(".transcript.json.*.partial")), [])
        (d / ".transcript.json.1.ab.partial").write_text("old draft text", encoding="utf-8")
        tr.transcribe_attempt(d, runner=fake_runner([]))
        self.assertEqual(list(d.glob(".transcript.json.*.partial")), [], "a stray one is swept")

    def test_malformed_records_are_refused_one_by_one(self):
        for bad in ({"upload": {"files": ["microphone.wav"]}}, {"upload": {"sample_rate": "48000", "files": []}},
                    {"upload": {"files": [{"file": "m.wav", "start_frame": "0"}]}}, []):
            d = self.tmp / "x"
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir()
            (d / "trial.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.subTest(bad=bad), self.assertRaises(tr.TranscribeError):
                tr.transcribe_attempt(d, runner=fake_runner([]))
        d = attempt(self.tmp)
        (d / "transcript.json").write_text("[]", encoding="utf-8")
        self.assertEqual(tr.transcribe_attempt(d, runner=fake_runner([]))["status"], "skipped: an unreadable transcript exists")

    def test_main_finds_a_session_and_survives_a_bad_attempt(self):
        good = attempt(self.tmp)                                          # S1/trials/t1/a001
        bad = self.tmp / "S2" / "trials" / "t1" / "a001"
        bad.mkdir(parents=True)
        (bad / "trial.json").write_text(json.dumps({"upload": {"files": "oops"}}), encoding="utf-8")
        import io, contextlib
        runner = fake_runner([])
        runner.language = "ja"
        real_engine, real_make = tr.engine, tr.make_runner
        tr.engine = lambda verify=False: {"exe": None, "model": None, "exe_sha256": "e", "model_sha256": "m"}
        tr.make_runner = lambda eng, language="ja", threads=None: runner
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(tr.main(["--data-root", str(self.tmp), "--session", "S1"]), 0)
            self.assertIn("S1/t1/a001: written", out.getvalue(), "R51-F01: the session filter finds S1")
            self.assertTrue((good / "transcript.json").exists())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(tr.main(["--data-root", str(self.tmp)]), 0)
            self.assertIn("S2/t1/a001: not transcribed (TranscribeError", out.getvalue(), "one bad attempt does not stop the run")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(tr.main(["--data-root", str(self.tmp), "--session", "S9"]), 1)
            self.assertIn("no attempts found for session S9", err.getvalue())
            # R52-F01 and notes: a wrong or empty data root, a bad session ID, and an unexpected
            # error inside one attempt (the per-attempt catch is not narrowed).
            for args, code, text in ((["--data-root", str(self.tmp / "nope")], 2, "no such data root"),
                                     (["--data-root", str(self.tmp / "S1" / "trials" / "t1")], 1, "no recorded attempts"),
                                     (["--data-root", str(self.tmp), "--session", "../x"], 2, "not a session ID")):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(tr.main(args), code, args)
                self.assertIn(text, err.getvalue())
            def boom(wav16, prefix):
                raise RuntimeError("unexpected")
            boom.language = "ja"
            tr.make_runner = lambda eng, language="ja", threads=None: boom
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(tr.main(["--data-root", str(self.tmp), "--session", "S1", "--overwrite-drafts"]), 0)
            self.assertIn("not transcribed (RuntimeError", out.getvalue())
        finally:
            tr.engine, tr.make_runner = real_engine, real_make

    def test_a_model_that_does_not_match_its_digest_is_refused(self):
        real = tr.MODEL_SHA256
        tr.MODEL_SHA256 = "0" * 64
        try:
            if (tr.WHISPER / "models" / tr.MODEL_NAME).is_file():
                with self.assertRaisesRegex(tr.TranscribeError, "does not match its pinned SHA-256"):
                    tr.engine(verify=True)
        finally:
            tr.MODEL_SHA256 = real
        with self.assertRaises(tr.TranscribeError):
            tr.make_runner({"exe": None, "model": None}, language="fr")

    @unittest.skipUnless((tr.WHISPER / "models" / tr.MODEL_NAME).is_file()
                         and any((ROOT / ".preparation" / "voice_lab").glob("*.json")), "engine or cached clips missing")
    def test_the_installed_engine_transcribes_a_float32_recording_of_the_instruction(self):
        # R51-F08: real Japanese speech through the float32 path recordings take (a cached
        # synthesized instruction, written as the iPad's float WAV), against the known script.
        import difflib
        meta = next(m for m in sorted((ROOT / ".preparation" / "voice_lab").glob("*.json"))
                    if json.loads(m.read_text(encoding="utf-8")).get("clip") == "instruction")
        x, rate = tr.read_wav(meta.with_suffix(".wav"))
        d = self.tmp / "S1" / "trials" / "t1" / "a001"
        d.mkdir(parents=True)
        (d / "microphone.wav").write_bytes(float_wav(x.astype("<f4").tobytes(), rate))
        (d / "trial.json").write_text(json.dumps({"upload": {"sample_rate": rate, "files": [
            {"file": "microphone.wav", "start_frame": rate * 100, "samples": len(x)}]}}), encoding="utf-8")
        self.assertEqual(tr.transcribe_attempt(d)["status"], "written")
        doc = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["engine"]["model_sha256"], tr.MODEL_SHA256)
        self.assertTrue(doc["engine"]["executable_sha256"])
        self.assertGreaterEqual(doc["segments"][0]["start"], 100.0)
        norm = lambda s: "".join(c for c in s if c not in "、。「」 　,.!?！？")             # noqa: E731
        script = json.loads((ROOT / "stimuli/source/texts.json").read_text(encoding="utf-8"))["scripts"]["instruction"]
        # The cached clip may predate the 2026-12-09 wording, which dropped one sentence; its
        # metadata does not record its text, so it is checked against either wording.
        legacy = "お話の中で覚えていることを、できるだけご自分の言葉で教えてください。どこから話しても大丈夫です。終わったら「以上です」とおっしゃってください。"
        heard = norm("".join(s["text"] for s in doc["segments"]))
        sim = max(difflib.SequenceMatcher(None, norm(w), heard).ratio() for w in (script, legacy))
        self.assertGreaterEqual(sim, 0.95)

    @unittest.skipUnless((tr.WHISPER / "models" / tr.MODEL_NAME).is_file(), "whisper.cpp not installed")
    def test_the_installed_engine_transcribes_japanese(self):
        # A synthetic Japanese clip is not in the repository; check the engine runs on a tone and
        # returns a well-formed (possibly empty) result, and that the model file is the pinned one.
        import hashlib
        h = hashlib.sha256()
        with open(tr.WHISPER / "models" / tr.MODEL_NAME, "rb") as f:
            for b in iter(lambda: f.read(1 << 22), b""):
                h.update(b)
        self.assertEqual(h.hexdigest(), tr.MODEL_SHA256)
        d = attempt(self.tmp, ((50.0, 1.5),))
        r = tr.transcribe_attempt(d)
        self.assertEqual(r["status"], "written")


if __name__ == "__main__":
    unittest.main()
