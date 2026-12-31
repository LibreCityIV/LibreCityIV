"""Exercise the IV Lab walk, withheld stick and independent mission checks."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "runtime"


def bindings(chunks, work):
    header = "".join((RUNTIME / f"win32/fold8_{name}.h").read_text() for name in ("story", "cab"))
    expected = dict(re.findall(r"FD_(?:STORY|CAB)_\w+ = 0x(\w{8}), /\* (\w{8}) \*/", header))
    order = ("00D9BA60 01264E50 012DB5A0 011FC6D0 0156E840 01511B80 015119F0 "
             "01546060 01545FD0 012DCF80 01526480 015245F0 013537D0 0151ACF0 "
             "0151AB30 0151ACE0 0151AB20 0151AE60 0151AC50 0154E420 015498C0 00E29D20 014E1120 "
             "012DCD20 01538320 0155C290 015276E0 014A1250 012CF860 012CBCC0 "
             "01526810 01523BB0 015247E0 "
             "01508E30 01508E60 012F72D0 012F7380 012F7280 012F73E0 013DEAB0 014876F0 "
             "014874C0 01488400 01509630 01509990 0154CB60 0154CAF0 01549100 01487560 014BB0C0 "
             "0154BE30 01548C60 0152CBE0 0152AB10 01526320 01524520 01399750 013996D0 "
             "012914F0 01522150 0151C700 01386460 01546920 01546380 012CFBE0 01544320 01542530 "
             "01522190 0151C720 015222E0 0151C7C0 00E47020 0155AB20 "
             "01555CF0 0155C230 01556660 01536B90 0152EF50 0155A830 01555BA0 "
             "0155AE70 01555E50 013D9450 0155B2F0 01556000 00E1F9E0 01539200 0152FDD0 "
             "01538E10 0152FC80 01536740 0152ED70 0172EFC0 01336720 0135CFD0 "
             "0135BE20 0135CD60 0135BBE0 00F772C0").split()
    bodies = {}
    for path in chunks.glob("gta4_chunk_*.c"):
        src = path.read_text()
        for va in order:
            start = src.find(f"void L_{va}(")
            if start >= 0:
                bodies[va] = src[start:src.index("\n}", start)+2]
        if "L_011FE820(c);" in src or "L_011FFD40(c);" in src:
            for m in re.finditer(r"push32\(c, GVA\(0x(\w+)\)\);.*\n"
                                 r"\s*push32\(c, 0x(\w+)u\);.*\n"
                                 r"[^\n]*L_(?:011FE820|011FFD40)\(c\);", src):
                if expected.get(m[1]) == m[2].zfill(8):
                    del expected[m[1]]
    if expected or set(bodies) != set(order):
        raise ValueError(f"unverified CE story functions {expected}")
    (work / "story_generated.h").write_text("\n".join(bodies[v] for v in order))


def simulate(work, chunks=None, *, walk=False):
    flags = ["-O1", "-DGTA4_FOLD8_CE", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all", "-fvisibility=hidden"]
    if walk:
        flags.append("-DGTA4_LAB_WALK=1")
    if chunks:
        bindings(chunks, work)
        flags += ["-DPROBE_STORY", "-I", work]
    compiler = ["xcrun", "clang", *flags]
    for src, extra, obj in [(RUNTIME / "input/sdl_rp6_input.c", ["-D__ANDROID__"], "pad.o"),
                            (RUNTIME / "native_overrides/rage_hash_math.cpp", ["-std=c++17"], "hash.o")]:
        subprocess.run([*compiler, *extra, "-c", src, "-o", obj], cwd=work, check=True)
    subprocess.run([*compiler, "-std=gnu11", HERE / "lab_story.c", RUNTIME / "core/mem.c",
                    "pad.o", "hash.o", "-Wl,-dead_strip", "-o", "story"], cwd=work, check=True)
    subprocess.run([work / "story"], cwd=work, check=True, timeout=20)


@unittest.skipUnless(shutil.which("xcrun"), "Apple Clang and ASan required")
class LabStory(unittest.TestCase):
    def test_walk(self):
        with tempfile.TemporaryDirectory(prefix="lab-walk-") as tmp:
            simulate(Path(tmp), walk=True)

    def test_entrance(self):
        with tempfile.TemporaryDirectory(prefix="lab-story-") as tmp:
            simulate(Path(tmp))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--chunks", type=Path)
    args = cli.parse_args()
    if args.chunks:
        with tempfile.TemporaryDirectory(prefix="lab-story-ce-") as tmp:
            simulate(Path(tmp), args.chunks)
    else:
        unittest.main()
