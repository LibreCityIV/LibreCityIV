"""Synthetic event accounting for the standalone Mac visibility reader."""
import csv
from pathlib import Path
import tempfile
import unittest

import rage_report as report
from ce_hooks import ENTITY_LINKS, VISIBILITY, visual_hooks


class Visibility(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "visibility.csv"

    def read(self, counts, stride=16, stop=6, frames=range(6)):
        with self.path.open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["frame", "stride", *report.FIELDS])
            for i in frames:
                writer.writerow([i, stride, *(counts.get(k, 0) for k in report.FIELDS)])
        return report.counts(self.path, stride, 1, 4, stop)

    def test_scopes_and_boundaries(self):
        data = dict(outer=32, sampled=3, one=1, multiple=1, calls=4, repeats=2,
                    same=1, same_pad=0, pad_change=1, nested=1, a_one=1, a_calls=1,
                    entry_one=1, entry_multiple=1, b_multiple=1, b_calls=3, b_repeats=2, b_same=1, b_pad_change=1)
        self.assertEqual(self.read(data)["outer"], 64)
        self.assertEqual(self.read(data)["same"], 2)
        for change in (dict(sampled=4), dict(repeats=3), dict(b_multiple=0), dict(b_same=2),
                       dict(outer=2), dict(b_calls=-1), dict(same_pad=1, b_same_pad=1,
                       pad_change=2, b_pad_change=2)):
            with self.assertRaises(ValueError):
                self.read(data | change)
        with self.assertRaises(ValueError):
            self.read(data, stride=1)

    def test_reject_incomplete_or_inactive(self):
        self.assertEqual(self.read({}, stride=0)["calls"], 0)
        self.assertEqual(self.read(dict(outer=1, sampled=1, zero=1, entry_zero=1, b_zero=1))["zero"], 2)
        for args in (dict(counts={}), dict(counts={"outer": 9}, stride=0),
                     dict(counts={"outer": 9}, frames=[0,1,1,3,4,5]),
                     dict(counts={}, stride=0, stop=10)):
            with self.assertRaises(ValueError):
                self.read(**args)

    def test_empty_and_mixed(self):
        data = dict(outer=2, sampled=2, zero=1, a_zero=1, one=1, a_one=1, calls=1, a_calls=1,
                    empty=3, entry_multiple=2)
        self.assertEqual(self.read(data)["entry_multiple"], 4)
        for change in (dict(empty=2), dict(entry_one=1), dict(entry_multiple=0, entry_one=2)):
            with self.assertRaisesRegex(ValueError, "entry accounting"):
                self.read(data | change)

    def test_control_identity(self):
        baseline = dict(stride=0, case="wheel", inputs_sha256="hash",
                        last_d3d9_request=[800,600], last_swapchain=[1280,960])
        sample = baseline | dict(stride=16)
        self.assertEqual(report.paired(sample, baseline)["scope"], "same_host_and_recipe_only")
        for change in (dict(stride=1), dict(inputs_sha256="other"), dict(case="transition"),
                       dict(last_swapchain=None), dict(last_d3d9_request=[640,480])):
            with self.assertRaises(ValueError):
                report.paired(sample, baseline | change)

    def test_hook_contract(self):
        root = Path(__file__).resolve().parents[2]
        stock = set(visual_hooks(root))
        self.assertEqual(len(stock), 10)
        self.assertFalse(stock & ENTITY_LINKS)
        self.assertEqual(set(visual_hooks(root, True)), stock | VISIBILITY)
        cmake = self.root/"android/app/src/main/cpp/CMakeLists.txt"
        cmake.parent.mkdir(parents=True)
        cmake.write_text((root/cmake.relative_to(self.root)).read_text()+" --wrap=L_01234567")
        with self.assertRaises(ValueError):
            visual_hooks(self.root)


if __name__ == "__main__":
    unittest.main()
