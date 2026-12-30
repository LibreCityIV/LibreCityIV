#!/usr/bin/env python3
"""Exercise DXVK bridge ownership and dynamic VB/IB uploads with the stage 1 headers."""
import argparse
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True, help="android_deps.sh output/deps")
    parser.add_argument("--control", action="store_true", help="also check the old ownership bug")
    parser.add_argument("--thread", action="store_true", help="Run the same probe under ThreadSanitizer")
    parser.add_argument("--alpha", action="store_true", help="include FoldInputs alpha observation")
    args = parser.parse_args()
    sanitizer = "thread" if args.thread else "address,undefined"
    dirs = (BRIDGE, BRIDGE / "sal_compat", BRIDGE.parent / "core",
            args.deps / "sdl2/include", args.deps / "dxvk/include/dxvk")
    for path in dirs:
        if not path.is_dir():
            parser.error(f"Missing headers in {path}")
    with tempfile.TemporaryDirectory(prefix="fold8-dxvk-") as tmp:
        binary = Path(tmp) / "probe"
        command = ["xcrun", "clang++", "-std=c++20", "-O1", "-fvisibility=hidden",
                   f"-fsanitize={sanitizer}", "-fno-sanitize-recover=all",
                   "-DGTA4_ENABLE_DXVK_NATIVE=1", "-Wl,-dead_strip",
                   *(f"-I{path}" for path in dirs),
                   HERE / "dxvk_lifetime.cpp", "-o", binary]
        if args.control:
            subprocess.run(command, check=True)
            control = subprocess.run([binary], text=True, stdout=subprocess.PIPE)
            if control.returncode != 42 or "one redundant Release" not in control.stdout:
                raise SystemExit(f"Unexpected control result ({control.returncode}) {control.stdout}")
            print("Control reproduced one redundant Release", flush=True)
        if args.alpha:
            command.append("-DGTA4_FOLD_ALPHA=1")
        subprocess.run([*command, "-DGTA4_FOLD8_CE=1"], check=True)
        run = subprocess.run([binary], check=True, stdout=subprocess.PIPE, text=True, timeout=30)
        print(run.stdout, end="")
        if "PASS: dynamic VB/IB" not in run.stdout:
            raise SystemExit("Missing dynamic buffer regression checks")


if __name__ == "__main__":
    main()
