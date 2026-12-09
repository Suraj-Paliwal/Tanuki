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

import scoring
from score_api import _record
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
                      "start": start, "end": end, "stopped": stopped is not None})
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
                    for w in scoring.answer_windows(t)] if t.get("protocol") == scoring.PROTOCOL else [],
        "markers": {"recall_zero": _num(t.get("recall_zero")), "prompt_committed": _num(prompt.get("committed_at")),
                    "completion_mark": _num(t.get("completion_mark_at")), "terminal": _num(term.get("t")),
                    "terminal_reason": term.get("reason"), "stop_reason": term.get("stop_reason")},
        "flags": [{"name": f.get("name"), "t": _num(f.get("event_time"))} for f in t.get("flags") or []],
        "faults": t.get("faults") or [],
        "note": RECONSTRUCTION_NOTE,
    }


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
    key = srec.get("stimuli_set")
    base = (sets.get(key) or {}).get("dir") if key else default_dir
    if base is None:
        raise StoreError("this session's voice set is not on this server", 404)
    if Path(name).name != name:
        raise StoreError("bad file name", 400)
    try:
        body = (Path(base) / name).read_bytes()
    except OSError:
        raise StoreError(f"{name} is missing from the voice set", 404) from None
    if hashlib.sha256(body).hexdigest() != digest:
        raise StoreError(f"{name} has changed since this session was created; the replay would not be the same", 409)
    return body, ctype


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
