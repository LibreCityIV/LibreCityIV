"""Portable controls for the isolated motion lab. No game, renderer or device."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[2] / "tools/motion"
spec = importlib.util.spec_from_file_location("pose_measure", LAB / "measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)


def run_cpp(work, name):
    exe = work / name
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    LAB / (name + ".cpp"), "-o", exe], check=True, timeout=60)
    return subprocess.check_output([exe], text=True, timeout=30)


@unittest.skipUnless(shutil.which("c++"), "requires a C++17 compiler")
class FootPlant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        cls.exe = measure.compile_filter(cls.work)

    def test_skeleton_and_boundaries(self):
        self.assertIn("40000 pose controls", run_cpp(self.work, "pose_check"))

    def test_moving_support(self):
        results = measure.controls(self.exe)
        self.assertEqual(len(results), 24)
        for row in results:
            with self.subTest(case=row):
                self.assertTrue(row["complete"])
                self.assertFalse(row["singular"] or row["resets"] or row["excluded"])
                self.assertLess(row["length_error_m"], 1e-10)
                slip = row["slip_mm"]
                self.assertAlmostEqual(row["peak_ankle_m"], min(slip, 30) / 1000)
                self.assertEqual(row["limited"] > 0, slip > 30)
                self.assertAlmostEqual(row["after_mm"], 18.75 if slip == 50 else 0)
                if slip:
                    self.assertLess(row["after_mm"], row["before_mm"])

    def test_missing_and_ineligible(self):
        source = list(measure.fixture((2,), "toe", .02))
        source[10][-1] = 0
        source[12][3] = "other-generation"
        del source[15]
        result = measure.evaluate(self.exe, source)
        self.assertFalse(result["complete"])
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(result["before"]["gaps"], result["after"]["gaps"])
        self.assertGreaterEqual(result["resets"], 4)

    def test_untrusted_pose(self):
        for k, bad in [(0, -1), (2, "unknown"), (3, ""), (17, "NaN"), (26, 2)]:
            source = list(measure.fixture((4,), "heel", 0))
            source[4][k] = bad
            with self.assertRaises(ValueError):
                measure.evaluate(self.exe, source)


if __name__ == "__main__":
    unittest.main()
