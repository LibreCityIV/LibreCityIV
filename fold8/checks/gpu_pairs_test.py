"""Synthetic KGSL residency, paired window selection and coverage checks."""
import json
from pathlib import Path
import tempfile
import unittest

import gpu_pairs
from versus import MHZ


def clocks(residency):
    return tuple(residency.get(f, 0) for f in MHZ)


def run_files(root, reference):
    root.mkdir()
    layer = ("X++ window#1" if reference else
             "SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@1(BLAST)#1")
    (root / "layer").write_text(layer)
    history = []
    total = [0] * len(MHZ)
    for i in range(43):
        phase = "init" if i == 0 else "active" if i in (15, 29) else "quiet"
        history.append(json.dumps(dict(i=i, phase=phase)))
        # 30 displays per second with one common endpoint per window.
        times = [i*10**9 + n*10**9//30 for n in range(31)]
        (root / f"layer{i:02}.txt").write_text(
            "16666664\n" + "".join(f"0 {t} 0\n" for t in times))
        # Window 3 meets 95% exactly. Window 4 misses by 1 us on Reference 150 only.
        other = 25_000 if i == 3 else 25_001 if i == 4 and reference else 0
        delta = clocks({282: 500_000-other, 222: other})
        total = [x+y for x, y in zip(total, delta)]
        # The second gpubusy reading is stale, including in the shorter selection.
        busy = 250_000 + (i-1 if i == 2 else i)
        t = i+1
        (root / f"meters{i:02}.txt").write_text(
            f"{t} {6*t}\n282\n{busy} 500000\n{' '.join(map(str, total))}\n"
            f"cpu {200*t} 0 0 {600*t} 0 0 0 0\n")
    (root / "sf.jsonl").write_text("\n".join(history))


class GpuPairsTest(unittest.TestCase):
    def test_pooled_counters_are_not_averages_of_percentages(self):
        first = gpu_pairs.Window(3, 1_000_000, clocks({282: 500_000}), 30, 30, 50_000, 100_000)
        last = gpu_pairs.Window(8, 2_000_000, clocks({222: 200_000, 342: 500_000, 160: 300_000}),
                                60, 15, 450_000, 900_000)
        row = gpu_pairs.summarize([first, last])
        self.assertEqual(row["gpu_pct"], 50)
        self.assertEqual(row["target_pct"], 50)
        self.assertAlmostEqual(row["gpu_mcycles_per_display"], (141+44.4+171+48)/90)
        self.assertAlmostEqual(row["gpu_mhz"], (141+44.4+171+48)/1.5)
        for key, part in zip(("222", "282", "342", "other"), (2, 5, 5, 3)):
            self.assertAlmostEqual(row[f"active_{key}_pct"], 100*part/15)
        self.assertAlmostEqual(row["gpubusy_coverage_pct"], 100/3)
        self.assertEqual(row["gpubusy_pct"], 50)
        self.assertIsNone(gpu_pairs.summarize([])["gpu_pct"])
        with self.assertRaisesRegex(ValueError, "unaligned"):
            gpu_pairs.select([first], [last], "paired95")

    def test_both_sides_must_meet_threshold_at_same_index(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, win = Path(temp)/"private_arm", Path(temp)/"private_win"
            run_files(arm, False)
            run_files(win, True)
            rows = list(gpu_pairs.analyze([arm], [win]))
            self.assertNotIn("private_", str(rows))
            for row in rows:
                scope = row["selection"]
                expected = dict(all=42, before_walk=12, quiet=38, paired95=37, paired100=36)
                self.assertEqual(row["windows"], expected[scope])
                self.assertEqual(row["n"], 30*expected[scope])
                self.assertEqual(row["target_pct"], 100)
                self.assertEqual(row["gpubusy_s"], (41 if scope == "all" else expected[scope])/2)
                if scope.startswith("paired") and row["pair"] == 1:
                    indices = set(map(int, row["indices"].split("|")))
                    self.assertFalse(indices.intersection({1, 2, 4, 15, 29}))
                    self.assertEqual(3 in indices, scope == "paired95")
                if scope == "paired100":
                    self.assertEqual(row["gpu_mhz"], 282)
                    self.assertEqual(row["gpu_mcycles_per_display"], 4.7)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                list(gpu_pairs.analyze([arm], [arm]))
            with self.assertRaisesRegex(ValueError, "matching order"):
                list(gpu_pairs.analyze([arm], []))
            path = win / "meters08.txt"
            data = path.read_text().splitlines()
            data[2] = "500001 500000"
            path.write_text("\n".join(data))
            with self.assertRaisesRegex(ValueError, "gpubusy"):
                gpu_pairs.read_run(win, True)
            data[2] = "0 0"
            data[3] = " ".join(["0"]*len(MHZ))
            path.write_text("\n".join(data))
            with self.assertRaisesRegex(ValueError, "counter reset"):
                gpu_pairs.read_run(win, True)


if __name__ == "__main__":
    unittest.main()
