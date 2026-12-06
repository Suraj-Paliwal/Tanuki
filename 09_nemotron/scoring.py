"""Scoring and participant-level analysis (M5; goal.md sections 3, 6, 8).

People score; this module only checks, combines and calculates. Nothing here
listens to audio, transcribes or grades (goal.md: no Nemotron grading).

Score sheets live with the attempt they score, in the research-data root:

    <root>/<session-id>/trials/<trial-id>/<attempt-id>/scores/
      <scorer-id>.json        one independent scorer's sheet
      adjudicated.json        the final decisions, by an adjudicator

A sheet (schema SHEET_SCHEMA):

    {"schema": "tanuki-score-1", "scorer_id": "S1", "role": "scorer" | "adjudicator",
     "story_id": "S01", "units": [{"unit": 1, "credited": true, "evidence": [112.4]}, ...],
     "time_basis": "audio_clock",           # required: all times below are audio-clock seconds
     "completion_onset": 145.2 | null,      # spoken 「以上です」 onset, if heard
     "outcome": "COMPLETE" | "TIMEOUT" | "ABORTED" | "FAULT" | "UNSCORABLE",   # adjudicator only
     "deviations": ["post_completion_prompt", ...],                          # adjudicator only
     "note": "..."}

All times (`evidence`, `completion_onset`) are seconds on the attempt's audio clock
(AudioContext time, as in trial.json). A position heard in a recording file converts
with file_to_clock(). A credited unit needs at least one evidence time: where it was said.
Times outside the attempt's recording are refused for analysis (NEEDS_REVIEW): a file
position entered without conversion must not become a zero (R45-F01).

Analysis rules: those goal.md leaves to the research team (section 14) are settings in
RULES, each marked "proposal", validated, and recorded with a digest in every export.
FIXED_RULES describes what the code does and cannot be changed by a setting (R45-F10).
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from scipy import stats

import analyse_reference
import ratings as ratings_mod

SHEET_SCHEMA = "tanuki-score-1"
TIME_BASIS = "audio_clock"
UNITS = 7
OUTCOMES = ("COMPLETE", "TIMEOUT", "ABORTED", "FAULT", "UNSCORABLE")
SCORED_OUTCOMES = ("COMPLETE", "TIMEOUT")       # a recall that ran to its end (completion or cap)
THRESHOLDS = (0.5, 1.0, 2.0)
BASELINE = 1.0
STUDY_PLAN_KINDS = ("allocation",)              # session.json plan_kind of a study session

# Settings the research team owns (goal.md section 14). Engineering proposals.
RULES = {
    "deviations": {"value": "include", "allowed": ["include", "exclude"],
                   "status": "proposal: inclusion of deviations is to be predeclared (goal.md 8)"},
    "no_speech_timeout": {"value": "exclude", "allowed": ["exclude", "zero"],
                          "status": "proposal: a timeout with no speech is not a zero-score completion "
                                    "(goal.md 6); 'zero' would analyse it as 0 units"},
    "replacements": {"value": "analyse", "allowed": ["analyse", "exclude"],
                     "status": "proposal: a trial scored on a later attempt after an aborted or faulted one "
                               "(the story was heard again; goal.md 6) is analysed and flagged, or excluded"},
    "controller_deviations": {"value": "except_early_speech", "allowed": ["except_early_speech", "all"],
                              "status": "proposal: which controller flags count as deviations. Early speech "
                                        "(during the story or instruction, or in progress at recall zero) has its own "
                                        "policy in goal.md 6 and is kept out of the scored interval either way"},
    "min_trials_per_condition": {"value": 1, "allowed": [1, 2],
                                 "status": "proposal: a participant's condition mean needs this many scored dialogue trials"},
}
# What the code does; documented, not settable.
FIXED_RULES = {
    "scored_interval": "recall_zero to the earliest of: annotated completion onset, recall cap, stop/fault end "
                       "(goal.md 6, proposal there)",
    "initial_segment_end": "the encouragement's audible start estimate; all counted units when none played "
                           "(goal.md 6/14: the boundary is a research decision still open)",
    "after_response": "units first evidenced inside the scored interval at or after the encouragement's audible "
                      "start; not applicable when no encouragement became audible inside the interval",
    "controller_flags": "the iPad controller's flags (trial.json flags) are deviations as the "
                        "controller_deviations setting says; a recording that is not continuous, an incomplete "
                        "upload and a reload recovery always are",
    "analysed_attempt": "the trial's single attempt adjudicated COMPLETE or TIMEOUT and not NEEDS_REVIEW; "
                        "several such attempts are flagged and the trial left out",
    "sessions": "group statistics use study sessions (plan_kind allocation); others are reported apart",
}


class ScoringError(ValueError):
    pass


def check_rules(rules: dict) -> dict:
    """The rules, validated: every setting present and its value allowed."""
    for key, spec in RULES.items():
        if key not in rules or rules[key].get("value") not in spec["allowed"]:
            raise ScoringError(f"rule {key} must be one of {spec['allowed']}")
    return rules


def rules_digest(rules: dict = RULES) -> str:
    payload = {"settings": {k: v["value"] for k, v in rules.items()}, "fixed": FIXED_RULES}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def code_digest() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]


# --- sheets ------------------------------------------------------------------------------------

def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def check_sheet(sheet: dict, *, adjudicator: bool = False) -> dict:
    """A validated copy of a sheet, or ScoringError naming the first problem."""
    if not isinstance(sheet, dict) or sheet.get("schema") != SHEET_SCHEMA:
        raise ScoringError(f"not a {SHEET_SCHEMA} sheet")
    sid = sheet.get("scorer_id")
    if not isinstance(sid, str) or not sid:
        raise ScoringError("scorer_id missing")
    units = sheet.get("units")
    if not isinstance(units, list) or not all(isinstance(u, dict) and type(u.get("unit")) is int for u in units) \
            or sorted(u["unit"] for u in units) != list(range(1, UNITS + 1)):
        raise ScoringError(f"units must be 1..{UNITS}, each once, as whole numbers")
    out_units = []
    for u in sorted(units, key=lambda u: u["unit"]):
        credited = u.get("credited")
        if not isinstance(credited, bool):
            raise ScoringError(f"unit {u['unit']}: credited must be true or false")
        ev = u.get("evidence") or []
        if not isinstance(ev, list) or not all(_finite(t) for t in ev):
            raise ScoringError(f"unit {u['unit']}: evidence must be a list of times")
        if credited and not ev:
            raise ScoringError(f"unit {u['unit']}: a credited unit needs an evidence time")
        out_units.append({"unit": u["unit"], "credited": credited, "evidence": sorted(float(t) for t in ev)})
    if sheet.get("time_basis") != TIME_BASIS:
        # A file position typed as a time can land inside the recording and pass every range
        # check, so each sheet must say which clock its times are on (R46-F01).
        raise ScoringError(f'time_basis must be "{TIME_BASIS}" (convert file positions with file_to_clock)')
    co = sheet.get("completion_onset")
    if co is not None and not _finite(co):
        raise ScoringError("completion_onset must be a time or null")
    story = sheet.get("story_id")
    if story is not None and not isinstance(story, str):
        raise ScoringError("story_id must be text")
    out = {"schema": SHEET_SCHEMA, "scorer_id": sid, "role": sheet.get("role", "scorer"),
           "story_id": story, "units": out_units,
           "completion_onset": None if co is None else float(co), "note": sheet.get("note", "")}
    if adjudicator:
        if sheet.get("outcome") not in OUTCOMES:
            raise ScoringError(f"outcome must be one of {', '.join(OUTCOMES)}")
        dev = sheet.get("deviations", [])
        if not isinstance(dev, list) or not all(isinstance(d, str) for d in dev):
            raise ScoringError("deviations must be a list of names")
        out.update(outcome=sheet["outcome"], deviations=list(dev))
    return out


def file_to_clock(seconds_in_file: float, file_entry: dict, sample_rate: int) -> float:
    """A position in one of the attempt's recording files (trial.json upload.files[i])
    as audio-clock seconds: the file starts at its capture frame."""
    return (file_entry["start_frame"] + seconds_in_file * sample_rate) / sample_rate


def recorded_spans(upload: dict | None) -> list[tuple[float, float]]:
    """The audio-clock spans the attempt's recording files cover."""
    if not upload:
        return []
    sr = upload.get("sample_rate") or 48000
    return [(f["start_frame"] / sr, (f["start_frame"] + f["samples"]) / sr)
            for f in upload.get("files") or [] if _finite(f.get("start_frame")) and _finite(f.get("samples"))]


# --- one attempt -------------------------------------------------------------------------------

@dataclass
class AttemptScore:
    session_id: str
    trial_id: str
    attempt_id: str
    story_id: str | None
    type: str | None
    threshold_s: float | None
    terminal: str | None
    no_speech: bool = False
    outcome: str | None = None             # adjudicated; None until adjudicated
    interval: tuple | None = None          # (start, end, end_reason) on the audio clock
    full_units: int | None = None          # units in the scored interval
    initial_units: int | None = None
    after_response_units: int | None = None
    needs_review: bool = False             # an entry or record problem: not analysed until fixed
    deviations: list = field(default_factory=list)     # adjudicator's and controller's, merged
    flags: list = field(default_factory=list)          # controller flag names, as recorded
    faults: list = field(default_factory=list)
    completion_mark_at: float | None = None
    recording_continuous: bool | None = None
    gaps: int = 0
    scorers: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    unit_detail: list = field(default_factory=list)
    reference_cuts: list = field(default_factory=list)   # reference trials: analyse_reference, per threshold
    rating: dict | None = None             # the two five-point ratings (ratings.py), as recorded
    terminal_detail: str | None = None     # stop reason or fault kind (R53-F06)

    @property
    def scored(self) -> bool:
        return self.outcome in SCORED_OUTCOMES and self.full_units is not None and not self.needs_review

    def review(self, problem: str) -> None:
        self.needs_review = True
        self.problems.append(problem)


def scored_interval(trial: dict, completion_onset: float | None) -> tuple | None:
    """(start, end, reason) under FIXED_RULES["scored_interval"], or None when it cannot be set."""
    start = trial.get("recall_zero")
    if not _finite(start):
        return None
    ends = []
    if completion_onset is not None:
        ends.append((completion_onset, "completion"))
    if _finite(trial.get("cap_at")):
        ends.append((trial["cap_at"], "cap"))
    term = trial.get("terminal") or {}
    if term.get("reason") in ("ABORTED", "FAULT", "TIMEOUT") and _finite(term.get("t")):
        ends.append((term["t"], term["reason"].lower()))
    if not ends:
        return None
    end, reason = min(ends, key=lambda e: e[0])
    return (float(start), float(end), reason)


def recall_end(trial: dict) -> float | None:
    """When the recall ended live, without adjudication: the cap, a stop or fault, or the
    researcher's completion mark (which ended the trial), whichever came first (R47-F01)."""
    end = (scored_interval(trial, None) or (None, None))[1]
    term = trial.get("terminal") or {}
    if term.get("reason") == "COMPLETION_CANDIDATE" and _finite(term.get("t")):
        end = term["t"] if end is None else min(end, term["t"])
    return end


def score_attempt(session_id: str, trial: dict, sheets: dict[str, dict], upload: dict | None = None,
                  rules: dict = RULES) -> AttemptScore:
    """Scores for one attempt from its trial record, its upload check and its sheets
    ({name: sheet}; the adjudicator's under "adjudicated"). The upload record is needed to
    check the times entered; without it the attempt needs review."""
    term = trial.get("terminal") or {}
    if trial.get("recovered_after_reload") and not term:
        # A reload ends the attempt as a fault (goal.md 9); the recovered record has no terminal (R46-F04).
        term = {"reason": "FAULT", "kind": "recovered_after_reload"}
    a = AttemptScore(session_id=session_id, trial_id=trial.get("trial_id"), attempt_id=trial.get("attempt_id"),
                     story_id=trial.get("story_id"), type=trial.get("type"), threshold_s=trial.get("threshold_s"),
                     terminal=term.get("reason"), no_speech=bool(term.get("no_speech")))
    a.flags = [f.get("name", "?") for f in trial.get("flags") or [] if isinstance(f, dict)]
    a.faults = [f.get("kind", "?") for f in trial.get("faults") or [] if isinstance(f, dict)]
    a.completion_mark_at = trial.get("completion_mark_at") if _finite(trial.get("completion_mark_at")) else None
    if upload is not None:
        a.recording_continuous = bool(upload.get("recording_continuous"))
        a.gaps = len(upload.get("gaps") or [])
    EARLY = {"early_speech", "speech_in_progress_at_recall_zero"}
    counted_flags = set(a.flags) if rules["controller_deviations"]["value"] == "all" else set(a.flags) - EARLY
    controller_devs = sorted(counted_flags)
    if a.recording_continuous is False:
        controller_devs.append("recording_not_continuous")
    if upload is not None and upload.get("upload_complete") is False:
        controller_devs.append("upload_incomplete")
    if trial.get("recovered_after_reload"):
        controller_devs.append("recovered_after_reload")
    a.scorers = sorted(k for k in sheets if k != "adjudicated")
    adj = sheets.get("adjudicated")
    if adj is None:
        a.problems.append("not adjudicated")
        a.deviations = controller_devs
        return a
    a.outcome = adj["outcome"]
    a.deviations = sorted(set(adj["deviations"]) | set(controller_devs))
    if a.recording_continuous is False:
        a.problems.append("recording not continuous" + (f" ({a.gaps} gap(s))" if a.gaps else "")
                          + ": scored only from the audio that exists")
    if "upload_incomplete" in a.deviations:
        a.problems.append("upload incomplete: some audio may never have reached the server")
    if adj.get("story_id") not in (None, a.story_id):
        a.review(f"sheet is for story {adj['story_id']}, trial played {a.story_id}")
        return a
    if a.outcome not in SCORED_OUTCOMES:
        return a
    # The adjudicated outcome must fit what the controller recorded (R45-F04).
    if a.outcome == "TIMEOUT" and a.terminal != "TIMEOUT":
        a.review(f"adjudicated TIMEOUT, but the trial ended {a.terminal}")
        return a
    if a.outcome == "COMPLETE" and adj["completion_onset"] is None:
        a.review("COMPLETE without an annotated completion onset: the scored interval has no end")
        return a
    a.interval = scored_interval(trial, adj["completion_onset"] if a.outcome == "COMPLETE" else None)
    if a.interval is None:
        a.review("the scored interval cannot be set (no recall start)")
        return a
    start, end, reason = a.interval
    if a.outcome == "COMPLETE" and reason != "completion":
        a.review(f"COMPLETE, but the recall ended at the {reason} ({end:.3f}) before the annotated onset")
        return a
    # Every time entered must lie in the attempt's recording (R45-F01).
    if upload is None:
        a.review("no upload record: the times entered cannot be checked against the recording")      # R46-F05
        return a
    spans = recorded_spans(upload)
    times = [t for u in adj["units"] for t in u["evidence"]] + ([adj["completion_onset"]] if adj["completion_onset"] is not None else [])
    outside = [t for t in times if not any(s - 1e-6 <= t <= e + 1e-6 for s, e in spans)]
    if outside:
        a.review(f"{len(outside)} time(s) outside the recording (e.g. {outside[0]:.3f}): "
                 "file positions need file_to_clock")
        return a
    mark = a.completion_mark_at
    if a.outcome == "COMPLETE" and mark is not None and adj["completion_onset"] > mark + 1.0:
        a.review(f"completion onset {adj['completion_onset']:.3f} is after the researcher's completion mark "
                 f"({mark:.3f}): check the time")
        return a
    if end <= start:
        a.review(f"the scored interval is empty or inverted ({start:.3f} to {end:.3f})")
        return a
    if a.no_speech:
        if any(u["credited"] for u in adj["units"]):
            # The detector heard no speech, the adjudicator credited some: one of them is wrong (R46-F03).
            a.review("timeout with no speech detected, but units are credited: check the recording and the sheet")
            return a
        a.problems.append("timeout with no speech: analysed under the no_speech_timeout rule")
    prompt_start = _prompt_audible_start(trial)
    prompt_inside = prompt_start is not None and start <= prompt_start <= end
    full = initial = after = 0
    for u in adj["units"]:
        inside = [t for t in u["evidence"] if start <= t <= end]
        first = inside[0] if inside else None
        counted = u["credited"] and first is not None
        if u["credited"] and first is None:
            a.problems.append(f"unit {u['unit']}: credited, but no evidence inside the scored interval; not counted")
        if counted:
            full += 1
            if not prompt_inside or first < prompt_start:
                initial += 1
            else:
                after += 1
        a.unit_detail.append({"unit": u["unit"], "credited": u["credited"], "counted": counted, "first": first})
    a.full_units, a.initial_units = full, initial
    a.after_response_units = after if prompt_inside else None       # R45-F06
    return a


def _prompt_audible_start(trial: dict) -> float | None:
    """The encouragement's audible start estimate, if one played (trial.json plays)."""
    for p in trial.get("plays") or []:
        if p.get("clip") == "encouragement" and _finite(p.get("audible_start_estimate")):
            return float(p["audible_start_estimate"])
    return None


# --- agreement ---------------------------------------------------------------------------------

def agreement(pairs: list[tuple[bool, bool]]) -> dict:
    """Two scorers' unit decisions: proportion agreeing and Cohen's kappa."""
    n = len(pairs)
    if not n:
        return {"units": 0, "agreement": None, "kappa": None}
    po = sum(a == b for a, b in pairs) / n
    pa = sum(a for a, _ in pairs) / n
    pb = sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    kappa = None if pe == 1 else (po - pe) / (1 - pe)
    return {"units": n, "agreement": round(po, 4), "kappa": None if kappa is None else round(kappa, 4)}


# --- participant level -------------------------------------------------------------------------

def mean_ci(values: list[float], level: float = 0.95) -> dict:
    """Mean with an approximate t-based confidence interval (goal.md section 3)."""
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "ci_low": None, "ci_high": None}
    m = sum(values) / n
    if n < 2:
        return {"n": n, "mean": m, "sd": None, "ci_low": None, "ci_high": None}
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))
    half = stats.t.ppf(0.5 + level / 2, n - 1) * sd / math.sqrt(n)
    return {"n": n, "mean": m, "sd": sd, "ci_low": m - half, "ci_high": m + half}


def _trial_status(tried: list[AttemptScore], rules: dict) -> tuple[str, AttemptScore | None, bool]:
    """(status, the analysed attempt or None, replacement?) for one planned trial."""
    if not tried:
        return "MISSING", None, False
    scored = [a for a in tried if a.scored]
    if len(scored) > 1:
        return "SEVERAL_SCORED_ATTEMPTS", None, False
    if not scored:
        if any(a.needs_review for a in tried):
            return "NEEDS_REVIEW", None, False
        return "UNSCORED: " + ",".join(sorted({a.outcome or "UNADJUDICATED" for a in tried})), None, False
    a = scored[0]
    replacement = len(tried) > 1          # another attempt of this story exists, whatever its record says
    if replacement and rules["replacements"]["value"] == "exclude":
        return "EXCLUDED_REPLACEMENT", a, True
    if a.no_speech and a.outcome == "TIMEOUT" and rules["no_speech_timeout"]["value"] == "exclude":
        return "TIMEOUT_NO_SPEECH", a, replacement
    if a.deviations and rules["deviations"]["value"] == "exclude":
        return "EXCLUDED_DEVIATION", a, replacement
    return "SCORED", a, replacement


def participant_results(attempts: list[AttemptScore], plan: dict[str, list[dict]], rules: dict = RULES,
                        kinds: dict[str, str] | None = None) -> dict:
    """Per participant, from the analysed attempt of each planned dialogue trial: the
    mean full-recall units per threshold, and the paired differences against 1.0 s.

    plan: {participant: [planned trial, ...]} (session.json plan entries with session_id).
    kinds: {participant: plan kind}; group statistics use study participants only, and
    development ones are summarised apart. Missing, unscored, aborted and faulted trials
    are counted as such, never as zero."""
    rules = check_rules(rules)
    kinds = kinds or {}
    by_trial: dict[tuple, list[AttemptScore]] = {}
    for a in attempts:
        by_trial.setdefault((a.session_id, a.trial_id), []).append(a)
    min_n = rules["min_trials_per_condition"]["value"]
    people, trial_rows = {}, []
    for person, trials in plan.items():
        cond = {t: [] for t in THRESHOLDS}
        for t in trials:
            if t.get("type") != "dialogue":
                continue
            tried = by_trial.get((t["session_id"], t["trial_id"]), [])
            status, a, replacement = _trial_status(tried, rules)
            value = a.full_units if status == "SCORED" else None
            th = t.get("threshold_s")
            if value is not None and th in cond:
                cond[th].append(value)
            trial_rows.append({"participant": person, "session_id": t["session_id"], "trial_id": t["trial_id"],
                               "story_id": t.get("story_id"), "threshold_s": th, "status": status, "full_units": value,
                               "attempts": len(tried), "replacement": replacement,
                               "deviations": ";".join(a.deviations) if a is not None else ""})
        means = {th: (sum(v) / len(v) if len(v) >= min_n else None) for th, v in cond.items()}
        diffs = {f"{th}-{BASELINE}": (None if means[th] is None or means[BASELINE] is None else means[th] - means[BASELINE])
                 for th in THRESHOLDS if th != BASELINE}
        people[person] = {"kind": kinds.get(person, "unknown"), "n_per_condition": {th: len(v) for th, v in cond.items()},
                          "means": means, "differences": diffs}

    def group(members):
        out = {}
        for name in (f"{th}-{BASELINE}" for th in THRESHOLDS if th != BASELINE):
            vals = [p["differences"][name] for p in members if p["differences"][name] is not None]
            out[name] = {**mean_ci(vals), "participants": len(members), "participants_missing": len(members) - len(vals)}
        return out

    study = [p for p in people.values() if p["kind"] == "study"]
    other = [p for p in people.values() if p["kind"] != "study"]
    return {"participants": people, "trials": trial_rows, "group": group(study), "group_non_study": group(other),
            "rules": {k: v["value"] for k, v in rules.items()}, "fixed_rules": FIXED_RULES,
            "rules_digest": rules_digest(rules)}


# --- reading the data root ---------------------------------------------------------------------

def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_attempts(root: Path, inputs: list | None = None, rules: dict = RULES):
    """Every attempt under a research-data root, scored from its sheets.

    Returns (attempts, plan per participant, participant plan kinds, problems). A file
    that cannot be read is reported and skipped; it never stops the rest (R45-F05).
    `inputs`, if given, receives (relative path, sha256) for every file read."""
    root = Path(root)
    attempts, plan, kinds, problems = [], {}, {}, []

    def read(path: Path):
        data = path.read_bytes()
        if inputs is not None:
            inputs.append((path.relative_to(root).as_posix(), hashlib.sha256(data).hexdigest()))
        return json.loads(data.decode("utf-8"))

    for sdir in sorted(p for p in root.iterdir() if (p / "session.json").is_file()):
        try:
            session = read(sdir / "session.json")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            problems.append(f"{sdir.name}/session.json: cannot be read ({e.__class__.__name__})")
            continue
        sid = session.get("session_id", sdir.name)
        person = session.get("participant_id") or sid
        kind = "study" if session.get("plan_kind") in STUDY_PLAN_KINDS else (session.get("plan_kind") or "unknown")
        if kinds.get(person, kind) != kind:
            problems.append(f"{person}: sessions of different kinds")
        kinds[person] = kind if kinds.get(person, kind) == kind else "mixed"
        plan.setdefault(person, []).extend({**t, "session_id": sid} for t in session.get("plan", []))
        for tfile in sorted(sdir.glob("trials/*/*/trial.json")):
            where = f"{sid}/{tfile.parent.parent.name}/{tfile.parent.name}"
            try:
                rec = read(tfile)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
                problems.append(f"{where}/trial.json: cannot be read ({e.__class__.__name__})")
                continue
            if not isinstance(rec, dict) or not isinstance(rec.get("trial", rec), dict):
                problems.append(f"{where}/trial.json: no trial record (e.g. an iPad finalize without one)")   # R48-F05
                continue
            trial = dict(rec.get("trial", rec))
            trial.setdefault("trial_id", tfile.parent.parent.name)       # a recovered record carries none (R46-F04)
            trial.setdefault("attempt_id", tfile.parent.name)
            sheets = {}
            sdir_scores = tfile.parent / "scores"
            for sfile in sorted(sdir_scores.glob("*.json")) if sdir_scores.is_dir() else []:
                try:
                    sheets[sfile.stem] = check_sheet(read(sfile), adjudicator=(sfile.stem == "adjudicated"))
                except (ScoringError, OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
                    problems.append(f"{where}/scores/{sfile.name}: {e if isinstance(e, ScoringError) else 'cannot be read (' + e.__class__.__name__ + ', save it as UTF-8 JSON)'}")
            a = score_attempt(sid, trial, sheets, rec.get("upload"), rules)
            if a.type == "reference":
                # Offline cuts at every threshold (M5-002): up to the scored interval's end when scored;
                # otherwise up to the cap, stop or fault, or the researcher's completion mark, which
                # ended the trial live, so a cut is never placed after the recall ended (R47-F01).
                end = a.interval[1] if a.interval else recall_end(trial)
                a.reference_cuts = analyse_reference.units_before_cuts(
                    a.unit_detail, analyse_reference.cuts(trial, end), a.full_units if a.scored else None)
            a.rating = ratings_mod.read(tfile.parent)
            if a.rating is None and (tfile.parent / "rating.json").is_file():
                problems.append(f"{where}/rating.json: cannot be read; exported as not recorded")
            term = trial.get("terminal") if isinstance(trial.get("terminal"), dict) else {}
            a.terminal_detail = term.get("stop_reason") or term.get("kind")
            attempts.append(a)
    return attempts, plan, kinds, problems


def scorer_agreement(root: Path) -> dict:
    """Unit agreement between the first two independent scorers of every double-scored attempt."""
    pairs, attempts = [], 0
    for sfile in sorted(Path(root).glob("*/trials/*/*/scores")):
        sheets = []
        for f in sorted(sfile.glob("*.json")):
            if f.stem == "adjudicated":
                continue
            try:
                sheets.append(check_sheet(_read_json(f)))
            except (ScoringError, OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
        if len(sheets) >= 2:
            attempts += 1
            pairs += [(u["credited"], v["credited"]) for u, v in zip(sheets[0]["units"], sheets[1]["units"])]
    return {"double_scored_attempts": attempts, **agreement(pairs)}
