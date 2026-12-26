"""Repeat the three synthetic contact experiments without CE assets."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import foot_roll

ROOT = Path(__file__).resolve().parents[2]


class ContactProbes(unittest.TestCase):
    def test_roll(self):
        for rate, steps in foot_roll.STEPS.items():
            for pivot in ("toe", "heel"):
                for slip in (0, .02, .05):
                    with self.subTest(rate=rate, pivot=pivot, slip=slip):
                        foot_roll.trial(steps, pivot, slip)

    def run_probe(self, name, source):
        if not shutil.which("clang"):
            self.skipTest("C contact probes require clang")
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / name
            subprocess.run(["clang", "-std=c11", "-DGTA4_FOLD8_CE=1", "-O2",
                            f"fold8/checks/{name}.c", source, "-lm", "-o", exe],
                           cwd=ROOT, check=True, timeout=30)
            return subprocess.check_output([exe], text=True, timeout=10)

    def test_ripple_curb(self):
        report = self.run_probe("ripple_curb", "runtime/weather/ce_ripple_edge.c")
        self.assertIn("0 deg E/W/N/S 0.2750 0.5500 0.5500 0.5500", report)

    def test_shoulder_wall(self):
        report = self.run_probe("shoulder_wall", "runtime/motion/ce_sweep.c")
        self.assertIn("bend=-15 mm  full clear=0", report)
        self.assertIn("bend=+0 mm  full clear=1", report)
        self.assertIn("bend=+15 mm  full clear=1 gap=+10.0 mm", report)


if __name__ == "__main__":
    unittest.main()
