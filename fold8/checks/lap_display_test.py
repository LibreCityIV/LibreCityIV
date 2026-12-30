"""Motion selection and all possible display assignments within one drive clock bracket."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import lap_display as lap


def pairs(*values):
    return [({"ms": a}, {"ms": b}) for a, b in values]


def readings(stamps, delay=1_000_000):
    return [(t, t, t-delay) for t in stamps]


class Display(unittest.TestCase):
    def test_adjacent_windows_include_boundary_once(self):
        stamps = [i*100_000_000 for i in range(72)]
        result = lap.evaluate(readings(stamps), {stamps[0]: 10, stamps[17]: 2, stamps[34]: 1},
                              (0, 0), pairs((0, 3400), (1700, 5100)))
        self.assertEqual(result["first"]["n"], [34, 34])
        self.assertEqual(result["first"]["replaced"], [3, 3])
        self.assertEqual(result["last"]["replaced"], [0, 0])
        self.assertEqual(result["last"]["ready_to_show_p95_ms"], [1, 1])

    def test_interior_changes_even_when_both_endpoints_agree(self):
        # Shifting by 2 ms adds a display at the end. Shifting by 7 removes
        # one at the start. Testing only the two endpoints misses the maximum.
        t = [0, 7, 45, 80, 1702, 2000, 2100, 3700, 3900]
        stamps = [i*1_000_000 for i in t]
        times = readings(stamps)
        b = (0, 10_000_000)
        result = lap.evaluate(times, {}, b, pairs((0, 2000)))
        self.assertEqual(result["first"]["n"], [3, 4])
        self.assertEqual(result["first"]["max_ms"], [38, 1622])
        self.assertEqual(result["first"]["over_49_9_ms"], [0, 1])
        direct = [lap.measure(stamps, times, {}, [0], k*1_000_000) for k in range(11)]
        self.assertEqual(direct[0]["n"], direct[-1]["n"])
        for key in direct[0]:
            self.assertEqual(result["first"][key], [min(v[key] for v in direct), max(v[key] for v in direct)])

    def test_long_interval_counts_do_not_connect_unmatched_gaps(self):
        # Strictly greater than each limit, with a large unmatched interval.
        stamps = [0, 49_900_000, 99_800_001, 166_300_001, 232_800_002, 2_500_000_000,
                  2_533_000_000, 2_566_000_000, 4_300_000_000]
        r = lap.evaluate(readings(stamps), {}, (0, 0), pairs((0, 0), (2500, 2500)))
        self.assertEqual(r["first"]["over_49_9_ms"], [3, 3])
        self.assertEqual(r["first"]["over_66_5_ms"], [1, 1])
        self.assertEqual(r["last"]["max_ms"], [66.500001, 66.500001])

    def test_bounds_and_coverage(self):
        t = [0, 400_000_000, 1_000_000_000, 2_000_000_000, 5_000_000_000]
        for stamps, bounds, matches in (
                (t, (0, 40_000_000), pairs((0, 0))), (t, (1, 0), pairs((0, 0))),
                (t, (0, 0), []), (t, (0, 0), pairs((0, 0), (1600, 1700))),
                (t[1:], (0, 0), pairs((0, 0))), (t, (0, 1), pairs((0, 3300))),
                (t+t[-1:], (0, 0), pairs((0, 0))), (t[::-1], (0, 0), pairs((0, 0))),
                (t, (0, 0), pairs((0, 2000)))):
            with self.subTest(bounds=bounds, matches=matches), self.assertRaises(ValueError):
                lap.evaluate(readings(stamps), {}, bounds, matches)

    def test_complete_visits_only(self):
        def sample(t, g):
            return lap.lab_laps.Sample(t, (0, (t%200000)*.01, 0), 10, False, 0, g, t)
        visits = [(100000, 200000), (300000, 400000), (500000, 600000), (700000, 800000)]
        observations = [sample(lo+k, 4+k//33500) for lo, hi in visits for k in range(250, hi-lo, 250)]
        with self.assertRaisesRegex(ValueError, "two complete"):
            lap.warm(observations, visits[:2])
        selection, chosen = lap.warm(observations, visits)
        self.assertEqual(selection["visits"], [2, 4])
        self.assertGreaterEqual(len(chosen), 50)
        self.assertTrue(all(300000 < x["ms"] < 400000 and y["ms"] > 700000 for x, y in chosen))

    def test_marker_and_run_must_be_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "lap-request").write_bytes(b"lap21\n")
            with self.assertRaisesRegex(ValueError, "expected lap21"):
                lap.analyze(root)
            (root / "lap-request").write_bytes(b"lap21")
            with patch.object(lap.lab_laps, "observe", return_value=[dict(sections_ms=[])]), \
                    patch.object(lap.lab_laps, "recording", return_value=[[]]), \
                    patch.object(lap, "warm", return_value=({}, [])), \
                    patch.object(lap.lab_laps, "origin", return_value=[0, 1]), \
                    patch.object(lap.cadence, "analyze", return_value=[{}]*729):
                with self.assertRaisesRegex(ValueError, "complete lap21"):
                    lap.analyze(root)


if __name__ == "__main__":
    unittest.main()
