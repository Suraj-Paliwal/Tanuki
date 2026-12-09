"""The study allocation: which story, trial type and threshold each participant gets at
each of the nine positions (goal.md sections 3 and 8).

    config/allocation.json
    {"schema": "tanuki-allocation-1", "version": "...", "status": "candidate" | "frozen",
     "frozen_at": null | "2027-01-10", "rationale": "...", "practice": "P00",
     "reference_roles": "fixed" | "rotating",            # required when frozen (goal.md 8)
     "accepted_imbalance": {"by": "...", "at": "...", "note": "..."},   # required when frozen with warnings
     "participants": {"P01": [{"story_id": "S03", "type": "reference"},
                               {"story_id": "S01", "type": "dialogue", "threshold_s": 1.5}, ... nine]}}

goal.md section 14: the full nine-trial schedule and the meaning of "six condition orders"
belong to the research director; the controller must not invent a counterbalancing
scheme. This module therefore only checks a table against the section 8 rules, reports
the cross-tabulations section 8 asks for, and turns one participant's row into a session
plan. A study session (plan kind "allocation") can be made only from a frozen table; a
candidate table makes sessions of kind "allocation-candidate", which the analysis keeps
apart from study sessions.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config" / "allocation.json"
SCHEMA = "tanuki-allocation-1"
# 研究計画書 6-1 (revised 2026-12-08; DEVELOPMENT_PLAN.md 2026-12-09): 1.0 s is the baseline.
THRESHOLDS = (1.0, 1.5, 2.0)
POSITIONS = 9
MAIN_STORIES = tuple(f"S{i:02d}" for i in range(1, 10))
PLANNED_PARTICIPANTS = 12


class AllocationError(ValueError):
    pass


def load(path: Path = CONFIG) -> tuple[dict, str]:
    """(table, sha256 of the file). AllocationError when missing or unreadable."""
    try:
        raw = path.read_bytes()
        return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError) as e:
        raise AllocationError(f"{path.name} cannot be read: {e}")


def condition_order(trials: list[dict]) -> tuple:
    """The three thresholds in the order of their first dialogue trial. One reading of
    "order of the three conditions"; which reading counts is the researcher's (goal.md 14)."""
    out = []
    for t in trials:
        if t.get("type") == "dialogue" and t.get("threshold_s") not in out:
            out.append(t.get("threshold_s"))
    return tuple(out)


def check(table: dict) -> dict:
    """{"errors": [...], "warnings": [...], "orders": {...}, "crosstabs": {...}}.
    Errors break a section 8 rule; warnings are balance questions for the researcher."""
    errors, warnings = [], []
    if table.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA}")
    if table.get("status") not in ("candidate", "frozen"):
        errors.append("status must be candidate or frozen")
    if table.get("status") == "frozen" and not table.get("frozen_at"):
        errors.append("a frozen table records frozen_at")
    practice = table.get("practice", "P00")
    if not isinstance(practice, str) or not (len(practice) == 3 and practice[0] == "P" and practice[1:].isdigit()):
        errors.append("practice must be a practice story id such as P00")
    people = table.get("participants")
    if not isinstance(people, dict) or not people:
        return {"errors": errors + ["participants missing"], "warnings": warnings, "orders": {}, "crosstabs": {}}
    if len(people) != PLANNED_PARTICIPANTS:
        warnings.append(f"{len(people)} participants listed; {PLANNED_PARTICIPANTS} planned")
    orders = Counter()
    by_threshold, by_position, by_type = Counter(), Counter(), Counter()
    for pid, trials in people.items():
        where = f"{pid}:"
        if not isinstance(trials, list) or len(trials) != POSITIONS:
            errors.append(f"{where} needs exactly {POSITIONS} trials")
            continue
        if not all(isinstance(t, dict) for t in trials):
            errors.append(f"{where} every trial must be an object")          # R57-F08: never a crash
            continue
        stories = [t.get("story_id") for t in trials]
        if len(set(stories)) != POSITIONS:
            errors.append(f"{where} a main story is repeated")
        if not set(stories) <= set(MAIN_STORIES):
            errors.append(f"{where} unknown story id(s) {sorted(set(stories) - set(MAIN_STORIES))}")
        types = Counter(t.get("type") for t in trials)
        if types.get("reference", 0) != 3:
            errors.append(f"{where} needs 3 reference trials, has {types.get('reference', 0)}")
        ths = Counter(t.get("threshold_s") for t in trials if t.get("type") == "dialogue")
        for th in THRESHOLDS:
            if ths.get(th, 0) != 2:
                errors.append(f"{where} needs 2 dialogue trials at {th} s, has {ths.get(th, 0)}")
        if set(ths) - set(THRESHOLDS):
            errors.append(f"{where} unknown threshold(s) {sorted(set(ths) - set(THRESHOLDS))}")
        if any(t.get("type") not in ("reference", "dialogue") for t in trials):
            errors.append(f"{where} type must be reference or dialogue")
        orders[condition_order(trials)] += 1
        for pos, t in enumerate(trials, 1):
            cond = t.get("threshold_s") if t.get("type") == "dialogue" else "reference"
            by_threshold[(t.get("story_id"), cond)] += 1
            by_position[(t.get("story_id"), pos)] += 1
            by_type[(cond, pos)] += 1
    if len(orders) != 6 or any(n != 2 for n in orders.values()):
        warnings.append("condition orders (first appearance) are not two participants for each of six orders: "
                        + ", ".join(f"{'-'.join(map(str, o))} x{n}" for o, n in sorted(orders.items(), key=str)))
    per_story_cond = {}
    for (story, cond), n in by_threshold.items():
        per_story_cond.setdefault(story, {})[str(cond)] = n
    uneven = [s for s, c in per_story_cond.items() if len(set(c.values())) > 1 or len(c) < 4]
    if uneven:
        warnings.append(f"story x condition is uneven for {', '.join(sorted(uneven))}: residual imbalance needs "
                        "the researcher's explicit acceptance (goal.md 8)")
    # Whether reference stories have fixed roles or rotate (goal.md 8), as the table has it.
    ref_count = Counter(story for (story, cond), n in by_threshold.items() if cond == "reference" for _ in range(n))
    all_count = Counter(story for (story, _), n in by_threshold.items() for _ in range(n))
    fixed = all(ref_count.get(st, 0) in (0, all_count[st]) for st in all_count)
    observed = "fixed" if fixed else "rotating"
    if table.get("status") == "frozen":
        if table.get("reference_roles") != observed:
            errors.append(f"a frozen table states reference_roles (the table's own is {observed!r}; goal.md 8)")
        acc = table.get("accepted_imbalance")
        if warnings and not (isinstance(acc, dict) and acc.get("by") and acc.get("at")):
            errors.append("a frozen table with balance warnings records their explicit acceptance "
                          "(accepted_imbalance: by, at, note; goal.md 8)")
    return {"errors": errors, "warnings": warnings, "reference_roles": observed,
            "orders": {"-".join(map(str, o)): n for o, n in orders.items()},
            "crosstabs": {"story_by_condition": per_story_cond,
                          "story_by_position": _nest(by_position), "condition_by_position": _nest(by_type)}}


def _nest(c: Counter) -> dict:
    out = {}
    for (a, b), n in c.items():
        out.setdefault(str(a), {})[str(b)] = n
    return out


def session_plan(table: dict, participant_id: str) -> list[dict]:
    """One participant's session plan: the practice first (unscored, no encouragement),
    then the nine positions as trial ids p1..p9."""
    trials = (table.get("participants") or {}).get(participant_id)
    if trials is None:
        raise AllocationError(f"{participant_id} is not in the allocation")
    plan = [{"trial_id": "practice", "story_id": table.get("practice", "P00"), "type": "reference", "practice": True}]
    for pos, t in enumerate(trials, 1):
        rec = {"trial_id": f"p{pos}", "story_id": t["story_id"], "type": t["type"], "position": pos}
        if t["type"] == "dialogue":
            rec["threshold_s"] = float(t["threshold_s"])
        plan.append(rec)
    return plan


def plan_kind(table: dict) -> str:
    return "allocation" if table.get("status") == "frozen" else "allocation-candidate"
