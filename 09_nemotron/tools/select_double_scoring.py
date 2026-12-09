"""Choose the double-scored subset from the session plans, before any result is known.

    python tools/select_double_scoring.py --data-root <dir> [--dry-run]

Question-based study (DEVELOPMENT_PLAN.md, 2026-12-09: "a predefined approximately 20% of
main-story material"): two of each participant's nine main stories (24 of 108, 22%), from a
hash of the participant ID (scoring.double_scoring_subset). Sessions made before keep the
earlier proposal: one live trial per threshold plus one reference trial. Reads only the
session plans, never scores or recordings. Writes <data-root>/double_scoring_subset.json
once per participant: a later run adds only participants not yet listed and never changes
or redraws an earlier row, so nothing can be redrawn after seeing results. The choice for
a participant depends only on their own ID and plan (R55-F05).
The scoring page marks these attempts "double-score". Study sessions only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import scoring  # noqa: E402

OUT_NAME = "double_scoring_subset.json"


def plans(data_root: Path) -> dict[str, list[dict]]:
    out = {}
    for f in sorted(data_root.glob("*/session.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        if s.get("plan_kind") not in scoring.STUDY_PLAN_KINDS:
            continue
        person = s.get("participant_id") or s.get("session_id") or f.parent.name
        out.setdefault(person, []).extend({**t, "session_id": s.get("session_id", f.parent.name), "protocol": s.get("protocol")}
                                          for t in s.get("plan", []))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    out = args.data_root / OUT_NAME
    p = plans(args.data_root)
    if not p:
        raise SystemExit("no study sessions (plan_kind allocation) under the data root")
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    if out.exists():
        doc = json.loads(out.read_text(encoding="utf-8"))
        new = {k: v for k, v in p.items() if k not in doc["participants"]}
        if not new:
            print("every participant already has a choice; nothing changed")
            return 0
    else:
        new = p
        doc = {"kind": "tanuki-double-scoring-subset", "created_at": now,
               "rule": "question-v1: per participant two of the nine main stories (about 20%), from a hash of the "
                       "participant ID; earlier sessions: one live trial per threshold and one reference trial (proposal)",
               "code": hashlib.sha256(Path(scoring.__file__).read_bytes()).hexdigest()[:16],
               "participants": [], "trials": [],
               "substitutions": "an unavailable recording is replaced by the participant's other trial of the same "
                                "condition; record each substitution here by hand, with its reason"}
    subset = scoring.double_scoring_subset(new)
    for r in subset:
        r["chosen_at"] = now
    doc["participants"] = sorted(set(doc["participants"]) | set(new))
    doc["trials"] = doc["trials"] + subset
    for r in subset:
        print(f"{r['participant']:8s} {r['session_id']:12s} {r['trial_id']:6s} {r['story_id'] or '':4s} "
              f"{r['type']} {r['threshold_s'] if r['threshold_s'] is not None else ''}")
    print(f"{len(subset)} trial(s) added for {len(new)} new participant(s)")
    if not args.dry_run:
        out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
