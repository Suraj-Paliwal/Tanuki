"""The researcher's scoring workspace on the local server (M5-003; goal.md 8, ui/ux.md 5).

Operator-only (tools/experiment_server.py checks the operator credential before any of
these runs). A person listens and decides; this only lists, serves and checks:

    list_attempts      every recorded attempt, its story and scoring state. Blind to the
                       pause condition: no threshold is shown (ui/ux.md "blind threshold
                       labels where feasible"; the encouragement itself is audible).
    attempt_view       what a scorer needs for one attempt: the story's seven units, the
                       recall boundaries, the recording files on the audio clock, and the
                       sheets already saved
    audio_pcm16        one recording file as 16-bit PCM WAV for the browser's player. The
                       float file the iPad captured is read, never changed
    save_sheet         checks a sheet (scoring.check_sheet), writes it atomically, keeps
                       any earlier version under scores/history/, and returns what the
                       attempt now scores to

Times in sheets are audio-clock seconds (scoring.TIME_BASIS); the page converts the
player's position with the file's start, so a file position is never stored.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import math
import os
import shutil
import struct
import wave
from pathlib import Path

import numpy as np

import scoring
from session_store import SessionStore, StoreError, safe_id

TEXTS = Path(__file__).resolve().parent / "stimuli" / "source" / "texts.json"
MAX_SHEET_BYTES = 64 * 1024


def _units(story_id: str | None, texts: Path = TEXTS) -> list[str]:
    """The story's seven unit descriptions, or numbered placeholders (development stories)."""
    try:
        story = json.loads(texts.read_text(encoding="utf-8"))["stories"].get(story_id) or {}
        units = story.get("units") or []
    except (OSError, ValueError, KeyError):
        units = []
    return [units[i] if i < len(units) else f"unit {i + 1}" for i in range(scoring.UNITS)]


def _examples(story_id: str | None, texts: Path = TEXTS) -> list:
    """The draft accept/insufficient examples per unit, where the story has them."""
    try:
        story = json.loads(texts.read_text(encoding="utf-8"))["stories"].get(story_id) or {}
    except (OSError, ValueError, KeyError):
        return []
    ex = {e.get("unit"): e for e in story.get("examples") or [] if isinstance(e, dict)}
    return [ex.get(i + 1) for i in range(scoring.UNITS)] if ex else []


def _story_review(story_id: str | None, texts: Path = TEXTS) -> str | None:
    """The story's review status as texts.json records it (draft materials say so; R55-F12)."""
    try:
        doc = json.loads(texts.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    story = doc.get("stories", {}).get(story_id) or {}
    return story.get("review") or (doc.get("status") if story else None)


def _subset(store: SessionStore) -> set:
    """(session, trial) pairs in the preselected double-scored subset, if one was chosen."""
    f = store.root / "double_scoring_subset.json"
    try:
        return {(r["session_id"], r["trial_id"]) for r in json.loads(f.read_text(encoding="utf-8"))["trials"]}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def list_attempts(store: SessionStore) -> dict:
    """{"attempts": [...], "problems": [...]}: how each attempt ended, whether its recording
    arrived whole, and its scoring state, as separate fields (ui/ux.md 5; R48-F06). A record
    that cannot be read is a problem, never a failed request (R48-F05)."""
    attempts, _, kinds, problems = scoring.load_attempts(store.root)
    subset = _subset(store)
    out = []
    for a in attempts:
        out.append({"session_id": a.session_id, "trial_id": a.trial_id, "attempt_id": a.attempt_id,
                    "story_id": a.story_id, "type": a.type, "terminal": a.terminal,
                    "upload_ok": a.recording_continuous is True and "upload_incomplete" not in a.deviations,
                    "outcome": a.outcome, "scored": a.scored, "needs_review": a.needs_review,
                    "full_units": a.full_units, "scorers": a.scorers, "problems": len(a.problems),
                    "double_score": (a.session_id, a.trial_id) in subset})
    return {"attempts": out, "problems": problems}


def _record(store: SessionStore, session: str, trial: str, attempt: str) -> tuple[Path, dict]:
    d = store.attempt_dir(session, trial, attempt)
    f = d / "trial.json"
    if not f.is_file():
        raise StoreError("no such attempt", 404)
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise StoreError("this attempt's record cannot be read", 409) from None
    if not isinstance(rec, dict) or not isinstance(rec.get("trial", rec), dict):
        raise StoreError("this attempt's record is incomplete (no trial record)", 409)       # R48-F05
    return d, rec


def attempt_view(store: SessionStore, session: str, trial: str, attempt: str, texts: Path = TEXTS) -> dict:
    d, rec = _record(store, session, trial, attempt)
    t = rec.get("trial", rec)
    up = rec.get("upload") or {}
    sr = up.get("sample_rate") or 48000
    files = [{"index": i, "start": f["start_frame"] / sr, "duration": f["samples"] / sr}
             for i, f in enumerate(up.get("files") or [])]
    sheets, versions = {}, {}
    for f in sorted((d / "scores").glob("*.json")) if (d / "scores").is_dir() else []:
        raw = f.read_bytes()
        versions[f.stem] = hashlib.sha256(raw).hexdigest()
        try:
            sheets[f.stem] = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            sheets[f.stem] = {"error": "cannot be read"}
    term = t.get("terminal") or {}
    prompt = next((p.get("audible_start_estimate") for p in t.get("plays") or [] if p.get("clip") == "encouragement"), None)
    return {"session_id": session, "trial_id": trial, "attempt_id": attempt, "story_id": t.get("story_id"),
            "type": t.get("type"), "units": _units(t.get("story_id"), texts),
            "examples": _examples(t.get("story_id"), texts),
            "story_review": _story_review(t.get("story_id"), texts),
            "markers": {"recall_zero": t.get("recall_zero"), "cap_at": t.get("cap_at"),
                        "encouragement_audible_start": prompt, "completion_mark_at": t.get("completion_mark_at"),
                        "terminal": term.get("reason"), "terminal_at": term.get("t"), "no_speech": bool(term.get("no_speech"))},
            # A question-based story (protocol question-v1): its three answers, as recorded live.
            "protocol": t.get("protocol"),
            "answers": [{**{k: w[k] for k in ("index", "question_id", "status", "route", "no_speech", "start", "end")},
                         "encouragement": scoring._prompt_audible_start(t, w["index"])}
                        for w in scoring.answer_windows(t)] if t.get("protocol") == scoring.PROTOCOL else [],
            "files": files, "recording_continuous": up.get("recording_continuous"),
            "upload_complete": up.get("upload_complete"),
            "time_basis": scoring.TIME_BASIS, "sheets": sheets, "sheet_versions": versions,
            "transcript": _transcript(d)}


def _transcript(d: Path) -> dict | None:
    """The attempt's transcript (transcribe.py), if any: a listening aid, never a score."""
    f = d / "transcript.json"
    if not f.is_file():
        return None
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return {"status": "unreadable", "segments": []}
    if not isinstance(doc, dict):                       # R51-F03: never stops the attempt from opening
        return {"status": "unreadable", "segments": []}
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None  # noqa: E731,E501
    segs = [{"start": num(s.get("start")), "end": num(s.get("end")), "text": str(s.get("text", ""))}
            for s in (doc.get("segments") if isinstance(doc.get("segments"), list) else []) if isinstance(s, dict)]
    eng = doc.get("engine") if isinstance(doc.get("engine"), dict) else {}
    return {"status": str(doc.get("status")), "engine": eng.get("model"), "segments": segs}


MAX_LISTENING_GAIN_DB = 48.0


def listening_gain_db(x: np.ndarray, target_dbfs: float = -6.0) -> float:
    """The gain that brings the recording's loud parts (99.9th percentile of |x|, so one click
    does not decide it) to target_dbfs, between 0 and MAX_LISTENING_GAIN_DB. The iPad records
    with no automatic gain, so a participant a metre away can be 50-60 dB below full scale
    (P01-Q01, 2026-12-09): too quiet to hear unless amplified for listening."""
    if not len(x):
        return 0.0
    level = float(np.percentile(np.abs(x), 99.9))
    if level <= 0:
        return 0.0
    return float(np.clip(target_dbfs - 20 * np.log10(level), 0.0, MAX_LISTENING_GAIN_DB))


def audio_pcm16(store: SessionStore, session: str, trial: str, attempt: str, index: int,
                gain: str | float | None = None) -> bytes:
    return listening_copy(store, session, trial, attempt, index, gain)[0]


def listening_copy(store: SessionStore, session: str, trial: str, attempt: str, index: int,
                   gain: str | float | None = None) -> tuple[bytes, float]:
    """One recording file of the attempt as 16-bit PCM WAV (the source file is unchanged).
    gain: None or 0 for the recording as it is; a number of dB; or "auto" (listening_gain_db).
    A listening copy only: amplified samples are clipped at full scale, times are unchanged, and
    the saved recording is never altered. Returns (WAV bytes, the gain used in dB)."""
    d, rec = _record(store, session, trial, attempt)
    files = (rec.get("upload") or {}).get("files") or []
    if not isinstance(index, int) or not 0 <= index < len(files):
        raise StoreError("no such recording file", 404)
    name = files[index]["file"]
    if Path(name).name != name:
        raise StoreError("bad file name in the record", 500)
    raw = (d / name).read_bytes()
    # A float WAV (format 3) written by session_store.float_wav: find the data chunk.
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise StoreError("not a WAV file", 500)
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        cid, size = raw[pos:pos + 4], struct.unpack("<I", raw[pos + 4:pos + 8])[0]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", raw[pos + 8:pos + 24])
        elif cid == b"data":
            data = raw[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)
    if fmt is None or data is None or fmt[0] != 3 or fmt[5] != 32:
        raise StoreError("unexpected recording format", 500)
    channels, rate = fmt[1], fmt[2]
    x = np.frombuffer(data, dtype="<f4")
    if gain == "auto":
        # Measured on the participant's own speaking time (the answers, or the recall), not on
        # the Tanuki's clips picked up from the loudspeaker, which are far louder (2026-12-09).
        t = rec.get("trial", rec)
        spans = [(w["start"], w["end"]) for w in scoring.answer_windows(t) if w["start"] is not None]
        if not spans and scoring._finite(t.get("recall_zero")):
            spans = [(t["recall_zero"], (t.get("terminal") or {}).get("t") or float("inf"))]
        start = files[index]["start_frame"] / rate
        keep = np.zeros(len(x), dtype=bool)
        for a, b in spans:
            keep[max(0, int((a - start) * rate)):(max(0, int((b - start) * rate)) if b != float("inf") else None)] = True
        # The Tanuki's own clips inside that time (the encouragement), picked up from the loudspeaker,
        # are louder than the voice and must not set the level (R66-F05): left out, with a 0.3 s tail.
        term_t = (t.get("terminal") or {}).get("t")
        for p in t.get("plays") or []:
            a, b = p.get("audible_start_estimate"), p.get("stopped_at") or p.get("audible_end_estimate")
            if not scoring._finite(b):
                # No recorded end (the attempt ended during the clip): to the end of the attempt (R67-F02).
                b = term_t if scoring._finite(term_t) else float("inf")
            if scoring._finite(a):
                b = min(b, start + len(x) / rate)
                keep[max(0, int((a - start) * rate)):max(0, int((b + 0.3 - start) * rate))] = False
        g = listening_gain_db(x[keep] if keep.any() else x)
        # The rest (the story and questions, the encouragement) gets at most the gain that keeps
        # its own loud parts under -6 dBFS, with 50 ms fades between, so the voice is lifted and the
        # louder Tanuki parts are not driven into the limiter (R66-F06).
        if keep.any() and (~keep).any():
            g_rest = min(g, listening_gain_db(x[~keep]))
            ramp = max(1, int(0.05 * rate))
            mask = np.convolve(keep.astype(float), np.ones(ramp) / ramp, mode="same")
            gain_curve = 10 ** ((g_rest + (g - g_rest) * mask) / 20)
        else:
            gain_curve = None
    else:
        g = float(gain or 0.0)
        gain_curve = None
    if not 0.0 <= g <= MAX_LISTENING_GAIN_DB:
        raise StoreError(f"gain must be 0-{MAX_LISTENING_GAIN_DB:.0f} dB or auto")
    if g:
        x = x * (gain_curve if gain == "auto" and gain_curve is not None else 10 ** (g / 20))
        # A soft limiter above -3 dBFS: the Tanuki's clips outside the answers are louder than the voice
        # and would otherwise be hard-clipped in the listener's ears (R66-F06). Never above full scale.
        knee = 10 ** (-3 / 20)
        over = np.abs(x) > knee
        x = x.copy()
        x[over] = np.sign(x[over]) * (knee + (1 - knee) * np.tanh((np.abs(x[over]) - knee) / (1 - knee)))
    pcm = (np.clip(x, -1, 1) * 32767).round().astype("<i2")
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(channels); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return b.getvalue(), g


def save_sheet(store: SessionStore, session: str, trial: str, attempt: str, name: str, sheet: dict,
               replaces: str | None = None) -> dict:
    """Check and store one sheet; return the attempt's scores after saving.

    `replaces` is the version (SHA-256, from attempt_view) of the saved sheet this one
    replaces, or None for a new sheet. A save that would replace a sheet the page did not
    open, or one that changed since, is refused (409): a saved sheet is never replaced
    silently (M5-003 R49-F01)."""
    d, rec = _record(store, session, trial, attempt)
    t = rec.get("trial", rec)
    adjudicator = name == "adjudicated"
    if not adjudicator:
        safe_id(name, "scorer id")
        if name.casefold() == "adjudicated":
            raise StoreError('"adjudicated" is the adjudicator\'s sheet: tick Adjudicate instead')
        if sheet.get("scorer_id") != name:
            raise StoreError("the sheet's scorer_id must be the scorer it is saved as")
    try:
        checked = scoring.check_sheet(sheet, adjudicator=adjudicator)
    except scoring.ScoringError as e:
        raise StoreError(str(e)) from e
    if checked["story_id"] != t.get("story_id"):
        raise StoreError(f"the sheet is for story {checked['story_id']}, this attempt played {t.get('story_id')}")
    body = (json.dumps(sheet, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    if len(body) > MAX_SHEET_BYTES:
        raise StoreError("sheet too large", 413)
    scores = d / "scores"
    with store.lock:
        scores.mkdir(exist_ok=True)
        # Windows file names ignore case: "s1" would overwrite "S1" (R48-F02).
        clash = [f.stem for f in scores.glob("*.json") if f.stem.casefold() == name.casefold() and f.stem != name]
        if clash:
            raise StoreError(f'a sheet named "{clash[0]}" already exists: to work on it, type exactly '
                             f'"{clash[0]}" with an empty form so it loads; otherwise choose another ID', 409)
        target = scores / f"{name}.json"
        current = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
        if current != replaces:
            raise StoreError(f'a saved sheet "{name}" exists that this page did not open: reopen the attempt '
                             f'with an empty form to load it, or choose another ID' if replaces is None
                             else f'the saved sheet "{name}" has changed or no longer exists: reopen the attempt', 409)
        # Write the new sheet first; only then keep a copy of the old one and replace it, so a
        # failed write never leaves the attempt without its current sheet (R48-F04).
        tmp = scores / f".{name}.json.partial"
        with open(tmp, "wb") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        if target.exists():
            hist = scores / "history"
            hist.mkdir(exist_ok=True)
            stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            shutil.copy2(target, hist / f"{name}-{stamp}.json")
        os.replace(tmp, target)
    sheets = {}
    for f in sorted(scores.glob("*.json")):
        try:
            sheets[f.stem] = scoring.check_sheet(json.loads(f.read_text(encoding="utf-8")),
                                                 adjudicator=(f.stem == "adjudicated"))
        except (scoring.ScoringError, OSError, UnicodeDecodeError, ValueError):
            continue
    a = scoring.score_attempt(session, dict(t, trial_id=trial, attempt_id=attempt), sheets, rec.get("upload"))
    return {"saved": f"{name}.json", "version": hashlib.sha256(body).hexdigest(), "outcome": a.outcome, "scored": a.scored, "needs_review": a.needs_review,
            "full_units": a.full_units, "initial_units": a.initial_units,
            "after_response_units": a.after_response_units, "problems": a.problems}
