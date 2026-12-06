"""Exports scores and participant-level results from a research-data root (M5).

    python tools/export_results.py --data-root <dir> [--out <dir>]

Writes a new folder (default <data-root>/exports/<UTC time>/), never into the
repository, and never overwrites an earlier export:

    attempts.csv        every attempt: terminal reason, no-speech, adjudicated outcome,
                        scored interval, full / initial-segment / after-response units,
                        needs-review, deviations (adjudicator's and controller flags),
                        faults, the late completion mark, recording continuity, the two
                        ratings (1-5, skipped or n/a; blank if not recorded), problems
    units.csv           per attempt and unit: credited, counted, first evidence time
    reference_cuts.csv  per reference attempt and threshold: the offline cut (analyse_reference),
                        or no-cut with its reason, and the finally credited units first said
                        before it (not the draft's gain/loss accounting: an open decision)
    planned_trials.csv  every planned dialogue trial per participant: status (SCORED,
                        MISSING, NEEDS_REVIEW, UNSCORED: <outcomes>, TIMEOUT_NO_SPEECH,
                        SEVERAL_SCORED_ATTEMPTS, EXCLUDED_DEVIATION, EXCLUDED_REPLACEMENT),
                        attempts, replacement. Never a zero for a missing score.
    participants.csv    per participant: kind (study or not), trials and mean units per
                        threshold, and the paired differences 0.5-1.0 and 2.0-1.0
    summary.json        group differences with t-based 95% intervals (study sessions;
                        others apart), scorer agreement, the analysis settings and fixed
                        rules with their digest, the code digest, every problem found, and
                        the SHA-256 of every input file read (paths relative to the root)

Summary tables only: no audio is copied, and the data root is named only by its folder
name. Reads the data root; writes only the export.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import scoring  # noqa: E402


def _csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})


ATTEMPT_FIELDS = ["session_id", "trial_id", "attempt_id", "story_id", "type", "threshold_s", "terminal",
                  "terminal_detail", "no_speech",
                  "outcome", "scored", "needs_review", "interval_start", "interval_end", "interval_end_reason",
                  "full_units", "initial_units", "after_response_units", "deviations", "flags", "faults",
                  "completion_mark_at", "recording_continuous", "gaps", "rating_burden", "rating_interruption",
                  "rating_questions", "scorers", "problems"]


def export(data_root: Path, out: Path | None = None, rules: dict = scoring.RULES) -> Path:
    data_root = Path(data_root).resolve()
    if not data_root.is_dir():
        raise SystemExit(f"{data_root} is not a directory")
    if out is None:
        out = data_root / "exports" / dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(out).resolve()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit("exports hold research data: write them outside the repository")
    if out.exists():
        raise FileExistsError(f"{out} exists: an export is never overwritten")

    # Everything is read and computed before the folder is made (R45-F05).
    inputs: list = []
    scoring.check_rules(rules)
    attempts, plan, kinds, problems = scoring.load_attempts(data_root, inputs, rules)
    results = scoring.participant_results(attempts, plan, rules, kinds)
    agreement = scoring.scorer_agreement(data_root)

    rows, unit_rows, cut_rows = [], [], []
    for a in attempts:
        rows.append({"session_id": a.session_id, "trial_id": a.trial_id, "attempt_id": a.attempt_id,
                     "story_id": a.story_id, "type": a.type, "threshold_s": a.threshold_s, "terminal": a.terminal,
                     "terminal_detail": a.terminal_detail,
                     "no_speech": a.no_speech, "outcome": a.outcome or "UNADJUDICATED", "scored": a.scored,
                     "needs_review": a.needs_review,
                     "interval_start": a.interval[0] if a.interval else None,
                     "interval_end": a.interval[1] if a.interval else None,
                     "interval_end_reason": a.interval[2] if a.interval else None,
                     "full_units": a.full_units, "initial_units": a.initial_units,
                     "after_response_units": a.after_response_units, "deviations": ";".join(a.deviations),
                     "flags": ";".join(a.flags), "faults": ";".join(a.faults), "completion_mark_at": a.completion_mark_at,
                     "recording_continuous": a.recording_continuous, "gaps": a.gaps,
                     # "skipped" and "n/a" stay words; no rating stays blank (never a number).
                     "rating_burden": (a.rating or {}).get("values", {}).get("burden"),
                     "rating_interruption": (a.rating or {}).get("values", {}).get("interruption"),
                     "rating_questions": (f"{a.rating.get('questions_version')} ({a.rating.get('questions_status')})"
                                          if a.rating else None),
                     "scorers": ";".join(a.scorers), "problems": " | ".join(a.problems)})
        for u in a.unit_detail:
            unit_rows.append({"session_id": a.session_id, "trial_id": a.trial_id, "attempt_id": a.attempt_id,
                              "story_id": a.story_id, **u})
        for c in a.reference_cuts:
            cut_rows.append({"session_id": a.session_id, "trial_id": a.trial_id, "attempt_id": a.attempt_id,
                             "story_id": a.story_id, "outcome": a.outcome or "UNADJUDICATED", "scored": a.scored,
                             "full_units": a.full_units if a.scored else None, **c})
        problems += [f"{a.session_id}/{a.trial_id}/{a.attempt_id}: {p}" for p in a.problems]
    prow = []
    for person, p in results["participants"].items():
        r = {"participant": person, "kind": p["kind"]}
        for th in scoring.THRESHOLDS:
            r[f"n_{th}"] = p["n_per_condition"][th]
            r[f"mean_{th}"] = p["means"][th]
        r.update({f"diff_{k}": v for k, v in p["differences"].items()})
        prow.append(r)
    summary = {
        "kind": "tanuki-results-export",
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "data_root_name": data_root.name,
        "sessions": sorted({a.session_id for a in attempts} | {t["session_id"] for ts in plan.values() for t in ts}),
        "participants": {"study": sum(p["kind"] == "study" for p in results["participants"].values()),
                         "other": sum(p["kind"] != "study" for p in results["participants"].values())},
        "group_differences": results["group"],
        "group_differences_non_study": results["group_non_study"],
        "scorer_agreement": agreement,
        "rules": results["rules"], "fixed_rules": results["fixed_rules"], "rules_digest": results["rules_digest"],
        "reference_cuts_rules": scoring.analyse_reference.RULES_VERSION,
        "code": {"scoring.py": scoring.code_digest(),
                 "analyse_reference.py": hashlib.sha256(Path(scoring.analyse_reference.__file__).read_bytes()).hexdigest()[:16],
                 "export_results.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]},
        "inputs": [{"path": p, "sha256": h} for p, h in inputs],
        "problems": problems,
        "note": ("Engineering export. Settings marked proposal are not research decisions (goal.md section 14). "
                 "Missing is not zero. Group statistics use study sessions (plan_kind allocation) only."),
    }

    out.mkdir(parents=True)
    _csv(out / "attempts.csv", rows, ATTEMPT_FIELDS)
    _csv(out / "units.csv", unit_rows, ["session_id", "trial_id", "attempt_id", "story_id", "unit", "credited", "counted", "first"])
    _csv(out / "reference_cuts.csv", cut_rows, ["session_id", "trial_id", "attempt_id", "story_id", "outcome", "scored",
                                                 "threshold_s", "cut", "no_cut", "reason",
                                                 "credited_units_first_said_before_cut", "full_units"])
    _csv(out / "planned_trials.csv", results["trials"],
         ["participant", "session_id", "trial_id", "story_id", "threshold_s", "status", "full_units", "attempts",
          "replacement", "deviations"])
    _csv(out / "participants.csv", prow, ["participant", "kind"] + [f"{k}_{th}" for th in scoring.THRESHOLDS for k in ("n", "mean")]
         + [f"diff_{th}-{scoring.BASELINE}" for th in scoring.THRESHOLDS if th != scoring.BASELINE])
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    out = export(args.data_root, args.out)
    print(f"export written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
