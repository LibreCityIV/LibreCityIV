"""Opt-in CE player dodge. Compare the full action gate before and after the link change."""
import argparse
from collections import Counter
import gc
from pathlib import Path
import tempfile

import ce_aot
import ce_jit
from motion_ce import (A, B, C, I, J, BASE, DATA, PED, words, floats, sample,
                       reference, clock, build, validate_translation)

# Trap every unused dependency of the selected CE functions.
UNUSED = """
L_00E01A20 L_00E1F840 L_00E1FA50 L_00F71380 L_010F73C0 L_01268400 L_0127FDF0
L_012800C0 L_012800F0 L_01280230 L_01375CC0 L_01378110 L_013798D0 L_013D9D40
L_013F32B0 L_013F3320 L_01412630 L_01486390 L_014C17F0 L_01513E90 L_015FF810
L_016628C0 L_01662A80 L_01662A90 L_01662AB0 L_01662C80 L_0172E900 L_0172EF90
L_0172F170 L_0172F230 L_0172F350 L_0172F720 L_0172FC20 L_0172FC40 L_0172FC70
""".split()
WRAPPER = (("L_0172D6A0", "ce_dodge.c"),)


def action(name, gap=33, age=198, *, phase=.3, target=True, result=0x143, player=True,
           held=False, transition=True, invert=0, head=1, custom=False, button=True):
    """Invent two peds, a single attack, and the ring for one mapped command."""
    pad = DATA + 0x20000
    control = pad + 0x2A88
    mem = clock(phase)["mem"]
    del mem[C]  # the window lives inside this action
    # Distinct from the empty special test. No global tag initializers run here.
    mem[BASE + 0x13A4C48] = words(1) * 40
    mem.update({
        BASE + 0x13A4CE0: words(0xE2E6A20D), BASE + 0xE95CD8: words(J),
        PED + 0xFC: words(BASE + 0x1D4ED0), A + 0x219: bytes([player]),
        C + 4: words(20), C + 12: words(1), C + 0x18: floats(0, 200, 0, 1, 0, 1, 0, 1),
        C + 0x38: words(0xE2E6A20D, 0x3B8F078A),
        C + 0x44: words(1, 1, 6, 5) + floats(0, 0, .2),
        C + 0x84: words(0, result, 1) + floats(.25, .50) + words(1, 0),
        C + 0xC8: words(0x1829 if custom else 0x4B84D107, J + 0x300),
        J + 0x308: words(0xFFFFFFFF),
    })
    down = 255 ^ invert
    mem.update({
        control + 4: bytes([invert, 0, down if held else invert, down]) + words(head, I),
        I + 8 * ((head - 2) % 64): words(invert if transition else down, 1000 - gap),
        I + 8 * ((head - 1) % 64): words(down, 1000),
        I + 8 * head: words(down if held else invert, 1000 + age),
    })
    args = [0, 0, 0, 0, A, 0x143, 0, 0, 0, B if target else 0, 1, int(button), pad, 0]
    return sample(0x99F9F0, name, C, args, mem)


def cases():
    for gap in (8, 16, 33, 50, 66):
        for age in (200 - gap, 201 - gap, 200, 201):
            for head in (0, 1, 35):
                name = f"edge/{gap}/{age}/{head}"
                yield action(name, gap, age, head=head), age + gap <= 200, age <= 200
    for name, old, new, options in [
            ("held", False, True, dict(held=True)),
            ("inverted", False, True, dict(invert=255)),
            ("early", False, False, dict(phase=.08)),
            ("late", False, False, dict(phase=.61)),
            ("lost-target", False, False, dict(target=False)),
            ("other-attack", False, False, dict(result=0x112)),
            ("npc", False, False, dict(player=False)),
            ("no-edge", False, False, dict(transition=False)),
            ("custom", False, False, dict(custom=True)),
            ("no-input-test", True, True, dict(button=False))]:
        yield action(name, **options), old, new

def check(image):
    from unicorn.x86_const import UC_X86_REG_EAX

    for case, stock, expected in cases():
        name = case["name"]
        before = reference(case, image)
        if bool(before["eax"] & 255) != stock:
            raise ValueError(f"{name}: unexpected stock action")
        # For known boundary cases only, allow the button at the caller.
        # All subsequent phase and actor checks still run in unmodified CE.
        allow = stock != expected or name in ("early", "late", "lost-target", "other-attack")
        seen = []

        def accept(cpu, pc, size, data):
            if pc == BASE + 0x99FBE0:
                value = cpu.reg_read(UC_X86_REG_EAX)
                seen.append(value & 255)
                cpu.reg_write(UC_X86_REG_EAX, value | 1)

        after = reference(case, image, instruction_hook=accept) if allow else before
        if (allow and seen != [0]) or bool(after["eax"] & 255) != expected:
            raise ValueError(f"{name}: unexpected alternate action, command {seen}")
        yield case, before, after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    parser.add_argument("--lift", type=Path, help="optionally compare a trusted, complete translation")
    args = parser.parse_args()
    image = ce_jit.read_image(args.pe)
    rows = list(check(image))
    print("CE action pairs (stock, candidate)", dict(Counter(
        (original["eax"] & 255, changed["eax"] & 255) for _, original, changed in rows)), flush=True)
    if not args.lift:
        return
    counts = {}
    deltas = Counter()
    for index, wrappers in ((1, ()), (2, WRAPPER)):
        records = [(row[0], row[index]) for row in rows]
        with tempfile.TemporaryDirectory(prefix="ce-dodge-") as work:
            lib = build(args.lift.resolve(strict=True), Path(work), image, records,
                        virtual=(0x1D4ED0, 0x8624F0), unused=UNUSED, wrappers=wrappers)
            for i, (case, expected) in enumerate(records):
                if not i % 8:
                    gc.collect()
                actual = ce_aot.run(case, image, lib, probe=True)
                validate_translation(case, expected, actual)
                name = case["name"]
                if expected["scratch"] != actual["scratch"]:
                    raise ValueError(f"{name}: stack differs")
                if not wrappers:
                    counts[name] = actual["count"]
                else:
                    deltas[actual["count"] - counts[name]] += 1
    print("ARM64 pairs", len(rows), "instruction deltas", dict(sorted(deltas.items())))


if __name__ == "__main__":
    main()
