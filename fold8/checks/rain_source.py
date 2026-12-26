"""Verify CE rain XML arguments and weather references, or check archived VFS requests."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import ce
import visual_targets as visual

NAMES = ("gtaRainEmitter", "gtaRainRender", "gtaStormEmitter", "gtaStormRender")
OPEN = re.compile(r"\[VFS\] CreateFile\('([^']+)', acc=0x80000000, disp=3\) -> '([^']+)'$")
# gta4-rtx 08e228f, src/gta4/game/game.cpp lines 445-468. Code RVA, not data RVA.
WEATHER = {"weather_type_new": (0x5AFB74, "mov"), "wetness_change": (0x586CBC, "movss"),
           "wetness": (0x6EFBF1, "movss"), "specular_offset": (0x6EFC16, "movss")}


def requests(lines):
    """CreateFile is traced before open. Never interpret these as successful reads."""
    rows = []
    for n, line in enumerate(lines, 1):
        if "[VFS] CreateFile" not in line or not any(k.lower() in line.lower() for k in NAMES):
            continue
        match = OPEN.search(line.rstrip())
        if not match or len(rows) == len(NAMES):
            raise ValueError(f"Unexpected VFS request at line {n}")
        guest, host = match.groups()
        want = f"pc/data/effects/{NAMES[len(rows)]}.xml"
        layers = [k for k in ("game", "gta4_writable")
                  if host.lower().endswith(f"/files/{k}/{want.lower()}")]
        if guest.replace("\\", "/").lower() != want.lower() or len(layers) != 1:
            raise ValueError(f"Unexpected VFS path or order at line {n}")
        rows.append(dict(line=n, layer=layers[0]))
    if len(rows) != len(NAMES):
        raise ValueError("Incomplete rain and storm request sequence")
    return rows


def sequence(events, calls):
    """Check the straight-line section following the known platform-directory call."""
    expected = [calls[1], calls[2], calls[1], calls[2], calls[0]]
    indices = [i for i, (op, _) in enumerate(events) if op == "call"]
    if len(indices) != 5 or any(op.startswith("j") for op, _ in events):
        raise ValueError("Unexpected control flow in rain setup")
    for n, (i, target) in enumerate(zip(indices, expected)):
        args = [("push", "xml"), ("push", NAMES[n])] if n < 4 else [("push", "")]
        if events[i - len(args):i] != args or events[i][1] != target:
            raise ValueError("Unexpected XML arguments or directory reset")


def check(path):
    cfg = json.loads((ce.ANALYSIS / "GTAIV_cfg.json").read_bytes())
    rain = visual.check_rain(path, cfg, visual.CE_BASE)
    with path.open("rb") as stream:
        data = stream.read(ce.CE_SIZE + 1)
    if hashlib.sha256(data).hexdigest() != ce.CE_SHA256:
        raise ValueError("CE changed during inspection")
    import capstone as cs
    import pefile

    pe = pefile.PE(data=data, fast_load=True)
    image = pe.OPTIONAL_HEADER.ImageBase
    reference = int(cfg["image_base"], 16)
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_32)
    md.detail = True

    def function(rva):
        (a, b), = cfg["functions"][f"0x{reference + rva:08X}"]["blocks"]
        start, end = int(a, 16) - reference, int(b, 16) - reference
        return md.disasm(pe.get_data(start, end - start), image + start)

    calls = [int(c["target"]["rva"], 16) for c in rain["calls"]]
    platform_site = int(rain["calls"][0]["site"]["rva"], 16)
    events = []
    for ins in function(visual.RAIN_RVA):
        if ins.address <= image + platform_site:
            continue
        arg = None
        if ins.mnemonic in ("push", "call") and ins.operands[0].type == cs.x86.X86_OP_IMM:
            rva = ins.operands[0].imm - image
            if ins.mnemonic == "call":
                arg = rva
            elif 0 < rva < pe.OPTIONAL_HEADER.SizeOfImage:
                arg = pe.get_string_at_rva(rva, 32).decode("ascii", "replace")
        events.append((ins.mnemonic, arg))
        if arg == calls[0]:
            break
    sequence(events, calls)
    for wrapper in calls[1:]:
        direct = [i.operands[0].imm - image for i in function(wrapper)
                  if i.mnemonic == "call" and i.operands[0].type == cs.x86.X86_OP_IMM]
        if len(direct) != 2 or direct[-1] != 0x88F0:
            raise ValueError("Unexpected XML wrapper")

    weather = {}
    for name, (site, op) in WEATHER.items():
        ins = next(md.disasm(pe.get_data(site, 15), image + site), None)
        if not ins or ins.mnemonic != op or ins.operands[1].type != cs.x86.X86_OP_MEM:
            raise ValueError(f"Unexpected {name} load")
        mem = ins.operands[1].mem
        rva = mem.disp - image
        section = pe.get_section_by_rva(rva)
        if mem.base or mem.index or not section or section.Name.rstrip(b"\0") != b".data":
            raise ValueError(f"Unexpected {name} storage")
        weather[name] = f"0x{rva:08X}"
    return dict(extension="xml", directory_reset=True, shared_call_rva="0x000088F0",
                weather_data_rva=weather)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, help="Local CE copy in the lift environment")
    parser.add_argument("--log", type=Path, action="append", default=[], help="One session per log")
    args = parser.parse_args()
    if not args.exe and not args.log:
        parser.error("Supply --exe or --log")
    try:
        result = dict(order=NAMES, requests=[])
        for log in args.log:
            with log.open(encoding="utf-8", errors="replace") as stream:
                result["requests"].append(requests(stream))
        if args.exe:
            result["static"] = check(args.exe)
        print(json.dumps(result, indent=2))
    except (OSError, KeyError, ImportError):
        parser.error("Check inputs and lift dependencies")
    except ValueError as exc:
        parser.error(str(exc))
