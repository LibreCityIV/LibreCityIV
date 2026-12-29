"""Probe the pinned DXVK command chunk without building a graphics backend."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK 19ed75f sources")
class CommandChunkTest(unittest.TestCase):
    def test_indexed_draw_runs(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            src = root / "src"
            shutil.copytree(Path(os.environ["FOLD8_ANDROID_DXVK"]) / "src", src)
            patch = HERE.parents[1] / "tools/android/apply_dxvk_android_patch.py"
            subprocess.run([sys.executable, "-B", patch, root], check=True,
                           stdout=subprocess.DEVNULL, timeout=30)
            header = (src / "dxvk/dxvk_cs.h").read_text()
            body = (src / "dxvk/dxvk_cs.cpp").read_text()
            chunk = header[header.index("  constexpr static size_t DxvkCsChunkSize"):
                           header.index("  class DxvkCsChunkPool {")]
            chunk += body[body.index("  DxvkCsChunk::DxvkCsChunk()"):
                          body.index("  DxvkCsChunkPool::DxvkCsChunkPool()")]
            (root / "chunk.inc").write_text(chunk)
            exe = root / "chunk"
            subprocess.run(["c++", "-std=c++17", "-O2", "-fsanitize=alignment",
                            "-fno-sanitize-recover=all", "-I", src, "-I", root,
                            HERE / "dxvk_cs.cpp", "-o", exe], check=True, timeout=30)
            subprocess.run([exe], check=True, timeout=5)


if __name__ == "__main__":
    unittest.main()
