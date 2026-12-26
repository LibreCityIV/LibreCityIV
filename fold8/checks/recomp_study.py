"""Reproduce the Mac study on disposable copies of the original sources."""
import csv
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "runtime/core"


def run(work, name, source, expected, marker):
    path = work / (name + ".c")
    path.write_text(source)
    binary = work / name
    subprocess.run(["clang", "-O2", "-I", CORE, path, "-o", binary], check=True)
    result = subprocess.run([binary], capture_output=True, text=True, timeout=10)
    log = result.stdout + result.stderr
    print(name, result.returncode, log, flush=True)
    if result.returncode != expected or marker not in log:
        raise RuntimeError(f"{name}: result differs from the original study")


def study(work):
    test = (ROOT / "tests/lifter_diff_test.c").read_text()
    # The test hook now uses longjmp, matching the runtime's noreturn contract.
    run(work, "with_fastfail", test, 0, "[OK]")
    probe = Path(__file__).with_name("roundps_probe.c").read_text()
    run(work, "guest_mxcsr", probe, 0, "PASS: MXCSR")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        study(Path(directory))
    with (ROOT / "fold8/evidence/post-frames.csv").open() as stream:
        for row in csv.DictReader(stream):
            offset = int(row["tone_draw"]) - int(row["win_tone"])
            print(row["run"], row["scene"], offset, row["same_15"],
                  row["src_unique"], row["dst_unique"], row["shared_mae"])
