"""Small public fixtures and consistency checks, without game data or an NDK."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ce_cases
import ce_compare as cmp
import ce_jit
import ce_local


def table(name):
    with (Path(__file__).resolve().parents[1] / "evidence" / name).open() as stream:
        return list(csv.DictReader(stream))


class Compare(unittest.TestCase):
    def test_partial_overwrite_and_pair(self):
        cpu = cmp.aot.CPU
        pair = [("w", cpu, 4), ("w", cpu+4, 4)]
        trace = [(4, 1, pair), (8, 1, pair[:1]), (12, 1, pair[1:]),
                 (16, 1, [("r", cpu, 2)]), (20, 1, pair)]
        with patch.object(cmp, "decode", return_value=("stp", "")):
            metrics = cmp.metrics(trace, True)
        self.assertEqual((metrics["state_w"], metrics["bytes_w"]), (4, 24))
        self.assertEqual(metrics["overwritten"], 2)

    def test_results_and_calls(self):
        expected = dict.fromkeys(cmp.KEYS, 0)
        cmp.validate("ok", expected, dict(expected))
        for key in cmp.KEYS:
            with self.assertRaises(ValueError):
                cmp.validate(key, expected, {**expected, key: 1})
        trace = [(1, 0, []), (2, 1, [])]
        with patch.object(cmp, "decode", return_value=("bl", "")):
            cmp.check_calls(trace, [9], {2: 9})
            with self.assertRaises(ValueError):
                cmp.check_calls(trace, [9], {2: 8})

    def test_dump(self):
        with tempfile.TemporaryDirectory() as work:
            file = Path(work) / "case-11.bin"
            header = b"9e48af4 11 1 1 4 8 12 16\n1 2\n2 4\n"
            file.write_bytes(header + b"code")
            self.assertEqual(ce_jit.read_dump(file)[1], {2: b"code"})
            for bad in (header + b"cod", header.replace(b" 11 ", b" 01 ") + b"code"):
                file.write_bytes(bad)
                with self.assertRaises(ValueError):
                    ce_jit.read_dump(file)

    def test_pilot(self):
        src = ("void test(CPU * __restrict c)\n{\nL_00000011(c);\n"
               "fpop(c);\nreturn;\n}")
        text = ce_local.local(src)
        self.assertLess(text.index("state->xmm[7] ="), text.index("L_00000011(state)"))
        self.assertIn("fpop(state);", text)
        self.assertIn("goto commit;", text)
        self.assertEqual(ce_local.offsets("rd32((c->eax + 0x00000004u))"),
                         "rd32(offset32(c->eax, 0x00000004u))")
        negative = "rd32((c->eax + 0xFFFFFFFCu))"
        self.assertEqual(ce_local.offsets(negative), negative)

    def test_evidence(self):
        tests = ce_cases.cases()
        paths = {r["case"]: r for r in table("ce-paths.csv")}
        self.assertEqual(len(tests), len(paths))
        for case in tests:
            self.assertEqual(paths[case["name"]]["va"], f'{case["va"]:08X}')
        samples = table("ce-coverage.csv")
        self.assertEqual({r["va"] for r in samples}, {r["va"] for r in paths.values()})
        self.assertEqual([sum(int(r[k]) for r in samples) for k in ("matched", "samples")],
                         [8761, 9679])
        ops = table("ce-ops.csv")
        self.assertEqual(len({(r["case"], r["version"]) for r in ops}), 6*len(tests))
        for r in ops:
            self.assertEqual(paths[r["case"]][r["version"]], r["total"])
        parts = table("ce-calls.csv")
        for r in ops:
            if r["version"] in ("fex11", "use") and int(r["calls"]):
                group = [p for p in parts if (p["case"], p["version"]) == (r["case"], r["version"])]
                self.assertEqual(sum(int(p["total"]) for p in group), int(r["total"]))
                self.assertEqual(sum(int(p["entries"]) for p in group), int(r["calls"])+1)
        local = table("ce-local.csv")
        self.assertEqual(len({(r["case"], r["opt"], r["mode"]) for r in local}), 110)
        for r in local + ops:
            self.assertEqual(sum(int(r[k]) for k in cmp.COLUMNS[1:11]), int(r["total"]))
            self.assertEqual(sum(int(r[k]) for k in cmp.COLUMNS[11:15]),
                             int(r["state_r"]) + int(r["state_w"]))
            self.assertLessEqual(int(r["overwritten"]), int(r["state_w"]))
