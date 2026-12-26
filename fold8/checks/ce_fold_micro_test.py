"""Offline checks for paired Android CPU measurements."""
import tempfile
from pathlib import Path
import unittest

import ce_fold_micro as probe


def sample(cpu=7):
    rows = ["case,round,position,variant,iterations,cpu_start,cpu_end,cpu_ns,wall_ns"]
    order = ("012", "210", "120", "021", "201", "102")
    for j, case in enumerate(probe.CASES):
        for i in range(12):
            for position, variant in enumerate(order[(i+j) % 6] + "3"):
                mode = ("base", "ordered", "precise", "empty")[int(variant)]
                # Deliberately vary both the iteration count across cases and
                # elapsed time within pairs. Empty overhead is not subtracted.
                n = 64 << (j % 4)
                t = n * (i+1) * (10, 12, 6, 1)[int(variant)]
                rows.append(f"{case},{i},{position},{mode},{n},{cpu},{cpu},{t},{2*t}")
    return rows


class AndroidMicro(unittest.TestCase):
    def test_paired_deltas(self):
        with tempfile.TemporaryDirectory() as work:
            fn = Path(work) / 'trial.csv'
            fn.write_text("\n".join(sample()))
            report = list(probe.summarize([fn]))
            self.assertEqual([r["case"] for r in report], list(probe.CASES))
            for row in report:
                self.assertEqual(row["base_cpu_ns"], 65)
                self.assertEqual(row["empty_cpu_ns"], 6.5)
                self.assertEqual(row["precise_wall_ns"], 78)
                self.assertEqual(row["base_to_precise_cpu_pct"], -40)
                self.assertEqual(row["ordered_to_precise_wall_pct"], -50)
                self.assertEqual(row["precise_faster_than_base_cpu"], 12)

    def test_reject_incomplete_or_unpaired(self):
        rows = sample()
        with tempfile.TemporaryDirectory() as work:
            a, b = [Path(work) / f'{name}.csv' for name in "ab"]
            a.write_text("\n".join(rows))
            with self.assertRaisesRegex(ValueError, 'repeated'):
                list(probe.summarize([a, a]))
            for invalid in (rows[:-1], [rows[0], rows[2], rows[1], *rows[3:]], sample(5),
                            [rows[0], rows[1].replace(',64,7,7,', ',128,7,7,'), *rows[2:]],
                            [rows[0], rows[1].replace(',64,7,7,', ',64,7,5,'), *rows[2:]]):
                b.write_text("\n".join(invalid))
                with self.assertRaises(ValueError):
                    list(probe.summarize([a, b]))

    def test_constant_and_reset_spans(self):
        values = {8, 11, 12, 13, 17}
        self.assertEqual(probe.spans(values), [[8, 9], [11, 14], [17, 18]])
        self.assertEqual(probe.spans(values, 2), [[8, 14], [17, 18]])


if __name__ == "__main__":
    unittest.main()
