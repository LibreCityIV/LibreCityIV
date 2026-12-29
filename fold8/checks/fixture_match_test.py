"""Synthetic packages exercise the build record and ZIP comparison without an SDK."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import apk
import build_record as record
import fixture_match
import native_inputs


class FixtureMatchTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        dxvk = patch.object(apk, "verify_dxvk")  # no real driver in the synthetic ZIP
        dxvk.start()
        self.addCleanup(dxvk.stop)

    def build(self, root, *, revision="a", resource=b"same", game=False):
        folder = self.work / root
        folder.mkdir()
        tmp = folder / "signed.apk"
        with zipfile.ZipFile(tmp, "w") as z:
            z.writestr("AndroidManifest.xml", b"manifest")
            z.writestr("classes.dex", b"dex")
            z.writestr("resources.arsc", resource)
            z.writestr("lib/arm64-v8a/libdxvk_d3d9.so", b"dxvk")
            z.writestr("META-INF/FOLD8DEB.RSA", root)
        deps = record.seal(schema=native_inputs.SCHEMA, builder="android_deps", variant="game",
                           recipe={}, tools={}, inputs={}, sdl_pkgconfig="")
        inputs = dict(commit=revision*40, fixture=not game, archive=None, archive_sha256=None,
                      turnip_sha256=None, mode="OFF", dependencies=deps)
        library = {"packaged_sha256": hashlib.sha256(b"dxvk").hexdigest()}
        out = dict(apk_sha256=record.digest(tmp), dex_sha256=hashlib.sha256(b"dex").hexdigest(),
                   certificate_sha256=record.identity(root), libraries={"libdxvk_d3d9.so": library})
        return apk.publish(tmp, folder / "fold8-fixture.apk", inputs, out)

    def test_compare(self):
        first = self.build("one")
        self.assertEqual(fixture_match.compare(first, self.build("two"))[0], 4)
        for kwargs, error in [({"revision": "b"}, "inputs"), ({"resource": b"changed"}, "resources.arsc"),
                              ({"game": True}, "game")]:
            with self.subTest(case=error), self.assertRaisesRegex(SystemExit, error):
                fixture_match.compare(first, self.build(error, **kwargs))
        with self.assertRaisesRegex(SystemExit, "separate"):
            fixture_match.compare(first, first)

    def test_record_pairing(self):
        path = self.build("old")
        other = self.build("new")
        path.write_bytes(other.read_bytes())
        with self.assertRaisesRegex(SystemExit, "record"):
            fixture_match.compare(path, other)
        (self.work / "new/fold8-fixture.apk").write_bytes(b"partial")
        with self.assertRaisesRegex(SystemExit, "record"):
            fixture_match.fixture(other)


if __name__ == "__main__":
    unittest.main()
