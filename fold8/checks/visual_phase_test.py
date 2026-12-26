"""Artificial tokens only. Full shader conversion is a separate private-input test."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import visual_phase as phase
from visual_shaders import index


def synthetic():
    # A sparse test fixture with the preconditions for each localized edit.
    words = [0] * (phase.PS_SIZE // 4)
    words[0], words[-1] = 0xffff0300, 0xffff
    words[94] = 0x3f800000
    words[106:109] = [0x0200001f, 0x80020005, 0x90020003]
    words[157:162] = [0x04000012, 0x800f0003, 0xa0000000, 0x80e40002, 0x80e40001]
    words[207:209] = [0x04000004, 0x80070000]
    return struct.pack(f"<{len(words)}I", *words)


class PhaseTest(unittest.TestCase):
    def test_scoped_edits(self):
        src = synthetic()
        for mode in phase.MODES:
            result = phase.edit_ps(src, mode)
            self.assertEqual(struct.unpack_from("<I", result, 108 * 4)[0], 0x90030003)
            restored = bytearray(result)
            restored[108*4:109*4] = src[108*4:109*4]
            if mode == "gray":
                self.assertEqual(struct.unpack_from("<4I", result, 208 * 4),
                                 (0x80170000, 0x90000003, 0xa0550001, 0xa0aa0001))
                restored[208*4:212*4] = src[208*4:212*4]
            else:
                self.assertEqual(struct.unpack_from("<3I", result, 157 * 4),
                                 (0x02000001, 0x80110004, 0x90000003))
                del restored[157*4:160*4]
                self.assertEqual(struct.unpack_from("<I", restored, 159 * 4)[0], 0x80000004)
                restored[159*4:160*4] = src[159*4:160*4]
                if mode == "straight":
                    self.assertEqual(struct.unpack_from("<I", restored, 158*4)[0], 0x80080003)
                    restored[158*4:159*4] = src[158*4:159*4]
                    del restored[162*4:183*4]
            self.assertEqual(restored, src)

    def test_reject_changed_instruction(self):
        for word in (0, 94, 108, 157, 159, 208, -1):
            src = bytearray(synthetic())
            src[word * 4] ^= 1
            with self.subTest(word=word), self.assertRaises(ValueError):
                phase.edit_ps(src, "gray")
        for word in (94, 160, 161):
            src = bytearray(synthetic())
            src[word * 4] ^= 1
            with self.assertRaisesRegex(ValueError, "alpha constant or texture order"):
                phase.edit_ps(src, "straight")

    def test_checked_export_and_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ce = root / "base"
            path = ce / phase.ASSET
            path.parent.mkdir(parents=True)
            ps = synthetic()
            header = b"rgxa\0\1\0"
            data = header + struct.pack("<HH", len(ps), len(ps)) + ps + b"tail"
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "unmodified"):
                phase.prepare(ce, "gray", root / "bad")
            self.assertFalse((root / "bad").exists())
            with patch.multiple(phase, FXC_SHA256=phase.digest(data), PS_OFFSET=11,
                                PS_FNV=phase.fnv64(ps)):
                for mode in phase.MODES:
                    out = root / mode
                    info = phase.prepare(ce, mode, out)
                    self.assertEqual(phase.prepare(ce, mode), info)
                    self.assertEqual(json.loads((out / "manifest.json").read_text()), info)
                    result = out / "writable" / phase.ASSET
                    size = len(ps) + {"gray": 0, "blend": 12, "straight": 96}[mode]
                    self.assertEqual(result.read_bytes()[:11], header + struct.pack("<HH", size, size))
                    self.assertEqual(result.read_bytes()[11+size:], b"tail")
                    self.assertEqual(list(index(result)[1]), [("ps", size, int(info["ps_fnv64"], 16))])
                    self.assertEqual(path.read_bytes(), data)
                    with self.assertRaises(ValueError):
                        phase.prepare(ce, mode, out)


if __name__ == "__main__":
    unittest.main()
