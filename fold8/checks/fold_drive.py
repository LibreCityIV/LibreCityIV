"""Simulate the isolated CE drive. Optionally cross-check actual CE registrations."""
from pathlib import Path
import argparse
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "runtime"


def check(chunks, work):
    source = (RUNTIME / "win32/fold8_drive.h").read_text()
    expected = dict(re.findall(r"FD_\w+ = 0x(\w{8}), /\* (\w{8}) \*/", source))
    if not expected:
        raise ValueError("no drive registrations")
    missing = set(expected)
    functions = set()
    wrappers = {"01555370", "01549100", "015496D0", "01555E50", "01555C40"}
    bodies = {}
    for path in chunks.glob("gta4_chunk_*.c"):
        text = path.read_text()
        for fn in re.finditer(r"^void L_([0-9A-F]{8})\(", text, re.M):
            functions.add(fn[1])
            if fn[1] in wrappers:
                bodies[fn[1]] = text[fn.start():text.index("\n}", fn.start()) + 2]
        if "L_011FE820(c);" not in text:
            continue
        for match in re.finditer(r"push32\(c, GVA\(0x(\w+)\)\);.*\n"
                                 r"\s*push32\(c, 0x(\w+)u\);.*\n"
                                 r"[^\n]*L_011FE820\(c\);", text):
            if expected.get(match[1]) == match[2].zfill(8):
                missing.discard(match[1])
    missing.update(expected.keys() - functions)
    if missing:
        raise ValueError(f"unverified CE handlers {sorted(missing)}")
    if set(bodies) != wrappers:
        raise ValueError("missing drive thunk")
    (work / "drive_generated.h").write_text("\n".join(bodies.values()))
    print(f"PASS {len(expected)} CE registrations and handler bodies")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fold-drive-") as work:
        run = Path(work) / "drive"
        build = ["xcrun", "clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                 "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                 HERE / "fold_drive.c", RUNTIME / "core/mem.c", "-o", run]
        subprocess.run(build, cwd=work, check=True)
        subprocess.run([run], cwd=work, check=True, timeout=12)
        if args.chunks:
            check(args.chunks, Path(work))
            subprocess.run([*build, "-DPROBE_CE_DRIVE", "-I", work], cwd=work, check=True)
            subprocess.run([run], cwd=work, check=True, timeout=12)
            print("PASS 5 lifted CE thunks, synthetic endpoints")


if __name__ == "__main__":
    main()
