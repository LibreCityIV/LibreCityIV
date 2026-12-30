"""Exercise the AArch64 shader constant cache with its real owner checks."""
import platform
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(platform.system() == "Darwin" and platform.machine() == "arm64",
                     "requires Apple Silicon and Apple Clang")
class WvpTest(unittest.TestCase):
    def test_paired_constants(self):
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "wvp"
            subprocess.run([
                "clang", "-std=gnu11", "-O3", "-DGTA4_FOLD8_CE=1", "-D_DARWIN_C_SOURCE",
                "-fvisibility=hidden", "-Wl,-dead_strip", "-fsanitize=address,undefined",
                "-fno-sanitize-recover=all", Path(__file__).with_name("wvp.c"), "-o", exe,
            ], check=True)
            subprocess.run([exe], check=True)


if __name__ == "__main__":
    unittest.main()
