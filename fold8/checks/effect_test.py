"""Exercise the native material bind with the CE shim and synthetic texture callbacks."""
from pathlib import Path
import platform
import subprocess
import tempfile
import unittest


@unittest.skipUnless(platform.system() == "Darwin" and platform.machine() == "arm64",
                     "requires Apple Silicon and Apple Clang")
class EffectTest(unittest.TestCase):
    def test_bind(self):
        here = Path(__file__).resolve().parent
        native = here.parents[1] / "runtime/native_overrides/rage_hash_math.cpp"
        common = ["-O3", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden",
                  "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        with tempfile.TemporaryDirectory() as root:
            tmp = Path(root)
            subprocess.run(["clang", "-std=gnu11", "-D_DARWIN_C_SOURCE", *common, "-c",
                            here / "effect.c", "-o", tmp / "effect.o"], check=True)
            subprocess.run(["clang++", "-std=c++20", "-Wl,-dead_strip", *common, native,
                            tmp / "effect.o", "-o", tmp / "probe"], check=True)
            subprocess.run([tmp / "probe"], check=True)


if __name__ == "__main__":
    unittest.main()
