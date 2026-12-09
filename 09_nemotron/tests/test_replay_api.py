"""replay_api.py (the replay page's data) and its server routes."""
from __future__ import annotations

import hashlib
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

import replay_api  # noqa: E402
from session_store import SessionStore, StoreError  # noqa: E402
from test_score_api import make_attempt, START  # noqa: E402

CLIP = b"RIFF-not-really-a-wav"
TRACK = b'{"frames": []}'


def add_replay_fields(store: SessionStore, sets_dir: Path, sid="P1-S1", tid="d1", aid="a001", video=True):
    """The fields a real attempt has that make_attempt leaves out: plays, detector events,
    the session's voice set, and a saved video."""
    d = store.attempt_dir(sid, tid, aid)
    rec = json.loads((d / "trial.json").read_text(encoding="utf-8"))
    t = rec["trial"]
    t["plays"] = [
        {"clip": "story", "audible_start_estimate": START + 0.1, "audible_end_estimate": START + 0.15,
         "stopped_at": None, "output_delay_estimate_s": 0.01,
         "info": {"key": "S01", "file": "S01.wav", "sha256": hashlib.sha256(CLIP).hexdigest(),
                  "track": "S01.track.json", "track_sha256": hashlib.sha256(TRACK).hexdigest(), "text": "..."}},
        {"clip": "encouragement", "audible_start_estimate": START + 1.0, "audible_end_estimate": START + 3.0,
         "stopped_at": START + 1.5, "output_delay_estimate_s": 0.01,
         "info": {"key": "ENC", "file": "ENC.wav", "sha256": "0" * 64}},
        {"clip": "instruction", "audible_start_estimate": None, "info": {"file": "I.wav"}},   # never heard: left out
    ]
    t["detector_events"] = [{"kind": "speech_onset", "event_time": START + 0.3},
                            {"kind": "speech_offset", "event_time": START + 0.6},
                            {"kind": "speech_onset", "event_time": START + 1.7}]
    (d / "trial.json").write_text(json.dumps(rec), encoding="utf-8")
    s = json.loads((store.root / sid / "session.json").read_text(encoding="utf-8"))
    s.update({"avatar": "boy", "stimuli_set": "setA",
              "stimuli": {"voice": {"voice": "V"}, "clips": {
                  "S01": {"file": "S01.wav", "sha256": hashlib.sha256(CLIP).hexdigest(),
                          "track": "S01.track.json", "track_sha256": hashlib.sha256(TRACK).hexdigest()},
                  "ENC": {"file": "ENC.wav", "sha256": "0" * 64}}}})
    (store.root / sid / "session.json").write_text(json.dumps(s), encoding="utf-8")
    sets_dir.mkdir(parents=True, exist_ok=True)
    (sets_dir / "S01.wav").write_bytes(CLIP)
    (sets_dir / "S01.track.json").write_bytes(TRACK)
    (sets_dir / "ENC.wav").write_bytes(b"changed since the session was made")
    if video:
        (d / "video.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
        (d / "video.json").write_text(json.dumps({"file": "video.mp4", "mime": "video/mp4; codecs=avc1.42000a",
                                                  "complete": True, "declared": {"clock_start": START, "clock_stop": START + 2}}),
                                      encoding="utf-8")
    return d


class ReplayApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = SessionStore(self.tmp / "data")
        make_attempt(self.store)
        self.sets = {"setA": {"dir": self.tmp / "setA"}}
        self.dir = add_replay_fields(self.store, self.tmp / "setA")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_view_puts_everything_on_the_audio_clock(self):
        v = replay_api.replay_view(self.store, "P1-S1", "d1", "a001")
        self.assertEqual([m["start"] for m in v["mic"]], [START])
        self.assertEqual([p["clip"] for p in v["plays"]], ["story", "encouragement"])
        # A stopped clip is heard until it stopped (plus the output delay), not to its natural end.
        self.assertAlmostEqual(v["plays"][1]["end"], START + 1.51)
        self.assertTrue(v["plays"][1]["stopped"])
        self.assertEqual(v["speech"], [[START + 0.3, START + 0.6], [START + 1.7, None]])
        self.assertEqual(v["video"]["clock_start"], START)
        self.assertEqual((v["avatar"], v["voice_set"]), ("boy", "setA"))
        self.assertIn("not a screen recording", v["note"])

    def test_no_video_is_none(self):
        (self.dir / "video.mp4").unlink()
        self.assertIsNone(replay_api.replay_view(self.store, "P1-S1", "d1", "a001")["video"])
        with self.assertRaises(StoreError):
            replay_api.video_bytes(self.store, "P1-S1", "d1", "a001")

    def test_clips_come_from_the_sessions_own_set_and_are_hash_checked(self):
        self.assertEqual(replay_api.clip_bytes(self.store, "P1-S1", "S01.wav", self.sets, None), (CLIP, "audio/wav"))
        self.assertEqual(replay_api.clip_bytes(self.store, "P1-S1", "S01.track.json", self.sets, None)[1], "application/json")
        for name, code in (("ENC.wav", 409), ("other.wav", 404), ("../session.json", 404)):
            with self.subTest(name=name), self.assertRaises(StoreError) as e:
                replay_api.clip_bytes(self.store, "P1-S1", name, self.sets, None)
            self.assertEqual(e.exception.status, code)
        with self.assertRaises(StoreError):
            replay_api.clip_bytes(self.store, "P1-S1", "S01.wav", {}, None)     # set not on this server

    def test_development_tones_are_found_when_the_server_was_started_without_them(self):
        import replay_api as ra
        s = json.loads((self.store.root / "P1-S1" / "session.json").read_text(encoding="utf-8"))
        s.pop("stimuli_set")
        s["stimuli"]["kind"] = "development-synthetic"
        (self.store.root / "P1-S1" / "session.json").write_text(json.dumps(s), encoding="utf-8")
        real = ra.DEV_STIMULI
        ra.DEV_STIMULI = self.tmp / "setA"
        try:
            self.assertEqual(ra.clip_bytes(self.store, "P1-S1", "S01.wav", {}, None)[0], CLIP)
            with self.assertRaises(StoreError) as e:
                ra.clip_bytes(self.store, "P1-S1", "ENC.wav", {}, None)
            self.assertEqual(e.exception.status, 409, "a file that differs is never served")
        finally:
            ra.DEV_STIMULI = real

    def test_a_set_rendered_again_still_replays_the_sessions_own_clips_from_the_archive(self):
        import stimulus_archive as sa
        (self.tmp / "setA" / "manifest.json").write_text('{"rendered_at": "2026-12-07T11:04:24+0900"}', encoding="utf-8")
        kept = sa.archive_set(self.tmp / "setA")
        self.assertEqual(kept.parent, self.tmp / "_archive" / "setA")
        self.assertTrue(kept.name.startswith("2026-12-07T11_04_24_0900-"))
        self.assertEqual(sa.archive_set(self.tmp / "setA"), kept, "the same version is kept once")
        (self.tmp / "setA" / "S01.wav").write_bytes(b"rendered again: different audio")
        self.assertEqual(replay_api.clip_bytes(self.store, "P1-S1", "S01.wav", self.sets, None)[0], CLIP)
        # The set folder gone altogether: the archive still answers (R64-F03).
        import shutil as sh
        sh.rmtree(self.tmp / "setA")
        self.assertEqual(replay_api.clip_bytes(self.store, "P1-S1", "S01.wav", self.sets, None)[0], CLIP)

    def test_an_interrupted_or_foreign_archive_never_counts_as_kept_r64_f02(self):
        import stimulus_archive as sa
        d = self.tmp / "setA"
        (d / "manifest.json").write_text('{"clips": {}}', encoding="utf-8")       # no rendered_at
        first = sa.archive_set(d)
        (d / "S01.wav").write_bytes(b"version two")
        second = sa.archive_set(d)
        self.assertNotEqual(first, second, "two undated versions never share a folder")
        self.assertEqual((first / "S01.wav").read_bytes(), CLIP)
        # A leftover partial copy is redone, and a folder holding something else is refused.
        (d / "manifest.json").write_text('{"clips": {}, "v": 3}', encoding="utf-8")
        name = sa.archive_set(d).name
        (sa.archive_root(d) / (name + ".partial")).mkdir()
        (d / "manifest.json").write_text('{"clips": {}, "v": 4}', encoding="utf-8")
        four = sa.archive_set(d)
        (four / "S01.wav").write_bytes(b"tampered")
        with self.assertRaises(sa.ArchiveError):
            sa.archive_set(d)
        self.assertNotIn(sa.archive_root(d) / (name + ".partial"), sa.archived_versions(d))

    def test_the_list_is_newest_session_first(self):
        make_attempt(self.store, sid="P2-S1")
        for sid, when in (("P1-S1", "2026-12-07T01:00:00"), ("P2-S1", "2026-12-09T01:00:00")):
            f = self.store.root / sid / "session.json"
            rec = json.loads(f.read_text(encoding="utf-8")); rec["created_at"] = when
            f.write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual([a["session_id"] for a in replay_api.list_attempts(self.store)["attempts"]], ["P2-S1", "P1-S1"])

    def test_video_bytes_and_type(self):
        body, ctype = replay_api.video_bytes(self.store, "P1-S1", "d1", "a001")
        self.assertEqual((body[4:8], ctype), (b"ftyp", "video/mp4"))


class ReplayRoutesTest(unittest.TestCase):
    def setUp(self):
        import test_experiment_server as tes
        self.t = tes.ServerTest("test_unknown_host_and_foreign_origin_are_refused")
        self.t.setUp()
        cfg = self.t.httpd.RequestHandlerClass.cfg
        self.store = cfg["store"]
        make_attempt(self.store)
        self.tmp = Path(tempfile.mkdtemp())
        add_replay_fields(self.store, self.tmp / "setA")
        cfg.setdefault("stimulus_sets", {})["setA"] = {"dir": self.tmp / "setA", "manifest": {}, "problems": []}

    def tearDown(self):
        self.t.tearDown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_replay_route_needs_the_operator(self):
        q = "session_id=P1-S1&trial_id=d1&attempt_id=a001"
        paths = (f"/api/op/replay/attempt?{q}", f"/api/op/replay/video?{q}", "/api/op/replay/clip?session_id=P1-S1&name=S01.wav",
                 "/api/op/replay/attempts")      # R64-F05
        cap = self.t.session("S9")
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.t.req("GET", path)[0], 403)
                self.assertEqual(self.t.req("GET", path, cap=cap)[0], 403)
                self.assertEqual(self.t.req("GET", path, op="OP")[0], 200)
        self.assertEqual(self.t.req("GET", "/api/op/replay/clip?session_id=P1-S1&name=ENC.wav", op="OP")[0], 409)
        self.assertEqual(self.t.req("GET", "/api/op/replay/attempt?session_id=..&trial_id=d1&attempt_id=a001", op="OP")[0], 400)
        st, page = self.t.req("GET", "/experiment/replay.html")
        self.assertEqual(st, 200)
        self.assertIn(b"Tanuki Replay", page)
        self.assertEqual(self.t.req("GET", "/experiment/replay.js")[0], 200)


if __name__ == "__main__":
    unittest.main()
