"""Install the study's audition voices into the local engines (M2).

    python tools/install_voices.py            # AivisSpeech models (engine must be running)
    python tools/install_voices.py --nemo     # also download and unpack VOICEVOX Nemo

AivisSpeech: each model is downloaded from AivisHub by the running engine's
own installer (POST /aivm_models/install) and stored in AivisSpeech's app
data, outside this repository. All are under the Aivis Common Model License
(ACML) 1.0, like まお and コハク, which AivisSpeech ships with. Read the
licence on each model's AivisHub page before publishing anything made with it.

VOICEVOX Nemo: the official Windows CPU engine release from
github.com/VOICEVOX/voicevox_nemo_engine, checked against the SHA-256 GitHub
publishes for the asset, unpacked into runtime/nemo/ (excluded from Git) with
the 7-Zip that ships with VOICEVOX. Start it on 127.0.0.1:50121 (SETUP.md).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import voices  # noqa: E402

# AivisHub model UUIDs (looked up 2026-12-04).
AIVIS_MODELS = {
    "morioki": "baaae3c0-7b22-4605-8ba5-80c959b41a48",
    "fumifumi": "71e72188-2726-4739-9aa9-39567396fb2a",
    "みちのくあいり": "1b2830f4-8cf1-4184-a0d9-3a1bace3a844",
    "阿井田 茂": "47e53151-a378-46f3-abee-ce13aa07feb1",
    "らせつん": "9f36ec0d-8dac-42dc-aff4-149c5f99faad",
}
HUB = "https://api.aivis-project.com/v1/aivm-models/{uuid}/download?model_type=AIVMX"

NEMO_VERSION = "0.26.0"
NEMO_ASSET = f"voicevox_engine-windows-cpu-{NEMO_VERSION}.7z.001"
NEMO_RELEASE = f"https://api.github.com/repos/VOICEVOX/voicevox_nemo_engine/releases/tags/{NEMO_VERSION}"
NEMO_DIR = ROOT / "runtime" / "nemo"
SEVEN_ZIP = Path(r"C:\Program Files\VOICEVOX\7za.exe")


def multipart(fields: dict) -> tuple[bytes, str]:
    boundary = "----tanuki" + hashlib.sha256(json.dumps(fields).encode()).hexdigest()[:16]
    body = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                    for k, v in fields.items()) + f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def install_aivis(engine: voices.Engine) -> None:
    info = engine.info()
    if not info["available"]:
        sys.exit(f"AivisSpeech is not running: {info['error']}")
    have = {voices.norm(s["name"]) for s in info["speakers"]}
    for name, uuid in AIVIS_MODELS.items():
        if voices.norm(name) in have:
            print(f"{name}: already installed")
            continue
        print(f"{name}: installing from AivisHub ({uuid})…", flush=True)
        body, ctype = multipart({"url": HUB.format(uuid=uuid)})
        req = urllib.request.Request(engine.base + "/aivm_models/install", data=body, method="POST",
                                     headers={"Content-Type": ctype})
        with urllib.request.urlopen(req, timeout=1800) as r:
            print(f"  done (HTTP {r.status})")


def install_nemo() -> None:
    if (NEMO_DIR / "windows-cpu" / "run.exe").exists():
        print(f"VOICEVOX Nemo {NEMO_VERSION}: already unpacked in {NEMO_DIR}")
        return
    rel = json.load(urllib.request.urlopen(NEMO_RELEASE, timeout=60))
    asset = next(a for a in rel["assets"] if a["name"] == NEMO_ASSET)
    want = asset["digest"].removeprefix("sha256:")
    dl = ROOT / "runtime" / "nemo-download" / NEMO_ASSET
    dl.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {NEMO_ASSET} ({asset['size'] / 1e6:.0f} MB)…", flush=True)
    urllib.request.urlretrieve(asset["browser_download_url"], dl)
    got = hashlib.sha256(dl.read_bytes()).hexdigest()
    if got != want:
        dl.unlink()
        sys.exit(f"SHA-256 mismatch for {NEMO_ASSET}: {got} != {want}")
    if not SEVEN_ZIP.exists():
        sys.exit(f"7-Zip not found at {SEVEN_ZIP}; unpack {dl} into {NEMO_DIR} by hand")
    subprocess.run([str(SEVEN_ZIP), "x", "-y", f"-o{NEMO_DIR}", str(dl)], check=True, stdout=subprocess.DEVNULL)
    print(f"VOICEVOX Nemo {NEMO_VERSION} unpacked: {NEMO_DIR / 'windows-cpu' / 'run.exe'}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nemo", action="store_true", help="also download and unpack VOICEVOX Nemo")
    args = ap.parse_args(argv)
    install_aivis(voices.Engine("aivisspeech"))
    if args.nemo:
        install_nemo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
