"""Offline diagnostic survey. No game inputs or device."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class SurveyTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("clang"), "host clang")
    def test_surface_and_wall(self):
        source = Path(__file__).with_name("fold_survey.c")
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work)/"survey"
            subprocess.run(["clang", "-std=c11", "-O1", "-DGTA4_FOLD8_CE",
                            str(source), "-lm", "-o", str(exe)], check=True)
            out = subprocess.check_output([exe], text=True, timeout=10)
            self.assertIn("kind=wall", out)
            self.assertEqual(out.count("kind=puddle"), 2)
            self.assertIn("cells=2401 hits=2401 puddles=1", out)


if __name__ == "__main__":
    unittest.main()
