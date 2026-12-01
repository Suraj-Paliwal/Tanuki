"""tools/bench_server.py: what it serves, what it refuses, and its certificates.

Runs the real handler on 127.0.0.1 over plain HTTP (the TLS layer is the
standard library's); certificate tests inspect the generated files. No audio
device and no network beyond loopback.
"""
import datetime as dt
import http.client
import ipaddress
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import bench_server  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.x509.oid import ExtendedKeyUsageOID  # noqa: E402


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "runs"
        self.token = "tok-123"
        self.httpd = bench_server.make_server(bind="127.0.0.1", port=0, hosts=["placeholder"],
                                              token=self.token, out=self.out,
                                              quiet=True, read_timeout=1.0)
        port = self.httpd.server_address[1]
        self.host = f"127.0.0.1:{port}"
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["hosts"] = {self.host}
        cfg["origins"] = {f"http://{self.host}"}
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection(*self.host.split(":"))
        h = {"Host": self.host}
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, r.getheader("Content-Type"), data

    def post(self, obj, *, token=None, origin=None, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        return self.req("POST", f"/api/result?t={token or self.token}", body,
                        {"Origin": origin or f"http://{self.host}", "Content-Type": ctype})

    def test_serves_the_bench_files_with_module_types(self):
        status, ctype, body = self.req("GET", "/bench/")
        self.assertEqual(status, 200)
        self.assertIn(b"iPad audio bench", body)
        for path in ("/bench/bench.js", "/bench/capture-processor.js", "/bench/onset.js"):
            status, ctype, _ = self.req("GET", path)
            self.assertEqual(status, 200, path)
            self.assertTrue(ctype.startswith("text/javascript"), path)

    def test_serves_nothing_outside_the_allowlist(self):
        for path in ("/goal.md", "/tools/bench_server.py", "/bench/../goal.md",
                     "/.bench-cert/ca.key", "/validation/", "/src/bench/onset.js"):
            self.assertEqual(self.req("GET", path)[0], 404, path)

    def test_an_unknown_host_is_refused(self):
        self.assertEqual(self.req("GET", "/bench/", headers={"Host": "evil.example"})[0], 421)

    def test_a_result_is_saved_with_server_metadata(self):
        status, _, body = self.post({"kind": "ipad clicks/../x", "verdict": "PASS"})
        self.assertEqual(status, 200)
        name = json.loads(body)["saved"]
        self.assertRegex(name, r"^\d{8}T\d{6}Z-ipad_clicks_x(-\d+)?\.json$")
        saved = json.loads((self.out / name).read_text(encoding="utf-8"))
        self.assertEqual(saved["verdict"], "PASS")
        self.assertIn("src/bench/onset.js", saved["server"]["bench_files_sha256"])
        # R18-F09: what was served is recorded as served (nothing was fetched
        # in this test, so nothing is claimed).
        self.assertEqual(saved["server"]["bench_files_served_sha256"], {})
        # R17-F06: the server that saved it is identified too.
        import hashlib
        self.assertEqual(saved["server"]["server_sha256"],
                         hashlib.sha256(Path(bench_server.__file__).read_bytes()).hexdigest())
        # Results saved in the same second do not overwrite each other
        # (R19-F05: the time is fixed, so this does not depend on timing).
        from unittest import mock
        fixed = bench_server.dt.datetime(2026, 12, 1, 7, 0, 0, tzinfo=bench_server.dt.timezone.utc)
        with mock.patch.object(bench_server, "_now", return_value=fixed):
            a = json.loads(self.post({"kind": "same"})[2])["saved"]
            b = json.loads(self.post({"kind": "same"})[2])["saved"]
        self.assertEqual(a, "20261201T070000Z-same.json")
        self.assertEqual(b, "20261201T070000Z-same-2.json")
        self.assertEqual(len(list(self.out.iterdir())), 3)

    def test_served_files_are_digested_as_served(self):
        """R18-F09: the digest of what the iPad loaded, taken when it was
        served, travels with the next result."""
        import hashlib
        for path in ("/bench/", "/bench/bench.js", "/bench/onset.js"):
            self.assertEqual(self.req("GET", path)[0], 200)
        name = json.loads(self.post({"kind": "x"})[2])["saved"]
        served = json.loads((self.out / name).read_text(encoding="utf-8"))["server"][
            "bench_files_served_sha256"]
        routes = bench_server.routes()
        for path in ("/bench/", "/bench/bench.js", "/bench/onset.js"):
            self.assertEqual(served[path], hashlib.sha256(routes[path][0].read_bytes()).hexdigest())

    def test_the_server_digest_is_the_one_taken_at_start(self):
        """R18-F08: recomputing the digest at save time would report an edited
        file rather than the code that is running."""
        from unittest import mock
        with mock.patch.object(bench_server, "SERVER_SHA256", "started-as-this"):
            name = json.loads(self.post({"kind": "x"})[2])["saved"]
        saved = json.loads((self.out / name).read_text(encoding="utf-8"))
        self.assertEqual(saved["server"]["server_sha256"], "started-as-this")

    def test_saving_needs_the_token_origin_and_json(self):
        self.assertEqual(self.post({"a": 1}, token="wrong")[0], 403)
        self.assertEqual(self.post({"a": 1}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post({"a": 1}, ctype="text/plain")[0], 415)
        self.assertEqual(self.post(b"not json")[0], 400)
        self.assertEqual(self.post([1, 2])[0], 400)
        self.assertFalse(self.out.exists())

    def test_a_missing_origin_is_refused(self):
        status = self.req("POST", f"/api/result?t={self.token}", b"{}",
                          {"Content-Type": "application/json"})[0]
        self.assertEqual(status, 403)

    def test_an_oversized_result_is_refused_unread(self):
        status = self.req("POST", f"/api/result?t={self.token}", b"{}",
                          {"Origin": f"http://{self.host}", "Content-Type": "application/json",
                           "Content-Length": str(bench_server.MAX_BODY + 1)})[0]
        self.assertEqual(status, 413)


    def test_a_negative_length_is_refused(self):
        """R14-F05: read(-1) would read past the size limit."""
        status = self.req("POST", f"/api/result?t={self.token}", b"{}",
                          {"Origin": f"http://{self.host}", "Content-Type": "application/json",
                           "Content-Length": "-1"})[0]
        self.assertEqual(status, 400)
        self.assertFalse(self.out.exists())

    def test_a_body_shorter_than_declared_times_out(self):
        """R14-F05: the handler gives up instead of waiting for ever."""
        import socket
        import time
        s = socket.create_connection(tuple(self.host.split(":")[:1]) + (int(self.host.split(":")[1]),))
        s.settimeout(10)
        t0 = time.monotonic()
        s.sendall((f"POST /api/result?t={self.token} HTTP/1.1\r\nHost: {self.host}\r\n"
                   f"Origin: http://{self.host}\r\nContent-Type: application/json\r\n"
                   f"Content-Length: 100\r\n\r\n{{}}").encode())
        reply = s.recv(4096)
        s.close()
        self.assertLess(time.monotonic() - t0, 5)
        self.assertIn(b" 408 ", reply.split(b"\r\n")[0] + b" ")
        self.assertFalse(self.out.exists())


    def test_a_body_cut_short_by_the_client_is_refused(self):
        """A client that closes its side early gives a short read, not a save."""
        import socket
        host, port = self.host.split(":")
        s = socket.create_connection((host, int(port)))
        s.settimeout(10)
        s.sendall((f"POST /api/result?t={self.token} HTTP/1.1\r\nHost: {self.host}\r\n"
                   f"Origin: http://{self.host}\r\nContent-Type: application/json\r\n"
                   f"Content-Length: 100\r\n\r\n{{}}").encode())
        s.shutdown(socket.SHUT_WR)
        reply = s.recv(4096)
        s.close()
        self.assertIn(b" 400 ", reply.split(b"\r\n")[0] + b" ")
        self.assertFalse(self.out.exists())


class TLSStallTest(unittest.TestCase):
    def test_an_idle_connection_does_not_stall_other_clients(self):
        """R15-F02: the TLS handshake runs per request, not on the accept thread."""
        import socket
        import ssl
        import time
        import urllib.request
        with tempfile.TemporaryDirectory() as tmp:
            paths = bench_server.make_certs(Path(tmp), ["127.0.0.1"], ["localhost"])
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(paths["crt"], paths["key"])
            httpd = bench_server.make_server(bind="127.0.0.1", port=0, hosts=["x"], token="t",
                                             out=Path(tmp) / "o", tls=tls, quiet=True,
                                             read_timeout=10.0)
            host = f"127.0.0.1:{httpd.server_address[1]}"
            httpd.RequestHandlerClass.cfg["hosts"] = {host}
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            idle = socket.create_connection(("127.0.0.1", httpd.server_address[1]))
            try:
                time.sleep(0.2)                     # the idle client is accepted first
                cli = ssl.create_default_context(cafile=str(paths["ca_crt"]))
                t0 = time.monotonic()
                body = urllib.request.urlopen(f"https://{host}/bench/", context=cli,
                                              timeout=5).read()
                self.assertLess(time.monotonic() - t0, 3.0)
                self.assertIn(b"iPad audio bench", body)
            finally:
                idle.close()
                httpd.shutdown()
                httpd.server_close()


class CertTest(unittest.TestCase):
    def test_certificates_suit_safari_and_are_name_constrained(self):
        now = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            paths = bench_server.make_certs(Path(tmp), ["192.168.1.20"], ["bench-pc"], now=now)
            ca = x509.load_pem_x509_certificate(paths["ca_crt"].read_bytes())
            leaf = x509.load_pem_x509_certificate(paths["crt"].read_bytes())
            self.assertTrue(bench_server.cert_covers(paths["crt"], "192.168.1.20"))
            self.assertFalse(bench_server.cert_covers(paths["crt"], "192.168.1.21"))

        self.assertTrue(ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
        nc = ca.extensions.get_extension_for_class(x509.NameConstraints)
        self.assertTrue(nc.critical)
        self.assertEqual(set(nc.value.permitted_subtrees),
                         {x509.IPAddress(ipaddress.ip_network("192.168.1.20/32")),
                          x509.DNSName("bench-pc")})
        san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        self.assertIn(x509.DNSName("bench-pc"), san)
        eku = leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        self.assertIn(ExtendedKeyUsageOID.SERVER_AUTH, eku)
        self.assertFalse(leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
        life = leaf.not_valid_after_utc - leaf.not_valid_before_utc
        self.assertLessEqual(life.days, 398)
        self.assertEqual(leaf.issuer, ca.subject)

    def test_the_fingerprint_matches_the_certificate(self):
        from cryptography.hazmat.primitives import hashes
        with tempfile.TemporaryDirectory() as tmp:
            paths = bench_server.make_certs(Path(tmp), ["10.0.0.5"], ["pc"])
            fp = bench_server.fingerprint(paths["ca_crt"])
            ca = x509.load_pem_x509_certificate(paths["ca_crt"].read_bytes())
        self.assertEqual(fp.replace(" ", "").lower(), ca.fingerprint(hashes.SHA256()).hex())
        self.assertEqual(len(fp.split()), 32)


class _TLSBase(unittest.TestCase):
    """A real TLS server on loopback with a throwaway certificate. No tests
    of its own, so subclasses do not run each other's."""

    def setUp(self):
        import ssl
        self.tmp = tempfile.TemporaryDirectory()
        self.paths = bench_server.make_certs(Path(self.tmp.name), ["127.0.0.1"], ["localhost"])
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.paths["crt"], self.paths["key"])
        self.httpd = bench_server.make_server(bind="127.0.0.1", port=0, hosts=["x"], token="t",
                                              out=Path(self.tmp.name) / "o", tls=tls,
                                              quiet=True, read_timeout=1.0)
        self.port = self.httpd.server_address[1]
        self.host = f"127.0.0.1:{self.port}"
        self.httpd.RequestHandlerClass.cfg["hosts"] = {self.host}
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def get(self):
        import ssl
        import urllib.request
        cli = ssl.create_default_context(cafile=str(self.paths["ca_crt"]))
        with urllib.request.urlopen(f"https://{self.host}/bench/", context=cli, timeout=5) as r:
            return r.read()



class TLSServerTest(_TLSBase):
    def test_an_idle_connection_is_dropped_by_the_handshake_timeout_and_logged(self):
        """R16-F02: without the handshake timeout an idle socket held a
        thread for ever. The failure is also logged, not dropped silently."""
        import io
        import socket
        import time
        from unittest import mock
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            s = socket.create_connection(("127.0.0.1", self.port))
            s.settimeout(10)
            t0 = time.monotonic()
            data = s.recv(1024)                 # the server closes: b""
            elapsed = time.monotonic() - t0
            s.close()
            time.sleep(0.2)
        self.assertEqual(data, b"")
        self.assertLess(elapsed, 4.0)
        self.assertIn("tls handshake failed from 127.0.0.1", err.getvalue())

    def test_served_tls_sockets_are_closed_not_left_to_the_collector(self):
        """R16-F03: each good request used to leave an unclosed SSL socket."""
        import gc
        import warnings
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            for _ in range(5):
                self.assertIn(b"iPad audio bench", self.get())
            time.sleep(0.3)
            gc.collect()
        unclosed = [w for w in caught if issubclass(w.category, ResourceWarning)
                    and "SSLSocket" in str(w.message)]
        self.assertEqual(unclosed, [])


class CAPageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        paths = bench_server.make_certs(Path(self.tmp.name), ["127.0.0.1"], ["localhost"])
        self.ca = paths["ca_crt"]
        self.httpd = bench_server.make_ca_server(bind="127.0.0.1", port=0, ca_path=self.ca,
                                                 read_timeout=1.0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def req(self, method, path):
        from unittest import mock
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with mock.patch.object(sys, "stderr", new=__import__("io").StringIO()):
            c.request(method, path)
            r = c.getresponse()
            body = r.read()
        c.close()
        return r.status, r.getheader("Content-Type"), body

    def test_it_serves_only_the_page_and_the_certificate(self):
        """R17-F08: the unprotected page hands out nothing else."""
        status, ctype, body = self.req("GET", "/ca.crt")
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "application/x-x509-ca-cert")
        self.assertEqual(body, self.ca.read_bytes())
        self.assertEqual(self.req("GET", "/")[0], 200)
        for path in ("/bench/", "/bench/bench.js", "/ca.key", "/server.key", "/../ca.key"):
            self.assertEqual(self.req("GET", path)[0], 404, path)
        self.assertNotEqual(self.req("POST", "/api/result")[0], 200)

    def test_an_idle_connection_is_dropped(self):
        """R17-F07: the page handler has a read timeout."""
        import socket
        s = socket.create_connection(("127.0.0.1", self.port))
        s.settimeout(10)
        t0 = time.monotonic()
        data = s.recv(1024)
        s.close()
        self.assertEqual(data, b"")
        self.assertLess(time.monotonic() - t0, 4.0)


class FailingRequestTest(_TLSBase):
    def test_the_tls_socket_is_closed_when_a_request_fails(self):
        """R17-F08: the close in finish_request's finally also covers a
        handler that raises."""
        import gc
        import io
        import warnings
        from unittest import mock

        def boom(handler):
            raise RuntimeError("handler failed")

        with warnings.catch_warnings(record=True) as caught, \
                mock.patch.object(self.httpd.RequestHandlerClass, "do_GET", boom), \
                mock.patch.object(sys, "stderr", new=io.StringIO()):
            warnings.simplefilter("always", ResourceWarning)
            for _ in range(3):
                with self.assertRaises(Exception):
                    self.get()
            time.sleep(0.3)
            gc.collect()
        unclosed = [w for w in caught if issubclass(w.category, ResourceWarning)
                    and "SSLSocket" in str(w.message)]
        self.assertEqual(unclosed, [])


class CliTest(unittest.TestCase):
    def run_main(self, argv):
        """Run main() with both servers stubbed; return (bench made, CA page made)."""
        from unittest import mock

        class FakeServer:
            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                pass

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(bench_server, "CERT_DIR", Path(tmp)), \
                mock.patch.object(bench_server, "make_server", return_value=FakeServer()) as bench, \
                mock.patch.object(bench_server, "make_ca_server", return_value=FakeServer()) as ca, \
                mock.patch("builtins.print"):
            bench_server.make_certs(Path(tmp), ["127.0.0.1"], ["localhost"])
            self.assertEqual(bench_server.main(["--ip", "127.0.0.1"] + argv), 0)
            return bench, ca

    def test_the_ca_download_is_off_unless_asked_for(self):
        """R14-F06: the unprotected download only runs with --serve-ca, and
        then it is all that runs: the bench is not served alongside it."""
        bench, ca = self.run_main([])
        self.assertTrue(bench.called)
        self.assertFalse(ca.called)
        bench, ca = self.run_main(["--serve-ca"])
        self.assertTrue(ca.called)
        self.assertFalse(bench.called)

    def test_both_modes_default_to_port_8080(self):
        """8443 did not reach this machine on the first room network."""
        bench, _ = self.run_main([])
        self.assertEqual(bench.call_args.kwargs["port"], 8080)
        _, ca = self.run_main(["--serve-ca"])
        self.assertEqual(ca.call_args.kwargs["port"], 8080)

    def test_main_serves_with_a_token_from_make_token(self):
        """R17-F08: the bench is started with make_token(), not some other token."""
        from unittest import mock
        with mock.patch.object(bench_server, "make_token", return_value="fixedtoken23"):
            bench, _ = self.run_main([])
        self.assertEqual(bench.call_args.kwargs["token"], "fixedtoken23")

    def test_the_token_has_no_look_alike_characters(self):
        """A hand-typed 1-for-l lost a whole set of runs on 2026-12-01."""
        tokens = {bench_server.make_token() for _ in range(200)}
        self.assertEqual(len(tokens), 200)
        for t in tokens:
            self.assertEqual(len(t), 12)
            self.assertTrue(set(t) <= set(bench_server.TOKEN_ALPHABET))
        self.assertFalse(set("l1IO0o") & set(bench_server.TOKEN_ALPHABET))
        self.assertEqual(bench_server.TOKEN_ALPHABET, bench_server.TOKEN_ALPHABET.lower())


if __name__ == "__main__":
    unittest.main()
