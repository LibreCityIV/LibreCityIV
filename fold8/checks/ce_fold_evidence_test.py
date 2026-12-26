"""Reconcile public Fold8 reports without a phone, game files or the NDK."""
import csv
from pathlib import Path
import unittest

import ce_fold_micro
import shadow_gate

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def read(name):
    with (EVIDENCE / ("ce-fold-" + name + ".csv")).open() as f:
        return list(csv.DictReader(f))


class FoldEvidence(unittest.TestCase):
    def test_build_controls(self):
        packages = read("builds")
        self.assertEqual([x["variant"] for x in packages], ["off", "precise"])
        for key in ("build_id", "apk_sha256", "library_sha256"):
            self.assertNotEqual(packages[0][key], packages[1][key])
        for kind, row in zip(("base", "precise"), packages, strict=True):
            control = shadow_gate.report((EVIDENCE / f"ce-fold-{kind}-shadow.csv").read_bytes())
            self.assertEqual(control["passes"], int(row["shadow_passes"]))
            self.assertEqual(control["stencil_diff"], int(row["stencil_diff"]))
            for k in ("draws", "saved", "r32_diff", "z24_diff"):
                self.assertEqual(control["totals"][k], int(row[k]))

    def test_walk(self):
        walks, windows = read("walk"), read("windows")
        self.assertEqual([w["run"] for w in walks], ["owalk", "pwalk", "pwalk2", "owalk2"])
        self.assertEqual(len(windows), 168)
        sets = {}
        for w in walks:
            spans = [v for v in windows if v["run"] == w["run"]]
            sets[w["run"]] = spans
            self.assertEqual([int(v["i"]) for v in spans], list(range(1, 43)))
            self.assertEqual([int(v["i"]) for v in spans if v["phase"] == "active"], [15, 29])
            for k in ("n", "over_49_9_ms"):
                self.assertEqual(sum(int(v[k]) for v in spans), int(w[k]))
            self.assertAlmostEqual(sum(float(v["seconds"]) for v in spans), float(w["seconds"]), places=4)
            self.assertAlmostEqual(sum(float(v["target_pct"])*int(v["n"]) for v in spans)/int(w["n"]),
                                   float(w["target_pct"]), places=4)
            self.assertEqual(w["clean_stop"], "True")
            self.assertAlmostEqual(float(w["fps"]), int(w["n"])/float(w["seconds"]), places=4)
        pairs = [p for a, b in (("owalk", "pwalk"), ("owalk2", "pwalk2"))
                 for p in zip(sets[a], sets[b], strict=True)
                 if abs(float(p[0]["gpu_mhz"])-float(p[1]["gpu_mhz"])) <= 5]
        self.assertEqual(len(pairs), 5)
        for group, n, long in zip(zip(*pairs), (254, 256), (2, 0), strict=True):
            self.assertEqual(sum(int(row["n"]) for row in group), n)
            self.assertEqual(sum(int(row["over_49_9_ms"]) for row in group), long)

    def test_layout_and_cpu(self):
        micro = read("micro")
        keys = {(r["case"], int(r["cpu"]), r["layout"]) for r in micro}
        self.assertEqual(keys, {(case, cpu, layout) for case in ce_fold_micro.CASES
                                for cpu in (5, 7) for layout in ("micro", "reverse")})
        self.assertEqual(len(keys), len(micro))
        for r in micro:
            self.assertEqual(int(r["rounds"]), 60)
            faster = r["case"] != "unpack"
            for clock in ("cpu", "wall"):
                self.assertEqual(float(r[f"base_to_precise_{clock}_pct"]) < 0, faster)
            self.assertEqual(int(r["precise_faster_than_base_cpu"]), 60 if faster else 0)

    def test_drive(self):
        baseline, precise = read("drive")
        for r in (baseline, precise):
            self.assertEqual((r["scope"], r["clean_stop"], r["windows"]), ("full", "True", "100"))
            self.assertEqual(float(r["drive_seconds"]), 190)
            self.assertLess(float(r["session_peak_c"]), 45)
            self.assertLess(int(r["session_status_max"]), 3)
            self.assertAlmostEqual(int(r["n"])/float(r["seconds"]), float(r["fps"]), places=4)
        pairs = read("pairs")
        for group, n, counts in [("speed_delta_le_3_mps", 28, [38, 4]),
                                 ("speed_delta_le_3_mps_and_mhz_delta_le_5", 13, [12, 1])]:
            a, b = [r for r in pairs if r["selection"] == group]
            self.assertEqual([a["platform"], b["platform"]], ["ARM64_A", "ARM64_B"])
            self.assertEqual([int(r["pairs"]) for r in (a, b)], [n, n])
            self.assertEqual([int(r["over_49_9_ms"]) for r in (a, b)], counts)
            self.assertLessEqual(float(a["max_gap_m"]), 10)
            self.assertLessEqual(abs(float(a["speed_mps"])-float(b["speed_mps"])), 3)
        self.assertLessEqual(abs(float(a["gpu_mhz"])-float(b["gpu_mhz"])), 5)


if __name__ == "__main__":
    unittest.main()
