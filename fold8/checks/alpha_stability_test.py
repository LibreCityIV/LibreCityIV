"""Use the published multiplier histogram and synthetic masks only."""
import csv
import unittest
from unittest.mock import patch

import alpha_stability as checks


class AlphaStabilityTest(unittest.TestCase):
    def test_reference_multipliers(self):
        with checks.SURVEY.open(newline="") as stream:
            rows = [r for r in csv.DictReader(stream) if r["scene"] == "road"]
        xs = checks.multipliers(rows)
        self.assertEqual([round(x * 255) for x in xs], [255, 174, 139, 102, 66])
        for bad in (rows[:-1], rows + rows[:1],
                    [dict(rows[0], color="1"), *rows[1:]],
                    [dict(rows[0], color_c39_x="1=16 nan=1"), *rows[1:]],
                    [dict(rows[0], color_c39_x="1=16 0.4=1"), *rows[1:]]):
            with self.assertRaises(ValueError):
                checks.multipliers(bad)

    def test_cdf_interpolation_and_repeated_values(self):
        # Source CDF 1/4, 3/4, 1 maps onto reference levels 0 at 1/2, 200 at 1.
        tile = bytes([0, 40, 40, 180])
        self.assertEqual(checks.match(tile, tile), tile)
        self.assertEqual(checks.match(tile, bytes([0, 200])), bytes([0, 100, 100, 200]))
        self.assertEqual(checks.match(tile, bytes([51])), bytes([51] * 4))

    def test_fit_does_not_peek_at_holdout(self):
        with patch.object(checks.ac, "fit", wraps=checks.ac.fit) as fit:
            rows = list(checks.compare(checks.ac.grid(), [0.4, 1]))
        self.assertEqual(fit.call_count, 4)
        self.assertTrue(all(call.args[2] == 45 for call in fit.call_args_list))
        trained, held = sorted((r for r in rows if r["factor"] == 2 and r["method"] == "fit"),
                               key=lambda r: r["holdout"])
        self.assertEqual(trained["scale"], held["scale"])
        self.assertLess(trained["error"], 0)
        self.assertGreater(held["error"], 0)
        self.assertIn("empty", held["worse"].split())
        self.assertEqual(held["empty"], 17)

    def test_motion_can_worsen_even_as_coverage_improves(self):
        rows = list(checks.compare(checks.ac.grid(), [1, 0.545098066]))
        probe, = (r for r in rows if r["method"] == "cdf" and r["factor"] == 2 and r["holdout"])
        self.assertLess(probe["error"], 0)
        self.assertGreater(probe["jump"], 0)
        self.assertIn("jump", probe["worse"].split())

    def test_summary_separates_levels_cases_and_metrics(self):
        with checks.SURVEY.open(newline="") as stream:
            xs = checks.multipliers(csv.DictReader(stream))
        rows = [dict(tile="grid", **r) for r in checks.compare(checks.ac.grid(), xs)]
        counts = list(checks.summary(rows))
        self.assertEqual(counts[1][:5], ["fit", 1, 16, 13, 4])
        self.assertEqual(counts[3][:5], ["cdf", 1, 16, 10, 4])
        self.assertEqual(counts[1][5:], [9, 3, 1, 11, 1, 9])
        self.assertEqual(counts[3][5:], [5, 5, 5, 0, 7, 0])


if __name__ == "__main__":
    unittest.main()
