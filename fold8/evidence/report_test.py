"""Regression cases for the public drive tables. No device or external inputs."""
import csv
import io
from pathlib import Path
import unittest

import report


class DriveReportTest(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("lab-drive.csv").open(encoding="utf-8", newline="") as src:
            self.rows = list(csv.DictReader(src))

    def render(self, rows):
        buf = io.StringIO()
        out = csv.DictWriter(buf, self.rows[0].keys())
        out.writeheader()
        out.writerows(rows)
        buf.seek(0)
        return report.lab_repeats(buf)

    def test_public_pairs_ignore_order_and_other_launches(self):
        self.assertEqual(self.render(reversed(self.rows)).splitlines(), [
            "| M1 | r2road03 | 30.00 | 33.33 | 1 / 5,100 | 0.196 |",
            "| M1 | r2road04 | 30.00 | 33.33 | 1 / 5,100 | 0.196 |",
            "| Earlier | mroad02 | 30.00 | 33.33 | 16 / 5,101 | 3.137 |",
            "| Earlier | mroad03 | 30.00 | 33.33 | 6 / 5,100 | 1.176 |",
        ])

    def test_missing_duplicate_or_mixed_controls(self):
        row = next(r for r in self.rows if r["run"] == "r2road03")
        rest = [r for r in self.rows if r is not row]
        with self.assertRaisesRegex(ValueError, "missing"):
            self.render(rest)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.render([*self.rows, row])
        for change in (dict(apk="other"), dict(clips="1"), dict(ps12_center="1"),
                       dict(probe="plain"), dict(intervals="0"), dict(over_49_9="9"),
                       dict(hz="nan"), dict(p99_ms="90")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.render([*rest, dict(row, **change)])

    def test_legacy_comparison(self):
        with Path(__file__).with_name("deep-pairs.csv").open(encoding="utf-8", newline="") as src:
            self.assertEqual(report.report(src).splitlines(), [
                "| ARM64 | 69 / 2,013 | 3.43% |",
                "| Reference 150 | 25 / 2,047 | 1.22% |",
            ])


if __name__ == "__main__":
    unittest.main()
