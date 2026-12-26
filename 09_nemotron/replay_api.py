"""The replay page's data (experiment/replay.html): what the iPad played and heard in one
attempt, on the iPad's audio clock, so the page can rebuild the screen beside the saved
camera video and microphone recording.

A replay is a RECONSTRUCTION, not a screen recording. The same clip, lip-sync track and
Tanuki are played again at the times the iPad logged. Those times are estimates:
- a clip's audible start is its scheduled time plus the reported output latency (not measured);
- the video's start is the clock time at which recording was requested; when its first frame
  was captured is not exposed, so video-to-audio offset and drift are not measured
  (as each video.json records).
The page says so. Nothing here writes to the data folder.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import behavior
import exposure
import scoring
import stimulus_archive
from score_api import _record

DEV_STIMULI = Path(__file__).resolve().parent / ".dev-stimuli"   # tools/make_dev_stimuli.py
VOICE_SETS = Path(__file__).resolve().parent / "stimuli" / "voices"
from session_store import SessionStore, StoreError

RECONSTRUCTION_NOTE = (
    "Reconstruction, not a screen recording: the Tanuki, its voice and its mouth are played again "
    "from the same clip and lip-sync track at the times the iPad logged. Clip times are the scheduled "
    "time plus the reported output latency (estimates); the camera video is placed at the time "
    "recording was requested, so its offset from the audio is not measured.")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def replay_view(store: SessionStore, session: str, trial: str, attempt: str) -> dict:
    """Everything the replay page draws and plays, in audio-clock seconds."""
    d, rec = _record(store, session, trial, attempt)
    t = rec.get("trial", rec)
    srec = store.session(session)
    up = rec.get("upload") or {}
    sr = up.get("sample_rate") or 48000
    mic = [{"index": i, "start": f["start_frame"] / sr, "duration": f["samples"] / sr}
           for i, f in enumerate(up.get("files") or [])]
    # An adjudicated behaviour sheet replaces the estimate, as in the scores and exports (D16).
    reviewed = behavior.reviewed_answers(behavior.load(d, t, upload=up)[0]) if t.get("protocol") == scoring.PROTOCOL else {}
    plays = []
    for p in t.get("plays") or []:
        info = p.get("info") or {}
        start = _num(p.get("audible_start_estimate"))
        if start is None or not info.get("file"):
            continue
        end = _num(p.get("audible_end_estimate"))
        stopped = _num(p.get("stopped_at"))
        if stopped is not None:
            # Output stopped at this clock time; heard until then plus the output delay.
            stopped += _num(p.get("output_delay_estimate_s")) or 0
            end = stopped if end is None else min(end, stopped)
        plays.append({"clip": p.get("clip"), "question": p.get("question"), "key": info.get("key"), "file": info.get("file"),
                      "sha256": info.get("sha256"), "track": info.get("track"),
                      "track_sha256": info.get("track_sha256"), "text": info.get("text"),
                      "start": start, "end": end, "stopped": stopped is not None,
                      # When the words sounded, and for an encouragement whether they did (exposure.py).
                      "speech_start": exposure.speech_times(p)["start"],
                      "status": exposure.of_question(t, p.get("question"), reviewed.get(p.get("question")))["status"]
                      if p.get("clip") == "encouragement" else None})
    speech, onset = [], None
    for e in t.get("detector_events") or []:
        if e.get("kind") == "speech_onset":
            onset = _num(e.get("event_time"))
        elif e.get("kind") == "speech_offset" and onset is not None:
            speech.append([onset, _num(e.get("event_time"))])
            onset = None
    if onset is not None:
        speech.append([onset, None])
    video = None
    vj = d / "video.json"
    if vj.is_file():
        try:
            v = json.loads(vj.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            v = None
        if isinstance(v, dict) and v.get("file") and (d / Path(v["file"]).name).is_file():
            dec = v.get("declared") or {}
            video = {"mime": v.get("mime"), "clock_start": _num(dec.get("clock_start")),
                     "clock_stop": _num(dec.get("clock_stop")), "complete": v.get("complete"),
                     "problems": v.get("problems") or [], "missing_seq": v.get("missing_seq") or [],
                     "alignment": v.get("alignment")}
    term = t.get("terminal") or {}
    prompt = t.get("prompt") or {}
    return {
        "session_id": session, "trial_id": trial, "attempt_id": attempt, "story_id": t.get("story_id"),
        "type": t.get("type"), "threshold_s": t.get("threshold_s"),
        "practice": any(p.get("trial_id") == trial and p.get("practice") for p in srec.get("plan") or []),
        "avatar": srec.get("avatar") or (t.get("avatar") or {}).get("id"),
        "voice": (srec.get("stimuli") or {}).get("voice"), "voice_set": srec.get("stimuli_set"),
        "mic": mic, "plays": plays, "speech": speech, "video": video,
        # A question-based story: each answer's period as recorded live (scoring.answer_windows).
        "protocol": t.get("protocol"),
        "answers": [{k: w[k] for k in ("index", "question_id", "status", "route", "start", "end")}
                    | {"prompt_status": exposure.of_question(t, w["index"], reviewed.get(w["index"]))["status"]}
                    for w in scoring.answer_windows(t)] if t.get("protocol") == scoring.PROTOCOL else [],
        "markers": {"recall_zero": _num(t.get("recall_zero")), "prompt_committed": _num(prompt.get("committed_at")),
                    "completion_mark": _num(t.get("completion_mark_at")), "terminal": _num(term.get("t")),
                    "terminal_reason": term.get("reason"), "stop_reason": term.get("stop_reason")},
        "flags": [{"name": f.get("name"), "t": _num(f.get("event_time"))} for f in t.get("flags") or []],
        "faults": t.get("faults") or [],
        "note": RECONSTRUCTION_NOTE,
    }


def session_clip_dirs(srec: dict, sets: dict, default_dir: Path | None, voice_sets: Path | None = None,
                      dev_tones: bool = True) -> list[Path]:
    """Where a session's clips can be (one list for the replay and the iPad route; R64-F03): its
    voice set as it is now (or the default clips for a session without one) and that set's
    archived versions (stimulus_archive); for a development session also the development tones
    (.dev-stimuli), which the server may not have been started with. Only a file matching the
    session's frozen manifest is ever served from any of them."""
    key = srec.get("stimuli_set")
    if key:
        cur = (sets.get(key) or {}).get("dir") or (Path(voice_sets or VOICE_SETS) / key)
    else:
        cur = default_dir
    dirs = stimulus_archive.clip_dirs(cur)
    if dev_tones and ((srec.get("stimuli") or {}).get("kind")) == "development-synthetic":
        dirs.append(DEV_STIMULI)
    return dirs


def clip_bytes(store: SessionStore, session: str, name: str, sets: dict, default_dir: Path | None) -> tuple[bytes, str]:
    """A clip's audio or lip-sync track from the session's own voice set, checked against the
    manifest frozen into the session when it was created."""
    srec = store.session(session)
    stim = srec.get("stimuli") or {}
    for c in (stim.get("clips") or {}).values():
        if c.get("file") == name:
            digest, ctype = c.get("sha256"), "audio/wav"
            break
        if c.get("track") == name:
            digest, ctype = c.get("track_sha256"), "application/json"
            break
    else:
        raise StoreError("this session's manifest does not name that file", 404)
    if Path(name).name != name:
        raise StoreError("bad file name", 400)
    body, found_other = stimulus_archive.find_clip(name, digest, session_clip_dirs(srec, sets, default_dir))
    if body is not None:
        return body, ctype
    if found_other:
        raise StoreError(f"{name} has changed since this session was created; the replay would not be the same", 409)
    raise StoreError(f"{name} is not on this server (the session's voice set or clips are missing)", 404)


def list_attempts(store: SessionStore) -> dict:
    """The scoring list (score_api.list_attempts), newest session first, so the page opens on the
    latest recording rather than the oldest (2026-12-09)."""
    import score_api
    out = score_api.list_attempts(store)
    created = {}
    for a in out["attempts"]:
        sid = a["session_id"]
        if sid not in created:
            try:
                created[sid] = store.session(sid).get("created_at") or ""
            except (StoreError, OSError, ValueError):
                created[sid] = ""
        a["session_created_at"] = created[sid]
    out["attempts"].sort(key=lambda a: (a["session_created_at"], a["session_id"], a["trial_id"], a["attempt_id"]), reverse=True)
    return out


def video_bytes(store: SessionStore, session: str, trial: str, attempt: str) -> tuple[bytes, str]:
    d, _ = _record(store, session, trial, attempt)
    try:
        v = json.loads((d / "video.json").read_text(encoding="utf-8"))
        name = Path(v["file"]).name
        body = (d / name).read_bytes()
    except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError):
        raise StoreError("this attempt has no saved video", 404) from None
    mime = str(v.get("mime") or "video/mp4").split(";")[0].strip()
    return body, mime
