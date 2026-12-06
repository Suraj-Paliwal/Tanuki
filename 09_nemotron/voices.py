"""Voices for the study's stimuli (M2): local engines, the audition list,
synthesis at a common loudness, and the Tanuki's lip-sync track.

Local engines only (goal.md section 5); nothing leaves this computer:

    AivisSpeech     http://127.0.0.1:10101
    VOICEVOX Nemo   http://127.0.0.1:50121   (VOICEVOX-compatible API)

Voice and style IDs are read from each running engine's /speakers; a voice
the researcher asked for that is not installed is listed as such and cannot
be previewed. Nemo being absent does not affect AivisSpeech.

Every clip, whatever the engine, is resampled to 48 kHz mono and scaled to the
same speech loudness (LOUDNESS_DBFS over the voiced frames, peak at most
PEAK_DBFS), so comparisons and study playback use one volume.

The lip-sync track follows the engine's own reading of the text (its moras,
including dictionary readings), timed by lipsync_timing.py: from the engine's
phoneme lengths (Nemo, `engine-phoneme-timing`), or carried from three timed
Nemo reference voices onto the clip (AivisSpeech, `reference-aligned`). Without
either, the older estimate from 08_avisspeech/server.py is used and labelled
`audio-aligned-estimate` (lib/ holds unchanged copies of 08_avisspeech/lib/
jp_kana.py, jp_lipsync.py and align.py); study renders refuse it.
`verify_track` checks a track against the file it belongs to.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "lib"))

from jp_kana import to_hiragana  # noqa: E402
from jp_lipsync import build, tracks, VISEMES  # noqa: E402
from align import frame_db, envelope_from_db, align, HOP  # noqa: E402
import lipsync_timing as lt  # noqa: E402

RATE = 48000
LOUDNESS_DBFS = -20.0       # mean power of the voiced frames
PEAK_DBFS = -1.0

ENGINES = {
    "aivisspeech": {"label": "AivisSpeech", "base": "http://127.0.0.1:10101"},
    "nemo": {"label": "VOICEVOX Nemo", "base": "http://127.0.0.1:50121"},
}

# The audition list, in the researcher's order (morioki and fumifumi first).
# styles: names to expose, in order; "*" adds every other installed style.
# speed: the default preview speed (Mao · おちつき stays at 0.90×, the
# existing comparison).
REQUESTED = [
    {"engine": "aivisspeech", "voice": "morioki", "styles": ["ノーマル"]},
    {"engine": "aivisspeech", "voice": "fumifumi", "styles": ["ノーマル"]},
    {"engine": "aivisspeech", "voice": "みちのくあいり", "styles": ["標準"]},
    {"engine": "aivisspeech", "voice": "阿井田 茂", "styles": ["ノーマル", "Calm"]},
    {"engine": "aivisspeech", "voice": "まお", "label": "まお (Mao)", "styles": ["おちつき", "ノーマル", "*"],
     "speed": {"おちつき": 0.90}},
    {"engine": "aivisspeech", "voice": "コハク", "label": "コハク (Kohaku)", "styles": ["ノーマル", "*"]},
    {"engine": "aivisspeech", "voice": "らせつん", "styles": ["標準", "標準２"]},
    {"engine": "nemo", "voice": "女声3", "styles": ["ノーマル"]},
    {"engine": "nemo", "voice": "男声2", "styles": ["ノーマル"]},
]


class EngineError(RuntimeError):
    pass


def norm(name: str) -> str:
    """Compare names ignoring width, case and spaces (阿井田 茂 = 阿井田茂)."""
    return "".join(unicodedata.normalize("NFKC", name or "").lower().split())


class Engine:
    def __init__(self, key: str, base: str | None = None, timeout: float = 180):
        self.key, self.label = key, ENGINES[key]["label"]
        self.base = base or ENGINES[key]["base"]
        self.timeout = timeout

    def request(self, endpoint, params=None, body=None, post=False, timeout=None):
        url = self.base + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
        data = json.dumps(body).encode() if body is not None else (b"" if post else None)
        req = urllib.request.Request(url, data=data, method="POST" if post else "GET",
                                     headers={"Content-Type": "application/json"} if body is not None else {})
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                raw = r.read()
        except (urllib.error.URLError, OSError) as e:
            raise EngineError(f"{self.label} is not reachable at {self.base}: {e}") from e
        return raw if endpoint == "/synthesis" else json.loads(raw)

    def info(self) -> dict:
        """Version and installed voices, or `available: False`."""
        try:
            version = self.request("/version", timeout=3)
            speakers = self.request("/speakers", timeout=10)
        except EngineError as e:
            return {"engine": self.key, "label": self.label, "available": False, "error": str(e)}
        models = {}
        if self.key == "aivisspeech":
            try:
                for uuid, m in self.request("/aivm_models", timeout=10).items():
                    man = m.get("manifest", {}) if isinstance(m, dict) else {}
                    for sp in man.get("speakers", []):
                        models[sp.get("uuid")] = {"model_uuid": uuid, "model_name": man.get("name"),
                                                  "model_version": man.get("version")}
            except (EngineError, AttributeError, ValueError):
                pass
        return {"engine": self.key, "label": self.label, "available": True, "version": version,
                "speakers": speakers, "models": models}


VOICE_SPEEDS = ROOT / "config" / "voice_speeds.json"


def default_speeds(path: Path = VOICE_SPEEDS) -> dict:
    """{"engine/voice/style": speed} matched to the reference speaking rate
    (tools/match_speaking_rate.py), or {} when there is no such file."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return {k: float(v["speed"]) for k, v in doc.get("speeds", {}).items()
                if SPEED_RANGE[0] <= float(v["speed"]) <= SPEED_RANGE[1]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def catalog(infos: dict[str, dict], speeds: dict | None = None) -> list[dict]:
    """The audition list against what is installed: one row per voice/style. Each row's
    default speed: an explicit one in REQUESTED, else the rate-matched one, else 1.0."""
    speeds = default_speeds() if speeds is None else speeds
    nspeeds = {norm(k): v for k, v in speeds.items()}
    rows = []
    for req in REQUESTED:
        info = infos.get(req["engine"], {})
        label = req.get("label", req["voice"])
        base = {"engine": req["engine"], "engine_label": ENGINES[req["engine"]]["label"],
                "voice": label, "engine_version": info.get("version")}
        if not info.get("available"):
            for st in [s for s in req["styles"] if s != "*"]:
                rows.append({**base, "style": st, "installed": False, "reason": "Engine not running or not installed"})
            continue
        sp = next((s for s in info["speakers"] if norm(s["name"]) == norm(req["voice"])), None)
        if sp is None:
            for st in [s for s in req["styles"] if s != "*"]:
                rows.append({**base, "style": st, "installed": False, "reason": "Model not installed"})
            continue
        model = info.get("models", {}).get(sp.get("speaker_uuid"), {})
        wanted, seen = [], set()
        for st in req["styles"]:
            if st == "*":
                wanted += [s["name"] for s in sp["styles"] if s["name"] not in seen]
            else:
                wanted.append(st)
            seen.update(wanted)
        for st in wanted:
            style = next((s for s in sp["styles"] if norm(s["name"]) == norm(st)), None)
            row = {**base, "style": st, "speaker_name": sp["name"], "speaker_uuid": sp.get("speaker_uuid"),
                   "speaker_version": sp.get("version"), **model,
                   # The file is keyed by the installed style name; matched across width and spaces (R55-F13).
                   "speed": req.get("speed", {}).get(st, nspeeds.get(norm(f"{req['engine']}/{label}/{st}"), 1.0))}
            if style is None:
                rows.append({**row, "installed": False, "reason": "Style not installed"})
            else:
                rows.append({**row, "installed": True, "style": style["name"], "style_id": style["id"]})
    return rows


# --- audio ------------------------------------------------------------------------------

def decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data), "rb") as w:
        rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if width not in (2, 4) or not n:
        raise ValueError("unsupported or empty WAV from the engine")
    x = np.frombuffer(raw, dtype={2: "<i2", 4: "<i4"}[width]).astype(np.float64) / (2 ** (width * 8 - 1))
    return x.reshape(-1, ch).mean(axis=1), rate


def resample(x: np.ndarray, rate: int, to: int = RATE) -> np.ndarray:
    if rate == to:
        return x
    from scipy.signal import resample_poly
    g = math.gcd(rate, to)
    return resample_poly(x, to // g, rate // g)


def loudness(x: np.ndarray, rate: int = RATE) -> float:
    """Mean power (dBFS) of 25 ms frames within 30 dB of the loudest one."""
    n = int(0.025 * rate)
    frames = x[: len(x) // n * n].reshape(-1, n)
    p = (frames ** 2).mean(axis=1) + 1e-20
    db = 10 * np.log10(p)
    voiced = p[db > db.max() - 30]
    return float(10 * np.log10(voiced.mean()))


def normalise(x: np.ndarray) -> tuple[np.ndarray, float]:
    gain_db = LOUDNESS_DBFS - loudness(x)
    peak = 20 * math.log10(max(np.abs(x).max(), 1e-12))
    gain_db = min(gain_db, PEAK_DBFS - peak)
    return x * 10 ** (gain_db / 20), gain_db


def pcm16(x: np.ndarray, rate: int = RATE) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes())
    return b.getvalue()


# --- lip-sync track (08_avisspeech/server.py make_track, on the final waveform) ----------------

def query_reading(query: dict) -> str:
    parts = []
    for phrase in query.get("accent_phrases", []):
        for mora in phrase.get("moras", []):
            parts.append("、" if mora.get("vowel") == "pau" else mora.get("text", ""))
        if phrase.get("pause_mora"):
            parts.append("、")
    reading = to_hiragana("".join(parts))
    if not reading.strip("、 。！？!?"):
        raise ValueError("the engine returned no pronounceable Japanese reading")
    return reading


# The Nemo voices whose timed readings are the references for voices that report no
# timing (lipsync_timing.py). Fixed, so every AivisSpeech clip is aligned the same way.
# Three voices, and the median of the three carried timelines: on Nemo clips with known
# timing the median matched or beat the best single reference (validation/lipsync_timing.md).
REFERENCE_VOICES = (("女声1", "ノーマル"), ("男声2", "ノーマル"), ("女声3", "ノーマル"))
# Where the references are synthesised; None turns reference alignment off (the tests do,
# so they never reach a running engine).
REFERENCE_ENGINE = lambda: Engine("nemo")  # noqa: E731


def nemo_references(query: dict, nemo: "Engine | None" = None) -> list[dict]:
    """The clip's reading synthesised by each reference Nemo voice from the query's own
    accent phrases, with its timeline: [{"x48", "moras", "voice", "style_id"}]."""
    nemo = nemo or Engine("nemo")
    speakers = nemo.request("/speakers", timeout=10)
    out = []
    for voice, style in REFERENCE_VOICES:
        sid = None
        for sp in speakers:
            if norm(sp.get("name")) == norm(voice):
                styles = sp.get("styles", [])
                pick = [st for st in styles if norm(st.get("name")) == norm(style)] or styles
                sid = pick[0]["id"] if pick else None
        if sid is None:
            raise EngineError(f"the reference voice {voice} is not installed in VOICEVOX Nemo")
        phrases = nemo.request("/mora_data", {"speaker": sid}, body=query["accent_phrases"], post=True)
        ref = {"accent_phrases": phrases, "speedScale": float(query.get("speedScale", 1.0)), "pitchScale": 0.0,
               "intonationScale": 1.0, "volumeScale": 1.0, "prePhonemeLength": 0.1, "postPhonemeLength": 0.1,
               "outputSamplingRate": 24000, "outputStereo": False}
        x, rate = decode_wav(nemo.request("/synthesis", {"speaker": sid}, body=ref, post=True))
        out.append({"x48": resample(x, rate), "moras": lt.timeline(ref), "voice": f"{voice}/{style}", "style_id": sid})
    return out


def make_track(x48: np.ndarray, query: dict, references: list[dict] | None = None) -> tuple[dict, str, list]:
    """The clip's lip-sync track. Timing source, best first: the engine's own phoneme
    lengths (Nemo); the reference voices' timelines carried onto this clip, median per
    mora (AivisSpeech, with `references` from nemo_references); else the older estimate, moras spread evenly
    and warped to the loudness (08_avisspeech). The source is recorded as `timing`."""
    duration = len(x48) / RATE
    s16 = resample(x48, RATE, 16000)
    db = frame_db(s16)
    active = np.flatnonzero(db > -40)
    if not len(active):
        raise ValueError("silent audio")
    start = max(0, float(active[0]) * HOP - 0.03)
    end = min(duration, float(active[-1]) * HOP + 0.055)
    reading = query_reading(query)
    if lt.has_timing(query) or references:
        if lt.has_timing(query):
            moras, source = lt.timeline(query), "engine-phoneme-timing"
        else:
            moras = lt.median_timeline([lt.carry(r["moras"], r["x48"], x48) for r in references])
            source = "reference-aligned"
        track = {"text": reading, "fps": 30, "visemes": VISEMES, "tracks": tracks(lt.events(moras)),
                 "moras": [m["text"] for m in moras]}
        for keys in track["tracks"].values():
            for key in keys:
                key[0] = round(min(max(key[0], 0.0), duration), 4)
            if keys[0][0] > 0:
                keys.insert(0, [0.0, 0.0])
            keys.append([round(duration, 4), 0.0])
        track["duration"] = round(duration, 4)
        if source == "reference-aligned":
            track["references"] = [{"engine": "nemo", "voice": r["voice"], "style_id": r["style_id"]} for r in references]
    else:
        track = build(reading, total=end - start, blink=False, fps=30)
        for keys in track["tracks"].values():
            for key in keys:
                key[0] = round(key[0] + start, 4)
            keys.insert(0, [0.0, 0.0])
            keys.append([round(duration, 4), 0.0])
        track["duration"] = round(duration, 4)
        track, report = align(track, env=envelope_from_db(db), band=0.18)
        track["align"] = report
        source = "audio-aligned-estimate"
    times = np.unique(np.r_[np.arange(0, duration, HOP), duration])
    gate = np.interp(times, np.arange(len(db)) * HOP + 0.0125, np.clip((db + 42) / 18, 0, 1), left=0, right=0)
    gate[(times < start) | (times > end)] = 0
    for name in VISEMES:
        keys = np.asarray(track["tracks"][name])
        weights = np.interp(times, keys[:, 0], keys[:, 1]) * gate
        weights[0] = weights[-1] = 0
        track["tracks"][name] = [[round(float(t), 4), round(float(w), 4)] for t, w in zip(times, weights)]
    track["timing"] = source
    return track, reading, [round(start, 4), round(end, 4)]


def verify_track(track: dict, x48: np.ndarray) -> dict:
    """Checks that a track belongs to its waveform: same length, closed at both
    ends, keys in range, and mouth opening that follows the speech energy."""
    duration = len(x48) / RATE
    problems = []
    if abs(track["duration"] - duration) > 0.01:
        problems.append(f"track lasts {track['duration']} s, audio {duration:.4f} s")
    for name in VISEMES:
        keys = track["tracks"].get(name)
        if not keys:
            problems.append(f"no {name} channel")
            continue
        if keys[0][1] != 0 or keys[-1][1] != 0:
            problems.append(f"{name} not closed at the ends")
        if keys[0][0] < 0 or keys[-1][0] > duration + 1e-3:
            problems.append(f"{name} keys outside the audio")
    t = np.arange(0, duration, 0.01)
    mouth = np.max([np.interp(t, *np.asarray(track["tracks"][v]).T) for v in VISEMES], axis=0)
    n = int(0.01 * RATE)
    m = min(len(t), len(x48) // n)
    env = np.sqrt((x48[: m * n].reshape(-1, n) ** 2).mean(axis=1))
    voiced = env > env.max() * 10 ** (-30 / 20)
    mo, vo = mouth[: len(env)], voiced.astype(float)

    def corr_at(lag):                    # mouth shifted by lag frames against the voice
        a, b = (mo[lag:], vo[: len(vo) - lag]) if lag >= 0 else (mo[: lag], vo[-lag:])
        return float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 and a.std() > 0 and b.std() > 0 else float("nan")
    corr = corr_at(0) if voiced.any() else 0.0
    # In step: no shift of 70-300 ms makes the mouth follow the voice clearly better (by more
    # than 0.05) than no shift does. Correlation alone is only moderate for a correct
    # phoneme-timed track, because the lips close on voiced m, b and ん (2026-12-05,
    # validation/lipsync_timing.md). The margin keeps a regular rhythm, which matches
    # itself one syllable later, from counting as out of step.
    lags = {k: corr_at(k) for k in range(-30, 31)}
    lags = {k: c for k, c in lags.items() if math.isfinite(c)}
    best_lag = max(lags, key=lags.get) if lags else 0
    far = [c for k, c in lags.items() if abs(k) > 6]
    out_of_step = bool(far) and math.isfinite(corr) and max(far) > corr + 0.05
    # Pauses: silent runs of 100 ms or more, less 40 ms at each edge (lips
    # anticipate and release). Stop-consonant closures inside a word are
    # shorter and are not pauses.
    pause = np.zeros(len(env), bool)
    i = 0
    while i < len(env):
        if voiced[i]:
            i += 1
            continue
        j = i
        while j < len(env) and not voiced[j]:
            j += 1
        if j - i >= 10:
            pause[i + 4: j - 4] = True
        i = j
    open_in_silence = float((mouth[: len(env)][pause] > 0.2).mean()) if pause.any() else 0.0
    if mouth.max() < 0.2:
        problems.append("the mouth never opens")
    if not math.isfinite(corr) or corr < 0.35:         # NaN when the mouth is constant (R36-F03)
        problems.append(f"mouth follows the speech weakly (r = {corr:.2f})")
    elif out_of_step:
        problems.append(f"mouth out of step with the speech (best at {best_lag * 10:+d} ms)")
    if open_in_silence > 0.05:
        problems.append(f"mouth open in {open_in_silence:.0%} of pauses")
    return {"ok": not problems, "problems": problems, "mouth_voice_correlation": round(corr, 3),
            "best_lag_ms": best_lag * 10,
            "open_in_silence": round(open_in_silence, 3)}


# Changes whenever processing changes the audio or the track; part of the
# preview cache key, so an update never replays an old preview (R36-F05).
PROCESSING_VERSION = f"3/{RATE}/{LOUDNESS_DBFS}/{PEAK_DBFS}"   # 2: phoneme-timed tracks; 3: mouth movement (LIPSYNC-002)
SPEED_RANGE = (0.5, 1.5)


def check_speed(speed) -> float:
    """A finite speed within SPEED_RANGE, or ValueError (R36-F04)."""
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not math.isfinite(speed)             or not SPEED_RANGE[0] <= speed <= SPEED_RANGE[1]:
        raise ValueError(f"speed must be between {SPEED_RANGE[0]} and {SPEED_RANGE[1]}")
    return float(speed)


def synthesize(engine: Engine, style_id: int, text: str, speed: float) -> dict:
    """One clip: 48 kHz PCM, common loudness, its track, and how it was made."""
    speed = check_speed(speed)
    query = engine.request("/audio_query", {"speaker": style_id, "text": text}, post=True)
    query["speedScale"] = float(speed)
    raw = engine.request("/synthesis", {"speaker": style_id}, body=query, post=True)
    x, rate = decode_wav(raw)
    x = resample(x, rate)
    x, gain_db = normalise(x)
    wav = pcm16(x)
    x = decode_wav(wav)[0]                         # exactly what will be played
    references = None
    if not lt.has_timing(query) and REFERENCE_ENGINE is not None:
        try:
            references = nemo_references(query, REFERENCE_ENGINE())
        except (EngineError, KeyError, ValueError):
            references = None         # recorded: the track's timing says audio-aligned-estimate
    try:
        track, reading, speech = make_track(x, query, references)
    except (ValueError, MemoryError):
        if not references:
            raise
        # The alignment itself failed (too long, out of memory, references of another
        # reading): fall back to the labelled estimate, which study renders refuse (R41-F03).
        track, reading, speech = make_track(x, query, None)
    return {"wav": wav, "track": track, "reading": reading, "speech_span_s": speech,
            "leading_silence_s": speech[0], "duration_s": round(len(x) / RATE, 4),
            "engine_rate": rate, "gain_db": round(gain_db, 2), "loudness_dbfs": round(loudness(x), 2),
            "verify": verify_track(track, x), "sha256": hashlib.sha256(wav).hexdigest()}
