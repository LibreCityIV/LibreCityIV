"""Probe CE playback and camera calls on Mac. All generated code stays in a temporary directory."""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

import ce
from port_codegen import locate_leaves
from visual_assets import checked_path


HERE = Path(__file__).resolve().parent
# Lifted CE entry points, their record lookups, handle conversions and playback helpers.
# Tail jumps to the duration/time lookups are local labels within the enclosing functions.
RECORD = """
01556140 0155B570 014B83A0 014B8050 01556400 0155BA30 015565C0 0155C1C0 014B8490
00E29D20 00E47020 015557D0 0155A1F0 01555D90 0155ACC0 014B8C60 01556D00 0155CCF0
015580A0 0155EF50 014BA310 014B9C30 01558180 0155F080 014BA4E0 014BA580
""".split()
CAMERA = """
01516930 015175B0 01516FF0 01517380 015165D0 01516BB0 01516B30 01516980
01516CB0 015169E0 01517230 015175F0 01516DB0 01516E30
01346ED0 01518640 013474F0 013638A0 00E47110 015184C0 015183A0 01518040
01346A10 01347330 013474B0 015187E0 01518810 013478E0 01347900
""".split()
STOCK = "8ede2be46a6a1359311ff4f20e179a45d8a853358624d09dde251e5fc98f7d2c"


def header(chunks, tmp):
    if (chunks.parent / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("use a complete CE translation")
    names = RECORD + CAMERA
    locations = locate_leaves(chunks.glob("gta4_chunk_*.c"), dict.fromkeys(names))
    lines = [f"void L_{va}(CPU *);" for va in names]
    for va, path in locations.items():
        src = path.read_text()
        start = src.index(f"void L_{va}(")
        lines.append(src[start:src.index("\n}", start) + 2])
    (tmp / "pass953_generated.h").write_text("\n".join(lines))


def recording(root):
    if root is None:
        # A synthetic line with a final short interval and point 16 at 4200 ms.
        times = [260 * i for i in range(16)] + [4200, 4460, 4720, 4980, 5240, 5451]
        return b"".join(struct.pack("<I16x3f", t, i * .5, -i, 1 + .25 * i)
                        for i, t in enumerate(times))
    path = checked_path(root.resolve(strict=True), Path("common/data/paths/carrec953.rrr"))
    with path.open("rb") as src:
        data = src.read(22 * 32 + 1)
    if hashlib.sha256(data).hexdigest() != STOCK:
        raise ValueError("expected stock CE carrec953.rrr")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True, help="trusted private lift.py chunks")
    parser.add_argument("--ce", type=Path, help="read the original IV trajectory instead of synthetic points")
    args = parser.parse_args()
    data = recording(args.ce)
    with tempfile.TemporaryDirectory(prefix="fold953-") as work:
        tmp = Path(work)
        header(args.chunks, tmp)
        exe = tmp / "probe"
        subprocess.run(["xcrun", "clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                        "-Wno-parentheses-equality", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-I", ce.ROOT / "runtime/core", "-I", tmp,
                        HERE / "pass953_thunks.c", "-o", exe], cwd=tmp, check=True)
        subprocess.run([exe], input=data, cwd=tmp, check=True, timeout=10)
        print(f"PASS {len(RECORD)} playback functions, {len(CAMERA)} camera functions,"
              f" {'stock' if args.ce else 'synthetic'} points, synthetic world")


if __name__ == "__main__":
    main()
