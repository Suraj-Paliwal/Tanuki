"""Installs the local transcription engine (M5): whisper.cpp and one model.

    python tools/install_whisper.py

Downloads, pinned by version and SHA-256, into runtime/whisper/ (not in Git):

    whisper.cpp b5454 (v1.9.5), the official Windows x64 CPU build with OpenBLAS,
      from github.com/ggml-org/whisper.cpp releases;
    ggml-large-v3-turbo-q8_0.bin (OpenAI Whisper large-v3-turbo, 8-bit, multilingual,
      Japanese included), from huggingface.co/ggerganov/whisper.cpp.

Each file is checked against its published SHA-256 before it is used; a mismatch stops
the install and leaves nothing half-installed. Files already present and verified are
not downloaded again. Transcription then runs entirely on this PC (transcribe.py);
nothing is uploaded. MIT licence (whisper.cpp; Whisper weights).
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "runtime" / "whisper"

RELEASE = "b5454"
BINARY = {
    "url": f"https://github.com/ggml-org/whisper.cpp/releases/download/{RELEASE}/whisper-blas-bin-x64.zip",
    "sha256": "b1158bd10edf92c9799149a6fc5d3e58da3f495241d6fb3423088130e88ffbf3",
    "size": 21715607,
}
MODEL = {
    "name": "ggml-large-v3-turbo-q8_0.bin",
    "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin",
    "sha256": "317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1",
    "size": 874188075,
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(spec: dict, target: Path) -> None:
    """Download to target.partial, verify, then move into place."""
    if target.exists() and target.stat().st_size == spec["size"] and sha256(target) == spec["sha256"]:
        print(f"{target.name}: present and verified")
        return
    tmp = target.with_name(target.name + ".partial")
    print(f"downloading {spec['url']} ({spec['size'] / 1e6:.0f} MB)", flush=True)
    req = urllib.request.Request(spec["url"], headers={"User-Agent": "tanuki-installer"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    got = sha256(tmp)
    if got != spec["sha256"]:
        tmp.unlink()
        raise SystemExit(f"{target.name}: SHA-256 {got} does not match the published {spec['sha256']}; nothing installed")
    tmp.replace(target)
    print(f"{target.name}: verified")


def main(argv=None) -> int:
    (DEST / "models").mkdir(parents=True, exist_ok=True)
    zpath = DEST / f"whisper-blas-bin-x64-{RELEASE}.zip"
    fetch(BINARY, zpath)
    bindir = DEST / RELEASE
    if not (bindir / "whisper-cli.exe").exists() and not any(bindir.rglob("whisper-cli.exe")):
        tmp = DEST / f"{RELEASE}.extracting"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(zpath) as z:
            for n in z.namelist():                          # no paths outside the target
                if n.startswith(("/", "\\")) or ".." in Path(n).parts:
                    raise SystemExit(f"unsafe path in the archive: {n}")
            z.extractall(tmp)
        shutil.rmtree(bindir, ignore_errors=True)
        tmp.replace(bindir)
    exe = next(bindir.rglob("whisper-cli.exe"), None)
    if exe is None:
        raise SystemExit("whisper-cli.exe not found in the release archive")
    fetch(MODEL, DEST / "models" / MODEL["name"])
    print(f"whisper.cpp {RELEASE}: {exe}")
    print(f"model: {DEST / 'models' / MODEL['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
