"""Synthetic, offline GTA IV CE slot checks."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import iv_save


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


if __name__ == "__main__":
    unittest.main()
