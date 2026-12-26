"""Local experiment server (goal.md sections 5, 9 and 10).

Serves the participant iPad page and the researcher page over HTTPS on the
room network, relays researcher actions to the iPad, and stores what the iPad
uploads under a research-data root outside the repository (session_store.py).
It never decides when a prompt plays: the iPad's page is the trial
controller.

    python tools/experiment_server.py --data-root D:/tanuki-data
    python tools/experiment_server.py --data-root D:/tanuki-data --dev-stimuli

Uses the bench certificate (tools/bench_server.py --make-cert): the iPad that
trusts the bench CA trusts this server.

Access (goal.md section 9):
- the operator credential is generated at launch and printed once; the
  researcher page holds it. It is required for every session action and
  every sensitive read;
- each session gets a participant-iPad capability when it is created. It is
  bound to that session and permits: reading the session's plan, claiming
  control, receiving relayed actions, reporting events, uploading recording
  chunks, finalising an attempt, and Stop. It cannot start a trial, mark
  completion, adjudicate or read other sessions. Those routes do not accept
  it;
- every request must name this server in Host; every state change must come
  from this server's Origin;
- one controlling iPad page per session. Another page may take over only
  after the controlling one has been silent for CLAIM_STALE_S (a reload);
  taking over during an active trial records a `controller_replaced` fault
  for that attempt, since its recording cannot be resumed.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import bench_server as bs  # noqa: E402
import allocation  # noqa: E402
import export_results  # noqa: E402
from session_store import SAFE_ID, SessionStore, StoreError, safe_id, MAX_CHUNK_BYTES, MAX_VIDEO_CHUNK_BYTES, video_ext  # noqa: E402
import behavior  # noqa: E402
import score_api  # noqa: E402
import replay_api  # noqa: E402
import stimulus_archive  # noqa: E402
import ratings  # noqa: E402

MAX_JSON = 4 * 1024 * 1024
# The attempt record carries the whole decision ledger, about 52 kB per second of a story
# (3.8 MB for 73 s, iPad 2026-12-26): a full 180 s of answers passes 12 MB.
MAX_RECORD_JSON = 64 * 1024 * 1024
POLL_S = 15.0
CLAIM_STALE_S = 5.0
# iPad reports that set the microphone state the researcher page shows (applied in the iPad's order).
STATE_REPORTS = ("audio_enabled", "break_shown", "capture_closed_after_stop", "session_finished", "enable_failed",
                 "camera_on", "camera_off", "camera_failed", "participant_stop")
# Saved video: optional for each participant, by a separate consent; in study sessions only once the
# amended protocol and consent form are approved (config/video_approval.json; decisions.md D15).
VIDEO_APPROVAL = ROOT / "config" / "video_approval.json"
CAMERA_MODES = ("off", "record")
VIDEO_FAILURE = ("stop_trial", "continue_audio_only")
# The question-based study (DEVELOPMENT_PLAN.md, 2026-12-09): every new session runs it. Sessions
# made before keep their records (no "protocol" field: the free-recall design) and stay readable.
PROTOCOL = "question-v1"
QUESTIONS_PER_STORY = 3
# 研究計画書 8-3 (revised 2026-12-08): recorded with every session; nothing is deleted automatically.
RETENTION = ("electronic data and backups: until the later of 5 years after the study ends and 3 years after "
             "the final publication of its results (研究計画書 8-3); signed consent and withdrawal forms are kept "
             "separately for 10 years after the study ends")
ACTIONS = ("start_trial", "completion_mark", "stop", "break_start", "break_end", "end_session")
# Why a trial was stopped (goal.md 6 priority 1; ui/ux.md 7). A rest request during recall stops
# the attempt; it is never paused and resumed.
STOP_REASONS = ("researcher", "rest", "withdrawal", "distress", "other")
TRIAL_TYPES = ("dialogue", "reference")
# The Tanuki the participant sees (src/experiment/avatar.js), chosen when the
# session is created and fixed for it, so every condition looks the same.
AVATARS = {"existing": "model/tanuki.gltf", "boy": "model/boy/tanuki_boy.gltf"}
DEFAULT_AVATAR = "existing"
ASSET_TYPES = {".js": "text/javascript; charset=utf-8", ".gltf": "model/gltf+json",
               ".bin": "application/octet-stream", ".webp": "image/webp"}
DEV_STIMULI = ROOT / ".dev-stimuli"
STUDY_STIMULI = ROOT / "stimuli" / "study"     # rendered by tools/voice_lab.py
VOICE_SETS = ROOT / "stimuli" / "voices"       # one complete set per voice (tools/render_voice_sets.py)


def check_voice_sets(directory: Path | None) -> dict:
    """{slug: {"dir", "manifest", "problems"}} for every rendered voice set (2026-12-07: every
    voice is kept as a session option at its rate-matched speed). Each set is checked like
    the single study set: every file present and matching its digest."""
    out = {}
    if directory is None or not directory.is_dir():
        return out
    for d in sorted(p for p in directory.iterdir() if p.is_dir() and (p / "manifest.json").is_file()):
        if not SAFE_ID.fullmatch(d.name):
            continue
        man, problems = check_stimuli(d)
        out[d.name] = {"dir": d, "manifest": man, "problems": problems}
    return out


def voice_set_summary(sets: dict) -> list[dict]:
    rows = []
    for key, v in sets.items():
        voice = ((v["manifest"] or {}).get("voice") or {})
        rows.append({"key": key, "voice": voice.get("voice"), "style": voice.get("style"), "speed": voice.get("speed"),
                     "engine": voice.get("engine_label") or voice.get("engine"), "kind": (v["manifest"] or {}).get("kind"),
                     "problems": v["problems"]})
    return rows


def routes(root: Path = ROOT) -> dict[str, tuple[Path, str]]:
    js = "text/javascript; charset=utf-8"
    html = "text/html; charset=utf-8"
    exp = root / "experiment"
    out = {
        "/experiment/ipad.html": (exp / "ipad.html", html),
        "/experiment/ipad.js": (exp / "ipad.js", js),
        "/experiment/researcher.html": (exp / "researcher.html", html),
        "/experiment/researcher.js": (exp / "researcher.js", js),
        "/experiment/score.html": (exp / "score.html", html),
        "/experiment/score.js": (exp / "score.js", js),
        "/experiment/score_core.js": (exp / "score_core.js", js),
        "/experiment/behavior.html": (exp / "behavior.html", html),
        "/experiment/behavior.js": (exp / "behavior.js", js),
        "/experiment/behavior_core.js": (exp / "behavior_core.js", js),
        "/experiment/replay.html": (exp / "replay.html", html),
        "/experiment/replay.js": (exp / "replay.js", js),
        "/experiment/capture-processor.js": (root / "tools" / "ipad_bench" / "capture-processor.js", js),
        "/src/bench/vad_core.js": (root / "src" / "bench" / "vad_core.js", js),
        "/src/bench/onset.js": (root / "src" / "bench" / "onset.js", js),
    }
    out["/experiment/avatar_view.js"] = (exp / "avatar_view.js", js)
    for name in ("pause", "trial", "questions", "runner", "capture", "upload", "avatar", "miccheck", "video"):
        out[f"/src/experiment/{name}.js"] = (root / "src" / "experiment" / f"{name}.js", js)
    for name in ("tanuki-lipsync", "formants", "bands", "body", "quality"):
        out[f"/src/{name}.js"] = (root / "src" / f"{name}.js", js)
    return out


def snapshot_routes(root: Path = ROOT) -> tuple[dict[str, tuple[Path, str, str]], list[str]]:
    """The renderer and both Tanuki models, from asset-provenance.json, as
    routes under /experiment/ -> (file, content type, pinned SHA-256), and what
    was refused. Checked again on every request, like the detector files."""
    manifest = root / "asset-provenance.json"
    if not manifest.exists():
        return {}, ["asset-provenance.json not found"]
    out, problems = {}, []
    for a in json.loads(manifest.read_text(encoding="utf-8"))["assets"]:
        rel = Path(a["path"])
        if rel.parts[0] not in ("model", "vendor") or ".." in rel.parts or rel.is_absolute():
            continue
        ctype = ASSET_TYPES.get(rel.suffix)
        if ctype is None:
            continue                       # export records and licences stay on disk
        src = root / rel
        if not src.exists():
            problems.append(f"{a['path']}: missing")
            continue
        if hashlib.sha256(src.read_bytes()).hexdigest() != a["sha256"]:
            problems.append(f"{a['path']}: SHA-256 does not match asset-provenance.json")
            continue
        out["/experiment/" + rel.as_posix()] = (src, ctype, a["sha256"])
    return out, problems


def available_avatars(served: dict) -> list[str]:
    """Models whose glTF and every file it names are served."""
    ok = []
    for name, gltf in AVATARS.items():
        route = "/experiment/" + gltf
        if route not in served:
            continue
        doc = json.loads(served[route][0].read_text(encoding="utf-8"))
        base = route.rsplit("/", 1)[0]
        uris = [b["uri"] for b in doc.get("buffers", [])] + [i["uri"] for i in doc.get("images", []) if "uri" in i]
        if all(f"{base}/{u}" in served for u in uris):
            ok.append(name)
    return ok


LANGUAGES = ("ja",)                 # the study is Japanese (研究計画書 5, 6-1)


def video_approval(path: Path = None) -> dict:
    """The video approval record (config/video_approval.json). Not approved when missing, unreadable or
    incomplete: approved must be true, approved_by and approved_at filled in, and consent_versions a
    list of version names (a single string would turn the check into a substring test; R68-F03)."""
    try:
        doc = json.loads(Path(path or VIDEO_APPROVAL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"approved": False, "problem": "config/video_approval.json cannot be read"}
    if not isinstance(doc, dict):
        return {"approved": False, "problem": "config/video_approval.json is not an object"}
    if doc.get("approved") is not True:
        return {**doc, "approved": False}
    versions = doc.get("consent_versions")
    if not (isinstance(versions, list) and versions and all(isinstance(v, str) and v.strip() for v in versions)):
        return {**doc, "approved": False, "problem": "consent_versions must be a list of consent form versions"}
    if not all(isinstance(doc.get(k), str) and doc[k].strip() for k in ("approved_by", "approved_at")):
        return {**doc, "approved": False, "problem": "approved_by and approved_at must be filled in"}
    return doc


def validate_setup(setup, *, dev: bool, approval: dict | None = None) -> dict:
    """The session setup (ui/ux.md 5 Setup; DEVELOPMENT_PLAN.md 2026-12-09): research ID, language,
    the researcher's confirmation that consent is documented elsewhere (no scans, no names here),
    and the two optional secondary-use permissions, and the camera. Saved video is optional for
    each participant, by a separate consent (decisions.md D15): mode "record" needs that consent
    ticked and a failure policy chosen in advance, and, in a study session, the amended protocol
    approved for the session's consent version (config/video_approval.json). A development session
    may omit the consent and may use the camera before that approval (never study data)."""
    setup = {} if setup is None else setup
    if not isinstance(setup, dict):
        raise StoreError("setup must be an object")
    out = {}
    pid = setup.get("participant_id")
    if pid not in (None, ""):
        out["participant_id"] = safe_id(pid, "participant id")
    lang = setup.get("language", "ja")
    if lang not in LANGUAGES:
        raise StoreError("the study is Japanese: language must be ja")
    out["language"] = lang
    c = setup.get("consent") or {}
    if not isinstance(c, dict):
        raise StoreError("consent must be an object")
    su = c.get("secondary_use") or {}
    if not isinstance(su, dict):
        raise StoreError("secondary_use must be an object")
    # Two separate optional permissions; anything not chosen is "not permitted" (consent form).
    consent = {"confirmed": c.get("confirmed") is True, "version": c.get("version") or None,
               "audio": c.get("audio") is True, "video": c.get("video") is True,
               "secondary_use": {"analysis_data": su.get("analysis_data") is True, "audio": su.get("audio") is True,
                                 "rule": "not selected = not permitted"}}
    if consent["version"] is not None and (not isinstance(consent["version"], str) or len(consent["version"]) > 64):
        raise StoreError("consent version must be short text")
    if not dev and not (consent["confirmed"] and consent["audio"] and consent["version"]):
        raise StoreError("a study session needs the consent confirmation: documented, its version, audio agreed")
    out["consent"] = consent
    cam = setup.get("camera") or {}
    if not isinstance(cam, dict):
        raise StoreError("camera must be an object")
    mode = cam.get("mode", "off")
    if mode not in CAMERA_MODES:
        raise StoreError(f"camera mode must be one of {', '.join(CAMERA_MODES)}")
    camera = {"mode": mode}
    if mode == "record":
        if not consent["video"]:
            raise StoreError("saved video needs the participant's separate video consent ticked in the setup")
        if cam.get("failure_policy") not in VIDEO_FAILURE:
            raise StoreError(f"saved video needs a failure policy chosen in advance: {', '.join(VIDEO_FAILURE)}")
        camera["failure_policy"] = cam["failure_policy"]
        if not dev:
            ap = approval if approval is not None else video_approval()
            versions = ap.get("consent_versions") if isinstance(ap.get("consent_versions"), list) else []
            if not (ap.get("approved") is True and consent["version"] in versions
                    and all(isinstance(ap.get(k), str) and ap[k].strip() for k in ("approved_by", "approved_at"))):
                raise StoreError("saved video in a study session needs the amended protocol approved for this consent "
                                 "form version (config/video_approval.json); use a development session until then")
            camera["approval"] = {k: ap.get(k) for k in ("approved_by", "approved_at")}
    out["camera"] = camera
    return out


def question_keys(stimuli: dict | None, story_id: str) -> list[str] | None:
    """The clip keys of a story's three questions in the manifest, or None."""
    qs = ((stimuli or {}).get("questions") or {})
    keys = qs.get(story_id) or qs.get("*")
    clips = (stimuli or {}).get("clips") or {}
    if not isinstance(keys, list) or len(keys) != QUESTIONS_PER_STORY or len(set(keys)) != len(keys)             or not all(isinstance(k, str) and k in clips for k in keys):
        return None
    return keys


def validate_plan(plan) -> list[dict]:
    """A development trial plan: [{trial_id, story_id, type, threshold_s?}].
    The frozen allocation (M2) will replace it; until then each session
    records that its plan is a development plan."""
    if not isinstance(plan, list) or not plan or len(plan) > 20:
        raise StoreError("plan must be a list of 1-20 trials")
    seen, out = set(), []
    for t in plan:
        if not isinstance(t, dict):
            raise StoreError("each trial must be an object")
        tid = safe_id(t.get("trial_id"), "trial id")
        if tid in seen:
            raise StoreError("duplicate trial id")
        seen.add(tid)
        if t.get("type") not in TRIAL_TYPES:
            raise StoreError("trial type must be dialogue or reference")
        rec = {"trial_id": tid, "story_id": safe_id(t.get("story_id"), "story id"), "type": t["type"]}
        if t.get("practice") is True:
            if t["type"] != "reference":
                raise StoreError("the practice trial plays no encouragement (type reference)")
            rec["practice"] = True                      # unscored (goal.md 3)
        if isinstance(t.get("position"), int) and not isinstance(t.get("position"), bool):
            rec["position"] = t["position"]
        if t["type"] == "dialogue":
            th = t.get("threshold_s")
            if not isinstance(th, (int, float)) or isinstance(th, bool) or not 0 < th <= 10:
                raise StoreError("a dialogue trial needs threshold_s in (0, 10]")
            rec["threshold_s"] = float(th)
        out.append(rec)
    return out


class Relay:
    """In-memory session runtime: relayed actions, the controlling iPad and
    the active trial. Everything that matters is also written to events.jsonl."""

    def __init__(self, store: SessionStore, clock=time.monotonic):
        self.store = store
        self.clock = clock
        self.cond = threading.Condition()
        self.sessions: dict[str, dict] = {}
        self.caps: dict[str, str] = {}        # capability digest -> session id
        self.version = 0

    def _bump(self):
        self.version += 1
        self.cond.notify_all()

    def create(self, session_id: str, plan, *, dev: bool, stimuli: dict | None,
               avatar: str = DEFAULT_AVATAR, avatars: tuple | list = tuple(AVATARS), setup=None,
               kind: str | None = None, allocation_info: dict | None = None, stimuli_set: str | None = None) -> dict:
        plan = validate_plan(plan)
        setup = validate_setup(setup, dev=dev)
        if stimuli is not None:
            missing = [t["story_id"] for t in plan if question_keys(stimuli, t["story_id"]) is None]
            if missing:
                raise StoreError(f"these clips have no three question clips for {', '.join(sorted(set(missing)))}: "
                                 "render the voice set again (tools/render_voice_sets.py)", 409)
        if avatar not in AVATARS:
            raise StoreError(f"unknown avatar; one of {', '.join(AVATARS)}")
        if avatar not in avatars:
            raise StoreError(f"the {avatar} model is not available on this server", 409)
        cap = secrets.token_hex(24)       # letters and digits only: a link survives chat formatting
        digest = hashlib.sha256(cap.encode()).hexdigest()
        with self.cond:
            self.store.create_session(session_id, {
                "plan": plan, "plan_kind": kind or ("development" if dev else "allocation"),
                **({"allocation": allocation_info} if allocation_info else {}),
                **({"stimuli_set": stimuli_set} if stimuli_set else {}),
                "protocol": PROTOCOL, "retention": RETENTION,
                "stimuli": stimuli, "avatar": avatar, "ipad_capability_sha256": digest, "setup": setup,
                **({"participant_id": setup["participant_id"]} if "participant_id" in setup else {})})
            self.sessions[session_id] = {"actions": [], "claim": None, "last_seen": None,
                                         "polls": 0, "poll_started": None, "ipad_ready": False,
                                         "active": None, "done": {}, "attempts": 0,
                                         "uploads": {}, "notes": [], "on_break": None,
                                         "questions": {}, "operator_notes": [],
                                         "camera": {"on": False, "fault": None, "recording": False}, "videos": {}}
            self.caps[digest] = session_id
            self._bump()
        return {"session_id": session_id, "ipad_capability": cap}

    def session_for_cap(self, cap: str) -> str | None:
        if not cap:
            return None
        digest = hashlib.sha256(cap.encode()).hexdigest()
        for known, sid in self.caps.items():
            if hmac.compare_digest(known, digest):
                return sid
        return None

    def rt(self, session_id: str) -> dict:
        rt = self.sessions.get(session_id)
        if rt is None:
            raise StoreError("no such session", 404)
        return rt

    # --- operator ------------------------------------------------------------

    def action(self, session_id: str, kind: str, trial_id: str | None = None, reason: str | None = None) -> dict:
        if kind not in ACTIONS:
            raise StoreError("unknown action")
        if kind == "stop" and reason is not None and reason not in STOP_REASONS:
            raise StoreError(f"stop reason must be one of {', '.join(STOP_REASONS)}")
        with self.cond:
            rt = self.rt(session_id)
            plan = {t["trial_id"]: t for t in self.store.session(session_id)["plan"]}
            if rt["claim"] is None:
                raise StoreError("no iPad is controlling this session", 409)
            if rt.get("finished"):
                raise StoreError("the session has ended", 409)
            if kind == "end_session":
                # The end of the visit (ui/ux.md 4 Finished; R57-F11): capture closes on the iPad.
                if rt["active"] is not None:
                    raise StoreError("a trial is active: stop it first", 409)
                payload = {}
            elif kind in ("break_start", "break_end"):
                # Breaks are between trials only (ui/ux.md 7): a rest request during a trial is a Stop.
                if rt["active"] is not None:
                    raise StoreError("a trial is active: stop it first (a trial is never paused)", 409)
                if kind == "break_start" and rt["on_break"] is not None:
                    raise StoreError("already on a break", 409)
                if kind == "break_end" and rt["on_break"] is None:
                    raise StoreError("not on a break", 409)
                if kind == "break_end" and not rt["on_break"]["confirmed"]:
                    # The iPad is still closing capture; ending now could leave it stuck (R54-F01).
                    raise StoreError("the iPad has not yet confirmed the break (microphone closing): wait a moment", 409)
                payload = {}
            elif kind == "start_trial":
                if rt["on_break"] is not None:
                    raise StoreError("on a break: end the break first", 409)
                if not rt["ipad_ready"]:
                    raise StoreError("the iPad has not enabled audio yet", 409)
                if rt["active"] is not None:
                    raise StoreError("a trial is already active", 409)
                if trial_id not in plan:
                    raise StoreError("trial not in this session's plan", 404)
                if trial_id in rt["done"]:
                    raise StoreError("trial already run; a rerun needs a recorded protocol decision", 409)
                rt["attempts"] += 1
                attempt_id = f"a{rt['attempts']:03d}"
                rt["active"] = {"trial_id": trial_id, "attempt_id": attempt_id, "started": False,
                                "action_id": len(rt["actions"]) + 1}
                payload = {"trial": plan[trial_id], "attempt_id": attempt_id}
            elif kind == "stop" and rt["active"] is None:
                # Stop is available outside trials too (DEVELOPMENT_PLAN.md): the iPad closes capture.
                payload = {"reason": reason or "researcher"}
                rt["ipad_ready"] = False
            else:
                if rt["active"] is None:
                    raise StoreError("no active trial", 409)
                payload = {"trial_id": rt["active"]["trial_id"], "attempt_id": rt["active"]["attempt_id"]}
                if kind == "completion_mark":
                    # Bound to the answer the iPad reports open: refused before an answer period and
                    # after it closed (DEVELOPMENT_PLAN.md); the iPad checks the same binding again.
                    ans = rt["active"].get("answer")
                    if not ans:
                        raise StoreError("no answer is open: the completion mark applies only while the "
                                         "participant is answering", 409)
                    payload.update(question_id=ans["question_id"], version=ans["version"])
                if kind == "stop":
                    payload["reason"] = reason or "researcher"
                    # A Stop closes capture on the iPad; no trial starts until the labelled
                    # re-enable, whatever arrives in between (R57-F02).
                    rt["ipad_ready"] = False
            act = {"id": len(rt["actions"]) + 1, "kind": kind, **payload}
            if kind == "break_start":
                # Not confirmed until the iPad reports it closed capture (R53-F02, F03); the iPad
                # must enable audio again after the break, so it is not ready until then.
                rt["on_break"] = {"since_action": act["id"], "since": self.clock(), "confirmed": False}
                rt["ipad_ready"] = False
            elif kind == "break_end":
                rt["on_break"] = None
            elif kind == "end_session":
                rt["finished"] = True
                rt["ipad_ready"] = False
            rt["actions"].append(act)
            self.store.append_event(session_id, {"kind": "operator_action", "action": act})
            self._bump()
            return act

    def _answer_elapsed(self, rt: dict) -> float | None:
        """Seconds since the iPad reported the open answer, on the server clock (display only)."""
        ans = (rt.get("active") or {}).get("answer")
        return None if not ans else round(self.clock() - ans["received"], 1)

    def state(self, session_id: str) -> dict:
        rt = self.rt(session_id)
        last = rt["last_seen"]
        rec = self.store.session(session_id)
        return {"session_id": session_id, "version": self.version,
                "plan": rec["plan"], "plan_kind": rec.get("plan_kind"), "allocation": rec.get("allocation"),
                "setup": rec.get("setup"), "participant_id": rec.get("participant_id"),
                "protocol": rec.get("protocol"), "questions": rt.setdefault("questions", {}),
                "mic_check": rt.get("mic_check"),
                "camera": rt.setdefault("camera", {"on": False, "fault": None, "recording": False}),
                "videos": rt.setdefault("videos", {}),
                "answer_elapsed_s": self._answer_elapsed(rt),
                "operator_notes": rt.setdefault("operator_notes", [])[-50:],
                "mic_open": bool(rt.get("mic_open")), "finished": bool(rt.get("finished")),
                "avatar": rec.get("avatar", DEFAULT_AVATAR),
                "claimed": rt["claim"] is not None, "ipad_ready": rt["ipad_ready"],
                "ipad_silent_s": None if last is None else round(self.clock() - last, 1),
                "active": rt["active"], "done": rt["done"], "uploads": rt["uploads"],
                "finalize_failed": rt.setdefault("finalize_failed", []),
                "on_break": rt["on_break"] is not None,
                "break_confirmed": bool(rt["on_break"] and rt["on_break"]["confirmed"]),
                "notes": rt["notes"][-20:], "actions": len(rt["actions"])}

    def wait(self, after: int, timeout: float = POLL_S) -> int:
        with self.cond:
            self.cond.wait_for(lambda: self.version > after, timeout=timeout)
            return self.version

    # --- iPad ----------------------------------------------------------------------

    def claim(self, session_id: str, instance: str) -> dict:
        instance = safe_id(instance, "instance id")
        with self.cond:
            rt = self.rt(session_id)
            now = self.clock()
            c = rt["claim"]
            if c and c != instance:
                recent = rt["last_seen"] is not None and now - rt["last_seen"] < CLAIM_STALE_S
                polling = rt["polls"] > 0 and now - rt["poll_started"] < POLL_S + 1
                if recent or polling:
                    raise StoreError("another page controls this session", 409)
                self.store.append_event(session_id, {"kind": "controller_replaced", "old": c, "new": instance,
                                                     "active": rt["active"]})
                if rt["active"] is not None:
                    a = rt["active"]
                    rt["done"][a["trial_id"]] = {"attempt_id": a["attempt_id"], "reason": "FAULT",
                                                 "fault": "controller_replaced", "by": "server"}
                    rt["notes"].append(f"{a['trial_id']}: controller page replaced during the trial (fault)")
                    rt["active"] = None
            rt["claim"] = instance
            rt["last_seen"] = now
            rt["ipad_ready"] = False        # the new page must enable audio again
            if rt["on_break"]:
                rt["on_break"]["confirmed"] = False      # the new page confirms it shows the break
            self._bump()
            # The break state comes with the claim, so a page reloaded around a break cannot miss
            # one started between its session read and its claim (R54-F02).
            brk = rt["on_break"]
            return {"claimed": True, "after": len(rt["actions"]), "on_break": brk is not None,
                    "break_action": brk["since_action"] if brk else None}

    def _check_claim(self, rt: dict, instance: str, *, touch: bool = True):
        if rt["claim"] != instance:
            raise StoreError("this page does not control the session", 409)
        if touch:
            rt["last_seen"] = self.clock()

    def poll(self, session_id: str, instance: str, after: int, timeout: float = POLL_S) -> list[dict]:
        with self.cond:
            rt = self.rt(session_id)
            self._check_claim(rt, instance)
            rt["polls"] += 1
            rt["poll_started"] = self.clock()
            try:
                self.cond.wait_for(lambda: len(rt["actions"]) > after or rt["claim"] != instance, timeout=timeout)
            finally:
                rt["polls"] -= 1
            # Waking proves nothing about the page: do not refresh last_seen.
            self._check_claim(rt, instance, touch=False)
            return rt["actions"][after:]

    def heartbeat(self, session_id: str, instance: str) -> dict:
        """Liveness during a trial; updates last-seen, not the event log."""
        with self.cond:
            self._check_claim(self.rt(session_id), instance)
            return {"ok": True}

    def report(self, session_id: str, instance: str, event: dict) -> dict:
        """An iPad state report: recorded against the action that caused it."""
        if not isinstance(event, dict) or not isinstance(event.get("kind"), str):
            raise StoreError("event needs a kind")
        with self.cond:
            rt = self.rt(session_id)
            self._check_claim(rt, instance)
            rec = {"kind": "ipad_event", "event": event}
            expects = {"trial_started": "start_trial", "completion_applied": "completion_mark",
                       "stop_applied": "stop", "break_shown": "break_start",
                       "break_ended": "break_end"}.get(event["kind"])
            if expects:
                aid = event.get("action_id")
                match = next((a for a in rt["actions"] if a["id"] == aid), None)
                if match is None or match["kind"] != expects:
                    rec["unmatched"] = True
                    rt["notes"].append(f"iPad reported {event['kind']} with no matching action")
            a = rt["active"]
            if event["kind"] == "trial_started" and a and not rec.get("unmatched"):
                a["started"] = True
            if event["kind"] == "trial_terminal" and a and event.get("attempt_id") == a["attempt_id"]:
                rt["done"][a["trial_id"]] = {"attempt_id": a["attempt_id"], "reason": event.get("reason"),
                                             "by": "ipad"}
                rt["active"] = None
            if event["kind"] == "break_shown" and rt["on_break"] and not rec.get("unmatched") \
                    and event.get("capture_closed") is True \
                    and event.get("action_id") == rt["on_break"]["since_action"]:     # this break only (R54-F01)
                rt["on_break"]["confirmed"] = True
            stale = self._stale(rt, instance, event)
            if event["kind"] == "audio_enabled" and rt["on_break"] is None and not rt.get("finished") and not stale:
                rt["ipad_ready"] = True
            if event["kind"] == "enable_failed":
                rt["ipad_ready"] = False
            if event["kind"] == "start_refused" and a and event.get("action_id") == a.get("action_id"):
                rt["notes"].append(f"{a['trial_id']}: the iPad refused the start ({event.get('reason')}); not run")
                rt["active"] = None
            if event["kind"] == "stop_without_running_trial" and a and not a.get("started") \
                    and event.get("attempt_id") == a["attempt_id"]:
                # A Stop met a start the iPad never began (R58-F01): not run, whatever became of
                # the iPad's start_refused report (R59-F01).
                rt["notes"].append(f"{a['trial_id']}: stopped before it began; not run")
                rt["active"] = None
            if event["kind"] == "finalize_failed" and event.get("attempt_id") not in rt.setdefault("finalize_failed", []) \
                    and not any(k.endswith(f"/{event.get('attempt_id')}") for k in rt["uploads"]):
                rt["finalize_failed"].append(event.get("attempt_id"))
                rt["notes"].append(f"{event.get('attempt_id')}: the recording is not saved as a finished story yet; "
                                   "keep the iPad page open, it keeps trying")
            if event["kind"] == "participant_stop" and a:
                rt["notes"].append(f"{a['trial_id']}: Stop pressed on the iPad")
            if event["kind"] == "participant_stop" and not stale:
                rt["ipad_ready"] = False                                   # R57-F02; in order (R59-F03)
            # The microphone as the iPad reports it, separate from "ready" (R57-F05), applied in the
            # iPad's own order: a late, retried report never undoes a newer one (R58-F02).
            if event["kind"] == "audio_enabled" and not stale:
                rt["mic_open"] = True
            if event["kind"] in ("break_shown", "capture_closed_after_stop", "session_finished", "enable_failed") and not stale:
                rt["mic_open"] = False
            if event["kind"] == "session_finished":
                rt["ipad_ready"] = False
            # Camera and capture state as the iPad reports it (ui/ux.md 5: separate states).
            cam = rt.setdefault("camera", {"on": False, "fault": None, "recording": False})
            if event["kind"] == "camera_on" and not stale:
                cam.update(on=True, fault=None)
            if event["kind"] in ("camera_off", "session_finished") and not stale:
                cam.update(on=False, recording=False)
            if event["kind"] == "camera_failed":
                cam.update(on=False, fault=str(event.get("error", "camera failed"))[:200])
                rt["notes"].append(f"camera could not start: {cam['fault']}")
            if event["kind"] == "video_fault":
                cam.update(fault=str(event.get("fault"))[:200], recording=False)
                rt["notes"].append(f"video fault during {event.get('attempt_id')}: {event.get('fault')} "
                                   f"(policy {event.get('policy')})")
            if event["kind"] == "trial_started" and not rec.get("unmatched"):
                # As the iPad says: a recorder that failed at the start is not recording (R58-F03).
                cam["recording"] = bool(event.get("video_recording"))
                if cam["recording"]:
                    cam["fault"] = None          # recording again: the earlier fault is over (R68-F02)
            if event["kind"] in ("trial_terminal", "break_shown", "capture_closed_after_stop"):
                cam["recording"] = False
            if event["kind"] in ("break_shown", "capture_closed_after_stop") and not stale:
                cam["on"] = False
            # The question-based study: which answer is open, and how each ended (iPad reports).
            # These reports are retried by the iPad, so they can arrive late or twice: an answer opens
            # only when newer than the last one opened, and closes only the answer it names (R61-F02).
            ver = event.get("version") if isinstance(event.get("version"), int) and not isinstance(event.get("version"), bool) else None
            if event["kind"] == "answer_open" and a and event.get("attempt_id") == a["attempt_id"]                     and ver is not None and ver > a.get("answer_version", 0):
                a["answer_version"] = ver
                a["answer"] = {"question": event.get("question"), "question_id": event.get("question_id"),
                               "version": ver, "cap_s": event.get("cap_s"),
                               "budget_used_s": event.get("budget_used_s"), "received": self.clock()}
            if event["kind"] == "answer_closed" and a and event.get("attempt_id") == a["attempt_id"]:
                cur = a.get("answer") or {}
                # This answer, or a newer one, has closed: versions only rise, so the open one has ended too.
                if cur and ver is not None and (ver > cur.get("version", 0)
                                                or (ver == cur.get("version") and cur.get("question_id") == event.get("question_id"))):
                    a["answer"] = None
                if ver is not None and ver > a.get("answer_version", 0):
                    a["answer_version"] = ver                # closed before its open arrived: never reopened
                a["budget_used_s"] = event.get("budget_used_s")
                rt.setdefault("questions", {}).setdefault(a["trial_id"], {})[str(event.get("question"))] = {
                    "route": event.get("route"), "no_speech": event.get("no_speech")}
            seq = event.get("seq") if isinstance(event.get("seq"), int) and not isinstance(event.get("seq"), bool) else None
            if event["kind"] == "audio_enabled" and not stale                     and (seq is None or seq > (rt.get("mic_check") or {}).get("seq", 0)):
                # A new microphone opening: an earlier check no longer applies (R66-F02); a retried,
                # older opening never wipes a check made after it (R67-F01).
                rt["mic_check"] = None
                rt["mic_check_floor"] = seq or 0
            if event["kind"] == "mic_check" and (seq is None or seq > rt.get("mic_check_floor", 0))                     and (seq is None or seq > (rt.get("mic_check") or {}).get("seq", 0)):
                # Levels only (src/experiment/miccheck.js); the latest check of this opening, in the
                # iPad's own order (a retried older report never replaces a newer one).
                rt["mic_check"] = {**{k: event.get(k) for k in ("verdict", "speech_dbfs", "noise_dbfs", "snr_db")},
                                   "seq": seq or 0}
                if event.get("verdict") == "no_input":
                    rt["notes"].append("microphone check: no sound from the microphone: check the microphone and try again")
                elif event.get("verdict") != "good":
                    rt["notes"].append(f"microphone check: {event.get('verdict')} (voice {event.get('speech_dbfs')} dBFS, "
                                       f"room {event.get('noise_dbfs')} dBFS): move the iPad closer and check again")
            if event["kind"] == "completion_applied" and event.get("accepted") is False:
                rt["notes"].append(f"the completion mark for {event.get('question_id')} was not applied on the iPad "
                                   "(that answer had already ended)")
            done = rt["done"].get(event.get("trial_id")) or {}
            if event["kind"] == "trial_terminal" and event.get("questions")                     and done.get("attempt_id") == event.get("attempt_id"):
                rt.setdefault("questions", {})[event.get("trial_id")] = {
                    str(q.get("index")): {"route": q.get("end_route"), "status": q.get("status"),
                                          "no_speech": q.get("no_speech")} for q in event["questions"]
                    if isinstance(q, dict)}
            if event["kind"] == "capture_closed_after_stop" and not stale:
                # A Stop closed every capture track; the next trial needs the labelled re-enable (ui/ux.md 2).
                rt["ipad_ready"] = False
                rt["notes"].append("after the Stop the iPad closed its microphone and camera; tap "
                                   "\"Turn on microphone and sound\" on the iPad to continue")
            if not stale and isinstance(event.get("seq"), int) and event["kind"] in STATE_REPORTS:
                rt.setdefault("state_seq", {})[instance] = event["seq"]
            out = self.store.append_event(session_id, rec)
            self._bump()
            return {"ok": True, "server_seq": out["server_seq"], "unmatched": bool(rec.get("unmatched"))}

    def _stale(self, rt: dict, instance: str, event: dict) -> bool:
        """A state report older than one already applied from the same page (R58-F02)."""
        seq = event.get("seq")
        if event.get("kind") not in STATE_REPORTS or not isinstance(seq, int) or isinstance(seq, bool):
            return False
        return seq < rt.get("state_seq", {}).get(instance, 0)

    def chunk(self, session_id: str, instance: str, q: dict, data: bytes) -> dict:
        with self.cond:
            self._check_claim(self.rt(session_id), instance)
        try:
            seq, start, rate = int(q["seq"]), int(q["start_frame"]), int(q["sample_rate"])
        except (KeyError, ValueError):
            raise StoreError("seq, start_frame and sample_rate are required integers")
        return self.store.put_chunk(session_id, q.get("trial_id", ""), q.get("attempt_id", ""),
                                    seq=seq, start_frame=start, sample_rate=rate, data=data)

    def note(self, session_id: str, text) -> dict:
        """A timestamped operator note, outside the participant's view (ui/ux.md 5)."""
        if not isinstance(text, str) or not text.strip() or len(text) > 1000:
            raise StoreError("a note is 1-1000 characters of text")
        with self.cond:
            rt = self.rt(session_id)
            ev = self.store.append_event(session_id, {"kind": "operator_note", "text": text.strip(),
                                                      "active": rt["active"]})
            rt.setdefault("operator_notes", []).append({"t": ev["server_time"], "text": text.strip(),
                                                        "trial_id": (rt["active"] or {}).get("trial_id")})
            self._bump()
            return {"ok": True, "server_seq": ev["server_seq"]}

    def _camera(self, session_id: str) -> dict:
        return (self.store.session(session_id).get("setup") or {}).get("camera") or {"mode": "off"}

    def video_chunk(self, session_id: str, instance: str, q: dict, data: bytes, mime: str) -> dict:
        """Saved video only when the session's setup chose it (D13): never stored otherwise."""
        with self.cond:
            self._check_claim(self.rt(session_id), instance)
        if self._camera(session_id)["mode"] != "record":
            raise StoreError("this session does not save video", 403)
        self._issued(session_id, q.get("trial_id"), q.get("attempt_id"))
        try:
            seq = int(q["seq"])
            t = float(q["t_clock"]) if q.get("t_clock") not in (None, "") else None
        except (KeyError, ValueError):
            raise StoreError("seq (integer) and t_clock (number) are required")
        return self.store.put_video_chunk(session_id, q.get("trial_id", ""), q.get("attempt_id", ""),
                                          seq=seq, mime=mime, t_clock=t, data=data)

    def _issued(self, session_id: str, trial_id, attempt_id) -> None:
        """Media is stored only for an attempt the server issued (a start_trial action in the
        event log), never for an invented ID (R57-F15)."""
        for ev in self.store.events(session_id):
            act = ev.get("action") or {}
            if ev.get("kind") == "operator_action" and act.get("kind") == "start_trial" \
                    and act.get("trial", {}).get("trial_id") == trial_id and act.get("attempt_id") == attempt_id:
                return
        raise StoreError("no such attempt was started in this session", 404)

    def video_finalize(self, session_id: str, instance: str, body: dict) -> dict:
        with self.cond:
            self._check_claim(self.rt(session_id), instance)
        if self._camera(session_id)["mode"] != "record":
            raise StoreError("this session does not save video", 403)
        self._issued(session_id, body.get("trial_id"), body.get("attempt_id"))
        out = self.store.finalize_video(session_id, body.get("trial_id", ""), body.get("attempt_id", ""),
                                        body.get("declared") or {})
        with self.cond:
            rt = self.rt(session_id)
            rt.setdefault("videos", {})[f"{body.get('trial_id')}/{body.get('attempt_id')}"] = {
                k: out.get(k) for k in ("complete", "bytes", "chunks", "problems")}
            self._bump()
        return out

    def finalize(self, session_id: str, instance: str, body: dict) -> dict:
        # Only the controlling page may finalise (R32-F05). A reloaded page
        # claims first and then finalises what it still holds.
        with self.cond:
            self._check_claim(self.rt(session_id), instance)
        up = self.store.finalize_attempt(session_id, body.get("trial_id", ""), body.get("attempt_id", ""),
                                         declared=body.get("declared") or {}, trial_record=body.get("record"))
        with self.cond:
            rt = self.rt(session_id)
            # The iPad's trial_terminal report may have been lost while the
            # connection was down; the finalised record closes the attempt too.
            a = rt["active"]
            if a and a["trial_id"] == body["trial_id"] and a["attempt_id"] == body["attempt_id"]:
                term = (body.get("record") or {}).get("terminal") or {}
                rt["done"][a["trial_id"]] = {"attempt_id": a["attempt_id"], "reason": term.get("reason"),
                                             "by": "ipad_finalize"}
                rt["active"] = None
            rt["uploads"][f"{body['trial_id']}/{body['attempt_id']}"] = {
                k: up[k] for k in ("upload_complete", "recording_continuous", "problems", "chunks")}
            self._bump()
        return up


class Handler(BaseHTTPRequestHandler):
    server_version = "tanuki-experiment"
    sys_version = ""
    cfg: dict = {}

    def log_message(self, fmt, *args):
        if not self.cfg.get("quiet"):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain; charset=utf-8", extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")

    def _err(self, e: StoreError):
        self._json(e.status, {"error": str(e)})

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in self.cfg["hosts"]

    def _origin_ok(self) -> bool:
        return self.headers.get("Origin", "") in self.cfg["origins"]

    def _operator(self) -> bool:
        got = self.headers.get("Authorization", "")
        return hmac.compare_digest(got.encode(), f"Bearer {self.cfg['op_token']}".encode())

    def _ipad_session(self) -> str | None:
        return self.cfg["relay"].session_for_cap(self.headers.get("X-Ipad-Capability", ""))

    def _body(self, limit: int) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send(411, b"length required")
            return None
        if length < 0:
            self._send(400, b"bad length")
            return None
        if length > limit:
            self._send(413, b"too large")
            return None
        try:
            raw = self.rfile.read(length)
        except (TimeoutError, OSError):
            self.close_connection = True
            self._send(408, b"timed out")
            return None
        if len(raw) != length:
            self._send(400, b"short body")
            return None
        return raw

    def _json_body(self, limit: int = MAX_JSON):
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            self._send(415, b"json only")
            return None
        raw = self._body(limit)
        if raw is None:
            return None
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            self._send(400, b"bad json")
            return None
        if not isinstance(data, dict):
            self._send(400, b"json object only")
            return None
        return data

    # --- GET -----------------------------------------------------------------------

    def do_GET(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        relay: Relay = self.cfg["relay"]
        try:
            if url.path == "/api/op/state":
                if not self._operator():
                    return self._send(403, b"operator credential required")
                after = int(q.get("after", "-1"))
                if after >= 0:
                    relay.wait(after, timeout=self.cfg["poll_s"])
                return self._json(200, relay.state(safe_id(q.get("session_id"), "session id")))
            if url.path == "/api/op/sessions":
                if not self._operator():
                    return self._send(403, b"operator credential required")
                self._recheck_stimuli()
                stim = self.cfg.get("stimuli") or {}
                try:
                    tab, digest = allocation.load(self.cfg.get("allocation_path", allocation.CONFIG))
                    chk = allocation.check(tab)
                    alloc = {"version": tab.get("version"), "status": tab.get("status"), "sha256": digest[:16],
                             "participants": sorted(tab.get("participants") or {}), "errors": chk["errors"],
                             "warnings": chk["warnings"]}
                except allocation.AllocationError as e:
                    alloc = {"missing": str(e)}
                try:
                    texts_status = json.loads((ROOT / "stimuli" / "source" / "texts.json").read_text(encoding="utf-8")).get("status")
                except (OSError, ValueError):
                    texts_status = None
                self._rescan_sets()
                return self._json(200, {"sessions": sorted(relay.sessions), "avatars": self.cfg["avatars"],
                                        "voice_sets": voice_set_summary(self.cfg.get("stimulus_sets", {})),
                                        "allocation": alloc, "texts_status": texts_status,
                                        "video_approval": {k: video_approval().get(k) for k in ("approved", "consent_versions", "problem")},
                                        "ratings": {k: ratings.questions()[k] for k in ("version", "status")},
                                        "stimuli": {"kind": stim.get("kind"), "voice": stim.get("voice"),
                                                    "clips": len(stim.get("clips", {})),
                                                    "problems": self.cfg["stimuli_problems"]}})
            if url.path == "/api/op/ratings":
                if not self._operator():
                    return self._send(403, b"operator credential required")
                return self._json(200, ratings.attempts(self.cfg["store"], safe_id(q.get("session_id"), "session id")))
            if url.path.startswith("/api/op/score/"):
                # The scoring workspace (score_api.py): recordings and sheets, operator only.
                if not self._operator():
                    return self._send(403, b"operator credential required")
                store = self.cfg["store"]
                if url.path == "/api/op/score/attempts":
                    return self._json(200, score_api.list_attempts(store))
                ids = (q.get("session_id"), q.get("trial_id"), q.get("attempt_id"))
                if url.path == "/api/op/score/attempt":
                    return self._json(200, score_api.attempt_view(store, *ids))
                if url.path == "/api/op/score/audio":
                    # A listening copy, amplified when asked (gain=auto or dB); the recording is unchanged.
                    g = q.get("gain")
                    gain = "auto" if g == "auto" else (float(g) if g else None)
                    body, used = score_api.listening_copy(store, *ids, int(q.get("file", "0")), gain)
                    return self._send(200, body, "audio/wav", extra={"X-Listening-Gain-dB": f"{used:.1f}"})
                return self._send(404, b"not found")
            if url.path.startswith("/api/op/replay/"):
                # The replay page (replay_api.py): a reconstruction of one attempt, operator only.
                if not self._operator():
                    return self._send(403, b"operator credential required")
                store = self.cfg["store"]
                if url.path == "/api/op/replay/attempts":
                    return self._json(200, replay_api.list_attempts(store))
                sid = safe_id(q.get("session_id"), "session id")
                if url.path == "/api/op/replay/clip":
                    self._rescan_sets()
                    body, ctype = replay_api.clip_bytes(store, sid, q.get("name", ""), self.cfg.get("stimulus_sets", {}),
                                                        self.cfg.get("stimuli_dir"))
                    return self._send(200, body, ctype)
                ids = (sid, safe_id(q.get("trial_id"), "trial id"), safe_id(q.get("attempt_id"), "attempt id"))
                if url.path == "/api/op/replay/attempt":
                    return self._json(200, replay_api.replay_view(store, *ids))
                if url.path == "/api/op/replay/video":
                    body, ctype = replay_api.video_bytes(store, *ids)
                    return self._send(200, body, ctype)
                return self._send(404, b"not found")
            if url.path == "/api/ipad/session":
                sid = self._ipad_session()
                if sid is None:
                    return self._send(403, b"iPad capability required")
                rec = self.cfg["store"].session(sid)
                brk = relay.rt(sid)["on_break"] if sid in relay.sessions else None
                return self._json(200, {"session_id": sid, "plan": rec["plan"], "plan_kind": rec["plan_kind"],
                                        "on_break": brk is not None, "break_action": brk["since_action"] if brk else None,
                                        "stimuli": rec.get("stimuli"),
                                        "avatar": rec.get("avatar", DEFAULT_AVATAR),
                                        "language": (rec.get("setup") or {}).get("language", "ja"),
                                        "protocol": rec.get("protocol"),
                                        "camera": (rec.get("setup") or {}).get("camera") or {"mode": "off"}})
            if url.path == "/api/ipad/actions":
                sid = self._ipad_session()
                if sid is None:
                    return self._send(403, b"iPad capability required")
                acts = relay.poll(sid, q.get("instance", ""), int(q.get("after", "0")), timeout=self.cfg["poll_s"])
                return self._json(200, {"actions": acts})
        except StoreError as e:
            return self._err(e)
        except ValueError:
            return self._send(400, b"bad query")
        if url.path.startswith("/stimuli/"):
            # Story audio is study material: the session's iPad only (R34 evidence gap).
            if self._ipad_session() is None and not self._operator():
                return self._send(403, b"iPad capability required")
            return self._stimulus(url.path[len("/stimuli/"):])
        if url.path in ("/", "/experiment/", "/experiment"):
            return self._send(404, b"open /experiment/researcher.html or the iPad link")
        route = self.cfg["routes"].get(url.path)
        if route is None:
            return self._send(404, b"not found")
        src, ctype = route
        body = src.read_bytes()
        pinned = self.cfg["vendor_sha"].get(url.path)
        if pinned is not None and hashlib.sha256(body).hexdigest() != pinned:
            return self._send(500, b"file changed since the server started")
        return self._send(200, body, ctype)

    do_HEAD = do_GET

    def _recheck_stimuli(self):
        d = self.cfg.get("stimuli_dir")
        with self.cfg["stimuli_lock"]:                  # R38-F04: results never mixed
            if d is not None:
                self.cfg["stimuli"], self.cfg["stimuli_problems"] = check_stimuli(d)

    def _rescan_sets(self):
        """Sets rendered since the server started are added; known ones are not re-hashed here
        (the chosen one is, when a session is created)."""
        top = self.cfg.get("voice_sets_dir")
        if top is None or not top.is_dir():
            return
        with self.cfg["stimuli_lock"]:
            known = self.cfg.setdefault("stimulus_sets", {})
            for d in sorted(p for p in top.iterdir() if p.is_dir() and (p / "manifest.json").is_file()):
                if d.name not in known and SAFE_ID.fullmatch(d.name):
                    man, problems = check_stimuli(d)
                    known[d.name] = {"dir": d, "manifest": man, "problems": problems}

    def _stimulus(self, name: str):
        # The session's iPad is checked against the manifest frozen into its
        # session; a re-render since then is refused here (R38-F02).
        sid = self._ipad_session()
        rec = self.cfg["store"].session(sid) if sid else {}
        stim = rec.get("stimuli") if sid else self.cfg.get("stimuli")
        # The session's own voice set, when it chose one.
        set_key = rec.get("stimuli_set")
        if not stim:
            return self._send(404, b"no stimuli configured")
        # A clip's audio, or its lip-sync track; each only if the manifest names it.
        for c in stim["clips"].values():
            if c["file"] == name:
                digest, ctype = c["sha256"], "audio/wav"
                break
            if c.get("track") == name:
                digest, ctype = c["track_sha256"], "application/json"
                break
        else:
            return self._send(404, b"not found")
        # The session's set as it is now, then its archived versions (stimulus_archive), via the
        # same list the replay uses (R64-F03): a set rendered again, or missing, still serves the
        # session's own clips when an exact copy is kept.
        srec_for_dirs = rec if sid else {"stimuli": stim}
        dirs = replay_api.session_clip_dirs(srec_for_dirs, self.cfg.get("stimulus_sets", {}), self.cfg.get("stimuli_dir"),
                                            self.cfg.get("voice_sets_dir"), dev_tones=False)
        if not dirs:
            return self._send(404, b"this session's voice set is not on this server")
        found, other = stimulus_archive.find_clip(name, digest, dirs)
        if found is None and not other:
            return self._send(404, f"stimulus file {name} is missing".encode())
        body = found if found is not None else b""
        if hashlib.sha256(body).hexdigest() != digest:
            if sid:
                return self._send(409, f"{name} has changed since this session was created; create a new session".encode())
            return self._send(500, b"stimulus changed since the manifest was written")
        return self._send(200, body, ctype)

    # --- POST / PUT ---------------------------------------------------------------------

    def do_POST(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        if not self._origin_ok():
            return self._send(403, b"bad origin")
        url = urlsplit(self.path)
        relay: Relay = self.cfg["relay"]
        try:
            if url.path.startswith("/api/op/"):
                if not self._operator():
                    return self._send(403, b"operator credential required")
                data = self._json_body()
                if data is None:
                    return None
                if url.path == "/api/op/session":
                    sid = safe_id(data.get("session_id"), "session id")
                    # Every stimulus file must be present and unchanged before a session
                    # starts: checked now, not only at server start (R36-F01).
                    self._recheck_stimuli()
                    stimuli, set_key, stim_problems = self._chosen_stimuli(data.get("voice_set"))
                    if stim_problems:
                        return self._json(409, {"error": "stimulus files need attention: " + "; ".join(stim_problems),
                                                "stimuli_problems": stim_problems})
                    # The plan is typed on the researcher page: a development plan until the
                    # frozen allocation is loaded (R36-F02).
                    if data.get("use_allocation"):
                        out = self._allocation_session(sid, data, stimuli, set_key)
                    else:
                        out = relay.create(sid, data.get("plan"), dev=True, stimuli=stimuli,
                                           avatar=data.get("avatar") or DEFAULT_AVATAR, avatars=self.cfg["avatars"],
                                           setup=data.get("setup"), stimuli_set=set_key)
                    out["ipad_url"] = f"{self.cfg['base']}/experiment/ipad.html#cap={out['ipad_capability']}"
                    out["ipad_qr"] = ipad_qr(out["ipad_url"])
                    return self._json(200, out)
                if url.path == "/api/op/note":
                    return self._json(200, relay.note(safe_id(data.get("session_id"), "session id"), data.get("text")))
                if url.path == "/api/op/export":
                    # Summary tables only, never media (ui/ux.md 5 Export); into <data-root>/exports.
                    out = None
                    for n in range(1, 20):
                        try:
                            out = export_results.export(self.cfg["store"].root, suffix=None if n == 1 else f"-{n}")
                            break
                        except FileExistsError:
                            continue                      # two exports in one second (R57-F15)
                    if out is None:
                        raise StoreError("could not choose a new export folder", 409)
                    summ = json.loads((out / "summary.json").read_text(encoding="utf-8"))
                    return self._json(200, {"folder": str(out), "sessions": len(summ["sessions"]),
                                            "participants": summ["participants"], "problems": len(summ["problems"]),
                                            "files": sorted(p.name for p in out.iterdir())})
                if url.path == "/api/op/rating":
                    return self._json(200, ratings.save(
                        self.cfg["store"], safe_id(data.get("session_id"), "session id"), data.get("trial_id"),
                        data.get("attempt_id"), data.get("values"), data.get("note", ""), data.get("replaces")))
                if url.path == "/api/op/score/sheet":
                    name = data.get("name")
                    if not isinstance(name, str) or not isinstance(data.get("sheet"), dict):
                        return self._send(400, b"name and sheet required")
                    return self._json(200, score_api.save_sheet(
                        self.cfg["store"], data.get("session_id"), data.get("trial_id"), data.get("attempt_id"),
                        name, data["sheet"], data.get("replaces")))
                if url.path == "/api/op/score/behavior":
                    name = data.get("name")
                    if not isinstance(name, str) or not isinstance(data.get("sheet"), dict):
                        return self._send(400, b"name and sheet required")
                    return self._json(200, behavior.save(
                        self.cfg["store"], data.get("session_id"), data.get("trial_id"), data.get("attempt_id"),
                        name, data["sheet"], data.get("replaces")))
                if url.path == "/api/op/action":
                    act = relay.action(safe_id(data.get("session_id"), "session id"), data.get("kind"),
                                       data.get("trial_id"), data.get("reason"))
                    return self._json(200, act)
                return self._send(404, b"not found")
            if url.path.startswith("/api/ipad/"):
                sid = self._ipad_session()
                if sid is None:
                    return self._send(403, b"iPad capability required")
                data = self._json_body(MAX_RECORD_JSON if url.path == "/api/ipad/finalize" else MAX_JSON)
                if data is None:
                    return None
                if url.path == "/api/ipad/claim":
                    return self._json(200, relay.claim(sid, data.get("instance")))
                if url.path == "/api/ipad/heartbeat":
                    return self._json(200, relay.heartbeat(sid, data.get("instance", "")))
                if url.path == "/api/ipad/event":
                    return self._json(200, relay.report(sid, data.get("instance", ""), data.get("event")))
                if url.path == "/api/ipad/video_finalize":
                    return self._json(200, relay.video_finalize(sid, data.get("instance", ""), data))
                if url.path == "/api/ipad/finalize":
                    return self._json(200, relay.finalize(sid, data.get("instance", ""), data))
                return self._send(404, b"not found")
        except StoreError as e:
            return self._err(e)
        return self._send(404, b"not found")

    def _chosen_stimuli(self, key) -> tuple[dict | None, str | None, list[str]]:
        """The clips a new session uses: a rendered voice set chosen on the researcher page,
        or the server's default set. Fixed for the whole session."""
        if key in (None, ""):
            problems = self.cfg["stimuli_problems"] or ([] if self.cfg.get("stimuli") else ["no stimuli configured"])
            return self.cfg.get("stimuli"), None, problems
        self._rescan_sets()
        v = self.cfg.get("stimulus_sets", {}).get(key) if isinstance(key, str) else None
        if v is None:
            return None, None, [f"no voice set {key!r} on this server"]
        # Checked again now: every file present and unchanged (R36-F01), for the chosen set only.
        with self.cfg["stimuli_lock"]:
            v["manifest"], v["problems"] = check_stimuli(v["dir"])
        return v["manifest"], key, list(v["problems"]) or ([] if v["manifest"] else ["no manifest"])

    def _allocation_session(self, sid: str, data: dict, stimuli: dict | None = None, set_key: str | None = None) -> dict:
        """A session whose plan is the participant's row of config/allocation.json. Only a
        frozen table makes a study session, and only with study clips and the consent
        confirmation; a candidate table makes an allocation-candidate session (kept apart
        from study results)."""
        table, digest = allocation.load(self.cfg.get("allocation_path", allocation.CONFIG))
        chk = allocation.check(table)
        if chk["errors"]:
            raise StoreError("the allocation table breaks goal.md 8: " + "; ".join(chk["errors"][:5]), 409)
        setup = data.get("setup") or {}
        pid = setup.get("participant_id")
        if not pid:
            raise StoreError("the participant's research ID is needed to take their allocation row")
        frozen = table.get("status") == "frozen"
        if frozen:
            # Study data only from approved materials, an approved language, one session per row (R57-F07).
            kind = (stimuli or {}).get("kind")
            if kind != "study":
                raise StoreError(f"a study session needs approved study clips (manifest kind 'study'; these are "
                                 f"'{kind}'): see tools/approve_stimuli.py", 409)
            if setup.get("language", "ja") != "ja":
                raise StoreError("English is not approved for study sessions (decisions.md D12)", 409)
            root = self.cfg["store"].root
            for f in root.glob("*/session.json"):
                try:
                    other = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if other.get("participant_id") == pid and other.get("plan_kind") == "allocation":
                    raise StoreError(f"{pid} already has a study session ({other.get('session_id')}); a second one "
                                     "needs a recorded protocol decision", 409)
        try:
            plan = allocation.session_plan(table, safe_id(pid, "participant id"))
        except allocation.AllocationError as e:
            raise StoreError(str(e), 404)
        info = {"version": table.get("version"), "status": table.get("status"), "sha256": digest,
                "frozen_at": table.get("frozen_at"), "warnings": chk["warnings"]}
        return self.cfg["relay"].create(sid, plan, dev=not frozen, stimuli=stimuli,
                                        avatar=data.get("avatar") or DEFAULT_AVATAR, avatars=self.cfg["avatars"],
                                        setup=setup, kind=allocation.plan_kind(table), allocation_info=info,
                                        stimuli_set=set_key)

    def do_PUT(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        if not self._origin_ok():
            return self._send(403, b"bad origin")
        url = urlsplit(self.path)
        if url.path not in ("/api/ipad/chunk", "/api/ipad/video"):
            return self._send(404, b"not found")
        sid = self._ipad_session()
        if sid is None:
            return self._send(403, b"iPad capability required")
        if url.path == "/api/ipad/video":
            mime = self.headers.get("Content-Type", "")
            if video_ext(mime) is None:
                return self._send(415, b"video/mp4, video/webm or video/quicktime only")
            raw = self._body(MAX_VIDEO_CHUNK_BYTES)
            if raw is None:
                return None
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                return self._json(200, self.cfg["relay"].video_chunk(sid, q.get("instance", ""), q, raw, mime))
            except StoreError as e:
                return self._err(e)
        if self.headers.get("Content-Type", "") != "application/octet-stream":
            return self._send(415, b"octet-stream only")
        raw = self._body(MAX_CHUNK_BYTES)
        if raw is None:
            return None
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            return self._json(200, self.cfg["relay"].chunk(sid, q.get("instance", ""), q, raw))
        except StoreError as e:
            return self._err(e)


def check_stimuli(directory: Path) -> tuple[dict | None, list[str]]:
    """The manifest and every file that needs attention: missing, not a plain
    file name, or not matching its recorded digest. The researcher page shows
    these, and no session can be created until there are none."""
    m = directory / "manifest.json"
    if not m.exists():
        return None, [f"{directory.name}/manifest.json not found"]
    try:
        man = json.loads(m.read_text(encoding="utf-8"))
        if not isinstance(man.get("clips"), dict):
            raise ValueError("no clips")
    except (OSError, ValueError) as e:                 # R38-F01: reported, not a dropped connection
        return None, [f"{directory.name}/manifest.json cannot be read: {e}"]
    problems = []
    # The question-based study needs three question clips for every story (R61-F07): a set made
    # before it is listed as needing attention, not offered and then refused.
    stories = man.get("stories") if isinstance(man.get("stories"), dict) else {}
    if not stories or any(question_keys(man, sid) is None for sid in stories):
        problems.append(f"{directory.name}: no question clips for every story (rendered before the question-based "
                        "study): render again with tools/render_voice_sets.py")
    for key, clip in man["clips"].items():
        # Study clips are phoneme-timed (voice_lab.render_study, LIPSYNC-001; R41-F05).
        if man.get("kind") != "development-synthetic" and clip.get("track")                 and clip.get("track_timing") not in ("engine-phoneme-timing", "reference-aligned"):
            problems.append(f"{key}: lip-sync track is not phoneme-timed ({clip.get('track_timing') or 'not recorded'}); render again")
        for name, digest, what in ((clip["file"], clip["sha256"], "audio"),
                                   (clip.get("track"), clip.get("track_sha256"), "lip-sync track")):
            if name is None:
                if what == "lip-sync track" and man.get("kind") != "development-synthetic":
                    problems.append(f"{key}: no lip-sync track recorded")
                continue
            p = directory / name
            if Path(name).name != name:
                problems.append(f"{key}: {what} {name} is not a plain file name")
            elif not p.exists():
                problems.append(f"{key}: {what} file {name} is missing")
            elif hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                problems.append(f"{key}: {what} file {name} does not match the manifest (changed or replaced)")
    for role in ("instruction", "encouragement"):
        if man.get(role) not in man["clips"]:
            problems.append(f"no {role} clip in the manifest")
    for sid, key in man.get("stories", {}).items():
        if key not in man["clips"]:
            problems.append(f"story {sid}: clip {key} not in the manifest")
    return man, problems


def load_stimuli(directory: Path) -> dict | None:
    man, problems = check_stimuli(directory)
    if problems:
        raise SystemExit("; ".join(problems))
    return man


def ipad_qr(url: str) -> str | None:
    """The iPad link as a QR code (an SVG data URI) for the iPad's camera, so the
    long capability link never has to be copied by hand. Drawn locally (segno);
    None if segno is not installed, and the page then shows the link only."""
    try:
        import segno
    except ImportError:
        return None
    return segno.make(url, error="m").svg_data_uri(scale=6, border=4)


def make_server(*, bind: str, port: int, hosts: list[str], data_root: Path, op_token: str,
                tls: ssl.SSLContext | None = None, stimuli_dir: Path | None = None, voice_sets_dir: Path | None = None,
                quiet: bool = False, poll_s: float = POLL_S, root: Path = ROOT,
                read_timeout: float = bs.READ_TIMEOUT_S, clock=time.monotonic):
    scheme = "https" if tls else "http"
    store = SessionStore(data_root, repo=root)
    vendor, vendor_problems = bs.vendor_routes(root)
    vendor = {p.replace("/bench/", "/experiment/", 1): v for p, v in vendor.items()}
    snap, snap_problems = snapshot_routes(root)
    vendor = {**vendor, **snap}
    vendor_problems = vendor_problems + snap_problems
    stimuli, stimuli_problems = check_stimuli(stimuli_dir) if stimuli_dir else (None, [])
    cfg = {"hosts": set(hosts), "origins": {f"{scheme}://{h}" for h in hosts},
           "base": f"{scheme}://{hosts[0]}", "op_token": op_token, "store": store,
           "relay": Relay(store, clock=clock), "quiet": quiet, "poll_s": poll_s,
           "routes": {**routes(root), **{p: (src, ct) for p, (src, ct, _) in vendor.items()}},
           "vendor_sha": {p: sha for p, (_, _, sha) in vendor.items()},
           "vendor_problems": vendor_problems, "stimuli": stimuli, "stimuli_dir": stimuli_dir,
           "stimuli_problems": stimuli_problems, "stimuli_lock": threading.Lock(),
           "voice_sets_dir": voice_sets_dir, "stimulus_sets": check_voice_sets(voice_sets_dir),
           "avatars": available_avatars(vendor)}
    handler = type("Handler", (Handler,), {"cfg": cfg, "timeout": read_timeout})
    httpd = bs.TLSThreadingHTTPServer((bind, port), handler)
    httpd.tls = tls
    httpd.handshake_timeout = read_timeout
    return httpd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-root", type=Path, required=True,
                    help="research-data directory, outside the repository")
    ap.add_argument("--ip", help="address the iPad will use (default: the default-route address)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--stimuli", type=Path, default=STUDY_STIMULI,
                    help="the rendered study clips (default: stimuli/study, from tools/voice_lab.py)")
    ap.add_argument("--dev-stimuli", action="store_true",
                    help=f"serve synthetic development clips from {DEV_STIMULI.name}/ "
                         "(tools/make_dev_stimuli.py); never for participants")
    args = ap.parse_args(argv)
    ip = args.ip or bs.lan_ip()
    crt, key = bs.CERT_DIR / "server.crt", bs.CERT_DIR / "server.key"
    if not crt.exists() or not bs.cert_covers(crt, ip):
        print("no certificate for this address: run tools/bench_server.py --make-cert", file=sys.stderr)
        return 2
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(crt, key)
    op = secrets.token_hex(24)            # letters and digits only (a trailing "_" was lost when pasted, 2026-12-07)
    name = __import__("socket").gethostname().lower()
    hosts = [f"{ip}:{args.port}", f"{name}:{args.port}"]
    try:
        httpd = make_server(bind=ip, port=args.port, hosts=hosts, data_root=args.data_root, op_token=op,
                            tls=tls, stimuli_dir=DEV_STIMULI if args.dev_stimuli else args.stimuli,
                            voice_sets_dir=VOICE_SETS)
    except StoreError as e:
        print(e, file=sys.stderr)
        return 2
    cfg = httpd.RequestHandlerClass.cfg
    print(f"researcher page: https://{ip}:{args.port}/experiment/researcher.html#op={op}")
    print("  (the #op part is the operator credential: do not show it to the participant)")
    print(f"scoring page:    https://{ip}:{args.port}/experiment/score.html#op={op}")
    print(f"behaviour page:  https://{ip}:{args.port}/experiment/behavior.html#op={op}")
    print(f"replay page:     https://{ip}:{args.port}/experiment/replay.html#op={op}")
    for p in cfg["vendor_problems"]:
        print(f"not served: {p}")
    print(f"Tanuki models available: {', '.join(cfg['avatars']) or 'none'}")
    usable = sorted(k for k, v in cfg.get("stimulus_sets", {}).items() if not v["problems"])
    print(f"voice sets ready: {len(usable)} (choose one in Setup)" if usable else "voice sets ready: none")
    if cfg["stimuli_problems"] and usable:
        # The default clips matter only when no voice is chosen (R59-F04); say so plainly (2026-12-09).
        print(f"default clips: not available ({'; '.join(cfg['stimuli_problems'])}); sessions use a chosen voice set")
    elif cfg["stimuli_problems"]:
        for p in cfg["stimuli_problems"]:
            print(f"STIMULUS NEEDS ATTENTION: {p}")
        print("no session can be created until these are fixed (render the voice sets, re-render in tools/voice_lab.py, "
              "or --dev-stimuli)")
    elif cfg["stimuli"]:
        v = cfg["stimuli"].get("voice") or {}
        print(f"stimuli: {cfg['stimuli'].get('kind')}, {len(cfg['stimuli']['clips'])} clips"
              + (f", voice {v.get('voice')} · {v.get('style')} {v.get('speed')}x" if v else ""))
    print(f"data root: {args.data_root.resolve()}; Ctrl+C stops the server", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
