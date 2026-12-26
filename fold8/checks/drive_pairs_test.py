"""Offline tests of location pairing, sensitivity subsets and pooled counters."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import timezone
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import drive_motion_test as synthetic
import drive_pairs as pairs


def window(x, speed=5, pct=100, z=0):
    return dict(pos=(x, 0, z), distance=x, speed=speed, active_282_pct=pct, gpu_mhz=282)


class DrivePairsTest(unittest.TestCase):
    def test_maximum_ordered_selection_before_minimum_gap(self):
        a = [window(4), window(10)]
        w = [window(0), window(6)]
        # Taking the closest partner for the first window would lose the second.
        self.assertEqual(pairs.match(a, w, 4), list(zip(a, w)))
        self.assertEqual(pairs.match(a, w[1:], 4), [(a[0], w[1])])
        self.assertEqual(len(pairs.match(a, a[::-1], 0)), 1)
        self.assertFalse(pairs.match([window(5)], [window(5, z=11)]))
        self.assertFalse(pairs.match(a, [], 4))

    def test_frequency_subsets_do_not_rematch(self):
        a = [window(200)]
        w = [window(201, speed=10, pct=95), window(204)]
        rows = {label: selected for label, radius, _, selected
                in pairs.selections(a, w, (100, 750)) if radius == 10}
        self.assertEqual(rows["location"], [(a[0], w[0])])
        self.assertEqual(rows["speed_delta_le_3_mps"], [(a[0], w[1])])
        self.assertEqual(rows["both_282_ge_95_pct"], rows["location"])
        self.assertFalse(rows["both_282_ge_100_pct"])

    def test_pooled_noncontiguous_runs_and_private_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, win = Path(temp)/"private-arm", Path(temp)/"private-win"
            synthetic.fixture(arm, 20, False)
            synthetic.fixture(win, 20, True, shift_s=300)
            argv = ["drive_pairs.py", "--trace", "private.pftrace", "--distance-m", "0", "250",
                    "--arm", str(arm), "--reference", str(win)]
            output = io.StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(output), \
                    patch("drive_pairs.motion.clocks", return_value=synthetic.OFFSETS):
                pairs.main()
            for value in (temp, "private", "12345", str(synthetic.START)):
                self.assertNotIn(value, output.getvalue())
            rows = list(csv.DictReader(io.StringIO(output.getvalue())))
            self.assertEqual([r["platform"] for r in rows[:2]], ["ARM64", "Reference 150"])
            for row in rows[:2]:
                self.assertEqual(int(row["pairs"]), 8)
                self.assertEqual(float(row["mean_gap_m"]), 0)
                self.assertEqual(float(row["cpu_pct"]), 25)
                self.assertEqual(int(row["over_66_5_ms"]), 1)
                self.assertEqual(float(row["gpu_pct"]), 50)
                self.assertEqual(float(row["gpu_mcycles_per_s"]), 141)
                self.assertAlmostEqual(float(row["gpu_mcycles_per_display"]), 8*141/226, places=6)
                self.assertAlmostEqual(float(row["gpu_active_ms_per_display"]), 4000/226, places=6)
            self.assertEqual(rows[-1]["pairs"], "0")
            self.assertEqual(rows[-1]["fps"], "")
            self.assertEqual(rows[-1]["gpu_pct"], "")
            with self.assertRaisesRegex(ValueError, "shared route"):
                list(pairs.analyze(arm, win, synthetic.OFFSETS, timezone.utc))

    def test_two_native_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp)/"private-a", Path(temp)/"private-b"
            for root, shift in ((a, 0), (b, 300)):
                synthetic.fixture(root, 20, False, shift_s=shift)
                (root/"events.json").unlink()
            with self.assertRaisesRegex(ValueError, "overlapping"):
                list(pairs.analyze(a, a, synthetic.OFFSETS, timezone.utc,
                                   limits=(0, 250), other_is_arm=True))
            # Same path and pacing, different CPU usage on B.
            for i in range(21):
                path = b/f"meters{i:02}.txt"
                lines = path.read_text().splitlines()
                lines[-1] = f"cpu {400*(i+1)} 0 0 {400*(i+1)} 0 0 0 0"
                path.write_text("\n".join(lines))
            argv = ["drive_pairs.py", "--trace", "private.pftrace", "--distance-m", "0", "250",
                    "--arm", str(a), "--arm-other", str(b)]
            output = io.StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(output), \
                    patch("drive_pairs.motion.clocks", return_value=synthetic.OFFSETS) as clock:
                pairs.main()
            clock.assert_called_once()
            self.assertNotIn("private", output.getvalue())
            rows = list(csv.DictReader(io.StringIO(output.getvalue())))
            self.assertEqual([(r["platform"], float(r["cpu_pct"])) for r in rows[:2]],
                             [("ARM64_A", 25), ("ARM64_B", 50)])
            joint = [r for r in rows if r["selection"] == "speed_delta_le_3_mps_and_mhz_delta_le_5"]
            self.assertEqual([(r["platform"], r["pairs"]) for r in joint],
                             [("ARM64_A", "8"), ("ARM64_B", "8")])
            for r in rows[:2]:
                self.assertEqual((r["pairs"], float(r["max_gap_m"])), ("8", 0))
            with patch.object(sys, "argv", argv+["--reference", str(b)]), \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pairs.main()
            (b/"fold-drive.result").write_text("FAIL")
            with self.assertRaisesRegex(ValueError, "mismatched FoldDrive"):
                list(pairs.analyze(a, b, synthetic.OFFSETS, timezone.utc,
                                   limits=(0, 250), other_is_arm=True))


if __name__ == "__main__":
    unittest.main()
