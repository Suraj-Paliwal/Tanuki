"""Check the allocation table against goal.md section 8 and print its cross-tabulations.

    python tools/allocation_report.py                     # check config/allocation.json
    python tools/allocation_report.py --write-candidate   # write a development CANDIDATE table

The candidate is a development fixture so the whole flow can run. It is not a
counterbalancing decision: goal.md section 14 leaves the nine-trial schedule and the
meaning of "six condition orders" to the research director. Its layout: positions
R D D R D D R D D; the three thresholds in each of the six orders of first appearance,
two participants per order; the nine stories rotated by one position per participant.
It is written with status "candidate", which never makes a study session.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import allocation  # noqa: E402

LAYOUT = "RDDRDDRDD"


def candidate() -> dict:
    people = {}
    orders = list(itertools.permutations(allocation.THRESHOLDS))
    for i in range(allocation.PLANNED_PARTICIPANTS):
        order = orders[i // 2]
        dialogue = [order[k % 3] for k in range(6)]
        trials, d = [], 0
        for pos, kind in enumerate(LAYOUT):
            story = allocation.MAIN_STORIES[(pos + i) % 9]
            if kind == "R":
                trials.append({"story_id": story, "type": "reference"})
            else:
                trials.append({"story_id": story, "type": "dialogue", "threshold_s": dialogue[d]})
                d += 1
        people[f"P{i + 1:02d}"] = trials
    return {"schema": allocation.SCHEMA, "version": "candidate-dev-2", "protocol": "question-v1", "status": "candidate", "frozen_at": None,
            "rationale": ("DEVELOPMENT CANDIDATE written by tools/allocation_report.py so the flow can be tested "
                          "(thresholds 1.0/1.5/2.0 s, question-based study). "
                          "Not the research director's schedule (goal.md 14); never used for a study session."),
            "practice": "P00", "participants": people}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--path", type=Path, default=allocation.CONFIG)
    ap.add_argument("--write-candidate", action="store_true")
    args = ap.parse_args(argv)
    if args.write_candidate:
        if args.path.exists():
            raise SystemExit(f"{args.path} exists; not overwritten (it may be the researcher's table)")
        args.path.write_text(json.dumps(candidate(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"written: {args.path} (status candidate)")
    table, digest = allocation.load(args.path)
    r = allocation.check(table)
    print(f"{args.path.name}: version {table.get('version')}, status {table.get('status')}, sha256 {digest[:16]}")
    for e in r["errors"]:
        print(f"ERROR   {e}")
    for w in r["warnings"]:
        print(f"WARNING {w}")
    print(f"reference roles: {r.get('reference_roles')}")
    print("condition orders (first appearance):", ", ".join(f"{k} x{v}" for k, v in sorted(r["orders"].items())))
    for name, tab in r["crosstabs"].items():
        print(f"\n{name}:")
        cols = sorted({c for row in tab.values() for c in row}, key=lambda c: (len(c), c))
        print("        " + " ".join(f"{c:>9s}" for c in cols))
        for row in sorted(tab):
            print(f"{row:>8s}" + " ".join(f"{tab[row].get(c, 0):>9d}" for c in cols))
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
