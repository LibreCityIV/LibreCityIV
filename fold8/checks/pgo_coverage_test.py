import unittest

import pgo_coverage as coverage


class Coverage(unittest.TestCase):
    row = ("  L_01153270:\n    Hash: 0x30a\n    Counters: 2\n    Block counts: [1, 0]\n")
    ir = "Instrumentation level: IR  entry_first = 0\n"

    def test_activity_and_merge(self):
        merged = coverage.parse(self.row.replace("1, 0", "3, 0") + self.ir)
        coverage.verify_sum(merged, [coverage.parse(self.row + self.ir),
                                     coverage.parse(self.row.replace("1, 0", "2, 0") + self.ir)])
        self.assertEqual(coverage.summarize(merged), dict(functions=1, with_nonzero_counter=1,
                         reviewed_hot_active=1, counters=2, nonzero_counters=1))
        cold = coverage.parse(self.row.replace("1, 0", "0, 0") + self.ir)
        self.assertEqual(coverage.summarize(cold)["reviewed_hot_active"], 0)

    def test_reject_bad_inputs(self):
        for bad in (self.row, self.row*2 + self.ir, self.row.replace("Counters: 2", "Counters: 1") + self.ir):
            with self.assertRaises(ValueError):
                coverage.parse(bad)
        merged = coverage.parse(self.row + self.ir)
        for raw in ([], [{}], [merged, merged], [{"01153270": ("0x30b", (1, 0))}],
                    [{"01153270": ("0x30a", (1,))}]):
            with self.assertRaises(ValueError):
                coverage.verify_sum(merged, raw)
