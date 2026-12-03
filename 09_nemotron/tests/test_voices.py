"""M2 voices: the audition list, common loudness, lip-sync track checks and the
12-clip study render, against a fake engine (no AivisSpeech or Nemo needed)."""
from __future__ import annotations

import io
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
sys.path.insert(0, str(ROOT / "tools"))

import voices  # noqa: E402
import voice_lab  # noqa: E402
import experiment_server as es  # noqa: E402


def speechlike(syllables: int, rate: int = 24000, level: float = 0.3) -> bytes:
    """Voiced bursts (0.15 s) with short gaps and a pause in the middle."""
    parts = [np.zeros(int(0.2 * rate))]
    t = np.arange(int(0.15 * rate)) / rate
    for i in range(syllables):
        env = np.sin(np.pi * t / t[-1])
        parts.append(level * env * (np.sin(2 * np.pi * 180 * t) + 0.5 * np.sin(2 * np.pi * 360 * t)))
        parts.append(np.zeros(int((0.45 if i == syllables // 2 else 0.03) * rate)))
    parts.append(np.zeros(int(0.3 * rate)))
    x = np.concatenate(parts)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return b.getvalue()


class FakeEngine:
    key, label, base = "aivisspeech", "AivisSpeech", "fake"

    def __init__(self, speakers=None, available=True):
        self.available = available
        self.speakers = speakers if speakers is not None else [
            {"name": "まお", "speaker_uuid": "u-mao", "styles": [{"name": "ノーマル", "id": 1}, {"name": "おちつき", "id": 2}, {"name": "あまあま", "id": 3}]},
            {"name": "morioki", "speaker_uuid": "u-mo", "styles": [{"name": "ノーマル", "id": 7}]},
        ]
        self.calls = []

    def info(self):
        if not self.available:
            return {"engine": self.key, "label": self.label, "available": False, "error": "down"}
        return {"engine": self.key, "label": self.label, "available": True, "version": "9.9", "speakers": self.speakers, "models": {}}

    def request(self, endpoint, params=None, body=None, post=False, timeout=None):
        self.calls.append(endpoint)
        if endpoint == "/audio_query":
            n = max(4, min(30, len(params["text"]) // 3))
            moras = [{"text": "カ", "vowel": "a"}] * n
            return {"accent_phrases": [{"moras": moras[: n // 2], "pause_mora": {"vowel": "pau"}}, {"moras": moras[n // 2:]}]}
        if endpoint == "/synthesis":
            n = sum(len(p["moras"]) for p in body["accent_phrases"])
            return speechlike(n)
        raise AssertionError(endpoint)


class CatalogTest(unittest.TestCase):
    def test_requested_voices_are_matched_and_missing_ones_named(self):
        rows = voices.catalog({"aivisspeech": FakeEngine().info(),
                               "nemo": {"engine": "nemo", "label": "VOICEVOX Nemo", "available": False}})
        self.assertEqual([r["voice"] for r in rows[:2]], ["morioki", "fumifumi"], "morioki and fumifumi first")
        self.assertTrue(rows[0]["installed"])
        self.assertEqual(rows[1]["reason"], "Model not installed")
        mao = [r for r in rows if r["voice"].startswith("まお")]
        self.assertEqual([r["style"] for r in mao], ["おちつき", "ノーマル", "あまあま"], "おちつき and ノーマル first, then the rest")
        self.assertEqual(mao[0]["speed"], 0.90)
        nemo = [r for r in rows if r["engine"] == "nemo"]
        self.assertEqual({r["voice"] for r in nemo}, {"女声3", "男声2"})
        self.assertTrue(all(not r["installed"] and "not running" in r["reason"] for r in nemo))

    def test_names_match_across_width_and_spaces(self):
        info = FakeEngine(speakers=[{"name": "阿井田茂", "styles": [{"name": "ノーマル", "id": 5}]}]).info()
        rows = [r for r in voices.catalog({"aivisspeech": info}) if r["voice"] == "阿井田 茂"]
        self.assertTrue(rows[0]["installed"])
        self.assertEqual(rows[1]["reason"], "Style not installed", "Calm is not in this model")


class AudioTest(unittest.TestCase):
    def test_every_clip_is_brought_to_the_same_loudness(self):
        quiet = voices.synthesize(FakeEngine(), 1, "あ" * 30, 1.0)
        x, rate = voices.decode_wav(speechlike(10, level=0.05))
        loud, _ = voices.normalise(voices.resample(x, rate))
        self.assertAlmostEqual(quiet["loudness_dbfs"], voices.LOUDNESS_DBFS, delta=0.1)
        self.assertAlmostEqual(voices.loudness(loud), voices.LOUDNESS_DBFS, delta=0.1)
        self.assertEqual(voices.decode_wav(quiet["wav"])[1], voices.RATE)

    def test_a_track_is_checked_against_its_own_audio(self):
        out = voices.synthesize(FakeEngine(), 1, "あ" * 30, 1.0)
        self.assertTrue(out["verify"]["ok"], out["verify"])
        x = voices.decode_wav(out["wav"])[0]
        longer = np.concatenate([x, np.zeros(voices.RATE)])
        self.assertFalse(voices.verify_track(out["track"], longer)["ok"], "a track for other audio fails")
        shifted = json.loads(json.dumps(out["track"]))
        for keys in shifted["tracks"].values():
            for k in keys[1:-1]:
                k[0] = min(shifted["duration"], k[0] + 0.25)
        self.assertFalse(voices.verify_track(shifted, x)["ok"], "a mouth out of step with the speech fails")
        closed = json.loads(json.dumps(out["track"]))
        for keys in closed["tracks"].values():
            for k in keys:
                k[1] = 0.0
        v = voices.verify_track(closed, x)
        self.assertFalse(v["ok"], "a mouth that never opens fails (R36-F03)")
        self.assertIn("the mouth never opens", v["problems"])

    def test_speed_must_be_finite_and_in_range(self):
        for bad in (9, 0.2, float("nan"), float("inf"), True, "1"):
            with self.assertRaises(ValueError, msg=bad):
                voices.check_speed(bad)
        self.assertEqual(voices.check_speed(0.9), 0.9)


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def texts(self, *, complete=True):
        t = voice_lab.load_texts()
        t = json.loads(json.dumps(t))
        if complete:
            for sid in ("P00", "S07", "S08", "S09"):
                t["stories"][sid]["text"] = "テストのお話です。" * 6
        p = self.tmp / "texts.json"
        p.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
        return p

    def test_rendering_waits_for_every_story_text(self):
        lab = voice_lab.Lab(cache=self.tmp / "c", study=self.tmp / "study", texts=self.texts(complete=False),
                            engines={"aivisspeech": FakeEngine()})
        lab.engines["aivisspeech"].info  # noqa: B018
        with self.assertRaises(voice_lab.LabError) as e:
            lab.select("aivisspeech", 2, 0.9) and lab.render()
        self.assertIn("P00", str(e.exception))

    def test_a_bad_speed_is_refused_before_it_is_saved(self):
        lab = voice_lab.Lab(cache=self.tmp / "c", study=self.tmp / "study", texts=self.texts(),
                            engines={"aivisspeech": FakeEngine()})
        for bad in (9, float("nan")):
            with self.assertRaises(voice_lab.LabError):
                lab.select("aivisspeech", 2, bad)
        self.assertFalse((self.tmp / "c" / "selection.json").exists(), "R36-F04")

    def test_twelve_clips_with_tracks_and_a_manifest_the_server_accepts(self):
        texts = self.texts()
        eng = FakeEngine()
        row = next(r for r in voices.catalog({"aivisspeech": eng.info()}) if r.get("style_id") == 2)
        man = voice_lab.render_study(eng, row, 0.9, json.loads(texts.read_text(encoding="utf-8")),
                                     self.tmp / "study", texts)
        self.assertEqual(len(man["clips"]), 12)
        self.assertEqual(man["voice"]["style_id"], 2)
        self.assertEqual(man["voice"]["speed"], 0.9)
        self.assertEqual(man["voice"]["engine_version"], "9.9")
        self.assertTrue(all(c["track_verify"]["ok"] for c in man["clips"].values()))
        self.assertEqual(man["encouragement"], "encouragement", "one encouragement file for every threshold")
        loaded, problems = es.check_stimuli(self.tmp / "study")
        self.assertEqual(problems, [])
        (self.tmp / "study" / "S03.wav").unlink()
        self.assertTrue(any("S03" in p and "missing" in p for p in es.check_stimuli(self.tmp / "study")[1]))


if __name__ == "__main__":
    unittest.main()
