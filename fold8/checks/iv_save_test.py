"""Synthetic, offline GTA IV CE slot checks."""
import errno
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import iv_save

LIMIT = 16 << 20


def fixture(title="Тест №1", missions=1, stats_size=0x1741, *, size=None):
    data = bytearray(0x110)
    name = title.encode("utf-16le")
    data[16:16+len(name)] = name
    for index in range(32):
        length = stats_size if index == 13 else 9 + index
        if index == 31 and size is not None:
            # Grow the last block so the trailer and both lengths stay valid.
            length = size - len(data) - 8
        data.extend(struct.pack("<5sI", b"BLOCK", length))
        payload = bytearray(length - 9)
        if index == 13:
            # Payload starts immediately after the four-byte section size.
            struct.pack_into("<i", payload, 0x45C, missions)
        data.extend(payload)
    data.extend(b"\0\0\0\0END\0")
    struct.pack_into("<II4x4s", data, 0, 57, len(data), b"SAVE")
    return data


def unpaired_surrogate():
    # A lone high surrogate (U+D800) followed by "A" and the title terminator.
    data = fixture("X")
    data[16:22] = b"\x00\xd8A\x00\x00\x00"
    return data


def oversized():
    # One byte over 16 MiB. The header claims the full length so only the size limit applies.
    data = fixture()
    data.extend(bytes(LIMIT + 1 - len(data)))
    struct.pack_into("<I", data, 4, len(data))
    return data


class SaveTests(unittest.TestCase):
    def test_title_stats_and_digest(self):
        data = fixture(missions=3)
        self.assertEqual(iv_save.inspect(data), dict(
            title="Тест №1", version=57, missions_passed=3, bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest()))

    def test_reject_unsupported_data(self):
        for data in (b"GTA4RP6_SUSPEND_GUARD_V1", fixture()[:-1], fixture(""),
                     fixture("TBoGT - Test"), fixture(missions=-1), fixture(stats_size=0x1729)):
            with self.assertRaises(ValueError):
                iv_save.inspect(data)

    def test_reject_bad_version_magic_blocks_and_trailer(self):
        for offset, replacement in ((0, b"\0"), (12, b"X"), (0x110, b"X"),
                                    (0x115, bytes(4)), (0x115, b"\xff" * 4),
                                    (-4, b"X")):
            data = fixture()
            data[offset:offset+len(replacement)] = replacement
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                iv_save.inspect(data)


class SaveCliTests(unittest.TestCase):
    command = [sys.executable, "-B", iv_save.__file__]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.slot = Path(tmp.name) / "SGTA400"

    def assert_rejected(self, path, reason, data=None):
        proc = subprocess.run([*self.command, path], input=data, capture_output=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout, b"")
        self.assertTrue(proc.stderr.startswith(b"Invalid IV slot: "), proc.stderr)
        self.assertIn(reason, proc.stderr)

    def assert_accepted(self, data):
        self.slot.write_bytes(data)
        result = subprocess.check_output([*self.command, self.slot])
        self.assertEqual(json.loads(result), iv_save.inspect(data))
        self.assertEqual(subprocess.check_output([*self.command, "-"], input=data), result)
        self.assertEqual(self.slot.read_bytes(), data)

    def test_cli_preserves_slot_and_rejects_backup(self):
        data = fixture()
        self.assert_accepted(data)
        backup = self.slot.rename(self.slot.with_suffix(".bak"))
        self.assert_rejected(backup, b"SGTA4NN")
        self.assertEqual(backup.read_bytes(), data)

    def test_unpaired_title_surrogate(self):
        for unit in (0xD800, 0xDC00):
            with self.subTest(unit=hex(unit)):
                data = fixture()
                struct.pack_into("<H", data, 16, unit)
                with self.assertRaises(ValueError):
                    iv_save.inspect(data)
                self.slot.write_bytes(data)
                self.assert_rejected(self.slot, b"utf-16")
                self.assert_rejected("-", b"utf-16", data)
                self.assertEqual(self.slot.read_bytes(), data)

    def test_size_limit(self):
        limit = 16 << 20
        data = fixture(title="Тест \U0001f697", size=limit)
        self.assertEqual(len(data), limit)
        self.assert_accepted(data)
        data = fixture(size=limit + 1)
        self.assertEqual(iv_save.inspect(data)["bytes"], limit + 1)
        self.slot.write_bytes(data)
        self.assert_rejected(self.slot, b"oversized")
        self.assert_rejected("-", b"Oversized slot", data)
        self.assertEqual(self.slot.read_bytes(), data)

    def test_symlink_to_valid_slot(self):
        data = fixture()
        self.slot.write_bytes(data)
        link = self.slot.with_name("SGTA401")
        try:
            link.symlink_to(self.slot.name)
        except (NotImplementedError, PermissionError) as error:
            self.skipTest(f"Symlinks unavailable: {error}")
        except OSError as error:
            if getattr(error, "winerror", None) == 1314 or error.errno in (errno.ENOSYS, errno.ENOTSUP):
                self.skipTest(f"Symlinks unavailable: {error}")
            raise
        self.assert_rejected(link, b"linked")
        self.assertEqual(link.readlink(), Path(self.slot.name))
        self.assertEqual(self.slot.read_bytes(), data)

    def test_reject_unpaired_surrogate_title(self):
        with self.assertRaises(ValueError):
            iv_save.inspect(unpaired_surrogate())


class CliRejectTests(unittest.TestCase):
    command = [sys.executable, "-B", iv_save.__file__]

    def assertRejected(self, arg, stdin=None, reason=b""):
        proc = subprocess.run([*self.command, arg], input=stdin, capture_output=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout, b"")
        self.assertIn(b"Invalid IV slot", proc.stderr)
        self.assertIn(reason, proc.stderr)

    def test_reject_malformed_and_oversized_slots(self):
        for name, data, reason in (("surrogate", unpaired_surrogate(), b"surrogate"),
                                   ("oversized", oversized(), b"versized")):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                slot = Path(tmp) / "SGTA401"
                slot.write_bytes(data)
                self.assertRejected(slot, reason=reason)
                self.assertRejected("-", bytes(data), reason)
                self.assertEqual(slot.read_bytes(), data)

    def test_reject_symlinked_slot(self):
        for name, data in (("valid", fixture()), ("surrogate", unpaired_surrogate()),
                           ("oversized", oversized())):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "SGTA400"
                target.write_bytes(data)
                link = Path(tmp) / "SGTA401"
                try:
                    os.symlink(target, link)
                except (OSError, NotImplementedError) as error:
                    self.skipTest(f"Symlinks unavailable: {error}")
                self.assertRejected(link, reason=b"linked")
                self.assertTrue(link.is_symlink())
                self.assertEqual(target.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
