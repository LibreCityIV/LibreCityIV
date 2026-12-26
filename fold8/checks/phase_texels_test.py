"""Synthetic WPFL dictionary, sample positions and digest guards. No Pillow."""
import struct
import unittest
from unittest.mock import patch

import phase_texels as tex


class TexelsTest(unittest.TestCase):
    def setUp(self):
        body = bytearray(1024 + 256)
        struct.pack_into("<I", body, 0, 0x50000010)
        struct.pack_into("<IHHIHH", body, 32, 0x50000040, 59, 59, 0x50000130, 59, 59)
        struct.pack_into("<I", body, 64+4, 17)
        struct.pack_into("<I", body, 304+4, 0x50000220)
        struct.pack_into("<I", body, 544+0x14, 0x50000280)
        struct.pack_into("<HH4sHBB", body, 544+0x1c, 16, 16, b"DXT5", 16, 0, 3)
        struct.pack_into("<I", body, 544+0x48, 0x60000000)
        body[640:645] = b"test\0"
        body[1024:] = bytes(range(256))
        self.body = bytes(body)
        self.rgba = bytes(v for j in range(16) for i in range(16) for v in (i, j, 0, 255))
        sheet = tex.Sheet(1, 17, 16, 2, 2, tex.digest(body[1024:]), tex.digest(self.rgba))
        layout = patch.multiple(tex, VIRTUAL=1024, PHYSICAL=256, SHEETS={"test": sheet})
        layout.start()
        self.addCleanup(layout.stop)

    def test_dictionary_order_and_normalization(self):
        with patch.object(tex, "decode", return_value=self.rgba) as decoder:
            samples = tex.pairs(self.body, "test")
            decoder.assert_called_once_with(bytes(range(256)), 16)
        self.assertEqual(len(samples), 3*4)
        self.assertEqual(samples[0], ((2/255, 2/255, 0., 1.), (10/255, 2/255, 0., 1.)))
        self.assertEqual(samples[4], ((10/255, 2/255, 0., 1.), (2/255, 10/255, 0., 1.)))
        self.assertEqual(samples[-1][1], (14/255, 14/255, 0., 1.))

    def test_nonintegral_cell_extent(self):
        samples = tex.sample(self.rgba, side=16, cells=3, probes=2)
        self.assertEqual([round(x[0]*255) for x in samples[0]], [1, 6])
        self.assertEqual([round(x[0]*255) for x in samples[4]], [6, 12])
        self.assertEqual(samples[-1][1], (14/255, 14/255, 0., 1.))
        for side, cells, probes in ((256, 2, 24), (512, 7, 6)):
            self.assertEqual(len(tex.sample(bytes(4*side*side), side, cells, probes)), 1728)

    def test_reject_before_decode(self):
        with patch.object(tex, "decode") as decoder:
            for i in (3, 36, 68, 308, 640, 544+0x20, 544+0x24, 544+0x48, 1024):
                broken = bytearray(self.body)
                broken[i] ^= 1
                with self.subTest(offset=i), self.assertRaises(ValueError):
                    tex.pairs(bytes(broken), "test")
            with self.assertRaisesRegex(ValueError, "length"):
                tex.pairs(self.body[:-1], "test")
            with self.assertRaisesRegex(ValueError, "unknown"):
                tex.pairs(self.body, "other")
            decoder.assert_not_called()

    def test_reject_changed_decode(self):
        with patch.object(tex, "decode", return_value=self.rgba[::-1]), self.assertRaisesRegex(ValueError, "RGBA"):
            tex.pairs(self.body, "test")


if __name__ == "__main__":
    unittest.main()
