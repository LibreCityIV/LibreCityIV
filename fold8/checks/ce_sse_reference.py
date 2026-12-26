"""Replay CE x86 with Intel SDM Vol. 1, Table 4-7 and §4.8.3.7 NaN bits.

Only masked legacy SSE arithmetic results are corrected. Unicorn still
executes all instructions and provides flags and ordinary arithmetic.
"""
import argparse
from functools import lru_cache
from pathlib import Path
import re

import ce_cases


def special(op, width, left, right):
    """Return exact result bits for a NaN input or an invalid operation."""
    sign = 1 << (width - 1)
    quiet = 1 << (22 if width == 32 else 51)
    infinity = sign - 2 * quiet
    a, b = left & (sign - 1), right & (sign - 1)
    if a > infinity:
        return left | quiet
    if b > infinity:
        return right | quiet
    if op in ("add", "sub"):
        invalid = a == b == infinity and ((left == right) == (op == "sub"))
    elif op == "mul":
        invalid = (a == 0 and b == infinity) or (b == 0 and a == infinity)
    elif op == "div":
        invalid = a == b and a in (0, infinity)
    else:
        raise ValueError(op)
    return sign | infinity | quiet if invalid else None


@lru_cache(maxsize=4096)
def decode(code):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    from capstone.x86 import X86_OP_MEM, X86_OP_REG
    from unicorn import x86_const as x
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)
    decoder.detail = True
    ins = next(decoder.disasm(code, 0, count=1))
    match = re.fullmatch(r"(add|sub|mul|div)([sp])([sd])", ins.mnemonic)
    if not match:
        return None

    def reg(index):
        return getattr(x, "UC_X86_REG_" + ins.reg_name(index).upper()) if index else 0

    dest, src = ins.operands
    if src.type == X86_OP_REG:
        source = reg(src.reg)
    elif src.type == X86_OP_MEM and not src.mem.segment and ins.addr_size == 4:
        m = src.mem
        source = reg(m.base), reg(m.index), m.scale, m.disp
    else:
        raise ValueError("expected flat 32-bit SSE source")
    width = 32 if match[3] == "s" else 64
    return match[1], reg(dest.reg), source, width, 1 if match[2] == "s" else 128 // width


def reference(case, image, *, corrections=None):
    """Correct a prior result before the next instruction can consume it."""
    from unicorn import x86_const as x
    pending = None

    def instruction(cpu, pc, size, _):
        nonlocal pending
        if pending:
            origin, dest, mask, result = pending
            pending = None
            actual = cpu.reg_read(dest)
            if actual & mask != result:
                if corrections is not None:
                    corrections.append((origin, actual & mask, result))
                cpu.reg_write(dest, (actual & ~mask) | result)
        code = image[pc - ce_cases.BASE:pc - ce_cases.BASE + size]
        if b"\x0f" not in code:
            return
        op = decode(code)
        if not op:
            return
        if cpu.reg_read(x.UC_X86_REG_MXCSR) & 0xC0 != 0x80:
            raise ValueError("expected masked invalid operations and DAZ disabled")
        kind, dest, src, width, lanes = op
        left = cpu.reg_read(dest)
        if isinstance(src, int):
            right = cpu.reg_read(src)
        else:
            base, index, scale, addr = src
            if base:
                addr += cpu.reg_read(base)
            if index:
                addr += scale * cpu.reg_read(index)
            right = int.from_bytes(cpu.mem_read(addr & 0xffffffff, lanes * width // 8), "little")
        mask = result = 0
        bits = (1 << width) - 1
        for shift in range(0, width * lanes, width):
            value = special(kind, width, (left >> shift) & bits, (right >> shift) & bits)
            if value is not None:
                mask |= bits << shift
                result |= value << shift
        if mask:
            pending = pc, dest, mask, result

    answer = ce_cases.reference(case, image, instruction_hook=instruction)
    if pending:
        raise ValueError("missing instruction boundary after SSE operation")
    return answer


def control():
    # MOVUPS xmm0,[ecx] / MOVUPS xmm1,[edx] / MULPS xmm0,xmm1 /
    # MOVUPS [ecx],xmm0 / RET. Swapping the two NaNs must fail.
    code = bytes.fromhex("0f1001 0f100a 0f59c1 0f1101 c3")
    a, b = ce_cases.DATA, ce_cases.DATA + 16
    case = dict(name="mulps", va=ce_cases.BASE, ecx=a, edx=b, args=[], out=[(a, 16)],
                mem={a: ce_cases._words(0xff800123, 0x7fc00100, 0, 0x40000000),
                     b: ce_cases._words(0x7fc00100, 0xff800123, 0x7f800000, 0x40400000)})
    expected = ce_cases._words(0xffc00123, 0x7fc00100, 0xffc00000, 0x40c00000)
    if reference(case, code)["out"] != [expected]:
        raise ValueError("first NaN or invalid operation control failed")
    if ce_cases.reference(case, code)["out"] == [expected]:
        print("Unicorn already agrees with the MULPS control")
    else:
        print("MULPS negative control caught a Unicorn mismatch")
    # All sixteen opcodes, register and memory sources, including a disp8.
    # Preserve the untouched upper bits in the scalar forms.
    seen = 0
    for prefix, size, packed in (("", 4, True), ("66", 8, True),
                                 ("f3", 4, False), ("f2", 8, False)):
        inf, snan, qnan, invalid = (
            (0x7f800000, 0xff800123, 0x7fc00100, 0xffc00000) if size == 4 else
            (0x7ff0000000000000, 0xfff0000000000123, 0x7ff8000000000100, 0xfff8000000000000))
        negative_inf = inf | (1 << (size * 8 - 1))

        def vector(value):
            return value.to_bytes(size, "little") * (16 // size)

        for opcode, left, right in (("58", inf, negative_inf), ("5c", inf, inf),
                                    ("59", 0, inf), ("5e", 0, 0)):
            for source in ("c1", "02", "4204"):
                case["edx"] = b - (4 if source == "4204" else 0)
                code = bytes.fromhex(f"0f1001 0f100a {prefix} 0f{opcode}{source} 0f1101 c3")
                for x, y, want in ((left, right, invalid), (snan, qnan, invalid | 0x123),
                                   (0, snan, invalid | 0x123)):
                    case["mem"] = {a: vector(x), b: vector(y)}
                    expected = vector(want) if packed else vector(want)[:size] + vector(x)[size:]
                    if reference(case, code)["out"] != [expected]:
                        raise ValueError(f"SSE control failed for {code.hex()}")
                    seen += 1
    print("SSE controls passed", seen)


if __name__ == "__main__":
    import ce_compare
    import ce_jit
    import ce_promoted
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    args = parser.parse_args()
    control()
    image = ce_jit.read_image(args.exe)
    for label, inputs in (("normal", ((c, "normal", 0) for c in ce_cases.cases())),
                          ("stress", ce_promoted.stress_inputs())):
        seen = differences = edits = 0
        for case, kind, i in inputs:
            seen += 1
            changes = []
            raw = ce_cases.reference(case, image)
            ref = reference(case, image, corrections=changes)
            edits += len(changes)
            diff = [k for k in (*ce_compare.KEYS, "path") if raw.get(k) != ref.get(k)]
            if diff:
                differences += 1
                print(case["name"], kind, i, *diff)
        print(label, "mismatches", differences, "/", seen, "corrected instructions", edits)
