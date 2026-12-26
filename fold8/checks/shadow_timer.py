"""Verify asynchronous DXVK shadow timing and exact tick conversion."""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def main():
    with tempfile.TemporaryDirectory(prefix="fold8-shadow-timer-") as work:
        exe = Path(work) / "shadow_timer"
        subprocess.run(["clang++", "-std=c++20", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer", "-I", BRIDGE, HERE / "shadow_timer.cpp",
                        "-o", exe], check=True)
        run = subprocess.run([exe], stdout=subprocess.PIPE, text=True, timeout=30, check=True)
    rows = [tuple(map(int, row.split(","))) for row in run.stdout.splitlines()]
    max64 = (1 << 64) - 1
    expected = [
        (5, 200, 201, 19_200_000, 0, 52, 1),
        (4, 100, 19_300, 19_200_000, 0, 1_000_000, 1),
        (6, 100, 120, 19_200_000, 1, 0, 0),
        (7, 100, 99, 19_200_000, 1, 0, 0),
        (8, 100, 100, 19_200_000, 0, 0, 0),
        (9, 100, 120, 0, 0, 0, 0),
        (10, 0, max64, 1, 0, 0, 0),
        (11, 0, max64, 1_000_000_000, 0, max64, 1),
        (12, 4, 50, 1_000_000_000, 0, 46, 1),
        *((i, i, 2*i, 1_000_000_000, 0, i, 1) for i in range(20, 44)),
        (46, 0, 19_200, 19_200_000, 0, 1_000_000, 1),
    ]
    if rows != expected:
        raise SystemExit(f"Unexpected timer samples {rows}")
    print("PASS: GPU timer, phase markers, pending queries, 24-slot saturation, errors and device change")


if __name__ == "__main__":
    main()
