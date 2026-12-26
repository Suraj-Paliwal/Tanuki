"""The behaviour record of a question-based story (review.md 2; Thesis Chapter 5 measures).

A person listens and marks intervals and events; this module checks, combines and calculates.
It never transcribes or classifies, and never changes the iPad's record. Sheets live beside the
score sheets, one per reviewer and one adjudicated:

    <attempt>/behavior/<reviewer-id>.json, adjudicated.json     (earlier versions: history/)

    {"schema": "tanuki-behavior-1", "reviewer_id": "S1", "role": "reviewer" | "adjudicator",
     "story_id": "S01", "time_basis": "audio_clock", "note": "",
     "answers": [{
        "question": 1,
        "question_end": 12.1 | null,       verified end of the question's words (else the estimate)
        "completion_onset": 30.2 | null,   spoken 「以上です」, its onset
        "speech_reviewed": true,           the whole answer was checked: every participant interval and revision
        "speech": [[13.0, 15.2], ...],     participant speech, overlap included, Tanuki excluded
        "closing": [30.2, 30.9] | null,    the closing phrase, kept out of speaking time
        "prompt_status": null | one of exposure.STATUSES,      reviewed audibility
        "prompt_onset": 17.0 | null, "prompt_end": 19.1 | null,
        "heard": null | "yes" | "no" | "unsure",               did the participant hear it (apart from audibility)
        "resumption": null | "content" | "continuous" | "closing_only" | "none" | "uncertain",
        "resumption_at": 20.4 | null,      first return to story content after a real pause
        "revisions": [{"at": 21.0, "kind": "within_answer" | "across_questions" | "repetition",
                       "unit": 3 | null, "old": "...", "new": "..."}],
        "completion": null | one of COMPLETIONS,
        "quality": null | "good" | "usable" | "unusable", "uncertain": false, "note": ""}]}

Times are seconds on the attempt's audio clock, as in the score sheets: sample i of a recording
segment is at (start_frame + i) / sample_rate. The microphone hears a sound after the estimated
playback time of the same sound by the capture delay, which is not measured here; every row
says how its times were obtained. A measure that cannot be known is blank with a reason, never 0.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import exposure
from session_store import SessionStore, StoreError, safe_id, save_versioned

SCHEMA, TIME_BASIS, PROTOCOL = "tanuki-behavior-1", "audio_clock", "question-v1"
HEARD = ("yes", "no", "unsure")
RESUMPTIONS = ("content", "continuous", "closing_only", "none", "uncertain")
REVISIONS = ("within_answer", "across_questions", "repetition")
COMPLETIONS = ("answered", "deliberate_skip", "nothing_recalled", "no_detected_speech", "time_limit", "stopped",
               "equipment_fault", "missing_audio")
QUALITIES = ("good", "usable", "unusable")
ORIGIN_TOLERANCE_S = 0.5          # a reviewed offset this near the detector's is the same pause (proposal)
MAX_BYTES = 128 * 1024


class BehaviorError(ValueError):
    pass


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _time(v, what: str):
    if v is not None and not _finite(v):
        raise BehaviorError(f"{what} must be a time or null")
    return None if v is None else float(v)


def _choice(v, allowed, what: str):
    if v is not None and v not in allowed:
        raise BehaviorError(f"{what} must be one of {', '.join(allowed)}, or null")
    return v


def _interval(v, what: str) -> list[float]:
    if not isinstance(v, (list, tuple)) or len(v) != 2 or not all(map(_finite, v)) or v[1] <= v[0]:
        raise BehaviorError(f"{what} must be [start, end] with end after start")
    return [float(v[0]), float(v[1])]


def _text(v, what: str) -> str:
    if v is None:
        return ""
    if not isinstance(v, str) or len(v) > 2000:
        raise BehaviorError(f"{what} must be text of at most 2000 characters")
    return v


def check_answer(x: dict) -> dict:
    if not isinstance(x, dict) or type(x.get("question")) is not int or x["question"] not in (1, 2, 3):
        raise BehaviorError("each answer needs its question: 1, 2 or 3")
    q = f"Q{x['question']}"
    speech = x.get("speech") or []
    if not isinstance(speech, list):
        raise BehaviorError(f"{q}: speech must be a list of intervals")
    revs = x.get("revisions") or []
    if not isinstance(revs, list) or not all(isinstance(r, dict) for r in revs):
        raise BehaviorError(f"{q}: revisions must be a list")
    out_revs = []
    for r in revs:
        if not _finite(r.get("at")) or r.get("kind") not in REVISIONS:
            raise BehaviorError(f"{q}: a revision needs a time and a kind ({', '.join(REVISIONS)})")
        unit = r.get("unit")
        if unit is not None and (type(unit) is not int or not 1 <= unit <= 7):
            raise BehaviorError(f"{q}: a revision's unit is 1 to 7, or null for a detail outside the seven")
        out_revs.append({"at": float(r["at"]), "kind": r["kind"], "unit": unit,
                         "old": _text(r.get("old"), f"{q} old"), "new": _text(r.get("new"), f"{q} new")})
    out = {"question": x["question"], "question_end": _time(x.get("question_end"), f"{q} question_end"),
           "completion_onset": _time(x.get("completion_onset"), f"{q} completion_onset"),
           "speech_reviewed": x.get("speech_reviewed", False),
           "speech": sorted(_interval(s, f"{q} speech") for s in speech),
           "closing": None if x.get("closing") is None else _interval(x["closing"], f"{q} closing"),
           "prompt_status": _choice(x.get("prompt_status"), exposure.STATUSES, f"{q} prompt_status"),
           "prompt_onset": _time(x.get("prompt_onset"), f"{q} prompt_onset"),
           "prompt_end": _time(x.get("prompt_end"), f"{q} prompt_end"),
           "heard": _choice(x.get("heard"), HEARD, f"{q} heard"),
           "resumption": _choice(x.get("resumption"), RESUMPTIONS, f"{q} resumption"),
           "resumption_at": _time(x.get("resumption_at"), f"{q} resumption_at"),
           "revisions": sorted(out_revs, key=lambda r: r["at"]),
           "completion": _choice(x.get("completion"), COMPLETIONS, f"{q} completion"),
           "quality": _choice(x.get("quality"), QUALITIES, f"{q} quality"),
           "uncertain": x.get("uncertain", False), "note": _text(x.get("note"), f"{q} note")}
    if not isinstance(out["speech_reviewed"], bool) or not isinstance(out["uncertain"], bool):
        raise BehaviorError(f"{q}: speech_reviewed and uncertain must be true or false")
    exposed = out["prompt_status"] in exposure.EXPOSED
    if (out["prompt_onset"] is not None or out["prompt_end"] is not None) and not exposed:
        raise BehaviorError(f"{q}: invitation times need the status audible or cut_short")
    if out["prompt_end"] is not None and (out["prompt_onset"] is None or out["prompt_end"] <= out["prompt_onset"]):
        raise BehaviorError(f"{q}: the invitation's end needs an earlier onset")
    if out["heard"] == "yes" and out["prompt_status"] is not None and not exposed:
        raise BehaviorError(f"{q}: heard needs an audible invitation")
    if (out["resumption"] == "content") != (out["resumption_at"] is not None):
        raise BehaviorError(f'{q}: a resumption time goes with resumption "content", and only with it')
    if out["closing"]:
        if "completion_onset" not in x:
            out["completion_onset"] = out["closing"][0]
        elif out["completion_onset"] != out["closing"][0]:
            raise BehaviorError(f"{q}: the closing phrase must start at its spoken-completion time")
    return out


def check_sheet(sheet: dict, *, adjudicator: bool = False) -> dict:
    """A validated copy, or BehaviorError naming the first problem."""
    if not isinstance(sheet, dict) or sheet.get("schema") != SCHEMA:
        raise BehaviorError(f"not a {SCHEMA} sheet")
    if not isinstance(sheet.get("reviewer_id"), str) or not sheet["reviewer_id"]:
        raise BehaviorError("reviewer_id missing")
    if sheet.get("time_basis") != TIME_BASIS:
        raise BehaviorError(f'time_basis must be "{TIME_BASIS}"')
    if not isinstance(sheet.get("story_id"), (str, type(None))):
        raise BehaviorError("story_id must be text")
    answers = sheet.get("answers")
    if not isinstance(answers, list):
        raise BehaviorError("answers must be a list")
    out = [check_answer(x) for x in answers]
    if len({x["question"] for x in out}) != len(out):
        raise BehaviorError("each question at most once")
    return {"schema": SCHEMA, "reviewer_id": sheet["reviewer_id"], "role": "adjudicator" if adjudicator else "reviewer",
            "story_id": sheet.get("story_id"), "time_basis": TIME_BASIS, "note": _text(sheet.get("note"), "note"),
            "answers": sorted(out, key=lambda x: x["question"])}


def _spans(upload: dict | None) -> list[tuple[float, float]]:
    sr = (upload or {}).get("sample_rate") or 48000
    return [(f["start_frame"] / sr, (f["start_frame"] + f["samples"]) / sr) for f in (upload or {}).get("files") or []
            if _finite(f.get("start_frame")) and _finite(f.get("samples"))]


def _covered(upload: dict | None, a: float, b: float) -> bool:
    """One continuous recorded part holds the whole of [a, b]."""
    return any(s - 0.05 <= a and b <= e + 0.05 for s, e in _merge(_spans(upload)))


def times_of(x: dict) -> list[float]:
    """Every time in an answer's record that must lie in the recording."""
    ts = [t for s in x["speech"] for t in s] + list(x["closing"] or []) + [r["at"] for r in x["revisions"]]
    return ts + [t for t in (x["question_end"], x["completion_onset"], x["prompt_onset"], x["prompt_end"], x["resumption_at"])
                 if t is not None]


def outside_recording(sheet: dict, upload: dict | None) -> list[float]:
    spans = _spans(upload)
    return [t for x in sheet["answers"] for t in times_of(x) if not any(a - 1e-6 <= t <= b + 1e-6 for a, b in spans)]


# --- reading and saving --------------------------------------------------------------------------

def load(attempt_dir: Path, trial: dict, read=None, upload: dict | None = None) -> tuple[dict, list[str]]:
    """({name: checked sheet}, problems). `read(path)` parses a file (and may record its hash)."""
    read = read or (lambda p: json.loads(p.read_text(encoding="utf-8")))
    d, sheets, problems = Path(attempt_dir) / "behavior", {}, []
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            s = check_sheet(read(f), adjudicator=f.stem == "adjudicated")
            if s["story_id"] not in (None, trial.get("story_id")):
                raise BehaviorError(f"is for story {s['story_id']}, the trial played {trial.get('story_id')}")
            if upload is not None and (bad := outside_recording(s, upload)):
                raise BehaviorError(f"{len(bad)} time(s) outside the recording (e.g. {bad[0]:.3f})")
            sheets[f.stem] = s
        except (BehaviorError, OSError, UnicodeDecodeError, ValueError) as e:
            problems.append(f"{f.name}: {e if isinstance(e, BehaviorError) else 'cannot be read'}; not used")
    return sheets, problems


def reviewed_answers(sheets: dict) -> dict[int, dict]:
    """The adjudicated answers by question: the only ones an analysis uses."""
    return {x["question"]: x for x in (sheets.get("adjudicated") or {}).get("answers", [])}


def save(store: SessionStore, session: str, trial_id: str, attempt: str, name: str, sheet: dict,
         replaces: str | None = None) -> dict:
    """Check and store one sheet, keeping the version it replaces (as score_api.save_sheet)."""
    d = store.attempt_dir(session, trial_id, attempt)
    try:
        rec = json.loads((d / "trial.json").read_text(encoding="utf-8"))
        t = rec.get("trial", rec)
        assert isinstance(t, dict)
    except (OSError, ValueError, AttributeError, AssertionError):
        raise StoreError("no such attempt, or its record cannot be read", 404) from None
    if t.get("protocol") != PROTOCOL:
        raise StoreError("behaviour sheets are for question-based stories")
    if name != "adjudicated":
        safe_id(name, "reviewer id")
        if name.casefold() == "adjudicated" or sheet.get("reviewer_id") != name:
            raise StoreError("the sheet's reviewer_id must be the reviewer it is saved as")
    try:
        checked = check_sheet(sheet, adjudicator=name == "adjudicated")
    except BehaviorError as e:
        raise StoreError(str(e)) from e
    if checked["story_id"] != t.get("story_id"):
        raise StoreError(f"the sheet is for story {checked['story_id']}, this attempt played {t.get('story_id')}")
    if bad := outside_recording(checked, rec.get("upload")):
        raise StoreError(f"{len(bad)} time(s) outside the recording (e.g. {bad[0]:.3f})")
    body = (json.dumps(checked, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    if len(body) > MAX_BYTES:
        raise StoreError("sheet too large", 413)
    save_versioned(store, d / "behavior", name, body, replaces)
    return {"saved": f"{name}.json", "version": hashlib.sha256(body).hexdigest(), "sheet": checked}


# --- measures ------------------------------------------------------------------------------------

def _union(intervals, lo: float, hi: float, holes=()) -> float:
    """Total time covered by the intervals inside [lo, hi], minus the holes."""
    def merged(xs):
        out = []
        for s, e in sorted((max(lo, s), min(hi, e)) for s, e in xs):
            if e <= s:
                continue
            if out and s <= out[-1][1]:
                out[-1][1] = max(out[-1][1], e)
            else:
                out.append([s, e])
        return out
    body, cut = merged(intervals), merged(holes)
    total = sum(e - s for s, e in body)
    return total - sum(max(0.0, min(e, y) - max(s, x)) for s, e in body for x, y in cut)


def _merge(intervals) -> list[list[float]]:
    out: list[list[float]] = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def _detected(trial: dict) -> list[list[float]]:
    out, on = [], None
    for e in trial.get("detector_events") or []:
        if e.get("kind") == "speech_onset" and _finite(e.get("event_time")):
            on = e["event_time"]
        elif e.get("kind") == "speech_offset" and on is not None and _finite(e.get("event_time")):
            out.append([on, e["event_time"]])
            on = None
    if on is not None:
        out.append([on, math.inf])
    return out


def _completion(q: dict, r: dict | None, terminal: dict, upload: dict | None) -> str:
    """Why the answer ended as it did. A skip or "nothing recalled" is only ever a reviewer's word."""
    if r and r["completion"]:
        return r["completion"]
    st = str(q.get("status"))
    if st == "not_reached":
        return "not_reached"
    if st.startswith("unknown"):
        return "unknown"
    if q.get("end_route") == "fault" or terminal.get("reason") == "FAULT" and st == "interrupted":
        return "equipment_fault"
    if st == "interrupted" or q.get("end_route") == "stopped":
        return "stopped"
    if not (upload or {}).get("files"):
        return "missing_audio"
    if q.get("end_route") == "answer_cap":
        return "time_limit_no_detected_speech" if q.get("no_speech") else "time_limit"
    return "ended_no_detected_speech" if q.get("no_speech") else "answered"


ROW_FIELDS = ["status", "completion", "end_route", "not_reached_reason", "reviewed", "speech_reviewed",
              "answer_start", "answer_start_method", "answer_end", "answer_end_reason", "live_ended_at", "completion_onset",
              "cap_s", "elapsed_s", "speaking_s", "detector_speech_s", "prompt_status", "prompt_status_estimated", "heard",
              "speech_offset", "deadline", "committed_at", "prompt_file_start", "prompt_onset", "prompt_end", "prompt_method",
              "next_speech_onset", "wait_s", "wait_error_s", "uninterrupted_silence_s", "deadline_to_onset_s", "overlap",
              "resumption", "resumption_at", "resumption_phase", "corrections", "repetitions", "changes_across_questions",
              "after_completion_prompt", "units_first", "units_before_prompt", "units_after_prompt",
              "units_between_deadline_and_sound", "quality", "uncertain", "unavailable"]


def rows(trial: dict, upload: dict | None, attempt, sheets: dict) -> list[dict]:
    """One row per question of the story (speech_behavior.csv). `attempt`: scoring.AttemptScore."""
    if trial.get("protocol") != PROTOCOL:
        return []
    reviewed = reviewed_answers(sheets)
    qs = {q.get("index"): q for q in trial.get("questions") or [] if isinstance(q, dict)}
    term = trial.get("terminal") if isinstance(trial.get("terminal"), dict) else {}
    units = {x["index"]: x for x in attempt.answers}
    return [_row(trial, upload, term, qs.get(k) or {"index": k, "status": (units.get(k) or {}).get("status") or "unknown"},
                 reviewed.get(k), units.get(k) or {}, k, attempt) for k in (1, 2, 3)]


def _row(trial, upload, term, q, r, u, k, attempt) -> dict:
    why = []
    row = {f: None for f in ROW_FIELDS}
    row.update(question=k, question_id=q.get("question_id"), status=q.get("status"), end_route=q.get("end_route"),
               not_reached_reason=q.get("not_reached_reason"), cap_s=q.get("cap_s"), reviewed=r is not None,
               speech_reviewed=bool(r and r["speech_reviewed"]), completion=_completion(q, r, term, upload))
    # Answer period: the question's audible end to the earliest valid end; every end kept apart.
    zero = q.get("answer_zero") if _finite(q.get("answer_zero")) else None
    if r and r["question_end"] is not None:
        b, how = r["question_end"], "reviewed"
    else:
        play = next((p for p in trial.get("plays") or [] if isinstance(p, dict) and p.get("clip") == "question"
                     and p.get("question") == k), None)
        est = exposure.speech_times(play)["end"] if play else None
        b, how = (est, exposure.speech_times(play)["method"]) if est is not None and zero is not None else (zero, "live answer start (estimate)")
    row["live_ended_at"] = q.get("ended_at") if _finite(q.get("ended_at")) else None
    row["completion_onset"] = (r or {}).get("completion_onset")
    if row["completion_onset"] is None and u.get("end_reason") == "spoken_completion":
        row["completion_onset"] = u.get("end")
    ends = [(t, why_) for t, why_ in ((row["completion_onset"], "spoken_completion"),
                                      (row["live_ended_at"], q.get("end_route") or "ended"),
                                      (term.get("t") if term.get("reason") in ("ABORTED", "FAULT") else None, "attempt_ended"))
            if _finite(t)]
    f, f_why = min(ends, key=lambda e: e[0]) if ends else (None, None)
    if zero is None and not (r and r["question_end"] is not None) or f is None or f <= (b if b is not None else math.inf):
        why.append("no answer period in the record")
        row.update(unavailable="; ".join(why))
        return row
    row.update(answer_start=b, answer_start_method=how, answer_end=f, answer_end_reason=f_why, elapsed_s=f - b)
    # The detector's own total, kept beside the reviewed one: it can include the Tanuki.
    row["detector_speech_s"] = _union(_detected(trial), b, f) if isinstance(trial.get("detector_events"), list) else None
    speech = _merge(r["speech"]) if r and r["speech_reviewed"] else None
    # Nothing can be counted, and so nothing found to be zero, where there is no usable recording.
    unheard = None if r is None else "the audio is marked unusable" if r["quality"] == "unusable" else \
        "the audio is marked missing" if r["completion"] == "missing_audio" else \
        None if _covered(upload, b, f) else "the recording does not cover the whole answer"
    if unheard:
        speech = None
        why.append(unheard)
    elif speech is None:
        why.append("speech intervals not reviewed")
    else:
        row["speaking_s"] = _union(speech, b, f, [r["closing"]] if r["closing"] else [])
    # The encouragement.
    e = exposure.of_question(trial, k, r)
    row.update(prompt_status=e["status"], prompt_status_estimated=(e.get("estimated") or e)["status"], prompt_onset=e["onset"],
               prompt_end=e["end"], prompt_file_start=e["file_start"], prompt_method=e["method"], heard=(r or {}).get("heard"))
    cand = next((c for c in q.get("candidates") or [] if isinstance(c, dict) and _finite(c.get("committed_at"))), None)
    if cand:
        row.update(deadline=cand.get("deadline"), committed_at=cand["committed_at"])
    a = e["onset"] if e["status"] in exposure.EXPOSED else None
    if a is None and e["status"] in exposure.UNKNOWN:
        why.append("the record cannot tell whether the encouragement was audible")
    if a is None and e["status"] in exposure.EXPOSED:
        why.append("the encouragement's first word has no time")
    if a is not None:
        row["after_completion_prompt"] = row["completion_onset"] is not None and a >= row["completion_onset"]
        if cand and _finite(cand.get("deadline")):
            row["deadline_to_onset_s"] = a - cand["deadline"]
        if speech is not None:
            _wait(row, speech, a, e["end"], cand, trial.get("threshold_s"), why)
    if r:
        row.update(resumption=r["resumption"], quality=r["quality"], uncertain=r["uncertain"], resumption_at=r["resumption_at"])
        if speech is not None:
            # Counted only once the whole answer was checked: a zero needs to have been looked for.
            row.update(corrections=sum(x["kind"] == "within_answer" for x in r["revisions"]),
                       repetitions=sum(x["kind"] == "repetition" for x in r["revisions"]),
                       changes_across_questions=sum(x["kind"] == "across_questions" for x in r["revisions"]))
        if r["resumption_at"] is not None and a is not None:
            t = r["resumption_at"]
            row["resumption_phase"] = ("before" if t < a else "during" if e["end"] is None or t <= e["end"] else "after")
    else:
        why.append("no adjudicated behaviour sheet")
    if attempt.scored:
        row.update(units_first=u.get("units_first"), units_before_prompt=u.get("before_prompt"),
                   units_after_prompt=u.get("after_prompt"), units_between_deadline_and_sound=u.get("between_cutoff_and_sound"))
    else:
        why.append("story not scored: no unit timing")
    row["unavailable"] = "; ".join(why) or None
    return row


def _wait(row, speech, a, p_end, cand, assigned, why) -> None:
    """Actual wait a - e and uninterrupted silence min(r, a) - e, from reviewed speech only."""
    over = next((s for s in speech if s[0] < a < s[1]), None)
    begins = p_end is not None and any(a <= s[0] < p_end for s in speech)
    if p_end is None and over is None:
        why.append("the encouragement's end is unknown: overlap not decided")
    else:
        row["overlap"] = ("ongoing_and_later" if begins else "ongoing_at_onset") if over else "starts_during" if begins else "none"
    origin = cand.get("origin_time") if cand else None
    if not _finite(origin):
        origin = cand["deadline"] - assigned if cand and _finite(cand.get("deadline")) and _finite(assigned) else None
    ends = [s[1] for s in speech if s[1] <= a]
    if origin is None or not ends:
        why.append("no participant speech offset to measure the wait from")
        return
    e = min(ends, key=lambda t: abs(t - origin))
    if abs(e - origin) > ORIGIN_TOLERANCE_S:
        why.append(f"no reviewed speech offset within {ORIGIN_TOLERANCE_S} s of the detector's ({origin:.3f})")
        return
    nxt = next((s[0] for s in speech if s[0] >= e), None)
    row.update(speech_offset=e, next_speech_onset=nxt, wait_s=a - e, uninterrupted_silence_s=min(nxt if nxt is not None else a, a) - e,
               wait_error_s=a - e - assigned if _finite(assigned) else None)


EVENT_FIELDS = ["question", "source", "reviewer", "role", "type", "start", "end", "speaker", "unit", "detail", "uncertain"]


def events(trial: dict, sheets: dict, adjudicated: dict) -> list[dict]:
    """behavior_events.csv: the live record's events and every sheet's, each with its source."""
    if trial.get("protocol") != PROTOCOL:
        return []
    out = []

    def add(question, source, type_, start, end=None, **kw):
        out.append({"question": question, "source": source, "type": type_, "start": start, "end": end, **kw})
    for p in trial.get("plays") or []:
        if isinstance(p, dict):
            w = exposure.speech_times(p)
            add(p.get("question"), "ipad_estimate", f"play_{p.get('clip')}", w["start"], w["end"], speaker="tanuki",
                detail=f"{w['method']}; stopped at {p['stopped_at']}" if _finite(p.get("stopped_at")) else w["method"])
    for s, e in _detected(trial):
        add(None, "ipad_detector", "speech_detected", s, None if e == math.inf else e,
            detail="participant or Tanuki: the detector cannot tell")
    for q in trial.get("questions") or []:
        if not isinstance(q, dict):
            continue
        for c in q.get("candidates") or []:
            add(q.get("index"), "ipad", "prompt_candidate", c.get("deadline"),
                detail="committed" if _finite(c.get("committed_at")) else f"cancelled: {c.get('cancel_reason')}")
        for b in q.get("boundary_speech") or []:
            add(q.get("index"), "ipad_detector", "boundary_speech", b.get("onset"), b.get("offset"), detail=b.get("outcome"))
        if _finite(q.get("ended_at")):
            add(q.get("index"), "ipad", "answer_end", q["ended_at"], detail=q.get("end_route"))
    for f in trial.get("flags") or []:
        if isinstance(f, dict):
            add(f.get("question"), "ipad", "flag", f.get("t"), detail=f.get("name"))
    for name, sh in sheets.items():
        who = {"reviewer": sh["reviewer_id"], "role": sh["role"]}
        for x in sh["answers"]:
            kw = {**who, "uncertain": x["uncertain"]}
            k = x["question"]
            for s, e in x["speech"]:
                add(k, "reviewer", "speech", s, e, speaker="participant", **kw)
            if x["closing"]:
                add(k, "reviewer", "closing_phrase", *x["closing"], speaker="participant", **kw)
            for t, type_ in ((x["question_end"], "question_end"), (x["completion_onset"], "spoken_completion"),
                             (x["resumption_at"], "resumption")):
                if t is not None:
                    add(k, "reviewer", type_, t, **kw)
            if x["prompt_status"]:
                add(k, "reviewer", "encouragement", x["prompt_onset"], x["prompt_end"], speaker="tanuki",
                    detail=f"{x['prompt_status']}; heard: {x['heard'] or 'not recorded'}", **kw)
            for v in x["revisions"]:
                add(k, "reviewer", f"revision_{v['kind']}", v["at"], unit=v["unit"], speaker="participant",
                    detail=" -> ".join(t for t in (v["old"], v["new"]) if t) or None, **kw)
    return out


# --- agreement, and participant x wait -------------------------------------------------------------

def agreement(pairs: list[tuple[dict, dict]]) -> dict:
    """Two reviewers' answers (before adjudication): boundaries and categories, apart from the
    agreement on the story score."""
    diffs = {"onset": [], "offset": []}
    matched = unmatched = 0
    for x, y in pairs:
        if not (x["speech_reviewed"] and y["speech_reviewed"]):
            continue
        left = _merge(y["speech"])
        for s, e in _merge(x["speech"]):
            best = max(left, key=lambda o: min(e, o[1]) - max(s, o[0]), default=None)
            if best is None or min(e, best[1]) <= max(s, best[0]):
                unmatched += 1
                continue
            left.remove(best)
            matched += 1
            diffs["onset"].append(abs(s - best[0]))
            diffs["offset"].append(abs(e - best[1]))
        unmatched += len(left)

    def spread(v):
        v = sorted(v)
        return {"n": len(v), "mean_abs_s": sum(v) / len(v) if v else None, "p95_abs_s": v[max(0, math.ceil(0.95 * len(v)) - 1)] if v else None,
                "max_abs_s": v[-1] if v else None}

    def cats(key):
        got = [(x[key], y[key]) for x, y in pairs if x[key] is not None and y[key] is not None]
        n = len(got)
        if not n:
            return {"n": 0, "agreement": None, "kappa": None}
        po = sum(a == b for a, b in got) / n
        pe = sum((sum(a == c for a, _ in got) / n) * (sum(b == c for _, b in got) / n) for c in {v for g in got for v in g})
        return {"n": n, "agreement": round(po, 4), "kappa": None if pe >= 1 else round((po - pe) / (1 - pe), 4)}
    return {"answers_compared": len(pairs), "speech_intervals": {"matched": matched, "unmatched": unmatched,
            "onset": spread(diffs["onset"]), "offset": spread(diffs["offset"])},
            **{k: cats(k) for k in ("prompt_status", "heard", "resumption", "completion", "quality")},
            "revisions": {"answers_same_count": sum(len(x["revisions"]) == len(y["revisions"]) for x, y in pairs), "answers": len(pairs)},
            "note": "the first two independent reviewers of each answer; answers within a story are not independent"}


SUMMARY_FIELDS = ["participant", "kind", "type", "threshold_s", "stories_assigned", "stories_attempted", "stories_complete",
                  "stories_scored", "stories_excluded", "questions_assigned", "questions_answered", "answers_reviewed",
                  "answers_with_audible_prompt", "prompt_exposure_uncertain", "overlap_known", "overlaps",
                  "resumption_known", "resumed_after_prompt", "correction_known", "corrections", "wait_n", "wait_mean_s",
                  "silence_n", "silence_mean_s", "elapsed_n", "elapsed_mean_s", "speaking_n", "speaking_mean_s",
                  "ratings_burden_n", "ratings_interruption_n", "ratings_skipped", "ratings_not_applicable", "ratings_missing"]


def summary(attempts, plan: dict, kinds: dict) -> list[dict]:
    """behavior_summary.csv: each participant at each wait, with every count's own denominator. All
    planned main stories stay in their assigned wait, whether or not an encouragement played."""
    by = {}
    for a in attempts:
        by.setdefault((a.session_id, a.trial_id), []).append(a)
    out = []
    for person, trials in sorted(plan.items()):
        groups = {}
        for t in trials:
            if t.get("protocol") == PROTOCOL and not t.get("practice"):
                groups.setdefault((t.get("type"), t.get("threshold_s") if t.get("type") == "dialogue" else None), []).append(t)
        for (typ, th), ts in sorted(groups.items(), key=lambda g: (g[0][0] or "", g[0][1] or 0)):
            tried = [by.get((t["session_id"], t["trial_id"]), []) for t in ts]
            # One attempt per story: the scored one, else the last; several scored are not chosen between.
            use = []
            for xs in tried:
                scored = [x for x in xs if x.scored]
                if len(scored) == 1 or (not scored and xs):
                    use.append(scored[0] if scored else xs[-1])
            rs = [r for a in use for r in a.behavior]
            heard = [r for r in rs if r["prompt_status"] in exposure.EXPOSED]
            ok = [r for r in heard if r["quality"] != "unusable" and r["completion"] != "missing_audio" and r["prompt_onset"] is not None]
            over = [r for r in ok if r["overlap"]]
            res = [r for r in ok if r["resumption"] not in (None, "uncertain")]
            cor = [r for r in rs if r["corrections"] is not None and r["quality"] != "unusable"]

            def mean(key, rows_):
                v = [r[key] for r in rows_ if r[key] is not None and r["quality"] != "unusable"]
                return len(v), (sum(v) / len(v) if v else None)
            vals = [(a.rating or {}).get("values") for a in use]
            def rated(key):
                return sum(isinstance(v, dict) and isinstance(v.get(key), int) for v in vals)
            wait, sil, ela, spk = (mean(k, x) for k, x in (("wait_s", heard), ("uninterrupted_silence_s", heard),
                                                         ("elapsed_s", rs), ("speaking_s", rs)))
            out.append({"participant": person, "kind": kinds.get(person, "unknown"), "type": typ, "threshold_s": th,
                        "stories_assigned": len(ts), "stories_attempted": sum(bool(x) for x in tried),
                        "stories_complete": sum(any(a.terminal == "COMPLETE" for a in x) for x in tried),
                        "stories_scored": sum(a.scored for a in use), "stories_excluded": len(ts) - sum(a.scored for a in use),
                        "questions_assigned": 3 * len(ts), "questions_answered": sum(r["status"] == "answered" for r in rs),
                        "answers_reviewed": sum(r["reviewed"] for r in rs), "answers_with_audible_prompt": len(heard),
                        "prompt_exposure_uncertain": sum(r["prompt_status"] in exposure.UNKNOWN for r in rs),
                        # A zero needs an observed opportunity: without one the count is blank.
                        "overlap_known": len(over), "overlaps": sum(r["overlap"] != "none" for r in over) if over else None,
                        "resumption_known": len(res),
                        "resumed_after_prompt": sum(r["resumption"] == "content" and r["resumption_phase"] in ("during", "after") for r in res) if res else None,
                        "correction_known": len(cor), "corrections": sum(r["corrections"] for r in cor) if cor else None,
                        "wait_n": wait[0], "wait_mean_s": wait[1], "silence_n": sil[0], "silence_mean_s": sil[1],
                        "elapsed_n": ela[0], "elapsed_mean_s": ela[1], "speaking_n": spk[0], "speaking_mean_s": spk[1],
                        "ratings_burden_n": rated("burden"), "ratings_interruption_n": rated("interruption"),
                        "ratings_skipped": sum(list(v.values()).count("skipped") for v in vals if isinstance(v, dict)),
                        "ratings_not_applicable": sum(list(v.values()).count("n/a") for v in vals if isinstance(v, dict)),
                        "ratings_missing": len(ts) - sum(isinstance(v, dict) for v in vals)})
    return out
