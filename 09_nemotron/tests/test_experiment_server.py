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

    def test_a_long_storys_record_is_accepted(self):
        # iPad 2026-12-26 (TEST-A1 t2): the ledger of a 97 s story passed 4 MB and was refused with 413.
        cap = self.session()
        self.claim(cap)
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        body = {"instance": "pA", "trial_id": "t1", "attempt_id": act["attempt_id"], "declared": {"chunks": 0}}
        st, up = self.req("POST", "/api/ipad/finalize", {**body, "record": {"ledger": ["x" * 1000] * 14000}}, cap=cap)
        self.assertEqual(st, 200, up)

    def test_a_failed_finalise_is_shown_until_it_succeeds(self):
        cap = self.session()
        self.claim(cap)
        st, act = self.req("POST", "/api/op/action", {"session_id": "S1", "kind": "start_trial", "trial_id": "t1"}, op="OP")
        aid = act["attempt_id"]
        failed = {"instance": "pA", "event": {"kind": "finalize_failed", "trial_id": "t1", "attempt_id": aid}}
        self.req("POST", "/api/ipad/event", failed, cap=cap)
        self.assertEqual(self.req("GET", "/api/op/state?session_id=S1", op="OP")[1]["finalize_failed"], [aid])
        self.req("POST", "/api/ipad/finalize", {"instance": "pA", "trial_id": "t1", "attempt_id": aid,
                                                "record": {}, "declared": {"chunks": 0}}, cap=cap)
        state = self.req("GET", "/api/op/state?session_id=S1", op="OP")[1]
        self.assertIn(f"t1/{aid}", state["uploads"])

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



class SetupTest(unittest.TestCase):
    """Session setup for the question-based study (DEVELOPMENT_PLAN.md, 2026-12-09): Japanese, two
    optional secondary-use permissions, the protocol recorded, question clips required, and saved
    video optional by a separate consent, in study sessions only once approved (decisions.md D15).
    Uses ServerTest's server and helpers."""
    setUp, tearDown = ServerTest.setUp, ServerTest.tearDown
    req, session, claim = ServerTest.req, ServerTest.session, ServerTest.claim

    def make(self, sid, setup):
        return self.req("POST", "/api/op/session", {"session_id": sid, "plan": PLAN, "setup": setup}, op="OP")

    def test_setup_is_validated_and_recorded(self):
        for n, setup in enumerate([{"camera": {"mode": "record", "failure_policy": "stop_trial"}},      # no video consent
                                   {"camera": {"mode": "record"}, "consent": {"video": True}},             # no failure policy
                                   {"camera": {"mode": "preview"}}, {"language": "en"},
                                   {"participant_id": "../x"}]):
            with self.subTest(setup=setup):
                self.assertEqual(self.make(f"A{n}", setup)[0], 400)
        st, out = self.make("A9", {"participant_id": "P07", "camera": {"mode": "off"},
                                   "consent": {"confirmed": True, "version": "2026-12-08", "audio": True,
                                               "secondary_use": {"audio": True}}})
        self.assertEqual(st, 200, out)
        rec = json.loads((self.tmp / "data" / "A9" / "session.json").read_text(encoding="utf-8"))
        self.assertEqual((rec["participant_id"], rec["protocol"], rec["setup"]["camera"]), ("P07", "question-v1", {"mode": "off"}))
        self.assertFalse(rec["setup"]["consent"]["video"], "video consent not ticked: no video")
        self.assertEqual(rec["setup"]["consent"]["secondary_use"]["analysis_data"], False, "not ticked = not permitted")
        self.assertEqual(rec["setup"]["consent"]["secondary_use"]["audio"], True)
        self.assertIn("3 years after", rec["retention"])
        st, s = self.req("GET", "/api/ipad/session", cap=out["ipad_capability"])
        self.assertEqual((s["protocol"], s["camera"], s["language"]), ("question-v1", {"mode": "off"}, "ja"))

    def test_a_study_session_needs_the_consent_confirmation(self):
        with self.assertRaises(es.StoreError):
            es.validate_setup({}, dev=False)
        ok = es.validate_setup({"consent": {"confirmed": True, "version": "v2", "audio": True}}, dev=False)
        self.assertEqual(ok["camera"], {"mode": "off"})
        self.assertEqual(ok["consent"]["secondary_use"]["audio"], False)

    VIDEO = {"participant_id": "P07", "consent": {"confirmed": True, "version": "v2-video", "audio": True, "video": True},
             "camera": {"mode": "record", "failure_policy": "continue_audio_only"}}

    def test_video_in_a_study_session_needs_the_approval_for_that_consent_version(self):
        with self.assertRaises(es.StoreError) as e:
            es.validate_setup(self.VIDEO, dev=False, approval={"approved": False})
        self.assertIn("amended protocol", str(e.exception))
        with self.assertRaises(es.StoreError):
            es.validate_setup(self.VIDEO, dev=False, approval={"approved": True, "consent_versions": ["v1"]})
        ok = es.validate_setup(self.VIDEO, dev=False, approval={"approved": True, "consent_versions": ["v2-video"],
                                                                 "approved_by": "ethics committee", "approved_at": "2027-01-10"})
        self.assertEqual(ok["camera"]["approval"], {"approved_by": "ethics committee", "approved_at": "2027-01-10"})
        dev = es.validate_setup(self.VIDEO, dev=True, approval={"approved": False})
        self.assertEqual(dev["camera"]["mode"], "record", "a development session may test video before approval")
        self.assertFalse(es.video_approval(self.tmp / "missing.json")["approved"])

    def test_a_malformed_or_incomplete_approval_record_is_not_an_approval_r68_f03(self):
        f = self.tmp / "approval.json"

        def gate(doc):
            f.write_text(json.dumps(doc), encoding="utf-8")
            return es.validate_setup({**self.VIDEO, "consent": {**self.VIDEO["consent"], "version": "v2"}}, dev=False,
                                     approval=es.video_approval(f))
        full = {"approved": True, "approved_by": "ethics committee", "approved_at": "2027-01-10"}
        for bad in ({**full, "consent_versions": "v2-video"},          # a string: "v2" would pass as a substring
                    {**full, "consent_versions": ["v2"], "approved_by": None},
                    {**full, "consent_versions": ["v2"], "approved_at": ""},
                    {**full, "consent_versions": []}):
            with self.subTest(doc=bad), self.assertRaises(es.StoreError):
                gate(bad)
        f.write_text(json.dumps({**full, "consent_versions": "v2"}), encoding="utf-8")
        self.assertIn("list", es.video_approval(f)["problem"])
        self.assertEqual(gate({**full, "consent_versions": ["v2"]})["camera"]["approval"]["approved_by"], "ethics committee")
        f.write_text("not json", encoding="utf-8")
        self.assertFalse(es.video_approval(f)["approved"])

    def put_video(self, cap, aid, seq, body=b"\x00\x01", mime="video/mp4", t="12.5"):
        return self.req("PUT", f"/api/ipad/video?trial_id=t1&attempt_id={aid}&seq={seq}&t_clock={t}&instance=pA",
                        body, cap=cap, ctype=mime)

    def test_video_is_stored_only_when_the_session_saves_video(self):
        cap = self.session("V0")
        self.claim(cap)
        self.assertEqual(self.put_video(cap, "a001", 0)[0], 403, "camera off: no video is ever stored")
        self.assertFalse(any((self.tmp / "data" / "V0").rglob("video*")))
        st, out = self.make("V1", self.VIDEO)
        self.assertEqual(st, 200, out)
        cap = out["ipad_capability"]
        self.assertEqual(self.req("GET", "/api/ipad/session", cap=cap)[1]["camera"],
                         {"mode": "record", "failure_policy": "continue_audio_only"})
        self.claim(cap)
        self.assertEqual(self.put_video(cap, "a001", 0)[0], 404, "no attempt a001 started yet (R57-F15)")
        self.assertEqual(self.req("POST", "/api/op/action", {"session_id": "V1", "kind": "start_trial", "trial_id": "t1"},
                                  op="OP")[1]["attempt_id"], "a001")
        self.assertEqual(self.put_video(cap, "a001", 0, mime="application/octet-stream")[0], 415)
        self.assertEqual(self.put_video(cap, "a001", 0, mime="video/mp4;codecs=avc1", body=b"AA")[0], 200)
        self.assertEqual(self.put_video(cap, "a001", 0, mime="video/mp4;codecs=avc1", body=b"BB")[0], 409)
        self.assertEqual(self.put_video(cap, "a001", 2, mime="video/mp4;codecs=avc1", body=b"CC", t="14.5")[0], 200)
        st, v = self.req("POST", "/api/ipad/video_finalize", {"instance": "pA", "trial_id": "t1", "attempt_id": "a001",
                                                               "declared": {"chunks": 3, "clock_start": 11.0}}, cap=cap)
        self.assertEqual(st, 200, v)
        self.assertEqual((v["file"], v["bytes"], v["missing_seq"], v["complete"]), ("video.mp4", 4, [1], False))
        d = self.tmp / "data" / "V1" / "trials" / "t1" / "a001"
        self.assertEqual((d / "video.mp4").read_bytes(), b"AACC", "what arrived, in order; the gap is recorded, not filled")
        self.assertIn("not measured", v["alignment"])
        self.assertIn("3 years after the final publication", v["retention"]["rule"])
        self.assertIsNone(v["retention"]["keep_until"], "the end of the study is not known yet: the rule, not a date")
        import retention_report, datetime as dt
        self.assertIn("by rule", retention_report.report(self.tmp / "data", dt.date.today())[0]["note"])
        self.assertTrue((d / "video.mp4").exists())
        self.assertEqual(self.req("GET", "/src/experiment/video.js")[0], 200)

    def test_clips_without_question_clips_make_no_session(self):
        man = json.loads((self.tmp / "stim" / "manifest.json").read_text(encoding="utf-8"))
        man.pop("questions")
        (self.tmp / "stim" / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        st, out = self.make("Q0", {})
        self.assertEqual(st, 409, out)
        self.assertIn("question clips", out["error"])

    def test_retention_report_still_reads_videos_saved_before_the_change(self):
        import datetime as dt
        import retention_report
        d = self.tmp / "data" / "OLD" / "trials" / "t1" / "a001"
        d.mkdir(parents=True)
        (d / "video.json").write_text(json.dumps({"file": "video.mp4", "bytes": 4,
                                                  "retention": {"years": 5, "keep_until": "2031-12-07"}}), encoding="utf-8")
        until = dt.date(2031, 12, 7)
        self.assertEqual([r["due"] for r in retention_report.report(self.tmp / "data", until)], [False], "not on the day itself")
        self.assertEqual([r["due"] for r in retention_report.report(self.tmp / "data", until + dt.timedelta(days=1))], [True])
        bad = self.tmp / "data" / "OLD" / "trials" / "t1" / "a009"
        bad.mkdir(parents=True)
        (bad / "video.json").write_text('{"retention": {"keep_until": "soon"}}', encoding="utf-8")
        self.assertIn("unreadable", next(r["note"] for r in retention_report.report(self.tmp / "data", until) if "a009" in r["path"]),
                      "one bad record never stops the report (R59-F06)")


class WorkspaceTest(unittest.TestCase):
    """Operator notes, export, capture state (ui/ux.md 5)."""
    setUp, tearDown = ServerTest.setUp, ServerTest.tearDown
    req, session, claim = ServerTest.req, ServerTest.session, ServerTest.claim

    def test_notes_are_timestamped_operator_only_and_logged(self):
        cap = self.session("N1")
        self.assertEqual(self.req("POST", "/api/op/note", {"session_id": "N1", "text": "participant coughed"}, cap=cap)[0], 403)
        self.assertEqual(self.req("POST", "/api/op/note", {"session_id": "N1", "text": ""}, op="OP")[0], 400)
        self.assertEqual(self.req("POST", "/api/op/note", {"session_id": "N1", "text": "participant coughed"}, op="OP")[0], 200)
        st = self.req("GET", "/api/op/state?session_id=N1", op="OP")[1]
        self.assertEqual(st["operator_notes"][0]["text"], "participant coughed")
        self.assertRegex(st["operator_notes"][0]["t"], r"^\d{4}-\d\d-\d\dT")
        events = [json.loads(l) for l in (self.tmp / "data" / "N1" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertIn("operator_note", [e["kind"] for e in events])

    def test_a_stop_closes_capture(self):
        cap = self.session("K1")
        self.claim(cap)
        ev = lambda e: self.req("POST", "/api/ipad/event", {"instance": "pA", "event": e}, cap=cap)   # noqa: E731
        ev({"kind": "camera_on", "mode": "record"})
        self.assertTrue(self.req("GET", "/api/op/state?session_id=K1", op="OP")[1]["camera"]["on"])
        ev({"kind": "capture_closed_after_stop", "attempt_id": "a001"})
        st = self.req("GET", "/api/op/state?session_id=K1", op="OP")[1]
        self.assertFalse(st["ipad_ready"], "the next trial needs the labelled re-enable")
        self.assertFalse(st["camera"]["on"], "a Stop closes the camera too")
        ev({"kind": "camera_failed", "error": "NotAllowedError"})
        self.assertEqual(self.req("GET", "/api/op/state?session_id=K1", op="OP")[1]["camera"]["fault"], "NotAllowedError")
        # Recording again in a later story clears the earlier fault (R68-F02).
        ev({"kind": "audio_enabled"})
        self.assertEqual(self.req("POST", "/api/op/action", {"session_id": "K1", "kind": "start_trial", "trial_id": "t1"},
                                  op="OP")[0], 200)
        ev({"kind": "trial_started", "action_id": 1, "video_recording": True})
        cam = self.req("GET", "/api/op/state?session_id=K1", op="OP")[1]["camera"]
        self.assertEqual((cam["recording"], cam["fault"]), (True, None))

    def test_the_behaviour_page_and_its_sheets_are_operator_only(self):
        self.assertEqual(self.req("GET", "/experiment/behavior.html")[0], 200)
        self.assertEqual(self.req("GET", "/experiment/behavior_core.js")[0], 200)
        cap = self.session("B1")
        body = {"session_id": "B1", "trial_id": "t1", "attempt_id": "a001", "name": "S1", "sheet": {}, "replaces": None}
        self.assertEqual(self.req("POST", "/api/op/score/behavior", body)[0], 403)
        self.assertEqual(self.req("POST", "/api/op/score/behavior", body, cap=cap)[0], 403)
        self.assertEqual(self.req("POST", "/api/op/score/behavior", body, op="OP")[0], 404, "no such attempt")
        self.assertEqual(self.req("POST", "/api/op/score/behavior", {**body, "sheet": None}, op="OP")[0], 400)

    def test_export_writes_summary_tables_outside_the_repo_and_is_operator_only(self):
        self.session("E1")
        self.assertEqual(self.req("POST", "/api/op/export", {})[0], 403)
        st, r = self.req("POST", "/api/op/export", {}, op="OP")
        self.assertEqual(st, 200, r)
        self.assertTrue(Path(r["folder"]).is_relative_to(self.tmp / "data"))
        self.assertIn("summary.json", r["files"])
        self.assertFalse(any(f.endswith((".wav", ".mp4", ".webm")) for f in r["files"]), "no media")
        info = self.req("GET", "/api/op/sessions", op="OP")[1]
        self.assertIn("status", info["ratings"])
        self.assertIn("allocation", info)


class VoiceSetTest(unittest.TestCase):
    """Every rendered voice set is a session option; the session fixes one (2026-12-07)."""
    req = ServerTest.req

    def setUp(self):
        ServerTest.setUp(self)
        self.sets = self.tmp / "voices"
        for key in ("aivisspeech-1", "nemo-2"):
            (self.sets / key).mkdir(parents=True)
            make_dev_stimuli.build(self.sets / key)
        man = json.loads((self.sets / "nemo-2" / "manifest.json").read_text(encoding="utf-8"))
        man["voice"] = {"voice": "女声3", "style": "ノーマル", "speed": 1.1, "engine_label": "VOICEVOX Nemo"}
        # This set's clips differ from every other set's, so a clip served from the wrong folder
        # is caught (R59-F05).
        import hashlib
        for c in man["clips"].values():
            f = self.sets / "nemo-2" / c["file"]
            data = f.read_bytes() + b"nemo-2"
            f.write_bytes(data)
            c["sha256"] = hashlib.sha256(data).hexdigest()
        (self.sets / "nemo-2" / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["voice_sets_dir"] = self.sets

    tearDown = ServerTest.tearDown

    def test_a_set_rendered_again_during_a_session_serves_the_sessions_own_clips_from_the_archive(self):
        import shutil as sh
        import stimulus_archive
        st, out = self.req("POST", "/api/op/session", {"session_id": "VS2", "plan": PLAN, "voice_set": "nemo-2"}, op="OP")
        cap = out["ipad_capability"]
        rec = json.loads((self.tmp / "data" / "VS2" / "session.json").read_text(encoding="utf-8"))
        clip = next(iter(rec["stimuli"]["clips"].values()))["file"]
        original = (self.sets / "nemo-2" / clip).read_bytes()
        self.assertEqual(self.req("GET", f"/stimuli/{clip}", cap=cap)[0], 200)
        kept = stimulus_archive.archive_set(self.sets / "nemo-2")
        (self.sets / "nemo-2" / clip).write_bytes(b"rendered again")
        st, body = self.req("GET", f"/stimuli/{clip}", cap=cap)
        self.assertEqual((st, body), (200, original))
        # The set missing from the server altogether (R64-F03): the archive still serves it.
        self.httpd.RequestHandlerClass.cfg["stimulus_sets"].pop("nemo-2", None)
        sh.rmtree(self.sets / "nemo-2")
        self.assertEqual(self.req("GET", f"/stimuli/{clip}", cap=cap), (200, original))
        sh.rmtree(kept)
        self.assertEqual(self.req("GET", f"/stimuli/{clip}", cap=cap)[0], 404, "nothing kept: not found")

    def test_sets_are_listed_chosen_per_session_and_served_from_their_own_folder(self):
        info = self.req("GET", "/api/op/sessions", op="OP")[1]
        rows = {v["key"]: v for v in info["voice_sets"]}
        self.assertEqual(set(rows), {"aivisspeech-1", "nemo-2"})
        self.assertEqual((rows["nemo-2"]["voice"], rows["nemo-2"]["speed"]), ("女声3", 1.1))
        st, out = self.req("POST", "/api/op/session", {"session_id": "VS1", "plan": PLAN, "voice_set": "nemo-2"}, op="OP")
        self.assertEqual(st, 200, out)
        rec = json.loads((self.tmp / "data" / "VS1" / "session.json").read_text(encoding="utf-8"))
        self.assertEqual((rec["stimuli_set"], rec["stimuli"]["voice"]["voice"]), ("nemo-2", "女声3"))
        cap = out["ipad_capability"]
        clip = next(iter(rec["stimuli"]["clips"].values()))["file"]
        st, body = self.req("GET", f"/stimuli/{clip}", cap=cap)
        self.assertEqual(st, 200)
        self.assertEqual(body, (self.sets / "nemo-2" / clip).read_bytes())
        self.assertNotEqual(body, (self.sets / "aivisspeech-1" / clip).read_bytes(), "the sets differ")
        # A session with the default clips gets the default bytes, never another set's.
        st, out2 = self.req("POST", "/api/op/session", {"session_id": "VS0", "plan": PLAN}, op="OP")
        st, body0 = self.req("GET", f"/stimuli/{clip}", cap=out2["ipad_capability"])
        self.assertEqual((st, body0 == body), (200, False))
        self.assertEqual(self.req("POST", "/api/op/session", {"session_id": "VS2", "plan": PLAN, "voice_set": "nope"},
                                  op="OP")[0], 409)
        # A changed file in the chosen set blocks a new session with it.
        (self.sets / "aivisspeech-1" / clip).write_bytes(b"RIFF changed")
        st, out = self.req("POST", "/api/op/session", {"session_id": "VS3", "plan": PLAN, "voice_set": "aivisspeech-1"}, op="OP")
        self.assertEqual(st, 409)
        self.assertIn("does not match", out["error"])


class StopAndEndTest(unittest.TestCase):
    """R57-F02, F11: a Stop makes the iPad not ready at once; the end of the session."""
    setUp, tearDown = ServerTest.setUp, ServerTest.tearDown
    req, session, claim = ServerTest.req, ServerTest.session, ServerTest.claim

    def act(self, kind, **kw):
        return self.req("POST", "/api/op/action", {"session_id": "Z1", "kind": kind, **kw}, op="OP")

    def test_a_start_right_after_a_stop_is_refused_until_audio_is_enabled_again(self):
        cap = self.session("Z1")
        self.claim(cap)
        self.assertEqual(self.act("start_trial", trial_id="t1")[0], 200)
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "trial_started", "action_id": 1}}, cap=cap)
        self.assertEqual(self.act("stop", reason="withdrawal")[0], 200)
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "trial_terminal", "attempt_id": "a001",
                                                                        "reason": "ABORTED"}}, cap=cap)
        st, out = self.act("start_trial", trial_id="r1")
        self.assertEqual(st, 409, "no start before the labelled re-enable")
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "audio_enabled"}}, cap=cap)
        self.assertEqual(self.act("start_trial", trial_id="r1")[0], 200)

    def test_a_participant_stop_report_makes_the_ipad_not_ready(self):
        cap = self.session("Z1")
        self.claim(cap)
        self.act("start_trial", trial_id="t1")
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "participant_stop", "attempt_id": "a001"}}, cap=cap)
        self.assertFalse(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["ipad_ready"])

    def test_state_reports_apply_in_the_ipads_order_r58_f02(self):
        cap = self.session("Z1")
        self.claim(cap, enable=False)
        ev = lambda e: self.req("POST", "/api/ipad/event", {"instance": "pA", "event": e}, cap=cap)   # noqa: E731
        ev({"kind": "audio_enabled", "seq": 7})
        ev({"kind": "capture_closed_after_stop", "attempt_id": "a001", "seq": 5})      # older, retried late
        st = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual((st["mic_open"], st["ipad_ready"]), (True, True), "a late report never undoes a newer one")

    def test_the_completion_mark_is_bound_to_the_open_answer(self):
        """Refused before an answer opens and after it closes; while open, the relayed mark names
        the question and version the iPad reported (DEVELOPMENT_PLAN.md)."""
        cap = self.session("Z1")
        self.claim(cap)
        ev = lambda e: self.req("POST", "/api/ipad/event", {"instance": "pA", "event": e}, cap=cap)   # noqa: E731
        self.act("start_trial", trial_id="t1")
        ev({"kind": "trial_started", "action_id": 1})
        st, out = self.act("completion_mark")
        self.assertEqual(st, 409, "during the story or a question")
        self.assertIn("no answer is open", out["error"])
        ev({"kind": "answer_open", "attempt_id": "a001", "question": 1, "question_id": "question_1", "version": 1,
            "cap_s": 90, "budget_used_s": 0})
        self.clock.t += 12
        s = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual((s["active"]["answer"]["question"], s["answer_elapsed_s"]), (1, 12.0))
        st, act = self.act("completion_mark")
        self.assertEqual((st, act["question_id"], act["version"], act["attempt_id"]), (200, "question_1", 1, "a001"))
        ev({"kind": "answer_closed", "attempt_id": "a001", "question": 1, "question_id": "question_1", "version": 1,
            "route": "researcher_mark", "no_speech": False, "budget_used_s": 12})
        self.assertEqual(self.act("completion_mark")[0], 409, "after the answer closed")
        s = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual(s["questions"]["t1"]["1"]["route"], "researcher_mark")
        self.assertEqual(s["active"]["budget_used_s"], 12)
        # A report from another attempt changes nothing.
        ev({"kind": "answer_open", "attempt_id": "a999", "question": 2, "question_id": "question_2", "version": 2})
        self.assertIsNone(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["active"]["answer"])

    def test_retried_answer_reports_never_rebind_the_mark_to_an_older_answer_r61_f02(self):
        cap = self.session("Z1")
        self.claim(cap)
        ev = lambda e: self.req("POST", "/api/ipad/event", {"instance": "pA", "event": e}, cap=cap)   # noqa: E731
        self.act("start_trial", trial_id="t1")
        ev({"kind": "trial_started", "action_id": 1})
        q = lambda k, v: {"attempt_id": "a001", "question": k, "question_id": f"question_{k}", "version": v}   # noqa: E731
        ev({"kind": "answer_open", **q(2, 2), "cap_s": 90})
        ev({"kind": "answer_open", **q(1, 1), "cap_s": 90})                  # Q1's open, retried late
        ev({"kind": "answer_closed", **q(1, 1), "route": "participant_button"})   # Q1's close, late
        st = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual(st["active"]["answer"]["question_id"], "question_2", "the newer answer stays open")
        self.assertEqual(self.act("completion_mark")[1]["question_id"], "question_2")
        ev({"kind": "answer_closed", **q(3, 3), "route": "answer_cap"})       # Q3 closed before its open arrived
        ev({"kind": "answer_open", **q(3, 3), "cap_s": 60})
        self.assertIsNone(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["active"]["answer"], "never reopened")
        ev({"kind": "completion_applied", "action_id": 2, "attempt_id": "a001", "question_id": "question_2", "accepted": False})
        self.assertIn("was not applied on the iPad", self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["notes"][-1])

    def test_question_keys_must_be_three_distinct_clips_r61_f06(self):
        clips = {k: {} for k in ("a", "b", "c")}
        self.assertEqual(es.question_keys({"clips": clips, "questions": {"S01": ["a", "b", "c"]}}, "S01"), ["a", "b", "c"])
        for bad in (["a", "b"], ["a", "a", "b"], ["a", "b", "x"], "abc"):
            self.assertIsNone(es.question_keys({"clips": clips, "questions": {"S01": bad}}, "S01"), bad)

    def test_a_voice_set_without_question_clips_needs_attention_r61_f07(self):
        stim = self.tmp / "stim"
        man = json.loads((stim / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(es.check_stimuli(stim)[1], [])
        man.pop("questions")
        (stim / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        self.assertTrue(any("no question clips" in p for p in es.check_stimuli(stim)[1]))

    def test_the_microphone_check_result_reaches_the_researcher_page(self):
        cap = self.session("Z1")
        self.claim(cap)
        ev = lambda e: self.req("POST", "/api/ipad/event", {"instance": "pA", "event": e}, cap=cap)   # noqa: E731
        self.assertIsNone(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["mic_check"])
        ev({"kind": "mic_check", "verdict": "too_quiet", "speech_dbfs": -58.2, "noise_dbfs": -66.0, "snr_db": 7.8})
        st = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual(st["mic_check"]["verdict"], "too_quiet")
        self.assertIn("move the iPad closer", st["notes"][-1])
        ev({"kind": "mic_check", "verdict": "good", "speech_dbfs": -31.0, "noise_dbfs": -66.0, "snr_db": 35.0, "seq": 5})
        self.assertEqual(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["mic_check"]["verdict"], "good")
        # An older check retried late never replaces the newer one (R66-F02).
        ev({"kind": "mic_check", "verdict": "too_quiet", "speech_dbfs": -60.0, "noise_dbfs": -66.0, "snr_db": 6.0, "seq": 4})
        self.assertEqual(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["mic_check"]["verdict"], "good")
        # A retried, older "microphone on" never wipes a check made after it (R67-F01).
        ev({"kind": "audio_enabled", "seq": 3})
        self.assertEqual(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["mic_check"]["verdict"], "good")
        # The microphone turned on again: the earlier check no longer applies.
        ev({"kind": "audio_enabled", "seq": 7})
        self.assertIsNone(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["mic_check"])
        ev({"kind": "mic_check", "verdict": "good", "speech_dbfs": -31.0, "noise_dbfs": -66.0, "snr_db": 35.0, "seq": 6})
        self.assertIsNone(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["mic_check"], "from before this opening")
        ev({"kind": "mic_check", "verdict": "no_input", "speech_dbfs": None, "noise_dbfs": None, "snr_db": None, "seq": 8})
        st = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual(st["mic_check"]["verdict"], "no_input")
        self.assertIn("no sound from the microphone", st["notes"][-1])
        self.assertEqual(self.req("GET", "/src/experiment/miccheck.js")[0], 200)

    def test_stop_is_available_outside_a_trial(self):
        cap = self.session("Z1")
        self.claim(cap)
        st, act = self.act("stop")
        self.assertEqual((st, act["kind"], act.get("attempt_id")), (200, "stop", None))
        self.assertFalse(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["ipad_ready"])

    def test_a_stop_that_met_an_unstarted_trial_clears_it_r59_f01(self):
        cap = self.session("Z1")
        self.claim(cap)
        self.act("start_trial", trial_id="t1")                    # never begun on the iPad
        self.act("stop", reason="withdrawal")
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "stop_without_running_trial",
                                                                        "action_id": 2, "attempt_id": "a001"}}, cap=cap)
        st = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertIsNone(st["active"], "not run, even if the start_refused report was lost")
        self.assertNotIn("t1", st["done"])

    def test_a_late_participant_stop_report_never_undoes_a_newer_re_enable_r59_f03(self):
        cap = self.session("Z1")
        self.claim(cap, enable=False)
        ev = lambda e: self.req("POST", "/api/ipad/event", {"instance": "pA", "event": e}, cap=cap)   # noqa: E731
        ev({"kind": "audio_enabled", "seq": 9})
        ev({"kind": "participant_stop", "attempt_id": "a001", "seq": 4})
        self.assertTrue(self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]["ipad_ready"])

    def test_ending_the_session_closes_it(self):
        cap = self.session("Z1")
        self.claim(cap)
        self.assertEqual(self.act("end_session")[0], 200)
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "session_finished", "capture_closed": True}}, cap=cap)
        st = self.req("GET", "/api/op/state?session_id=Z1", op="OP")[1]
        self.assertEqual((st["finished"], st["mic_open"], st["ipad_ready"]), (True, False, False))
        self.req("POST", "/api/ipad/event", {"instance": "pA", "event": {"kind": "audio_enabled"}}, cap=cap)
        self.assertEqual(self.act("start_trial", trial_id="t1")[0], 409, "nothing runs after the end")
        self.assertEqual(self.act("break_start")[0], 409)

    def test_two_exports_in_one_second_both_succeed(self):
        self.session("Z1")
        a = self.req("POST", "/api/op/export", {}, op="OP")
        b = self.req("POST", "/api/op/export", {}, op="OP")
        self.assertEqual((a[0], b[0]), (200, 200))
        self.assertNotEqual(a[1]["folder"], b[1]["folder"])


if __name__ == "__main__":
    unittest.main()
