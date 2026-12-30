"""Offline checks with synthetic files. Never read or install the user's game."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

import engine


class BuilderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.game = self.root / "Моя игра & test" / "GTAIV"
        self.game.mkdir(parents=True)
        self.exe = self.game / "GTAIV.exe"
        self.exe.write_bytes(b"synthetic")
        self.base = self.root / "Builder"
        self.home = self.root / "user"
        self.kit = self.base / "kit"
        self.app = self.base / "app"
        self.app.mkdir(parents=True)
        self.home.mkdir()
        (self.kit / "source/fold8").mkdir(parents=True)
        (self.kit / "source/fold8/ce.json").write_text(json.dumps({"sha256": engine.digest(self.exe)}))
        self.info = {"schema": 1, "version": 1, "app": engine.PACKAGE, "files": {}}
        self.manifest = self.kit / "kit.json"
        self.pin()
        self.cancel = threading.Event()
        self.job = engine.Build(self.base, self.home, lambda *args: None, self.cancel)
        self.old = self.home / engine.NAME
        self.old.write_bytes(b"previous")
        self.addCleanup(self.unchanged)

    def pin(self):
        self.manifest.write_text(json.dumps(self.info))
        self.kit_id = engine.digest(self.manifest)
        (self.app / "kit.sha256").write_text(self.kit_id)

    def unchanged(self):
        self.assertEqual(self.exe.read_bytes(), b"synthetic")
        self.assertEqual(list(self.game.iterdir()), [self.exe])
        self.assertEqual(list(self.home.glob("build-*")), [])

    def test_root_parent_and_non_ascii(self):
        for folder in (self.game, self.game.parent):
            self.assertEqual(engine.locate(folder), self.game)

    def test_missing_and_ambiguous(self):
        (self.game.parent / "GTAIV.exe").touch()
        for folder in (self.root, self.game.parent):
            with self.assertRaisesRegex(ValueError, "containing"):
                engine.locate(folder)

    def test_no_build_inside_game(self):
        self.job.home = self.game / "output"
        with self.assertRaisesRegex(ValueError, "separate"):
            self.job.execute(self.game)

    def test_no_symlink_traversal(self):
        redirect = self.root / "link"
        try:
            redirect.symlink_to(self.game, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            engine.locate(redirect)

    def test_tampered_manifest(self):
        self.manifest.write_text("{}")
        with self.assertRaisesRegex(ValueError, "Wrong Builder"):
            self.job.execute(self.game)

    def test_tampered_payload(self):
        self.info["files"]["base.apk"] = "0" * 64
        (self.kit / "base.apk").touch()
        self.pin()
        with self.assertRaisesRegex(ValueError, "Corrupt kit"):
            self.job.execute(self.game)

    def test_missing_signing_identity_blocks_update(self):
        with patch.object(engine, "inventory", return_value=self.exe):
            with self.assertRaisesRegex(ValueError, "signing identity"):
                self.job.execute(self.game)
        self.assertEqual(self.old.read_bytes(), b"previous")
        self.assertFalse((self.home / "identity").exists())

    def test_lock(self):
        with engine.lock(self.home):
            with self.assertRaisesRegex(RuntimeError, "Another build"):
                with engine.lock(self.home):
                    self.fail("concurrent build")
        with engine.lock(self.home):
            pass

    def test_dispatch_must_be_complete(self):
        spec = dict(dispatch_count=2, dispatch_sha256=sha256(b"12345678\nABCDABCD").hexdigest())
        engine.check_functions("L_ABCDABCD\nother\nL_12345678\n", spec)
        for text in ("", "L_12345678\nL_12345678", "L_12345678", "L_12345678\nL_ABCDABCE"):
            with self.assertRaises(ValueError):
                engine.check_functions(text, spec)

    def test_cancel_before_start(self):
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            self.job.execute(self.game)
        self.assertEqual(self.old.read_bytes(), b"previous")

    def test_cancel_and_failure_preserve_previous_apk(self):
        def signed(*args):
            file = self.job.work / engine.NAME
            file.write_bytes(b"new")
            return file
        for error in (True, False):
            def check(*args):
                if error:
                    raise ValueError("verification")
                self.cancel.set()
            with (patch.object(engine, "inventory", return_value=self.exe),
                  patch.object(self.job, "signing_key", return_value=(None, None, "certificate")),
                  patch.object(self.job, "generate"), patch.object(self.job, "compile"),
                  patch.object(self.job, "link", return_value=self.exe),
                  patch.object(self.job, "sign", side_effect=signed),
                  patch.object(self.job, "verify", side_effect=check)):
                with self.assertRaises(ValueError if error else InterruptedError):
                    self.job.execute(self.game)
            self.assertEqual(self.old.read_bytes(), b"previous")

    def test_cache_hit_still_checks_signature_and_game(self):
        last = dict(certificate="ok", version=1, apk=engine.digest(self.old), kit=self.kit_id, native="hash")
        (self.home / "last.json").write_text(json.dumps(last))
        with (patch.object(engine, "inventory", return_value=self.exe) as inventory,
              patch.object(self.job, "signing_key", return_value=(None, None, "ok")),
              patch.object(self.job, "verify") as verify,
              patch.object(self.job, "generate", side_effect=AssertionError)):
            self.assertEqual(self.job.execute(self.game), self.old)
            inventory.assert_called_once()
            verify.assert_called_once_with(self.old, self.info, "ok", "hash")

    def test_reject_manifest_and_unsigned_payload_changes(self):
        good = ("package: name='org.librecityiv.android' versionCode='1'\n"
                "launchable-activity: name='com.gta4recomp.MainActivity'\n"
                "uses-permission: name='android.permission.VIBRATE'\n")
        cert = "1" * 64
        self.job.work = self.home
        self.info["files"]["classes.dex"] = sha256(b"dex").hexdigest()
        self.job.signer = lambda *a: f"Signer #1 certificate SHA-256 digest: {cert}\n"

        def verify(extra="", compressed=False, unwanted=False):
            self.job.run = lambda *a: good + extra
            for file in (self.old, self.kit / "base.apk"):
                with ZipFile(file, "w") as out:
                    out.writestr("resources.arsc", b"resource", compress_type=ZIP_DEFLATED if compressed else 0)
                    if file == self.old:
                        out.writestr("lib/arm64-v8a/" + engine.LIB, b"native")
                        out.writestr("classes.dex", b"dex")
                        if unwanted:
                            out.writestr("assets/private", b"no")
            self.job.verify(self.old, self.info, cert, sha256(b"native").hexdigest())
        verify()
        for extra in ("testOnly='1'", "application-debuggable", "uses-permission: name='android.permission.INTERNET'"):
            with self.assertRaisesRegex(ValueError, "manifest"):
                verify(extra)
        with self.assertRaisesRegex(ValueError, "resource"):
            verify(compressed=True)
        with self.assertRaisesRegex(ValueError, "contents"):
            verify(unwanted=True)


if __name__ == "__main__":
    unittest.main()
