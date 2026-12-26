"""Synthetic switches only. These tests require neither Capstone nor an executable."""
import struct
import unittest

import ce  # Adds the clone root to sys.path.
from tools.lift.jump_tables import SCAN_LIMIT, resolve_jumptable


class GuardedSwitch(unittest.TestCase):
    def setUp(self):
        self.jump, self.table, n = 32, 5000, SCAN_LIMIT + 3
        self.mem = bytearray(9000)
        first = self.jump + 7
        self.targets = list(range(first, first + n * 6, 6))
        self.mem[self.jump-12:first] = struct.pack("<2sI2sI3sI", b"\x90\x3d", n-1, b"\x0f\x87",
                                                7 + 6*n, b"\xff\x24\x85", self.table)
        self.mem[first:first+6*n] = b"\xb8\x00\x00\x00\x00\xc3" * n
        self.reloc = set()
        # Extra adjacent, relocated slot with a perfectly valid code target.
        for i, t in enumerate(self.targets + [first]):
            pos = self.table + 4*i
            struct.pack_into("<I", self.mem, pos, t)
            self.reloc.add(pos)

    def decode(self):
        return resolve_jumptable(self.table, 0, self.table, self.reloc,
                                 lambda p, n: self.mem[p:p+n], self.jump)

    def test_exact_bound(self):
        self.assertEqual(self.decode(), self.targets)
        self.mem[self.jump-12:self.jump-10] = b"\x81\xf9"
        self.mem[self.jump+2] = 0x8d
        self.assertEqual(self.decode(), self.targets)

    def test_missing_proof(self):
        for offset in (-11, -5, -4, 2, 3):
            self.mem[self.jump+offset] ^= 8
            with self.assertWarnsRegex(UserWarning, "adjacent"):
                self.assertEqual(self.decode(), self.targets[:SCAN_LIMIT])
            self.mem[self.jump+offset] ^= 8

    def test_incomplete(self):
        self.reloc.remove(self.table + 4*SCAN_LIMIT)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.decode()

    def test_bad_boundary(self):
        self.mem[self.targets[-1]+5] = 0
        with self.assertRaisesRegex(ValueError, "boundaries"):
            self.decode()

    def test_wrong_destination(self):
        self.mem[self.table + 4*SCAN_LIMIT] ^= 1
        with self.assertRaisesRegex(ValueError, "unexpected case"):
            self.decode()
