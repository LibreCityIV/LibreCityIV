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


    def test_schedule(self):
        here = Path(__file__).parent
        rt = here.parents[1] / "runtime"
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            flags = ["-O3", "-DGTA4_FOLD8_CE=1", "-DFOLD_WVP_BLOCK_TEST=1", "-D_DARWIN_C_SOURCE",
                     "-fvisibility=hidden", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                     "-I", rt / "d3d9_bridge"]
            subprocess.run(["clang++", "-std=c++17", *flags, "-c",
                            rt / "native_overrides/rage_hash_math.cpp", "-o", tmp / "native.o"], check=True)
            subprocess.run(["clang", "-std=gnu11", *flags, "-c", here / "wvp_blocks.c",
                            "-o", tmp / "test.o"], check=True)
            subprocess.run(["clang++", *flags, "-Wl,-dead_strip", tmp / "test.o",
                            tmp / "native.o", "-o", tmp / "test"], check=True)
            for mode, name in enumerate(("same", "pair", "flip", "short", "jump", "foreign"), 1):
                dest = tmp / name
                dest.mkdir()
                subprocess.run([tmp / "test", dest, name], check=True)
                report, = (dest / "fold-traces").glob("blocks-*.csv")
                if mode > 3:
                    self.assertEqual(report.stat().st_size, 0)
                    continue
                lines = report.read_text().splitlines()
                self.assertEqual(lines[0], f"blocks1,{mode},144,5184")
                self.assertEqual(len(lines), 5330)
                total = last = 0
                for i, line in enumerate(lines[1:]):
                    k, frame, arm, calls, pair, old, refused, proc, span = map(int, line.split(","))
                    self.assertEqual((k, frame, refused), (i, i+73, 0))
                    if i < 5328:
                        order = "ABBA" if i < 144 + 2592 else "BAAB"
                        expected = mode != 1 and ((order[(i//12) % 4] == "B") != (mode == 3))
                        self.assertEqual((arm, calls, pair, old), (expected, 65, arm*65, (1-arm)*65))
                        if i >= 144:
                            total += arm
                    else:
                        self.assertEqual((calls, pair, old), (0, 0, 0))
                    if i % 3:
                        self.assertEqual((proc, span), (0, 0))
                    elif i:
                        self.assertGreater(proc, last)
                        last = proc
                self.assertEqual(total, 2592 if mode > 1 else 0)


if __name__ == "__main__":
    unittest.main()
