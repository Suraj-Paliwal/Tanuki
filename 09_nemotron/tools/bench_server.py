"""Local HTTPS server for the iPad audio bench (goal.md 0.4, M1).

Serves tools/ipad_bench/ to Safari on the room network and saves the bench's
analysis results as JSON under validation/ipad_runs/. It never receives audio:
the page posts analysis only, and the server rejects anything else that is
not a JSON object under 2 MB.

Usage:
    python tools/bench_server.py --make-cert        # once per machine/address
    python tools/bench_server.py --serve-ca         # once: certificate page only
    python tools/bench_server.py                    # serve; prints the iPad URL

Both modes use port 8080 by default. On the first room network tried
(2026-12-01) port 8443 never reached this machine from the iPad, while 8080
did; one port for both modes means only one port has to get through.

Safari allows the microphone and AudioWorklet only in a secure context, so
the iPad must trust the certificate. --make-cert creates a small local
certificate authority in .bench-cert/ (gitignored) and a server certificate
for this machine's address. The CA is name-constrained to those addresses, so
even if its key leaked it could not impersonate other sites to the iPad.
Install ca.crt on the iPad once and remove the profile when bench work ends.
The certificate is handed out over plain HTTP only in --serve-ca mode, which
serves nothing else, because nothing protects that download: before trusting the profile, compare
the SHA-256 fingerprint the iPad shows (profile > More Details) with the one
this server prints. A mismatch means another machine substituted its own CA;
delete that profile (R14-F06).

Security of the bench itself:
- only an allowlist of files is served; no directory listing, no project files;
- saving a result needs the per-launch token printed at start, a Host and an
  Origin that name this server, and JSON content;
- it listens on the local network; nothing is reachable from the internet
  unless the network itself forwards it, which it should not.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "tools" / "ipad_bench"
CERT_DIR = ROOT / ".bench-cert"
OUT_DIR = ROOT / "validation" / "ipad_runs"
MAX_BODY = 2 * 1024 * 1024
#: Digest of this file as it was when the server started: the code that
#: actually served a run, recorded with each result (R17-F06). Taken at
#: import, so a later edit on disk does not change what a running server
#: reports.
SERVER_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
READ_TIMEOUT_S = 10.0   # a client that stops sending mid-body is dropped (R14-F05)
CERT_DAYS = 397     # Apple rejects TLS server certificates valid for longer than 398 days

#: Published path -> (source file, content type). Nothing else is served.
def routes(root: Path = ROOT) -> dict[str, tuple[Path, str]]:
    bench = root / "tools" / "ipad_bench"
    js = "text/javascript; charset=utf-8"
    return {
        "/bench/": (bench / "index.html", "text/html; charset=utf-8"),
        "/bench/index.html": (bench / "index.html", "text/html; charset=utf-8"),
        "/bench/bench.js": (bench / "bench.js", js),
        "/bench/capture-processor.js": (bench / "capture-processor.js", js),
        "/bench/onset.js": (root / "src" / "bench" / "onset.js", js),
        # Speech-detector probe (M1-ipad-010).
        "/bench/vad.html": (bench / "vad.html", "text/html; charset=utf-8"),
        "/bench/vad.js": (bench / "vad.js", js),
        "/bench/vad_core.js": (root / "src" / "bench" / "vad_core.js", js),
        "/bench/vad_reference.json": (root / "src" / "bench" / "vad_reference.json",
                                      "application/json"),
    }


#: Downloaded detector assets (tools/vad_assets.json, fetched into vendor/ by
#: tools/fetch_vad_assets.py) are served only with these types, and only if
#: the file on disk matches its pinned SHA-256 when the server starts.
VENDOR_TYPES = {".mjs": "text/javascript; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".wasm": "application/wasm", ".onnx": "application/octet-stream"}


def vendor_routes(root: Path = ROOT) -> tuple[dict[str, tuple[Path, str, str]], list[str]]:
    """Verified vendor assets as routes under /bench/ -> (file, content type,
    pinned SHA-256), and what was refused."""
    manifest = root / "tools" / "vad_assets.json"
    if not manifest.exists():
        return {}, ["tools/vad_assets.json not found"]
    out, problems = {}, []
    for a in json.loads(manifest.read_text(encoding="utf-8"))["assets"]:
        rel = Path(a["path"])
        ctype = VENDOR_TYPES.get(rel.suffix)
        if ctype is None:
            continue                       # licences and notes stay on disk
        if rel.is_absolute() or ".." in rel.parts or rel.parts[0] != "vendor":
            problems.append(f"{a['path']}: outside vendor/")
            continue
        src = root / rel
        if not src.exists():
            problems.append(f"{a['path']}: missing (run tools/fetch_vad_assets.py)")
            continue
        if hashlib.sha256(src.read_bytes()).hexdigest() != a["sha256"]:
            problems.append(f"{a['path']}: SHA-256 does not match the manifest")
            continue
        out["/bench/" + rel.as_posix()] = (src, ctype, a["sha256"])
    return out, problems


def bench_digests(root: Path = ROOT) -> dict[str, str]:
    """SHA-256 of every served file, stored with each result (file identity)."""
    out = {}
    for path, (src, _) in routes(root).items():
        if path.endswith("/"):
            continue
        out[str(src.relative_to(root)).replace("\\", "/")] = \
            hashlib.sha256(src.read_bytes()).hexdigest() if src.exists() else "missing"
    # Vendor files are checked against this manifest at start; its digest
    # identifies them (they are too large to rehash for every result).
    manifest = root / "tools" / "vad_assets.json"
    if manifest.exists():
        out["tools/vad_assets.json"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    return out


def _now() -> dt.datetime:
    """The save time; a function so a test can fix it (R19-F05)."""
    return dt.datetime.now(dt.timezone.utc)


def _safe_kind(kind) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", str(kind).lower()).strip("_")
    return s[:40] or "result"


class BenchHandler(BaseHTTPRequestHandler):
    server_version = "bench"
    sys_version = ""

    # Set per server by make_server().
    cfg: dict = {}

    def log_message(self, fmt, *args):            # keep the console readable
        if self.cfg.get("quiet"):
            return
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in self.cfg["hosts"]

    def do_GET(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        path = urlsplit(self.path).path
        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/bench/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        route = self.cfg["routes"].get(path)
        if route is None:
            return self._send(404, b"not found")
        src, ctype = route
        body = src.read_bytes()
        digest = hashlib.sha256(body).hexdigest()
        # A vendor file must still match its pinned digest when it is served,
        # not only when the server started (R26-F04).
        pinned = self.cfg["vendor_sha"].get(path)
        if pinned is not None and digest != pinned:
            return self._send(500, b"file changed since the server started")
        # What the iPad was actually given, by path, at the moment it was
        # served; saved with the next result. A digest taken only at save time
        # would hide an edit made between load and save (R18-F09). The time
        # tells which page load a later result belongs to (R26-F04).
        with self.cfg["lock"]:
            self.cfg["served"][path] = digest
            self.cfg["served_at"][path] = _now().isoformat()
        return self._send(200, body, ctype)

    do_HEAD = do_GET

    def do_POST(self):
        if not self._host_ok():
            return self._send(421, b"unknown host")
        url = urlsplit(self.path)
        if url.path != "/api/result":
            return self._send(404, b"not found")
        token = parse_qs(url.query).get("t", [""])[0]
        if not hmac.compare_digest(token.encode(), self.cfg["token"].encode()):
            return self._send(403, b"bad token")
        origin = self.headers.get("Origin", "")
        if origin not in self.cfg["origins"]:
            return self._send(403, b"bad origin")
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._send(415, b"json only")
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._send(411, b"length required")
        if length < 0:
            # read(-1) would read to the end of the stream, past MAX_BODY.
            return self._send(400, b"bad length")
        if length > MAX_BODY:
            return self._send(413, b"too large")
        try:
            raw = self.rfile.read(length)
        except (TimeoutError, OSError):
            self.close_connection = True
            return self._send(408, b"timed out")
        if len(raw) != length:
            return self._send(400, b"short body")
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return self._send(400, b"bad json")
        if not isinstance(data, dict):
            return self._send(400, b"json object only")
        now = _now()
        data["server"] = {
            "received_utc": now.isoformat(), "host": socket.gethostname(),
            "client": self.client_address[0], "server_sha256": SERVER_SHA256,
            "bench_files_sha256": bench_digests(self.cfg["root"]),
            "bench_files_served_sha256": dict(self.cfg["served"]),
            "bench_files_served_at_utc": dict(self.cfg["served_at"]),
        }
        out: Path = self.cfg["out"]
        out.mkdir(parents=True, exist_ok=True)
        with self.cfg["lock"]:
            stem = f"{now:%Y%m%dT%H%M%SZ}-{_safe_kind(data.get('kind'))}"
            name, n = f"{stem}.json", 1
            while (out / name).exists():
                n += 1
                name = f"{stem}-{n}.json"
            (out / name).write_text(json.dumps(data, indent=1), encoding="utf-8")
        return self._send(200, json.dumps({"saved": name}).encode(), "application/json")


class TLSThreadingHTTPServer(ThreadingHTTPServer):
    """Does the TLS handshake in the request's own thread, under the read
    timeout. Wrapping the listening socket instead ran each handshake on the
    single accept thread, so one idle TCP connection stalled every other
    client (R15-F02)."""
    tls: ssl.SSLContext | None = None
    handshake_timeout: float = READ_TIMEOUT_S
    # socketserver's default listen backlog is 5. A page that loads its clips, polls, sends
    # heartbeats and uploads at once can exceed it while the machine is busy; a refused
    # heartbeat ends a trial as a lost connection (seen in headless runs, 2026-12-09).
    request_queue_size = 64

    def finish_request(self, request, client_address):
        if self.tls is not None:
            request.settimeout(self.handshake_timeout)
            try:
                request = self.tls.wrap_socket(request, server_side=True)
            except (OSError, ssl.SSLError) as exc:
                # Idle, slow, not TLS, or the client rejected the certificate:
                # drop it, but say so - a silent drop hid an iPad that could
                # not connect at all (2026-12-01).
                sys.stderr.write(f"tls handshake failed from {client_address[0]}: {exc!r}\n")
                return
            try:
                super().finish_request(request, client_address)
            finally:
                # The TLS wrapper is a new socket object; the server's own
                # shutdown_request() only sees the detached original, so
                # without this the socket waited for garbage collection
                # (R16-F03).
                try:
                    request.close()
                except OSError:
                    pass
            return
        super().finish_request(request, client_address)


def make_server(*, bind: str, port: int, hosts: list[str], token: str,
                out: Path = OUT_DIR, root: Path = ROOT,
                tls: ssl.SSLContext | None = None, quiet: bool = False,
                read_timeout: float = READ_TIMEOUT_S) -> ThreadingHTTPServer:
    scheme = "https" if tls else "http"
    vendor, vendor_problems = vendor_routes(root)
    cfg = {"hosts": set(hosts), "origins": {f"{scheme}://{h}" for h in hosts},
           "token": token, "out": out, "root": root,
           "routes": {**routes(root), **{p: (src, ct) for p, (src, ct, _) in vendor.items()}},
           "lock": threading.Lock(), "quiet": quiet, "served": {}, "served_at": {},
           "vendor_problems": vendor_problems,
           "vendor_sha": {path: sha for path, (_, _, sha) in vendor.items()}}
    # BaseHTTPRequestHandler applies `timeout` to the connection's socket.
    handler = type("Handler", (BenchHandler,), {"cfg": cfg, "timeout": read_timeout})
    httpd = TLSThreadingHTTPServer((bind, port), handler)
    httpd.tls = tls
    httpd.handshake_timeout = read_timeout
    return httpd


def make_ca_server(*, bind: str, port: int, ca_path: Path,
                   read_timeout: float = READ_TIMEOUT_S) -> ThreadingHTTPServer:
    """Plain-http page that hands out the CA certificate (public data only)."""
    page = (b"<!doctype html><meta charset=utf-8><meta name=viewport "
            b"content='width=device-width,initial-scale=1'><title>Bench Certificate</title>"
            b"<body style='font:17px -apple-system,sans-serif;padding:16px'>"
            b"<h1>Bench certificate</h1><ol><li><a href='/ca.crt'>Download ca.crt</a> and allow it."
            b"<li>Settings &gt; General &gt; VPN &amp; Device Management: open the profile, "
            b"tap More Details, and check its SHA-256 fingerprint against the one printed "
            b"on the server's console. If they differ, delete the profile and stop."
            b"<li>Install the profile."
            b"<li>Settings &gt; General &gt; About &gt; Certificate Trust Settings: turn on full trust."
            b"<li>Open the https address the server printed.</ol>"
            b"<p>Remove the profile when bench work ends.</p>")

    class CAHandler(BaseHTTPRequestHandler):
        # Idle connections are dropped, as on the bench page (R17-F07).
        timeout = read_timeout

        def log_message(self, fmt, *args):
            sys.stderr.write("ca %s %s\n" % (self.address_string(), fmt % args))

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/ca.crt":
                body, ctype = ca_path.read_bytes(), "application/x-x509-ca-cert"
            elif path == "/":
                body, ctype = page, "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((bind, port), CAHandler)


# --- certificates ---------------------------------------------------------------

def make_certs(out: Path, ips: list[str], names: list[str], *,
               now: dt.datetime | None = None) -> dict[str, Path]:
    """A name-constrained local CA and a server certificate for ``ips``/``names``."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    now = now or dt.datetime.now(dt.timezone.utc)
    out.mkdir(parents=True, exist_ok=True)
    ip_objs = [ipaddress.ip_address(i) for i in ips]
    sans = [x509.IPAddress(i) for i in ip_objs] + [x509.DNSName(n) for n in names]
    permitted = [x509.IPAddress(ipaddress.ip_network(f"{i}/{i.max_prefixlen}")) for i in ip_objs] \
        + [x509.DNSName(n) for n in names]

    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,
                                            f"Tanuki bench local CA {now:%Y-%m-%d}")])
    ca = (x509.CertificateBuilder()
          .subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - dt.timedelta(minutes=5))
          .not_valid_after(now + dt.timedelta(days=CERT_DAYS))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False,
                                       key_agreement=False, key_cert_sign=True, crl_sign=True,
                                       encipher_only=False, decipher_only=False), critical=True)
          .add_extension(x509.NameConstraints(permitted_subtrees=permitted,
                                              excluded_subtrees=None), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
                         critical=False)
          .sign(ca_key, hashes.SHA256()))

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,
                                                        names[0] if names else ips[0])]))
            .issuer_name(ca_name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=CERT_DAYS))
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                                         key_encipherment=True, data_encipherment=False,
                                         key_agreement=False, key_cert_sign=False, crl_sign=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           critical=False)
            .sign(ca_key, hashes.SHA256()))

    pem = serialization.Encoding.PEM
    nokey = serialization.NoEncryption()
    pk = serialization.PrivateFormat.TraditionalOpenSSL
    paths = {"ca_crt": out / "ca.crt", "ca_key": out / "ca.key",
             "crt": out / "server.crt", "key": out / "server.key"}
    paths["ca_crt"].write_bytes(ca.public_bytes(pem))
    paths["ca_key"].write_bytes(ca_key.private_bytes(pem, pk, nokey))
    paths["crt"].write_bytes(leaf.public_bytes(pem))
    paths["key"].write_bytes(key.private_bytes(pem, pk, nokey))
    return paths


#: Typed by hand on the iPad, so no look-alike characters (l/1, O/0) and no
#: case. 12 characters from 31 give about 59 bits, ample for a token that
#: lives for one bench session on the room network. A hand-typed 1-for-l
#: made every save fail on 2026-12-01.
TOKEN_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
TOKEN_LENGTH = 12


def make_token() -> str:
    return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LENGTH))


def fingerprint(crt: Path) -> str:
    """SHA-256 fingerprint of a PEM certificate, as iOS shows it (hex pairs)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    digest = x509.load_pem_x509_certificate(crt.read_bytes()).fingerprint(hashes.SHA256())
    return " ".join(f"{b:02X}" for b in digest)


def cert_covers(crt: Path, ip: str) -> bool:
    from cryptography import x509
    cert = x509.load_pem_x509_certificate(crt.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return ipaddress.ip_address(ip) in san.get_values_for_type(x509.IPAddress)


def lan_ip() -> str:
    """The address of the interface with the default route (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    finally:
        s.close()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", help="address the iPad will use (default: the default-route address)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--serve-ca", action="store_true",
                    help="serve only the certificate page over plain http on --port "
                         "(first install only); check its fingerprint on the iPad "
                         "before trusting it")
    ap.add_argument("--make-cert", action="store_true", help="create .bench-cert/ and exit")
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    ip = args.ip or lan_ip()
    names = [socket.gethostname().lower()]

    if args.make_cert:
        paths = make_certs(CERT_DIR, [ip], names)
        print(f"certificates for {ip} and {names[0]} written to {CERT_DIR}")
        print(f"install {paths['ca_crt'].name} on the iPad; keep ca.key on this machine")
        print(f"CA SHA-256 fingerprint: {fingerprint(paths['ca_crt'])}")
        return 0
    crt, key = CERT_DIR / "server.crt", CERT_DIR / "server.key"
    if args.serve_ca:
        if not (CERT_DIR / "ca.crt").exists():
            print("no certificate: run with --make-cert first", file=sys.stderr)
            return 2
        ca_srv = make_ca_server(bind=ip, port=args.port, ca_path=CERT_DIR / "ca.crt")
        print(f"certificate page (first time only): http://{ip}:{args.port}/")
        print(f"  check on the iPad that the CA fingerprint is: {fingerprint(CERT_DIR / 'ca.crt')}")
        print("  then stop this (Ctrl+C) and start the bench without --serve-ca", flush=True)
        try:
            ca_srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            ca_srv.server_close()
        return 0
    if not crt.exists():
        print("no certificate: run with --make-cert first", file=sys.stderr)
        return 2
    if not cert_covers(crt, ip):
        print(f"the certificate does not cover {ip}: run --make-cert again, "
              f"and reinstall ca.crt on the iPad", file=sys.stderr)
        return 2

    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(crt, key)
    token = make_token()
    hosts = [f"{ip}:{args.port}", f"{names[0]}:{args.port}"]
    httpd = make_server(bind=ip, port=args.port, hosts=hosts, token=token,
                        out=args.out, tls=tls)
    print(f"bench on the iPad:                  https://{ip}:{args.port}/bench/?t={token}")
    print(f"speech-detector probe on the iPad:  https://{ip}:{args.port}/bench/vad.html?t={token}")
    cfg = getattr(getattr(httpd, "RequestHandlerClass", None), "cfg", {})
    for problem in cfg.get("vendor_problems", []):
        print(f"not served: {problem}")
    print(f"results are saved in {args.out}; Ctrl+C stops the server", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
