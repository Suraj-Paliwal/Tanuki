"""Draft transcripts of recorded attempts, on this PC (M5; goal.md 8, 10).

    python transcribe.py --data-root <dir> [--session <id>] [--language ja|en] [--overwrite-drafts]

For each attempt's recording (trial.json upload.files), runs whisper.cpp
(tools/install_whisper.py; runtime/whisper/) and writes

    <attempt>/transcript.json
      {"schema": "tanuki-transcript-1", "status": "machine-draft",
       "engine": {"name": "whisper.cpp", "release": ..., "executable_sha256": ...,
                  "model": ..., "model_sha256": ..., "language": "ja"},
       "time_basis": "audio_clock", "generated_at": ...,
       "segments": [{"start": t, "end": t, "text": "...", "file": i}, ...]}

Segment times are seconds on the attempt's audio clock (the recording file's start plus
the position whisper reports), the same clock as score sheets and trial.json.

A machine draft is an aid for listening, never a score: people score (goal.md 8: do not
generate grades). A transcript whose status is not "machine-draft" (corrected by a
person) is never overwritten: this is checked before the engine runs and again just
before the file is replaced (R51-F05). An existing draft is replaced only with
--overwrite-drafts, and the earlier one is kept in transcript-history/.

The recording is read, never changed. It is converted to 16 kHz 16-bit mono in a work
folder inside the attempt folder (`.transcribe-work-*`), so participant audio never
leaves the research-data root, even if the process is killed (R51-F04); the folder is
deleted afterwards, and stale ones are swept at the next run.

The model file is checked against its pinned SHA-256 once per run, and the executable's
digest is recorded (R51-F06). --language selects Japanese or English (goal.md 0.5, D12;
R51-F07); English accuracy is not yet measured.

Local only: nothing leaves this PC. The console shows counts and error kinds, never what
was said.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from math import gcd
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from session_store import safe_id  # noqa: E402

RELEASE = "b5454"
WHISPER = ROOT / "runtime" / "whisper"
MODEL_NAME = "ggml-large-v3-turbo-q8_0.bin"
MODEL_SHA256 = "317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1"
SCHEMA = "tanuki-transcript-1"
LANGUAGES = ("ja", "en")
WORK_PREFIX = ".transcribe-work-"
TIMEOUT_S = 3600


class TranscribeError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def engine(verify: bool = False) -> dict:
    """The installed engine: {"exe", "model", "exe_sha256", "model_sha256"}. With verify, the
    model must match its pinned digest."""
    exe = next((WHISPER / RELEASE).rglob("whisper-cli.exe"), None) if (WHISPER / RELEASE).is_dir() else None
    model = WHISPER / "models" / MODEL_NAME
    if exe is None or not model.is_file():
        raise TranscribeError("whisper.cpp is not installed: run python tools/install_whisper.py")
    out = {"exe": exe, "model": model, "exe_sha256": None, "model_sha256": MODEL_SHA256}
    if verify:
        got = _sha256(model)
        if got != MODEL_SHA256:
            raise TranscribeError(f"the model file does not match its pinned SHA-256 ({got[:12]}…): reinstall it")
        out["exe_sha256"] = _sha256(exe)
    return out


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    """A float32 WAV (format 3, session_store.float_wav) or a 16-bit PCM WAV, as float mono."""
    raw = path.read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise TranscribeError(f"{path.name}: not a WAV file")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        cid, size = raw[pos:pos + 4], int.from_bytes(raw[pos + 4:pos + 8], "little")
        if cid == b"fmt ":
            fmt = raw[pos + 8:pos + 24]
        elif cid == b"data":
            data = raw[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)
    if fmt is None or data is None or len(fmt) < 16:
        raise TranscribeError(f"{path.name}: no format or data")
    tag, channels, rate = int.from_bytes(fmt[0:2], "little"), int.from_bytes(fmt[2:4], "little"), int.from_bytes(fmt[4:8], "little")
    bits = int.from_bytes(fmt[14:16], "little")
    if tag == 3 and bits == 32:
        x = np.frombuffer(data[: len(data) // 4 * 4], dtype="<f4").astype(np.float64)
    elif tag == 1 and bits == 16:
        x = np.frombuffer(data[: len(data) // 2 * 2], dtype="<i2") / 32768.0
    else:
        raise TranscribeError(f"{path.name}: unsupported WAV format (tag {tag}, {bits} bits)")
    if channels < 1 or rate < 1:
        raise TranscribeError(f"{path.name}: bad channel count or rate")
    if channels > 1:
        x = x[: len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    return x, rate


read_float_wav = read_wav        # earlier name


def to_16k_pcm(x: np.ndarray, rate: int, out: Path) -> None:
    g = gcd(rate, 16000)
    y = resample_poly(x, 16000 // g, rate // g) if rate != 16000 else x
    pcm = (np.clip(y, -1, 1) * 32767).round().astype("<i2")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(pcm.tobytes())


def make_runner(eng: dict, language: str = "ja", threads: int | None = None):
    """A function running whisper-cli on one 16 kHz file: [{"start", "end", "text"}] in
    seconds from the file start."""
    if language not in LANGUAGES:
        raise TranscribeError(f"language must be one of {LANGUAGES}")

    def run(wav16: Path, out_prefix: Path) -> list[dict]:
        cmd = [str(eng["exe"]), "-m", str(eng["model"]), "-f", str(wav16), "-l", language, "-oj",
               "-of", str(out_prefix), "-np", "-t", str(threads or max(1, (os.cpu_count() or 4) - 2))]
        try:
            res = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise TranscribeError(f"whisper-cli took longer than {TIMEOUT_S} s") from None
        if res.returncode != 0:
            raise TranscribeError(f"whisper-cli failed (exit {res.returncode})")
        doc = json.loads(Path(f"{out_prefix}.json").read_text(encoding="utf-8"))
        segs = []
        for s in doc.get("transcription", []) if isinstance(doc, dict) else []:
            off = s.get("offsets") or {}
            text = str(s.get("text") or "").strip()
            if text:
                segs.append({"start": off.get("from", 0) / 1000.0, "end": off.get("to", 0) / 1000.0, "text": text})
        return segs

    run.language = language
    return run


def _files(rec) -> tuple[list[dict], float]:
    """The recording files and sample rate from a trial record, checked (R51-F02)."""
    if not isinstance(rec, dict):
        raise TranscribeError("the trial record is not an object")
    up = rec.get("upload") or {}
    if not isinstance(up, dict):
        raise TranscribeError("the upload record is not an object")
    sr = up.get("sample_rate") or 48000
    if isinstance(sr, bool) or not isinstance(sr, (int, float)) or sr <= 0:
        raise TranscribeError("bad sample rate in the record")
    files = up.get("files") or []
    if not isinstance(files, list):
        raise TranscribeError("bad file list in the record")
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get("file"), str) \
                or isinstance(f.get("start_frame"), bool) or not isinstance(f.get("start_frame"), int):
            raise TranscribeError("bad file entry in the record")
        if Path(f["file"]).name != f["file"]:
            raise TranscribeError(f"bad file name in the record: {f['file']}")
    return files, sr


def _status(target: Path) -> tuple[str | None, bytes | None]:
    """(status, bytes) of an existing transcript; status "unreadable" if it is not a transcript object."""
    if not target.exists():
        return None, None
    raw = target.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "unreadable", raw
    if not isinstance(doc, dict):
        return "unreadable", raw
    return str(doc.get("status")), raw


def sweep_work(attempt_dir: Path) -> None:
    """Work folders and unfinished transcript files left by a killed or failed run (R52-F02)."""
    for d in attempt_dir.glob(WORK_PREFIX + "*"):
        shutil.rmtree(d, ignore_errors=True)
    for f in attempt_dir.glob(".transcript.json.*.partial"):
        try:
            f.unlink()
        except OSError:
            pass


def transcribe_attempt(attempt_dir: Path, *, overwrite_drafts: bool = False, runner=None, eng: dict | None = None) -> dict:
    """Write <attempt>/transcript.json; returns {"status", "segments", "files"}."""
    sweep_work(attempt_dir)
    rec = json.loads((attempt_dir / "trial.json").read_text(encoding="utf-8"))
    files, sr = _files(rec)
    target = attempt_dir / "transcript.json"
    status, before = _status(target)
    if status == "unreadable":
        return {"status": "skipped: an unreadable transcript exists", "segments": 0, "files": len(files)}
    if status is not None and status != "machine-draft":
        return {"status": "skipped: corrected by a person", "segments": 0, "files": len(files)}
    if status is not None and not overwrite_drafts:
        return {"status": "skipped: draft exists", "segments": 0, "files": len(files)}
    if not files:
        return {"status": "skipped: no recording", "segments": 0, "files": 0}
    if runner is None:
        eng = eng or engine(verify=True)
        runner = make_runner(eng)
    segments = []
    work = Path(tempfile.mkdtemp(prefix=WORK_PREFIX, dir=attempt_dir))      # inside the data root (R51-F04)
    try:
        for i, f in enumerate(files):
            x, rate = read_wav(attempt_dir / f["file"])
            wav16 = work / f"part{i}.wav"
            to_16k_pcm(x, rate, wav16)
            start = f["start_frame"] / sr
            for s in runner(wav16, work / f"part{i}"):
                segments.append({"start": round(start + s["start"], 3), "end": round(start + s["end"], 3),
                                 "text": s["text"], "file": i})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    doc = {"schema": SCHEMA, "status": "machine-draft",
           "engine": {"name": "whisper.cpp", "release": RELEASE, "executable_sha256": (eng or {}).get("exe_sha256"),
                      "model": MODEL_NAME, "model_sha256": (eng or {}).get("model_sha256"),
                      "language": getattr(runner, "language", "ja")},
           "time_basis": "audio_clock", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "note": "Machine draft for listening; not a score and not a corrected transcript.",
           "segments": segments}
    body = (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    part = target.with_name(f".transcript.json.{os.getpid()}.{os.urandom(4).hex()}.partial")
    with open(part, "wb") as fh:
        fh.write(body)
        fh.flush()
        os.fsync(fh.fileno())
    # Checked again just before replacing: a person may have saved a correction meanwhile (R51-F05).
    now_status, now_bytes = _status(target)
    if now_bytes != before:
        part.unlink()
        return {"status": "skipped: the transcript changed while the engine ran", "segments": 0, "files": len(files)}
    if now_status is not None:
        hist = attempt_dir / "transcript-history"
        hist.mkdir(exist_ok=True)
        shutil.copy2(target, hist / f"transcript-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.json")
    try:
        os.replace(part, target)
    except OSError:
        part.unlink(missing_ok=True)            # never leave draft text behind (R52-F02)
        raise
    return {"status": "written", "segments": len(segments), "files": len(files),
            "sha256": hashlib.sha256(body).hexdigest()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--session")
    ap.add_argument("--language", choices=LANGUAGES, default="ja")
    ap.add_argument("--overwrite-drafts", action="store_true")
    args = ap.parse_args(argv)
    try:
        eng = engine(verify=True)
    except TranscribeError as e:
        print(f"cannot transcribe: {e}", file=sys.stderr)
        return 2
    runner = make_runner(eng, args.language)
    try:
        session = safe_id(args.session, "session id") if args.session else None
    except Exception:
        print(f"not a session ID: {args.session!r}", file=sys.stderr)
        return 2
    root = args.data_root.resolve()
    if not root.is_dir():                                  # R52-F01: never a silent success
        print(f"no such data root: {root}", file=sys.stderr)
        return 2
    seen = 0
    for tfile in sorted(root.glob("*/trials/*/*/trial.json")):
        sid = tfile.parents[3].name                    # <root>/<session>/trials/<trial>/<attempt> (R51-F01)
        if session and sid != session:
            continue
        seen += 1
        where = f"{sid}/{tfile.parent.parent.name}/{tfile.parent.name}"
        try:
            r = transcribe_attempt(tfile.parent, overwrite_drafts=args.overwrite_drafts, runner=runner, eng=eng)
            print(f"{where}: {r['status']} ({r['segments']} segment(s) from {r['files']} file(s))", flush=True)
        except Exception as e:      # one bad attempt never stops the rest (R51-F02); the kind, never the content
            print(f"{where}: not transcribed ({e.__class__.__name__}: {str(e)[:120]})", flush=True)
    if not seen:
        print(f"no attempts found for session {session}" if session else f"no recorded attempts under {root}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
