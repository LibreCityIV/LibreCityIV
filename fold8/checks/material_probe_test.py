"""Observe the Fold8 native material flags without a CE lift."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(shutil.which("clang") and shutil.which("clang++"), "requires Clang")
class MaterialRestore(unittest.TestCase):
    def test_direct_draw_with_culling_and_override(self):
        here = Path(__file__).resolve().parent
        runtime = here.parents[1] / "runtime"
        flags = ["-O1", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden", "-ffunction-sections",
                 "-I", runtime / "core"]
        strip = "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections"
        with tempfile.TemporaryDirectory() as work:
            obj, exe = Path(work) / "model.o", Path(work) / "model"
            subprocess.run(["clang", "-std=gnu11", *flags, "-DMATERIAL_STANDALONE",
                            "-c", here / "material_probe.c", "-o", obj], check=True)
            subprocess.run(["clang++", "-std=c++17", *flags, strip,
                            runtime / "native_overrides/rage_hotspots_neon.cpp",
                            obj, "-o", exe], check=True)
            subprocess.run([exe], check=True, timeout=10)
