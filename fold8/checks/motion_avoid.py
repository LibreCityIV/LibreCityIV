"""Private PC CE test. Does the side step have an animation at the last sector?"""
import argparse
from collections import Counter
import gc
from itertools import product
import math
from pathlib import Path
import struct
import tempfile

import ce_aot
from ce_cases import BASE, _floats as floats, _words as words, reference
import ce_compare
import ce_jit
import ce_promoted
from motion_ce import A, B, C, D, E, F, G, H, I, build

STEP, COMPARE, THREAD = (BASE + rva for rva in (0x9C9300, 0x9C978B, 0xA049C6))
UNUSED = "L_00F79240 L_00E1FA50 L_01331730 L_013C0750 L_013C44A0".split()


def fixture(angle, side, dive, seed):
    # The moving reference has an orientation but no actor or audio subsystem.
    # CE reads it when no velocity is supplied. Use a synthetic one-slot task pool.
    radians = math.radians(angle)
    mem = {A + 0x40: words(H), A + 0x44: bytes((1, dive, 0, 0)),
           B + 0x20: words(C), C + 0x10: floats(-math.sin(radians), math.cos(radians), 0., 0.),
           BASE + 0x127E2A0: words(D), D: words(E, F, 1, 768, 0, 0), F: b"\x80",
           G + 20: words(seed), H + 0x20: words(I), I + 0x10: floats(side, 0., 0., 0.),
           I + 0x30: floats(0., -1., 0., 0.)}
    return dict(name=f"step/{angle}/{side}/{dive}/{seed}", va=STEP, ecx=A, args=[B],
                mem=mem, out=[(E, 768), (G + 20, 4)])


def execute(case, image, wrap=False):
    """Keep the same test thread and sector experiment for calls from the task manager."""
    from unicorn import x86_const as x

    observed = []

    def watch(cpu, pc, size, data):
        if pc == THREAD:
            sp = cpu.reg_read(x.UC_X86_REG_ESP)
            cpu.reg_write(x.UC_X86_REG_EAX, G)
            cpu.reg_write(x.UC_X86_REG_ESP, sp + 4)
            cpu.reg_write(x.UC_X86_REG_EIP, int.from_bytes(cpu.mem_read(sp, 4), "little"))
        elif pc == COMPARE:
            if cpu.reg_read(x.UC_X86_REG_EDI) != A:
                raise ValueError("unexpected task")
            index = cpu.reg_read(x.UC_X86_REG_EAX)
            observed.append(index)
            if wrap and index == 4 and not cpu.mem_read(A + 0x45, 1)[0]:
                cpu.reg_write(x.UC_X86_REG_EAX, 0)

    return reference(case, image, instruction_hook=watch), observed


def run_x86(case, image, wrap):
    result, observed = execute(case, image, wrap)
    if result["eax"] != E or len(observed) != 1 or result["path"].count(THREAD) != 1:
        raise ValueError(f"{case['name']} expected one choice, draw and new task")
    return result, observed[0]


def check(image):
    # Adjacent binary32 degree inputs and four ordinary orientations.
    unit = 2 ** -16
    angles = [0., 90., 180., 270., 225. - unit, 225., 225. + unit]
    adjacent = {}
    for angle, side, dive, seed in product(angles, (-1, 1), (0, 1), (1, 2745024, 715696235)):
        case = fixture(angle, side, dive, seed)
        old, index = run_x86(case, image, False)
        new, other = run_x86(case, image, True)
        before, state = old["out"]
        after, next_state = new["out"]
        group, clip = struct.unpack_from("<HH", before, 0x1C)
        missing = angle == 225.
        valid = clip == 65535 if missing else 175 <= clip <= 182
        if (group != 137 + dive or index != other or not 0 <= index <= 4 or not valid or
                (index == 4) != missing or state == words(seed)):
            raise ValueError(f"{case['name']} unexpected stock sector or clip {index} {group} {clip}")
        if angle == 225. - unit and not dive:
            if index != 0:
                raise ValueError("missing sector zero control")
            adjacent[side, seed] = before[0x1E:0x20]
        replace = missing and not dive
        expected = before[:0x1E] + adjacent[side, seed] + before[0x20:] if replace else before
        if after != expected or state != next_state or (not replace and old != new):
            raise ValueError(f"{case['name']} unexpected change outside the empty step")
        yield case, old, new, "step" if replace else "dive" if missing else "valid"


def variant(path, work):
    """Apply one experiment to a temporary unit. Leave the input lift intact."""
    marker = f"{COMPARE:08X}: cmp eax, 3"
    source = path.read_text()
    if marker not in source:
        return path
    lines = source.splitlines(keepends=True)
    pos, = [i for i, line in enumerate(lines) if marker in line]
    reg = "_r_" if "_r_eax" in lines[pos] else "c->"
    if (f"{reg}eax" not in lines[pos] or f"{reg}eax" not in lines[pos - 1] or
            "cvttss2si" not in lines[pos - 1]):
        raise ValueError("review sector lowering before this experiment")
    lines.insert(pos, f"    if ({reg}eax == 4u && !rd8({reg}edi + 0x45u)) {reg}eax = 0u;\n")
    output = work / path.name
    output.write_text("".join(lines))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    parser.add_argument("--lift", type=Path, help="trusted private translation for the ARM64 comparison")
    args = parser.parse_args()
    image = ce_jit.read_image(args.pe)
    rows = []
    for row in check(image):
        rows.append(row)
        if not len(rows) % 8:
            gc.collect()
    print("CE x86 pairs", len(rows), dict(Counter(row[-1] for row in rows)), flush=True)
    if args.lift:
        counts = {}
        deltas = Counter()
        for index, prepare in ((1, None), (2, variant)):
            records = [(row[0], row[index]) for row in rows]
            with tempfile.TemporaryDirectory(prefix="ce-step-") as work:
                lib = build(args.lift.resolve(strict=True), Path(work), image, records, virtual=(),
                            unused=UNUSED, thread=(THREAD, G), prepare=prepare)
                for i, (case, expected) in enumerate(records):
                    if not i % 12:
                        gc.collect()
                    actual = ce_aot.run(case, image, lib, probe=True)
                    ce_compare.validate(case["name"], expected, actual)
                    ce_promoted.verify_writes(case["name"], actual["trace"])
                    if expected["scratch"] != actual["scratch"]:
                        raise ValueError(f"{case['name']} stack differs")
                    if prepare is None:
                        counts[case["name"]] = actual["count"]
                    else:
                        deltas[rows[i][-1], actual["count"] - counts[case["name"]]] += 1
                print("ARM64 emulated matches", "wrap" if prepare else "stock", len(rows), flush=True)
        print("ARM64 emulated instruction deltas", dict(deltas))


if __name__ == "__main__":
    main()
