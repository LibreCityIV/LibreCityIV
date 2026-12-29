"""Private CE replay of a candidate settling test in CTaskSimpleDead.

Ages are differences from task + 0x14, not measured ragdoll durations. With
ped + 0x7b8 == 6 and task bit 0x10 set, test whether CE requests a vector,
then enters a downstream method. Substitute just the vector provider.
Do not infer which body supplied the vector, or that entering the method
switches off ragdoll. Check both on the falling target before tuning IV.
"""
import argparse
from pathlib import Path
from unittest.mock import patch

from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP

import ce_cases
import ce_jit
from ce_cases import DATA, _floats as floats, _words as words


class Decision(Exception):
    """Stop before either continuation can mutate the actor."""


def probe(image, age, flags, vector):
    task, ped = DATA + 0x2000, DATA + 0x4000
    start = 1250
    mem = {task + 0x14: words(start, 0x10), ped + 0x7b8: words(6),
           ped + 0x118: words(flags), 0x1B035B4: words(start + age)}
    case = dict(name="settling", va=0x165DC40, ecx=task, args=[ped], mem=mem, out=[])
    asked = False

    def trace(cpu, pc, size, data):
        nonlocal asked
        if pc in (0x165CE10, 0x165DE0B):
            raise Decision(asked, pc == 0x165CE10)
        if pc == 0x14B4F30:
            sp = cpu.reg_read(UC_X86_REG_ESP)
            back = int.from_bytes(cpu.mem_read(sp, 4), "little")
            if back != 0x165DD4D or asked:
                raise ValueError("unexpected vector call")
            asked = True
            cpu.reg_write(UC_X86_REG_ESP, sp + 20)
            cpu.reg_write(UC_X86_REG_EIP, back)
        if pc == 0x165DD4D:
            cpu.mem_write(cpu.reg_read(UC_X86_REG_ESP) + 32, floats(*vector))

    with patch.object(ce_cases, "ESP", DATA + 0x100800):
        try:
            ce_cases.reference(case, image, instruction_hook=trace)
        except Decision as result:
            return result.args
    raise ValueError("neither branch observed")


def check(game):
    image = ce_jit.read_image(game / "GTAIV.exe")
    count = 0
    for flags in range(4):
        limit = 5000 if flags & 1 else 1000
        cases = [(age, (0, 0, 0), (age > limit, age > limit))
                 for age in (990, 1000, 1001, 1023, 5000, 5001)]
        for vector, passes in [((.04999, 0, 0), True), ((.05, 0, 0), False),
                               ((0, 0, .05001), False), ((.04, .04, 0), False)]:
            cases.append((limit + 1, vector, (True, passes)))
        for age, vector, expected in cases:
            result = probe(image, age, flags, vector)
            if result != expected:
                raise AssertionError((flags, age, vector, expected, result))
            count += 1
    print(f"CE settling branch: {count} cases OK (synthetic actor and vector)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(parser.parse_args().game)
