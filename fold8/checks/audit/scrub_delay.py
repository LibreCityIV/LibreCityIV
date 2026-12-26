"""Stall a D3D9 publisher before its write, then reuse real guest VAs. Mac host only."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[2] / "runtime/d3d9_bridge"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serialized-control", action="store_true",
                        help="Also require observed contention on the actual free-list mutex")
    parser.add_argument("--thread", action="store_true", help="Use ThreadSanitizer instead of ASan/UBSan")
    args = parser.parse_args()
    source = (BRIDGE / "d3d9_shim.c").read_text()
    write = "    g_sc_scrub_ring[head & (GTA4_SC_SCRUB_CAP - 1u)] = guest_va;"
    if source.count(write) != 1:
        raise ValueError("Review the publication point in d3d9_sc_scrub_destroyed_obj")
    # Only add a scheduling point. Both modes use the production locking order.
    source = source.replace(write, "    pause_before_publish();\n" + write)
    with tempfile.TemporaryDirectory(prefix="fold8-scrub-") as work:
        tmp = Path(work)
        (tmp / "scrub_probe_shim.c").write_text(source)
        exe = tmp / "scrub"
        sanitizers = "thread" if args.thread else "address,undefined"
        subprocess.run(["clang", "-std=gnu11", "-D_DARWIN_C_SOURCE", "-DSCRUB_DELAY", "-DGTA4_FOLD8_CE=1",
                        "-fvisibility=hidden", "-Wl,-dead_strip", "-O1",
                        f"-fsanitize={sanitizers}", "-fno-sanitize-recover=all",
                        "-I", tmp, "-I", BRIDGE, HERE / "scrub.c", BRIDGE.parent / "core/mem.c",
                        "-o", exe], check=True)
        failures = 0
        for _ in range(10):
            result = subprocess.run([exe], stdout=subprocess.PIPE, text=True, timeout=8)
            print(result.stdout, end="")
            if result.returncode not in (0, 3):
                result.check_returncode()
            if args.serialized_control and result.returncode == 0 and "B serialized:" not in result.stdout:
                raise ValueError("Control did not exercise serialization")
            failures += result.returncode == 3
        print(f"Missed rebinds: {failures}/10")
        return int(failures != 0)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"Invalid scrub probe: {exc}", file=sys.stderr)
        raise SystemExit(2)
