"""Verify IV CE sprite update, declaration and UV order at selected x86 sites.

Static evidence only. No binary output, emulation, device or runtime edits.
Use --names for the local list of core draw_soft rules with bit 12 set.
"""
import argparse
import json
from pathlib import Path
import struct
import zlib

import ce
from depth import need
import phase_rules
from visual_assets import checked_path, digest

SLOTS = {25: 0x24C550, 12: 0x24D3D0, 14: 0x250200, 29: 0x24C3B0, 30: 0x24C4E0}
TECHNIQUE_FUNCTIONS = (0x24A4A0, 0x22910, 0x24A430, 0x2EB70)
TARGETS = ("fog", "ped_breath", phase_rules.TARGET)


def initial(flags, frames):
    """Possible ordered index pairs at spawn, not probabilities or live observations."""
    first, high, last, cols, rows = frames
    need(0 <= first <= high < cols*rows <= 256, "invalid sprite start range")
    pairs = []
    for current in range(first, high+1):
        if flags & (1 << 13):
            # Only model the bounded random branch in the pinned IV core.
            need(first <= high == last, "review random frame bounds")
            following = [v for v in range(first, last+1) if v != current]
            need(following, "review single random frame")
        else:
            end = high if flags & (1 << 22) else first
            following = [current+1 if current < high else end]
        pairs.extend((current, v) for v in following)
    return pairs


def classify(flags, frames):
    pairs = initial(flags, frames)
    return dict(flags=f"{flags:08X}", ordinary=not flags & 0x80000800,
                bit12=bool(flags & 0x1000), bit21=bool(flags & 0x200000),
                frames=frames, start_pairs=len(pairs),
                equal_start=[a for a, b in pairs if a == b])


def inventory(body, names):
    rules = {}
    for row in phase_rules.rules(body, locations=True):
        name = row["name"]
        need(name not in rules, "ambiguous core rule")
        flags, = struct.unpack_from("<I", body, row["offset"]+0x11c)
        rules[name] = classify(flags, row["frames"])
    need(len(rules) == 240, "unexpected core rule count")
    enabled = sorted(k for k, v in rules.items() if v["bit12"])
    result = dict(total=len(rules), bit12=len(enabled),
                  ordinary=sum(v["ordinary"] for v in rules.values()),
                  ordinary_bit12=sum(rules[k]["ordinary"] for k in enabled),
                  bit12_and_bit21=sum(rules[k]["bit21"] for k in enabled),
                  selected={k: rules[k] for k in TARGETS})
    if names:
        result["bit12_names"] = enabled
    return result


def declaration(data, types, usages):
    """Map the eight CE elements to D3DDECLTYPE, usage, index and byte offset."""
    elements, offset = [], 0
    for stream, usage, index, size, kind, _, _ in struct.iter_unpack("<7I", data):
        need(stream == 0 and kind < len(types) and usage < len(usages), "invalid declaration")
        elements.append((types[kind], usages[usage], index, offset))
        offset += size
    expected = [(2, 0, 0, 0), (2, 3, 0, 12), (4, 10, 0, 24)]
    expected += [(3, 5, i, 28+16*i) for i in range(5)]
    need(elements == expected and offset == 108, "unexpected sprite declaration")
    return dict(stride=offset, texcoord0=elements[3][3], texcoord2_z=elements[5][3]+8)


def uv_rounding(data):
    cells = list(struct.iter_unpack("<4f", data))
    need(cells and all(0 <= a < c <= 1 and 0 <= d < b <= 1 for a,b,c,d in cells),
         "invalid UV table")
    errors = [max(abs((e-a)-(g-c)), abs((f-b)-(h-d)))
              for (a,b,c,d), (e,f,g,h) in zip(cells, cells[1:])]
    return dict(transitions=len(errors), inexact=sum(x != 0 for x in errors),
                max_error=max(errors, default=0))


def uv_grid(data, side):
    """Check row-major order and exercise the capture checker with CE coordinates."""
    import phase_sequence as seq

    cells = list(struct.iter_unpack("<4f", data))
    need(len(cells) == side*side and side in (2, 7), "unexpected sprite grid")
    triangles = []
    for i, (x, y, z, w) in enumerate(cells):
        j, k = divmod(i, side)
        margins = (x*side-k, j+1-y*side, k+1-z*side, w*side-j)
        need(all(abs(v-1/128) <= 1e-6 for v in margins), "unexpected cell order or inset")
        triangles.append(((x, y), (x, w), (z, w)))
    pairs = []
    for a, b in zip(triangles, triangles[1:]):
        samples = [dict(uv=xy+zw, weight=.5) for xy, zw in zip(a, b)]
        pair = seq.triangle(samples)[:2]
        need(not pairs or pairs[-1][1] == pair[0], "shared cell mismatch")
        pairs.append(pair)
    return dict(inset_fraction=1/128, accepted=len(pairs), **uv_rounding(data))


def technique_sites():
    """Selected CE operands. Memory tuples give base, displacement and width."""
    shader, name, index = 0x678, 8, 0x10
    # Slot 29 can skip resolution. The optional indirect call can change the name.
    yield 0x24C49F, ("lea", "ecx", ("esi", shader, 4))
    yield 0x24C4A5, ("call", 0x24A4A0)
    yield 0x24A4A4, ("mov", "esi", "ecx")
    yield 0x24A525, ("jne", 0x24A5F1)
    yield 0x24A537, ("mov", "eax", ("esi", name, 4))
    yield 0x24A53C, ("je", 0x24A545)
    yield 0x24A540, ("call", "ecx")
    yield 0x24A571, ("test", "ecx", "ecx")
    yield 0x24A573, ("jne", 0x24A5F1)
    yield 0x24A5A8, ("mov", ("esi", name, 4), "edi")
    yield 0x24A5B8, ("je", 0x24A5C3)
    yield 0x24A5BC, ("call", "eax")
    yield 0x24A5C1, ("mov", "edi", "eax")
    for store in (0x24A56E, 0x24A5EE):
        yield store, ("mov", ("esi", index, 4), "ecx")

    # Slot 30 resolves the same fields through a helper and retries on zero.
    for site in (0x24C4FE, 0x24C52E):
        yield site, ("push", ("esi", shader+name, 4))
        yield site+9, ("call", 0x22910)
        yield site+14, ("mov", ("esi", shader+index, 4), "eax")
    yield 0x24C512, ("test", "eax", "eax")
    yield 0x24C514, ("jne", 0x24C542)
    yield 0x24C51B, ("lea", "ecx", ("esi", shader+name, 4))
    yield 0x24C521, ("call", 0x16410)
    yield 0x2291B, ("je", 0x22929)
    yield 0x22922, ("call", "eax")
    yield 0x22929, ("mov", "eax", ("esp", 12, 4))
    yield 0x2293C, ("mov", "esi", "eax")

    # Both inline lookups and the helper compare atStringHash(name, 0)
    # with the first dword of a 16-byte record. Count from one, miss = zero.
    for call, clear, loop, arg, effect, table, count, cursor, key, slot in (
            (0x24A54B, 0x24A557, 0x24A560, "eax", "edi", "ebx", "edi", "edx", "eax", "ecx"),
            (0x24A5C9, 0x24A5D5, 0x24A5E0, "edi", "ebx", "ebx", "edi", "edx", "eax", "ecx"),
            (0x22933, 0x22941, 0x22950, "eax", "esi", "edi", "edx", "ecx", "esi", "eax")):
        yield call-6, ("mov", table, (effect, 0x18, 4))
        yield call-3, ("push", 0)
        yield call-1, ("push", arg)
        yield call, ("call", 0xBA60)
        yield call+5, ("movzx", count, (table, 4, 2))
        yield clear, ("xor", slot, slot)
        yield clear+4, ("jle", loop+12)
        yield clear+6, ("mov", cursor, (table, 0, 4))
        yield loop, ("inc", slot)
        yield loop+1, ("cmp", (cursor, 0, 4), key)
        yield loop+3, ("je", loop+14)
        yield loop+5, ("add", cursor, 16)
        yield loop+8, ("cmp", slot, count)
        yield loop+10, ("jl", loop)
        yield loop+12, ("xor", slot, slot)

    # Slot 14 passes a nonzero index to the draw path. Record +12 holds a u16.
    yield 0x250356, ("lea", "ecx", ("edi", shader, 4))
    yield 0x25035C, ("call", 0x24A430)
    yield 0x24A440, ("push", ("ecx", index, 4))
    yield 0x24A445, ("push", 1)
    yield 0x24A447, ("push", 0)
    yield 0x24A449, ("call", 0x2EB70)
    yield 0x2EB8F, ("mov", "ecx", ("esp", 12, 4))
    yield 0x2EB93, ("test", "ecx", "ecx")
    yield 0x2EB95, ("jne", 0x2EBA9)
    yield 0x2EBB2, ("mov", "eax", ("edx", 0x18, 4))
    yield 0x2EBB5, ("shl", "ecx", 4)
    yield 0x2EBB8, ("mov", "eax", ("eax", 0, 4))
    yield 0x2EBBA, ("add", "eax", -16)
    yield 0x2EBBD, ("add", "eax", "ecx")
    yield 0x2EBC4, ("movzx", "eax", ("eax", 12, 2))


def technique(read):
    for at, expected in technique_sites():
        need(read(at) == expected, f"review technique at {at:#x}")
    return dict(name_offset=0x680, index_offset=0x688, index_base=1, record_bytes=16,
                hash="0000BA60", inline="0024A4A0", skip="0024A525", helper="00022910",
                indirect_calls=["0024A540", "0024A5BC", "00022922"],
                stores_29=["0024A56E", "0024A5EE"], stores_30=["0024C50C", "0024C53C"],
                draw="0024A440", select="0002EB70", pass_count="0002EBC4")


def inspect(data):
    need(digest(data) == ce.CE_SHA256, "expected original CE executable")
    import capstone as cs
    import pefile

    pe = pefile.PE(data=data, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    cfg = json.loads((ce.ANALYSIS / "GTAIV_cfg.json").read_bytes())
    ref = int(cfg["image_base"], 16)
    tables = json.loads((ce.ANALYSIS / "rtti_seeds.json").read_bytes())["vtables"]
    table, = [v for v in tables if v["class_name"] == ".?AVptxSprite@rage@@"]
    rva = int(table["vtable_va"], 16)-ref
    ce.match_slots((rva, pe.get_data(rva, 4*len(table["methods"]))), rva, table["methods"], base-ref)
    need(all(int(table["methods"][i], 16)-ref == f for i, f in SLOTS.items()), "review sprite slots")
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_32)
    md.detail = True
    code = {}
    for fn in (*SLOTS.values(), *TECHNIQUE_FUNCTIONS, 0x24AF90, 0x250430, 0x236440, 0x201BF0, 0x234E0):
        for a,b in cfg["functions"][f"0x{ref+fn:08X}"]["blocks"]:
            start, end = int(a,16)-ref, int(b,16)-ref
            cursor = start
            for ins in md.disasm(pe.get_data(start, end-start), start):
                need(ins.address == cursor, "instruction gap")
                code[cursor] = ins
                cursor += ins.size
            need(cursor == end, "incomplete sprite block")

    def operation(at):
        ins = code[at]
        result = [ins.mnemonic]
        for arg in ins.operands:
            if arg.type == cs.x86.X86_OP_REG:
                result.append(ins.reg_name(arg.reg))
            elif arg.type == cs.x86.X86_OP_IMM:
                result.append(arg.imm)
            else:
                need(arg.type == cs.x86.X86_OP_MEM and not arg.mem.index and not arg.mem.segment,
                     f"unexpected address at {at:#x}")
                result.append((ins.reg_name(arg.mem.base), arg.mem.disp, arg.size))
        return tuple(result)

    def literal(at, op, value):
        ins = code[at]
        arg = ins.operands[-1]
        need(ins.mnemonic == op and arg.type == cs.x86.X86_OP_IMM and arg.imm == value,
             f"review {op} at {at:#x}")

    def field(at, offset, reg, write=False):
        ins = code[at]
        m, r = ins.operands if write else reversed(ins.operands)
        need(m.type == cs.x86.X86_OP_MEM and m.mem.disp == offset
             and r.type == cs.x86.X86_OP_REG and ins.reg_name(r.reg) == reg,
             f"review data transfer at {at:#x}")

    # Check the selected spawn, random-next, clamp, phase advance and carry sites.
    literal(0x24C5DD, "mov", 0)
    need(code[0x24C5DD].operands[0].mem.disp == 0x54, "unexpected phase field")
    field(0x24C628, 0x5d, "al", True)
    field(0x24C62E, 0x5c, "dl", True)
    field(0x24C635, 0x174, "eax")
    literal(0x24C643, "shr", 22)
    literal(0x24C661, "shr", 13)
    field(0x24C66F, 0x178, "eax")
    field(0x24C675, 0x170, "edx")
    need(all(code[s].mnemonic == "idiv" for s in (0x24C61A, 0x24C6CC, 0x24C6DB)),
         "review random frame selection")
    field(0x24C71E, 0x5d, "dl", True)
    field(0x24EFFC, 0x11c, "eax")
    literal(0x24F006, "shr", 12)
    literal(0x24F00B, "je", 0x24F1F8)
    field(0x24F011, 0x5d, "cl")
    literal(0x24F018, "shr", 21)
    # Compare and subtract the same threshold. Its literal pool is outside
    # this code-only check, so do not claim a measured numeric threshold.
    threshold = code[0x24F0CE].operands[0].reg
    need(all(code[s].operands[1].reg == threshold for s in (0x24F0DF, 0x24F1E9)),
         "mismatched phase threshold")
    for site, op in ((0x24F0D6, "mulss"), (0x24F0DA, "addss"), (0x24F0DF, "comiss"),
                     (0x24F1E9, "subss")):
        need(code[site].mnemonic == op, "review phase update")
    field(0x24F0DA, 0x54, "xmm2")
    field(0x24F0E2, 0x54, "xmm2", True)
    literal(0x24F0E7, "jb", 0x24F1F8)
    field(0x24F1ED, 0x5c, "al", True)
    field(0x24F1F0, 0x5d, "cl", True)
    field(0x24F1F3, 0x54, "xmm0", True)
    for site in (0x24D283, 0x24F388):
        literal(site, "call", 0x24AF90)
    for site, offset, register in ((0x24AFFB, 0x54, "eax"), (0x24B008, 0x5c, "al"), (0x24B00F, 0x5d, "al")):
        field(site, offset, register, True)

    # Ordinary path, order of cell indices, phase and vertex stores.
    literal(0x250374, "shr", 11)
    literal(0x250383, "shr", 31)
    literal(0x25039C, "call", 0x250430)
    literal(0x250578, "push", 108)
    literal(0x250584, "imul", 6*108)
    field(0x2510AA, 0x5d, "edx")
    field(0x2510AE, 0x5c, "ecx")
    field(0x2510BB, 0x54, "xmm2")
    literal(0x2510FE, "call", 0x236440)
    field(0x236461, base+0xD07878, "edi")
    field(0x23649B, base+0xD07878, "esi")
    field(0x2364B7, 0x24, "xmm2", True)
    field(0x2365AA, 0x24, "xmm0")
    for i, at in enumerate((0x236564, 0x236569, 0x23656E, 0x236573)):
        field(at, 28+i*4, f"xmm{i+1}", True)
    stores = [s for s, i in code.items() if 0x236440 <= s < 0x236C0F and i.mnemonic == "movss"
              and i.operands[0].type == cs.x86.X86_OP_MEM and i.operands[0].mem.disp == 0x44]
    need(len(stores) == 6, "unexpected number of phase stores")
    for s in stores:
        field(s, 0x44, "xmm0", True)

    literal(0x201C0A, "mov", 8)
    literal(0x201C0F, "mov", base+0xD0ED20)
    literal(0x201C14, "call", 0x234E0)
    field(0x235A5, base+0xC614EC, "eax")
    field(0x235B9, base+0xC61514, "eax")
    layout = declaration(pe.get_data(0xD0ED20, 8*28), pe.get_data(0xC614EC, 10),
                         pe.get_data(0xC61514, 9))
    field(0x250210, 0x17c, "edx")
    field(0x25021C, base+0xD07890, "eax")
    field(0x250223, base+0xD07878, "eax", True)
    uv = {}
    for side in (2, 7):
        page = pe.get_dword_at_rva(0xD07890+4*side)-base
        uv[side] = dict(rva=f"{page:08X}", **uv_grid(pe.get_data(page, 16*side*side), side))
    return dict(slots={i:f"{k:08X}" for i,k in SLOTS.items()}, init="0024C5DD", update="0024EFFC",
                ordinary_call="0025039C", pack_call="002510FE", pack="00236440",
                declaration="00D0ED20", layout=layout, phase_stores=len(stores), uv=uv,
                technique=technique(operation))


def check(root, names=False):
    with checked_path(root, Path("GTAIV.exe")).open("rb") as stream:
        code = inspect(stream.read(ce.CE_SIZE+1))
    return dict(exe_sha256=ce.CE_SHA256, wpfl_sha256=phase_rules.SOURCE,
                code=code, core=inventory(phase_rules.load(root)[1], names))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", required=True, type=Path)
    parser.add_argument("--names", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.ce, args.names), indent=2, allow_nan=False))
    except (OSError, ImportError, KeyError, ValueError, struct.error, zlib.error) as error:
        parser.error(str(error))
