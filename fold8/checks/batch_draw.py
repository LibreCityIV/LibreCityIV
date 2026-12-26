"""Run the real FoldBatch submission queue on a mock D3D9 device."""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def main():
    with tempfile.TemporaryDirectory(prefix="fold8-batch-draw-") as work:
        exe = Path(work) / "batch_draw"
        subprocess.run(["clang++", "-std=c++20", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer", "-pthread", "-I", BRIDGE,
                        HERE / "batch_draw.cpp", "-o", exe], cwd=work, check=True)
        subprocess.run([exe], cwd=work, check=True)


if __name__ == "__main__":
    main()
