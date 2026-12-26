"""Arm, trigger and collect frame traces from the private Fold8 test package.

The caller owns the USB reservation, offline check, process and thermal guard.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import time

PACKAGE = "com.gta4recomp.fold8"
ROOT = Path(__file__).resolve().parents[2]
TRACES = "files/fold-traces"
CAPTURE = "files/fold-capture"
ENABLE = "files/fold-watch"
PREFIX = f"run-as {PACKAGE} "


def adb(serial, *args, timeout=30):
    return subprocess.check_output(["adb", "-s", serial, *args], timeout=timeout)


def shell(serial, command):
    return adb(serial, "shell", command).decode().strip()


def recent(serial):
    names = shell(serial, PREFIX + f"ls -1 {TRACES}").splitlines()
    return str(max(int(x) for x in names if re.fullmatch(r"[0-9]+", x)))


def listing(serial, run):
    if not re.fullmatch(r"[0-9]+", run):
        raise ValueError("invalid run")
    return shell(serial, PREFIX + f"ls -1 {TRACES}/{run}").splitlines()


def guard(serial, pid):
    from route import focused_pid
    status = shell(serial, f"pidof {PACKAGE}; dumpsys window | grep mCurrentFocus")
    focused_pid(status, pid)


def trigger(serial, pid, count, timeout=15):
    if count not in (1, 2, 3):
        raise ValueError("capture takes 1..3 frames")
    guard(serial, pid)
    run = recent(serial)
    seen = set(listing(serial, run))
    tmp = CAPTURE + ".tmp"
    shell(serial, PREFIX + f"sh -c 'set -e; test ! -e {CAPTURE}; echo {count} > {tmp}; mv {tmp} {CAPTURE}'")
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            time.sleep(.25)
            guard(serial, pid)
            fresh = set(listing(serial, run)) - seen
            done = sorted(int(f[:-4]) for f in fresh if re.fullmatch(r"[0-9]+\.bin", f)
                          and f[:-4] + ".ppm" in fresh)
            if len(done) == count:
                if done != list(range(done[0], done[0] + count)):
                    raise ValueError("non-consecutive captured frames")
                return run, done
        raise TimeoutError("no complete capture, check FoldTrace and .part files")
    finally:
        shell(serial, PREFIX + f"rm -f {CAPTURE} {tmp}")


def collect(serial, run, out):
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("keep traces outside the repository")
    names = listing(serial, run)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in sorted(names):
        if not re.fullmatch(r"(?:[0-9]+\.(?:ppm|bin|vk|spv)(?:\.part)?|[0-9]+-[0-9]+-(?:pre|A|B|C)\.ppm|[0-9]+-[0-9]+-[0-7]\.z24|(?:frames|actions)\.csv|[0-9]+-[0-9]+\.(?:mask|f16)|shot-(?:[0-9]|1[0-5])-[0-2]\.p6)", name):
            continue
        remote = f"{TRACES}/{run}/{name}"
        size = int(shell(serial, PREFIX + f"stat -c %s {remote}"))
        if size < 0 or size > 96 * 1024**2:
            raise ValueError("unexpected capture size")
        data = adb(serial, "exec-out", "run-as", PACKAGE, "cat", remote, timeout=60)
        if len(data) != size:
            raise ValueError(f"{name} changed during collection or unexpected adb output")
        (out / name).write_bytes(data)
        print(name, size, flush=True)
    if not all((out / f).exists() for f in ("actions.csv", "frames.csv")):
        raise ValueError("missing frame history")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    p = parser.add_subparsers(dest="action", required=True)
    p.add_parser("arm").add_argument("--sky", choices=("never", "less", "depth", "literal", "uv", "vector", "fp", "noftz"))
    p.add_parser("disarm")
    t = p.add_parser("trigger")
    t.add_argument("--pid", type=int, required=True)
    t.add_argument("--count", type=int, choices=[1, 2, 3], default=1)
    c = p.add_parser("pull")
    c.add_argument("--run")
    c.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    if a.action == "trigger":
        print(*trigger(a.serial, a.pid, a.count))
    elif a.action == "pull":
        collect(a.serial, a.run or recent(a.serial), a.out)
    elif a.action == "arm":
        if shell(a.serial, f"pidof {PACKAGE} || true"):
            raise RuntimeError("arm before launching the test package")
        shell(a.serial, PREFIX + f"rm -f {CAPTURE} {CAPTURE}.tmp")
        shell(a.serial, PREFIX + "rm -f files/fold-sky")
        if a.sky:
            cmd = "touch files/fold-sky" if a.sky == "never" else f"printf {a.sky} > files/fold-sky"
            shell(a.serial, PREFIX + f"sh -c '{cmd}'")
        shell(a.serial, PREFIX + f"touch {ENABLE}")
    else:
        shell(a.serial, PREFIX + f"rm -f {CAPTURE} {CAPTURE}.tmp {ENABLE} files/fold-sky")


if __name__ == "__main__":
    os.umask(0o077)
    main()
