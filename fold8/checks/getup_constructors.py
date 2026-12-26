"""Probe the CE ragdoll transition and candidate lists in a synthetic world on Mac."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import ce
from port_codegen import locate_leaves


HERE = Path(__file__).resolve().parent
FUNCTIONS = ("0166F320", "0166F3E0", "01669D20", "01669D70", "01670A30", "01671B60", "015FF3C0")


def header(chunks, tmp):
    if (chunks.parent / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("use a complete CE translation")
    locations = locate_leaves(chunks.glob("gta4_chunk_*.c"), dict.fromkeys(FUNCTIONS))
    lines = [f"void L_{va}(CPU *);" for va in FUNCTIONS]
    for va, path in locations.items():
        src = path.read_text()
        start = src.index(f"void L_{va}(")
        lines.append(src[start:src.index("\n}", start) + 2])
    (tmp / "getup_generated.h").write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True, help="trusted private lift.py chunks")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fold-getup-") as work:
        tmp = Path(work)
        header(args.chunks, tmp)
        exe = tmp / "probe"
        subprocess.run(["xcrun", "clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                        "-Wno-parentheses-equality", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-I", ce.ROOT / "runtime/core", "-I", tmp,
                        HERE / "getup_constructors.c", "-o", exe], cwd=tmp, check=True)
        subprocess.run([exe], cwd=tmp, check=True, timeout=10)


if __name__ == "__main__":
    main()
