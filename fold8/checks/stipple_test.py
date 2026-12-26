"""Synthetic controls for the pinned stipple probe."""
from pathlib import Path
import struct
import tempfile
import unittest

import stipple


class StippleTest(unittest.TestCase):
    def test_selectors_and_tile_order(self):
        data = bytearray(512)
        struct.pack_into("<HHI", data, 8 * 18, 0xf81f, 0x07e0, 0x55555555)
        result = stipple.measure(stipple.green_bc1(data), 32)
        self.assertEqual(result["positive"], 16)
        self.assertEqual(result["point_integer"], [0] * 5 + [16] + [0] * 10)
        self.assertEqual(result["point_integer"], result["point_half"])
        data[4] = 2
        for invalid in (data, data[:-1]):
            with self.assertRaisesRegex(ValueError, "BC1"):
                stipple.green_bc1(invalid)

    def test_wide_mask_at_two_phases(self):
        pixels = bytearray(1024 * 32)
        pixels[16::32] = bytes([1]) * 1024
        result = stipple.measure(pixels, 1024)
        self.assertEqual(result["point_integer"], [0] * 16)
        self.assertEqual(result["point_half"], [64] * 16)
        with self.assertRaisesRegex(ValueError, "mask"):
            stipple.measure(pixels[:-1], 1024)

    def test_wrong_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / stipple.WTD
            path.parent.mkdir(parents=True)
            path.write_bytes(bytes(284))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                stipple.verified(Path(tmp), stipple.WTD, 284, stipple.CE_SHA)


if __name__ == "__main__":
    unittest.main()
