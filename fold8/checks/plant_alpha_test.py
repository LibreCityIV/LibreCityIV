"""Verify plant input guards with synthetic data, without Pillow or CE assets."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zlib

import plant_alpha as plants


class PlantAlphaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / plants.SOURCE
        self.path.parent.mkdir(parents=True)

    def test_unknown_file_rejected_before_decompression(self):
        self.path.write_bytes(b"synthetic")
        with patch.object(plants.zlib, "decompress") as decompress:
            with self.assertRaisesRegex(ValueError, "plantsmgr.wtd SHA-256"):
                plants.masks(self.root)
            decompress.assert_not_called()

    def test_wrong_body_size(self):
        data = bytes(12) + zlib.compress(b"short")
        self.path.write_bytes(data)
        with patch.object(plants, "SOURCE_SHA256", plants.digest(data)):
            with self.assertRaisesRegex(ValueError, "body size"):
                plants.masks(self.root)

    def test_verify_both_masks_before_comparison(self):
        body = bytearray(364544)
        body[167936:167952] = b"a" * 16
        body[4096:4112] = b"b" * 16
        data = bytes(12) + zlib.compress(body)
        self.path.write_bytes(data)
        tiles = (("first", 4, 167936, plants.digest(b"a" * 16)),
                 ("second", 4, 4096, plants.digest(b"b" * 16)))
        with patch.object(plants, "SOURCE_SHA256", plants.digest(data)), \
                patch.object(plants, "TILES", tiles), patch.object(plants, "decode") as decoder:
            decoder.side_effect = lambda block, side: block
            self.assertEqual(plants.masks(self.root), {"first": b"a" * 16, "second": b"b" * 16})
            decoder.side_effect = [b"a" * 16, b"wrong"]
            with self.assertRaisesRegex(ValueError, "second A8 SHA-256"):
                plants.masks(self.root)


if __name__ == "__main__":
    unittest.main()
