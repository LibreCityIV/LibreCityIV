"""Synthetic directory, private-name, rollback and readback controls."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import phase_gpu as gpu
import phase_isolate as iso
import phase_isolate_gpu as metal
import phase_source
import visual_assets
import visual_phase as fx
from visual_phase_test import synthetic
import visual_shaders as sm
from visual_shaders_test import rgxa, VS, PS


class IsolateTest(unittest.TestCase):
    def setUp(self):
        main = synthetic()
        header = rgxa([VS]*7, [b"", PS, main, PS, PS])
        self.base = (header + b"parameters" + bytes([len(iso.PASSES)])
                     + b"".join(iso.technique(*p) for p in iso.PASSES))
        self.patch = patch.multiple(fx, PS_OFFSET=header.index(main), PS_FNV=sm.fnv64(main))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_new_pass_without_replacing_old_slots(self):
        for name, mode, *_ in iso.TRIALS.values():
            data, record = iso.extend(self.base, name, mode)
            self.assertEqual(list(sm.fragments(data)), list(sm.fragments(self.base)) + [record])
            ps = [d for d in sm.directory(data) if d.stage == "ps"]
            self.assertEqual([x.size for x in ps], [0, 12, 948, 12, 12, 1032 if mode == "fog" else 960])
            self.assertTrue(data.endswith(iso.technique(name, 2, 5)))
            self.assertIn(b"parameters\x08", data)
            start = ps[5].offset
            self.assertEqual(data[start:start+ps[5].size], fx.edit_ps(synthetic(), mode))
            with self.assertRaises(ValueError):
                iso.extend(data, name, mode)

    def test_fog_cannot_read_dynamic_phase_or_be_global(self):
        data = fx.edit_ps(synthetic(), "fog")
        words = struct.unpack(f"<{len(data)//4}I", data)
        self.assertEqual(words[108], 0x90020003)
        self.assertEqual(words[157:160], (0x04000012, 0x80080003, 0xa0000000))
        self.assertEqual(words[172], 0xa0000000)
        self.assertEqual(data[183*4:], synthetic()[162*4:])
        with self.assertRaisesRegex(ValueError, "global"):
            fx.prepare(None, "fog")

    def test_reject_tail_change_and_collision(self):
        for bad in (self.base[:-1], self.base+b"\0", self.base[:-2]+b"\x07\0"):
            with self.assertRaisesRegex(ValueError, "pass table"):
                iso.extend(bad, "fog_alpha", "fog")
        with self.assertRaisesRegex(ValueError, "already present"):
            iso.extend(self.base, "draw", "fog")

    def test_wpfl_only_unique_same_size_replacement(self):
        ptr = struct.pack("<I", 0x50000008)
        body = ptr + bytes(4) + b"draw_soft\0xyz"
        self.assertEqual(iso.rename(body, 8, "fog_alpha"), body[:8]+b"fog_alpha\0xyz")
        for raw, pos, name in ((body+ptr, 8, "fog_alpha"), (body, 7, "fog_alpha"),
                               (body, 8, "short"), (body, 8, "draw_soft"),
                               (body+b"fog_alpha\0", 8, "fog_alpha")):
            with self.assertRaises(ValueError):
                iso.rename(raw, pos, name)

    def test_bundle_is_not_exposed_in_part(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            first, second = Path("x/f"), Path("y/p")
            pair = {first: b"a", second: b"b"}
            visual_assets.export_bundle(folder/"both", {}, pair, {})
            for p, expected in pair.items():
                self.assertEqual((folder/"both"/"writable"/p).read_bytes(), expected)
            with self.assertRaises(ValueError):
                visual_assets.export_bundle(folder/"both", {}, pair, {})
            with self.assertRaises(OSError):
                visual_assets.export_bundle(folder/"partial", {}, {first: b"a", first/"p": b"b"}, {})
            self.assertFalse((folder/"partial"/"writable").exists())
            for assets in ({}, {Path("../bad"): b""}, {Path("/bad"): b""}):
                with self.assertRaises(ValueError):
                    visual_assets.export_bundle(folder/"bad", {}, assets, {})
            self.assertFalse((folder/"bad").exists())

    def test_separate_color_and_alpha_by_row(self):
        n = len(gpu.ROWS)
        data = bytearray(n*20)
        rgb = n*16 + 4*gpu.ROWS.index((30, 0))
        data[rgb:rgb+4] = bytes([0, 2, 1, 7])
        result = metal.compare(bytes(len(data)), data, 1, (30, 0))
        self.assertEqual(result, dict(pairs=1, max_rgb8=2, rgb_gt1=1, max_alpha8=7, alpha_gt1=1))
        self.assertEqual(metal.compare(bytes(len(data)), data, 1, (.04, 0))["max_alpha8"], 0)

    def test_table_inset_and_order(self):
        for side in (2, 7):
            inset = 1/128
            cells = [struct.pack("<4f", (x+inset)/side, (y+1-inset)/side,
                                 (x+1-inset)/side, (y+inset)/side)
                     for y in range(side) for x in range(side)]
            self.assertEqual(phase_source.uv_grid(b"".join(cells), side)["accepted"], side*side-1)
            with self.assertRaisesRegex(ValueError, "order"):
                phase_source.uv_grid(b"".join(reversed(cells)), side)


if __name__ == "__main__":
    unittest.main()
