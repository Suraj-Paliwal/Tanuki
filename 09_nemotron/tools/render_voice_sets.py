"""Render the 42 study clips (10 stories, 30 questions, instruction, encouragement) for every installed voice at its rate-matched speed.

    python tools/render_voice_sets.py [--only <engine>-<style_id> ...] [--skip-existing]

The researcher wants every audition voice kept available as a session option (2026-12-07),
each at its optimal speed: the default from config/voice_speeds.json (matched to morioki at
0.9x, tools/match_speaking_rate.py). Each voice/style becomes one complete set:

    stimuli/voices/<engine>-<style_id>/   manifest.json + 42 WAV + 42 lip-sync tracks

rendered exactly as the Voice Preview renders stimuli/study (voice_lab.render_study: phoneme-
timed mouths, verified tracks, written to a new folder and swapped in whole). The experiment
server offers every set whose files check out; the session fixes one. Needs both engines
running (AivisSpeech voices are timed against VOICEVOX Nemo). The story texts are drafts
(decisions.md D13), so every set is kind "study-draft" until approved (tools/approve_stimuli.py).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import voices  # noqa: E402
import voice_lab  # noqa: E402

OUT = ROOT / "stimuli" / "voices"
# The set a render replaces is archived first by voice_lab.render_study (stimulus_archive):
# stimuli/voices/_archive/<set>/, outside Git; never deleted.


def slug(row: dict) -> str:
    return f"{row['engine']}-{row['style_id']}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--speed", type=float, help="with --only: a speed other than the rate-matched one (recorded in the manifest)")
    ap.add_argument("--reason", default="the matched speed failed the lip-sync track check",
                    help="with --speed: why the speed differs (recorded in the manifest)")
    args = ap.parse_args(argv)
    # Voice names are Japanese: a console or pipe in another encoding must not turn a finished
    # render into a reported failure (2026-12-09: every progress line failed under cp1252).
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if args.speed and not args.only:
        raise SystemExit("--speed needs --only: every other voice keeps its rate-matched speed")   # R59-F07
    texts = voice_lab.load_texts()
    missing = voice_lab.missing_texts(texts)
    if missing:
        raise SystemExit(f"story text missing for {', '.join(missing)}")
    engines = {k: voices.Engine(k) for k in voices.ENGINES}
    infos = {k: e.info() for k, e in engines.items()}
    if not all(i.get("available") for i in infos.values()):
        raise SystemExit("both engines must be running (AivisSpeech and VOICEVOX Nemo)")
    rows = [r for r in voices.catalog(infos) if r.get("installed")]
    OUT.mkdir(parents=True, exist_ok=True)
    done, failed = [], []
    for r in rows:
        key = slug(r)
        if args.only and key not in args.only:
            continue
        out = OUT / key
        if args.skip_existing and (out / "manifest.json").is_file():
            print(f"{key}: exists, skipped", flush=True)
            continue
        t0 = time.time()
        try:
            speed = args.speed if (args.speed and args.only) else r["speed"]
            man = voice_lab.render_study(engines[r["engine"]], r, speed, texts, out)
            if speed != r["speed"]:
                man["speed_note"] = (f"rendered at {speed:.2f}x instead of the rate-matched {r['speed']:.2f}x "
                                     f"because {args.reason}")
                (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            done.append(key)
            print(f"{key}: {r['voice']} / {r['style']} at {speed:.2f}x, {len(man['clips'])} clips, "
                  f"{time.time() - t0:.0f} s", flush=True)
        except Exception as e:                       # one voice failing never stops the others
            failed.append((key, str(e)[:300]))
            print(f"{key}: FAILED {e}", flush=True)
    print(json.dumps({"rendered": done, "failed": failed}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
