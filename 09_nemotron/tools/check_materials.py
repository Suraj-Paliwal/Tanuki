"""Screen the rendered story clips before they are frozen (STORY_COMPLETION_AND_EVALUATION_DRAFT.md, step 2).

    python tools/check_materials.py [--study stimuli/study] [--csv out.csv]
    python tools/check_materials.py --review-sheet review.csv   # blank language-review sheet

For each story: characters (no whitespace), sentences, clip duration, speech length (first
to last speech), leading and trailing silence, peak level and clipped samples. A main story
whose clip duration is more than 15% above or below the main-story median duration is
flagged for review, as the draft says; the speech length is shown beside it. That threshold is the
draft's own screening proposal, not a validated cutoff: a flag means "listen and look at
the wording", never "time-stretch the clip" and never "exclude".

Each story's three question clips (question-based study, DEVELOPMENT_PLAN.md 2026-12-09) get
the same per-clip checks as rows <story>_Q1..Q3 (role "question"); they are not part of the
story-duration median.

Also says when the clips were rendered from a different texts.json than the current one.
Reads only; writes a CSV only where told to.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "stimuli" / "source" / "texts.json"
STUDY = ROOT / "stimuli" / "study"
FLAG_FRACTION = 0.15
CLIP_LEVEL = 32767
COLUMNS = ["story_id", "role", "review", "characters", "sentences", "duration_s", "speech_s",
           "leading_silence_s", "trailing_silence_s", "peak_dbfs", "clipped_samples", "duration_vs_median", "flag"]
REVIEW_COLUMNS = ["story_id", "text_version", "reviewer", "naturalness_1to5", "word_familiarity_1to5",
                  "event_clarity_1to5", "emotional_comfort_1to5", "ambiguous_unit_ids", "suggested_wording",
                  "decision", "rationale"]


def characters(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def sentences(text: str) -> int:
    return sum(text.count(m) for m in "。.!?！？") or (1 if text.strip() else 0)


def wav_peak(path: Path) -> tuple[float | None, int]:
    """(peak dBFS, samples at full scale) of a 16-bit PCM file."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            return None, 0
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.int32)
    if not len(x):
        return None, 0
    peak = int(np.max(np.abs(x)))
    clipped = int(np.sum(np.abs(x) >= CLIP_LEVEL))
    return (20 * np.log10(peak / 32768) if peak else float("-inf")), clipped


def screen(texts: dict, manifest: dict | None, study: Path | None) -> dict:
    """Rows per story, and problems that stop the screen from meaning anything."""
    problems, rows = [], []
    stories = texts.get("stories", {})
    clips = (manifest or {}).get("clips", {})
    items = []
    for sid, st in stories.items():
        items.append((sid, st.get("role"), st.get("review", ""), st.get("text") or ""))
        qs = st.get("questions")
        if texts.get("protocol") == "question-v1" and (not isinstance(qs, list) or len(qs) != 3):
            problems.append(f"{sid}: needs three questions (question-v1)")
        for k, q in enumerate(qs or [], 1):
            items.append((f"{sid}_Q{k}", "question", (texts.get("questions_design") or {}).get("status", ""), q or ""))
    for sid, role, review, text in items:
        row = {"story_id": sid, "role": role, "review": review,
               "characters": characters(text), "sentences": sentences(text)}
        c = clips.get(sid)
        if c is None:
            row["flag"] = "no rendered clip" if manifest is not None else ""
        else:
            if c.get("text") != text:
                row["flag"] = "clip text differs from texts.json: render again"
            # The manifest records the speech span as [start, end] seconds in the clip (voices.py; R55-F01).
            dur, span = c.get("duration_s"), c.get("speech_span_s")
            if isinstance(span, (list, tuple)) and len(span) == 2 and all(isinstance(x, (int, float)) for x in span):
                start, end = span
                row.update(speech_s=round(end - start, 3), leading_silence_s=round(start, 3),
                           trailing_silence_s=round(dur - end, 3) if isinstance(dur, (int, float)) else None)
            elif span is not None:
                row["flag"] = (row.get("flag", "") + "; " if row.get("flag") else "") + \
                    "speech span not recorded as [start, end]: render again"
            row["duration_s"] = dur
            if study is not None and (study / c.get("file", "")).is_file():
                peak, clipped = wav_peak(study / c["file"])
                row.update(peak_dbfs=None if peak is None else round(peak, 2), clipped_samples=clipped)
                if clipped:
                    row["flag"] = (row.get("flag", "") + "; " if row.get("flag") else "") + f"{clipped} clipped samples"
        rows.append(row)
    main = [r for r in rows if r["role"] == "main" and isinstance(r.get("duration_s"), (int, float))]
    median = statistics.median([r["duration_s"] for r in main]) if main else None
    for r in main:
        rel = r["duration_s"] / median - 1
        r["duration_vs_median"] = f"{rel:+.1%}"
        if abs(rel) > FLAG_FRACTION:
            r["flag"] = (r.get("flag", "") + "; " if r.get("flag") else "") + \
                f"duration {rel:+.0%} from the main-story median: listen and review the wording"
    return {"rows": rows, "median_duration_s": median, "problems": problems}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--study", type=Path, default=STUDY)
    ap.add_argument("--texts", type=Path, default=TEXTS)
    ap.add_argument("--csv", type=Path, help="write the screen as CSV here (outside Git for study data)")
    ap.add_argument("--review-sheet", type=Path, help="write a blank language-review sheet (one row per story) and stop")
    args = ap.parse_args(argv)
    texts_bytes = args.texts.read_bytes()
    texts = json.loads(texts_bytes)
    if args.review_sheet:
        try:
            f = open(args.review_sheet, "x", encoding="utf-8-sig", newline="")      # never overwrites (R55-F13)
        except FileExistsError:
            raise SystemExit(f"{args.review_sheet} exists; not overwritten")
        with f:
            w = csv.DictWriter(f, REVIEW_COLUMNS)
            w.writeheader()
            for sid, st in texts["stories"].items():
                w.writerow({"story_id": sid, "text_version": hashlib.sha256((st.get("text") or "").encode()).hexdigest()[:12]})
        print(f"written: {args.review_sheet}. Each reviewer fills their own copy before any discussion; "
              "the ratings are not summed into a scale.")
        return 0
    mpath = args.study / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.is_file() else None
    if manifest is None:
        print(f"no rendered clips in {args.study}: text measures only")
    elif manifest.get("texts_sha256") != hashlib.sha256(texts_bytes).hexdigest():
        print("NOTE: the clips were rendered from a different texts.json; per-story text checks below say which differ")
    res = screen(texts, manifest, args.study if manifest else None)
    if res["median_duration_s"]:
        print(f"main-story median duration: {res['median_duration_s']:.2f} s; flag beyond ±{FLAG_FRACTION:.0%} "
              "(draft screening proposal, not a validated cutoff)")
    for r in res["rows"]:
        print("  ".join(f"{k}={r[k]}" for k in COLUMNS if r.get(k) not in (None, "")))
    if args.csv:
        try:
            f = open(args.csv, "x", encoding="utf-8-sig", newline="")
        except FileExistsError:
            raise SystemExit(f"{args.csv} exists; not overwritten")
        with f:
            w = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(res["rows"])
        print(f"written: {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
