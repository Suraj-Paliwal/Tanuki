"""The two five-point ratings asked after each trial (goal.md 3, 9; ui/ux.md 5).

The researcher asks the questions aloud after a trial and records the answers on the
researcher page; the server stores them next to the attempt:

    <root>/<session>/trials/<trial>/<attempt>/rating.json
      {"schema": "tanuki-rating-1", "questions_version": ..., "questions_status": "placeholder",
       "values": {"burden": 1..5 | "skipped", "interruption": 1..5 | "skipped" | "n/a"},
       "note": "...", "recorded_at": ...}

The questions and their status come from config/ratings.json (placeholder wording until
the researcher supplies it, goal.md 14). "skipped" (asked, not answered or declined) and
"n/a" (not applicable) are kept apart from every number and never become one. The
interruption question applies only when an encouragement played in the attempt; then
"n/a" is refused, and otherwise any number is refused (ui/ux.md: "no-prompt interruption
rating is N/A"). A saved rating is replaced only with the version it replaces, and the
earlier one is kept under rating-history/, as score sheets are (score_api.save_sheet).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
from pathlib import Path

from session_store import SessionStore, StoreError

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config" / "ratings.json"
SCHEMA = "tanuki-rating-1"
SKIPPED, NA = "skipped", "n/a"


def questions(config: Path = CONFIG) -> dict:
    doc = json.loads(config.read_text(encoding="utf-8"))
    qs = doc.get("questions")
    if not isinstance(qs, list) or len(qs) != 2 or {q.get("id") for q in qs} != {"burden", "interruption"}:
        raise StoreError("config/ratings.json must define the two questions burden and interruption", 500)
    return {"version": doc.get("version"), "status": doc.get("status"), "questions": qs}


def _record(store: SessionStore, session: str, trial: str, attempt: str) -> tuple[Path, dict]:
    d = store.attempt_dir(session, trial, attempt)
    f = d / "trial.json"
    if not f.is_file():
        raise StoreError("no such attempt (a rating is recorded after the trial has ended)", 404)
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise StoreError("this attempt's record cannot be read", 409) from None
    t = rec.get("trial", rec) if isinstance(rec, dict) else None
    if not isinstance(t, dict):
        t = {}
    return d, t


def encouragement_played(trial: dict) -> bool | None:
    """Did an encouragement become audible in this attempt? True, False, or None when the record
    cannot tell (an attempt recovered after a reload has no play record; R53-F05). One cut off
    before its audible start (a stop or fault inside the commit lead) did not play."""
    plays = trial.get("plays")
    if not isinstance(plays, list):
        return None
    term = trial.get("terminal") or {}
    end = term.get("t") if isinstance(term, dict) else None
    for p in plays:
        if isinstance(p, dict) and p.get("clip") == "encouragement":
            start = p.get("audible_start_estimate")
            # In a question-based story an answer can close (End answer, the mark, the time limit)
            # between committing the encouragement and its sound: stopped before its audible start,
            # nobody heard it (R61-F03).
            stopped = p.get("stopped_at")
            if isinstance(start, (int, float)) and isinstance(stopped, (int, float)) and stopped <= start:
                continue
            if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or start <= end:
                return True
    return False


def _version(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def attempts(store: SessionStore, session: str, config: Path = CONFIG) -> dict:
    """The session's finished attempts with what the rating form needs."""
    sdir = store.session_dir(session)
    if not (sdir / "session.json").is_file():
        raise StoreError("no such session", 404)
    out = []
    for tfile in sorted(sdir.glob("trials/*/*/trial.json")):
        d = tfile.parent
        trial_id, attempt_id = d.parent.name, d.name
        try:
            _, t = _record(store, session, trial_id, attempt_id)
        except StoreError:
            t = {}
        rating = None
        if (d / "rating.json").is_file():
            try:
                rating = json.loads((d / "rating.json").read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, ValueError):
                rating = {"error": "cannot be read"}
        out.append({"trial_id": trial_id, "attempt_id": attempt_id,
                    "terminal": (t.get("terminal") or {}).get("reason") if isinstance(t.get("terminal"), dict) else None,
                    "encouragement_played": encouragement_played(t),
                    "rating": rating, "rating_version": _version(d / "rating.json")})
    return {"attempts": out, **questions(config)}


def check_values(values, prompt_played: bool | None) -> dict:
    if not isinstance(values, dict) or set(values) != {"burden", "interruption"}:
        raise StoreError("values must give burden and interruption")
    out = {}
    for key in ("burden", "interruption"):
        v = values[key]
        # Unknown whether the prompt played (prompt_played None): the researcher decides.
        applies = key == "burden" or prompt_played is not False
        if key == "interruption" and prompt_played is None and v == NA:
            out[key] = v
            continue
        if v == SKIPPED:
            out[key] = v
        elif v == NA:
            if applies:
                raise StoreError(f"{key} applies to this attempt: give 1 to 5, or skipped")
            out[key] = v
        elif isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5:
            if not applies:
                raise StoreError("no encouragement played in this attempt: the interruption rating is n/a")
            out[key] = v
        else:
            raise StoreError(f"{key} must be 1 to 5, skipped or n/a")
    return out


def save(store: SessionStore, session: str, trial: str, attempt: str, values, note: str = "",
         replaces: str | None = None, config: Path = CONFIG) -> dict:
    d, t = _record(store, session, trial, attempt)
    if not isinstance(note, str) or len(note) > 2000:
        raise StoreError("note must be text of at most 2000 characters")
    checked = check_values(values, encouragement_played(t))
    q = questions(config)
    doc = {"schema": SCHEMA, "questions_version": q["version"], "questions_status": q["status"],
           "values": checked, "note": note,
           "recorded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    body = (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    target = d / "rating.json"
    with store.lock:
        if _version(target) != replaces:
            raise StoreError("a saved rating exists that this page did not open, or it has changed: reload the page"
                             if replaces is None or target.is_file() else "the saved rating no longer exists: reload the page", 409)
        part = d / f".rating.json.{os.getpid()}.{os.urandom(4).hex()}.partial"
        with open(part, "wb") as fh:
            fh.write(body)
            fh.flush()
            os.fsync(fh.fileno())
        if target.is_file():
            hist = d / "rating-history"
            hist.mkdir(exist_ok=True)
            shutil.copy2(target, hist / f"rating-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.json")
        os.replace(part, target)
    store.append_event(session, {"kind": "rating_recorded", "trial_id": trial, "attempt_id": attempt,
                                 "questions_version": q["version"]})
    return {"saved": True, "version": hashlib.sha256(body).hexdigest(), "values": checked}


def read(attempt_dir: Path) -> dict | None:
    """The attempt's rating values for analysis, or None. An unreadable file is None."""
    f = attempt_dir / "rating.json"
    if not f.is_file():
        return None
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("values"), dict):
        return None
    return {"values": doc["values"], "questions_version": doc.get("questions_version"),
            "questions_status": doc.get("questions_status")}
