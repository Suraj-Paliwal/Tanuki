"""How well each lip-sync timing method finds the vowels, on clips whose timing is known.

VOICEVOX Nemo synthesises exactly the mora lengths in its audio query, so a Nemo
clip has a true timeline. For Nemo voices that are not among the reference voices
(voices.REFERENCE_VOICES), this script builds the clip's track three ways and
compares each with the track built from the true timeline:

  old        moras spread evenly and warped to the loudness (08_avisspeech)
  reference  the reference voices' timelines carried onto the clip (median of three),
             as used for AivisSpeech voices, with the clip's own lengths hidden
  engine     the clip's own lengths (what a Nemo voice gets)

Reported per clip: the share of frames, where either track has the mouth open, in
which both show the same vowel (shape agreement); and for `reference`, the error of
each vowel onset (median and 90th percentile, ms).

Needs VOICEVOX Nemo running at 127.0.0.1:50121. Local only; writes nothing.
    python tools/check_lipsync_timing.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import lipsync_timing as lt  # noqa: E402
import voices  # noqa: E402
from jp_lipsync import tracks, VISEMES  # noqa: E402

TARGETS = ["女声2", "女声5", "女声6", "男声1", "男声3"]
SPEEDS = [1.0, 0.9]


def shapes(track_tracks: dict, duration: float) -> np.ndarray:
    t = np.arange(0, duration, 0.01)
    m = np.stack([np.interp(t, *np.asarray(track_tracks[v]).T) for v in VISEMES])
    return np.where(m.max(0) > 0.3, m.argmax(0), -1)


def agreement(a: np.ndarray, b: np.ndarray) -> float:
    either = (a >= 0) | (b >= 0)
    return float((a[either] == b[either]).mean())


def hide_lengths(q: dict) -> dict:
    out = json.loads(json.dumps(q))
    for p in out["accent_phrases"]:
        for m in p["moras"]:
            m["vowel_length"] = 0.0
            if m.get("consonant"):
                m["consonant_length"] = 0.0
        if p.get("pause_mora"):
            p["pause_mora"]["vowel_length"] = 0.0
    return out


def main() -> int:
    nemo = voices.Engine("nemo")
    speakers = {sp["name"]: sp["styles"][0]["id"] for sp in nemo.request("/speakers")}
    texts = json.loads((ROOT / "stimuli" / "source" / "texts.json").read_text(encoding="utf-8"))
    lines = [("instruction", texts["scripts"]["instruction"]), ("encouragement", texts["scripts"]["encouragement"])]
    lines += [(k, v["text"]) for k, v in texts["stories"].items() if v and v.get("text")][:2]
    # A question: Nemo adds a rising mora at 「？」 (R41-F01); no study text has one yet.
    lines.append(("question", "ほかに覚えていることはありますか？どんなことでも大丈夫ですよ？"))
    rows = []
    for voice in TARGETS:
        for key, text in lines:
            for speed in SPEEDS:
                sid = speakers[voice]
                q = nemo.request("/audio_query", {"speaker": sid, "text": text}, post=True)
                q["speedScale"] = speed
                x, rate = voices.decode_wav(nemo.request("/synthesis", {"speaker": sid}, body=q, post=True))
                x, _ = voices.normalise(voices.resample(x, rate))
                dur = len(x) / voices.RATE
                truth_tl = lt.timeline(q)
                truth = shapes(tracks(lt.events(truth_tl)), dur)
                hidden = hide_lengths(q)
                old, _, _ = voices.make_track(x, hidden, None)
                refs = voices.nemo_references(hidden, nemo)
                ref, _, _ = voices.make_track(x, hidden, refs)
                eng, _, _ = voices.make_track(x, q)
                carried = lt.median_timeline([lt.carry(r["moras"], r["x48"], x) for r in refs])
                err = np.abs([c["tv"] - t["tv"] for c, t in zip(carried, truth_tl) if t["vowel"] in lt.VOWEL]) * 1000
                row = {"voice": voice, "line": key, "speed": speed,
                       "old": agreement(shapes(old["tracks"], dur), truth),
                       "reference": agreement(shapes(ref["tracks"], dur), truth),
                       "engine": agreement(shapes(eng["tracks"], dur), truth),
                       "onset_err_ms_median": float(np.median(err)), "onset_err_ms_p90": float(np.quantile(err, 0.9))}
                rows.append(row)
                print(f"{voice} {key:13s} x{speed:.1f}  old {row['old']:.2f}  reference {row['reference']:.2f}  "
                      f"engine {row['engine']:.2f}  onset error {row['onset_err_ms_median']:.0f} / "
                      f"{row['onset_err_ms_p90']:.0f} ms", flush=True)
    col = lambda k: np.array([r[k] for r in rows])          # noqa: E731
    print(f"\n{len(rows)} clips. Shape agreement, median (min-max): "
          + ", ".join(f"{k} {np.median(col(k)):.2f} ({col(k).min():.2f}-{col(k).max():.2f})" for k in ("old", "reference", "engine")))
    print(f"Reference onset error: median of clip medians {np.median(col('onset_err_ms_median')):.0f} ms, "
          f"median of clip p90s {np.median(col('onset_err_ms_p90')):.0f} ms, worst p90 {col('onset_err_ms_p90').max():.0f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
