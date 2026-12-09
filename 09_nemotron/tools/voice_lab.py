"""Voice Preview for researcher setup (M2): audition voices on the study iPad,
choose one, and render the study clips (stories, questions, instruction, encouragement).

    python tools/voice_lab.py                 # HTTPS on the room network, port 8081
    python tools/voice_lab.py --http --ip 127.0.0.1   # this computer only (checks)

Prints a link with an operator credential in its `#op=` fragment, as the
experiment server does. Open it on the study iPad (it trusts the bench
certificate) to hear the voices through the iPad's speaker with the Tanuki's
mouth moving. The engines (voices.py) must be running on this computer for
previews and rendering; the experiment itself never needs them.

Previews are cached under .preparation/voice_lab/ (gitignored, throwaway).
Rendering writes stimuli/study/: 42 WAV files (10 stories, 30 questions, instruction, encouragement) with their verified lip-sync
tracks and manifest.json (engine and model versions, voice and style IDs,
speed, durations, hashes). The WAV and track files are excluded from Git;
the manifest is the record. The experiment server plays only those files.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import shutil
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import bench_server as bs  # noqa: E402
import experiment_server as es  # noqa: E402
import voices  # noqa: E402
import stimulus_archive  # noqa: E402

TEXTS = ROOT / "stimuli" / "source" / "texts.json"
CACHE = ROOT / ".preparation" / "voice_lab"
STUDY = ROOT / "stimuli" / "study"
CLIPS = ("P00", "instruction", "encouragement")
STORY_IDS = ("P00", "S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09")
QUESTIONS_PER_STORY = 3                 # question-based study (DEVELOPMENT_PLAN.md, 2026-12-09)


def question_ids(story_id: str) -> list[str]:
    """Clip keys of a story's questions, in the order they are asked: S01_Q1, S01_Q2, S01_Q3."""
    return [f"{story_id}_Q{k}" for k in range(1, QUESTIONS_PER_STORY + 1)]


def load_texts(path: Path = TEXTS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def clip_text(texts: dict, clip: str) -> str | None:
    if clip in texts["scripts"]:
        return texts["scripts"][clip]
    if "_Q" in clip:
        story, k = clip.rsplit("_Q", 1)
        qs = (texts["stories"].get(story) or {}).get("questions") or []
        return qs[int(k) - 1] if k.isdigit() and 1 <= int(k) <= len(qs) else None
    return (texts["stories"].get(clip) or {}).get("text")


def missing_texts(texts: dict) -> list[str]:
    return [c for s in STORY_IDS for c in [s, *question_ids(s)] if not clip_text(texts, c)]


class Lab:
    def __init__(self, cache: Path = CACHE, study: Path = STUDY, texts: Path = TEXTS, engines=None):
        self.cache, self.study, self.texts_path = cache, study, texts
        self.engines = engines or {k: voices.Engine(k) for k in voices.ENGINES}
        self.lock = threading.Lock()
        cache.mkdir(parents=True, exist_ok=True)

    def infos(self) -> dict:
        return {k: e.info() for k, e in self.engines.items()}

    def state(self) -> dict:
        infos = self.infos()
        texts = load_texts(self.texts_path)
        sel = self.cache / "selection.json"
        man = self.study / "manifest.json"
        return {"engines": {k: {kk: v.get(kk) for kk in ("label", "available", "version", "error")} for k, v in infos.items()},
                "voices": voices.catalog(infos),
                "clips": {c: bool(clip_text(texts, c)) for c in CLIPS},
                "missing_texts": missing_texts(texts),
                "selection": json.loads(sel.read_text(encoding="utf-8")) if sel.exists() else None,
                "study": json.loads(man.read_text(encoding="utf-8")) if man.exists() else None}

    def _row(self, engine: str, style_id: int) -> dict:
        info = self.engines[engine].info()
        row = next((r for r in voices.catalog({engine: info})
                    if r.get("installed") and r.get("style_id") == style_id), None)
        if row is None:
            raise LabError("this voice is not installed in a running engine", 409)
        return row

    def preview(self, engine: str, style_id: int, clip: str, speed: float) -> dict:
        if engine not in self.engines or clip not in CLIPS:
            raise LabError("unknown engine or clip")
        text = clip_text(load_texts(self.texts_path), clip)
        if not text:
            raise LabError(f"no text for {clip} yet (stimuli/source/texts.json)", 409)
        speed = voices.check_speed(speed)
        row = self._row(engine, style_id)
        key = hashlib.sha256(json.dumps([engine, row.get("engine_version"), row.get("model_version"),
                                         row.get("speaker_version"), voices.PROCESSING_VERSION,
                                         style_id, clip, text, speed], ensure_ascii=False).encode()).hexdigest()[:24]
        meta_path = self.cache / f"{key}.json"
        with self.lock:
            if not meta_path.exists():
                out = voices.synthesize(self.engines[engine], style_id, text, float(speed))
                (self.cache / f"{key}.wav").write_bytes(out["wav"])
                meta = {"engine": row["engine_label"], "engine_version": row["engine_version"],
                        "voice": row["voice"], "style": row["style"], "style_id": style_id, "speed": speed,
                        "clip": clip, "duration_s": out["duration_s"], "leading_silence_s": out["leading_silence_s"],
                        "loudness_dbfs": out["loudness_dbfs"], "verify": out["verify"],
                        "audio": f"/lab/{key}.wav", "track": out["track"]}
                meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return json.loads(meta_path.read_text(encoding="utf-8"))

    def select(self, engine: str, style_id: int, speed: float) -> dict:
        try:
            speed = voices.check_speed(speed)
        except ValueError as e:
            raise LabError(str(e)) from e
        row = self._row(engine, style_id)
        sel = {"engine": engine, "style_id": style_id, "speed": float(speed), "voice": row["voice"],
               "style": row["style"], "selected_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        (self.cache / "selection.json").write_text(json.dumps(sel, ensure_ascii=False, indent=1), encoding="utf-8")
        return sel

    def render(self) -> dict:
        sel_path = self.cache / "selection.json"
        if not sel_path.exists():
            raise LabError("choose a voice first", 409)
        sel = json.loads(sel_path.read_text(encoding="utf-8"))
        voices.check_speed(sel["speed"])
        texts = load_texts(self.texts_path)
        missing = missing_texts(texts)
        if missing:
            raise LabError(f"story text missing for {', '.join(missing)} (stimuli/source/texts.json)", 409)
        with self.lock:
            return render_study(self.engines[sel["engine"]], self._row(sel["engine"], sel["style_id"]),
                                sel["speed"], texts, self.study, self.texts_path)


class LabError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def render_study(engine, row: dict, speed: float, texts: dict, out: Path, texts_path: Path = TEXTS) -> dict:
    """The study clips (10 stories, their 30 questions, instruction, encouragement), each with
    a verified track, and their manifest.
    Written to a new directory and swapped in whole, so a failed render never
    leaves a half-new set. The set it replaces is archived first and checked file by file
    (stimulus_archive): sessions that used it keep their own clips (2026-12-09)."""
    try:
        stimulus_archive.archive_set(out)
        old = out.with_name(out.name + ".previous")
        if old.exists():
            stimulus_archive.archive_set(old, root=stimulus_archive.archive_root(out))   # left by an older render (R65-F01)
    except stimulus_archive.ArchiveError as e:
        raise LabError(str(e), 500) from None
    tmp = out.with_name(out.name + ".rendering")
    if tmp.exists():
        for p in tmp.iterdir():
            p.unlink()
    tmp.mkdir(parents=True, exist_ok=True)
    clips, problems = {}, []
    items = ([(s, clip_text(texts, s)) for s in STORY_IDS] + [(q, clip_text(texts, q)) for s in STORY_IDS for q in question_ids(s)]
             + [(c, texts["scripts"][c]) for c in ("instruction", "encouragement")])
    for key, text in items:
        r = voices.synthesize(engine, row["style_id"], text, float(speed))
        if not r["verify"]["ok"]:
            problems.append(f"{key}: {'; '.join(r['verify']['problems'])}")
        if r["track"]["timing"] == "audio-aligned-estimate":
            # Study clips are phoneme-timed only: an AivisSpeech voice needs VOICEVOX Nemo
            # running for its reference voices (voices.nemo_references).
            problems.append(f"{key}: the mouth could not be phoneme-timed; start VOICEVOX Nemo and render again")
        wav, trk = f"{key}.wav", f"{key}.track.json"
        (tmp / wav).write_bytes(r["wav"])
        tb = (json.dumps(r["track"], ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        (tmp / trk).write_bytes(tb)
        clips[key] = {"file": wav, "sha256": r["sha256"], "duration_s": r["duration_s"], "sample_rate": voices.RATE,
                      "track": trk, "track_sha256": hashlib.sha256(tb).hexdigest(), "text": text,
                      "reading": r["reading"], "speech_span_s": r["speech_span_s"],
                      "leading_silence_s": r["leading_silence_s"], "loudness_dbfs": r["loudness_dbfs"],
                      "gain_db": r["gain_db"], "track_verify": r["verify"],
                      "track_timing": r["track"]["timing"], "track_references": r["track"].get("references")}
    if problems:
        raise LabError("track check failed: " + " | ".join(problems), 500)
    manifest = {
        "kind": "study-draft",
        "note": "Rendered once and played as saved. Draft until the researcher approves voice, pace and stories.",
        "rendered_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "voice": {"engine": row["engine"], "engine_label": row["engine_label"], "engine_version": row["engine_version"],
                  "voice": row["voice"], "speaker_name": row.get("speaker_name"), "speaker_uuid": row.get("speaker_uuid"),
                  "speaker_version": row.get("speaker_version"), "model_uuid": row.get("model_uuid"),
                  "model_name": row.get("model_name"), "model_version": row.get("model_version"),
                  "style": row["style"], "style_id": row["style_id"], "speed": float(speed)},
        "processing": {"sample_rate": voices.RATE, "format": "PCM 16-bit mono", "loudness_dbfs": voices.LOUDNESS_DBFS,
                       "peak_dbfs": voices.PEAK_DBFS, "track_method": "mora timing from the engine (VOICEVOX Nemo) or carried from three timed "
                                       "Nemo reference voices by MFCC alignment (lipsync_timing.py); per clip in track_timing"},
        "texts_sha256": hashlib.sha256(texts_path.read_bytes()).hexdigest(),
        "clips": clips,
        "protocol": texts.get("protocol"),
        "stories": {s: s for s in STORY_IDS},
        "questions": {s: question_ids(s) for s in STORY_IDS},
        "instruction": "instruction", "encouragement": "encouragement",
    }
    (tmp / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # Both the current set and any older ".previous" are archived above, so they can go.
    old = out.with_name(out.name + ".previous")
    if old.exists():
        shutil.rmtree(old)
    if out.exists():
        out.rename(old)
    tmp.rename(out)
    shutil.rmtree(old, ignore_errors=True)
    return manifest


class Handler(BaseHTTPRequestHandler):
    cfg: dict = {}
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if not self.cfg.get("quiet"):
            super().log_message(fmt, *args)

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")

    def _host_ok(self):
        return self.headers.get("Host") in self.cfg["hosts"]

    def _operator(self):
        auth = self.headers.get("Authorization", "")
        return auth.startswith("Bearer ") and hmac.compare_digest(auth[7:], self.cfg["op_token"])

    def do_GET(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        path = urlsplit(self.path).path
        if path == "/api/state":
            if not self._operator():
                return self._send(403, b"operator credential required")
            return self._json(200, self.cfg["lab"].state())
        if path.startswith("/lab/"):
            if not self._operator():
                return self._send(403, b"operator credential required")
            name = path[5:]
            if not (len(name) == 28 and name.endswith(".wav") and all(c in "0123456789abcdef" for c in name[:24])):
                return self._send(404, b"not found")
            p = self.cfg["lab"].cache / name
            return self._send(200, p.read_bytes(), "audio/wav") if p.exists() else self._send(404, b"not found")
        route = self.cfg["routes"].get(path)
        if route is None:
            return self._send(404, b"not found")
        src, ctype = route[0], route[1]
        body = src.read_bytes()
        pinned = route[2] if len(route) > 2 else None
        if pinned and hashlib.sha256(body).hexdigest() != pinned:
            return self._send(500, b"file changed since it was recorded")
        return self._send(200, body, ctype)

    do_HEAD = do_GET

    def do_POST(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        if self.headers.get("Origin") not in self.cfg["origins"]:
            return self._send(403, b"bad origin")
        if not self._operator():
            return self._send(403, b"operator credential required")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 65536:
            return self._send(413, b"too large")
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
            lab: Lab = self.cfg["lab"]
            path = urlsplit(self.path).path
            if path == "/api/preview":
                return self._json(200, lab.preview(data["engine"], int(data["style_id"]), data["clip"], float(data["speed"])))
            if path == "/api/select":
                return self._json(200, lab.select(data["engine"], int(data["style_id"]), float(data["speed"])))
            if path == "/api/render":
                return self._json(200, lab.render())
            return self._send(404, b"not found")
        except LabError as e:
            return self._json(e.code, {"error": str(e)})
        except voices.EngineError as e:
            return self._json(503, {"error": str(e)})
        except (KeyError, ValueError, TypeError) as e:
            return self._json(400, {"error": f"bad request: {e}"})


def make_server(*, bind, port, hosts, op_token, tls=None, lab=None, quiet=False, root=ROOT):
    scheme = "https" if tls else "http"
    js, html = "text/javascript; charset=utf-8", "text/html; charset=utf-8"
    routes = {p: (src, ct) for p, (src, ct) in es.routes(root).items()}
    snap, problems = es.snapshot_routes(root)
    routes.update(snap)
    routes["/experiment/voice_lab.html"] = (root / "experiment" / "voice_lab.html", html)
    routes["/experiment/voice_lab.js"] = (root / "experiment" / "voice_lab.js", js)
    cfg = {"hosts": set(hosts), "origins": {f"{scheme}://{h}" for h in hosts}, "op_token": op_token,
           "lab": lab or Lab(), "routes": routes, "quiet": quiet, "problems": problems,
           "avatars": es.available_avatars(snap)}
    handler = type("Handler", (Handler,), {"cfg": cfg, "timeout": bs.READ_TIMEOUT_S})
    httpd = bs.TLSThreadingHTTPServer((bind, port), handler)
    httpd.tls = tls
    httpd.handshake_timeout = bs.READ_TIMEOUT_S
    return httpd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", help="address the iPad will use (default: the default-route address)")
    ap.add_argument("--port", type=int, default=8081)
    ap.add_argument("--http", action="store_true", help="plain HTTP (only with --ip 127.0.0.1, for checks)")
    args = ap.parse_args(argv)
    ip = args.ip or bs.lan_ip()
    tls = None
    if args.http:
        if ip != "127.0.0.1":
            print("--http is for 127.0.0.1 only", file=sys.stderr)
            return 2
    else:
        crt, key = bs.CERT_DIR / "server.crt", bs.CERT_DIR / "server.key"
        if not crt.exists() or not bs.cert_covers(crt, ip):
            print("no certificate for this address: run tools/bench_server.py --make-cert", file=sys.stderr)
            return 2
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(crt, key)
    op = secrets.token_hex(24)            # letters and digits only (a trailing "_" was lost when pasted, 2026-12-07)
    hosts = [f"{ip}:{args.port}"]
    httpd = make_server(bind=ip, port=args.port, hosts=hosts, op_token=op, tls=tls)
    scheme = "https" if tls else "http"
    print(f"voice preview: {scheme}://{ip}:{args.port}/experiment/voice_lab.html#op={op}")
    print("  (the #op part is the operator credential: researcher setup only)")
    for p in httpd.RequestHandlerClass.cfg["problems"]:
        print(f"not served: {p}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
