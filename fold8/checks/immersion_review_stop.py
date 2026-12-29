"""Private CE replay of a candidate settling test in CTaskSimpleDead.

Ages are differences from task + 0x14, not measured ragdoll durations. With
ped + 0x7b8 == 6 and task bit 0x10 set, test whether CE requests a vector,
then enters a downstream method. Run the CE lookup and articulated collider
with two synthetic links. Mapping component zero to either link changes the
decision. Check the actual mapping and ragdoll exit on the falling target.
"""
import argparse
from pathlib import Path
from unittest.mock import patch

from unicorn.x86_const import UC_X86_REG_ESP

import ce_cases
import ce_jit
from ce_cases import DATA, _floats as floats, _words as words


class Decision(Exception):
    """Stop before either continuation can mutate the actor."""


ZERO = (0, 0, 0)
PED = DATA + 0x4000


def actor(first, second=ZERO, link=0, state=0, offset=0, spin=0):
    """Single CE level entry and phArticulatedCollider with two link velocities."""
    (inst, world, level, states, table, body, model, shape, mapping, parts,
     one, two, matrix) = (DATA + 0x1000 * i for i in range(5, 18))
    return {
        PED + 0x20: words(matrix), matrix + 0x30: floats(offset, 0, 0),
        PED + 0x38: words(inst), inst + 8: words(0),
        0x1C49C7C: words(world), world + 4: words(level), level + 0x26: words(1),
        level + 0x70: words(states), states + 4: words(state),
        level + 0x80: words(table), table: words(body),
        body: words(0x1976A44), body + 0x10: words(inst),
        inst + 4: words(model), model + 12: words(shape), shape + 0x92: words(2),
        body + 0x2CC: words(mapping), mapping: words(link),
        body + 0x2A0: words(parts), parts: words(2, one, two),
        one + 0x290: floats(*first), two + 0x290: floats(*second),
        one + 0x280: floats(0, 0, spin),
    }


def probe(image, age, flags, first, **options):
    task, ped = DATA + 0x2000, PED
    start = 1250
    mem = {**actor(first, **options), task + 0x14: words(start, 0x10), ped + 0x7b8: words(6),
           ped + 0x118: words(flags), 0x1B035B4: words(start + age)}
    case = dict(name="settling", va=0x165DC40, ecx=task, args=[ped], mem=mem, out=[])
    called = False
    vector = None

    def trace(cpu, pc, size, data):
        nonlocal called, vector
        if pc in (0x165CE10, 0x165DE0B):
            raise Decision(called, vector, pc == 0x165CE10)
        if pc == 0x1148A50:  # phArticulatedCollider vtable slot 22
            sp = cpu.reg_read(UC_X86_REG_ESP)
            if called or cpu.mem_read(sp + 12, 4) != words(0):
                raise ValueError("unexpected collider query or component")
            called = True
        if pc == 0x165DD4D:
            vector = bytes(cpu.mem_read(cpu.reg_read(UC_X86_REG_ESP) + 32, 12))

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
        cases = [(age, ZERO, (age > limit, floats(*ZERO) if age > limit else None, age > limit))
                 for age in (990, 1000, 1001, 1023, 5000, 5001)]
        for vector, passes in [((.04999, 0, 0), True), ((.05, 0, 0), False),
                               ((0, 0, .05001), False), ((.04, .04, 0), False)]:
            cases.append((limit + 1, vector, (True, floats(*vector), passes)))
        for age, vector, expected in cases:
            result = probe(image, age, flags, vector)
            if result != expected:
                raise AssertionError((flags, age, vector, expected, result))
            count += 1
    # Same moving link with a different mapping. A missing collider also
    # returns zero. Rotation matters only off the rotation axis.
    x, y = (1, 0, 0), (0, 1, 0)
    for first, options, called, vector, passes in (
        (x, {}, True, x, False),
        (ZERO, dict(second=y), True, ZERO, True),
        (ZERO, dict(second=y, link=1), True, y, False),
        (ZERO, dict(second=y, link=2), True, ZERO, True),
        (x, dict(state=1), False, ZERO, True),
        (ZERO, dict(spin=4), True, ZERO, True),
        (ZERO, dict(spin=4, offset=.25), True, y, False),
    ):
        result = probe(image, 1023, 0, first, **options)
        if result != (called, floats(*vector), passes):
            raise AssertionError((first, options, result))
        count += 1
    print(f"CE settling branch: {count} cases OK (synthetic articulated body)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(parser.parse_args().game)
