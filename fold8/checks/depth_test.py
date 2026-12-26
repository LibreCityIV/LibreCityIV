"""Small synthetic INTZ captures, no device or private data required."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import depth
import frame_diff


class DepthTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "9.bin"
        self.rows = []
        self.commands = []
        self.add("frame.begin", 1)
        self.draw(1, (0, 1), 0xe8de5aa0947a5e98, 1, 8)
        self.draw(2, (2,), 0x9cc79ab9b9aa4e2b, 0, 4)
        self.add("frame.end", 2, 0)
        self.z(0, 0x01000001, 0x02000003, 0x01000001, 0xffffffff)
        self.z(1, 0x01000003, 0x01000003, 0x02000002, 0xffffffff)
        self.z(2, 0x01000001, 0x02000003, 0x02000002, 0xffffffff)

    def z(self, stage, *values):
        file = self.path.with_name(f"9-{2 if stage == 2 else 1}-{stage}.z24")
        file.write_bytes(struct.pack(f"<{len(values)}I", *values))

    def add(self, op, *args):
        self.rows.append([op, list(args), 0])

    def draw(self, n, stages, ps, write, compare):
        for i in range(16):
            self.add("inputs.register", n, 0, i, *([0] * 8))
        half = 0x3f000000
        self.add("inputs.register", n, 1, 66, 0, 0, half, half, 0, 0, half, half)
        for offset, kind, usage in ((0, 2, 0), (12, 2, 3), (24, 4, 10), (28, 1, 5)):
            self.add("inputs.element", n, 0, offset, kind, usage, 0)
        one = 0x3f800000
        for i, (x, y) in enumerate(((0, 0), (0, one), (one, 0), (0, one), (one, one), (one, 0))):
            self.add("inputs.v", n, i, x, y, 0, 0, 0, 0, 0xffffffff, x, y)
        self.add("inputs.stream", n, 17, n * 216, 36)
        for stage in stages:
            self.add("inputs.z", n, stage, 31 if stage else 32, 2, 2, 0x5a544e49, 16 if stage else 8)
        self.add("dev_draw_primitive", 12, 4, 0, 2)
        states = {
            "state.rt01": [7, 2, 2, 113],
            "state.depth": [31, 2, 2, 0x5a544e49, 0, 0, 1, write, compare],
            "state.shader": [8, 24, 0, 0, 9, 20, ps & 0xffffffff, ps >> 32, 77],
            "state.tex": [19],
            "state.vb0": [17, n * 216, 36, 1],
        }
        for key in frame_diff.GROUPS[:8]:
            args = states.get(key, [])
            self.add(key, *args, *([0] * (16 - len(args))))
        self.commands.append(dict(frame=9, ordinal=n, d3d9="DrawPrimitive", op="vkCmdDraw",
                                  first=0, count=6, instances=1, extent=[2, 2], rt0=21, ds=22,
                                  vkCmdBindPipeline=52, vkCmdBeginRendering=81,
                                  depthTest=1, depthWrite=write, depthCompare=compare - 1))

    def write(self):
        with self.path.open("wb") as stream:
            for i, (op, args, hr) in enumerate(self.rows, 1):
                stream.write(frame_diff.RECORD.pack(i, 2, 9, i, hr, len(args), op.encode(),
                                                    *args, *([0] * (16 - len(args)))))
        self.path.with_suffix(".vk").write_text("".join(json.dumps(c) + "\n" for c in self.commands))

    def result(self):
        self.write()
        return depth.verify(self.path)

    def row(self, op, index=0):
        return [r for r in self.rows if r[0] == op][index]

    def test_depth_and_stencil(self):
        report = self.result()
        self.assertEqual(report["packed_row_bytes"], 8)
        src, copy, sky = report["stages"]
        self.assertEqual((src["min"], src["max"], src["unique"]), (1, 0xffffff, 3))
        self.assertEqual((src["pitch"], copy["pitch"]), (8, 16))
        self.assertEqual((copy["top_left"], copy["equal_top_left"], copy["equal_source_top_left"]),
                         (3, 2, 0))
        self.assertEqual((copy["changed_to_src"], copy["changed_over_one"]), (2, 1))
        self.assertEqual(copy["stencil"], {"1": 2, "2": 1, "255": 1})
        self.assertEqual(copy["stencil_changed_to_src"], 2)
        self.assertEqual(sky["changed_to_src"], 1)
        self.assertEqual(report["before_sky"], dict(same_surface=True, same_vk_ds=True,
                                                   changed_from_copy=1, stencil_changed_from_copy=1))
        self.assertTrue(report["copy"]["unit_quad"])
        self.assertTrue(report["copy"]["uv_matches_xy"])
        self.assertTrue(report["copy"]["c66_matches_cache"])
        self.assertTrue(report["copy"]["c66_pixel_step"])
        self.assertEqual(report["backdrop"]["vk"]["depthCompare"], 3)

    def test_identical_flat_depth(self):
        for i in range(3):
            self.z(i, *([0x07000000] * 4))
        for stage in self.result()["stages"]:
            self.assertEqual((stage["unique"], stage["equal_top_left"], stage["changed_to_src"]),
                             (1, 4, 0))

    def test_differences_are_measurements(self):
        self.row("inputs.register", 16)[1][5] = 0
        self.row("inputs.register", 7)[1][10] = 1
        self.row("inputs.v", 1)[1][3] = 0
        self.commands[-1]["ds"] = 44
        report = self.result()
        copy = report["copy"]
        self.assertFalse(copy["c66_matches_cache"])
        self.assertFalse(copy["c66_pixel_step"])
        self.assertEqual(copy["vs_cache_mismatches"], [7])
        self.assertFalse(copy["unit_quad"])
        self.assertFalse(copy["uv_matches_xy"])
        self.assertFalse(report["before_sky"]["same_vk_ds"])

    def test_repeat_does_not_replace_first_vk_draw(self):
        i = self.rows.index(self.row("dev_draw_primitive"))
        self.rows[i:i] = [["inputs.z", [1, 3, 31, 2, 2, 0x5a544e49, 16], 0],
                          ["inputs.repeat", [1, 3, 99], 0]]
        self.commands.insert(1, dict(self.commands[0], vkCmdBindPipeline=88))
        self.assertEqual(self.result()["copy"]["vk"]["vkCmdBindPipeline"], 52)

    def test_invalid_depth_file(self):
        for size in (3, 5, 8):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "invalid length"):
                self.z(1, *([0] * size))
                self.result()

    def test_incomplete_or_failed_stages(self):
        self.row("inputs.z")[2] = 1
        with self.assertRaisesRegex(ValueError, "invalid inputs.z"):
            self.result()
        self.rows.remove(self.row("inputs.z"))
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            self.result()

    def test_corrupt_field(self):
        for name, pos, field, invalid in (
            ("inputs.z", 0, 0, 0), ("inputs.z", 0, 5, 0), ("inputs.z", 0, 6, 12),
            ("inputs.z", 1, 2, 32), ("inputs.z", 2, 0, 1), ("inputs.z", 2, 1, 1),
            ("inputs.register", 16, 2, 64), ("inputs.register", 16, 3, 0x7fc00000),
            ("inputs.stream", 0, 1, 99), ("inputs.stream", 1, 2, 0),
            ("inputs.element", 1, 2, 0), ("inputs.v", 1, 1, 0), ("inputs.v", 1, 2, 0x7f800000),
            ("state.shader", 0, 6, 1), ("state.tex", 0, 0, 0), ("dev_draw_primitive", 0, 3, 1),
        ):
            with self.subTest(op=name, pos=pos, field=field):
                args = self.row(name, pos)[1]
                old, args[field] = args[field], invalid
                with self.assertRaises(ValueError):
                    self.result()
                args[field] = old

    def test_invalid_vulkan(self):
        cmd = self.commands[0]
        for field in ("ordinal", "frame", "op", "count", "ds", "depthWrite", "depthCompare"):
            with self.subTest(field=field):
                old, cmd[field] = cmd[field], 0
                with self.assertRaisesRegex(ValueError, "Vulkan"):
                    self.result()
                cmd[field] = old
        self.commands.append(cmd)
        with self.assertRaisesRegex(ValueError, "Vulkan"):
            self.result()

    def test_missing_file_cli(self):
        self.write()
        self.path.with_suffix(".vk").unlink()
        p = subprocess.run([sys.executable, "-B", depth.__file__, self.path],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("9.vk", p.stderr)
        self.assertEqual(p.stdout, "")


if __name__ == "__main__":
    unittest.main()
