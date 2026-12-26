"""Check the C/C++ import classifier against the offline IV reader."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import iv_save
from iv_save_test import fixture

ROOT = Path(__file__).resolve().parents[2]
PROBE = r"""
#include "runtime/win32/iv_slot.h"
#include <stdio.h>
int main(void) {
    unsigned char bytes[65536];
    size_t n = fread(bytes, 1, sizeof(bytes), stdin);
    if (!feof(stdin) || ferror(stdin)) return 2;
    switch (gta4_classify_slot(bytes, n)) {
        case GTA4_SLOT_UNKNOWN: puts("unknown"); break;
        case GTA4_SLOT_INVALID: puts("invalid"); break;
        case GTA4_SLOT_IV_STRUCTURED: puts("IV"); break;
    }
}
"""


@unittest.skipUnless(shutil.which("clang++"), "requires clang++")
class SlotClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = Path(tmp.name) / "classifier"
        subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I", ROOT,
                        "-x", "c++", "-", "-o", cls.exe], input=PROBE.encode(), check=True)

    def check(self, data, result):
        out = subprocess.check_output([self.exe], input=data, timeout=5)
        self.assertEqual(out.strip(), result)
        if result == b"IV":
            self.assertEqual(iv_save.inspect(data)["bytes"], len(data))
        else:
            with self.assertRaises(ValueError):
                iv_save.inspect(data)

    def test_structured(self):
        for title in ("Тест №1", "Test \U0001f697"):
            self.check(fixture(title), b"IV")

    def test_unknown(self):
        for data in (b"?", fixture()[:15], fixture("TLAD - Test")[:30], fixture("TBoGT - Test")[:32],
                     fixture("TLAD - Test")[:-1], fixture("TBoGT - Test"),
                     fixture(stats_size=0x1729)):
            self.check(data, b"unknown")
        for offset in (0, 12):
            data = fixture()
            data[offset] ^= 1
            self.check(data, b"unknown")

    def test_invalid(self):
        for n in (16, 17, 64, 65, 200, 201):
            self.check(fixture()[:n], b"invalid")
        for data in (b"", fixture()[:0x110], fixture()[:0x118], fixture()[:-1],
                     fixture(""), fixture(missions=-1)):
            self.check(data, b"invalid")
        for offset, value in ((16, b"\x00\xd8"), (16, b"\x00\xdc"), (16, b"x" * 256),
                              (4, bytes(4)), (0x115, bytes(4)), (0x115, b"\xff" * 4),
                              (0x110, b"X"), (0x119, b"X"), (-4, b"X")):
            data = fixture()
            data[offset:offset+len(value)] = value
            self.check(data, b"invalid")


if __name__ == "__main__":
    unittest.main()
