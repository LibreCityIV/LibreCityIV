"""Compare direct material draws from the local Fold8 CE lift and the ARM64 override."""
import argparse
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "runtime"
CE = "9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True, help="Trusted local output of lift.py")
    parser.add_argument("--expect-inversion", "--old-control", action="store_true",
                        help="Compile the non-Fold8 control and require the old inversion")
    parser.add_argument("--matrix", action="store_true",
                        help="Also compare A/B sequences up to five draws with and without override")
    args = parser.parse_args()
    if (args.chunks.parent / "complete").read_text().strip() != CE:
        parser.error("Expected the Fold8 CE lift")
    names = ("L_00DD4C50_orig", "L_00DBEBE0", "L_00DBC8F0", "L_00DC1F80", "L_00DC1E40_orig")
    bodies = {}
    for path in args.chunks.glob("gta4_chunk_*.c"):
        src = path.read_text()
        for name in names:
            pos = src.find(f"void {name}(")
            if pos != -1:
                if name in bodies:
                    parser.error(f"Duplicate {name}")
                bodies[name] = src[pos:src.index("\n}", pos) + 2]
    if missing := set(names) - bodies.keys():
        parser.error(f"Missing CE functions: {sorted(missing)}")
    with tempfile.TemporaryDirectory(prefix="material-", dir="/tmp") as work:
        tmp = Path(work)
        (tmp / "material_lift.h").write_text("\n".join(bodies.values()))
        common = ["-O1", "-fvisibility=hidden",
                  "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                  "-I", RUNTIME / "core", "-I", tmp]
        subprocess.run(["xcrun", "clang", "-std=gnu11", "-DGTA4_FOLD8_CE=1", *common, "-c", HERE / "material_probe.c",
                        "-o", "probe.o"], cwd=tmp, check=True)
        source = RUNTIME / "native_overrides/rage_hotspots_neon.cpp"
        if not args.expect_inversion:
            common.append("-DGTA4_FOLD8_CE=1")
        subprocess.run(["xcrun", "clang++", "-std=c++17", *common, "-Wl,-dead_strip",
                        "-I", RUNTIME / "native_overrides", source,
                        "probe.o", "-o", "probe"], cwd=tmp, check=True)
        flags = ["--expect-inversion"] if args.expect_inversion else []
        if args.matrix:
            flags.append("--matrix")
        raise SystemExit(subprocess.run([tmp / "probe", *flags], cwd=tmp, timeout=30).returncode)


if __name__ == "__main__":
    main()
