"""When each mora is heard in a rendered clip, for the Tanuki's lip-sync track.

The earlier track (lib/jp_lipsync.py `build` + lib/align.py `align`, from
08_avisspeech) spreads the reading's moras evenly over the speech and then
warps them towards the loudness envelope. Loudness says when the voice is on,
not which vowel is sounding, so the vowel shapes drifted: against VOICEVOX
Nemo's own phoneme timing, its dominant mouth shape matched the vowel being
spoken in only about a third of open-mouth frames, at any offset
(2026-12-05, validation/lipsync_timing.md).

Two better sources, used in this order:

1. The engine's own timing. VOICEVOX Nemo reports each mora's consonant and
   vowel length in its audio query, and synthesises exactly that (lengths are
   divided by the speed scale). The timeline is read from the query.
2. A timed reference. AivisSpeech reports no lengths (all zero). The same
   reading is synthesised by a Nemo voice from the AivisSpeech query's own
   accent phrases (/mora_data fills Nemo's lengths and pitch), so the
   reference has a known timeline and the same moras. The clip is aligned to
   the reference by dynamic time warping on MFCC features, and the reference
   timeline is carried through the warp. Three reference voices are used and
   the median taken per mora (voices.py REFERENCE_VOICES). Checked on Nemo
   clips, where the truth is known (validation/lipsync_timing.md).

Everything runs locally; nothing new is installed (numpy and scipy).
"""
from __future__ import annotations

import numpy as np
from scipy.fft import dct
from scipy.signal import resample_poly

HOP = 0.01                 # feature frame step, s
MAX_FRAMES = 6000          # 60 s per clip: the DTW cost matrix is frames^2
BILABIAL = {"m", "my", "b", "by", "p", "py"}
# Capital vowels are devoiced (VOICEVOX phonemes); the lips still take the shape.
VOWEL = {"a": "A", "i": "I", "u": "U", "e": "E", "o": "O", "A": "A", "I": "I", "U": "U", "E": "E", "O": "O"}
BLEND = 0.025


UPSPEAK_S = 0.15            # VOICEVOX's added rising mora at the end of a question


def timeline(query: dict, speed: float | None = None, upspeak: bool = True) -> list[dict]:
    """Moras with their start (t0), vowel onset (tv) and end (t1) in seconds from
    the start of the synthesised audio, from an audio query's lengths. Pauses are
    entries with vowel "pau".

    upspeak: as VOICEVOX synthesis does by default (enable_interrogative_upspeak), a
    phrase marked as a question whose last mora is voiced (pitch > 0) gets one more
    mora of UPSPEAK_S, repeating that vowel, before any pause. Without it every mora
    after a 「？」 was about 0.15 s late (R41-F01)."""
    speed = float(speed if speed is not None else query.get("speedScale", 1.0)) or 1.0
    t = float(query.get("prePhonemeLength", 0.1))
    out = []
    for phrase in query.get("accent_phrases", []):
        for m in phrase.get("moras", []):
            c = float(m.get("consonant_length") or 0)
            v = float(m.get("vowel_length") or 0)
            out.append({"text": m.get("text", ""), "consonant": m.get("consonant"), "vowel": m.get("vowel"),
                        "t0": t, "tv": t + c, "t1": t + c + v})
            t += c + v
        moras = phrase.get("moras", [])
        if upspeak and phrase.get("is_interrogative") and moras and float(moras[-1].get("pitch") or 0) > 0:
            out.append({"text": "ー", "consonant": None, "vowel": moras[-1].get("vowel"),
                        "t0": t, "tv": t, "t1": t + UPSPEAK_S})
            t += UPSPEAK_S
        p = phrase.get("pause_mora")
        if p:
            v = float(p.get("vowel_length") or 0)
            out.append({"text": "、", "consonant": None, "vowel": "pau", "t0": t, "tv": t, "t1": t + v})
            t += v
    for m in out:
        for k in ("t0", "tv", "t1"):
            m[k] /= speed
    return out


def has_timing(query: dict) -> bool:
    """True when the query carries real lengths (Nemo), not zeros (AivisSpeech)."""
    return sum(float(m.get("vowel_length") or 0) for p in query.get("accent_phrases", [])
               for m in p.get("moras", [])) > 0


# Mouth dynamics (2026-12-05, after the researcher found the motion odd on the iPad):
# - a consonant between vowels narrows the mouth (to CONSONANT_OPEN of the coming vowel's
#   shape, which it already starts to take), so each mora shows as one opening, as in
#   speech, instead of the mouth sliding from vowel to vowel; glides (y, w) and h do not;
# - a short vowel does not reach its full shape (undershoot): a vowel of FULL_S or longer
#   does, a very short one about SHORT_OPEN of it;
# - a devoiced vowel (capital, e.g. す in です) is only shaped, at DEVOICED_OPEN.
FULL_S = 0.12
SHORT_OPEN = 0.55
CONSONANT_OPEN = 0.4
DEVOICED_OPEN = 0.5
NO_NARROWING = {"y", "w", "h"}


def events(moras: list[dict], blend: float = BLEND) -> list[tuple]:
    """Timeline -> (time, viseme or None, weight) events, in the form lib/jp_lipsync.py
    `plan` makes: one vowel shape held through its vowel; lips together through a
    bilabial consonant; the mouth narrowed through other consonants; closed for
    pauses, っ and ん. See the dynamics above."""
    ev = [(0.0, None, 0.0)]
    for m in moras:
        v = m["vowel"]
        if v not in VOWEL:                       # pau, cl (っ), N (ん)
            ev += [(m["t0"], None, 0.0), (m["t1"], None, 0.0)]
            continue
        d = max(1e-3, m["t1"] - m["tv"])
        w = min(1.0, SHORT_OPEN + (1 - SHORT_OPEN) * d / FULL_S)
        if v.isupper():
            w *= DEVOICED_OPEN
        w = round(w, 3)
        shape = VOWEL[v]
        c = m.get("consonant")
        if c in BILABIAL:
            ev += [(m["t0"], None, 0.0), (m["tv"], None, 0.0)]
        elif c and c not in NO_NARROWING and m["tv"] - m["t0"] > 0.02:
            ev.append(((m["t0"] + m["tv"]) / 2, shape, round(w * CONSONANT_OPEN, 3)))
        ev += [(m["tv"] + min(blend, d * 0.3), shape, w), (m["t1"] - min(blend, d * 0.2), shape, w)]
    if moras:
        ev.append((moras[-1]["t1"] + 0.04, None, 0.0))
    ev.sort(key=lambda e: e[0])
    return ev


# --- alignment to a timed reference ------------------------------------------------------------

def features(x48: np.ndarray, rate: int = 48000) -> np.ndarray:
    """13 MFCCs (without c0) and their deltas every 10 ms, normalised per clip, so
    two voices saying the same thing can be compared frame by frame."""
    y = resample_poly(np.asarray(x48, dtype=np.float64), 1, rate // 16000)
    n, h = 400, 160
    y = np.r_[np.zeros(n // 2), y, np.zeros(n // 2)]
    frames = np.lib.stride_tricks.sliding_window_view(y, n)[::h] * np.hanning(n)
    power = np.abs(np.fft.rfft(frames, 512)) ** 2
    f = np.linspace(0, 8000, 257)
    mel = lambda hz: 2595 * np.log10(1 + hz / 700)          # noqa: E731
    imel = lambda m: 700 * (10 ** (m / 2595) - 1)            # noqa: E731
    pts = imel(np.linspace(mel(80), mel(7600), 42))
    bank = np.zeros((40, 257))
    for i in range(40):
        lo, c, hi = pts[i:i + 3]
        bank[i] = np.clip(np.minimum((f - lo) / (c - lo), (hi - f) / (hi - c)), 0, None)
    c = dct(np.log(power @ bank.T + 1e-8), norm="ortho", axis=1)[:, 1:14]
    c = (c - c.mean(0)) / (c.std(0) + 1e-6)
    return np.c_[c, 0.5 * np.gradient(c, axis=0)]


def dtw_path(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Minimum-cost monotonic path between feature sequences a and b (steps
    (1,1), (1,0), (0,1); Euclidean frame distance), as (i, j) pairs. The
    recurrence is evaluated one anti-diagonal at a time, so it stays in numpy."""
    n, m = len(a), len(b)
    if n == 0 or m == 0:
        raise ValueError("empty feature sequence")
    if n > MAX_FRAMES or m > MAX_FRAMES:
        raise ValueError(f"clip longer than {MAX_FRAMES * HOP:.0f} s")
    # |a-b|^2 = |a|^2 + |b|^2 - 2ab, in float32: two frames x frames matrices, not a
    # frames x frames x features one (R41-F03: 0.9 GB at 15 s before).
    a32, b32 = a.astype(np.float32), b.astype(np.float32)
    d = (a32 ** 2).sum(1)[:, None] + (b32 ** 2).sum(1)[None, :] - 2 * a32 @ b32.T
    d = np.sqrt(np.maximum(d, 0, out=d), out=d)
    cost = np.full((n + 1, m + 1), np.inf, dtype=np.float32)
    cost[0, 0] = 0
    for k in range(2, n + m + 1):                 # k = i + j over 1-based cells
        i = np.arange(max(1, k - m), min(n, k - 1) + 1)
        j = k - i
        best = np.minimum(np.minimum(cost[i - 1, j - 1], cost[i - 1, j]), cost[i, j - 1])
        cost[i, j] = d[i - 1, j - 1] + best
    i, j, path = n, m, []
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        step = np.argmin((cost[i - 1, j - 1], cost[i - 1, j], cost[i, j - 1]))
        if step == 0:
            i, j = i - 1, j - 1
        elif step == 1:
            i -= 1
        else:
            j -= 1
    return np.asarray(path[::-1])


def carry(moras: list[dict], ref48: np.ndarray, x48: np.ndarray) -> list[dict]:
    """The reference's timeline, carried onto clip x48 through the alignment of the
    two waveforms."""
    path = dtw_path(features(x48), features(ref48))
    t_clip = path[:, 0] * HOP
    t_ref = path[:, 1] * HOP
    # Several clip frames can map to one reference frame: use the midpoint of the run.
    uniq, first = np.unique(t_ref, return_index=True)
    last = np.r_[first[1:] - 1, len(t_ref) - 1]
    mid = (t_clip[first] + t_clip[last]) / 2
    warp = lambda t: float(np.interp(t, uniq, mid))           # noqa: E731
    # The path is monotonic, so the warp is non-decreasing and the moras stay in order.
    return [{**m, "t0": warp(m["t0"]), "tv": warp(m["tv"]), "t1": warp(m["t1"])} for m in moras]


def median_timeline(timelines: list[list[dict]]) -> list[dict]:
    """Per mora, the median of each time over several carried timelines of the same
    reading (one per reference voice): one reference that aligns badly is outvoted."""
    if not timelines:
        raise ValueError("no timelines")
    if len({len(t) for t in timelines}) != 1:
        raise ValueError("timelines of different readings")
    out = []
    for k, m in enumerate(timelines[0]):
        t = {f: float(np.median([tl[k][f] for tl in timelines])) for f in ("t0", "tv", "t1")}
        t["tv"] = min(max(t["tv"], t["t0"]), t["t1"])
        out.append({**m, **t})
    return out
