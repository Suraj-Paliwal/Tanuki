"""Session storage on the local server (goal.md section 10).

Writes the authoritative session record under a research-data root outside
the repository:

    <root>/<session-id>/
      session.json                  # plan, versions, iPad capability digest
      events.jsonl                  # append-only, server sequence + server time
      trials/<trial-id>/<attempt-id>/
        chunks/<seq>.f32 + <seq>.json   # as uploaded, kept until verified
        microphone.wav              # one contiguous recording, or
        microphone-segNN.wav        # one per contiguous segment after a gap or overlap
                                    # (each segment's start frame is in trial.json)
        trial.json                  # the iPad's trial record + the server's upload check
        video.<mp4|webm|mov>, video.json   # sessions of 2026-12-06/07 only (saved video, D13); the
                                           # question-based study records no video

Rules carried from goal.md:
- identifiers are generated or validated against a safe pattern; nothing
  from a request becomes a path without that check;
- a chunk is written and flushed before it is acknowledged; the same chunk
  sent twice is accepted only if its bytes are identical;
- continuity is checked from the chunk sample positions; a missing range is
  recorded as a gap, never filled with silence;
- files are finalised atomically (write to a temporary name, then replace);
- an attempt is never marked complete by the store: `upload_complete` says
  only that the audio arrived intact. Outcomes are adjudicated by people.

Audio is kept as 32-bit float WAV (format 3), the samples exactly as the
iPad captured them.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import struct
import threading
from pathlib import Path

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MAX_CHUNK_BYTES = 4 * 1024 * 1024
SAMPLE_BYTES = 4


# Saved video (2026-12-06/07, decisions.md D13) was withdrawn by the question-based study
# (DEVELOPMENT_PLAN.md, 2026-12-09: camera off). Videos already saved stay readable
# (replay_api.py, tools/retention_report.py); nothing writes new ones.


class StoreError(Exception):
    """A request the store refuses. `status` is the HTTP status to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def safe_id(value, what: str) -> str:
    # fullmatch: "$" in match() also accepts a trailing newline (M5-003 R49 note).
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise StoreError(f"invalid {what}")
    return value


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".partial")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _json_bytes(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def float_wav(samples: bytes, sample_rate: int, channels: int = 1) -> bytes:
    """A WAV file around little-endian float32 samples (WAVE_FORMAT_IEEE_FLOAT)."""
    if len(samples) % (SAMPLE_BYTES * channels):
        raise ValueError("sample bytes are not whole frames")
    block = SAMPLE_BYTES * channels
    fmt = struct.pack("<HHIIHH", 3, channels, sample_rate, sample_rate * block, block, 32)
    # A fact chunk is required for non-PCM formats.
    fact = struct.pack("<I", len(samples) // block)
    body = (b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"fact" + struct.pack("<I", len(fact)) + fact
            + b"data" + struct.pack("<I", len(samples)) + samples)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def check_continuity(chunks: list[dict]) -> dict:
    """Chunks (seq, start_frame, samples) in, segments and gaps out.

    Ordered by seq. A chunk that starts after the previous one ends opens a
    gap; one that starts before it ends is an overlap, reported and never
    merged. Missing sequence numbers are reported too.
    """
    chunks = sorted(chunks, key=lambda c: c["seq"])
    segments, gaps, overlaps, missing_seq = [], [], [], []
    prev = None
    for c in chunks:
        if prev is not None:
            if c["seq"] != prev["seq"] + 1:
                missing_seq.extend(range(prev["seq"] + 1, c["seq"]))
            end = prev["start_frame"] + prev["samples"]
            if c["start_frame"] > end:
                gaps.append({"from_frame": end, "to_frame": c["start_frame"], "missing_samples": c["start_frame"] - end})
            elif c["start_frame"] < end:
                overlaps.append({"seq": c["seq"], "start_frame": c["start_frame"], "previous_end": end})
        if not segments or c["start_frame"] != segments[-1]["start_frame"] + segments[-1]["samples"]:
            segments.append({"start_frame": c["start_frame"], "samples": 0, "seqs": []})
        segments[-1]["samples"] += c["samples"]
        segments[-1]["seqs"].append(c["seq"])
        prev = c
    if chunks and chunks[0]["seq"] != 0:
        missing_seq = list(range(0, chunks[0]["seq"])) + missing_seq
    return {"segments": segments, "gaps": gaps, "overlaps": overlaps, "missing_seq": missing_seq}


class SessionStore:
    def __init__(self, root: Path, *, repo: Path | None = None):
        root = Path(root).resolve()
        if repo is not None:
            repo = Path(repo).resolve()
            if root == repo or repo in root.parents:
                raise StoreError("the research-data root must be outside the repository", 500)
        root.mkdir(parents=True, exist_ok=True)
        self.root = root
        self.lock = threading.RLock()

    # --- sessions -----------------------------------------------------------

    def session_dir(self, session_id: str) -> Path:
        return self.root / safe_id(session_id, "session id")

    def create_session(self, session_id: str, record: dict) -> dict:
        d = self.session_dir(session_id)
        with self.lock:
            if d.exists():
                raise StoreError("session already exists", 409)
            d.mkdir(parents=True)
            rec = {**record, "session_id": session_id, "created_at": _now_iso()}
            _write_atomic(d / "session.json", _json_bytes(rec))
            self.append_event(session_id, {"kind": "session_created"})
            return rec

    def session(self, session_id: str) -> dict:
        p = self.session_dir(session_id) / "session.json"
        if not p.exists():
            raise StoreError("no such session", 404)
        return json.loads(p.read_text(encoding="utf-8"))

    def update_session(self, session_id: str, **fields) -> dict:
        with self.lock:
            rec = self.session(session_id)
            rec.update(fields)
            _write_atomic(self.session_dir(session_id) / "session.json", _json_bytes(rec))
            return rec

    # --- events ---------------------------------------------------------------

    def append_event(self, session_id: str, record: dict) -> dict:
        d = self.session_dir(session_id)
        if not d.exists():
            raise StoreError("no such session", 404)
        with self.lock:
            path = d / "events.jsonl"
            seq = 0
            if path.exists():
                with open(path, "rb") as f:
                    seq = sum(1 for _ in f)
            rec = {"server_seq": seq + 1, "server_time": _now_iso(), **record}
            with open(path, "ab") as f:
                f.write((json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
                f.flush()
                os.fsync(f.fileno())
            return rec

    def events(self, session_id: str) -> list[dict]:
        path = self.session_dir(session_id) / "events.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    # --- recordings --------------------------------------------------------------

    def attempt_dir(self, session_id: str, trial_id: str, attempt_id: str) -> Path:
        return (self.session_dir(session_id) / "trials" / safe_id(trial_id, "trial id")
                / safe_id(attempt_id, "attempt id"))

    def put_chunk(self, session_id: str, trial_id: str, attempt_id: str, *, seq: int,
                  start_frame: int, sample_rate: int, data: bytes) -> dict:
        if not self.session_dir(session_id).exists():
            raise StoreError("no such session", 404)
        for name, v in (("seq", seq), ("start_frame", start_frame), ("sample_rate", sample_rate)):
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise StoreError(f"invalid {name}")
        if not 8000 <= sample_rate <= 192000:
            raise StoreError("invalid sample_rate")
        if not data or len(data) % SAMPLE_BYTES or len(data) > MAX_CHUNK_BYTES:
            raise StoreError("chunk body must be whole float32 samples, at most 4 MB")
        d = self.attempt_dir(session_id, trial_id, attempt_id)
        with self.lock:
            if (d / "trial.json").exists():
                raise StoreError("attempt already finalised", 409)
            cd = d / "chunks"
            cd.mkdir(parents=True, exist_ok=True)
            name = f"{seq:06d}"
            digest = hashlib.sha256(data).hexdigest()
            meta = {"seq": seq, "start_frame": start_frame, "sample_rate": sample_rate,
                    "samples": len(data) // SAMPLE_BYTES, "sha256": digest}
            mp = cd / f"{name}.json"
            if mp.exists():
                old = json.loads(mp.read_text(encoding="utf-8"))
                if {k: old[k] for k in meta} != meta:
                    raise StoreError("a different chunk with this sequence number exists", 409)
                return {"ok": True, "seq": seq, "duplicate": True}
            _write_atomic(cd / f"{name}.f32", data)
            _write_atomic(mp, _json_bytes({**meta, "received_at": _now_iso()}))
            return {"ok": True, "seq": seq, "sha256": digest}

    def chunks(self, session_id: str, trial_id: str, attempt_id: str) -> list[dict]:
        cd = self.attempt_dir(session_id, trial_id, attempt_id) / "chunks"
        if not cd.exists():
            return []
        return sorted((json.loads(p.read_text(encoding="utf-8")) for p in cd.glob("*.json")),
                      key=lambda c: c["seq"])

    def finalize_attempt(self, session_id: str, trial_id: str, attempt_id: str, *,
                         declared: dict, trial_record: dict) -> dict:
        """Check the upload against what the iPad says it sent, write the WAV
        file(s) and trial.json. `declared` = {chunks, first_frame, next_frame,
        sample_rate}: the iPad's own count and frame range."""
        d = self.attempt_dir(session_id, trial_id, attempt_id)
        with self.lock:
            if (d / "trial.json").exists():
                return json.loads((d / "trial.json").read_text(encoding="utf-8"))["upload"]
            chunks = self.chunks(session_id, trial_id, attempt_id)
            cont = check_continuity(chunks)
            rates = {c["sample_rate"] for c in chunks}
            problems = []
            if len(rates) > 1:
                problems.append("mixed sample rates")
            if declared.get("chunks") != len(chunks):
                problems.append(f"iPad declared {declared.get('chunks')} chunks, server has {len(chunks)}")
            if chunks:
                first, last = chunks[0], chunks[-1]
                if declared.get("first_frame") != first["start_frame"]:
                    problems.append("first frame differs from the iPad's")
                if declared.get("next_frame") != last["start_frame"] + last["samples"]:
                    problems.append("end frame differs from the iPad's")
            if cont["missing_seq"]:
                problems.append("missing chunk sequence numbers")
            # Overlaps and gaps are faults in the recording (the capture
            # timeline was inconsistent), not losses in the upload: they are
            # reported and the segments kept apart, never merged or filled.
            rate = rates.pop() if len(rates) == 1 else declared.get("sample_rate")
            files = []
            if len(cont["segments"]) and rate:
                single = len(cont["segments"]) == 1
                for n, seg in enumerate(cont["segments"]):
                    data = b"".join((d / "chunks" / f"{s:06d}.f32").read_bytes() for s in seg["seqs"])
                    name = "microphone.wav" if single else f"microphone-seg{n:02d}.wav"
                    _write_atomic(d / name, float_wav(data, rate))
                    files.append({"file": name, "start_frame": seg["start_frame"], "samples": seg["samples"],
                                  "sha256": hashlib.sha256(data).hexdigest()})
            upload = {
                "chunks": len(chunks), "sample_rate": rate, "files": files,
                "gaps": cont["gaps"], "overlaps": cont["overlaps"], "missing_seq": cont["missing_seq"],
                "problems": problems, "declared": declared,
                # Everything the iPad says it sent is here, in order. The iPad
                # may delete its copy only on this.
                "upload_complete": not problems and bool(files),
                # Separately: was the recording itself unbroken? A capture gap
                # is a fault in the recording, not a lost upload.
                "recording_continuous": not cont["gaps"] and not cont["overlaps"] and len(files) == 1,
                "checked_at": _now_iso(),
            }
            if not chunks:
                problems.append("no chunks received")
                upload["upload_complete"] = declared.get("chunks") == 0
            d.mkdir(parents=True, exist_ok=True)       # an attempt with no chunks has no directory yet (R32-F07)
            _write_atomic(d / "trial.json", _json_bytes({"upload": upload, "trial": trial_record}))
            self.append_event(session_id, {"kind": "attempt_finalized", "trial_id": trial_id,
                                           "attempt_id": attempt_id, "upload_complete": upload["upload_complete"],
                                           "recording_continuous": upload["recording_continuous"],
                                           "gaps": len(cont["gaps"]), "problems": problems})
            return upload
