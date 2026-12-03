"""Tests for tools/verify_snapshot.py's closure check (R05-F11).

`model/` and `vendor/` are excluded from Git, so the provenance record is the
only thing that says what bytes they hold. These check that a file the record
does not list is reported, on a temporary tree rather than the real snapshot.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
from contextlib import redirect_stderr, redirect_stdout  # noqa: E402

from verify_snapshot import main, unexpected_files  # noqa: E402


class ClosureTest(unittest.TestCase):
    def _tree(self, root: Path, files: list[str]) -> None:
        for rel in files:
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")

    def test_a_fully_listed_tree_has_nothing_unexpected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._tree(root, ["model/a.gltf", "vendor/three/addons/b.js"])
            assets = [{"path": "model/a.gltf"},
                      {"path": "vendor/three/addons/b.js"}]
            self.assertEqual(unexpected_files(root, assets), [])

    def test_an_unlisted_file_under_vendor_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._tree(root, ["model/a.gltf", "vendor/three/addons/stray.js"])
            assets = [{"path": "model/a.gltf"}]
            self.assertEqual(unexpected_files(root, assets),
                             ["vendor/three/addons/stray.js"])

    def test_tracked_directories_are_left_to_git(self):
        """src/ is tracked, so Git already shows an extra file there."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._tree(root, ["src/extra.js"])
            self.assertEqual(unexpected_files(root, []), [])


class ExitCodeTest(unittest.TestCase):
    """R06-F05c: the exit status is what a release check gates on."""

    def _snapshot(self, root: Path, extra: list[str]) -> None:
        asset = root / "model" / "a.gltf"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(b"model")
        manifest = {"snapshot_version": "t", "created": "t", "assets": [{
            "path": "model/a.gltf", "source": "model/a.gltf",
            "sha256": hashlib.sha256(b"model").hexdigest(), "bytes": 5,
            "tracked_in_git": False}]}
        (root / "asset-provenance.json").write_text(json.dumps(manifest),
                                                    encoding="utf-8")
        for rel in extra:
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")

    def _main(self, root):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(["--quiet"], root=root)

    def test_a_complete_snapshot_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._snapshot(Path(tmp), [])
            self.assertEqual(self._main(Path(tmp)), 0)

    def test_speech_detector_files_are_covered_by_their_own_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._snapshot(root, ["vendor/vad/m.onnx"])
            (root / "tools").mkdir()
            rec = {"assets": [{"path": "vendor/vad/m.onnx", "sha256": hashlib.sha256(b"x").hexdigest()}]}
            (root / "tools" / "vad_assets.json").write_text(json.dumps(rec), encoding="utf-8")
            self.assertEqual(self._main(root), 0)
            (root / "vendor" / "vad" / "m.onnx").write_bytes(b"changed")
            self.assertEqual(self._main(root), 1, "a changed detector file fails")

    def test_a_derived_asset_checks_its_source_digest_not_its_own(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._snapshot(root, [])
            (root / "src.blend").write_bytes(b"blend")
            m = json.loads((root / "asset-provenance.json").read_text(encoding="utf-8"))
            m["assets"][0].update(source="src.blend", derived_by="tool",
                                  source_sha256=hashlib.sha256(b"blend").hexdigest())
            (root / "asset-provenance.json").write_text(json.dumps(m), encoding="utf-8")
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                self.assertEqual(main(["--quiet", "--baseline"], root=root), 0)
            self.assertNotIn("WARN", err.getvalue())

    def test_an_unexpected_file_exits_non_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._snapshot(Path(tmp), ["vendor/three/addons/stray.js"])
            self.assertEqual(self._main(Path(tmp)), 1)


if __name__ == "__main__":
    unittest.main()
