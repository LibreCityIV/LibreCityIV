"""Private x86 CE probe. Can the death task still identify a KO B receiver?"""
import argparse
from pathlib import Path

import ce_cfg
import ce_jit
import counter_fall
from ce_cases import DATA, _floats as floats, _words as words, reference
from motion_hit import read

# CE result name hashes. All animation indices here are synthetic.
LEFT, RIGHT, BACK = 0x62223371, 0x0EF75F3D, 0x281CC481
BLOCK_HIGH, BLOCK_LEFT_REACTION = 0x97C2E608, 0x2A8B556E
HIT, DAMAGE, NEW_DIE = 0x1664590, 0x14F0C80, 0x14F16A7
START, NEXT, GATE = 0x1510A10, 0x1511430, int(counter_fall.SITE, 16)
(TASK, PED, AI, RESULT, MIXER, CLIP, OLD, MODEL, POOL, FLAGS, DIE, PLAYER,
 SERVICE) = (DATA + i * 0x2000 for i in range(1, 14))
EVENT = DIE + 0x800
ARENA = [(DATA, 0x20000)]


def probe(image, vt, result, slot, damage, *, old=None, unrelated=False, marked=True):
    from unicorn import x86_const as x

    # Two synthetic peds, damage scale 1, separate task and event pools.
    shared = {0x19C6F14: words(0), 0x1B38808: words(PLAYER + 0x1000),
              0x1C25CD8: words(MODEL), 0x1F88BCC: words(1), 0x1AEF848: words(SERVICE),
              0x200E2A0: words(POOL), 0x1FF69C8: words(POOL + 0x100)}
    mem = {
        SERVICE + 0x28A0: words(SERVICE + 0x3400), MODEL + 0xF8: floats(1), MODEL + 0x12C: words(4),
        PED: words(vt["CPed"]), PED + 0x20: words(MODEL + 0x500), PED + 0x28: words(192),
        PED + 0x78: words(MIXER), PED + 0x1F0: floats(140), PED + 0x21C: words(MODEL),
        PED + 0x224: words(AI), PED + 0x578: words(PED), PED + 0xD32: b"\xff",
        AI: words(vt["CPedIntelligenceNY"]), AI + 0x40: words(PED), AI + 0x7C: words(PED),
        PLAYER: words(vt["CPlayerPed"]), PLAYER + 0x20: words(MODEL + 0x600),
        PLAYER + 0x28: words(192), PLAYER + 0x219: b"\1", PLAYER + 0x228: words(PLAYER + 0x1000),
        PLAYER + 0x1598: words(PLAYER), RESULT: words(result), RESULT + 0x78: floats(damage),
        TASK: words(vt["CTaskSimpleMeleeActionResult"]), TASK + 0x14: words(RESULT),
        TASK + 0x1C: words(PLAYER), TASK + 0x21: b"\1", TASK + 0x24: words(CLIP),
        TASK + 0x34: words(77, slot), TASK + 0x54: floats(damage),
        TASK + 0x5C: b"\xc0" if unrelated else b"\x40",
        MIXER + 0x1A28: words(CLIP - 4), CLIP + 8: words(3, slot, 77),
        CLIP + 0x40: words(CLIP + 256, 1), CLIP + 0x58: floats(1 if old is None else .4),
        CLIP + 0x74: words(0x200 if marked else 0),
    }
    for i, base in enumerate((DIE, EVENT)):
        mem[POOL + i * 256] = words(base, FLAGS + i * 4, 4, 256, 3, 0)
        mem[FLAGS + i * 4] = b"\x80" * 4
    if old is not None:
        mem.update({CLIP + 0x88: words(OLD - 4), OLD + 8: words(3, old, 77),
                    OLD + 0x40: words(OLD + 256, 1), OLD + 0x58: floats(.6)})

    def call(pc, owner, args, arena, watch=None):
        case = dict(name="fall scope", va=pc, ecx=owner, args=args,
                    mem={**shared, **arena}, out=ARENA)
        return reference(case, image, instruction_hook=watch)

    early = []

    def created(cpu, pc, size, data):
        if pc != NEW_DIE or read(cpu, cpu.reg_read(x.UC_X86_REG_EBP) + 4) != 0x166472A:
            return
        action = read(cpu, cpu.reg_read(x.UC_X86_REG_ESP) + 4)
        chosen = cpu.reg_read(x.UC_X86_REG_ESI)
        if action != TASK or cpu.reg_read(x.UC_X86_REG_EAX) != DIE:
            raise ValueError("unexpected melee caller or death task")
        if cpu.mem_read(action + 0x5C, 1)[0] & 128 or not read(cpu, CLIP + 0x74) & 0x200:
            raise ValueError("expected a fresh marker before the application flag")
        early.append((read(cpu, read(cpu, action + 0x14)), chosen == read(cpu, action + 0x24),
                      bytes(cpu.mem_read(action + 0x54, 4))))

    if unrelated:
        # Same attacker and stale KO B clip, direct damage without the paired call.
        amount = int.from_bytes(floats(damage), "little")
        hit = call(DAMAGE, 0, [PLAYER, PED, 0, amount, 0, 0, 0, 0, 0], mem, created)
    else:
        hit = call(HIT, TASK, [PED], mem, created)
    arena, = hit["out"]
    applied = bool(arena[TASK - DATA + 0x5C] & 128)
    health = arena[PED - DATA + 0x1F0:PED - DATA + 0x1F4]
    expected = damage if marked or unrelated else 0
    if health != floats(max(140 - expected, 0)) or applied != (unrelated or expected > 0):
        raise ValueError("unexpected damage or application flag")
    if expected < 140:
        if early or NEW_DIE in hit["path"]:
            raise ValueError("unexpected death")
        return None
    if (arena[EVENT - DATA + 0x34:EVENT - DATA + 0x38] != words(DIE)
            or early != ([] if unrelated else [(result, old is None, floats(damage))])):
        raise ValueError("unexpected event or receiver")

    # Give the manager a real CE clone of the event's task. Its
    # address changes while the clip, attacker and processing flag survive.
    cloned = call(0x165A850, DIE, [], {DATA: arena})
    active = cloned["eax"]
    before = arena[DIE - DATA:DIE - DATA + 0x58]
    arena, = cloned["out"]
    copy = arena[active - DATA:active - DATA + 0x58]
    if (active != DIE + 0x100 or before[0x14:0x29] != copy[0x14:0x29]
            or before[0x2C:0x30] != copy[0x2C:0x30]):
        raise ValueError("unexpected death task clone")
    # Skip playback and discard the action and mixer list.
    start = call(START, AI + 0x44, [active], {DATA: arena})
    late = {DATA: start["out"][0], TASK: bytes(128), RESULT: bytes(128), MIXER + 0x1A28: words(0),
            CLIP: bytes(256), OLD: bytes(256), 0x1B035B4: words(4000)}
    snapshots = []
    for bypass in (False, True):
        def gate(cpu, pc, size, data):
            if pc != GATE:
                return
            child = read(cpu, active + 8)
            if (read(cpu, active) != vt["CTaskComplexDie"] or read(cpu, child) != vt["CTaskSimpleDie"]
                    or cpu.reg_read(x.UC_X86_REG_EBX) != active
                    or read(cpu, cpu.reg_read(x.UC_X86_REG_ESP) + 0x1C) != 0x151144A):
                raise ValueError("unexpected next-child call")
            snapshots.append(bytes(cpu.mem_read(active, 0x58)) + bytes(cpu.mem_read(child, 0x38)))
            if bypass:  # Historical unconditional lab variant, before the KO-specific guard.
                cpu.reg_write(x.UC_X86_REG_EIP, GATE + 2)

        path = call(NEXT, AI + 0x44, [active], late, gate)["path"]
        if (path.count(GATE) != 1 or path.count(0x166BE60) != int(bypass and not unrelated)
                or 0x1383190 in path):
            raise ValueError("unexpected physical eligibility request")
    if snapshots[0] != snapshots[1] or snapshots[0][0x28] != int(unrelated):
        raise ValueError("unexpected state before the episode test")
    if not unrelated and snapshots[0][0x18:0x20] != words(77, slot if old is None else old):
        raise ValueError("unexpected animation at the late gate")
    return snapshots[0]


def check(image):
    vt = {t["class_name"].removeprefix(".?AV").removesuffix("@@"): int(t["vtable_va"], 16)
          for t in ce_cfg.runtime_tables()}
    # Receiver B, test clip, receiver A and initiator B on the same side.
    for receiver, slot, other, attacker in ((LEFT, 701, 0xB4333C4F, 0x6F1700B7),
                                            (RIGHT, 702, 0x5F7992EC, 0x55A71CAC)):
        probe(image, vt, attacker, slot + 10, 0)
        probe(image, vt, receiver, slot, 200, marked=False)
        probe(image, vt, receiver, slot, 100)
        ko_b = probe(image, vt, receiver, slot, 200)
        ko_a = probe(image, vt, other, slot + 20, 200)
        if ko_b == ko_a:
            raise ValueError("distinct clips lost their identity")
        if (ko_b != probe(image, vt, other, slot + 20, 200, old=slot)
                or ko_a != probe(image, vt, receiver, slot, 200, old=slot + 20)):
            raise ValueError("expected the heavier old clip in both directions")
        if ko_b != probe(image, vt, other, slot, 200) or ko_b != probe(image, vt, receiver, slot, 150):
            raise ValueError("expected late ambiguity for rebind and modified damage")
    probe(image, vt, BLOCK_HIGH, 703, 0)
    probe(image, vt, BLOCK_LEFT_REACTION, 705, 0)
    probe(image, vt, BACK, 704, 200)
    probe(image, vt, LEFT, 701, 200, unrelated=True)
    print("Both sides, block and separate death passed. Four late ambiguities per side.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    check(ce_jit.read_image(parser.parse_args().pe))
