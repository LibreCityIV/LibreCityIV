"""Exercise the render-thread cache and actual guest address reuse on macOS."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

AUDIT = Path(__file__).resolve().parent / "audit"


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"), "requires macOS and clang")
class ScrubTest(unittest.TestCase):
    def test_overflow_and_allocation_failure(self):
        with tempfile.TemporaryDirectory(prefix="fold8-scrub-") as work:
            exe = Path(work) / "scrub"
            subprocess.run(["clang", "-std=gnu11", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden",
                            "-Wl,-dead_strip", "-O1", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", AUDIT / "scrub.c", "-o", exe],
                           check=True, timeout=30)
            result = subprocess.run([exe], text=True, stdout=subprocess.PIPE, timeout=8)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_guest_address_reuse(self):
        for flags in ([], ["--thread", "--serialized-control"]):
            with self.subTest(flags=flags):
                result = subprocess.run([sys.executable, "-B", AUDIT / "scrub_delay.py", *flags],
                                        text=True, stdout=subprocess.PIPE, timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
