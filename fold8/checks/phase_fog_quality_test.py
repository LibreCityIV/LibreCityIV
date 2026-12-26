"""Synthetic RGBA-only fog measurements and checks on mocked BC3 levels."""
import unittest
from unittest.mock import patch

import phase_fog_quality as fog

RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 0)


def cells(*colors):
    return bytes(c for y in range(4) for x in range(4) for c in colors[(y//2)*2 + x//2])


class FogQualityTest(unittest.TestCase):
    def test_all_unordered_pairs_and_hidden_rgb(self):
        tile = cells(RED, RED, BLUE, BLUE)
        for linear in (False, True):
            row = fog.measure(tile, 4, linear)
            self.assertEqual(row["pairs"], 6 if linear else 24)
            self.assertEqual(row["edge"], row["pairs"]*2//3)
            self.assertEqual(row["rim"], row["pairs"])
            self.assertEqual(row["ps_01_max"], 0)
            self.assertEqual(row["ps_12_max"], 63.75)
            self.assertEqual(row["ps_23_max"], 0)
            self.assertEqual(row["ps_03_max"], 63.75)
            self.assertEqual(row["ps_02_max"], 63.75)
            self.assertEqual(row["ps_13_max"], 63.75)
            self.assertEqual(row["ps_mean"], 42.5)
            self.assertEqual(row["edge_mean"], 63.75)
            self.assertEqual(row["straight_max"], 0)
            self.assertEqual(row["same_max"], 0)

    def test_bilinear_hidden_color_can_remain_with_identical_frames(self):
        # All cells contain one opaque red and three transparent blue samples.
        data = bytes(c for y in range(4) for x in range(4)
                     for c in (RED if x%2 == y%2 == 0 else BLUE))
        row = fog.measure(data, 4, True)
        self.assertEqual(row["ps_max"], 0)
        self.assertEqual(row["straight_max"], 0)
        self.assertEqual(row["spatial_straight_mean"], 3*255/16)
        self.assertIsNone(row["edge_max"])

    def test_exact_unit_error(self):
        # abs(delta color * delta alpha) / (4*255) is exactly one level.
        row = fog.measure(cells((11, 0, 0, 0), (15, 0, 0, 255), (15, 0, 0, 255),
                                (11, 0, 0, 0)), 4, False)
        self.assertAlmostEqual(row["ps_max"], 1.)
        self.assertEqual(row["ps_gt1"], 0)

    def test_read_existing_mips_and_reject_corruption(self):
        source = b"a"*64 + b"b"*16
        decoded = [bytes(4*64), b"b"*(4*16)]
        rule = dict(name="fog", texture=fog.NAME, frames=(0, 3, 3, 2, 2))
        with patch.multiple(fog, START=0, SIDES=(8, 4), BC3=fog.digest(source),
                            RGBA=fog.digest(b"".join(decoded))), \
                patch.object(fog.phase_rules, "rules", return_value=[rule]), \
                patch.object(fog.tex, "level", return_value=source[:64]), \
                patch.object(fog.tex, "decode", side_effect=decoded) as decoder:
            with self.assertRaisesRegex(ValueError, "BC3 chain"):
                fog.chain(source[:-1] + b"c")
            decoder.assert_not_called()
            self.assertEqual(fog.chain(source), decoded)
            decoder.assert_called_with(b"b"*16, 4)
            decoder.side_effect = decoded[::-1]
            with self.assertRaisesRegex(ValueError, "decoded"):
                fog.chain(source)


if __name__ == "__main__":
    unittest.main()
