"""Speech-detector assets (M1-ipad-010): the pinned manifest, the fetch tool,
and what the bench server agrees to serve from vendor/.

No internet: downloads go through a fake opener. The server runs on
loopback with temporary files.
"""
import hashlib
import http.client
import io
import json
import re
import threading
from contextlib import redirect_stdout
from unittest import mock
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import bench_server  # noqa: E402
import fetch_vad_assets as fva  # noqa: E402


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def make_root(tmp: Path, assets: list[dict], files: dict[str, bytes]) -> Path:
    (tmp / "tools").mkdir(parents=True, exist_ok=True)
    (tmp / "tools" / "vad_assets.json").write_text(json.dumps({"assets": assets}), encoding="utf-8")
    for rel, data in files.items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    return tmp


PINNED_URL = re.compile(
    r"^https://(cdn\.jsdelivr\.net/npm/[a-z0-9-]+@\d+\.\d+\.\d+/"
    r"|raw\.githubusercontent\.com/[\w.-]+/[\w.-]+/[0-9a-f]{40}/)")


class ManifestTest(unittest.TestCase):
    def test_the_pin_pattern_rejects_loose_versions_and_branches(self):
        for loose in ("https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31/dist/a.mjs",
                      "https://cdn.jsdelivr.net/npm/onnxruntime-web@latest/dist/a.mjs",
                      "https://cdn.jsdelivr.net/npm/onnxruntime-web@^1.31.1/dist/a.mjs",
                      "https://cdn.jsdelivr.net/npm/onnxruntime-web/dist/a.mjs",
                      "https://raw.githubusercontent.com/o/r/main/a.onnx",
                      "https://raw.githubusercontent.com/o/r/v6.2.3/a.onnx",
                      "https://raw.githubusercontent.com/o/r/5cd79456/a.onnx"):
            self.assertNotRegex(loose, PINNED_URL)
        self.assertRegex("https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/a.mjs", PINNED_URL)

    def test_the_real_manifest_is_pinned_and_stays_in_vendor(self):
        assets = fva.load_manifest()
        self.assertGreaterEqual(len(assets), 9)
        names = " ".join(a["path"] for a in assets)
        for needed in ("ort-1.31.1/ort.wasm.min.mjs", "ort-1.31.1/ort-wasm-simd-threaded.wasm",
                       "ort-1.22.0/ort.wasm.min.mjs", "silero-v6.2.3/silero_vad.onnx",
                       "ten-vad-877d9cf/ten_vad.wasm", "ten-vad-877d9cf/LICENSE",
                       "silero-v6.2.3/LICENSE"):
            self.assertIn(needed, names)
        for a in assets:
            self.assertTrue(a["url"].startswith("https://"), a["url"])
            # Pinned (R28-F02): an allow-list, not a deny-list. npm files name
            # an exact x.y.z version; GitHub files name a full 40-hex commit.
            self.assertRegex(a["url"], PINNED_URL)

    def test_paths_outside_vendor_are_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            for bad in ("../x.wasm", "tools/x.wasm", "/abs/x.wasm", "vendor/../../x.wasm"):
                root = make_root(Path(t), [{"name": "x", "url": "https://e/x", "path": bad,
                                            "sha256": "0" * 64}], {})
                with self.assertRaises(ValueError, msg=bad):
                    fva.load_manifest(root / "tools" / "vad_assets.json")


class FetchTest(unittest.TestCase):
    class _Resp:
        def __init__(self, data):
            self.data = data

        def read(self):
            return self.data

    def test_a_matching_download_is_kept_and_a_mismatch_is_not(self):
        good = b"model bytes"
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            a = {"name": "m", "url": "https://e/m", "path": "vendor/vad/m.onnx", "sha256": sha(good)}
            self.assertEqual(fva.check(a, root), "missing")
            fva.fetch(a, root, opener=lambda url, timeout: self._Resp(good))
            self.assertEqual(fva.check(a, root), "ok")
            (root / a["path"]).write_bytes(b"tampered")
            self.assertEqual(fva.check(a, root), "mismatch")
            b = dict(a, path="vendor/vad/n.onnx")
            with self.assertRaises(ValueError):
                fva.fetch(b, root, opener=lambda url, timeout: self._Resp(b"other"))
            self.assertFalse((root / b["path"]).exists())
            self.assertFalse((root / (b["path"] + ".part")).exists())


class FetchCliTest(unittest.TestCase):
    def test_check_never_downloads(self):
        """R26-F08: --check reports missing files and does not fetch them."""
        with tempfile.TemporaryDirectory() as t:
            root = make_root(Path(t), [{"name": "m", "url": "https://e/m", "path": "vendor/vad/m.onnx",
                                        "sha256": sha(b"x")}], {})
            with mock.patch.object(fva, "ROOT", root),                     mock.patch.object(fva, "MANIFEST", root / "tools" / "vad_assets.json"),                     mock.patch.object(fva, "fetch", side_effect=AssertionError("downloaded")),                     redirect_stdout(io.StringIO()) as out:
                self.assertEqual(fva.main(["--check"]), 1)
            self.assertIn("missing", out.getvalue())


class VendorRoutesTest(unittest.TestCase):
    def test_only_verified_runtime_files_are_served(self):
        files = {"vendor/vad/a.wasm": b"wasm", "vendor/vad/b.mjs": b"js",
                 "vendor/vad/c.onnx": b"onnx", "vendor/vad/LICENSE": b"MIT",
                 "vendor/vad/bad.wasm": b"changed"}
        assets = [{"name": k, "url": "https://e/" + k, "path": k, "sha256": sha(v)}
                  for k, v in files.items() if k != "vendor/vad/bad.wasm"]
        assets.append({"name": "bad", "url": "https://e/bad", "path": "vendor/vad/bad.wasm",
                       "sha256": sha(b"original")})
        assets.append({"name": "gone", "url": "https://e/gone", "path": "vendor/vad/gone.wasm",
                       "sha256": sha(b"x")})
        assets.append({"name": "esc", "url": "https://e/esc", "path": "../esc.js", "sha256": sha(b"x")})
        with tempfile.TemporaryDirectory() as t:
            root = make_root(Path(t), assets, files)
            routes, problems = bench_server.vendor_routes(root)
        self.assertEqual(sorted(routes), ["/bench/vendor/vad/a.wasm", "/bench/vendor/vad/b.mjs",
                                          "/bench/vendor/vad/c.onnx"])
        self.assertEqual(routes["/bench/vendor/vad/a.wasm"][1], "application/wasm")
        self.assertEqual(routes["/bench/vendor/vad/a.wasm"][2], sha(b"wasm"))
        self.assertTrue(routes["/bench/vendor/vad/b.mjs"][1].startswith("text/javascript"))
        self.assertEqual(routes["/bench/vendor/vad/c.onnx"][1], "application/octet-stream")
        joined = "\n".join(problems)
        self.assertIn("bad.wasm: SHA-256 does not match", joined)
        self.assertIn("gone.wasm: missing", joined)
        self.assertIn("esc.js: outside vendor/", joined)
        self.assertNotIn("LICENSE", " ".join(routes))

    def test_no_manifest_means_nothing_served(self):
        with tempfile.TemporaryDirectory() as t:
            routes, problems = bench_server.vendor_routes(Path(t))
        self.assertEqual(routes, {})
        self.assertTrue(problems)

    def test_probe_page_routes_and_manifest_digest(self):
        r = bench_server.routes()
        for path in ("/bench/vad.html", "/bench/vad.js", "/bench/vad_core.js"):
            self.assertIn(path, r)
            self.assertTrue(r[path][0].exists(), path)
        d = bench_server.bench_digests()
        self.assertEqual(d["tools/vad_assets.json"],
                         sha((ROOT / "tools" / "vad_assets.json").read_bytes()))
        self.assertIn("src/bench/vad_core.js", d)
        self.assertIn("src/bench/vad_reference.json", d)
        self.assertEqual(r["/bench/vad_reference.json"][1], "application/json")
        # Vendor files are identified by the manifest, not rehashed per result.
        self.assertFalse(any(k.startswith("vendor/") for k in d))


    def test_main_prints_what_it_will_not_serve(self):
        """R26-F08: a refused asset is announced when the server starts."""
        class Fake:
            RequestHandlerClass = type("H", (), {"cfg": {"vendor_problems": ["vendor/vad/x.wasm: missing"]}})

            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                pass

        with tempfile.TemporaryDirectory() as tmp,                 mock.patch.object(bench_server, "CERT_DIR", Path(tmp)),                 mock.patch.object(bench_server, "make_server", return_value=Fake()),                 redirect_stdout(io.StringIO()) as out:
            bench_server.make_certs(Path(tmp), ["127.0.0.1"], ["localhost"])
            self.assertEqual(bench_server.main(["--ip", "127.0.0.1"]), 0)
        self.assertIn("not served: vendor/vad/x.wasm: missing", out.getvalue())
        self.assertIn("/bench/vad.html?t=", out.getvalue())


class RunningServerVendorTest(unittest.TestCase):
    """The server, running on loopback, serves verified vendor files and
    refuses one changed after it started (R26-F04, F08)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = b"wasm bytes"
        self.root = make_root(Path(self.tmp.name),
                              [{"name": "w", "url": "https://e/w", "path": "vendor/vad/w.wasm",
                                "sha256": sha(self.data)}],
                              {"vendor/vad/w.wasm": self.data})
        self.httpd = bench_server.make_server(bind="127.0.0.1", port=0, hosts=["x"], token="t",
                                              out=self.root / "runs", root=self.root, quiet=True,
                                              read_timeout=1.0)
        self.host = f"127.0.0.1:{self.httpd.server_address[1]}"
        cfg = self.httpd.RequestHandlerClass.cfg
        cfg["hosts"] = {self.host}
        cfg["origins"] = {f"http://{self.host}"}
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection(*self.host.split(":"))
        c.request("GET", path, headers={"Host": self.host})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, r.getheader("Content-Type"), body

    def test_served_then_refused_after_a_change(self):
        status, ctype, body = self.get("/bench/vendor/vad/w.wasm")
        self.assertEqual((status, ctype, body), (200, "application/wasm", self.data))
        cfg = self.httpd.RequestHandlerClass.cfg
        self.assertEqual(cfg["served"]["/bench/vendor/vad/w.wasm"], sha(self.data))
        self.assertIn("/bench/vendor/vad/w.wasm", cfg["served_at"])
        # Both travel with the next result (R27-F02).
        c = http.client.HTTPConnection(*self.host.split(":"))
        c.request("POST", "/api/result?t=t", body=json.dumps({"kind": "x"}).encode(),
                  headers={"Host": self.host, "Origin": f"http://{self.host}",
                           "Content-Type": "application/json"})
        name = json.loads(c.getresponse().read())["saved"]
        c.close()
        saved = json.loads((self.root / "runs" / name).read_text(encoding="utf-8"))["server"]
        self.assertEqual(saved["bench_files_served_sha256"]["/bench/vendor/vad/w.wasm"], sha(self.data))
        self.assertIn("/bench/vendor/vad/w.wasm", saved["bench_files_served_at_utc"])
        served_at = cfg["served_at"]["/bench/vendor/vad/w.wasm"]
        (self.root / "vendor" / "vad" / "w.wasm").write_bytes(b"changed after start")
        self.assertEqual(self.get("/bench/vendor/vad/w.wasm")[0], 500)
        # A refused file is not recorded as served (R28-F02): the record still
        # shows the last bytes actually given, at the time they were given.
        self.assertEqual(cfg["served"]["/bench/vendor/vad/w.wasm"], sha(self.data))
        self.assertEqual(cfg["served_at"]["/bench/vendor/vad/w.wasm"], served_at)
        # Nothing outside the manifest is reachable under vendor/.
        (self.root / "vendor" / "vad" / "other.wasm").write_bytes(b"x")
        self.assertEqual(self.get("/bench/vendor/vad/other.wasm")[0], 404)


if __name__ == "__main__":
    unittest.main()
