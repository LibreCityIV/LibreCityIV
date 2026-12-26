"""Host probe of the one-shot Fold8 IV marker. Optionally test local CE handlers."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1] / "runtime/core"
REG = {
    "01541F30": "62E319C6", "01541ED0": "511454A9", "0152F970": "71184DA3",
    "0152ED70": "2B5C06E6", "015312A0": "57C758F0", "015315A0": "46B5523B",
    "015172B0": "48740598",
}
HELPERS = ("01543880", "015437B0", "012CFBE0", "00E47020", "00E29D20",
           "015387E0", "01536740", "0153B730")


def handlers(chunks, tmp):
    names = set(REG).union(HELPERS)
    body = {}
    seen = set()
    for path in chunks.glob("gta4_chunk_*.c"):
        src = path.read_text()
        for match in re.finditer(r"^void L_([0-9A-F]{8})\(", src, re.M):
            va = match[1]
            if va in names:
                if va in body:
                    raise SystemExit(f"Duplicate CE function {va}")
                body[va] = src[match.start():src.index("\n}", match.start())+2]
        for va, code in REG.items():
            first = f"push32(c, GVA(0x{va}));"
            start = src.find(first)
            if start != -1:
                group = src[start:].split("\n", 3)
                if f"push32(c, 0x{code}u);" in group[1] and "L_011FE820(c);" in group[2]:
                    seen.add(va)
    if body.keys() != names or seen != set(REG):
        raise SystemExit(f"Missing CE functions {names-body.keys()} or registrations {set(REG)-seen}")
    decls = [f"void L_{va}(CPU *c);" for va in sorted(names)]
    (tmp / "generated_trip.h").write_text("\n".join([*decls, *body.values()]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, help="Trusted local output from lift.py")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fold8-trip-") as work:
        tmp = Path(work)
        build = ["xcrun", "clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                 "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                 HERE / "fold_teleport.c", CORE / "mem.c", "-o", tmp / "probe"]
        subprocess.run(build, cwd=tmp, check=True)
        subprocess.run([tmp / "probe"], cwd=tmp, check=True, timeout=10)
        if args.chunks:
            handlers(args.chunks, tmp)
            subprocess.run([*build, "-DPROBE_CE_TRIP", "-I", tmp], cwd=tmp, check=True)
            subprocess.run([tmp / "probe"], cwd=tmp, check=True, timeout=10)


if __name__ == "__main__":
    main()
