"""Exports scores and participant-level results from a research-data root (M5).

    python tools/export_results.py --data-root <dir> [--out <dir>]

Writes a new folder (default <data-root>/exports/<UTC time>/), never into the
repository, and never overwrites an earlier export:

    attempts.csv        every attempt: terminal reason, no-speech, adjudicated outcome,
                        scored interval, full / initial-segment / after-response units,
                        needs-review, deviations (adjudicator's and controller flags),
                        faults, the late completion mark, recording continuity, the two
                        ratings (1-5, skipped or n/a; blank if not recorded), problems
                        live cutoff, prefix / retained / lost / between-cutoff-and-sound units,
                        repetitions, corrections and unscorable units (STORY_COMPLETION draft)
    answers.csv         question-based stories (question-v1), every attempt whatever its scoring
                        state: per question its status (answered, interrupted, not reached with
                        the reason), the live end and route (button, mark, time limit, stopped),
                        the time limit, no speech, the scored window (ended by a spoken 「以上です」
                        when earlier), the encouragement's audible start, the live cutoff, and,
                        when the story is scored, the units first said in it, before and after its
                        encouragement (provisional)
    units.csv           per attempt and unit: credited, counted, first evidence time (and, in a
                        question-based story, the answer it was first said in), wrong
                        versions, unscorable, boundary unsure
    annotations.csv     per attempt, unit and sheet: the draft's annotation columns
    reference_cuts.csv  per reference attempt and threshold: the offline cut (analyse_reference;
                        question-based stories: blank `cut`, the cut of each answer in
                        `cut_per_question`),
                        or no-cut with its reason, the finally credited units first said
                        before it, and the per-unit set accounting: prefix, retained, lost, net
    speech_behavior.csv one row per question of every question-based attempt (behavior.py): the
                        answer period, elapsed and speaking time, the encouragement's status and
                        first word, actual wait and uninterrupted silence, overlap, resumption,
                        corrections, unit timing, how it ended, and why a measure is missing
    behavior_events.csv one row per interval or event: the iPad's own (estimates, detections) and
                        every reviewer's, each with its source; originals are kept
    behavior_summary.csv  per participant and assigned wait: every count with its denominator
    planned_trials.csv  every planned dialogue trial per participant: status (SCORED,
                        MISSING, NEEDS_REVIEW, UNSCORED: <outcomes>, TIMEOUT_NO_SPEECH,
                        SEVERAL_SCORED_ATTEMPTS, EXCLUDED_DEVIATION, EXCLUDED_REPLACEMENT),
                        attempts, replacement. Never a zero for a missing score.
    participants.csv    per participant: kind (study or not), protocol, trials and mean units per
                        threshold, and the paired differences against 1.0 s: 1.5-1.0 and 2.0-1.0
                        for the question-based study; 0.5-1.0 and 2.0-1.0 for earlier sessions
    summary.json        group differences with t-based 95% intervals (question-based study
                        sessions; others apart; sessions made before, with their own
                        thresholds, apart again and never pooled; the single-trial sensitivity analysis beside the
                        primary both-trials rule), scorer agreement with its 2x2 table, the analysis settings and fixed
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

import behavior  # noqa: E402
import exposure  # noqa: E402
import scoring  # noqa: E402


def _csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})


ATTEMPT_FIELDS = ["session_id", "trial_id", "attempt_id", "story_id", "protocol", "type", "practice", "threshold_s", "terminal",
                  "terminal_detail", "no_speech",
                  "outcome", "scored", "needs_review", "interval_start", "interval_end", "interval_end_reason",
                  "full_units", "initial_units", "after_response_units", "live_cutoff", "prompt_status", "prompt_audible",
                  "prefix_units", "retained_after_cutoff", "lost_after_cutoff", "between_cutoff_and_sound",
                  "repetitions", "corrections", "unscorable_units", "deviations", "flags", "faults",
                  "completion_mark_at", "recording_continuous", "gaps", "rating_burden", "rating_interruption",
                  "rating_questions", "scorers", "problems"]
ANSWER_FIELDS = ["participant_id", "session_id", "trial_id", "attempt_id", "story_id", "practice", "type", "threshold_s", "outcome", "scored",
                 "question", "question_id", "status", "not_reached_reason", "route", "ended_at", "cap_s", "cap_reason",
                 "no_speech", "start", "end", "end_reason", "prompt_status", "prompt_method", "prompt_audible", "cutoff",
                 "units_first", "before_prompt", "after_prompt", "between_cutoff_and_sound"]
JOIN_FIELDS = ["participant_id", "session_id", "trial_id", "attempt_id", "story_id", "protocol", "practice", "type",
               "threshold_s", "voice", "stimuli_sha256"]


ANNOTATION_FIELDS = ["participant_id", "session_id", "story_id", "practice", "text_version", "rubric_version", "language",
                     "trial_position", "assigned_condition", "trial_status", "prompt_occurred", "prompt_status", "cutoff_s",
                     "audible_onset_s", "onset_method", "unit_id", "scorer_id", "role", "first_correct_complete_s",
                     "initial_credit", "final_credit", "correction_times", "boundary_uncertain", "unresolved", "unscorable",
                     "adjudicated_credit"]


def _annotations(data_root: Path, attempts, inputs) -> list[dict]:
    """One row per attempt, unit and sheet (STORY_COMPLETION_AND_EVALUATION_DRAFT.md annotation
    columns). initial_credit is the prefix credit at the live cutoff (blank without one).
    text_version: SHA-256 (12 hex) of the story text the session's clips were rendered from;
    rubric_version: of the whole texts.json at render time (units and examples live there).
    prompt_occurred: from the trial record's plays, whatever the scoring state (R55-F07)."""
    rows = []
    for a in attempts:
        sdir = data_root / a.session_id
        try:
            session = json.loads((sdir / "session.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            session = {}
        plan = [t["trial_id"] for t in session.get("plan", [])]
        adir = sdir / "trials" / a.trial_id / a.attempt_id / "scores"
        sheets = {}
        for f in sorted(adir.glob("*.json")) if adir.is_dir() else []:
            try:
                raw = f.read_bytes()
                inputs.append((f.relative_to(data_root).as_posix(), hashlib.sha256(raw).hexdigest()))
                sheets[f.stem] = scoring.check_sheet(json.loads(raw.decode("utf-8")), adjudicator=f.stem == "adjudicated")
            except (scoring.ScoringError, OSError, ValueError):
                continue
        try:
            trial = json.loads((adir.parent / "trial.json").read_text(encoding="utf-8"))
            trial = trial.get("trial", trial) if isinstance(trial, dict) else {}
        except (OSError, ValueError):
            trial = {}
        # The story's first audible encouragement, by the same decision as the scores (exposure.py).
        said = [q["prompt_audible"] for q in a.answers if q.get("prompt_audible") is not None]
        played = (min(said) if said else None) if a.answers else scoring._prompt_audible_start(trial)
        states = [q.get("prompt_status") for q in a.answers] if a.answers else [a.prompt_status]
        occurred = True if played is not None or any(s in exposure.EXPOSED for s in states) else \
            None if any(s in exposure.UNKNOWN for s in states) else False
        method = next((q.get("prompt_method") for q in a.answers if q.get("prompt_audible") == played), None) if a.answers else None
        stim = session.get("stimuli") or {}
        clip = (stim.get("clips") or {}).get((stim.get("stories") or {}).get(a.story_id, ""), {})
        text_v = hashlib.sha256(clip["text"].encode("utf-8")).hexdigest()[:12] if clip.get("text") else None
        adj = {u["unit"]: u for u in (sheets.get("adjudicated") or {}).get("units", [])}
        lo, hi = (a.interval[0], a.interval[1]) if a.interval else (float("-inf"), float("inf"))
        # A question-based story is scored in its three answer windows; its live cut is per answer.
        wins = [(w0, w1) for w0, w1, _ in a.windows] if a.windows else [(lo, hi)]
        cut_wins = ([(q["start"], q["cutoff"] if q["cutoff"] is not None else q["end"]) for q in a.answers]
                    if a.answers and a.live_cutoff is not None else None)
        for name, sh in sheets.items():
            for u in sh["units"]:
                detail = {"statements": scoring._statements_in(u, wins), "parts": u["parts"], "evidence": u["evidence"],
                          "wrong_times": u["wrong"], "unresolved": u.get("unresolved", False)}   # R56-F01
                first = next((t for t, ok in detail["statements"] if ok), None) if u["parts"] else \
                    next((t for t in u["evidence"] if scoring._in_windows(t, wins)), None)
                rows.append({
                    "participant_id": session.get("participant_id") or a.session_id, "session_id": a.session_id,
                    "story_id": a.story_id, "practice": a.practice, "text_version": text_v,
                    "rubric_version": (stim.get("texts_sha256") or "")[:12] or None,
                    "language": (session.get("setup") or {}).get("language"),
                    "trial_position": plan.index(a.trial_id) + 1 if a.trial_id in plan else None,
                    "assigned_condition": a.threshold_s if a.type == "dialogue" else a.type,
                    "trial_status": a.outcome or a.terminal, "prompt_occurred": occurred, "prompt_status": a.prompt_status,
                    "cutoff_s": a.live_cutoff, "audible_onset_s": played,
                    "onset_method": (method or "estimate (output latency reported by the browser)") if played is not None else None,
                    "unit_id": u["unit"], "scorer_id": sh["scorer_id"], "role": sh["role"],
                    "first_correct_complete_s": first,
                    "initial_credit": (scoring.windows_credited(detail, cut_wins) if cut_wins is not None
                                       else scoring.prefix_credited(detail, a.live_cutoff) if a.live_cutoff is not None
                                       else None),
                    "final_credit": u["credited"],
                    "correction_times": ";".join(f"{t:.3f}" for t in u["wrong"]),
                    "boundary_uncertain": u["boundary_uncertain"], "unresolved": u.get("unresolved", False),
                    "unscorable": u["unscorable"],
                    "adjudicated_credit": adj[u["unit"]]["credited"] if u["unit"] in adj else None})
    return rows


def _behavior(data_root: Path, attempts, inputs) -> tuple[dict, list[dict], dict]:
    """The join fields of every attempt, the event rows, and the behaviour reviewers' agreement
    (study sessions and others apart)."""
    joins, rows, pairs = {}, [], {"study": [], "other": []}
    for a in attempts:
        try:
            session = json.loads((data_root / a.session_id / "session.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            session = {}
        stim = session.get("stimuli") if isinstance(session.get("stimuli"), dict) else {}
        j = joins[id(a)] = {
            "participant_id": session.get("participant_id") or a.session_id, "session_id": a.session_id, "trial_id": a.trial_id,
            "attempt_id": a.attempt_id, "story_id": a.story_id, "protocol": a.protocol, "practice": a.practice, "type": a.type,
            "threshold_s": a.threshold_s, "voice": session.get("stimuli_set"),
            "stimuli_sha256": hashlib.sha256(json.dumps(stim, sort_keys=True).encode()).hexdigest()[:12] if stim else None}
        if a.protocol != scoring.PROTOCOL:
            continue
        adir = data_root / a.session_id / "trials" / a.trial_id / a.attempt_id
        try:
            rec = json.loads((adir / "trial.json").read_text(encoding="utf-8"))
            trial = {**rec.get("trial", rec), "protocol": a.protocol}
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        sheets, _ = behavior.load(adir, trial, None, rec.get("upload"))
        rows += [{**j, **e} for e in behavior.events(trial, sheets, {})]
        two = [s for n, s in sorted(sheets.items()) if n != "adjudicated"][:2]
        if len(two) == 2:
            other = {x["question"]: x for x in two[1]["answers"]}
            kind = "study" if session.get("plan_kind") in scoring.STUDY_PLAN_KINDS else "other"
            pairs[kind] += [(x, other[x["question"]]) for x in two[0]["answers"] if x["question"] in other]
    return joins, rows, {**behavior.agreement(pairs["study"]), "non_study": behavior.agreement(pairs["other"])}


def export(data_root: Path, out: Path | None = None, rules: dict = scoring.RULES, suffix: str | None = None) -> Path:
    data_root = Path(data_root).resolve()
    if not data_root.is_dir():
        raise SystemExit(f"{data_root} is not a directory")
    if out is None:
        out = data_root / "exports" / (dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + (suffix or ""))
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
    # Sensitivity analysis (STORY_COMPLETION_AND_EVALUATION_DRAFT.md): one available trial per condition.
    single = json.loads(json.dumps(rules))
    single["min_trials_per_condition"]["value"] = 1
    sensitivity = scoring.participant_results(attempts, plan, single, kinds)
    annotations = _annotations(data_root, attempts, inputs)
    agreement = scoring.scorer_agreement(data_root)
    joins, event_rows, behaviour_agreement = _behavior(data_root, attempts, inputs)
    summary_rows = behavior.summary(attempts, plan, kinds)

    rows, unit_rows, cut_rows, answer_rows = [], [], [], []
    for a in attempts:
        for q in a.answers:
            answer_rows.append({"participant_id": joins[id(a)]["participant_id"], "practice": a.practice, "session_id": a.session_id, "trial_id": a.trial_id, "attempt_id": a.attempt_id,
                                "story_id": a.story_id, "type": a.type, "threshold_s": a.threshold_s,
                                "outcome": a.outcome or "UNADJUDICATED", "question": q["index"], "scored": a.scored, **q})
        rows.append({"session_id": a.session_id, "trial_id": a.trial_id, "attempt_id": a.attempt_id,
                     "story_id": a.story_id, "protocol": a.protocol, "type": a.type, "practice": a.practice, "threshold_s": a.threshold_s,
                     "terminal": a.terminal,
                     "terminal_detail": a.terminal_detail,
                     "no_speech": a.no_speech, "outcome": a.outcome or "UNADJUDICATED", "scored": a.scored,
                     "needs_review": a.needs_review,
                     "interval_start": a.interval[0] if a.interval else None,
                     "interval_end": a.interval[1] if a.interval else None,
                     "interval_end_reason": a.interval[2] if a.interval else None,
                     "full_units": a.full_units, "initial_units": a.initial_units,
                     "after_response_units": a.after_response_units,
                     "live_cutoff": a.live_cutoff, "prompt_status": a.prompt_status, "prompt_audible": a.prompt_audible, "prefix_units": a.prefix_units,
                     "retained_after_cutoff": a.retained_after_cutoff, "lost_after_cutoff": a.lost_after_cutoff,
                     "between_cutoff_and_sound": a.between_cutoff_and_sound, "repetitions": a.repetitions,
                     "corrections": a.corrections, "unscorable_units": ";".join(map(str, a.unscorable_units)),
                     "deviations": ";".join(a.deviations),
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
    all_ths = sorted(set(scoring.THRESHOLDS) | set(scoring.LEGACY_THRESHOLDS))
    diff_names = [f"{th}-{scoring.BASELINE}" for th in all_ths if th != scoring.BASELINE]
    prow = []
    for person, p in results["participants"].items():
        r = {"participant": person, "kind": p["kind"], "protocol": p["protocol"]}
        for th in all_ths:
            r[f"n_{th}"] = p["n_per_condition"].get(th)
            r[f"mean_{th}"] = p["means"].get(th)
        r.update({f"diff_{k}": v for k, v in p["differences"].items()})
        prow.append(r)
    summary = {
        "kind": "tanuki-results-export",
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "data_root_name": data_root.name,
        "sessions": sorted({a.session_id for a in attempts} | {t["session_id"] for ts in plan.values() for t in ts}),
        "participants": {"study": sum(p["kind"] == "study" for p in results["participants"].values()),
                         "other": sum(p["kind"] != "study" for p in results["participants"].values())},
        "protocol": scoring.PROTOCOL,
        "group_differences": results["group"],
        "group_differences_non_study": results["group_non_study"],
        "group_differences_legacy": results["group_legacy"],
        "mixed_protocol_participants": results["mixed_protocol_participants"],
        "unknown_protocol_participants": results["unknown_protocol_participants"],
        "group_differences_sensitivity_single_trial": (
            None if rules["min_trials_per_condition"]["value"] == 1 else
            {"group": sensitivity["group"], "group_legacy": sensitivity["group_legacy"],
             "note": "sensitivity analysis: a condition mean from a single available trial; not the primary rule"}),
        "scorer_agreement": agreement,
        "behavior_agreement": behaviour_agreement,
        "rules": results["rules"], "fixed_rules": results["fixed_rules"], "rules_digest": results["rules_digest"],
        "reference_cuts_rules": scoring.analyse_reference.RULES_VERSION,
        "code": {"scoring.py": scoring.code_digest(),
                 **{f"{m.__name__}.py": hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()[:16] for m in (behavior, exposure)},
                 "analyse_reference.py": hashlib.sha256(Path(scoring.analyse_reference.__file__).read_bytes()).hexdigest()[:16],
                 "export_results.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]},
        "inputs": [{"path": p, "sha256": h} for p, h in inputs],
        "problems": problems,
        "note": ("Engineering export. Settings marked proposal are not research decisions (goal.md section 14). "
                 "Missing is not zero. group_differences: question-based study sessions (plan_kind allocation, "
                 "protocol question-v1) only; sessions made before are in group_differences_legacy with their own "
                 "thresholds and are never pooled. Per-question secondary measures are provisional."),
    }

    out.mkdir(parents=True)
    _csv(out / "attempts.csv", rows, ATTEMPT_FIELDS)
    _csv(out / "answers.csv", answer_rows, ANSWER_FIELDS)
    _csv(out / "units.csv", unit_rows, ["session_id", "trial_id", "attempt_id", "story_id", "unit", "credited", "counted",
                                         "first", "last_revision", "first_question", "wrong", "parts", "unscorable", "boundary_uncertain", "unresolved"])
    _csv(out / "annotations.csv", annotations, ANNOTATION_FIELDS)
    _csv(out / "reference_cuts.csv", cut_rows, ["session_id", "trial_id", "attempt_id", "story_id", "outcome", "scored",
                                                 "threshold_s", "cut", "cut_per_question", "no_cut", "reason", "cut_scores",
                                                 "credited_units_first_said_before_cut", "full_units",
                                                 "prefix_units", "retained", "lost", "net"])
    _csv(out / "speech_behavior.csv", [{**joins[id(a)], **r} for a in attempts for r in a.behavior],
         JOIN_FIELDS + ["question", "question_id"] + behavior.ROW_FIELDS)
    _csv(out / "behavior_events.csv", event_rows, JOIN_FIELDS + behavior.EVENT_FIELDS)
    _csv(out / "behavior_summary.csv", summary_rows, behavior.SUMMARY_FIELDS)
    _csv(out / "planned_trials.csv", results["trials"],
         ["participant", "session_id", "trial_id", "story_id", "threshold_s", "status", "full_units", "attempts",
          "replacement", "deviations"])
    _csv(out / "participants.csv", prow, ["participant", "kind", "protocol"] + [f"{k}_{th}" for th in all_ths for k in ("n", "mean")]
         + [f"diff_{n}" for n in diff_names])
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
