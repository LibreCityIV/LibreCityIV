"""Private CE x86 check. What does the pedestrian actually start after choosing a step?"""
import argparse
from collections import Counter
import gc
from itertools import product
from pathlib import Path
import struct

import ce_cfg
import ce_jit
from ce_cases import BASE, _floats as floats, _words as words, reference
from motion_avoid import STEP, THREAD, execute, fixture
from motion_ce import A, B, C, D, E, F, G, H, I, J


# Same synthetic parent A, pedestrian B and source H as the selector control.
# All addresses in the image are for the CE fingerprint checked by read_image.
START, TICK, NEXT, ABORT = 0x1510A10, 0x1510E00, 0x1759C70, 0x175A210
PLAY, LOOKUP, REGISTER = 0x14E4D70, 0x15FC9E0, 0x15FE7E0
NO_ANIM, RETRY_GROUP, RAND = 0x16DB15B, 0x14E4DAB, 0x178C099
STRIDE = 1024
SECOND = E + STRIDE
BRAIN, MANAGER = J, J + 0x44
GROUPS = J + 0x2000
STORE, MIXER, WORLD, POOLS, CLIPS, EVENT = (J + 0x6000 + i * 0x2000 for i in range(6))
ANIM = POOLS + 0x1004
BLEND = WORLD + 0x200
MOVEMENT = floats(.25, 1, .25, 1)
ARENA = [(A, EVENT + 0x200 - A)]


def u32(data, addr):
    if not A <= addr <= A + len(data) - 4:
        raise ValueError(f"unexpected arena address {addr:#x}")
    return struct.unpack_from("<I", data, addr - A)[0]


def registry(image):
    """Run CE's index builder on its own registrations with synthetic, empty clips."""
    # The first task uses a group number. Its continuation looks up the dictionary by name.
    # Only the first registration (Idle) is needed from each movement group.
    groups = ((5, 4, 0x1862D9C, 0x19DA378, 0x19DA388),
              (137, 8, 0x1862F1C, 0x19DA6D8, 0x19DA6F8),
              (138, 10, 0x1862F4C, 0x19DA758, 0x19DA780),
              (47, 1, 0x1860454, 0x19DB208, 0x19DB310),
              (58, 1, 0x1860858, 0x19DB208, 0x19DB310))
    mem = {0x206D640: words(GROUPS), 0x206D5D0: words(STORE),
           STORE: words(STORE + 0x100, STORE + 0x180, len(groups), 16)}
    for slot, (group, count, name, names, desc) in enumerate(groups):
        table = STORE + 0x200 + slot * 0x400
        index = table + 0x100
        mem[GROUPS + group * 88 + 32] = image[name - BASE:name - BASE + 24].split(b"\0")[0] + b"\0"
        mem[GROUPS + group * 88 + 56] = words(count, names, index, desc, slot)
        case = dict(name="register", va=REGISTER, ecx=0, args=[group], mem=mem, out=[(index, count * 8)])
        mem[index], = reference(case, image)["out"]
        hashes = sorted(key for _, key in struct.iter_unpack("<II", mem[index]))
        key = reference(dict(case, va=0x1264E50, args=[name], out=[]), image)["eax"]
        mem[STORE + 0x100 + slot * 16] = words(table, 0, key)
        mem[table + 16] = words(table + 0x200, count, table + 0x300)
        mem[table + 0x200] = words(*hashes)
        mem[table + 0x300] = words(*(CLIPS + slot * 0x500 + i * 128 for i in range(count)))
    # Separate pools for the native animation players and blend nodes.
    for i, pointer in enumerate((0x1FF9D5C, 0x1FF9D64, 0x1FF9D6C)):
        pool = POOLS + i * 0x100
        mem[pointer] = words(pool)
        mem[pool] = words(POOLS + 0x1000 + i * 0x400, pool + 64, 4, 0x100, 3, 0)
        mem[pool + 64] = b"\x80" * 4
    return mem


def scene(tables, groups, angle, lateral, dive, loaded, gait):
    case = fixture(angle, 1, dive, 1)
    mem = case["mem"]
    # Include the parent in the pool so the manager can release it. Reserve
    # the intervening arena addresses. Only E and SECOND are free.
    reserved = (E - A) // STRIDE
    mem.update({
        **groups, A: words(tables["CTaskComplexEvasiveStep"]),
        D: words(A, F, reserved + 2, STRIDE, reserved - 1, reserved),
        F: b"\1" * reserved + b"\x80\x80", MANAGER + 4: words(A), MANAGER + 0x34: words(WORLD, B),
        B: words(tables["CPed"]), B + 0x28: words(192), B + 0x78: words(MIXER),
        B + 0x1F0: floats(200), B + 0x21C: words(WORLD), WORLD + 0x12C: words(4),
        B + 0x224: words(BRAIN), BRAIN: words(tables["CPedIntelligenceNY"]),
        # Native movement controller, one cached gait and a nonzero request.
        B + 0xA80: words(BLEND), B + 0xB94: words(gait),
        BLEND: words(tables["CPedMoveBlendOnFoot"]) + MOVEMENT,
        BLEND + 0x24: words(B), BLEND + 0x3C: words(gait),
        0x20AC0F8: words(WORLD + 0xB00), WORLD + 0xB00: words(WORLD + 0xC00),
        WORLD + 0xC00: words(gait, 0xFFFFFFFF),
        # Player 1.5 m behind. CE obtains velocity via its own physics lookup.
        H: words(tables["CPlayerPed"]), H + 0x28: words(192), H + 0x219: b"\1",
        I + 16: floats(0, 1, 0, 0), I + 48: floats(0, -1.5, 0, 1),
        H + 0x38: words(WORLD + 0x400), 0x1C49C7C: words(WORLD + 0x500),
        WORLD + 0x504: words(WORLD + 0x600), WORLD + 0x626: words(1),
        WORLD + 0x670: words(WORLD + 0x700), WORLD + 0x680: words(WORLD + 0x800),
        WORLD + 0x800: words(WORLD + 0x900), WORLD + 0xA10: floats(lateral, 3, 0),
    })
    if not loaded:
        mem[GROUPS + (137 + dive) * 88 + 72] = words(0xFFFFFFFF)
    return dict(case, name=f"task/{angle}/{lateral}/{dive}/{loaded}/{gait}",
                va=START, ecx=MANAGER, args=[A], out=ARENA)


def resume(case, arena, va, owner, args, extra=None):
    # Carry every synthetic object between calls. The service pointers are static.
    globals_ = {k: v for k, v in case["mem"].items() if k < A}
    return dict(case, va=va, ecx=owner, args=args, mem={**globals_, A: arena, **(extra or {})})


def movement(arena):
    return arena[BLEND + 4 - A:BLEND + 20 - A]


def clip_pair(arena, player):
    return u32(arena, player + 12), u32(arena, player + 16)


def first_tick(image, tables, case, wrap, sector, clip, group, loaded):
    linked, choices = execute(case, image, wrap)
    start, = linked["out"]
    if (choices != [sector] or linked["path"].count(STEP) != 1 or linked["path"].count(THREAD) != 1
            or u32(start, A + 8) != E or u32(start, E + 4) != A
            or struct.unpack_from("<Hh", start, E + 28 - A) != (group, clip)):
        raise ValueError(f"{case['name']} unexpected selection or parent link")
    tick, choices = execute(resume(case, start, TICK, MANAGER, []), image)
    end, = tick["out"]
    path = tick["path"]
    up = clip == -1 or not loaded
    child = SECOND if up else E
    task = "CTaskSimpleGetUp" if up else "CTaskSimpleRunAnim"
    expected = (102, 5) if up else (clip, group)
    anim = ANIM + 0x100 if up else ANIM
    # A miss goes through the on-foot controller's Idle and then GetUp.
    plays = 3 if up else 1
    if (choices or path.count(PLAY) != plays or path.count(LOOKUP) != plays
            or path.count(NO_ANIM) != up or RETRY_GROUP in path or path.count(NEXT) != up):
        raise ValueError(f"{case['name']} unexpected clip lookup or retry")
    if path.count(THREAD) != up or (u32(start, G + 20) != u32(end, G + 20)) != up:
        raise ValueError(f"{case['name']} unexpected recovery draw")
    if (u32(end, MANAGER + 4) != A or u32(end, A + 8) != child
            or u32(end, child) != tables[task] or u32(end, child + 4) != A
            or movement(end) != (bytes(16) if up else MOVEMENT)
            or (up and clip_pair(end, ANIM) != (15, u32(start, BLEND + 0x3C)))
            or u32(end, child + (16 if up else 20)) != anim or u32(end, anim + 36) != child
            or clip_pair(end, anim) != expected):
        raise ValueError(f"{case['name']} unexpected task, animation or movement")
    return linked, tick


def interrupts(image, tables, case, arena):
    """Branch from the same state each time. These are abort requests, not damage rolls."""
    switch = resume(case, arena, 0x14D59A0, EVENT, [30000, A, 0])
    event, = reference(dict(switch, out=[(EVENT, 24)]), image)["out"]
    if event[:4] != words(tables["CEventSwitch2NM"]):
        raise ValueError("unexpected NaturalMotion request")
    damage = words(tables["CEventDamage"])
    # The flag at +0x38 is a deliberate counterfactual. Ordinary contacts
    # in motion_hit queued a damage event with this bit clear.
    cases = ((words(tables["CEventMeleeAction"]), False), (damage, False),
             (damage.ljust(0x38, b"\0") + b"\2", True), (event, True))
    child = u32(arena, A + 8)
    rising = u32(arena, child) == tables["CTaskSimpleGetUp"]
    count = 0
    for (payload, urgent), priority in product(cases, (0, 1, 2)):
        probe = resume(case, arena, ABORT, A, [B, priority, EVENT], {EVENT: payload})
        result = reference(probe, image)
        end, = result["out"]
        allowed = priority == 2 or (priority == 1 and urgent)
        if ((result["eax"] & 255) != allowed
                or bool(u32(end, child + 12) & 2) != allowed
                or bool(u32(end, B + 0x26C) & 1) != (allowed and rising)):
            raise ValueError(f"{case['name']} unexpected abort for priority {priority}, urgent {urgent}")
        count += 1
    return count


def finish(image, tables, case, arena, step):
    """Supply phase and completion externally. Let CE pick successors and free the tasks."""
    def tick(state, phase=None):
        extra = {} if phase is None else {ANIM + 0x4C: floats(phase)}
        result, _ = execute(resume(case, state, TICK, MANAGER, [], extra), image)
        return result["out"][0]

    def complete(state, anim):
        callback, owner = u32(state, anim + 32), u32(state, anim + 36)
        if owner != u32(state, A + 8):
            raise ValueError("unlinked animation callback")
        call = resume(case, state, callback, 0, [anim, owner], {anim + 0x4C: floats(1)})
        return reference(call, image)["out"][0]

    if step:
        half = tick(arena, .5)
        named = tick(half, .5 + 2 ** -24)
        # The named player has -1 IDs. Identify the motion by clip handle and phase.
        motion = u32(named, SECOND + 20)
        if (u32(half, A + 8) != E or u32(named, A + 8) != SECOND
                or u32(named, SECOND) != tables["CTaskSimpleRunNamedAnim"]
                or clip_pair(named, motion) != (0xFFFFFFFF, 0xFFFFFFFF)
                or u32(named, motion + 0x40) != u32(arena, ANIM + 0x40)
                or u32(named, motion + 0x4C) != 0x3F000001
                or u32(named, G + 20) != u32(arena, G + 20) or movement(named) != MOVEMENT):
            raise ValueError("broken mid-step handoff")
        arena = tick(complete(named, motion))
        if clip_pair(arena, ANIM + 0x200) != (15, u32(named, BLEND + 0x3C)):
            raise ValueError("missing return to idle")
    child = u32(arena, A + 8)
    if u32(arena, child) != tables["CTaskSimpleGetUp"]:
        raise ValueError("expected recovery after the animation")
    recovery = u32(arena, child + 16)
    if clip_pair(arena, recovery) != (102, 5) or movement(arena) != bytes(16):
        raise ValueError("unexpected recovery clip")
    # One update consumes the callback, then the manager releases the parent.
    end = tick(tick(complete(arena, recovery)))
    if u32(end, MANAGER + 4) or not (end[F - A] & 128):
        raise ValueError("evasive task not released")
    return u32(end, G + 20)


def check(image):
    tables = {t["class_name"].removeprefix(".?AV").removesuffix("@@"): int(t["vtable_va"], 16)
              for t in ce_cfg.runtime_tables()}
    groups = registry(image)
    unit = 2 ** -16
    counts = Counter()
    for lateral, dive, loaded, gait in product((0., -.3, .3), (0, 1), (True, False), (47, 58)):
        adjacent = None
        for angle, sector, first in ((225. - unit, 0, 175), (225., 4, -1), (225. + unit, 3, 181)):
            case = scene(tables, groups, angle, lateral, dive, loaded, gait)
            before = first + int(lateral < 0) if first != -1 else first
            after = 175 + int(lateral < 0) if sector == 4 and not dive else before
            old = first_tick(image, tables, case, False, sector, before, 137 + dive, loaded)
            new = first_tick(image, tables, case, True, sector, after, 137 + dive, loaded)
            if u32(old[0]["out"][0], G + 20) != u32(new[0]["out"][0], G + 20):
                raise ValueError(f"{case['name']} changed random state during selection")
            stock, wrapped = (pair[1]["out"][0] for pair in (old, new))
            if sector == 0:
                adjacent = stock
            if before != after:
                # The only different inputs versus the valid neighbour are two
                # orientation floats. Compare the rest of the entire arena.
                offset = C + 16 - A
                if wrapped[:offset] != adjacent[:offset] or wrapped[offset + 8:] != adjacent[offset + 8:]:
                    raise ValueError(f"{case['name']} differs from the native sector zero outcome")
            if before == after:
                if old != new:
                    raise ValueError(f"{case['name']} changed a valid choice or dive")
                if not dive and loaded:
                    finish(image, tables, case, stock, True)
                counts["dive" if dive else "adjacent"] += 1
            elif loaded:
                for state in (stock, wrapped):
                    counts["abort requests"] += interrupts(image, tables, case, state)
                late = resume(case, wrapped, TICK, MANAGER, [], {ANIM + 0x4C: floats(.51)})
                named, = execute(late, image)[0]["out"]
                if u32(named, u32(named, A + 8)) != tables["CTaskSimpleRunNamedAnim"]:
                    raise ValueError("missing late step before abort")
                counts["abort requests"] += interrupts(image, tables, case, named)
                # Separate forks: what would another consumer draw before the step ended?
                rolls = [execute(resume(case, state, RAND, 0, []), image)[0]["eax"]
                         for state in (stock, wrapped)]
                normal_end = finish(image, tables, case, stock, False)
                step_end = finish(image, tables, case, wrapped, True)
                if rolls != [6334, 18467] or normal_end != step_end:
                    raise ValueError("expected a delayed recovery draw")
                counts["step"] += 1
            else:
                counts["unavailable"] += 1
            gc.collect()
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    counts = check(ce_jit.read_image(parser.parse_args().pe))
    requests = counts.pop("abort requests")
    print("CE x86 task pairs", sum(counts.values()), dict(counts), "abort requests", requests)
