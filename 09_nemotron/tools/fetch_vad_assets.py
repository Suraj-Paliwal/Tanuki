"""Download the speech-detector assets listed in tools/vad_assets.json.

    python tools/fetch_vad_assets.py            # download what is missing, check all
    python tools/fetch_vad_assets.py --check    # check only, download nothing

Every file is checked against its pinned SHA-256; a mismatch is an error and
the file is not kept. Files go under vendor/ (gitignored). This is the only
step that touches the internet; the iPad loads these files from the local
bench server (M1-ipad-010).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "tools" / "vad_assets.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_manifest(path: Path = MANIFEST) -> list[dict]:
    assets = json.loads(path.read_text(encoding="utf-8"))["assets"]
    for a in assets:
        p = Path(a["path"])
        if p.is_absolute() or ".." in p.parts or p.parts[0] != "vendor":
            raise ValueError(f"asset path must stay under vendor/: {a['path']}")
        if len(a["sha256"]) != 64:
            raise ValueError(f"bad sha256 for {a['path']}")
    return assets


def check(asset: dict, root: Path = ROOT) -> str:
    """'ok', 'missing' or 'mismatch'."""
    f = root / asset["path"]
    if not f.exists():
        return "missing"
    return "ok" if sha256(f.read_bytes()) == asset["sha256"] else "mismatch"


def fetch(asset: dict, root: Path = ROOT, opener=urllib.request.urlopen) -> None:
    data = opener(asset["url"], timeout=120).read()
    got = sha256(data)
    if got != asset["sha256"]:
        raise ValueError(f"{asset['path']}: SHA-256 {got} != pinned {asset['sha256']}")
    f = root / asset["path"]
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(f)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="check only")
    args = ap.parse_args(argv)
    bad = 0
    for a in load_manifest(MANIFEST):
        state = check(a, ROOT)
        if state != "ok" and not args.check:
            try:
                fetch(a, ROOT)
                state = "fetched"
            except Exception as e:  # report and carry on; exit code says it failed
                state = f"failed: {e}"
        if state not in ("ok", "fetched"):
            bad += 1
        print(f"{state:>8}  {a['path']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
