"""Reconcile the published ARM64 replays without the APKs, game or NDK."""
import csv
from pathlib import Path
import unittest

import ce_compare
import ce_fusion


def rows(table):
    path = Path(__file__).resolve().parents[1] / "evidence" / f"ce-{table}.csv"
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Fusion(unittest.TestCase):
    def test_paired_paths(self):
        paths = rows("fusion-paths")
        self.assertEqual(len(paths), 16)
        for r, old, control in zip(paths, rows("paths"), rows("precise"), strict=True):
            for key in ("case", "va", "x86"):
                self.assertEqual(r[key], old[key])
                self.assertEqual(r[key], control[key])
            self.assertEqual(r["installed"], old["use"])
            self.assertEqual(r["fex11"], old["fex11"])
            self.assertEqual(r["precise"], control["total_after"])
            self.assertEqual(r["calls"], control["calls"])
            for key in ("installed", "precise"):
                a, b = int(r[key]), int(r["fusion"])
                self.assertGreater(b, 0)
                self.assertEqual(float(r["pct_vs_" + key]), round(100 * (b - a) / a, 2))

    def test_operations(self):
        paths = {r["case"]: r for r in rows("fusion-paths")}
        expected = {(name, key) for name in paths for key in ce_fusion.SIZES}
        old = {r["case"]: r for r in rows("ops") if r["version"] == "use"}
        for r in rows("fusion-ops"):
            name, key = r["case"], r["version"]
            expected.remove((name, key))
            self.assertEqual(r["total"], paths[name][key])
            self.assertEqual(r["calls"], paths[name]["calls"])
            self.assertEqual(sum(int(r[k]) for k in ce_compare.COLUMNS[1:11]), int(r["total"]))
            self.assertEqual(sum(int(r[k]) for k in ("gpr", "flags_ip", "xmm", "other_state")),
                             int(r["state_r"]) + int(r["state_w"]))
            if key == "installed":
                self.assertEqual(dict(r, version="use"), old[name])
        self.assertFalse(expected)

    def test_exclusive_calls(self):
        paths = {r["case"]: r for r in rows("fusion-paths") if int(r["calls"])}
        expected = {(name, key) for name in paths for key in ce_fusion.SIZES}
        calls = rows("fusion-calls")
        self.assertEqual({(r["case"], r["version"]) for r in calls}, expected)
        for name, path in paths.items():
            old = [(r["va"], r["entries"]) for r in rows("calls")
                   if r["case"] == name and r["version"] == "use"]
            for key in ce_fusion.SIZES:
                parts = [r for r in calls if r["case"] == name and r["version"] == key]
                self.assertEqual([(r["va"], r["entries"]) for r in parts], old)
                self.assertEqual(sum(int(r["entries"]) for r in parts), int(path["calls"]) + 1)
                self.assertEqual(sum(int(r["total"]) for r in parts), int(path[key]))

    def test_extra_inputs(self):
        extra = rows("fusion-extra")
        self.assertEqual(len(extra), 187)
        for i, (control, new) in enumerate(zip(rows("precise-geometry"), extra[:80], strict=True)):
            self.assertEqual((new["case"], new["kind"], new["trial"], new["precise"]),
                             (control["case"], "geometry", str(i), control["candidate"]))
        controls = rows("precise-stress") + rows("precise-decode")
        for control, new in zip(controls, extra[80:], strict=True):
            for key in ("case", "kind", "trial"):
                self.assertEqual(new[key], control[key])
        self.assertTrue(all(int(r[key]) > 0 for key in ("precise", "fusion") for r in extra))


if __name__ == "__main__":
    unittest.main()
