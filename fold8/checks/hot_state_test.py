"""Small synthetic instruction and sampling checks. No external binaries."""
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import hot_state as hot
from host_samples_test import sample, report


NAME = "L_01111111"
DUMP = """0000000000000100 <L_01111111>:
 100:   mov x19, x0
 104:   ldr s1, [x19, #0x90]
 108:   fmul s1, s1, s1
 10c:   stp w1, w2, [x19]
 110:   ldp x20, x19, [sp, #0x20]
 114:   ret
"""


class HotStateTest(unittest.TestCase):
    def test_bounds_and_aliases(self):
        for offset, expected in [(0x1c, "load_gpr"), (0x20, "load_eip_flags"),
                                 (0x40, "load_fpu_and_segments"), (0x90, "load_xmm"),
                                 (0x10c, "load_xmm"), (0x110, "other")]:
            self.assertEqual(hot.classify("ldr", f"w9, [x19, #{offset:#x}]"), expected)
        for arg in ("x1, [x9]", "x1, [x19, w2, uxtw]", "x1, [x19, #-0x8]"):
            self.assertEqual(hot.classify("ldr", arg), "other")
        for op in ("yield", "dmb", "ldaxr", "stlxr", "wfe", "casal", "ldaddal"):
            self.assertEqual(hot.classify(op, ""), "sync_opcode")

    def test_bad_library_and_incomplete_dump(self):
        with patch.object(hot.archive, "digest", return_value="wrong"):
            with self.assertRaisesRegex(ValueError, "unstripped"):
                hot.disassemble(Path("fake"))
        with patch.object(hot.archive, "digest", return_value=hot.SHA), \
             patch.object(hot.archive, "toolchain", return_value=Path(".")), \
             patch.object(hot.subprocess, "check_output", return_value="Build ID: other"):
            with self.assertRaisesRegex(ValueError, "Build ID"):
                hot.disassemble(Path("fake"))
        for bad in (DUMP.replace("x19, x0", "x18, x0"), DUMP.replace("104:", "108:"),
                    DUMP.replace("s1, [x19", "x19, [x19"), DUMP.split("114:")[0],
                    DUMP.replace("0x90]", "0x90]!")):
            with self.assertRaises(ValueError):
                hot.parse_dump(bad, {NAME: 24})

    def test_static_and_sample_counts(self):
        blocks = hot.parse_dump(DUMP, {NAME: 24})
        rows = [sample(NAME, "GTA4_W32_8910", pc=x) for x in (0x104, 0x104, 0x108, 0x10c)]
        text = report(*rows, sample(NAME, library="unrelated.so", pc=0x104))
        data = hot.report(StringIO(text), blocks)
        self.assertEqual(data["sites"]["state"], 2)
        self.assertEqual(data["samples"]["state"], 3)
        self.assertEqual(data["samples"]["fp_arithmetic_compare"], 1)
        self.assertEqual(data["samples"]["state_pct"], 75)
        self.assertEqual(data["state_process_pct"], 60)
        self.assertEqual(data["selected_worker_samples"], 4)
        self.assertNotIn("8910", json.dumps(data))
        for bad in (text.replace("104", "105"), text.replace("lost_count: 0", "lost_count: 2"),
                    text.replace(NAME, "L_02222222")):
            with self.assertRaises(ValueError):
                hot.report(StringIO(bad), blocks)


if __name__ == "__main__":
    unittest.main()
