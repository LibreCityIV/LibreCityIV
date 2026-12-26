"""Ordered three-way matches and isolated synthetic display counter checks."""
from datetime import timezone
from pathlib import Path
import tempfile
import unittest

import drive_motion_test as synthetic
from drive_pairs_test import window
import drive_three as three


class DriveThreeTest(unittest.TestCase):
    def test_order_count_before_gap_and_no_reuse(self):
        a = [window(4), window(10)]
        b = [window(0), window(6)]
        c = [window(1), window(7)]
        self.assertEqual(three.match(a, b, c, 4), list(zip(a, b, c)))
        self.assertEqual(three.match(a, b, c[1:], 4), [(a[0], b[1], c[1])])
        self.assertEqual(len(three.match(a, b, c[::-1], 4)), 1)
        self.assertFalse(three.match(a, [], c))

    def test_all_pairs_and_no_matching_on_frequency(self):
        a, b, c = window(0), window(-6), window(6)
        self.assertFalse(three.match([a], [b], [c]))
        self.assertFalse(three.match([a], [window(1, 3)], [window(1, 7)]))
        high = dict(a, gpu_mhz=342)
        self.assertEqual(three.match([a], [high, window(1)], [a]), [(a, high, a)])

    def test_pooled_disjoint_windows_and_private_data(self):
        with tempfile.TemporaryDirectory() as temp:
            dirs = [Path(temp)/name for name in ('one', 'two', 'three')]
            for i, root in enumerate(dirs):
                synthetic.fixture(root, 20, i == 2)
            def run(roots, end):
                return list(three.analyze(roots, synthetic.OFFSETS, timezone.utc, (0, end)))
            rows = run(dirs, 250)
            self.assertEqual(len(rows), 9)
            self.assertNotIn(temp, repr(rows))
            for row in rows:
                self.assertEqual(row['triples'], 8)
                self.assertEqual(row['n'], 226)
                self.assertEqual(row['max_diameter_m'], 0)
                self.assertEqual(row['over_66_5_ms'], 1)
                self.assertEqual(row['gpu_mcycles_per_s'], 141)
            with self.assertRaisesRegex(ValueError, 'shared route'):
                run(dirs, 1500)
            with self.assertRaisesRegex(ValueError, 'separate'):
                run([dirs[0], *dirs[0:2]], 250)


if __name__ == '__main__':
    unittest.main()
