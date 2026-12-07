"""Mark the rendered study clips as approved study materials (manifest kind "study").

    python tools/approve_stimuli.py --by <role, e.g. research-director> [--study stimuli/study]

Only a "study" manifest can serve a study session (a frozen allocation; R57-F07). The
approval is the researcher's act; this tool records it and refuses while anything it
depends on is still a draft:
- texts.json: the overall status and every story's review status must no longer say draft;
- config/ratings.json: status "approved";
- the clips must have been rendered from the current texts.json (texts_sha256).
Writes only the manifest's kind and an approval note; the clips and their hashes are untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "stimuli" / "source" / "texts.json"
RATINGS = ROOT / "config" / "ratings.json"


def blockers(manifest: dict, texts_bytes: bytes, ratings: dict) -> list[str]:
    texts = json.loads(texts_bytes)
    out = []
    if manifest.get("kind") not in ("study-draft", "study"):
        out.append(f"manifest kind is {manifest.get('kind')!r}, not rendered study clips")
    if manifest.get("texts_sha256") != hashlib.sha256(texts_bytes).hexdigest():
        out.append("the clips were rendered from a different texts.json: render again")
    if "draft" in str(texts.get("status", "")).lower():
        out.append("texts.json status is still a draft")
    for sid, st in texts.get("stories", {}).items():
        if "draft" in str(st.get("review", "")).lower() or "no native" in str(st.get("review", "")).lower():
            out.append(f"{sid}: review status is still a draft")
    if ratings.get("status") != "approved":
        out.append(f"rating questions are {ratings.get('status')!r}, not approved")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--by", required=True, help="who approves (a role, not a name)")
    ap.add_argument("--study", type=Path, default=ROOT / "stimuli" / "study")
    args = ap.parse_args(argv)
    mpath = args.study / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    problems = blockers(manifest, TEXTS.read_bytes(), json.loads(RATINGS.read_text(encoding="utf-8")))
    if problems:
        print("not approved:\n  " + "\n  ".join(problems))
        return 1
    manifest["kind"] = "study"
    manifest["approval"] = {"by": args.by, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                            "ratings_version": json.loads(RATINGS.read_text(encoding="utf-8")).get("version")}
    tmp = mpath.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, mpath)
    print(f"approved: {mpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
