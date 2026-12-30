"""Exercise the AArch64 shader constant cache with its real owner checks."""
import platform
import subprocess
import tempfile
import unittest
from pathlib import Path

from wvp_lab import analyze

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "runtime"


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

    def test_lab(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            exe, csv = root / "wvp", root / "wvp.csv"
            shim = RUNTIME / "d3d9_bridge"
            flags = ["-O3", "-DGTA4_FOLD8_CE=1", "-DFOLD_WVP_TEST=1", "-D_DARWIN_C_SOURCE",
                     "-fvisibility=hidden", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                     "-I", root, "-I", shim]
            subprocess.run(["clang++", "-std=c++17", *flags, "-c",
                            RUNTIME / "native_overrides/rage_hash_math.cpp", "-o", root / "native.o"],
                           check=True)

            def build():
                subprocess.run(["clang", "-std=gnu11", *flags, "-c", HERE / "wvp_lab.c",
                                "-o", root / "test.o"], check=True)
                subprocess.run(["clang++", *flags, "-Wl,-dead_strip", root / "test.o",
                                root / "native.o", "-o", exe], check=True)

            build()
            subprocess.run([exe, csv, "3055"], check=True)
            self.assertEqual(analyze(csv)["tail"], 2)
            subprocess.run([exe, csv, "3055", "reset"], check=True)
            with self.assertRaisesRegex(ValueError, "errors=2 "):
                analyze(csv)
            subprocess.run([exe, csv, "6000000"], check=True)
            out = analyze(csv)
            self.assertEqual((out["calls"], out["warm_refused"], out["groups"]), (6000006, 4, 2903))
            self.assertEqual((out["road_checks"], out["road_wrapped"]), (1503, 753))
            self.assertGreater(min(out["road_split"], out["road_repeat"]), 0)
            self.assertEqual(out["summary"]["mixed"]["n"], 2157)
            data = csv.read_text()
            csv.write_text(data[:-1])
            with self.assertRaisesRegex(ValueError, "truncated"):
                analyze(csv)
            rows = data.splitlines(keepends=True)
            rows[3], rows[4] = rows[4], rows[3]
            csv.write_text("".join(rows))
            with self.assertRaisesRegex(ValueError, "order"):
                analyze(csv)

            # Deliberately compare PS against the VS match mask in a temporary build.
            source = (shim / "d3d9_shim.c").read_text()
            self.assertEqual(source.count("vaddvq_u32(eq_ps)"), 1)
            (root / "d3d9_shim.c").write_text(source.replace("vaddvq_u32(eq_ps)", "vaddvq_u32(eq_vs)"))
            build()
            subprocess.run([exe, csv, "3055"], check=True)
            with self.assertRaisesRegex(ValueError, "errors=28 "):
                analyze(csv)
            self.assertEqual(csv.read_text().split(",")[5], "1")


if __name__ == "__main__":
    unittest.main()
