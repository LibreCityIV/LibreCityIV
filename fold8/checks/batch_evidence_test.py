"""Cross-check the portable Fold8 captures without game files, ADB or an SDK."""
import csv
from pathlib import Path
import unittest

import batch_perf
import shadow_gate

DATA = Path(__file__).resolve().parents[1] / "evidence"


def rows(name):
    with (DATA / name).open(newline="", encoding="ascii") as source:
        return list(csv.DictReader(source, strict=True))


class FoldEvidence(unittest.TestCase):
    def test_cpu_benchmark(self):
        samples = rows("batch-cpu-mac.csv")
        self.assertEqual(len(samples), 40)
        for i, marker in enumerate(batch_perf.ABBA*2):
            trial = [r for r in samples if int(r["run"]) == i]
            self.assertEqual({(r["arm"], r["slot"]) for r in trial},
                             {("A", "plain"), ("A", "window"), ("B", "plain"), ("B", "window"),
                              ("B", "detail")})
            for r in trial:
                self.assertEqual(int(r["marker"]), marker)
                arm, slot = r["arm"], r["slot"]
                self.assertEqual(int(r["groups_per_frame"]), 168 if arm == "B" else 0)
                self.assertEqual(int(r["frames"]), (432 if arm == "A" else 384) if slot == "plain" else 48)
                self.assertEqual(float(r["cpu_reads_mean"]), 1848*marker*(slot == "detail"))
                duration = float(r["frame_cpu_ns_mean"])
                self.assertGreater(duration, 0)
                phases = sum(float(r[k + "_mean"]) for k in batch_perf.CPU_STAGES)
                passes = float(r["cascades_cpu_ns_mean"])
                self.assertLessEqual(phases + passes, duration)
                self.assertEqual(bool(phases), marker and slot == "detail")
                self.assertEqual(bool(passes), marker and slot == "window")

    def check_shadow(self, name, digest):
        report = shadow_gate.report((DATA / name).read_bytes())
        self.assertEqual(report["csv_sha256"], digest)
        self.assertEqual(report["stencil_diff"], 0)

    def check_abba(self, records, timed, counters=()):
        self.assertEqual([b["block"] for b in records], [*map(str, range(8)), "all", "all"])
        self.assertEqual([int(b["enabled"]) for b in records], [*batch_perf.ABBA*2, 0, 1])
        for i, b in enumerate(records):
            enabled = int(b["enabled"])
            if i < 8:
                self.assertEqual(int(b["last"])-int(b["first"]), 119)
                self.assertEqual(int(b["first"]), int(records[0]["first"])+150*i)
            self.assertEqual(int(b["frames"]), 120 if i < 8 else 480)
            self.assertEqual(int(b["intervals"]), 119 if i < 8 else 476)
            self.assertEqual(int(b["frames_with_savings"]), int(b["frames"])*enabled)
            self.assertEqual(int(b["focused"])-int(b["groups"]), int(b["saved_draws"]))
            self.assertAlmostEqual(float(b["saved_pct_of_draws"]), 100*int(b["saved_draws"])/int(b["draws"]))
            self.assertEqual(bool(b["gpu_ns_mean"]), timed)
            for k in ("focused", "groups", "saved_draws", *counters):
                if enabled:
                    self.assertGreater(int(b[k]), 0, k)
                    if k != "pack_ns":
                        self.assertLessEqual(int(b[k]), int(b["draws"]), k)
                else:
                    self.assertEqual(int(b[k]), 0, k)
        for arm, total in enumerate(records[8:]):
            group = [b for b in records[:8] if int(b["enabled"]) == arm]
            for k in ("frames", "intervals", "draws", "focused", "groups", "saved_draws",
                      "frames_with_savings", "over_50ms", "over_66666us", *counters):
                self.assertEqual(int(total[k]), sum(int(b[k]) for b in group), k)
            means = ["gap_ns_mean", "gap_cpu_ns_mean", "outside_cpu_ns_mean"]
            if timed:
                means.append("gpu_ns_mean")
            for k in means:
                self.assertAlmostEqual(float(total[k]), sum(float(b[k]) for b in group)/4, delta=0.01)

    def test_engine_series(self):
        self.check_shadow("engine-shadow.csv",
                          "875db312cd9411de36fbaad8794ebee9070df8db2d3f4f0d1759f4b807e02a09")
        records = rows("engine-plain.csv")
        self.assertEqual({b["run"] for b in records}, {"engine"})
        self.check_abba(records, timed=False, counters=batch_perf.VALIDATION)
        self.assertEqual(tuple(int(records[-1][k]) for k in batch_perf.VALIDATION),
                         (29_197, 1_930, 1_930, 97_031, 33_588_091))

    def test_device_series(self):
        approved, runs = set(), set()
        blocks = rows("batch-abba.csv")
        for r in rows("batch-runs.csv"):
            run, apk = r["run"], r["apk_sha256"]
            self.assertRegex(apk, "^[a-f0-9]{64}$")
            self.assertLess(float(r["skin_peak"]), 45)
            self.assertLess(int(r["status_peak"]), 3)
            for k in ("lock_fail", "unlock_fail", "lost", "missing_draw", "missing_depth"):
                self.assertEqual(int(r[k]), 0)
            if run.startswith("check"):
                self.check_shadow(f"batch-{run}.csv", r["shadow_sha256"])
                approved.add(apk)
                continue
            self.assertIn(apk, approved)
            if run.startswith("on"):
                continue
            runs.add(run)
            timed = run.startswith("time")
            self.assertEqual(bool(r["gpu_sha256"]), timed)
            for field in ("profile_sha256", "batch_sha256"):
                self.assertRegex(r[field], "^[a-f0-9]{64}$")
            records = [b for b in blocks if b["run"] == run]
            self.check_abba(records, timed)
        self.assertEqual({b["run"] for b in blocks}, runs)
        self.assertEqual(len(approved), 3)
