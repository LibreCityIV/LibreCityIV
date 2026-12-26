"""Synthetic, offline Fold8 comparison."""
from pathlib import Path
import json
import tempfile
import unittest

import versus


def sample(second):
    # 30% of GPU time at 342 MHz, 70% at 282 MHz, 50% busy.
    gpu = [0]*len(versus.MHZ)
    gpu[versus.MHZ.index(342)] = 150_000 * second
    gpu[versus.MHZ.index(282)] = 350_000 * second
    cpu = [100, 25, 50, 575, 25, 10, 15, 0]
    return second, gpu, [v*second for v in cpu], second*5.75


class CompareTest(unittest.TestCase):
    def test_exact_input_schedule_and_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"w1"
            root.mkdir()
            (root/"layer").write_text("X++ window#81")
            for i in range(43):
                t, g, c, idle = sample(i+1)
                (root/f"meters{i:02}.txt").write_text(
                    f"{t} {idle}\n342\n20 40\n{' '.join(map(str, g))}\ncpu {' '.join(map(str, c))}")
                (root/f"layer{i:02}.txt").write_text(
                    f"16666664\n0 {i*10**9} 0\n0 {t*10**9} 0\n")
                phase = "init" if not i else "active" if i in (15, 29) else "quiet"
                with (root/"sf.jsonl").open("a") as out:
                    print(json.dumps(dict(phase=phase, i=i)), file=out)
            rows = list(versus.analyze(root, True))
            self.assertEqual([r["n"] for r in rows], [42, 40, 12])
            windows = list(versus.analyze(root, True, per_window=True))
            self.assertEqual(len(windows), 42)
            self.assertEqual(windows[14]["phase"], "active")
            with self.assertRaisesRegex(ValueError, "SurfaceView"):
                list(versus.analyze(root, False))
            path = root/"layer12.txt"
            path.write_text(path.read_text().replace("16666664", "33333333"))
            with self.assertRaisesRegex(ValueError, "60 Hz"):
                list(versus.analyze(root, True))
            path = root/"sf.jsonl"
            path.write_text(path.read_text().replace("active", "quiet", 1))
            with self.assertRaisesRegex(ValueError, "W inputs"):
                list(versus.analyze(root, True))

    def test_pooled_quantile_and_boundary(self):
        windows = [[50_000_000]*20, [30_000_000]*30+[100_000_000]]
        meters = [sample(i) for i in range(10, 13)]
        row = versus.summarize(windows, meters, 1, 2)
        self.assertEqual(row["n"], 51)
        self.assertEqual(row["p95_ms"], 50)
        self.assertEqual(row["p99_ms"], 100)
        self.assertEqual(row["over_49_9_ms"], 21)
        self.assertEqual(row["over_66_5_ms"], 1)
        self.assertEqual(row["cpu_pct"], 25)
        self.assertEqual(row["nonidle_pct"], 28.125)
        self.assertEqual(row["gpu_pct"], 50)
        self.assertEqual(row["gpu_mhz"], 300)
        self.assertAlmostEqual(row["gpu_mcycles_per_display"], 300/51)
        rest = versus.summarize(windows, meters, 2, 2)
        self.assertEqual(rest["n"], 31)
        self.assertEqual(rest["p95_ms"], 30)

    def test_pacing_tolerances_without_rounding(self):
        gaps = [32_333_333, 32_333_334, 34_333_333, 34_333_334,
                28_333_333, 28_333_334, 38_333_333, 38_333_334]
        row = versus.summarize([gaps + [33_333_333]*22], [sample(1), sample(2)], 1, 1)
        self.assertAlmostEqual(row["target_pct"], 100*24/30)
        self.assertAlmostEqual(row["within_5ms_pct"], 100*28/30)

    def test_reject_partial_or_reset_history(self):
        for times, duration in [([1, 1, 3], 2), ([1, 3, 2], 1), ([1, 2, 3], 1.5)]:
            with self.assertRaises(ValueError):
                versus.resources([sample(i) for i in times], duration, 60)
        for counter, index, value in [(1, 14, 0), (1, 2, 1_000_000), (2, 3, 900)]:
            rows = [sample(i) for i in (1, 2)]
            rows[1][counter][index] = value
            with self.assertRaises(ValueError):
                versus.resources(rows, 1, 30)

    def test_meter_skips_guest_time(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"meters00.txt"
            t, g, c, idle = sample(10)
            path.write_text(f"{t} {idle}\n342\n20 40\n{' '.join(map(str, g))}\n"
                            f"cpu  {' '.join(map(str, c))} 22 33\n")
            self.assertEqual(versus.meter(path), (t, g, c, idle))
            path.write_text(path.read_text().replace("cpu ", "cpu0 "))
            with self.assertRaises(ValueError):
                versus.meter(path)

    def test_partial_cpu_does_not_hide_delays(self):
        samples = [sample(1), sample(2)]
        samples[1][2][0] += 50
        row = versus.summarize([[50_000_000]*20], samples, 1, 1, strict=False)
        self.assertIsNone(row["cpu_pct"])
        self.assertEqual(row["cpu_ticks_pct"], 106.25)
        self.assertEqual(row["over_49_9_ms"], 20)
        self.assertEqual(row["gpu_pct"], 50)


if __name__ == "__main__":
    unittest.main()
