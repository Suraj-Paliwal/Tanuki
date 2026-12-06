"""Default speeds that give every audition voice the same speaking rate (M2).

    python tools/match_speaking_rate.py [--reference morioki/ノーマル@0.9] [--write]

The researcher judged morioki at 0.9× the best pace on the iPad (2026-12-06). Each
installed voice/style reads the two fixed scripts (recall instruction and encouragement)
through its engine; its articulation rate is the morae spoken per second of speaking time
(pauses of 0.2 s or more left out, since voices pause differently). The speed that brings
it to the reference rate is found and checked by measuring again at that speed.

With --write the speeds go to config/voice_speeds.json, which voices.catalog reads as each
row's default preview speed (an explicit speed in voices.REQUESTED still wins). Needs both
engines running. Local only; writes nothing else.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import voices  # noqa: E402

OUT = ROOT / "config" / "voice_speeds.json"
TEXTS = ROOT / "stimuli" / "source" / "texts.json"
MIN_PAUSE_S = 0.2


def morae(query: dict) -> int:
    return sum(len(p.get("moras", [])) for p in query.get("accent_phrases", []))


def speaking_time(x48: np.ndarray) -> float:
    """Seconds between the first and last speech frame, less silences of MIN_PAUSE_S or more."""
    db = voices.frame_db(voices.resample(x48, voices.RATE, 16000))
    voiced = db > -40
    idx = np.flatnonzero(voiced)
    if not len(idx):
        return 0.0
    v = voiced[idx[0]: idx[-1] + 1]
    total = len(v) * voices.HOP
    run = 0
    for f in np.r_[v, True]:
        if not f:
            run += 1
        else:
            if run * voices.HOP >= MIN_PAUSE_S:
                total -= run * voices.HOP
            run = 0
    return total


def rate(engine: voices.Engine, style_id: int, texts: list[str], speed: float) -> float:
    n, t = 0, 0.0
    for text in texts:
        q = engine.request("/audio_query", {"speaker": style_id, "text": text}, post=True)
        q["speedScale"] = speed
        x, r = voices.decode_wav(engine.request("/synthesis", {"speaker": style_id}, body=q, post=True))
        n += morae(q)
        t += speaking_time(voices.resample(x, r))
    return n / t


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reference", default="morioki/ノーマル@0.9")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    ref_name, _, ref_speed = args.reference.partition("@")
    ref_voice, _, ref_style = ref_name.partition("/")
    scripts = json.loads(TEXTS.read_text(encoding="utf-8"))["scripts"]
    texts = [scripts["instruction"], scripts["encouragement"]]
    engines = {k: voices.Engine(k) for k in voices.ENGINES}
    infos = {k: e.info() for k, e in engines.items()}
    rows = [r for r in voices.catalog(infos) if r.get("installed")]
    ref = next((r for r in rows if voices.norm(r["voice"]).startswith(voices.norm(ref_voice))
                and voices.norm(r["style"]) == voices.norm(ref_style)), None)
    if ref is None:
        raise SystemExit(f"reference {args.reference} is not installed")
    target = rate(engines[ref["engine"]], ref["style_id"], texts, float(ref_speed))
    print(f"reference {ref['voice']} / {ref['style']} at {float(ref_speed):.2f}x: {target:.2f} morae/s")
    out = {}
    lo, hi = voices.SPEED_RANGE
    for r in rows:
        eng = engines[r["engine"]]
        r1 = rate(eng, r["style_id"], texts, 1.0)
        speed = min(hi, max(lo, target / r1))
        got = rate(eng, r["style_id"], texts, speed)               # check, and refine once
        speed = min(hi, max(lo, speed * target / got))
        speed = round(speed * 20) / 20                              # to 0.05
        final = rate(eng, r["style_id"], texts, speed)
        key = f"{r['engine']}/{r['voice']}/{r['style']}"
        out[key] = {"speed": speed, "rate_at_1": round(r1, 2), "rate_at_speed": round(final, 2)}
        print(f"{key:48s} at 1.0x {r1:5.2f}/s -> {speed:.2f}x gives {final:5.2f}/s", flush=True)
    if args.write:
        doc = {"$comment": ["Default preview speeds that match every voice's articulation rate (morae per second of",
                            "speaking time, pauses of 0.2 s or more excluded) on the two fixed scripts to the reference.",
                            "Written by tools/match_speaking_rate.py; read by voices.catalog. A proposal for listening,",
                            "not a research decision: the researcher chooses the study voice and speed."],
               "reference": {"voice": ref["voice"], "style": ref["style"], "speed": float(ref_speed),
                             "rate_morae_per_s": round(target, 2)},
               "engines": {k: (i.get("version") if i.get("available") else None) for k, i in infos.items()},
               "speeds": out}
        OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"written: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
