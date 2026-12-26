"""Synthetic mesh, texture, state and register controls for the cutout audit."""
from pathlib import Path
import struct
import tempfile
import unittest

import alpha_draws as alpha
from frame_diff_test import pack
from visual_shaders_test import registers


def fixture(texture=33, vb=10, index=2, repeat=False, wrong_ps=False):
    records, candidates = [], {}

    def emit(name, *args):
        records.append(pack(len(records) + 1, name, args))

    def state(name, *args):
        emit("state." + name, *args, *([0] * (16 - len(args))))

    emit("frame.begin", 1)
    roles = ["cascade", "color"] + (["color"] if repeat else [])
    for role in roles:
        color = role == "color"
        emit("dev_draw_indexed_primitive", 1, 4, 0, 0, 6, index if color else 2, 2)
        state("rt01", 11 if color else 22)
        state("rt23")
        state("depth")
        state("test", *([0] * 8), 1, 6, 0)
        state("viewport")
        vs, v, ps, p = next(k for k, r in alpha.PAIRS.items() if r == role)
        words = []
        for stage, size, h in (("vs", vs, v), ("ps", ps, p)):
            fnv = int(h, 16)
            candidates[stage, size, fnv] = [dict(file=f + ".fxc") for f in
                                            ("gta_cutout_fence", "gta_default")]
            if color and stage == "ps" and wrong_ps:
                fnv ^= 1
            words.extend((42, size, fnv & 0xffffffff, fnv >> 32))
        state("shader", *words, 3, 5)
        state("tex", texture if color else 33)
        state("vb0", vb if color else 10, 0, 32, 1)
    emit("frame.end", len(roles), 0)
    return b"".join(records), candidates


class AlphaDrawsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.frame = Path(tmp.name) / "7.bin"
        self.regs = self.frame.with_suffix(".regs")

    def audit(self, regs=None, **options):
        blob, candidates = fixture(**options)
        self.frame.write_bytes(blob)
        return alpha.audit(self.frame, candidates, regs)

    def test_multiple_candidates_are_preserved(self):
        result = self.audit(repeat=True)
        self.assertEqual((result["color"], result["cascade"], result["s0_count"]), (2, 1, 1))
        group, = result["groups"]
        row = group["color"][0]
        self.assertEqual(row["alpha"], dict(alphaTest=1, alphaFunc=6, alphaRef=0))
        self.assertEqual(len(row["possible_files"]), 2)
        self.assertNotIn("ps_c39_x", row)

    def test_mismatch_and_absent_binding(self):
        for change in (dict(texture=11), dict(vb=9), dict(index=1), dict(wrong_ps=True)):
            self.assertEqual(self.audit(**change)["groups"], [])
        self.assertEqual(self.audit(texture=0)["groups"], [])

    def test_registers_by_draw_number(self):
        data = registers(2)
        struct.pack_into("<f", data, 12 + (256 + 39) * 16, 0.75)
        self.regs.write_bytes(registers(1) + data)
        self.assertEqual(self.audit(self.regs)["groups"][0]["color"][0]["ps_c39_x"], 0.75)
        for broken in (data[:-1], registers(1), registers(2, ps_hr=1)):
            self.regs.write_bytes(registers(1) + broken)
            with self.assertRaisesRegex(ValueError, "register"):
                self.audit(self.regs)


if __name__ == "__main__":
    unittest.main()
