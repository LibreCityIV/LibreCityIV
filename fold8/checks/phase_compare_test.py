"""Exercise the distinct 30 FPS request and display denominators."""
import csv
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import phase_compare as phase
from road_test import fixture


class CompareTest(unittest.TestCase):
    def test_strict_boundaries_and_discarded_request(self):
        delta = [phase.P, 0, 12_666_666, 12_666_667, phase.P//2-1,
                 phase.P//2, phase.P//2+1, 49_900_000, 49_900_001]
        due = [10**10]
        for d in delta:
            due.append(due[-1]+d)
        groups = [[due[0]], due[1:3], *[[v] for v in due[3:]]]
        times = [(g[-1]+100, g[-1], g[-1]-10) for g in groups]
        row = phase.steps(times, groups)
        self.assertEqual((row["raw_steps"], row["raw_repeat"], row["raw_exact_33"]), (9, 1, 1))
        self.assertEqual((row["raw_under_12_667"], row["raw_under_refresh"],
                          row["raw_half_step"], row["raw_over_49_9"]), (1, 3, 2, 1))
        self.assertEqual(row["replaced_per_1000_steps"], 111.111)
        self.assertEqual(row["long_per_1000_shown"], 125)

    def test_incomplete_or_reversed(self):
        times = [(10, 9, 7), (20, 12, 8)]
        for groups in ([], [[9]], [[9], []], [[9], [11]], [[9], [8, 12]], [[6, 9], [12]]):
            with self.assertRaises(ValueError):
                phase.steps(times, groups)

    def test_csv_and_wrong_layer(self):
        with tempfile.TemporaryDirectory() as work:
            old, new = Path(work)/"before", Path(work)/"after"
            for root in (old, new):
                fixture(root, 1)
                path = root/"layer01.txt"
                lines = path.read_text().splitlines()
                lines[0] = "16666667"
                if root == new:
                    q, shown, _ = map(int, lines[2].split())
                    lines.insert(2, f"{q-10_000_000} {shown} 0")
                path.write_text("\n".join(lines))
            cmd = [sys.executable, "-B", phase.__file__, old, new]
            output = subprocess.check_output(cmd, text=True)
            self.assertNotIn(work, output)
            rows = list(csv.DictReader(io.StringIO(output)))
            self.assertEqual([r["run"] for r in rows], ["before", "after"])
            self.assertNotIn("index", rows[0])
            self.assertEqual([r["replaced"] for r in rows], ["0", "1"])
            self.assertEqual([r["n"] for r in rows], ["30", "30"])
            self.assertEqual([r["raw_steps"] for r in rows], ["30", "31"])
            (new/"layer").write_text("X++ window#5")
            for args in (cmd, cmd[:-1]+[old]):
                invalid = subprocess.run(args, text=True, capture_output=True)
                self.assertNotEqual(invalid.returncode, 0)
                self.assertFalse(invalid.stdout)


if __name__ == "__main__":
    unittest.main()
