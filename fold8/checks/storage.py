"""Inspect old Fold8 APK symbol bundles under one explicit build output."""
import argparse
import fcntl
import filecmp
import os
from pathlib import Path
import re
import time


def clean(out, apply=False):
    if out.resolve() != Path(os.path.abspath(out)):
        raise ValueError("Use the real build directory")
    root = out / "symbols"
    lock = out / ".build.lock"
    current = out / "fold8-ce.apk"
    if any(p.is_symlink() for p in (root, lock, current)) or not current.is_file():
        raise ValueError("Expected a local APK and real symbol directory")
    with lock.open("rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        bundles = []
        for d in root.iterdir():
            if d.is_symlink() or not d.is_dir() or not re.fullmatch("[a-f0-9]{40}", d.name):
                continue
            pair = (d / current.name, d / "libgta4recomp.so")
            if all(not p.is_symlink() and p.is_file() for p in pair):
                bundles.append((max(p.stat().st_mtime for p in pair), pair))
        total = 0
        cutoff = time.time() - 7 * 86400
        for stamp, pair in sorted(bundles, reverse=True)[2:]:
            apk, lib = pair
            if stamp >= cutoff or (apk.parent / ".keep").exists():
                continue
            if filecmp.cmp(current, apk, shallow=False):
                continue
            size = sum(p.stat().st_size for p in pair)
            print(apk.parent, size)
            if apply:
                lib.unlink()
                apk.unlink()
            total += size
        return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--apply", action="store_true", help="Remove listed pairs")
    args = parser.parse_args()
    size = clean(args.out, args.apply)
    print("Removed" if args.apply else "Preview", size, "logical bytes")
