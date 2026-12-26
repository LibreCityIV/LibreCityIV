"""Offline CE x87 audit and differential check of seven small, trusted local functions."""
import argparse
from collections import Counter
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import ce
import lift

HERE = Path(__file__).resolve().parent
# No branches or host calls. The test maps just the individual code fragments.
LEAVES = (0xE596A0, 0x16FF250, 0xE1D6B0, 0xE1F270, 0x128AF20, 0x12514E0, 0x15DCD70)
STACK, END, OBJ = 0x18000, 0x11000, 0x20000
REGIONS = [(STACK-16, 32), (0x19D909C, 12)]
REGS = ("eax", "ebx", "ecx", "edx", "esi", "edi", "ebp", "esp")
RECORD = struct.Struct("<10I16s32s12s")
INSTRUCTION = re.compile(r"/\* ([0-9A-F]{8}): (\w+) (.+?) \*/")


def collect(directory, baseline=False):
    if (directory / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("use the trusted Fold8 CE lift")
    counts, ids, functions = Counter(), set(), {}
    for i in range(256):
        text = (directory / f"chunks/gta4_chunk_{i:03}.c").read_text()
        if ": fistp " in text:
            for m in re.finditer(r"void L_([0-9A-F]{8})(?:_orig)?\(CPU \* __restrict c\)\n\{(.*?)\n\}", text, re.S):
                if ": fistp " not in m[2]:
                    continue
                address = int(m[1], 16)
                ids.add(address)
                if address in LEAVES:
                    functions[address] = m[0]
        if not any(k in text for k in (": fldcw ", ": fnstcw ", ": fistp ", ": frndint ")):
            continue
        lines = text.splitlines()
        for j, line in enumerate(lines):
            if ": fldcw " in line:
                counts["fldcw"] += "cpu_set_fcw(c, rd16(" in line
            if ": fnstcw " in line:
                counts["fnstcw"] += "cpu_get_fcw(c)" in line
            if ": frndint " in line:
                counts["frndint"] += "fpu_rndint(c," in line
            if ": fistp " not in line:
                continue
            counts["fistp"] += 1
            counts["wri64"] += "wri64_c(c," in line
            counts["wri32"] += "wri32_c(c," in line
            prev = [INSTRUCTION.search(s) for s in lines[j-3:j]]
            if all(prev):
                a, b, d = prev
                if ((a[2], a[3]) == ("or", "eax, 0xc00") and b[2] == "mov" and d[2] == "fldcw"
                        and d[3].startswith("word ptr [esp")
                        and b[3] == "d" + d[3] + ", eax"):
                    counts["adjacent_rc11"] += 1
    print("C audit", dict(counts), "functions with FISTP", len(ids))
    if not baseline and (len(ids) != 264 or any(counts[k] != n for k, n in
            dict(fldcw=857, fnstcw=436, frndint=2, fistp=424, wri64=419, wri32=5).items())):
        raise ValueError("unexpected x87 emission")
    if set(functions) != set(LEAVES):
        raise ValueError("missing functions")
    return functions


def variants(functions, pe, module, baseline):
    if hashlib.sha256((module / "lift32_cpu.py").read_bytes()).hexdigest() != lift.PCRECOMP_SHA256:
        raise ValueError("expected pinned lift32_cpu.py")
    os.environ["DW8_PCRECOMP_DIR"] = str(module.resolve())
    from tools.lift import gta4_lift
    lifter = gta4_lift.GTA4Lifter(None, lift.BASE, 0x01AEB000)
    bodies, snippets = [], {}
    for address in LEAVES:
        func = functions[address]
        insns = {}
        for ins in lifter.md.disasm(pe.get_data(address-lift.BASE, 192), address):
            if ins.mnemonic not in {"sub", "mov", "movss", "movzx", "fld", "fnstcw", "or", "fldcw",
                                    "fistp", "and", "add", "mulss", "lea", "ret"}:
                raise ValueError("unexpected instruction in leaf")
            insns[ins.address] = ins
            if ins.mnemonic == "ret":
                break
        if ins.mnemonic != "ret" or sum(it.mnemonic == "fistp" for it in insns.values()) != 1:
            raise ValueError("unexpected function shape")
        snippets[address] = b"".join(it.bytes for it in insns.values())
        edits = Counter()
        for line in func.splitlines():
            m = INSTRUCTION.search(line)
            if m and m[2] in ("fldcw", "fnstcw", "fistp"):
                it = insns[int(m[1], 16)]
                if it.mnemonic != m[2] or it.op_str != m[3]:
                    raise ValueError("PE and generated instruction differ")
                edits[it.mnemonic] += 1
        if edits != {"fnstcw": 1, "fldcw": 2, "fistp": 1}:
            raise ValueError(f"review conversion at {address:x}")
        bodies.append(func)
        if baseline:
            bodies.append(baseline[address].replace("void L_", "void previous_"))
    bodies.append("static void (*const pairs[][2])(CPU *) = {")
    for a in LEAVES:
        extra = f", previous_{a:08X}" if baseline else ""
        bodies.append(f"    {{L_{a:08X}{extra}}},")
    bodies.append("};")
    return "\n".join(bodies), snippets


def cases():
    for i, address in enumerate(LEAVES):
        for cw in (0x027f, 0x067f, 0x0a7f, 0x0e7f):
            for quarter in range(-64, 65):
                value = quarter / 4
                bits = struct.unpack("<I", struct.pack("<f", value))[0]
                yield i, address, cw, bits, value


def reference(snippets):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, x86_const as x
    emu = Uc(UC_ARCH_X86, UC_MODE_32)
    emu.mem_map(0, 0x2000000)
    for address, raw in snippets.items():
        emu.mem_write(address, raw)
    regs = [getattr(x, "UC_X86_REG_" + k.upper()) for k in REGS]
    for i, address, cw, bits, value in cases():
        for r in regs:
            emu.reg_write(r, 0)
        emu.reg_write(x.UC_X86_REG_ESP, STACK)
        emu.reg_write(x.UC_X86_REG_ECX, OBJ)
        emu.reg_write(x.UC_X86_REG_FPCW, cw)
        emu.reg_write(x.UC_X86_REG_FPSW, 0)
        emu.reg_write(x.UC_X86_REG_FPTAG, 0xffff)
        emu.reg_write(x.UC_X86_REG_MXCSR, 0x1f80)
        emu.reg_write(x.UC_X86_REG_XMM0, 0)
        for pos, size in REGIONS:
            emu.mem_write(pos, bytes(size))
        for pos, word in inputs(bits):
            emu.mem_write(pos, struct.pack("<I", word))
        emu.emu_start(address, END, count=64)
        if emu.reg_read(x.UC_X86_REG_EIP) != END or emu.reg_read(x.UC_X86_REG_FPCW) != cw:
            raise ValueError("unexpected reference exit")
        out = tuple(emu.reg_read(reg) for reg in regs)
        if i < 6 and out[0] != (int(value) & (15 if i == 0 else 0xffffffff)):
            raise ValueError("reference differs from truncation")
        yield out + (cw, (emu.reg_read(x.UC_X86_REG_FPSW) >> 11) & 7,
                     emu.reg_read(x.UC_X86_REG_XMM0).to_bytes(16, "little"),
                     *(bytes(emu.mem_read(pos, size)) for pos, size in REGIONS))


def inputs(bits):
    yield STACK, END
    yield 0x1978C58, 0x3f800000  # use 1.0 instead of the game's multiplier
    for pos in (OBJ+0x10c8, OBJ+4, OBJ+0xc0, 0x1b0359c, 0x1b035bc, 0x1b035dc, STACK+8):
        yield pos, bits


def compare(binary, snippets, baseline):
    payload = bytearray()
    for i, _, cw, bits, _ in cases():
        payload.extend(struct.pack("<II", i, cw))
        for addr, word in inputs(bits):
            payload.extend(struct.pack("<II", addr, word))
    raw = subprocess.check_output([binary], input=payload, timeout=30)
    observed = RECORD.iter_unpack(raw)
    results = [Counter(), Counter()] if baseline else [Counter()]
    total = 0
    for case, ref in zip(cases(), reference(snippets), strict=True):
        i, address, cw, bits, value = case
        total += 1
        for summary in results:
            other = next(observed)
            summary["any"] += ref != other
            summary["eax"] += ref[0] != other[0]
            summary["cw"] += ref[8] != other[8]
            summary["stack"] += ref[11] != other[11]
            summary["globals"] += ref[12] != other[12]
            summary["outside_stack"] += ref[:11] != other[:11] or ref[12] != other[12]
            summary["default_any"] += cw == 0x027f and ref != other
            summary["default_eax"] += cw == 0x027f and ref[0] != other[0]
            summary["default_globals"] += cw == 0x027f and ref[12] != other[12]
            if i == 0 and value == 1.75 and cw == 0x027f:
                print("case 1.75 EAX reference / host", ref[0], other[0])
    if next(observed, None) is not None:
        raise ValueError("excess results")
    print("cases", total, "production", dict(results[0]), "previous", dict(results[1]) if baseline else "-")
    if results[0]["any"] or (baseline and results[1]["default_eax"] != 336):
        raise ValueError("unexpected differential result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pe", "lift", "pcrecomp"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Optional trusted pre-fix CE lift")
    opt = parser.parse_args()
    baseline = collect(opt.baseline, True) if opt.baseline else None
    functions = collect(opt.lift)
    pe, _ = lift.relocate(opt.pe.read_bytes())
    source, snippets = variants(functions, pe, opt.pcrecomp / "tools/lift", baseline)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root / "leaves.inc").write_text(source)
        binary = root / "probe"
        subprocess.run(["clang", "-O1", "-std=c11", "-DGTA4_FOLD8_CE=1",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-I", ce.ROOT / "runtime/core", "-I", work,
                        HERE / "peer_x87.c", "-o", binary], check=True)
        compare(binary, snippets, baseline)


if __name__ == "__main__":
    main()
