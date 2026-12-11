"""List saved videos and when each may be deleted.

Videos saved on 2026-12-06/07 carry a keep-until date (5 years; decisions.md D13). Videos saved
since 2026-12-09 (optional, by separate consent; D15) carry the research-data rule instead (the
later of 5 years after the study ends and 3 years after the final publication), shown here.

    python tools/retention_report.py --data-root <dir> [--today 2031-12-08]

Reads video.json files only. Deletes nothing: deleting identifiable media is the
researcher's act, done by hand, with the approved withdrawal/deletion procedure.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path


def report(root: Path, today: dt.date) -> list[dict]:
    rows = []
    for f in sorted(root.glob("*/trials/*/*/video.json")):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rows.append({"path": f.parent.relative_to(root).as_posix(), "keep_until": None, "due": None,
                         "note": "video.json cannot be read"})
            continue
        try:
            until = (v.get("retention") or {}).get("keep_until")
            due = None if not until else dt.date.fromisoformat(until) < today      # past the date, not on it
        except (AttributeError, TypeError, ValueError):
            rows.append({"path": f.parent.relative_to(root).as_posix(), "keep_until": None, "due": None,
                         "note": "retention record unreadable: decide by hand"})                     # R59-F06
            continue
        rows.append({"path": f.parent.relative_to(root).as_posix(), "file": v.get("file"), "bytes": v.get("bytes"),
                     "keep_until": until, "due": due,
                     "note": "" if until else (f"by rule: {(v.get('retention') or {}).get('rule')}" if (v.get("retention") or {}).get("rule")
                                               else "no retention date recorded (made before 2026-12-07): decide by hand")})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    args = ap.parse_args(argv)
    rows = report(args.data_root, args.today)
    for r in rows:
        print(f"{'DUE ' if r['due'] else '    '}{r['path']}  {r.get('file') or ''}  keep until {r['keep_until']}  {r['note']}")
    print(f"{len(rows)} video(s); {sum(1 for r in rows if r['due'])} past their keep-until date (nothing deleted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
