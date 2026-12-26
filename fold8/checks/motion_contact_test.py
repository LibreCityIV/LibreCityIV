"""Private trajectory checks use only synthetic sole points."""
import contextlib
import csv
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

import motion_contact as mc


def row(i, mode="toe", x=1, z=0, heel=0, support="road"):
    return [i, i/30, mode, support, 0, 0, 0, 0, 0, 0, 1, x, 0, z, .8, 0, heel]


class ContactTest(unittest.TestCase):
    def test_returning_slide_and_pivot_on_moving_support(self):
        for steps in ((4,), (2,), (1,), (1, 2, 4, 5)):
            for slip in (0, .02):
                result = mc.analyze(mc.fixture(steps, slip))
                self.assertTrue(result["complete"])
                phase, = result["phases"]
                self.assertEqual((phase["marker"], phase["duration_s"]), ("toe", 1))
                self.assertAlmostEqual(phase["drift_m"], slip, places=12)
                for key in ("path_m", "mean_m_s", "peak_m_s"):
                    self.assertAlmostEqual(phase[key], 2*slip, places=12)

    def test_rotated_plane_and_quaternion_sign(self):
        # A +90 degree rotation around X maps local (1,2,3) to (1,-3,2).
        for s in (-math.sqrt(.5), math.sqrt(.5)):
            v = mc.local((2, 0, 4), (1, 3, 2), (s, 0, 0, s))
            self.assertLess(math.dist(v, (1, 2, 3)), 1e-12)

    def test_heel_release_preserves_toe_phase(self):
        rows = [row(0, "both"), row(1, "both", z=.004, heel=-.003),
                row(2, z=-.002, heel=.08), row(3, "air", x=4), row(4, x=5), row(5, x=5)]
        result = mc.analyze(rows)
        self.assertTrue(result["complete"])
        heel, toe, next_toe = result["phases"]
        self.assertEqual((heel["marker"], heel["min_height_m"], heel["max_height_m"]), ("heel", -.003, 0))
        self.assertEqual((toe["first"], toe["last"], toe["drift_m"]), (0, 2, 0))
        self.assertEqual((toe["min_height_m"], toe["max_height_m"]), (-.002, .004))
        self.assertEqual((next_toe["first"], next_toe["drift_m"]), (4, 0))

    def test_speed_weighted_by_elapsed_time(self):
        rows = [row(0), row(1, x=1.02), row(2, x=1.02)]
        rows[1][1], rows[2][1] = .01, .1
        phase, = mc.analyze(rows)["phases"]
        self.assertAlmostEqual(phase["peak_m_s"], 2)
        self.assertAlmostEqual(phase["mean_m_s"], .2)

    def test_gaps_and_changed_surfaces_reset_the_anchor(self):
        rows = [row(0), row(1), row(2, x=8, support="deck"), row(3, x=8, support="deck")]
        result = mc.analyze(rows)
        self.assertEqual([m["drift_m"] for m in result["phases"]], [0, 0])
        for a, b in ((row(0), row(2)), (row(0), row(1))):
            if b[0] == 1:
                b[1] = .11
            result = mc.analyze([a, b])
            self.assertEqual(result["gaps"], [[0, b[0]]])
            self.assertFalse(result["complete"])
            self.assertEqual([m["drift_m"] for m in result["phases"]], [None, None])

    def test_invalid_or_unmarked_input(self):
        self.assertFalse(mc.analyze([row(0, "air")])["complete"])
        for i, bad in ((0, 0), (1, 0), (1, "nan"), (2, "unknown"), (3, ""), (8, "inf"), (10, 0), (16, "nan")):
            sample = row(1)
            sample[i] = bad
            with self.subTest(field=i), self.assertRaises(ValueError):
                mc.analyze([row(0), sample])
        for rows in ([], [row(0)[:-1]]):
            with self.assertRaises(ValueError):
                mc.analyze(rows)

    def test_csv_cli_flags_missing_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "foot.csv"
            with path.open("w", newline="") as stream:
                csv.writer(stream).writerows([mc.HEADER, row(0), row(1), row(4)])
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(mc.main([str(path)]), 1)
            self.assertEqual(json.loads(output.getvalue())["gaps"], [[1, 4]])


if __name__ == "__main__":
    unittest.main()
