import io
import unittest

import batch_report
import present


def sample(**edits):
    row = dict.fromkeys(batch_report.FIELDS, 0)
    row.update(frame=30, draws=15, focused=5, group_draws=4, groups=2, hits=1,
               repeat_savings=1, packed_bytes=270, reused_bytes=270, source_bytes=306)
    row.update(edits)
    return io.StringIO(",".join(row) + "\n" + ",".join(map(str, row.values())) + "\n")


def profile(dropped=0):
    lines = ["# batch_requested=1", ",".join(present.FIELDS)]
    for n in range(1, 31):
        lines.append(f"{n},7,sc,1,0,{n*33000000},0,50,5,50,5,0,0,15,0,0,0")
    return io.StringIO("\n".join(lines + [f"# dropped={dropped}", "# limited=0", "# end=1"]))


class BatchReport(unittest.TestCase):
    def test_pair(self):
        result = batch_report.report(sample(), profile())
        self.assertEqual((result["samples"], result["hits"], result["repeat_savings"]), (1, 1, 1))

    def test_previous_frame(self):
        data = dict(carried=1, carry_bytes=270, packed_bytes=0, resident_bytes=270)
        result = batch_report.report(sample(**data), profile())
        self.assertEqual((result["carried"], result["hits"], result["packed_bytes"]), (1, 1, 0))
        with self.assertRaises(ValueError):
            batch_report.report(sample(**data, groups=1, group_draws=2), profile())

    def test_bad_pair(self):
        for edit in (dict(frame=31), dict(draws=14), dict(hr=1), dict(group_draws=2),
                     dict(hits=0), dict(repeat_savings=3), dict(packed_bytes=17 << 20)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                batch_report.report(sample(**edit), profile())
        with self.assertRaises(ValueError):
            batch_report.report(sample(), profile(1))
        with self.assertRaises(ValueError):
            batch_report.report(sample(), profile(), 1, 29)
