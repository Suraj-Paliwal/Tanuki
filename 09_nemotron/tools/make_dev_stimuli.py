"""Synthetic development clips for the experiment pages, until M2's frozen
stimuli exist.

    python tools/make_dev_stimuli.py      # writes .dev-stimuli/ (gitignored)

Tones and silence only: no speech, no story content, nothing a participant
should hear. The manifest says so (`kind: development-synthetic`), and the
iPad page shows a banner whenever it plays them. Every story id maps to the
same "story" clip.

Each clip also gets a synthetic lip-sync track (`<clip>.track.json`, in the
format src/tanuki-lipsync.js plays): the mouth opens on a vowel during each
beep, so the Tanuki visibly speaks while the tones play. It is not derived
from speech. M2's tracks come from the reviewed Japanese text instead.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".dev-stimuli"
RATE = 48000


def pcm16_wav(samples: list[float], rate: int = RATE) -> bytes:
    data = b"".join(struct.pack("<h", max(-32767, min(32767, round(s * 32767)))) for s in samples)
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def tones(seconds: float, pattern: list[tuple[float, float, float]]) -> list[float]:
    """pattern: (start_s, length_s, frequency) beeps at a low level, 10 ms ramps."""
    n = round(seconds * RATE)
    x = [0.0] * n
    for start, length, f in pattern:
        a, b = round(start * RATE), min(n, round((start + length) * RATE))
        ramp = round(0.01 * RATE)
        for i in range(a, b):
            g = min(1.0, (i - a) / ramp, (b - i) / ramp)
            x[i] += 0.15 * g * math.sin(2 * math.pi * f * (i - a) / RATE)
    return x


VOWELS = ("A", "O", "E", "I", "U")


def mouth_track(seconds: float, pattern: list[tuple[float, float, float]]) -> dict:
    """One vowel per beep, cycling, 40 ms ramps; every channel starts and ends closed."""
    tracks = {v: [[0.0, 0.0]] for v in VOWELS}
    for i, (start, length, _f) in enumerate(pattern):
        v = VOWELS[i % len(VOWELS)]
        ramp = min(0.04, length / 3)
        tracks[v] += [[round(start, 3), 0.0], [round(start + ramp, 3), 0.9],
                      [round(start + length - ramp, 3), 0.9], [round(start + length, 3), 0.0]]
    for v in VOWELS:
        tracks[v].append([round(seconds, 3), 0.0])
    return {"kind": "development-synthetic", "duration": seconds, "fps": 100, "tracks": tracks}


CLIPS = {
    "story_dev": (8.0, [(0.5 + i, 0.3, 440.0 + 40 * i) for i in range(7)]),
    "instruction": (2.0, [(0.3, 0.4, 660.0), (1.0, 0.4, 660.0)]),
    "encouragement": (0.8, [(0.05, 0.6, 880.0)]),
    # Question-based study (DEVELOPMENT_PLAN.md 2026-12-09): three question clips, k beeps for question k.
    **{f"question_{k}": (1.5, [(0.2 + 0.4 * i, 0.25, 520.0) for i in range(k)]) for k in (1, 2, 3)},
}


def build(out: Path = OUT) -> dict:
    out.mkdir(exist_ok=True)
    clips = {}
    for name, (secs, pattern) in CLIPS.items():
        data = pcm16_wav(tones(secs, pattern))
        f = f"{name}.wav"
        (out / f).write_bytes(data)
        track = (json.dumps(mouth_track(secs, pattern), separators=(",", ":")) + "\n").encode("utf-8")
        tf = f"{name}.track.json"
        (out / tf).write_bytes(track)
        clips[name] = {"file": f, "sha256": hashlib.sha256(data).hexdigest(), "duration_s": secs,
                       "sample_rate": RATE, "track": tf, "track_sha256": hashlib.sha256(track).hexdigest()}
    man = {"kind": "development-synthetic",
           "note": "Tones and synthetic mouth tracks, from tools/make_dev_stimuli.py. "
                   "Not study stimuli; never for participants.",
           "protocol": "question-v1",
           "clips": clips, "stories": {"*": "story_dev"},
           "questions": {"*": ["question_1", "question_2", "question_3"]},
           "instruction": "instruction", "encouragement": "encouragement"}
    (out / "manifest.json").write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8")
    return man


if __name__ == "__main__":
    build()
    print(f"wrote {OUT.relative_to(ROOT)}/")
    sys.exit(0)
