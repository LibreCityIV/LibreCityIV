"""Synthetic archives only. No game, third-party mod or network access."""
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

import archives


HAS_BSDTAR = sys.platform in ("darwin", "linux") and archives._bsdtar().is_file()


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "Данные 1.ZIP"
        self.seen = []

    def collect(self, stream, size):
        data = stream.read(size)
        self.assertEqual(len(data), size)
        self.assertEqual(stream.read(1), b"")
        self.seen.append(data)

    def test_sizes_paths_links_and_duplicates(self):
        with zipfile.ZipFile(self.path, "w") as archive:
            for path in ("../escape", "/absolute", "C:\\outside", "sub\\..\\x"):
                archive.writestr(path, b"bad")
            for name, mode in (("link", stat.S_IFLNK), ("pipe", stat.S_IFIFO)):
                item = zipfile.ZipInfo(name)
                item.external_attr = (mode | 0o777) << 16
                archive.writestr(item, b"bad")
            archive.writestr("dir/", b"")
            archive.writestr("dir/unknown", b"size")
            archive.writestr("dir/one", b"one")
            archive.writestr("two", b"two", compress_type=zipfile.ZIP_DEFLATED)
        archives.read(self.path, {0, 3}, self.collect, lambda: None)
        self.assertEqual(self.seen, [b"one", b"two"])
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_vf_style_split_inside_payload_and_directory(self):
        name = "Installation through Fusion Overloader/update/Various Fixes/VariousFixes.img"
        data = bytes(range(256)) * 100
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
        raw = self.path.read_bytes()
        first = self.path.with_suffix(".zip.001")
        for cuts in ((100, 200), (2, len(raw)-7), (80, raw.index(b"PK\x01\x02")+3)):
            i, j = cuts
            for n, segment in enumerate((raw[:i], raw[i:j], raw[j:]), 1):
                first.with_suffix(f".{n:03}").write_bytes(segment)
            archives.read(first, {len(data)}, self.collect, lambda: None)
        self.assertEqual(self.seen, [data] * 3)
        first.with_suffix(".002").unlink()
        with self.assertRaises(ValueError):
            archives.read(first, {len(data)}, self.collect, lambda: None)

    def test_invalid_missing_corrupt_and_cancel(self):
        for suffix in (".zip", ".rar", ".7z", ".zip.002", ".exe"):
            bad = self.path.with_suffix(suffix)
            bad.write_bytes(b"not an archive")
            with self.assertRaises(ValueError):
                archives.read(bad, {4}, self.collect, lambda: None)
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("data", b"hello")
        self.path.write_bytes(self.path.read_bytes().replace(b"hello", b"jello"))
        with self.assertRaises(ValueError):
            archives.read(self.path, {5}, self.collect, lambda: None)
        with self.assertRaises(InterruptedError):
            archives.read(self.path, {5}, self.collect, self.cancel)
        self.assertFalse(self.seen)

    @staticmethod
    def cancel():
        raise InterruptedError

    def test_linked_source(self):
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("test", b"asset")
        link = self.root / "link.zip"
        try:
            link.symlink_to(self.path)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            archives.read(link, {5}, self.collect, lambda: None)
        self.assertFalse(self.seen)

    def test_destination_error_reaches_caller(self):
        def fail(stream, size):
            raise OSError("disk full")

        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("asset", b"stored")
        with self.assertRaisesRegex(OSError, "disk full"):
            archives.read(self.path, {6}, fail, lambda: None)

    def test_linux_uses_bundled_bsdtar_or_system_bsdtar(self):
        helper = self.root / "archive-tools/bsdtar"
        with patch.object(sys, "platform", "linux"), patch.object(
                archives, "__file__", str(self.root / "app/archives.py")):
            self.assertEqual(archives._bsdtar(), Path("/usr/bin/bsdtar"))
            helper.parent.mkdir()
            helper.touch()
            self.assertEqual(archives._bsdtar(), helper.resolve())

    @unittest.skipUnless(HAS_BSDTAR, "requires bsdtar with RAR support")
    def test_system_rar_stream(self):
        # A stored RAR4 member, generated entirely from synthetic bytes.
        def header(kind, flags, body=b""):
            block = struct.pack("<BHH", kind, flags, len(body) + 7) + body
            return struct.pack("<H", zlib.crc32(block) & 0xffff) + block

        path = self.root / "example.rar"
        data = b"hello"
        fields = struct.pack("<IIBIIBBHI", 5, 5, 3, zlib.crc32(data), 0x51c20000, 20, 0x30, 4, 0o100644)
        path.write_bytes(b"Rar!\x1a\x07\x00" + header(0x73, 0, bytes(6)) +
                         header(0x74, 0x8000, fields + b"item") + data + header(0x7b, 0))
        archives.read(path, {5}, self.collect, lambda: None)
        self.assertEqual(self.seen, [data])

    @unittest.skipUnless(HAS_BSDTAR, "requires bsdtar with 7zip writer")
    def test_system_7z_stream_and_abort(self):
        path = self.root / "мод 7.7z"
        (self.root / "a").write_bytes(b"abc")
        (self.root / "b").write_bytes(b"x" * (2 << 20))
        (self.root / "c").symlink_to("a")
        subprocess.run([archives._bsdtar(), "-cf", path, "--format", "7zip", "a", "b", "c"],
                       cwd=self.root, check=True, timeout=10)
        archives.read(path, {0, 3}, self.collect, lambda: None)
        self.assertEqual(self.seen, [b"abc"])
        with self.assertRaises(InterruptedError):
            archives.read(path, {3, 2 << 20}, lambda *_: self.cancel(), lambda: None)
        path.write_bytes(path.read_bytes()[:20])
        with self.assertRaises(ValueError):
            archives.read(path, {3}, self.collect, lambda: None)


if __name__ == "__main__":
    unittest.main()
