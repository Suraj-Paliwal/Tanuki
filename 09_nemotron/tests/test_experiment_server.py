"""Tests for session_store.py and tools/experiment_server.py.

Loopback HTTP (no TLS) and a temporary data root; synthetic samples only.
Covers the storage rules of goal.md section 10 (safe identifiers, chunk
idempotence, continuity, gaps never filled, atomic finalisation) and the
access rules of section 9 (operator credential, the iPad capability's limits,
Host and Origin checks, one controlling page). Not covered: TLS, Safari, a
real network.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import shutil
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import experiment_server as es  # noqa: E402
import make_dev_stimuli  # noqa: E402
from session_store import SessionStore, StoreError, check_continuity  # noqa: E402

PLAN = [{"trial_id": "t1", "story_id": "s1", "type": "dialogue", "threshold_s": 0.5},
        {"trial_id": "r1", "story_id": "s2", "type": "reference"}]


def f32(n: int, start: float = 0.0) -> bytes:
    return struct.pack(f"<{n}f", *[start + i / 1000 for i in range(n)])


def read_float_wav(p: Path) -> tuple[int, int, bytes]:
    b = p.read_bytes()
    assert b[:4] == b"RIFF" and b[8:12] == b"WAVE"
    i, fmt, data = 12, None, None
    while i < len(b):
        cid, size = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        body = b[i + 8:i + 8 + size]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif cid == b"data":
            data = body
        i += 8 + size
    return fmt[0], fmt[2], data


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = SessionStore(self.tmp / "data", repo=ROOT)
        self.store.create_session("S1", {"plan": PLAN})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_data_root_must_be_outside_the_repository(self):
        with self.assertRaises(StoreError):
            SessionStore(ROOT / "data", repo=ROOT)

    def test_identifiers_are_checked_before_they_become_paths(self):
        for bad in ("../x", "a/b", "", ".hidden", "x" * 65, None):
            with self.assertRaises(StoreError):
                self.store.create_session(bad, {})
        with self.assertRaises(StoreError) as cm:
            self.store.create_session("S1", {})
        self.assertEqual(cm.exception.status, 409)

    def test_a_chunk_resent_with_the_same_bytes_is_accepted_and_with_other_bytes_refused(self):
        put = lambda data: self.store.put_chunk("S1", "t1", "a001", seq=0, start_frame=100, sample_rate=48000, data=data)
        put(f32(10))
        self.assertTrue(put(f32(10))["duplicate"])
        with self.assertRaises(StoreError) as cm:
            put(f32(10, 5.0))
        self.assertEqual(cm.exception.status, 409)
        for bad in (b"", b"abc"):
            with self.assertRaises(StoreError):
                self.store.put_chunk("S1", "t1", "a001", seq=1, start_frame=110, sample_rate=48000, data=bad)

    def test_a_continuous_upload_becomes_one_float_wav_with_the_exact_samples(self):
        a, b = f32(10), f32(6, 1.0)
        self.store.put_chunk("S1", "t1", "a001", seq=0, start_frame=100, sample_rate=48000, data=a)
        self.store.put_chunk("S1", "t1", "a001", seq=1, start_frame=110, sample_rate=48000, data=b)
        up = self.store.finalize_attempt("S1", "t1", "a001", trial_record={"x": 1},
                                         declared={"chunks": 2, "first_frame": 100, "next_frame": 116})
        self.assertTrue(up["upload_complete"])
        self.assertTrue(up["recording_continuous"])
        fmt, rate, data = read_float_wav(self.store.attempt_dir("S1", "t1", "a001") / "microphone.wav")
        self.assertEqual((fmt, rate), (3, 48000))
        self.assertEqual(data, a + b)
        rec = json.loads((self.store.attempt_dir("S1", "t1", "a001") / "trial.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["trial"], {"x": 1})
        with self.assertRaises(StoreError):
            self.store.put_chunk("S1", "t1", "a001", seq=2, start_frame=116, sample_rate=48000, data=f32(4))

    def test_a_capture_gap_is_kept_as_separate_files_and_never_filled(self):
        self.store.put_chunk("S1", "t1", "a001", seq=0, start_frame=0, sample_rate=48000, data=f32(10))
        self.store.put_chunk("S1", "t1", "a001", seq=1, start_frame=50, sample_rate=48000, data=f32(10))
        up = self.store.finalize_attempt("S1", "t1", "a001", trial_record={},
                                         declared={"chunks": 2, "first_frame": 0, "next_frame": 60})
        self.assertTrue(up["upload_complete"], "everything the iPad sent arrived")
        self.assertFalse(up["recording_continuous"])
        self.assertEqual(up["gaps"], [{"from_frame": 10, "to_frame": 50, "missing_samples": 40}])
        self.assertEqual([(f["file"], f["start_frame"]) for f in up["files"]],
                         [("microphone-seg00.wav", 0), ("microphone-seg01.wav", 50)])

    def test_an_overlap_is_a_recording_fault_not_a_failed_upload(self):
        # Seen in headless Edge (2026-12-02): the worklet labelled one quantum
        # with a repeated frame. The iPad must still be able to release its copy.
        self.store.put_chunk("S1", "t1", "a001", seq=0, start_frame=0, sample_rate=48000, data=f32(10))
        self.store.put_chunk("S1", "t1", "a001", seq=1, start_frame=8, sample_rate=48000, data=f32(10))
        up = self.store.finalize_attempt("S1", "t1", "a001", trial_record={},
                                         declared={"chunks": 2, "first_frame": 0, "next_frame": 18})
        self.assertTrue(up["upload_complete"])
        self.assertFalse(up["recording_continuous"])
        self.assertEqual(len(up["overlaps"]), 1)
        self.assertEqual(len(up["files"]), 2, "kept apart, not merged")

    def test_a_missing_chunk_is_not_an_upload_complete(self):
        self.store.put_chunk("S1", "t1", "a001", seq=0, start_frame=0, sample_rate=48000, data=f32(10))
        self.store.put_chunk("S1", "t1", "a001", seq=2, start_frame=20, sample_rate=48000, data=f32(10))
        up = self.store.finalize_attempt("S1", "t1", "a001", trial_record={},
                                         declared={"chunks": 3, "first_frame": 0, "next_frame": 30})
        self.assertFalse(up["upload_complete"])
        self.assertEqual(up["missing_seq"], [1])

    def test_overlapping_chunks_are_reported_not_merged(self):
        c = check_continuity([{"seq": 0, "start_frame": 0, "samples": 10}, {"seq": 1, "start_frame": 5, "samples": 10}])
        self.assertEqual(len(c["overlaps"]), 1)

    def test_events_are_appended_with_a_server_sequence(self):
        self.store.append_event("S1", {"kind": "a"})
        ev = self.store.events("S1")
        self.assertEqual([e["server_seq"] for e in ev], [1, 2])
        self.assertEqual(ev[-1]["kind"], "a")


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        stim = self.tmp / "stim"
        make_dev_stimuli.build(stim)
        self.clock = FakeClock()
        self.httpd = es.make_server(bind="127.0.0.1", port=0, hosts=["127.0.0.1:0"],
                                    data_root=self.tmp / "data", op_token="OP", quiet=True,
                                    poll_s=0.2, stimuli_dir=stim, clock=self.clock)
        port = self.httpd.server_address[1]
        self.host = f"127.0.0.1:{port}"
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["hosts"] = {self.host}
        cfg["origins"] = {f"http://{self.host}"}
        cfg["base"] = f"http://{self.host}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def req(self, method, path, body=None, *, op=None, cap=None, host=None, origin="same",
            ctype="application/json"):
        c = http.client.HTTPConnection(*self.httpd.server_address, timeout=5)
        h = {"Host": host or self.host}
        if origin == "same":
            h["Origin"] = f"http://{self.host}"
        elif origin:
            h["Origin"] = origin
        if op:
            h["Authorization"] = f"Bearer {op}"
        if cap:
            h["X-Ipad-Capability"] = cap
        if body is not None:
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            h["Content-Type"] = ctype
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw

    def session(self, sid="S1"):
        st, out = self.req("POST", "/api/op/session", {"session_id": sid, "plan": PLAN}, op="OP")
        self.assertEqual(st, 200, out)
        self.assertIn("#cap=", out["ipad_url"])
        # The researcher page shows the link as a QR code for the iPad camera (2026-12-04).
        self.assertTrue(out["ipad_qr"].startswith("data:image/svg+xml"), out["ipad_qr"][:40])
        return out["ipad_capability"]

    def claim(self, cap, inst="pA", *, enable=True):
        out = self.req("POST", "/api/ipad/claim", {"instance": inst}, cap=cap)
        if enable and out[0] == 200:
            self.req("POST", "/api/ipad/event", {"instance": inst, "event": {"kind": "audio_enabled"}}, cap=cap)
        return out

    def test_unknown_host_and_foreign_origin_are_refused(self):
        self.assertEqual(self.req("GET", "/experiment/ipad.html", host="evil.example")[0], 421)
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "S", "plan": PLAN}, op="OP",
                                  origin="https://evil.example")[0], 403)
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "S", "plan": PLAN}, op="OP",
                                  origin=None)[0], 403)

    def test_operator_routes_need_the_operator_credential(self):
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "S", "plan": PLAN})[0], 403)
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "S", "plan": PLAN}, op="nope")[0], 403)
        self.assertEqual(self.req("GET", "/api/op/state?session_id=S")[0], 403)

    def test_the_ipad_capability_cannot_start_a_trial_or_mark_completion(self):
        cap = self.session()
        self.claim(cap)
        for kind in ("start_trial", "completion_mark", "stop"):
            st, _ = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": kind, "trial_id": "t1"}, cap=cap)
            self.assertEqual(st, 403, kind)
        self.assertEqual(self.req("GET", "/api/op/state?session_id=S1", cap=cap)[0], 403)
        self.assertEqual(self.req("GET", "/api/ipad/session", cap="forged")[0], 403)

    def test_actions_are_relayed_and_reports_are_matched_to_them(self):
        cap = self.session()
        self.assertEqual(self.claim(cap)[0], 200)
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        self.assertEqual(st, 200, act)
        st, got = self.req("GET", "/api/ipad/actions?after=0&instance=pA", cap=cap)
        self.assertEqual([a["kind"] for a in got["actions"]], ["start_trial"])
        self.assertEqual(got["actions"][0]["trial"]["threshold_s"], 0.5)
        st, r = self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "trial_started", "action_id": act["id"]}}, cap=cap)
        self.assertFalse(r["unmatched"])
        # A report with no action behind it is recorded and flagged.
        st, r = self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "completion_applied", "action_id": 99}}, cap=cap)
        self.assertTrue(r["unmatched"])
        # Only one trial at a time; a finished trial is not rerun.
        self.assertEqual(self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "r1"}, op="OP")[0], 409)
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "trial_terminal", "attempt_id": act["attempt_id"], "reason": "TIMEOUT"}}, cap=cap)
        self.assertEqual(self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")[0], 409)
        self.assertEqual(self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "zz"}, op="OP")[0], 404)
        st, state = self.req("GET", "/api/op/state?session_id=S1", op="OP")
        self.assertEqual(state["done"]["t1"]["reason"], "TIMEOUT")
        self.assertTrue(any("no matching action" in n for n in state["notes"]))

    def test_a_second_page_cannot_take_control_until_the_first_is_silent(self):
        cap = self.session()
        self.claim(cap, "pA")
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        self.assertEqual(self.claim(cap, "pB")[0], 409)
        # pB cannot act for pA.
        self.assertEqual(self.req("POST", "/api/ipad/event", {"instance": "pB", "event": {"kind": "x"}}, cap=cap)[0], 409)
        self.clock.t += es.CLAIM_STALE_S + 1
        self.assertEqual(self.claim(cap, "pB")[0], 200)
        st, state = self.req("GET", "/api/op/state?session_id=S1", op="OP")
        self.assertIsNone(state["active"])
        self.assertEqual(state["done"]["t1"]["fault"], "controller_replaced")
        self.assertEqual(self.req("GET", "/api/ipad/actions?after=0&instance=pA", cap=cap)[0], 409)

    def test_chunks_upload_and_finalise_through_the_server(self):
        cap = self.session()
        self.claim(cap)
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        aid = act["attempt_id"]
        for seq, start in ((0, 0), (1, 10)):
            st, r = self.req("PUT", f"/api/ipad/chunk?trial_id=t1&attempt_id={aid}&seq={seq}&start_frame={start}&sample_rate=48000&instance=pA",
                             f32(10), cap=cap, ctype="application/octet-stream")
            self.assertEqual(st, 200, r)
        self.assertEqual(self.req("PUT", f"/api/ipad/chunk?trial_id=t1&attempt_id={aid}&seq=2&start_frame=20&sample_rate=48000&instance=pA",
                                  f32(10), cap=cap, ctype="text/plain")[0], 415)
        self.assertEqual(self.req("PUT", f"/api/ipad/chunk?trial_id=../x&attempt_id={aid}&seq=2&start_frame=20&sample_rate=48000&instance=pA",
                                  f32(10), cap=cap, ctype="application/octet-stream")[0], 400)
        st, up = self.req("POST", "/api/ipad/finalize", {"instance": "pA", "trial_id": "t1", "attempt_id": aid, "record": {"r": 1},
                                                         "declared": {"chunks": 2, "first_frame": 0, "next_frame": 20, "sample_rate": 48000}}, cap=cap)
        self.assertEqual(st, 200, up)
        self.assertTrue(up["upload_complete"])
        st, state = self.req("GET", "/api/op/state?session_id=S1", op="OP")
        self.assertTrue(state["uploads"][f"t1/{aid}"]["upload_complete"])
        # No trial_terminal report reached the server (as after a dropped
        # connection): finalising closed the attempt anyway.
        self.assertIsNone(state["active"])
        self.assertEqual(state["done"]["t1"]["by"], "ipad_finalize")

    def test_plans_are_validated(self):
        for bad in ([], [{"trial_id": "t", "story_id": "s", "type": "dialogue"}],
                    [{"trial_id": "t", "story_id": "s", "type": "other"}],
                    [{"trial_id": "t", "story_id": "s", "type": "reference"}] * 2):
            st, _ = self.req("POST", "/api/op/session", {"session_id": "Sx", "plan": bad}, op="OP")
            self.assertEqual(st, 400, bad)

    def test_only_manifest_stimuli_and_listed_files_are_served(self):
        cap = self.session()
        self.assertEqual(self.req("GET", "/stimuli/instruction.wav")[0], 403, "study audio needs the iPad capability")
        st, body = self.req("GET", "/stimuli/instruction.wav", cap=cap)
        self.assertEqual(st, 200)
        self.assertEqual(body[:4], b"RIFF")
        self.assertEqual(self.req("GET", "/stimuli/manifest.json", cap=cap)[0], 404)
        self.assertEqual(self.req("GET", "/stimuli/../session_store.py", cap=cap)[0], 404)
        self.assertEqual(self.req("GET", "/session_store.py")[0], 404)
        self.assertEqual(self.req("GET", "/src/experiment/runner.js")[0], 200)

    def test_a_clips_mouth_track_is_served_only_as_its_manifest_names_it(self):
        st, body = self.req("GET", "/stimuli/instruction.track.json", op="OP")
        self.assertEqual(st, 200)
        self.assertIn("A", body["tracks"])
        stim = self.httpd.RequestHandlerClass.cfg["stimuli_dir"]
        (stim / "instruction.track.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.req("GET", "/stimuli/instruction.track.json", op="OP")[0], 500, "changed since the manifest")

    def test_files_changed_after_start_are_caught_when_a_session_is_created(self):
        # R36-F01: the check runs at creation, not only at server start.
        stim = self.tmp / "stim"
        (stim / "encouragement.wav").write_bytes(b"RIFFxxxx")
        st, out = self.req("POST", "/api/op/session", {"session_id": "Y1", "plan": PLAN}, op="OP")
        self.assertEqual(st, 409, out)
        self.assertTrue(any("encouragement.wav" in p for p in out["stimuli_problems"]))
        (stim / "story_dev.wav").unlink()
        cap_st = self.req("GET", "/stimuli/story_dev.wav", op="OP")
        self.assertEqual(cap_st[0], 404, "a missing file is a clean 404, not a dropped connection")

    def test_a_typed_plan_is_recorded_as_a_development_plan(self):
        # R36-F02, with a rendered (not synthetic) set, as R38-F03 asked.
        self.httpd.RequestHandlerClass.cfg["stimuli"]["kind"] = "study-draft"
        stim = self.tmp / "stim"
        man = json.loads((stim / "manifest.json").read_text(encoding="utf-8"))
        man["kind"] = "study-draft"
        for clip in man["clips"].values():
            clip["track_timing"] = "reference-aligned"
        (stim / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        cap = self.session()
        self.assertEqual(self.req("GET", "/api/ipad/session", cap=cap)[1]["plan_kind"], "development")

    def test_rendered_clips_must_be_phoneme_timed(self):
        # R41-F05: a rendered set whose tracks are the old estimate, or say nothing, is refused.
        stim = self.tmp / "stim"
        man = json.loads((stim / "manifest.json").read_text(encoding="utf-8"))
        man["kind"] = "study-draft"
        keys = [k for k, c in man["clips"].items() if c.get("track")]
        self.assertTrue(keys)
        for k in keys:
            man["clips"][k]["track_timing"] = "engine-phoneme-timing"
        man["clips"][keys[0]]["track_timing"] = "audio-aligned-estimate"
        man["clips"][keys[-1]].pop("track_timing")
        (stim / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        probs = es.check_stimuli(stim)[1]
        self.assertTrue(any(keys[0] in p and "not phoneme-timed (audio-aligned-estimate)" in p for p in probs), probs)
        self.assertTrue(any(keys[-1] in p and "not phoneme-timed (not recorded)" in p for p in probs), probs)
        self.assertEqual(len([p for p in probs if "phoneme-timed" in p]), 2 if len(keys) > 1 else 1)

    def test_the_researcher_page_read_rechecks_the_files(self):
        # R36-F01 / R38-F03: tampering after start shows on the next page read.
        self.assertEqual(self.req("GET", "/api/op/sessions", op="OP")[1]["stimuli"]["problems"], [])
        (self.tmp / "stim" / "instruction.wav").write_bytes(b"RIFFzz")
        probs = self.req("GET", "/api/op/sessions", op="OP")[1]["stimuli"]["problems"]
        self.assertTrue(any("instruction.wav" in p for p in probs), probs)

    def test_a_corrupt_manifest_is_reported_not_a_dropped_connection(self):
        (self.tmp / "stim" / "manifest.json").write_text("{not json", encoding="utf-8")
        st, out = self.req("POST", "/api/op/session", {"session_id": "Z1", "plan": PLAN}, op="OP")
        self.assertEqual(st, 409, out)
        self.assertTrue(any("cannot be read" in p for p in out["stimuli_problems"]))  # R38-F01
        self.assertEqual(self.req("GET", "/api/op/sessions", op="OP")[0], 200)

    def test_a_session_gets_only_the_files_it_was_created_with(self):
        # R38-F02: a re-render after creation is refused for that session's iPad.
        cap = self.session()
        self.assertEqual(self.req("GET", "/stimuli/instruction.wav", cap=cap)[0], 200)
        stim = self.tmp / "stim"
        make_dev_stimuli.CLIPS["instruction"] = (2.5, [(0.3, 0.4, 700.0)])
        try:
            make_dev_stimuli.build(stim)
        finally:
            make_dev_stimuli.CLIPS["instruction"] = (2.0, [(0.3, 0.4, 660.0), (1.0, 0.4, 660.0)])
        st, body = self.req("GET", "/stimuli/instruction.wav", cap=cap)
        self.assertEqual(st, 409, body)

    def test_a_missing_or_changed_stimulus_is_named_and_blocks_a_new_session(self):
        stim = self.tmp / "stim"
        (stim / "encouragement.wav").write_bytes(b"RIFFxxxx")
        (stim / "story_dev.track.json").unlink()
        man, problems = es.check_stimuli(stim)
        self.assertTrue(any("encouragement.wav does not match" in p for p in problems), problems)
        self.assertTrue(any("story_dev.track.json is missing" in p for p in problems), problems)
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["stimuli_problems"] = problems
        st, out = self.req("POST", "/api/op/session", {"session_id": "X1", "plan": PLAN}, op="OP")
        self.assertEqual(st, 409)
        self.assertEqual(out["stimuli_problems"], problems)
        self.assertEqual(self.req("GET", "/api/op/sessions", op="OP")[1]["stimuli"]["problems"], problems)

    def test_the_session_keeps_the_chosen_tanuki_and_refuses_one_not_served(self):
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["avatars"] = ["existing", "boy"]
        st, out = self.req("POST", "/api/op/session", {"session_id": "B1", "plan": PLAN, "avatar": "boy"}, op="OP")
        self.assertEqual(st, 200, out)
        st, rec = self.req("GET", "/api/ipad/session", cap=out["ipad_capability"])
        self.assertEqual(rec["avatar"], "boy")
        self.assertEqual(self.req("GET", "/api/op/state?session_id=B1", op="OP")[1]["avatar"], "boy")
        cap = self.session()
        self.assertEqual(self.req("GET", "/api/ipad/session", cap=cap)[1]["avatar"], "existing", "the default")
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "B2", "plan": PLAN, "avatar": "fox"}, op="OP")[0], 400)
        cfg["avatars"] = ["existing"]
        st, out = self.req("POST", "/api/op/session", {"session_id": "B3", "plan": PLAN, "avatar": "boy"}, op="OP")
        self.assertEqual(st, 409, out)
        self.assertEqual(self.req("GET", "/api/op/sessions", op="OP")[1]["avatars"], ["existing"])

    def test_models_are_served_only_when_they_match_their_record(self):
        tmp = self.tmp / "snap"
        (tmp / "model" / "boy").mkdir(parents=True)
        files = {"model/boy/tanuki_boy.gltf": json.dumps({"buffers": [{"uri": "tanuki_boy.bin"}],
                                                           "images": [{"uri": "Image_0.webp"}]}).encode(),
                 "model/boy/tanuki_boy.bin": b"bin", "model/boy/Image_0.webp": b"img", "model/boy/export.json": b"{}"}
        for rel, data in files.items():
            (tmp / rel).write_bytes(data)
        rec = {"assets": [{"path": rel, "sha256": hashlib.sha256(d).hexdigest()} for rel, d in files.items()]}
        (tmp / "asset-provenance.json").write_text(json.dumps(rec), encoding="utf-8")
        served, problems = es.snapshot_routes(tmp)
        self.assertEqual(problems, [])
        self.assertEqual(served["/experiment/model/boy/tanuki_boy.gltf"][1], "model/gltf+json")
        self.assertNotIn("/experiment/model/boy/export.json", served, "records are not served")
        self.assertEqual(es.available_avatars(served), ["boy"])
        (tmp / "model/boy/Image_0.webp").write_bytes(b"changed")
        served, problems = es.snapshot_routes(tmp)
        self.assertTrue(any("Image_0.webp" in p for p in problems))
        self.assertEqual(es.available_avatars(served), [], "a model missing a texture is not offered")

    def test_the_heartbeat_is_accepted_only_from_the_controlling_page(self):
        cap = self.session()
        self.claim(cap, "pA")
        self.assertEqual(self.req("POST", "/api/ipad/heartbeat", {"instance": "pA"}, cap=cap)[0], 200)
        self.assertEqual(self.req("POST", "/api/ipad/heartbeat", {"instance": "pB"}, cap=cap)[0], 409)
        self.assertEqual(self.req("POST", "/api/ipad/heartbeat", {"instance": "pA"})[0], 403)

    def test_a_start_needs_audio_enabled_and_a_refused_start_does_not_stick(self):
        # R32-F01
        cap = self.session()
        self.claim(cap, enable=False)
        st, out = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        self.assertEqual(st, 409)
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "audio_enabled"}}, cap=cap)
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        self.assertEqual(st, 200)
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "start_refused", "action_id": act["id"], "reason": "x"}}, cap=cap)
        st, state = self.req("GET", "/api/op/state?session_id=S1", op="OP")
        self.assertIsNone(state["active"])
        self.assertNotIn("t1", state["done"])
        self.assertEqual(self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")[0], 200)

    def test_only_the_controlling_page_can_finalise(self):
        # R32-F05
        cap = self.session()
        self.claim(cap, "pA")
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        body = {"trial_id": "t1", "attempt_id": act["attempt_id"], "record": {}, "declared": {"chunks": 0}}
        self.assertEqual(self.req("POST", "/api/ipad/finalize", {**body, "instance": "pB"}, cap=cap)[0], 409)
        self.assertEqual(self.req("POST", "/api/ipad/finalize", body, cap=cap)[0], 409)
        st, state = self.req("GET", "/api/op/state?session_id=S1", op="OP")
        self.assertIsNotNone(state["active"], "the running attempt is untouched")

    def test_an_attempt_with_no_chunks_finalises_with_a_problem_recorded(self):
        # R32-F07
        cap = self.session()
        self.claim(cap)
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        st, up = self.req("POST", "/api/ipad/finalize", {"instance": "pA", "trial_id": "t1", "attempt_id": act["attempt_id"],
                                                         "record": {}, "declared": {"chunks": 0}}, cap=cap)
        self.assertEqual(st, 200, up)
        self.assertIn("no chunks received", up["problems"])

    def test_a_dead_pages_poll_does_not_keep_its_claim_alive(self):
        # R32-F10: a poll in progress protects the claim, but waking from it
        # does not refresh last_seen.
        cap = self.session()
        self.claim(cap, "pA")
        t = threading.Thread(target=lambda: self.req("GET", "/api/ipad/actions?after=99&instance=pA", cap=cap))
        t.start()
        time.sleep(0.05)
        self.clock.t += es.CLAIM_STALE_S + 1
        self.assertEqual(self.claim(cap, "pB")[0], 409, "a poll is in progress")
        t.join()
        self.assertEqual(self.claim(cap, "pB")[0], 200, "the poll ended without refreshing the claim")

    def test_actions_need_a_controlling_ipad(self):
        self.session()
        st, out = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        self.assertEqual(st, 409)


if __name__ == "__main__":
    unittest.main()


class SetupAndVideoTest(unittest.TestCase):
    """Session setup and saved video (ui/ux.md 3, 5; decisions.md D13). Uses ServerTest's
    server and helpers without running its tests again."""
    setUp, tearDown = ServerTest.setUp, ServerTest.tearDown
    req, session, claim = ServerTest.req, ServerTest.session, ServerTest.claim

    VIDEO_SETUP = {"participant_id": "P07", "language": "ja",
                   "consent": {"confirmed": True, "version": "v1", "audio": True, "video": True},
                   "camera": {"mode": "record", "failure_policy": "stop_trial"}}

    def make(self, sid, setup):
        return self.req("POST", "/api/op/session", {"session_id": sid, "plan": PLAN, "setup": setup}, op="OP")

    def test_setup_is_validated_and_recorded(self):
        self.assertEqual(self.make("A1", {"camera": {"mode": "record", "failure_policy": "stop_trial"}})[0], 400,
                         "saved video without video consent")
        no_policy = json.loads(json.dumps(self.VIDEO_SETUP)); del no_policy["camera"]["failure_policy"]
        self.assertEqual(self.make("A2", no_policy)[0], 400, "saved video needs a failure policy in advance")
        self.assertEqual(self.make("A3", {"camera": {"mode": "always"}})[0], 400)
        self.assertEqual(self.make("A4", {"participant_id": "../x"})[0], 400)
        self.assertEqual(self.make("A5", {"language": "fr"})[0], 400)
        st, out = self.make("A6", self.VIDEO_SETUP)
        self.assertEqual(st, 200, out)
        rec = json.loads((self.tmp / "data" / "A6" / "session.json").read_text(encoding="utf-8"))
        self.assertEqual((rec["participant_id"], rec["setup"]["camera"]["mode"]), ("P07", "record"))
        st, s = self.req("GET", "/api/ipad/session", cap=out["ipad_capability"])
        self.assertEqual(s["camera"], {"mode": "record", "failure_policy": "stop_trial"})
        self.assertEqual(s["language"], "ja")
        # Without a setup: camera off.
        cap = self.session("A7")
        self.assertEqual(self.req("GET", "/api/ipad/session", cap=cap)[1]["camera"], {"mode": "off"})

    def test_a_study_session_needs_the_consent_confirmation(self):
        with self.assertRaises(es.StoreError):
            es.validate_setup({"camera": {"mode": "off"}}, dev=False)
        ok = es.validate_setup({"consent": {"confirmed": True, "version": "v2", "audio": True}}, dev=False)
        self.assertEqual(ok["camera"], {"mode": "off"})

    def put_video(self, cap, aid, seq, body=b"\x00\x01", mime="video/mp4", t="12.5"):
        return self.req("PUT", f"/api/ipad/video?trial_id=t1&attempt_id={aid}&seq={seq}&t_clock={t}&instance=pA",
                        body, cap=cap, ctype=mime)

    def test_video_is_stored_only_when_the_setup_saves_video(self):
        cap = self.session("V0")
        self.claim(cap)
        self.assertEqual(self.put_video(cap, "a001", 0)[0], 403, "camera off: no video is ever stored")
        self.assertFalse(any((self.tmp / "data" / "V0").rglob("video*")))
        st, out = self.make("V1", self.VIDEO_SETUP)
        cap = out["ipad_capability"]
        self.claim(cap)
        self.assertEqual(self.put_video(cap, "a001", 0, mime="application/octet-stream")[0], 415)
        self.assertEqual(self.put_video(cap, "a001", 0, mime="video/mp4;codecs=avc1", body=b"AA")[0], 200)
        self.assertEqual(self.put_video(cap, "a001", 0, mime="video/mp4;codecs=avc1", body=b"AA")[0], 200, "identical resend")
        self.assertEqual(self.put_video(cap, "a001", 0, mime="video/mp4;codecs=avc1", body=b"BB")[0], 409)
        self.assertEqual(self.put_video(cap, "a001", 2, mime="video/mp4;codecs=avc1", body=b"CC", t="14.5")[0], 200)
        self.assertEqual(self.put_video(cap, "../x", 3)[0], 400)
        st, v = self.req("POST", "/api/ipad/video_finalize", {"instance": "pA", "trial_id": "t1", "attempt_id": "a001",
                                                               "declared": {"chunks": 3, "clock_start": 11.0}}, cap=cap)
        self.assertEqual(st, 200, v)
        self.assertEqual((v["file"], v["bytes"], v["missing_seq"], v["complete"]), ("video.mp4", 4, [1], False))
        d = self.tmp / "data" / "V1" / "trials" / "t1" / "a001"
        self.assertEqual((d / "video.mp4").read_bytes(), b"AACC", "what arrived, in order; the gap is recorded, not filled")
        self.assertEqual([c["t_clock"] for c in v["chunk_clock"]], [12.5, 14.5])
        self.assertIn("not measured", v["alignment"])
        self.assertFalse((d / "video").exists(), "pieces removed once joined")
        self.assertEqual(self.put_video(cap, "a001", 4, mime="video/mp4")[0], 409, "finalised")
        self.assertEqual(self.req("POST", "/api/ipad/video_finalize", {"instance": "pB", "trial_id": "t1",
                                                                       "attempt_id": "a001", "declared": {}}, cap=cap)[0], 409,
                         "only the controlling page")
