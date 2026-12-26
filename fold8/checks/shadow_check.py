"""Check the FoldBatch shadow comparison, including DXVK INTZ and rollback."""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def main():
    with tempfile.TemporaryDirectory(prefix="fold8-shadow-") as work:
        exe = Path(work) / "shadow_check"
        subprocess.run(["clang++", "-std=c++20", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer", "-I", BRIDGE, HERE / "shadow_check.cpp",
                        "-o", exe], check=True)
        run = subprocess.run([exe], stdout=subprocess.PIPE, text=True, timeout=30, check=True)
        rows = [list(map(int, row.split(","))) for row in run.stdout.splitlines()]
    if len(rows) != 11:
        raise SystemExit(f"Unexpected row count {len(rows)}")
    for i, row in enumerate(rows):
        if (len(row) != 16 or row[:6] != [30, i, 7, 2, 4, int(i < 6)]
                or row[-1] != int(i == 0)):
            raise SystemExit(f"Unexpected read or match flag {row}")
        if i < 6:
            expected = ([int(i != 3)] * 2 + [int(i != 4)] * 2 +
                        [int(i == 1), int(i == 2), int(i != 4)] + [int(i == 5)] * 2)
            if row[6:-1] != expected:
                raise SystemExit(f"Unexpected counters {row}")
    print("PASS: R32F + INTZ shadow checks, non-empty maps, stencil, failures and state restoration")


if __name__ == "__main__":
    main()
