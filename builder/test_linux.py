"""Portable Linux checks. No system configuration, game files or downloads."""
from hashlib import sha256
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import acquire
import engine
import sources


@patch.object(sys, "platform", "linux")
class LinuxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.addCleanup(acquire.download_folder.cache_clear)
        acquire.download_folder.cache_clear()

    def test_data_directory(self):
        with patch.object(Path, "home", return_value=self.root):
            for name in ("", "relative/path", str(self.root / "Мои файлы")):
                with self.subTest(name=name), patch.dict(os.environ, XDG_DATA_HOME=name):
                    base = Path(name) if Path(name).is_absolute() else self.root / ".local/share"
                    self.assertEqual(engine.data_home(), base / "librecity-iv-builder")

    def test_localized_downloads(self):
        path = self.root / "Мои загрузки"
        with patch.object(acquire.subprocess, "check_output", return_value=str(path) + "\n") as xdg:
            self.assertEqual(acquire.download_folder(), path)
            self.assertEqual(acquire.download_folder(), path)
            xdg.assert_called_once()

    def test_no_download_configuration(self):
        with patch.object(Path, "home", return_value=self.root):
            for answer in (FileNotFoundError(), str(self.root), "relative"):
                acquire.download_folder.cache_clear()
                with patch.object(acquire.subprocess, "check_output", side_effect=[answer]):
                    self.assertEqual(acquire.download_folder(), self.root / "Downloads")

    def test_linux_worker_locale(self):
        spec = self.root / "kit/source/fold8/ce.json"
        spec.parent.mkdir(parents=True)
        spec.write_text("{}")
        job = engine.Build(self.root, self.root / "work", None, None)
        self.assertEqual(job.env["LC_ALL"], "C.UTF-8")

    def test_download_size_hash_and_transport(self):
        payload = b"example"
        url = "https://example.org/mod.zip"
        row = (url, len(payload), sha256(payload).hexdigest())
        with patch.dict(sources.DIRECT, test=[row]), patch("urllib.request.build_opener") as opener:
            for data, error in ((payload, ""), (b"partial", "digest"), (b"x", "Incomplete"),
                                (payload + b"x", "size")):
                with self.subTest(data=data), tempfile.TemporaryDirectory() as temp:
                    opener.return_value.open.return_value = io.BytesIO(data)
                    def fetch():
                        return sources.fetch("test", Path(temp), lambda *_: None, lambda: None)
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            fetch()
                    else:
                        self.assertEqual(fetch().read_bytes(), payload)
            redirects = opener.call_args.args[0]
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                redirects.redirect_request(None, None, 302, "", {}, "http://example.org/mod.zip")
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                sources.transfer("file:///input", self.root / "bad", 1, None, None)

    def test_interrupt_download(self):
        path = self.root / "download"
        def cancel():
            raise InterruptedError()
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b"data")
            with self.assertRaises(InterruptedError):
                sources.transfer("https://example.org/mod.zip", path, 4, None, cancel)
            self.assertEqual(path.stat().st_size, 0)
