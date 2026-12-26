"""Offline reference cuts (M5; goal.md sections 3 and 8).

A reference trial plays no encouragement: the participant's recall runs
uninterrupted. Its analysis applies each dialogue threshold offline to that same
recording, to find where an encouragement *would* have been committed:

    for each threshold (0.5, 1.0, 2.0 s): the first qualifying pause's deadline,
    or no-cut, with the reason.

This does not simulate what an actual prompt does to the participant (goal.md 3).

The rules are the live controller's, so the cut is where the iPad would have
committed (src/experiment/trial.js onInstructionEnded/onSpeech, src/experiment/
pause.js PauseTimer; decisions.md D4):

- the speech boundaries are the ones the iPad's detector reported live during the
  trial (trial.json detector_events), from the same versioned detector and profile;
- timing arms at the first speech onset received after recall zero, or at recall
  zero if speech was already in progress then; speech before recall zero never arms it;
- question-v1 records with a boundary guard (questions.js, decisions.md D16): a run that
  began before the answer's start + the guard arms timing only if it goes on past it;
- each speech offset sets a deadline: offset time (the profile's origin) plus the
  threshold, added once;
- an event counts from when the controller received it: the later of its confirmation
  and its receive time in the trial ledger (the `observed` entry), as trial.js does
  (R47-F02); a record without a ledger falls back to the confirmation;
- a deadline that was already past by more than the lateness budget when it became
  knowable is not eligible, as live (deadline_already_past);
- the deadline is cancelled if the next speech onset was received before it;
- only a deadline before the end of the recall counts (completion onset, cap, stop or
  fault: the scored interval's end, scoring.scored_interval).

Times are seconds on the attempt's audio clock, as in trial.json.

Known limit: the live controller commits on an audio-quantum tick (about 2.7 ms at
48 kHz) and holds a tick while an onset is already decided but not yet applied. So when
speech resumes within about one quantum of a deadline, live and offline can differ;
there the scheduler, not the rule, decides. The parity fixture leaves such ties out.
"""
from __future__ import annotations

import math

THRESHOLDS = (0.5, 1.0, 2.0)          # the free-recall sessions; question-v1 passes its own (scoring.THRESHOLDS)
ONSET, OFFSET = "speech_onset", "speech_offset"
RULES_VERSION = ("reference-cuts-3 (mirrors trial.js/pause.js as of M3-001 and questions.js boundary-guard-1; ledger receive times; "
                 "ties within about one audio quantum of a deadline are not resolved)")


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _receive_times(trial: dict) -> dict:
    """{(kind, frame_index, event_time): ledger receive time} for the speech events the
    controller observed."""
    out = {}
    for entry in trial.get("ledger") or []:
        ev = entry.get("event") if entry.get("kind") == "observed" else None
        if isinstance(ev, dict) and ev.get("type") == "speech" and _finite(entry.get("t")):
            out.setdefault((ev.get("kind"), ev.get("frame_index"), ev.get("event_time")), entry["t"])
    return out


def _received(ev: dict, seen: dict | None = None) -> float:
    """When the controller could act on the event: the later of its confirmation and its
    ledger receive time (trial.js: max(confirmed_time, e.t))."""
    base = ev["confirmed_time"] if _finite(ev.get("confirmed_time")) else ev["event_time"]
    t = (seen or {}).get((ev.get("kind"), ev.get("frame_index"), ev.get("event_time")))
    return max(base, t) if t is not None else base


def cut(trial: dict, threshold_s: float, end: float | None, zero: float | None = None) -> dict:
    """The offline cut for one threshold: {"threshold_s", "cut": time or None, "reason"}.
    zero: where timing starts; the recall start by default. In the question-based study each
    answer is cut from its own start (the question's audible end; scoring.question_reference_cuts),
    with the same rules: speech in progress at that start arms the timer."""
    explicit_zero = zero is not None
    zero = trial.get("recall_zero") if zero is None else zero
    if not _finite(zero):
        return {"threshold_s": threshold_s, "cut": None, "reason": "no recall start"}
    timer = trial.get("timer") or {}
    origin = timer.get("origin", "run_end")
    budget = timer.get("lateness_budget_s", 0.05)
    seen = _receive_times(trial)
    rec = lambda e: _received(e, seen)                                   # noqa: E731
    events = sorted((e for e in trial.get("detector_events") or [] if e.get("kind") in (ONSET, OFFSET)
                     and _finite(e.get("event_time"))), key=rec)
    if explicit_zero and end is not None:
        # An answer's cut looks only at its own answer: speech in a later answer never arms it, so
        # a silent answer reads "no speech", not "ended before the pause qualified" (R62-F03).
        events = [e for e in events if rec(e) < end]
    before = [e for e in events if rec(e) <= zero]
    after = [e for e in events if rec(e) > zero]
    armed = bool(before) and before[-1]["kind"] == ONSET          # speaking at recall zero
    # The guard the live controller ran with; 0 for records made before it (they had none).
    guard = timer.get("boundary_guard_s") if explicit_zero else None
    guard_end = zero + guard if _finite(guard) else None
    pending = armed and guard_end is not None                     # a run not yet known to be the participant's
    if pending:
        armed = False
    for i, ev in enumerate(after):
        if ev["kind"] == ONSET:
            if guard_end is not None and not armed and ev["event_time"] < guard_end:
                pending = True
            else:
                armed = True
            continue
        if not armed and not pending:
            continue
        start = ev.get("strong_event_time") if origin == "last_strong" and _finite(ev.get("strong_event_time")) else ev["event_time"]
        if pending:
            pending = False
            if start < guard_end:
                continue                                           # ended inside the guard: arms nothing
            armed = True
        deadline = start + threshold_s
        if max(deadline, rec(ev)) - deadline > budget:
            continue                                               # deadline already past: not eligible
        nxt = next((e for e in after[i + 1:] if e["kind"] == ONSET), None)
        if nxt is not None and rec(nxt) <= deadline:
            continue                                               # speech resumed in time
        if end is not None and deadline >= end:
            return {"threshold_s": threshold_s, "cut": None, "reason": "recall ended before the pause qualified"}
        return {"threshold_s": threshold_s, "cut": deadline, "reason": "pause"}
    if not armed and not pending:
        return {"threshold_s": threshold_s, "cut": None, "reason": "no speech after recall start"}
    return {"threshold_s": threshold_s, "cut": None, "reason": "no qualifying pause"}


def cuts(trial: dict, end: float | None, thresholds=THRESHOLDS) -> list[dict]:
    """All thresholds' cuts for one attempt; `end` is the scored interval's end."""
    return [cut(trial, th, end) for th in thresholds]


def units_before_cuts(unit_detail: list[dict], cut_list: list[dict], full_units: int | None) -> list[dict]:
    """For one scored reference attempt: the units finally credited whose first evidence
    inside the scored interval is before each threshold's cut
    (`credited_units_first_said_before_cut`). With no cut, nothing would have interrupted
    the recall: all counted units, marked no_cut.

    The prefix-set accounting of STORY_COMPLETION_AND_EVALUATION_DRAFT.md (retained, lost
    and net per unit set, with corrections) is added beside this count by
    scoring.load_attempts (FIXED_RULES["set_measures"]); both are exported."""
    out = []
    for c in cut_list:
        if full_units is None:
            out.append({**c, "credited_units_first_said_before_cut": None, "no_cut": c["cut"] is None})
        elif c["cut"] is None:
            out.append({**c, "credited_units_first_said_before_cut": full_units, "no_cut": True})
        else:
            n = sum(1 for u in unit_detail if u["counted"] and u["first"] is not None and u["first"] < c["cut"])
            out.append({**c, "credited_units_first_said_before_cut": n, "no_cut": False})
    return out
