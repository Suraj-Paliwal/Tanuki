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

# No test reaches a running Nemo for alignment references; FakeNemo stands in where needed.
voices.REFERENCE_ENGINE = None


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


class FakeNemo:
    """The three reference voices; /mora_data gives each mora fixed lengths."""
    key, label, base = "nemo", "VOICEVOX Nemo", "fake"

    def __init__(self):
        self.calls = []

    def request(self, endpoint, params=None, body=None, post=False, timeout=None):
        self.calls.append(endpoint)
        if endpoint == "/speakers":
            return [{"name": n, "styles": [{"name": "ノーマル", "id": i}]} for i, n in enumerate(["女声1", "男声2", "女声3"])]
        if endpoint == "/mora_data":
            return [{**p, "moras": [{**m, "consonant_length": 0.0, "vowel_length": 0.15} for m in p["moras"]],
                     **({"pause_mora": {**p["pause_mora"], "vowel_length": 0.45}} if p.get("pause_mora") else {})}
                    for p in body]
        if endpoint == "/synthesis":
            return speechlike(sum(len(p["moras"]) for p in body["accent_phrases"]))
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

    def test_default_speeds_come_from_the_rate_matched_file_unless_set_explicitly(self):
        rows = voices.catalog({"aivisspeech": FakeEngine().info()}, speeds={"aivisspeech/morioki/ノーマル": 0.9,
                                                                            "aivisspeech/まお (Mao)/おちつき": 1.2})
        get = lambda v, st: next(r["speed"] for r in rows if r["voice"] == v and r["style"] == st)   # noqa: E731
        self.assertEqual(get("morioki", "ノーマル"), 0.9)
        self.assertEqual(get("まお (Mao)", "おちつき"), 0.90, "an explicit REQUESTED speed wins")
        self.assertEqual(get("まお (Mao)", "ノーマル"), 1.0, "no entry: 1.0")
        self.assertEqual(voices.default_speeds(Path(tempfile.mkdtemp()) / "missing.json"), {})
        real = voices.default_speeds()
        self.assertTrue(all(voices.SPEED_RANGE[0] <= v <= voices.SPEED_RANGE[1] for v in real.values()))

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

    def test_a_voice_without_timing_is_aligned_to_the_three_reference_voices(self):
        nemo = FakeNemo()
        voices.REFERENCE_ENGINE = lambda: nemo
        try:
            out = voices.synthesize(FakeEngine(), 1, "あ" * 30, 1.0)
        finally:
            voices.REFERENCE_ENGINE = None
        self.assertEqual(out["track"]["timing"], "reference-aligned")
        self.assertEqual([r["voice"] for r in out["track"]["references"]], ["女声1/ノーマル", "男声2/ノーマル", "女声3/ノーマル"])
        self.assertEqual(nemo.calls.count("/synthesis"), 3)
        self.assertTrue(out["verify"]["ok"], out["verify"])
        # Without Nemo the older estimate is used, and says so.
        self.assertEqual(voices.synthesize(FakeEngine(), 1, "あ" * 30, 1.0)["track"]["timing"], "audio-aligned-estimate")

    def test_a_failed_alignment_falls_back_to_the_labelled_estimate(self):
        # R41-F03: an alignment error must not lose the clip; the estimate is labelled, and
        # study renders refuse it.
        class BadNemo(FakeNemo):
            def request(self, endpoint, params=None, body=None, post=False, timeout=None):
                out = super().request(endpoint, params, body, post, timeout)
                if endpoint == "/mora_data" and self.calls.count("/mora_data") == 3:
                    out[0]["moras"] = out[0]["moras"][:-1]      # the third voice reads one mora short
                return out
        voices.REFERENCE_ENGINE = BadNemo
        try:
            out = voices.synthesize(FakeEngine(), 1, "あ" * 30, 1.0)
        finally:
            voices.REFERENCE_ENGINE = None
        self.assertEqual(out["track"]["timing"], "audio-aligned-estimate")

    def test_the_track_check_rules_each_catch_their_case(self):
        # R41-F02: long voiced runs with pauses; a mouth 80 ms late is caught as out of step,
        # one open for only a quarter of each run as following the speech weakly.
        rate = voices.RATE
        rng = np.random.default_rng(3)
        ons, offs = rng.uniform(0.5, 0.9, 8), rng.uniform(0.25, 0.4, 8)
        parts = [np.zeros(int(0.3 * rate))]
        for on, off in zip(ons, offs):
            t = np.arange(int(on * rate)) / rate
            parts += [0.3 * np.sin(2 * np.pi * 200 * t), np.zeros(int(off * rate))]
        x = np.concatenate(parts)
        dur = len(x) / rate

        def track(shift=0.0, frac=1.0):
            keys, t = [], 0.3
            for on, off in zip(ons, offs):
                a = t + shift
                keys += [[a, 0.0], [a + 0.005, 1.0], [a + on * frac - 0.005, 1.0], [a + on * frac, 0.0]]
                t += on + off
            keys = [[0.0, 0.0]] + [[round(k, 4), v] for k, v in keys] + [[round(dur, 4), 0.0]]
            tr = {v: [[0.0, 0.0], [round(dur, 4), 0.0]] for v in voices.VISEMES}
            tr["A"] = keys
            return {"duration": round(dur, 4), "tracks": tr}

        self.assertTrue(voices.verify_track(track(), x)["ok"])
        late = voices.verify_track(track(shift=0.08), x)
        self.assertTrue(any("out of step" in p for p in late["problems"]), late)
        weak = voices.verify_track(track(frac=0.25), x)
        self.assertEqual([p for p in weak["problems"] if "weakly" in p], weak["problems"], weak)
        self.assertTrue(weak["problems"], weak)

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
        for sid in ("P00", "S07", "S08", "S09"):
            t["stories"][sid]["text"] = "テストのお話です。" * 6 if complete else None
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

    def test_all_study_clips_with_tracks_and_a_manifest_the_server_accepts(self):
        texts = self.texts()
        eng = FakeEngine()
        row = next(r for r in voices.catalog({"aivisspeech": eng.info()}) if r.get("style_id") == 2)
        # Without Nemo an AivisSpeech voice cannot be phoneme-timed, and nothing is swapped in.
        with self.assertRaises(voice_lab.LabError) as e:
            voice_lab.render_study(eng, row, 0.9, json.loads(texts.read_text(encoding="utf-8")), self.tmp / "study", texts)
        self.assertIn("start VOICEVOX Nemo", str(e.exception))
        self.assertFalse((self.tmp / "study").exists())
        voices.REFERENCE_ENGINE = FakeNemo
        try:
            man = voice_lab.render_study(eng, row, 0.9, json.loads(texts.read_text(encoding="utf-8")),
                                         self.tmp / "study", texts)
        finally:
            voices.REFERENCE_ENGINE = None
        self.assertTrue(all(c["track_timing"] == "reference-aligned" for c in man["clips"].values()))
        # 10 stories, 30 questions (question-v1, DEVELOPMENT_PLAN.md 2026-12-09), instruction, encouragement.
        self.assertEqual(len(man["clips"]), 42)
        self.assertEqual(man["questions"]["S03"], ["S03_Q1", "S03_Q2", "S03_Q3"])
        self.assertEqual(man["protocol"], "question-v1")
        self.assertTrue(man["clips"]["S03_Q2"]["text"])
        self.assertEqual(man["voice"]["style_id"], 2)
        self.assertEqual(man["voice"]["speed"], 0.9)
        self.assertEqual(man["voice"]["engine_version"], "9.9")
        self.assertTrue(all(c["track_verify"]["ok"] for c in man["clips"].values()))
        self.assertEqual(man["encouragement"], "encouragement", "one encouragement file for every threshold")
        loaded, problems = es.check_stimuli(self.tmp / "study")
        self.assertEqual(problems, [])
        (self.tmp / "study" / "S03.wav").unlink()
        self.assertTrue(any("S03" in p and "missing" in p for p in es.check_stimuli(self.tmp / "study")[1]))

    def test_rendering_again_archives_the_set_a_session_used_r64_f01(self):
        """The Voice Preview's stimuli/study (the server default, used by sessions without a
        voice set): a session made between two renders keeps its exact clips."""
        import replay_api
        import stimulus_archive
        texts = self.texts()
        eng = FakeEngine()
        row = next(r for r in voices.catalog({"aivisspeech": eng.info()}) if r.get("style_id") == 2)
        voices.REFERENCE_ENGINE = FakeNemo
        try:
            first = voice_lab.render_study(eng, row, 0.9, json.loads(texts.read_text(encoding="utf-8")), self.tmp / "study", texts)
            frozen = {"stimuli": first}                       # what a session created now would record
            clip = first["clips"]["S01"]
            original = (self.tmp / "study" / clip["file"]).read_bytes()
            for _ in range(2):
                voice_lab.render_study(eng, row, 1.1, json.loads(texts.read_text(encoding="utf-8")), self.tmp / "study", texts)
        finally:
            voices.REFERENCE_ENGINE = None
        self.assertFalse((self.tmp / "study.previous").exists(), "nothing is left aside unarchived")
        # A ".previous" left by a render before archiving existed is kept where lookups search (R65-F01).
        import shutil as sh
        sh.copytree(self.tmp / "study", self.tmp / "study.previous")
        prev_clip = self.tmp / "study.previous" / clip["file"]
        prev_clip.write_bytes(b"an older version only kept aside")
        import hashlib
        voices.REFERENCE_ENGINE = FakeNemo
        try:
            voice_lab.render_study(eng, row, 0.9, json.loads(texts.read_text(encoding="utf-8")), self.tmp / "study", texts)
        finally:
            voices.REFERENCE_ENGINE = None
        older, _ = stimulus_archive.find_clip(clip["file"], hashlib.sha256(b"an older version only kept aside").hexdigest(),
                                              stimulus_archive.clip_dirs(self.tmp / "study"))
        self.assertEqual(older, b"an older version only kept aside")
        self.assertGreaterEqual(len(stimulus_archive.archived_versions(self.tmp / "study")), 2)
        dirs = replay_api.session_clip_dirs(frozen, {}, self.tmp / "study")
        body, _ = stimulus_archive.find_clip(clip["file"], clip["sha256"], dirs)
        self.assertEqual(body, original)


if __name__ == "__main__":
    unittest.main()
