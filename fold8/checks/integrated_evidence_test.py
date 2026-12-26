"""Cross-check the four portable integrated build and measurement summaries."""
import csv
import json
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / "evidence"


def rows(name):
    with (DATA / f"integrated-{name}.csv").open(newline="", encoding="ascii") as stream:
        return list(csv.DictReader(stream, strict=True))


class IntegratedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pgo = json.loads((DATA / "integrated-pgo.json").read_bytes())
        cls.apks = json.loads((DATA / "integrated-apks.json").read_bytes())
        cls.gpu, cls.abba = rows("gpu"), rows("abba")

    def test_builds(self):
        a, p = self.apks, self.pgo
        self.assertEqual(p["training_build_id"], a["gen"]["build_id"])
        for field in ("signature", "profile_sha256"):
            self.assertRegex(p[field], r"^[0-9a-f]{64}$")
        for key, mode in zip(("gen", "off", "use", "alt"), ("GEN", "OFF", "USE", "USE")):
            b = a[key]
            self.assertEqual(b["mode"], mode)
            self.assertIs(b["profiled_counters"], mode == "GEN")
            self.assertEqual(b["guest_symbols"], 47333)
            self.assertEqual(b["signature"], None if mode == "OFF" else p["signature"])
            self.assertEqual(b["profile_sha256"], p["profile_sha256"] if mode == "USE" else None)
            self.assertRegex(b["archive"], r"^[0-9a-f]{64}$")
        self.assertEqual(len({a[k]["archive"] for k in ("gen", "off", "use")}), 3)
        self.assertEqual(a["use"]["archive"], a["alt"]["archive"])
        self.assertEqual(len({a[k]["dxvk_sha256"] for k in ("gen", "off", "use")}), 1)
        self.assertNotEqual(a["use"]["dxvk_sha256"], a["alt"]["dxvk_sha256"])

    def test_profile(self):
        a, p = self.apks, self.pgo
        self.assertIs(p["checked_sum"], True)
        self.assertEqual(len(p["sessions"]), 2)
        self.assertEqual(len(a["guest_function_sizes"]), 10)
        self.assertEqual(a["guest_function_sizes_order"], ["previous", "off", "use"])
        for i, key in enumerate(a["guest_function_sizes_order"]):
            self.assertEqual(sum(v[i] for v in a["guest_function_sizes"].values()), a[key]["selected_bytes"])
        for s in [*p["sessions"], p["merged"]]:
            self.assertEqual((s["functions"], s["reviewed_hot_active"]), (47333, 10))
            self.assertEqual(s["counters"], p["merged"]["counters"])
            for count, total in (("with_nonzero_counter", "functions"), ("nonzero_counters", "counters")):
                self.assertTrue(10 <= s[count] <= p["merged"][count] <= s[total])

    def test_blocks(self):
        order = [(str(i), flag) for i, flag in enumerate("01100110")] + [("all", "0"), ("all", "1")]
        for table in (self.gpu, self.abba):
            self.assertEqual([(r["block"], r["enabled"]) for r in table], order)
        for i, (g, a) in enumerate(zip(self.gpu, self.abba)):
            self.assertEqual(a["run"], "gpufirst")
            self.assertEqual((g["valid_total"], g["expected_total"]), ("1200", "1200"))
            frames = 120 if i < 8 else 480
            for n in (g["frames"], g["backbuffer_frames"], a["frames"]):
                self.assertEqual(int(n), frames)
            self.assertEqual(int(a["frames_with_savings"]), frames * int(a["enabled"]))
            self.assertEqual(int(a["saved_draws"]) > 0, a["enabled"] == "1")
            self.assertEqual(int(a["focused"]), int(a["groups"]) + int(a["saved_draws"]))
            self.assertAlmostEqual(float(a["saved_pct_of_draws"]), 100 * int(a["saved_draws"]) / int(a["draws"]))
            if i < 8:
                self.assertEqual(int(a["last"]) - int(a["first"]), frames - 1)
                self.assertEqual(int(a["intervals"]), frames - 1)
                self.assertEqual(int(a["first"]), int(self.abba[0]["first"]) + 150 * i)
            else:
                blocks = [r for r in self.abba[:8] if r["enabled"] == a["enabled"]]
                for k in ("frames", "intervals", "draws", "focused", "groups", "saved_draws", "over_50ms", "over_66666us"):
                    self.assertEqual(int(a[k]), sum(int(r[k]) for r in blocks), k)
                for k in ("gap_ns_mean", "gpu_ns_mean"):
                    self.assertAlmostEqual(float(a[k]), sum(float(r[k]) for r in blocks) / 4)

    def test_gpu(self):
        for g, a in zip(self.gpu, self.abba):
            ms = {k: float(v) for k, v in g.items() if k.endswith("_ms")}
            if g["block"] == "all":
                blocks = [r for r in self.gpu[:8] if r["enabled"] == g["enabled"]]
                for k in (k for k in ms if not k.endswith(("_p50_ms", "_p95_ms"))):
                    self.assertAlmostEqual(ms[k], sum(float(r[k]) for r in blocks) / 4, delta=1.1e-6)
            for key, parts in (("rt_to_present", ("before_shadows", "shadows", "after_shadows")),
                               ("shadows", ("c1", "c2", "c3", "c4")),
                               ("after_shadows", ("to_backbuffer", "backbuffer_to_present"))):
                self.assertAlmostEqual(ms[key + "_ms"], sum(ms[p + "_ms"] for p in parts), delta=3e-6)
            self.assertAlmostEqual(float(g["shadow_share_pct"]), 100 * ms["shadows_ms"] / ms["rt_to_present_ms"], delta=3e-6)
            self.assertAlmostEqual(ms["shadows_ms"] * 1e6, float(a["gpu_ns_mean"]), delta=0.51)
            self.assertAlmostEqual(ms["shadows_p95_ms"] * 1e6, float(a["gpu_ns_p95"]), delta=0.51)


if __name__ == "__main__":
    unittest.main()
