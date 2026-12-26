"""Did an encouragement become audible, and when: one decision for the scoring, the ratings, the
replay and the exports (review.md 1, "Make playback status consistent"; decisions.md D16).

A play being scheduled does not show that anything was heard. From the attempt's record:

    none                  no pause reached a decision to speak
    cancelled             a pause was timed but speech resumed or the answer closed first
    committed             the decision was made, but no play is in the record
    stopped_before_voice  the sound was stopped before the clip's first word
    audible               the clip's words played to their end
    cut_short             stopped after its first word had begun
    uncertain             the record cannot tell (no play record, or a stop within the output
                          delay of the first word)

The first word is the clip's audible start estimate plus the silence at the front of the file
(speech_span_s), not the start of the file. A stop at clock time t is heard somewhere between
t and t + the output delay, so a stop that close to the first word is `uncertain`, never guessed.
All times are estimates unless a reviewer verified them (behavior.py); the method is named.
Audible is not the same as heard by the participant: that is a separate, reviewed field.
"""
from __future__ import annotations

import math

NONE, CANCELLED, COMMITTED = "none", "cancelled", "committed"
STOPPED, AUDIBLE, CUT, UNCERTAIN = "stopped_before_voice", "audible", "cut_short", "uncertain"
STATUSES = (NONE, CANCELLED, COMMITTED, STOPPED, AUDIBLE, CUT, UNCERTAIN)
EXPOSED = (AUDIBLE, CUT)                 # the voice sounded
UNKNOWN = (UNCERTAIN, COMMITTED)         # the record cannot say whether it did


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _span(play: dict) -> tuple[float, float] | None:
    s = (play.get("info") or {}).get("speech_span_s") if isinstance(play.get("info"), dict) else None
    return (float(s[0]), float(s[1])) if isinstance(s, (list, tuple)) and len(s) == 2 and all(map(_finite, s)) \
        and 0 <= s[0] < s[1] else None


def speech_times(play: dict) -> dict:
    """{"start", "end", "method"} of the words in one play; the file's own times without a span."""
    a, b = play.get("audible_start_estimate"), play.get("audible_end_estimate")
    a, b = (float(a) if _finite(a) else None), (float(b) if _finite(b) else None)
    span = _span(play)
    if a is None or span is None:
        return {"start": a, "end": b, "method": "file times (estimate: scheduled + reported output latency)"}
    end = a + span[1]
    return {"start": a + span[0], "end": end if b is None else min(end, b),
            "method": "file times + speech_span_s of the clip (estimate)"}


def free_recall(trial: dict) -> bool:
    """A session from before question-v1: its scores keep the rule they were made with (the file's start)."""
    return trial.get("protocol") is None


def of_play(play: dict, terminal_t=None, *, words: bool = True) -> dict:
    """The status of one encouragement play; words=False times it by its file, not its words."""
    w = speech_times(play if words else {**play, "info": None})
    out = {"status": UNCERTAIN, "onset": None, "end": None, "method": w["method"],
           "file_start": play.get("audible_start_estimate"), "stopped_at": None}
    if w["start"] is None:
        return out
    stop = play.get("stopped_at")
    if not _finite(stop):
        # The attempt's end stops all output; older records may not say so on the play.
        end = play.get("audible_end_estimate")
        stop = terminal_t if _finite(terminal_t) and (not _finite(end) or terminal_t < end) else None
    out["stopped_at"] = stop
    delay = play.get("output_delay_estimate_s")
    late = None if stop is None else stop + (delay if _finite(delay) and delay > 0 else 0.0)
    if stop is None or (w["end"] is not None and stop >= w["end"]):
        out.update(status=AUDIBLE, onset=w["start"], end=w["end"])
    elif late <= w["start"]:
        out["status"] = STOPPED
    elif stop > w["start"]:
        out.update(status=CUT, onset=w["start"], end=late if w["end"] is None else min(late, w["end"]))
    return out


def of_question(trial: dict, question: int | None = None, reviewed: dict | None = None) -> dict:
    """The status of the encouragement in one answer (or in the whole attempt, question=None).

    reviewed: a reviewer's {"prompt_status", "prompt_onset", "prompt_end"} for this answer
    (behavior.py, adjudicated); it replaces the estimate, which stays under "estimated"."""
    plays = trial.get("plays")
    term = trial.get("terminal") if isinstance(trial.get("terminal"), dict) else {}
    qs = [q for q in trial.get("questions") or [] if isinstance(q, dict) and question in (None, q.get("index"))]
    cands = [c for q in qs for c in q.get("candidates") or []] or \
        (trial.get("candidates") or [] if question is None else [])
    cands = [c for c in cands if isinstance(c, dict)]
    mine = [p for p in plays if isinstance(p, dict) and p.get("clip") == "encouragement"
            and question in (None, p.get("question"))] if isinstance(plays, list) else []
    if not isinstance(plays, list):
        out = {"status": UNCERTAIN, "onset": None, "end": None, "method": "no play record", "file_start": None, "stopped_at": None}
    elif mine:
        found = [of_play(p, term.get("t"), words=not free_recall(trial)) for p in mine]
        # Several plays (one per answer): the first whose words sounded, else the least certain.
        out = next((f for f in found if f["status"] in EXPOSED), None) \
            or next((f for f in found if f["status"] == UNCERTAIN), found[0])
    else:
        status = COMMITTED if any(_finite(c.get("committed_at")) for c in cands) else CANCELLED if cands else NONE
        out = {"status": status, "onset": None, "end": None, "method": "candidates in the record", "file_start": None, "stopped_at": None}
    r = reviewed or {}
    if r.get("prompt_status") in STATUSES:
        est = {k: out[k] for k in ("status", "onset", "end", "method")}
        out = {**out, "status": r["prompt_status"], "onset": None, "end": None, "method": "reviewed", "estimated": est}
        if out["status"] in EXPOSED:
            timed = _finite(r.get("prompt_onset"))
            out["onset"] = float(r["prompt_onset"]) if timed else est["onset"]
            out["end"] = float(r["prompt_end"]) if _finite(r.get("prompt_end")) else est["end"]
            out["method"] = "reviewed onset" if timed else f"reviewed status; onset from {est['method']}"
    return out


def onset(trial: dict, question: int | None = None, reviewed: dict | None = None) -> float | None:
    """When the encouragement's words became audible, or None when they did not or it is unknown."""
    e = of_question(trial, question, reviewed)
    return e["onset"] if e["status"] in EXPOSED else None


def played(trial: dict) -> bool | None:
    """Did any encouragement become audible in this attempt? None when the record cannot tell."""
    plays = trial.get("plays")
    if not isinstance(plays, list):
        return None
    term = trial.get("terminal") if isinstance(trial.get("terminal"), dict) else {}
    if free_recall(trial):
        # As these sessions were rated: a file that began before it was stopped and before the end.
        for p in plays:
            if isinstance(p, dict) and p.get("clip") == "encouragement":
                start, stop = p.get("audible_start_estimate"), p.get("stopped_at")
                if _finite(start) and _finite(stop) and stop <= start:
                    continue
                if not _finite(start) or not _finite(term.get("t")) or start <= term["t"]:
                    return True
        return False
    st = [of_question(trial, q.get("index"))["status"] for q in trial.get("questions") or [] if isinstance(q, dict)]
    if any(s in EXPOSED for s in st):
        return True
    return None if any(s in UNKNOWN for s in st) else False
