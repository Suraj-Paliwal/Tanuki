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
     #   optional per unit: "wrong": [98.0]  times an incorrect or contradicting version of
     #   this unit was completed (an explicit wrong correction); "unscorable": true  the
     #   recording does not allow a judgment (credited must then be false; the attempt is
     #   incomplete, never a 0); "boundary_uncertain": true; "unresolved": true  correct and
     #   wrong versions were both given with no explicit correction between them (rule 4:
     #   earns 0; credited must then be false)
     "time_basis": "audio_clock",           # required: all times below are audio-clock seconds
     "completion_onset": 145.2 | null,      # spoken 「以上です」 onset, if heard (free-recall sessions)
     "answer_completion_onsets": {"1": 31.2, "2": null, "3": 80.4},   # question-v1: per answer, the
                                            # spoken 「以上です」 onset if heard (else null or absent)
     "outcome": "COMPLETE" | "TIMEOUT" | "ABORTED" | "FAULT" | "UNSCORABLE",   # adjudicator only
     "deviations": ["post_completion_prompt", ...],                          # adjudicator only
     "parts_reviewed": true,   # optional: every compound unit's parts below were checked
     "note": "..."}

A unit made of several required details (e.g. a place and a day) can carry "parts":
[[18.0], [43.0, 85.0]] - for each required detail, the times it was stated. A cut then credits
the unit only if every part is stated somewhere in the retained answers (review.md 3). Without
parts a cut tests the completion time alone, so cut scores of a sheet that does not say
parts_reviewed are exported as "provisional".

All times (`evidence`, `completion_onset`) are seconds on the attempt's audio clock
(AudioContext time, as in trial.json). A position heard in a recording file converts
with file_to_clock(). A credited unit needs at least one evidence time: where it was said.
Times outside the attempt's recording are refused for analysis (NEEDS_REVIEW): a file
position entered without conversion must not become a zero (R45-F01).

Question-based study (protocol "question-v1", DEVELOPMENT_PLAN.md 2026-12-09): one sheet per
story, as before; its unit times may lie in any of the three answers, so a unit said in two
answers counts once for the story. The scored windows are the three answers
(answer_windows), not one recall interval. Sessions made before have no protocol field: they
are analysed with the thresholds they ran (0.5/1.0/2.0 s) and reported apart, never pooled
with question-v1 sessions.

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
import behavior
import exposure
import ratings as ratings_mod

SHEET_SCHEMA = "tanuki-score-1"
TIME_BASIS = "audio_clock"
UNITS = 7
OUTCOMES = ("COMPLETE", "TIMEOUT", "ABORTED", "FAULT", "UNSCORABLE")
SCORED_OUTCOMES = ("COMPLETE", "TIMEOUT")       # a recall that ran to its end (completion or cap)
PROTOCOL = "question-v1"                        # sessions without this field ran the free-recall design
ANSWER_CAP_ROUTE = "answer_cap"                 # questions.js ANSWER_CAP
THRESHOLDS = (1.0, 1.5, 2.0)                    # 研究計画書 6-1 (2026-12-08): the current study
LEGACY_THRESHOLDS = (0.5, 1.0, 2.0)             # sessions made before the question-based study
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
    "min_trials_per_condition": {"value": 2, "allowed": [1, 2],
                                 "status": "proposal (STORY_COMPLETION_AND_EVALUATION_DRAFT.md): a condition mean only when "
                                           "both planned trials are scorable; the export adds the single-trial "
                                           "sensitivity analysis, labelled as such"},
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
    "unit_statements": "a unit's evidence times are when a correct version was completed, its wrong times when an "
                       "incorrect or contradicting version was; the adjudicator's credited is the final credit",
    "prefix_credit": "a unit is credited in the prefix up to time c when its last statement (correct or wrong) "
                     "completed inside the scored interval at or before c is correct (the final clearly intended "
                     "version; STORY_COMPLETION_AND_EVALUATION_DRAFT.md rule 4), except that a unit marked "
                     "unresolved earns 0 in any prefix holding both a correct and a wrong version (R55-F02)",
    "statement_consistency": "in the adjudicated sheet, a unit whose last statement inside the interval is wrong "
                             "cannot be credited, and one with a wrong version whose last statement is correct must be "
                             "credited or marked unresolved; otherwise the attempt needs review (R55-F03)",
    "initial_units": "initial_units counts units first evidenced before the encouragement's audible start (goal.md "
                     "6 initial segment); prefix_units is the draft's initial-prefix score at the live cutoff; "
                     "the two differ by the units completed between cutoff and sound (R55-F11)",
    "live_cutoff": "the committed prompt candidate's deadline (first-segment cutoff); not the audible onset",
    "set_measures": "per unit sets, not differences of totals: retained = final minus prefix, lost = prefix minus "
                    "final, net = |final| - |prefix|; reference trials at each threshold's offline cut, live trials "
                    "at the live cutoff; not applicable (blank, not 0) without a cutoff",
    "unscorable_units": "an adjudicated unit marked unscorable makes the attempt incomplete: not analysed, never 0",
    "answer_windows": "question-v1: each answer is scored from its question's audible end to the earliest of the "
                      "annotated spoken 「以上です」 onset for that answer, its live end (End answer, the researcher's "
                      "mark or the answer's time limit) and a stop or fault; a later tap never extends an answer past a "
                      "spoken ending. A question not reached has no window and is never scored as 0",
    "story_units": "question-v1: the seven units are counted once per story across all three answers; a unit's "
                   "first evidence decides which answer it is reported under",
    "question_secondary": "question-v1 (provisional; how prompts across questions aggregate is a scoring decision "
                          "still open): initial_units = units first evidenced before the story's first audible "
                          "encouragement; after_response_units = units first evidenced in an answer at or after that "
                          "answer's own encouragement; both also given per answer",
    "question_cuts": "question-v1: live and reference cuts apply per answer (each answer is cut at its own first "
                     "qualifying pause, from its own start); the story's prefix credit uses the statements inside the "
                     "cut answers together",
    "prompt_exposure": "question-v1: one decision for scoring, ratings, replay and exports (exposure.py): an encouragement counts "
                       "only when its words were audible, from its first word (file start + the clip's leading silence), "
                       "or as an adjudicated behaviour sheet says. With none audible, the measures that depend on one "
                       "are not applicable (blank); when the record cannot tell, they are blank and the story is noted",
    "post_completion_prompt": "question-v1: an encouragement whose words began at or after the annotated spoken "
                              "「以上です」 of its answer is a deviation (post_completion_prompt), added automatically",
    "between_cutoff_and_sound": "units first said after the committed deadline and before the encouragement's first word, "
                                "in that answer; they are also inside initial_units, so the counts are never added up",
    "unit_parts": "a unit with parts marked is credited in a cut only when every part is stated inside the cut answers; "
                  "without parts_reviewed, cut scores are provisional",
    "protocols": "question-v1 sessions and earlier sessions are analysed with their own thresholds and reported "
                 "apart; never pooled. A participant with any other protocol value, or with mixed values, is listed "
                 "and left out of every group",
    "question_no_speech": "question-v1 (proposal, R62-F02): a story whose every answer ended at its time limit with no "
                          "speech detected is the 'timeout with no speech' the no_speech_timeout setting governs "
                          "(excluded by default, never a silent 0). An answer ended by End answer or the mark before "
                          "any speech is the participant's 'nothing to add' and is scored as given. A unit credited "
                          "in an answer with no detected speech needs review, unless an adjudicated behaviour sheet "
                          "marks checked speech there (D16: a short answer at the question's end is not detected)",
    "answer_rows": "question-v1: every attempt has one row per question (answers.csv) whatever its scoring state: "
                   "status, not-reached reason, live end and route, time limit, and the window used for scoring; "
                   "the unit measures are blank unless the story is scored",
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
        wrong = u.get("wrong") or []
        if not isinstance(wrong, list) or not all(_finite(t) for t in wrong):
            raise ScoringError(f"unit {u['unit']}: wrong must be a list of times")
        unscorable = u.get("unscorable", False)
        if not isinstance(unscorable, bool) or (unscorable and credited):
            raise ScoringError(f"unit {u['unit']}: an unscorable unit cannot be credited")
        bu = u.get("boundary_uncertain", False)
        if not isinstance(bu, bool):
            raise ScoringError(f"unit {u['unit']}: boundary_uncertain must be true or false")
        unresolved = u.get("unresolved", False)
        if not isinstance(unresolved, bool) or (unresolved and credited):
            raise ScoringError(f"unit {u['unit']}: an unresolved contradiction earns 0 (cannot be credited)")
        if unresolved and not (ev and wrong):
            raise ScoringError(f"unit {u['unit']}: unresolved needs both a correct and a wrong version marked")
        parts = u.get("parts") or []
        if not isinstance(parts, list) or len(parts) == 1 or not all(
                isinstance(p, list) and p and all(_finite(t) for t in p) for p in parts):
            raise ScoringError(f"unit {u['unit']}: parts must list at least two details, each with the times it was said")
        out_units.append({"unit": u["unit"], "parts": [sorted(float(t) for t in p) for p in parts], "credited": credited, "evidence": sorted(float(t) for t in ev),
                          "wrong": sorted(float(t) for t in wrong), "unscorable": unscorable,
                          "boundary_uncertain": bu, "unresolved": unresolved})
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
    aco = sheet.get("answer_completion_onsets") or {}
    if not isinstance(aco, dict) or not all(k in ("1", "2", "3") and (v is None or _finite(v)) for k, v in aco.items()):
        raise ScoringError('answer_completion_onsets must map "1", "2", "3" to a time or null')
    if not isinstance(sheet.get("parts_reviewed", False), bool):
        raise ScoringError("parts_reviewed must be true or false")
    out = {"schema": SHEET_SCHEMA, "scorer_id": sid, "parts_reviewed": sheet.get("parts_reviewed", False), "role": sheet.get("role", "scorer"),
           "story_id": story, "units": out_units,
           "completion_onset": None if co is None else float(co), "note": sheet.get("note", ""),
           "answer_completion_onsets": {k: (None if v is None else float(v)) for k, v in aco.items()}}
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
    unscorable_units: list = field(default_factory=list)   # adjudicated unscorable: the attempt is incomplete
    live_cutoff: float | None = None       # committed candidate's deadline (live dialogue trials)
    prompt_audible: float | None = None    # the encouragement's audible start estimate, inside the interval
    prefix_units: int | None = None        # credited in the prefix up to the live cutoff
    retained_after_cutoff: int | None = None   # finally credited, not in the prefix
    lost_after_cutoff: int | None = None       # in the prefix, not finally credited
    between_cutoff_and_sound: int | None = None  # first correct between the cutoff and the audible onset
    repetitions: int | None = None         # extra correct statements of counted units (exploratory)
    corrections: int | None = None         # changes between correct and wrong versions (exploratory)
    practice: bool = False                 # the session plan marks this trial as the unscored practice
    rating: dict | None = None             # the two five-point ratings (ratings.py), as recorded
    terminal_detail: str | None = None     # stop reason or fault kind (R53-F06)
    behavior: list = field(default_factory=list)   # question-v1: behavior.rows, one per question
    protocol: str | None = None            # "question-v1", or None for the free-recall design
    windows: list = field(default_factory=list)   # question-v1: [(start, end, reason)] per answer scored
    prompt_status: str | None = None       # exposure.py, the story's (question-v1: every answer's, joined)
    parts_reviewed: bool = False           # the adjudicated sheet's compound units were checked
    answers: list = field(default_factory=list)   # question-v1: per question, its window and measures

    @property
    def scored(self) -> bool:
        return (self.outcome in SCORED_OUTCOMES and self.full_units is not None and not self.needs_review
                and not self.unscorable_units)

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
                  rules: dict = RULES, reviewed: dict | None = None) -> AttemptScore:
    """Scores for one attempt from its trial record, its upload check and its sheets
    ({name: sheet}; the adjudicator's under "adjudicated"). The upload record is needed to
    check the times entered; without it the attempt needs review. `reviewed`: {question: the
    adjudicated behaviour sheet's answer} (behavior.py), whose prompt status and onset are used."""
    term = trial.get("terminal") or {}
    if trial.get("recovered_after_reload") and not term:
        # A reload ends the attempt as a fault (goal.md 9); the recovered record has no terminal (R46-F04).
        term = {"reason": "FAULT", "kind": "recovered_after_reload"}
    a = AttemptScore(session_id=session_id, trial_id=trial.get("trial_id"), attempt_id=trial.get("attempt_id"),
                     story_id=trial.get("story_id"), type=trial.get("type"), threshold_s=trial.get("threshold_s"),
                     terminal=term.get("reason"), no_speech=bool(term.get("no_speech")),
                     protocol=trial.get("protocol"))
    a.flags = [f.get("name", "?") for f in trial.get("flags") or [] if isinstance(f, dict)]
    a.faults = [f.get("kind", "?") for f in trial.get("faults") or [] if isinstance(f, dict)]
    a.completion_mark_at = trial.get("completion_mark_at") if _finite(trial.get("completion_mark_at")) else None
    if upload is not None:
        a.recording_continuous = bool(upload.get("recording_continuous"))
        a.gaps = len(upload.get("gaps") or [])
    EARLY = {"early_speech", "speech_in_progress_at_recall_zero", "speech_in_progress_at_answer_zero"}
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
    if a.protocol == PROTOCOL:
        # Every question story reports its questions, scored or not (R62-F01). These rows use the
        # live answers only: an annotated onset shapes a window once the sheet is validated (R63-F01).
        live = answer_windows(trial)
        if not live and trial.get("recovered_after_reload"):
            # The page reloaded: the question record was lost with it (R63-F02).
            live = [{"index": k, "status": "unknown: recovered after a reload"} for k in (1, 2, 3)]
        _add_exposure(live, trial, reviewed)
        a.prompt_status = _story_prompt_status(live)
        a.answers = answer_rows(live)
        # FIXED_RULES["question_no_speech"], from the live record, whatever the scoring state (R63-F05).
        a.no_speech = _silent_to_every_limit([w for w in live if not any(
            w.get("start") is not None and s < w["end"] and e > w["start"] for s, e in _reviewed_speech(reviewed, w["index"]))])
    else:
        a.prompt_status = exposure.of_question(trial)["status"]
    if adj is None:
        a.problems.append("not adjudicated")
        a.deviations = controller_devs
        return a
    a.outcome = adj["outcome"]
    a.parts_reviewed = adj["parts_reviewed"]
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
    if trial.get("protocol") == PROTOCOL:
        return _score_questions(a, trial, adj, upload, reviewed)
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
    times = [t for u in adj["units"] for t in u["evidence"] + u.get("wrong", [])] \
        + ([adj["completion_onset"]] if adj["completion_onset"] is not None else [])        # R55-F04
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
    # Rule 4 consistency between the statements marked and the final credit (R55-F03).
    for u in adj["units"]:
        seq = _statements(u, start, end)
        if u.get("unresolved") and not (any(ok for _, ok in seq) and any(not ok for _, ok in seq)):
            a.review(f"unit {u['unit']}: unresolved, but the correct and the wrong version are not both inside the "
                     "scored interval (R56-F02)")
            return a
        if not seq or not u.get("wrong"):
            continue
        last_ok = seq[-1][1]
        if u["credited"] and not last_ok:
            a.review(f"unit {u['unit']}: credited, but its last version in the interval is wrong (rule 4: 0)")
            return a
        if not u["credited"] and last_ok and not u.get("unresolved") and not u["unscorable"] \
                and any(not ok for _, ok in seq):
            a.review(f"unit {u['unit']}: corrected to the right version but not credited: credit it, or mark the "
                     "contradiction unresolved")
            return a
    a.unscorable_units = [u["unit"] for u in adj["units"] if u["unscorable"]]
    if a.unscorable_units:
        a.problems.append(f"unit(s) {', '.join(map(str, a.unscorable_units))} unscorable: the attempt is "
                          "incomplete and not analysed (never a 0)")
    prompt_start = _prompt_audible_start(trial)
    prompt_inside = prompt_start is not None and start <= prompt_start <= end
    cutoff = _live_cutoff(trial)
    cutoff = cutoff if cutoff is not None and start <= cutoff <= end else None
    a.live_cutoff, a.prompt_audible = cutoff, (prompt_start if prompt_inside else None)
    full = initial = after = between = reps = corr = 0
    for u in adj["units"]:
        inside = [t for t in u["evidence"] if start <= t <= end]
        first = inside[0] if inside else None
        counted = u["credited"] and first is not None
        if u["credited"] and first is None:
            a.problems.append(f"unit {u['unit']}: credited, but no evidence inside the scored interval; not counted")
        if counted:
            full += 1
            reps += len(inside) - 1
            if not prompt_inside or first < prompt_start:
                initial += 1
            else:
                after += 1
            if cutoff is not None and prompt_inside and cutoff < first < prompt_start:     # R55-F08
                between += 1
        seq = _statements(u, start, end)
        corr += sum(1 for x, y in zip(seq, seq[1:]) if x[1] != y[1])
        a.unit_detail.append({"unit": u["unit"], "credited": u["credited"], "counted": counted, "first": first,
                              "wrong": ";".join(f"{t:.3f}" for t in u["wrong"]), "unscorable": u["unscorable"],
                              "boundary_uncertain": u["boundary_uncertain"], "unresolved": u.get("unresolved", False),
                              "statements": seq})
    a.full_units, a.initial_units = full, initial
    a.after_response_units = after if prompt_inside else None       # R45-F06
    a.repetitions, a.corrections = reps, corr
    if cutoff is not None:
        acc = set_accounting(a.unit_detail, cutoff)
        a.prefix_units, a.retained_after_cutoff, a.lost_after_cutoff = acc["prefix"], acc["retained"], acc["lost"]
        a.between_cutoff_and_sound = between if prompt_inside else None
    return a


def _statements(unit: dict, start: float, end: float) -> list[tuple[float, bool]]:
    """A unit's statements inside the interval, in time order: (time, correct?)."""
    seq = [(t, True) for t in unit["evidence"] if start <= t <= end] + \
          [(t, False) for t in unit.get("wrong", []) if start <= t <= end]
    return sorted(seq)


def prefix_credited(detail: dict, c: float) -> bool:
    """FIXED_RULES["prefix_credit"]: the last statement completed at or before c is correct."""
    seq = [ok for t, ok in detail.get("statements", []) if t <= c]
    if detail.get("unresolved") and True in seq and False in seq:
        return False                                   # rule 4: an unresolved pair earns 0 (R55-F02)
    return bool(seq) and seq[-1]


def set_accounting(unit_detail: list[dict], c: float) -> dict:
    """FIXED_RULES["set_measures"] at cut c: prefix size, retained (final minus prefix),
    lost (prefix minus final) and net (|final| - |prefix|), from per-unit sets."""
    final = {u["unit"] for u in unit_detail if u["counted"]}
    prefix = {u["unit"] for u in unit_detail if prefix_credited(u, c)}
    return {"prefix": len(prefix), "retained": len(final - prefix), "lost": len(prefix - final),
            "net": len(final) - len(prefix)}


def _live_cutoff(trial: dict) -> float | None:
    """The committed prompt candidate's deadline (trial.json candidates), if one was committed."""
    for c in trial.get("candidates") or []:
        if isinstance(c, dict) and _finite(c.get("committed_at")) and _finite(c.get("deadline")):
            return float(c["deadline"])
    return None


def _prompt_audible_start(trial: dict, question: int | None = None) -> float | None:
    """When the (first, or this question's) encouragement became audible, if it did: its words for a
    question-based story (exposure.py), its file's start for a free-recall one, as those were scored."""
    if exposure.free_recall(trial):
        return next((float(p["audible_start_estimate"]) for p in trial.get("plays") or [] if p.get("clip") == "encouragement"
                     and _finite(p.get("audible_start_estimate")) and question in (None, p.get("question"))), None)
    return exposure.onset(trial, question)


# --- the question-based study (question-v1) --------------------------------------------------------

def answer_windows(trial: dict, onsets: dict | None = None) -> list[dict]:
    """FIXED_RULES["answer_windows"]: per question of the record, its window or none (not reached)."""
    term = trial.get("terminal") or {}
    out = []
    for q in trial.get("questions") or []:
        if not isinstance(q, dict):
            continue
        row = {"index": q.get("index"), "question_id": q.get("question_id"), "status": q.get("status"),
               "not_reached_reason": q.get("not_reached_reason"),
               "route": q.get("end_route"), "no_speech": q.get("no_speech"), "cap_s": q.get("cap_s"),
               "cap_reason": q.get("cap_reason"),
               "ended_at": q.get("ended_at") if _finite(q.get("ended_at")) else None,
               "start": None, "end": None, "end_reason": None}
        zero = q.get("answer_zero")
        if _finite(zero):
            ends = []
            if row["ended_at"] is not None:
                ends.append((row["ended_at"], q.get("end_route") or "ended"))
            o = (onsets or {}).get(str(q.get("index")))
            if _finite(o):
                ends.append((o, "spoken_completion"))
            if term.get("reason") in ("ABORTED", "FAULT") and _finite(term.get("t")):
                ends.append((term["t"], term["reason"].lower()))
            if ends:
                end, reason = min(ends, key=lambda e: e[0])
                row.update(start=float(zero), end=float(end), end_reason=reason)
        out.append(row)
    return out


MARK_TOLERANCE_S = 0.25     # between a unit's mark and the reviewed speech it belongs to
ANSWER_ROW_KEYS = ("index", "question_id", "status", "not_reached_reason", "route", "ended_at", "cap_s", "cap_reason",
                   "no_speech", "start", "end", "end_reason", "prompt_status", "prompt_method", "prompt_audible", "cutoff",
                   "units_first", "before_prompt", "after_prompt", "between_cutoff_and_sound")


def _add_exposure(wins: list[dict], trial: dict, reviewed: dict | None = None) -> None:
    """Each answer's encouragement status, first word and committed deadline, scored or not."""
    qs = {q.get("index"): q for q in trial.get("questions") or [] if isinstance(q, dict)}
    for w in wins:
        e = exposure.of_question(trial, w["index"], (reviewed or {}).get(w["index"]))
        w.update(prompt_status=e["status"], prompt_method=e["method"],
                 prompt_audible=e["onset"] if e["status"] in exposure.EXPOSED else None,
                 cutoff=_committed_deadline(qs.get(w["index"]) or {}))


def _story_prompt_status(wins: list[dict]) -> str:
    return ";".join(f"Q{w['index']}:{w['prompt_status']}" for w in wins)


def _reviewed_speech(reviewed: dict | None, question) -> list:
    """The participant's speech in an answer, when an adjudicated behaviour sheet checked all of it."""
    r = (reviewed or {}).get(question) or {}
    return r["speech"] if r.get("speech_reviewed") else []


def _silent_to_every_limit(wins: list[dict]) -> bool:
    asked = [w for w in wins if w.get("start") is not None]
    return len(asked) == 3 and all(w.get("no_speech") is True and w.get("route") == ANSWER_CAP_ROUTE for w in asked)


def answer_rows(wins: list[dict]) -> list[dict]:
    """FIXED_RULES["answer_rows"]: one row per question; measures blank until scored."""
    return [{k: w.get(k) for k in ANSWER_ROW_KEYS} for w in wins]


def _in_windows(t: float, windows) -> bool:
    return any(s <= t <= e for s, e, *_ in windows)


def _statements_in(unit: dict, windows) -> list[tuple[float, bool]]:
    """The unit's statements inside the windows. With parts marked (FIXED_RULES["unit_parts"]), a
    correct version counts only from when every part has been said inside them."""
    if unit.get("parts"):
        kept = [[t for t in p if _in_windows(t, windows)] for p in unit["parts"]]
        if all(kept):
            whole = max(min(p) for p in kept)
            ok = {t for t in unit["evidence"] if _in_windows(t, windows) and t >= whole} | {whole}
        else:
            ok = set()
        return sorted([(t, True) for t in ok] + [(t, False) for t in unit.get("wrong", []) if _in_windows(t, windows)])
    seq = [(t, True) for t in unit["evidence"] if _in_windows(t, windows)] + \
          [(t, False) for t in unit.get("wrong", []) if _in_windows(t, windows)]
    return sorted(seq)


def windows_credited(detail: dict, windows) -> bool:
    """FIXED_RULES["question_cuts"]: the last statement inside the (cut) windows is correct;
    an unresolved pair inside them earns 0, as prefix_credited."""
    if detail.get("parts"):
        seq = [ok for _, ok in _statements_in({**detail, "wrong": detail.get("wrong_times", [])}, windows)]
    else:
        seq = [ok for t, ok in detail.get("statements", []) if _in_windows(t, windows)]
    if detail.get("unresolved") and True in seq and False in seq:
        return False
    return bool(seq) and seq[-1]


def set_accounting_windows(unit_detail: list[dict], windows) -> dict:
    final = {u["unit"] for u in unit_detail if u["counted"]}
    prefix = {u["unit"] for u in unit_detail if windows_credited(u, windows)}
    return {"prefix": len(prefix), "retained": len(final - prefix), "lost": len(prefix - final),
            "net": len(final) - len(prefix)}


def _committed_deadline(q: dict) -> float | None:
    for c in q.get("candidates") or []:
        if isinstance(c, dict) and _finite(c.get("committed_at")) and _finite(c.get("deadline")):
            return float(c["deadline"])
    return None


def _score_questions(a: "AttemptScore", trial: dict, adj: dict, upload: dict | None,
                     reviewed: dict | None = None) -> "AttemptScore":
    """score_attempt for a question-v1 story (one sheet, three answers)."""
    if a.outcome == "TIMEOUT":
        a.review("TIMEOUT is not an outcome of a question-based story: an answer's time limit is part of a "
                 "COMPLETE story")
        return a
    if a.terminal != "COMPLETE":
        a.review(f"adjudicated COMPLETE, but the story ended {a.terminal}")
        return a
    onsets = adj.get("answer_completion_onsets") or {}
    wins = answer_windows(trial, onsets)
    if len(wins) != 3 or any(w["start"] is None for w in wins):
        a.review("a COMPLETE story needs three answer windows (a question has no recorded answer)")
        return a
    for w in wins:
        o = onsets.get(str(w["index"]))
        if o is not None and not (w["start"] <= o <= (w["ended_at"] if w["ended_at"] is not None else w["end"]) + 1.0):
            a.review(f"Q{w['index']}: the spoken completion onset {o:.3f} is outside that answer "
                     f"({w['start']:.3f} to its end): check the time")
            return a
        if w["end"] <= w["start"]:
            a.review(f"Q{w['index']}: the answer window is empty or inverted")
            return a
    a.windows = [(w["start"], w["end"], w["end_reason"]) for w in wins]
    a.interval = (wins[0]["start"], wins[-1]["end"], "three answers")
    # FIXED_RULES["question_no_speech"] (R62-F02): unit statements inside an answer where the
    # detector heard no speech need review, whichever statement it is (R63-F03), checked before
    # anything is counted (R63-F04).
    silent = [w for w in wins if w["no_speech"] is True]
    for u in adj["units"]:
        hit = next(((t, w) for t in u["evidence"] + u.get("wrong", []) + [x for p in u["parts"] for x in p] for w in silent if w["start"] <= t <= w["end"]
                    and not any(s - MARK_TOLERANCE_S <= t <= e + MARK_TOLERANCE_S
                                for s, e in _reviewed_speech(reviewed, w["index"]))), None)
        if hit:
            a.review(f"unit {u['unit']}: a version marked at {hit[0]:.3f} in Q{hit[1]['index']}, where the detector "
                     "heard no speech: check the recording, and mark the speech on an adjudicated behaviour sheet if it is there")
            return a
    if upload is None:
        a.review("no upload record: the times entered cannot be checked against the recording")
        return a
    spans = recorded_spans(upload)
    times = [t for u in adj["units"] for t in u["evidence"] + u.get("wrong", []) + [x for p in u["parts"] for x in p]] + [o for o in onsets.values() if o is not None]
    outside = [t for t in times if not any(s - 1e-6 <= t <= e + 1e-6 for s, e in spans)]
    if outside:
        a.review(f"{len(outside)} time(s) outside the recording (e.g. {outside[0]:.3f}): "
                 "file positions need file_to_clock")
        return a
    for u in adj["units"]:
        seq = _statements_in(u, a.windows)
        if u["credited"] and u["parts"] and not any(ok for _, ok in seq):
            a.review(f"unit {u['unit']}: credited, but not every part marked is inside an answer")
            return a
        if u.get("unresolved") and not (any(ok for _, ok in seq) and any(not ok for _, ok in seq)):
            a.review(f"unit {u['unit']}: unresolved, but the correct and the wrong version are not both inside the "
                     "answers")
            return a
        if not seq or not u.get("wrong"):
            continue
        if u["credited"] and not seq[-1][1]:
            a.review(f"unit {u['unit']}: credited, but its last version in the answers is wrong (rule 4: 0)")
            return a
        if not u["credited"] and seq[-1][1] and not u.get("unresolved") and not u["unscorable"] \
                and any(not ok for _, ok in seq):
            a.review(f"unit {u['unit']}: corrected to the right version but not credited: credit it, or mark the "
                     "contradiction unresolved")
            return a
    a.unscorable_units = [u["unit"] for u in adj["units"] if u["unscorable"]]
    if a.unscorable_units:
        a.problems.append(f"unit(s) {', '.join(map(str, a.unscorable_units))} unscorable: the attempt is "
                          "incomplete and not analysed (never a 0)")
    _add_exposure(wins, trial, reviewed)
    a.prompt_status = _story_prompt_status(wins)
    # The story's first audible encouragement, wherever it fell: one that sounded after a spoken or
    # live ending still came before the later answers.
    exposed = [w for w in wins if w["prompt_status"] in exposure.EXPOSED]
    untimed = [w["index"] for w in exposed if w["prompt_audible"] is None]
    prompts = [w["prompt_audible"] for w in exposed if w["prompt_audible"] is not None]
    for w in wins:
        p, c, o = w["prompt_audible"], w["cutoff"], onsets.get(str(w["index"]))
        if p is not None and o is not None and p >= o and "post_completion_prompt" not in a.deviations:
            a.deviations = sorted([*a.deviations, "post_completion_prompt"])
        w["prompt_audible"] = p if p is not None and w["start"] <= p <= w["end"] else None
        w["cutoff"] = c if c is not None and w["start"] <= c <= w["end"] else None
        w["between_cutoff_and_sound"] = 0 if w["prompt_audible"] is not None and w["cutoff"] is not None else None
        # Before and after need a timed encouragement in this answer; units_first always holds the count.
        zero = None if w["prompt_audible"] is None else 0
        w.update(units_first=0, before_prompt=zero, after_prompt=zero)
    first_prompt = min(prompts) if prompts else None
    a.prompt_audible = first_prompt
    unknown = [w["index"] for w in wins if w["prompt_status"] in exposure.UNKNOWN]
    if unknown:
        a.problems.append(f"Q{', Q'.join(map(str, unknown))}: the record cannot tell whether the encouragement was audible: "
                          "the measures that depend on it are blank until a behaviour sheet says")
    if untimed:
        a.problems.append(f"Q{', Q'.join(map(str, untimed))}: the encouragement was audible but its first word has no time: "
                          "the measures that depend on it are blank until the behaviour sheet gives one")
    for k, r in (reviewed or {}).items():
        said, scored_end = r.get("completion_onset"), onsets.get(str(k))
        if said is not None and (scored_end is None or abs(said - scored_end) > MARK_TOLERANCE_S):
            a.problems.append(f"Q{k}: the behaviour sheet has the spoken ending at {said:.3f}, the scoring sheet "
                              f"{'has none' if scored_end is None else f'at {scored_end:.3f}'}: the scores use the scoring sheet")
    full = initial = after = reps = corr = 0
    for u in adj["units"]:
        inside = [t for t in u["evidence"] if _in_windows(t, a.windows)]
        seq = _statements_in(u, a.windows)
        # With parts marked, the unit is first said when its last part is.
        first = next((t for t, ok in seq if ok), None) if u["parts"] else inside[0] if inside else None
        counted = u["credited"] and first is not None
        if u["credited"] and first is None:
            a.problems.append(f"unit {u['unit']}: credited, but no evidence inside an answer; not counted")
        where = next((w for w in wins if first is not None and w["start"] <= first <= w["end"]), None)
        if counted:
            full += 1
            reps += max(0, len(inside) - 1)
            if first_prompt is None or first < first_prompt:
                initial += 1
            where["units_first"] += 1
            if where["prompt_audible"] is None:
                pass
            elif first >= where["prompt_audible"]:
                where["after_prompt"] += 1
                after += 1
            else:
                where["before_prompt"] += 1
                if where["between_cutoff_and_sound"] is not None and first >= where["cutoff"]:
                    where["between_cutoff_and_sound"] += 1
        corr += sum(1 for x, y in zip(seq, seq[1:]) if x[1] != y[1])
        # The first correct evidence and the last change of version are different events (review.md 3).
        changes = [y[0] for x, y in zip(seq, seq[1:]) if x[1] != y[1]]
        a.unit_detail.append({"unit": u["unit"], "credited": u["credited"], "counted": counted, "first": first,
                              "last_revision": changes[-1] if changes else None, "evidence": u["evidence"],
                              "wrong_times": u["wrong"], "parts": u["parts"], "first_question": where["index"] if where else None,
                              "wrong": ";".join(f"{t:.3f}" for t in u["wrong"]), "unscorable": u["unscorable"],
                              "boundary_uncertain": u["boundary_uncertain"], "unresolved": u.get("unresolved", False),
                              "statements": seq})
    if a.no_speech:
        a.problems.append("every answer reached its time limit with no speech: analysed under the no_speech_timeout rule")
    # Not applicable without an audible encouragement, and unknown when the record cannot tell which
    # came first; a full score never stands in for either (review.md "Boundary and exposure fixtures").
    a.full_units = full
    a.initial_units = initial if prompts and not unknown and not untimed else None
    a.after_response_units = after if any(w["prompt_audible"] is not None for w in wins) and not unknown and not untimed else None
    gaps = [w["between_cutoff_and_sound"] for w in wins if w["between_cutoff_and_sound"] is not None]
    a.between_cutoff_and_sound = sum(gaps) if gaps and not unknown and not untimed else None
    a.repetitions, a.corrections = reps, corr
    cuts = [w["cutoff"] for w in wins]
    if any(c is not None for c in cuts):
        a.live_cutoff = min(c for c in cuts if c is not None)
        cut_windows = [(w["start"], w["cutoff"] if w["cutoff"] is not None else w["end"]) for w in wins]
        acc = set_accounting_windows(a.unit_detail, cut_windows)
        a.prefix_units, a.retained_after_cutoff, a.lost_after_cutoff = acc["prefix"], acc["retained"], acc["lost"]
    rows = answer_rows(wins)
    if a.unscorable_units:
        # Not scored (an unscorable unit makes the story incomplete): no unit measures (R63-F01).
        for r in rows:
            r.update(units_first=None, before_prompt=None, after_prompt=None, between_cutoff_and_sound=None)
    a.answers = rows
    return a


def question_reference_cuts(a: "AttemptScore", trial: dict, thresholds=THRESHOLDS) -> list[dict]:
    """FIXED_RULES["question_cuts"] for a question-v1 reference story: at each threshold, each
    answer cut at its own first qualifying pause; the story's prefix from the cut answers."""
    wins = [(w["start"], w["end"]) for w in answer_windows(trial)] if not a.windows else [(s, e) for s, e, _ in a.windows]
    wins = [(s, e) for s, e in wins if s is not None]
    out = []
    for th in thresholds:
        per = [analyse_reference.cut(trial, th, e, zero=s) for s, e in wins]
        cut_windows = [(s, c["cut"] if c["cut"] is not None else e) for (s, e), c in zip(wins, per)]
        row = {"threshold_s": th, "cut": None, "no_cut": all(c["cut"] is None for c in per),
               "cut_per_question": ";".join(f"Q{i}:{'-' if c['cut'] is None else round(c['cut'], 3)}"
                                            for i, c in enumerate(per, 1)),
               "reason": ";".join(f"Q{i}:{c['reason']}" for i, c in enumerate(per, 1))}
        if a.scored:
            acc = set_accounting_windows(a.unit_detail, cut_windows)
            before = 0
            for u in a.unit_detail:
                if not u["counted"] or u["first"] is None:
                    continue
                if u["parts"] and not windows_credited(u, cut_windows):
                    continue                                      # a part of it was cut (FIXED_RULES["unit_parts"])
                for (s0, e0), c in zip(wins, per):
                    if s0 <= u["first"] <= e0 and (c["cut"] is None or u["first"] < c["cut"]):   # as units_before_cuts
                        before += 1
                        break
            row.update(cut_scores="checked" if a.parts_reviewed else "provisional: compound units not checked",
                       credited_units_first_said_before_cut=before,
                       prefix_units=acc["prefix"], retained=acc["retained"], lost=acc["lost"], net=acc["net"])
        else:
            row.update(credited_units_first_said_before_cut=None, prefix_units=None, retained=None, lost=None, net=None)
        out.append(row)
    return out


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
        if any(a.unscorable_units for a in tried):
            return "INCOMPLETE_UNSCORABLE", None, False                  # R55-F11
        return "UNSCORED: " + ",".join(sorted({a.outcome or "UNADJUDICATED" for a in tried})), None, False
    a = scored[0]
    replacement = len(tried) > 1          # another attempt of this story exists, whatever its record says
    if replacement and rules["replacements"]["value"] == "exclude":
        return "EXCLUDED_REPLACEMENT", a, True
    if a.no_speech and (a.outcome == "TIMEOUT" or a.protocol == PROTOCOL) and rules["no_speech_timeout"]["value"] == "exclude":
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
        # FIXED_RULES["protocols"]: each participant with the thresholds their sessions ran.
        protos = {t.get("protocol") for t in trials}
        protocol = protos.pop() if len(protos) == 1 else "mixed"
        ths = THRESHOLDS if protocol == PROTOCOL else LEGACY_THRESHOLDS
        cond = {t: [] for t in ths}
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
                 for th in ths if th != BASELINE}
        people[person] = {"kind": kinds.get(person, "unknown"), "protocol": protocol,
                          "n_per_condition": {th: len(v) for th, v in cond.items()}, "means": means, "differences": diffs}

    def group(members, ths=THRESHOLDS):
        out = {}
        for name in (f"{th}-{BASELINE}" for th in ths if th != BASELINE):
            vals = [p["differences"].get(name) for p in members if p["differences"].get(name) is not None]
            out[name] = {**mean_ci(vals), "participants": len(members), "participants_missing": len(members) - len(vals)}
        return out

    current = [p for p in people.values() if p["protocol"] == PROTOCOL]
    legacy = [p for p in people.values() if p["protocol"] is None]
    study = [p for p in current if p["kind"] == "study"]
    other = [p for p in current if p["kind"] != "study"]
    return {"participants": people, "trials": trial_rows, "group": group(study), "group_non_study": group(other),
            # Sessions made before the question-based study: their own thresholds, never pooled (FIXED_RULES).
            "group_legacy": {"study": group([p for p in legacy if p["kind"] == "study"], LEGACY_THRESHOLDS),
                             "non_study": group([p for p in legacy if p["kind"] != "study"], LEGACY_THRESHOLDS)},
            "mixed_protocol_participants": sorted(k for k, p in people.items() if p["protocol"] == "mixed"),
            # Any other protocol value is listed, never silently dropped (R62-F04).
            "unknown_protocol_participants": sorted(k for k, p in people.items()
                                                    if p["protocol"] not in (PROTOCOL, None, "mixed")),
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
        plan.setdefault(person, []).extend({**t, "session_id": sid, "protocol": session.get("protocol")}
                                           for t in session.get("plan", []))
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
            if session.get("protocol"):
                trial.setdefault("protocol", session["protocol"])       # a recovered record carries none (R63-F02)
            sheets = {}
            sdir_scores = tfile.parent / "scores"
            for sfile in sorted(sdir_scores.glob("*.json")) if sdir_scores.is_dir() else []:
                try:
                    sheets[sfile.stem] = check_sheet(read(sfile), adjudicator=(sfile.stem == "adjudicated"))
                except (ScoringError, OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
                    problems.append(f"{where}/scores/{sfile.name}: {e if isinstance(e, ScoringError) else 'cannot be read (' + e.__class__.__name__ + ', save it as UTF-8 JSON)'}")
            behaviour, bprob = behavior.load(tfile.parent, trial, read, rec.get("upload"))
            problems += [f"{where}/behavior/{p}" for p in bprob]
            reviewed = behavior.reviewed_answers(behaviour)
            a = score_attempt(sid, trial, sheets, rec.get("upload"), rules, reviewed)
            a.behavior = behavior.rows(trial, rec.get("upload"), a, behaviour)
            practice = any(t.get("trial_id") == a.trial_id and t.get("practice") for t in session.get("plan", []))
            a.practice = practice
            if a.type == "reference" and not practice and a.protocol == PROTOCOL:
                a.reference_cuts = question_reference_cuts(a, trial)
            elif a.type == "reference" and not practice:            # the practice is unscored (goal.md 3)
                # Offline cuts at every threshold (M5-002): up to the scored interval's end when scored;
                # otherwise up to the cap, stop or fault, or the researcher's completion mark, which
                # ended the trial live, so a cut is never placed after the recall ended (R47-F01).
                end = a.interval[1] if a.interval else recall_end(trial)
                a.reference_cuts = analyse_reference.units_before_cuts(
                    a.unit_detail, analyse_reference.cuts(trial, end), a.full_units if a.scored else None)
                for c in a.reference_cuts:
                    # FIXED_RULES["set_measures"]: what each cut would have left out, from unit sets.
                    if not a.scored:
                        c.update(prefix_units=None, retained=None, lost=None, net=None)
                    elif c["cut"] is None:
                        c.update(prefix_units=a.full_units, retained=0, lost=0, net=0)
                    else:
                        acc = set_accounting(a.unit_detail, c["cut"])
                        c.update(prefix_units=acc["prefix"], retained=acc["retained"], lost=acc["lost"], net=acc["net"])
            a.rating = ratings_mod.read(tfile.parent)
            if a.rating is None and (tfile.parent / "rating.json").is_file():
                problems.append(f"{where}/rating.json: cannot be read; exported as not recorded")
            term = trial.get("terminal") if isinstance(trial.get("terminal"), dict) else {}
            a.terminal_detail = term.get("stop_reason") or term.get("kind")
            attempts.append(a)
    return attempts, plan, kinds, problems


def scorer_agreement(root: Path) -> dict:
    """Unit agreement between the first two independent scorers of every double-scored attempt:
    proportion, Cohen's kappa (prevalence-sensitive), the 2x2 table, and per attempt the
    absolute difference of the two trial scores. Study sessions (plan kind allocation) are
    reported apart from the others, and units either scorer marked unscorable are counted
    apart, not as agreement (R55-F09). Units within a trial and trials within a participant
    are not independent: no interval is given here."""
    groups = {"study": {"pairs": [], "attempts": 0, "diffs": [], "unscorable": 0},
              "other": {"pairs": [], "attempts": 0, "diffs": [], "unscorable": 0}}
    kinds = {}
    for sdir in Path(root).iterdir() if Path(root).is_dir() else []:
        try:
            kinds[sdir.name] = _read_json(sdir / "session.json").get("plan_kind")
        except (OSError, ValueError):
            continue
    for sfile in sorted(Path(root).glob("*/trials/*/*/scores")):
        sheets = []
        for f in sorted(sfile.glob("*.json")):
            if f.stem == "adjudicated":
                continue
            try:
                sheets.append(check_sheet(_read_json(f)))
            except (ScoringError, OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
        if len(sheets) < 2:
            continue
        g = groups["study" if kinds.get(sfile.parents[3].name) in STUDY_PLAN_KINDS else "other"]
        g["attempts"] += 1
        a_units, b_units = sheets[0]["units"], sheets[1]["units"]
        for u, v in zip(a_units, b_units):
            if u["unscorable"] or v["unscorable"]:
                g["unscorable"] += 1
            else:
                g["pairs"].append((u["credited"], v["credited"]))
        g["diffs"].append(abs(sum(u["credited"] for u in a_units) - sum(u["credited"] for u in b_units)))

    def summary(g):
        pairs, diffs = g["pairs"], g["diffs"]
        table = {"both_credited": sum(a and b for a, b in pairs), "first_only": sum(a and not b for a, b in pairs),
                 "second_only": sum(b and not a for a, b in pairs), "neither": sum(not a and not b for a, b in pairs)}
        return {"double_scored_attempts": g["attempts"], **agreement(pairs), "table_2x2": table,
                "units_unscorable_by_either": g["unscorable"],
                "trial_score_abs_difference": {"values": diffs, "mean": (sum(diffs) / len(diffs)) if diffs else None,
                                               "max": max(diffs) if diffs else None}}
    return {**summary(groups["study"]), "non_study": summary(groups["other"]),
            "note": "pre-adjudication; study sessions only above, others under non_study; kappa depends on "
                    "prevalence; units are clustered in trials and participants"}


def double_scoring_subset(plan: dict[str, list[dict]]) -> list[dict]:
    """The double-scored subset, chosen from the plan before any result is known
    (STORY_COMPLETION_AND_EVALUATION_DRAFT.md): per participant one of the two live trials
    at every threshold and one reference trial, rotating which one by participant so the
    choice spreads over stories and positions. A proposal; deterministic for one plan.

    question-v1 participants (DEVELOPMENT_PLAN.md: "a predefined approximately 20% of main-story
    material"): two of the nine main stories each (2/9 = 22%), the second four positions after
    the first, starting at a position from a hash of the participant ID."""
    out = []
    for person in sorted(plan):
        # The rotation comes from the participant's own ID, not from who else is listed, so
        # adding participants later never changes an earlier choice (R55-F05).
        i = int(hashlib.sha256(person.encode("utf-8")).hexdigest(), 16)
        trials = plan[person]
        if trials and all(t.get("protocol") == PROTOCOL for t in trials):
            main = [t for t in trials if not t.get("practice") and str(t.get("story_id", "")).startswith("S")]
            main.sort(key=lambda t: (t.get("position") or 0, t["trial_id"]))
            for k in sorted({i % len(main), (i + 4) % len(main)}) if main else []:
                t = main[k]
                out.append({"participant": person, "session_id": t["session_id"], "trial_id": t["trial_id"],
                            "story_id": t.get("story_id"), "type": t.get("type"),
                            "threshold_s": t.get("threshold_s") if t.get("type") == "dialogue" else None})
            continue
        for th in LEGACY_THRESHOLDS:
            live = [t for t in trials if t.get("type") == "dialogue" and t.get("threshold_s") == th]
            if live:
                t = live[i % len(live)]
                out.append({"participant": person, "session_id": t["session_id"], "trial_id": t["trial_id"],
                            "story_id": t.get("story_id"), "type": "dialogue", "threshold_s": th})
        ref = [t for t in trials if t.get("type") == "reference" and not t.get("practice")
               and str(t.get("story_id", "")).startswith("S")]
        if ref:
            t = ref[i % len(ref)]
            out.append({"participant": person, "session_id": t["session_id"], "trial_id": t["trial_id"],
                        "story_id": t.get("story_id"), "type": "reference", "threshold_s": None})
    return out
