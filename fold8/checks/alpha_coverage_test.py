"""Numerical controls for tile sampling, alpha testing and moving cutouts."""
import unittest

import alpha_coverage as ac


class CoverageTest(unittest.TestCase):
    def test_strict_cutoff_and_bilinear_interpolation(self):
        self.assertFalse(ac.passes((0, 255, 0, 255), 0.5, 0.2, 127.5))
        self.assertTrue(ac.passes((0, 255, 0, 255), 0.51, 0.2, 127.5))
        stripe = bytes([0, 255, 0, 255])
        self.assertEqual(ac.coverage(stripe, 2, 127.5), 0.5)
        self.assertEqual(ac.coverage(stripe, 2, 255*0.25), 0.75)
        self.assertEqual(ac.downsample(stripe, 2), bytes([128]))

    def test_repeat_and_scanline(self):
        blocks = list(ac.quads(bytes([1, 2, 3, 4]), 2))
        self.assertEqual(blocks[-1], (4, 3, 2, 1))
        self.assertEqual(ac.widths(bytes([1, 0, 0, 0, 1])), (2, 3))
        self.assertEqual(ac.widths(bytes(8)), (0, 8))
        self.assertEqual(ac.widths(bytes([1]*8)), (8, 0))

    def test_uniform_tiles_and_unattainable_target(self):
        for value, expected in ((0, 0), (255, 1)):
            for m in ac.compare(bytes([value]*16)):
                self.assertEqual((m["area"], m["jump"], m["scale"]), (expected, 0, 1))
        # A constant tile cannot represent fractional coverage. Pick the
        # nearest outcome without crossing to the worse side of a plateau.
        tile = bytes([90]*4)
        self.assertEqual(ac.fit(tile, 2, 127.5, 0.3), (1, tile, 0))
        self.assertEqual(ac.fit(tile, 2, 127.5, 0.8)[2], 1)

    def test_motion_discriminates_area_and_instability(self):
        rows = list(ac.compare(ac.grid()))
        self.assertEqual(len(rows), 14)
        for plain, scaled in zip(rows[::2], rows[1::2]):
            self.assertLessEqual(scaled["error"], plain["error"])
            self.assertEqual(scaled["factor"], plain["factor"])
        self.assertLess(rows[3]["error"], rows[2]["error"])
        self.assertGreater(rows[3]["jump"], rows[2]["jump"])
        self.assertEqual(rows[5]["bar"], (0, 4))
        self.assertEqual(rows[5]["gap"], (12, 64))
        self.assertLess(rows[7]["error"], 0.02)
        self.assertEqual(rows[7]["jump"], 0.25)
        self.assertEqual(rows[9]["empty"], 17)

    def test_invalid_tile_or_reference(self):
        for length in (0, 1, 6, 9):
            with self.assertRaises(ValueError):
                list(ac.compare(bytes(length)))
        for ref in (0, 1, float("nan")):
            with self.assertRaises(ValueError):
                list(ac.compare(bytes(4), ref))

    def test_four_alpha_tests(self):
        # A vertical half-tile covers one half at every sub-sample phase
        # except when one of the offsets lands exactly on the strict cutoff.
        stripe = bytes([0, 255, 0, 255])
        areas = list(ac.area4(list(ac.quads(stripe, 2)), 127.5))
        self.assertEqual(areas[0], 0.5)
        self.assertEqual(areas[2], 0.375)
        self.assertEqual(areas[0], areas[-1])
        rows = list(ac.compare(ac.grid(), ac.reference("45/255")))
        self.assertEqual((rows[7]["empty"], rows[7]["empty4"]), (3, 0))
        self.assertEqual((rows[7]["jump"], rows[7]["jump4"]), (0.25, 0.0625))
        self.assertEqual(rows[9]["empty4"], 17)


if __name__ == "__main__":
    unittest.main()
