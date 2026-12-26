"""Synthetic, offline GTA IV CE slot checks."""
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


def fixture(title="Тест №1", missions=1, stats_size=0x1741):
    data = bytearray(0x110)
    name = title.encode("utf-16le")
    data[16:16+len(name)] = name
    for index in range(32):
        length = stats_size if index == 13 else 9 + index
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

    def test_cli_preserves_slot_and_rejects_backup(self):
        command = [sys.executable, "-B", iv_save.__file__]
        data = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "SGTA400"
            slot.write_bytes(data)
            result = subprocess.check_output([*command, slot])
            self.assertEqual(json.loads(result), iv_save.inspect(data))
            self.assertEqual(subprocess.check_output([*command, "-"], input=data), result)
            self.assertEqual(slot.read_bytes(), data)
            backup = slot.rename(slot.with_suffix(".bak"))
            proc = subprocess.run([*command, backup], capture_output=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn(b"SGTA4NN", proc.stderr)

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
