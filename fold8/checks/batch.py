"""Exercise the FoldBatch CPU cache and recorder under ASan and UBSan."""
import csv
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def main():
    with tempfile.TemporaryDirectory(prefix="fold8-batch-") as work:
        tmp = Path(work)
        exe = tmp / "batch"
        # Keep matches() and Recorder. Skip the D3D9 device queries.
        src = (BRIDGE / "fold8_batch_dxvk.h").read_text()
        (tmp / "recorder.inc").write_text(
            src[:src.index("inline bool shadowShaders(")] +
            src[src.index("class Recorder {"):])
        subprocess.run(["clang++", "-std=c++20", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer", "-pthread", "-I", BRIDGE, "-I", tmp,
                        HERE / "batch.cpp", "-o", exe], check=True)
        subprocess.run([exe], cwd=tmp, check=True)
        path, = tmp.glob("fold-batch-*.csv")
        with path.open() as stream:
            rows = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(stream)]
        expected = [
            dict(frame=30, focused=4, groups=2, hits=1, group_draws=4, repeat_savings=1,
                 source_bytes=306, packed_bytes=270, reused_bytes=270, overlaps=0),
            dict(frame=60, hr=0x8876086c, focused=18, groups=0, overlaps=1, packed_bytes=0),
            dict(frame=108000, focused=0, groups=0, overlaps=0, source_bytes=306),
        ]
        if (len(rows) != len(expected) or not rows[0]["observer_ns"] or
                any(not e.items() <= r.items() for e, r in zip(expected, rows))):
            raise SystemExit(f"Unexpected FoldBatch CSV: {rows}")
        print("PASS: FoldBatch recording, command order, errors, thread changes and overlap")


if __name__ == "__main__":
    main()
