"""Public inputs only. Exercise stack ownership and selected display intervals."""
import csv
from io import StringIO
import json
from pathlib import Path
import unittest

import display_cost as dc
from host_samples_test import sample, report
import host_samples as hs
import stack_cost as sc

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def capture():
    main = sample("L_011FD0A0", caller=(hs.GAME, 6))
    draw = sample("fold_batch::target(IDirect3DDevice9*)", "GTA4_Render", caller=(hs.GAME, 6))
    worker = sample(sc.CHILD, "GTA4_W32_1", caller=(hs.GAME, 8)).replace("private_function", sc.GJK)
    worker += f"    vaddr_in_file: a\n    file: {hs.GAME}\n    symbol: {sc.GJK}\n"
    return report(main, draw, worker)


class StackCostTest(unittest.TestCase):
    tables = [dict(methods=["0x01199040"], class_name=".?AVGjkPairDetector@rage@@")]

    def test_only_unambiguous_type(self):
        tables = [dict(methods=["0x10000000", "0x20000000"], class_name=n) for n in ("A", "A")]
        tables.append(dict(methods=["0x20000000"], class_name="B"))
        self.assertEqual(sc.unique_types(tables), {"L_10000000": "A"})

    def test_count_stacks_once_and_only_in_game(self):
        data = sc.analyze(StringIO(capture()), self.tables)
        self.assertEqual(data["gjk_stack"], 1)
        self.assertEqual(data["candidate_pc"], 2)
        self.assertEqual(data["groups"]["guest_workers"]["child_pc_gjk_parent"], 1)
        self.assertEqual(data["groups"]["GTA4_Render"]["target_pc"], 1)
        self.assertNotIn("private", json.dumps(data))
        foreign = capture().replace("file: " + hs.GAME, "file: foreign.so").replace(
            "/private/" + hs.GAME, "/private/foreign.so")
        self.assertEqual(sc.analyze(StringIO(foreign), self.tables)["gjk_stack"], 0)

    def test_reject_lost_and_unresolved(self):
        for bad in (capture().replace("lost_count: 0", "lost_count: 1"),
                    capture().replace(sc.GJK, "*unknown")):
            with self.assertRaises(ValueError):
                sc.analyze(StringIO(bad), self.tables)


class DisplayCostTest(unittest.TestCase):
    def test_no_bridging_excluded_windows(self):
        rows = [dict(i=i, intervals=1) for i in range(1, 5)]
        times = [(t*1000000, 0, (t-60)*1000000) for t in (100, 150, 170, 203, 236)]
        data = dc.summarize(rows, times, {170000000: 2, 236000000: 1}, {1, 3, 4})
        self.assertEqual(data["longest_run_gt50"], 2)
        self.assertEqual(data["regular_wait_gt50"], 2)
        self.assertEqual(data["replaced"], 1)
        self.assertEqual(data["long_then_short"], 0)
        self.assertEqual(data["two_known"], 2)
        self.assertEqual(data["ready_by_two_back"], 1)
        self.assertAlmostEqual(data["seconds"], .116)
        full = dc.summarize(rows, times, {}, {1, 2, 3, 4})
        self.assertEqual(full["long_then_short"], 1)
        self.assertEqual(full["longest_run_gt50"], 4)
        fast = [(t, 0, t-1) for t, _, _ in times]
        ids = [1, 2, 3, 4]
        checks = dc.sensitivity((rows, times, {}), (rows, fast, {}), ids, ids)
        self.assertEqual(checks["higher_wait_p95"], 4)
        self.assertEqual(checks["more_long"], 0)
        self.assertEqual(checks["omit3_long_min"], 0)
        self.assertEqual(checks["omit3_long_max"], 1)

    def test_strict_limits_and_baseline(self):
        times = [(900000000, 0, 1), (949900000, 0, 899900000)]
        rows = [dict(i=1, intervals=1)]
        data = dc.summarize(rows, times, {900000000: 1}, {1})
        self.assertEqual((data["long"], data["wait_gt50"], data["replaced"]), (0, 0, 0))
        self.assertEqual(data["wait_p99_ms"], 50)
        self.assertEqual(data["two_known"], 0)
        with self.assertRaises(ValueError):
            dc.summarize(rows, times, {}, {2})

    def test_road_and_cpu_reference_alignment(self):
        def read(name):
            with (EVIDENCE / name).open() as stream:
                return list(csv.DictReader(stream))
        road = [r for r in read("joined-road.csv") if r["section"] == "all" and r["run"] in ("a2", "w1")]
        pairs = read("deep-pairs.csv")
        sources = {"whole": road, "paired": pairs[:2],
                   "speed3": [r for r in pairs if r["selection"] == "speed_delta_le_3_mps"]}
        rows = read("display-cost.csv")
        self.assertEqual(len(rows), 6)
        for row in rows:
            ref, = (r for r in sources[row["selection"]] if r["platform"] == row["platform"])
            for key, source in [("n", "n"), ("long", "over_49_9_ms"), ("replaced", "replaced"),
                                ("seconds", "seconds"), ("displayed_hz", "fps")]:
                self.assertEqual(row[key], ref[source])
            self.assertEqual(int(row["early_long"])+int(row["rest_long"]), int(row["long"]))
            self.assertAlmostEqual(100*int(row["regular"])/int(row["n"]), float(ref["target_pct"]), 5)
        cpu = json.loads((EVIDENCE / "stack-cost.json").read_text())
        ref = json.loads((EVIDENCE / "deep-samples.json").read_text())
        self.assertEqual(cpu["process_samples"], ref["process"]["samples"])
        for name, group in cpu["groups"].items():
            self.assertEqual(group["samples"], ref["threads"][name]["samples"])
            if name != "GTA4_Render":
                self.assertEqual(group["candidate_pc"], sum(ref["threads"][name]["hottest_lifted"].values()))


if __name__ == "__main__":
    unittest.main()
