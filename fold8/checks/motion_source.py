"""Check IV CE movement names against the player registration. No IMG access."""
import argparse
import hashlib
import json
from pathlib import Path

import ce
from visual_assets import checked_path
from visual_targets import CE_BASE, address

# Cross-check the names in Native Extended c05381a, Player.vb:1504-1569.
STOPS = ("WStop_L", "WStop_R", "RStop_L", "RStop_R", "SStop_L", "SStop_R")
GROUP = "move_player"
SETUP = 0x86FA80
PEDS = "75d1629c2655212304e46e1d3d13ff59338dfc817b1e551768343e8e162a2eb1"


def models(lines):
    rows = [[s.strip().lower() for s in line.split(",")] for line in lines]
    users = [r[0] for r in rows if len(r) >= 10 and r[3] == r[9] == GROUP]
    if users.count("player") != 1:
        raise ValueError("review player animation group and file")
    return sum(name.startswith("cs_") for name in users)


def registration(calls, string, word, image, base):
    # This CE block passes two names, a count and a name vector. Count all
    # direct registrations sharing that vector, not just the first reference.
    rows = [(site, target, args) for site, target, args in calls if len(args) == 10
            and all(a is not None for a in args[-5:])]
    key = [r for r in rows if r[0] == 0x870244]
    if len(key) != 1:
        raise ValueError("missing player registration")
    (site, target, args), = key
    table, count, group, file, tag = args[-5:]
    if (target != 0x86E1E0 or count != 65 or tag != 49
            or string(group-image) != GROUP or string(file-image) != GROUP):
        raise ValueError("unexpected player registration")
    shared = [a[-1] for _, dst, a in rows if dst == target and a[-5:-3] == [table, count]]
    if len(shared) != len(set(shared)) or len(shared) != 16:
        raise ValueError("unexpected shared movement table")
    table -= image
    names = [string(word(table + 4*i)-image) for i in range(count)]
    if not all(names.count(name) == 1 for name in STOPS):
        raise ValueError("missing or ambiguous stop")
    return dict(group=GROUP, tag=tag, site=address(site, base), target=address(target, base),
                table=address(table, base), entries=count, sharing_calls=len(shared),
                slots={name: names.index(name) for name in STOPS})


def check(root, base):
    exe = checked_path(root, Path("GTAIV.exe"))
    peds = checked_path(root, Path("common/data/peds.ide")).read_bytes()
    with exe.open("rb") as stream:
        data = stream.read(ce.CE_SIZE + 1)
    if hashlib.sha256(data).hexdigest() != ce.CE_SHA256 or hashlib.sha256(peds).hexdigest() != PEDS:
        raise ValueError("expected original CE executable and peds.ide")
    import capstone as cs
    import pefile

    cfg = json.loads((ce.ANALYSIS / "GTAIV_cfg.json").read_bytes())
    ref = int(cfg["image_base"], 16)
    (a, b), = cfg["functions"][f"0x{ref + SETUP:08X}"]["blocks"]
    start, end = int(a, 16)-ref, int(b, 16)-ref
    pe = pefile.PE(data=data, fast_load=True)
    image = pe.OPTIONAL_HEADER.ImageBase
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_32)
    md.detail = True
    args, calls, cursor = [], [], SETUP
    for ins in md.disasm(pe.get_data(start, end-start), image+start):
        if ins.address-image != cursor or ins.mnemonic.startswith("j"):
            raise ValueError("review movement setup block")
        if ins.mnemonic in ("push", "call"):
            operand = ins.operands[0]
            value = operand.imm if operand.type == cs.x86.X86_OP_IMM else None
            if ins.mnemonic == "push":
                args.append(value)
            else:
                if value is not None:
                    calls.append((cursor, value-image, args))
                args = []
        cursor += ins.size
    if cursor != end:
        raise ValueError("incomplete movement setup")
    result = registration(calls, lambda r: pe.get_string_at_rva(r, 64).decode("ascii"),
                          pe.get_dword_at_rva, image, base)
    result["cs_models"] = models(peds.decode("cp1252").splitlines())
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ce", required=True, type=Path)
    p.add_argument("--base", type=lambda x: int(x, 0), default=CE_BASE)
    args = p.parse_args()
    try:
        print(json.dumps(check(args.ce, args.base), indent=2))
    except (OSError, ImportError, KeyError, ValueError) as error:
        p.error(str(error))
