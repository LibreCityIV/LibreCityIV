"""Optional PC CE comparison. Synthetic combatants and event channels in Unicorn."""
import argparse
from collections import Counter
import gc
from itertools import product
import math
from pathlib import Path
import struct
import subprocess
import tempfile

import ce
import ce_aot
from ce_cases import BASE, DATA, _floats as floats, _words as words, reference
import ce_compare
import ce_jit
import ce_promoted
import ce_toolchain
import lift
import port_codegen


# RVAs apply only after ce_jit checks the owner's executable. Never run these
# tests in the game. A direct call only answers the individual predicate.
SPECIAL, POSITION, WINDOW = 0x8D4750, 0x99FC70, 0x99DD70
VECTOR_MASK = BASE + 0x13AD148
MOVE_QUEUE, ADD_PUSH = BASE + 0x131BFB0, 0x354BB0
ADVANCE, UNION, COUNT, FIRST = 0x863030, 0x862360, 0x861EE0, 0x8620A0
A, B, C, D, E, F, G, H, I, J = (DATA + 0x2000 * i for i in range(10))
# Invented vtables in the test arena, with just the slots exercised here.
# An unexpected virtual call sees a null slot on both architectures.
PED, ANIM_PLAYER, MELEE_TASK, RAW_INT, PLAYER, MOVE_BLEND, COLLIDER = (
    DATA + 0x18000 + 0x200 * i for i in range(7))
METHODS = {PED + 40 * 4: 0x1D4FC0, PED + 0x128: 0x16D0, ANIM_PLAYER + 2 * 4: 0x8624F0,
           MELEE_TASK + 3 * 4: 0xC4010, RAW_INT + 5 * 4: 0x29B070,
           PLAYER + 0x12C: 0x62B3A0, MOVE_BLEND + 0x4C: 0x8BFD80,
           COLLIDER + 0x70: ADD_PUSH}


def sample(rva, name, this, args, mem, out=()):
    tables = {addr: words(BASE + method) for addr, method in METHODS.items()}
    return dict(name=name, va=BASE + rva, ecx=this, args=args, mem={**tables, **mem}, out=out)


def vector_mask(image):
    """CE math startup writes the selection mask. A fresh PE maps it as zero."""
    pattern, = reference(sample(0xA5BF20, "math", 0, [], {}, [(VECTOR_MASK, 4)]), image)["out"]
    if pattern != words(0xFFFFFFFF):
        raise ValueError("unexpected vector initialisation")
    return {VECTOR_MASK: pattern}


def commands(image):
    # Ask CE to initialise both command tags. No copied numeric IDs.
    setup, tags = {}, []
    for init, slot in ((0xA6C2D0, 0x131C9D8), (0xA6C310, 0x131C9EC)):
        ref = reference(sample(init, "tag", 0, [], {}, [(BASE + slot, 4)]), image)
        if not ref["eax"] or ref["out"] != [words(ref["eax"])]:
            raise ValueError("unexpected command initialisation")
        tags.append(ref["eax"])
        setup[BASE + slot] = ref["out"][0]
    if tags[0] == tags[1]:
        raise ValueError("ambiguous command")
    states = ("live", "consumed", "lost", "unlinked", "other type")
    for mode, token in zip(("opponent", "own", "none"), [*tags, 0]):
        for state in states:
            for flags in (0, 1, 0x5B, 0xCC, 0xFF):
                used = state == "consumed"
                name = f"command/{mode}/{state}/{flags}"
                mem = {**setup, A + 0x28: words(192), B + 0x28: words(0 if state == "other type" else 192),
                       A + 0x224: words(E), B + 0x224: words(F), C: words(MELEE_TASK), D: words(MELEE_TASK),
                       E + 0x44: words(C), F + 0x44: words(0 if state == "unlinked" else D),
                       C + 0x5D: bytes([used, flags]), D + 0x5D: bytes([0, flags])}
                case = sample(SPECIAL, name, C, [A, 0 if state == "lost" else B, token], mem,
                              [(C + 0x5D, 2), (D + 0x5D, 2)])
                own = flags & ~1 if mode == "own" and not used else flags
                other = flags & ~1 if mode == "opponent" and state == "live" else flags
                yield case, [bytes([used or bool(token), own]), bytes([0, other])]


def pose(z, height, *, bone=None, own=None, cache="empty", origin=0., x=0., y=1.1, angle=0.):
    def matrix(px, py, dz, yaw=0.):
        c, s = math.cos(yaw), math.sin(yaw)
        return floats(c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, px, py, origin + dz, 1)

    name = f"position/{origin}/{height}/{z}/{bone}/{own}/{cache}/{x}/{y}/{angle}"
    mem = {A: words(PED), B: words(PED), A + 0x28: words(192), B + 0x28: words(192),
           A + 0x20: words(C), B + 0x20: words(D), C: matrix(0, 0, 0, angle), D: matrix(x, y, z),
           E: floats(-height, height, 0, 1.45, -math.pi / 2, math.pi / 2)}
    for ped, data, px, py, offset in ((A, G, 0, 0, own), (B, H, x, y, bone)):
        if offset is not None:
            # One valid tag -> one synthetic world matrix. All other slots are empty.
            desc, tags, mat = data + 256, data + 512, data + 768
            mem.update({ped + 0x100: words(data), data + 4: words(desc), data + 0x14: words(mat),
                        desc + 0x1C: words(2, tags, 1), tags: words(0x4B2), mat: matrix(px, py, offset)})
    if cache == "primed":  # Straight ahead, no skeleton or world offset.
        mem[F] = words(0, 2, 1) + floats(z) + words(1) + floats(y) + words(1) + floats(-0.)
    return sample(POSITION, name, E, [A, B, 2, 0, 0 if cache == "absent" else F], mem, [(F, 32)])


def positions():
    for height in (.15, .30):
        for cache in ("primed", "empty", "absent"):
            for z in (0, .15, .16, -.15, -.16, .299, .30, .31):
                yield pose(z, height, cache=cache), abs(z) <= height
        for z in (0, .16, -.16):
            for own in (None, .17):
                for bone in (None, -.16, -.15, 0, .14, .15, .16, .29, -.31):
                    expected = z if bone is None else bone
                    yield pose(z, height, own=own, bone=bone), (abs(expected) <= height, floats(expected))

        # Nominal decimal boundaries may land on either side of the stored float.
        for origin in (0, 1, 2, 3, 5, 8, 12, 16, 24, 32, 64, 128):
            for sign in (-1, 1):
                for d in (-.001, 0., .001):
                    yield pose(0, height, origin=origin, bone=sign * (height + d)), None if d == 0 else d < 0
    for x, y, yaw, ok in ((.2, 1.1, 0., True), (-.5, 1.15, .12, True), (1.2, 0., 0., True),
                          (1., -.01, 0., False), (-1., 0., 0., True), (0., -1., 0., False),
                          (0., 1.1, math.pi, False)):
        yield pose(0, .15, x=x, y=y, angle=yaw), ok


def selectors():
    # The SDK looks up a resolved clip. A transition can instead take the
    # strongest player on its layer. Preserve the list order for both.
    for left, right in ((0., 0.), (0., .75), (.25, .75), (.5, .5), (1., .5)):
        for clips in ((E, E), (E, F), (F, F)):
            for layer in (2, 3):
                for reverse in (False, True):
                    slots = [(C, clips[0], left, 3), (D, clips[1], right, layer)]
                    if reverse:
                        slots.reverse()
                    mem = {B + 0x1A28: words(slots[0][0]), slots[0][0] + 0x8C: words(slots[1][0])}
                    for node, clip, weight, level in slots:
                        mem.update({node + 4: words(ANIM_PLAYER, 0, level), node + 0x44: words(clip, 1),
                                    node + 0x5C: floats(weight)})
                    first = next((node + 4 for node, clip, _, _ in slots if clip == E), 0)
                    active = ((w, node + 4) for node, _, w, lv in slots if lv == 3 and w > 0)
                    best = max(active, key=lambda pair: pair[0], default=(0., 0))[1]
                    tag = f"selector/{left}/{right}/{clips}/{layer}/{reverse}"
                    yield sample(0x755BE0, tag + "/clip", B, [E], mem), {"eax": first}
                    yield sample(0x755F20, tag + "/layer", B, [3, 0], mem), {"eax": best}


def sectors():
    # A running melee task can ask again after the accepted hit. Probe the
    # front and both sides independently. Adjacent ranges include the seam.
    for y in (.95, 1.35):
        for side in (-1, 1):
            for dx in (-.01, -.0001, -1e-6, -1e-7, 0., 1e-7, 1e-6, .0001, .01):
                # The last bit of the angle is already rounded in PC CE.
                shared = dx == 0 or (y == 1.35 and dx == 1e-7)
                for facing in (0, -1, 1):
                    center = facing * math.pi / 2
                    case = pose(0., 2., x=side * (y + dx), y=y)
                    case["name"] = f"sector/{y}/{side}/{dx}/{facing}"
                    case["mem"][E] = floats(-2, 2, 0, 3, center - math.pi / 4, center + math.pi / 4)
                    yield case, (dx < 0 or shared) if not facing else (facing == -side and dx >= 0)


def clock(t, dt=.03, *, duration=1., override=0x143, required=0x143, task=True, playing=True,
          layer=3, weight=1., target=True, skip=False, phase_step=None, second=None):
    # The task identifies the action. Animation players supply time independently.
    name = f"window/{t}/{dt}/{duration}/{override}/{required}/{task}/{playing}/{layer}/{weight}/{target}/{skip}/{phase_step}/{second}"
    mem = {A: words(PED), B: words(PED), A + 0x28: words(192), B + 0x28: words(192),
           B + 0x224: words(D), B + 0x78: words(F), D + 0x2E0: words(E if task else 0),
           E: words(0, 0x1B1, 0, 0), E + 0x1C: words(0x143), F + 0x1A28: words(G if playing else 0),
           C: words(0, required, int(not skip)) + floats(.25, .50) + words(1, 0),
           BASE + 0xD735BC: floats(dt)}

    def track(node, clip, at, delta, strength, channel):
        p = node + 4
        mem.update({p: words(ANIM_PLAYER), p + 8: words(channel), p + 0x30: floats(delta),
                    p + 0x40: words(clip, 1), p + 0x4C: floats(at / duration, 0, 1, strength),
                    clip + 12: floats(duration)})

    track(G, H, t, dt / duration if phase_step is None else phase_step, weight, layer)
    if second:
        mem[G + 0x8C] = words(I)
        at, strength, channel = second
        track(I, J, at, dt / duration, strength, channel)
    return sample(WINDOW, name, C, [A, override, B if target else 0, 0, 0], mem)


def windows():
    for t in (0., .21, .22, .23, .25, .26, .49, .50, .55):
        yield clock(t), .23 <= t < .5
    for ok, control in ((True, {}), (False, dict(override=24)), (False, dict(target=False)),
                        (False, dict(task=False)), (False, dict(layer=4)), (False, dict(playing=False)),
                        (False, dict(weight=0)), (True, dict(weight=.01)), (True, dict(weight=.2)),
                        (True, dict(skip=True, task=False))):
        yield clock(.31, **control), ok
    for dt in (0., 1 / 60, 1 / 30):
        for length in (1., 2.):
            for step in (-1., 0., .01, .03, .35):
                ok = dt > .02 if step == -1 else step >= .03
                yield clock(.23, dt, duration=length, phase_step=step), ok
    for t, other in ((.21, .32), (.32, .21)):
        for weight in (.25, .5, .75):
            for layer in (3, 4):
                first = weight <= .5 or layer != 3
                yield clock(t, weight=.5, second=(other, weight, layer)), (t if first else other) == .32
    for t in (0., .23, .26, .45, .5):
        for required in (0x143, 0x144):
            yield clock(t, override=0, required=required), required == 0x143 and t in (.23, .26, .45)
    for length in (.5, 1., 2.):
        for t in (.21, .26, .49, .50):
            for dt in (1 / 30, 1 / 60):
                yield clock(t, dt, duration=length, override=0), t in (.26, .49)


PRESS_TIME = 0x649C00


def presses():
    # The edge belongs to two neighboring samples. Which timestamp decides
    # expiry? Use an invented ring and the game's own control predicate.
    for command, binding in ((1, 59), (2, 60), (6, 63)):
        rule = words(1, command, 5) + floats(0, 0, .2)
        for previous in (8, 16, 33, 50, 66):
            for age in (0, 200 - previous, 201 - previous, 200):
                history = bytearray(64 * 8)
                # Cross the end of the ring between the two edge samples.
                history[-8:] = words(0, 1000 - previous)
                history[:8] = words(255, 1000)
                if age:
                    history[8:16] = words(0, 1000 + age)
                pair = bytes([0, 255] if age else [255, 0])
                control = A + 0x2698 + 16 * binding
                memory = {C: rule, control + 6: pair + words(int(bool(age)), D),
                          D: bytes(history)}
                label = f"press/{command}/{previous}/{age}"
                valid = age + previous <= 200
                yield sample(0x99D6A0, label, C, [A, 0, 0], memory), valid
                query = sample(PRESS_TIME, label + "/stamp", control, [200, E, 128, 255], memory, [(E, 4)])
                yield query, (valid, words(1000 - previous if valid else 0))


def event_channel(sequence):
    return {A: words(ANIM_PLAYER), A + 0x40: words(B, 1), B + 12: floats(1), B + 32: words(C, 1),
            C: words(D), D: words(128, 31, E, 1), E: words(F), F + 4: words(G),
            G: words(RAW_INT, 0, H, 31), H: words(0, *sequence, *([0] * (30 - len(sequence))))}


def events():
    """Compare native queries on a synthetic 31-sample channel."""
    x, y = 0x100, 0x200
    # Name, consecutive samples, lower and upper phases, update, inclusive,
    # (count, first sample index) for X and for either X or Y.
    pairs = [
        ("xy", [x, y], 0, .165, x | y, x | y, (1, 1), (2, 1)),
        ("yx", [y, x], 0, .165, x | y, x | y, (1, 2), (2, 1)),
        ("xx", [x, x], 0, .165, x, x, (2, 1), (2, 1)),
        ("together", [x | y], 0, .165, x | y, x | y, (1, 1), (1, 1)),
        ("repeat", [x, x, y, x], 0, .165, x | y, x | y, (3, 1), (4, 1)),
        ("other", [y, 0x400, 0x800], 0, .165, 0xE00, 0xE00, (0, 0), (1, 1)),
        ("empty", [], 0, .165, 0, 0, (0, 0), (0, 0)),
        ("before", [x], 0, .02, 0, 0, (0, 0), (0, 0)),
        ("held", [x], 1/30, 1/30, 0, x, (1, 1), (1, 1)),
        ("left edge", [x, y], 1/30, 2/30, y, x | y, (1, 1), (2, 1)),
        ("partial", [x, y], .034, .068, y, y, (0, 0), (1, 2)),
        ("backwards", [x, y], .11, .10, 0, 0, (0, 0), (0, 0)),
    ]
    for name, sequence, start, end, update, inclusive, one, either in pairs:
        mem = {**event_channel(sequence), I: floats(-3)}
        span = list(struct.unpack("<II", floats(start, end)))
        label = "events/" + name
        yield sample(ADVANCE, label + "/update", A, span, mem, [(A + 0x74, 4)]), [words(update)]
        yield sample(UNION, label + "/inclusive", A, span, mem), {"eax": inclusive}
        for mask, (count, first) in ((x, one), (x | y, either)):
            prefix = f"{label}/{mask}"
            yield sample(COUNT, prefix + "/count", A, [mask, *span], mem), {"eax": count}
            phase = first / 30 if first else -3
            yield sample(FIRST, prefix + "/first", A, [mask, I, *span], mem, [(I, 4)]), (
                bool(first), floats(phase))

    # A full clip tick replaces the previous mask. Calling ADVANCE alone
    # would accumulate into it. Include a paused tick and a merged pair.
    for (start, dt, expected), weight in product(
            [(0, 1/30, 0x200), (1/30, 1/30, 0x400), (2/30, 1/30, 0),
             (.028, .05, 0x600), (.03, 0, 0), (0, 1/60, 0)], (0., 1.)):
        mem = event_channel([0x200, 0x400])
        mem.update({A: words(ANIM_PLAYER, 1, 3), A + 0x40: words(B, 0x10001), I: words(PED),
                    BASE + 0xD735BC: floats(dt), A + 0x30: floats(-1),
                    A + 0x4C: floats(start, 0, 1, weight, 0, 0), A + 0x74: words(0x8000)})
        label = f"clip_tick/{start}/{dt}/{weight}"
        yield sample(0x863D80, label, A, [I], mem, [(A + 0x74, 4)]), [words(expected)]


# Compare the first argument with four named handlers registered in CE.
# The separate argument selecting the route must remain different.
STEP = 0x5EAFF0
AUDIO = BASE + 0x57C7A0
HEEL_TOE = (("LEFT_HEEL", 0x57C0E0, 0x20, 0), ("LEFT_TOE", 0x57C1C0, 0x80, 2),
            ("RIGHT_HEEL", 0x57E550, 0x40, 1), ("RIGHT_TOE", 0x57E630, 0x100, 3))


def steps(image):
    from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP

    def trace(case, want):
        observed = []

        def observe(cpu, pc, size, data):
            if pc == AUDIO:
                caller = cpu.reg_read(UC_X86_REG_ECX)
                arguments = cpu.mem_read(cpu.reg_read(UC_X86_REG_ESP) + 4, 8)
                observed.append((caller, *struct.unpack("<II", arguments)))

        result = reference(case, image, instruction_hook=observe)
        if observed != [(A + 0x3C0, cue, route) for cue, route in want]:
            raise ValueError(f"{case['name']} unexpected step sequence {observed}")
        return case, result

    # End inside the native audio guard. This tests the dispatch, never
    # claims that a sound, ripple or physical contact was produced.
    silent = {A: words(PED), A + 0x28: words(0x8000C0), A + 0x3C0 + 0x120: words(A)}
    for label, fn, _, cue in HEEL_TOE:
        yield trace(sample(fn, "steps/" + label, 0, [0, A], silent), [(cue, 1)])
    for bits in range(0, 512, 32):
        gc.collect()
        for weight in (0., .5, 1.):
            for pair in (False, True):
                mem = {**silent, A + 0x78: words(B), B + 0x1A28: words(C), E + 12: floats(1)}
                for node, mask, w in [(C, bits, weight)] + ([(D, 0x40, .5)] if pair else []):
                    mem.update({node + 4: words(ANIM_PLAYER, 0x1008600, 0), node + 0x38: floats(w),
                                node + 0x44: words(E, 1), node + 0x5C: floats(w), node + 0x78: words(mask)})
                if pair:
                    mem[C + 0x8C] = words(D)
                name = f"steps/{bits}/{weight}/{pair}"
                active = bits if weight else (0x40 if pair else 0)
                expected = [(cue, 0) for _, _, flag, cue in HEEL_TOE if active & flag]
                yield trace(sample(STEP, name, A, [], mem), expected)


def approaches(image):
    """Distinguish steering the strike from separating two close actors."""
    mask = vector_mask(image)
    # Centre Y, Spine0 Y, incoming forward speed, change per second
    # (enabled and stopped). The test rail is straight and speed limited.
    rows = [(1.4, 1.4, 0., 60, 0), (.75, .650, 0., -60, 0),
            (.75, .649, 0., 0, 0), (.6, .6, 0., -20, -20),
            (.63, .63, -3., 20, 20)]
    for (centre, spine, speed, on, off), active, hz in product(rows, (0, 1), (30, 60, 120)):
        mem = pose(0., .3, bone=0., y=centre)["mem"]
        mem.update(mask)
        # Keep the actor and skeleton centres independent. No clip delta.
        mem[H + 768] = pose(0., .3, bone=0., y=spine)["mem"][H + 768]
        mem.update({I + 0x14: words(J), I + 0x1C: words(B), I + 0x5E: bytes([active]),
                    A + 0xE0: floats(0, speed, .07, 0), A + 0xAA0: floats(0, 0),
                    J + 0x30: words(0, 0), J + 0x58: words(0) + floats(0, 0, 1., 60., 0., 10.),
                    BASE + 0xD735BC: floats(1 / hz)})
        label = f"approach/{centre}/{spine}/{active}/{hz}"
        case = sample(0x8D33E0, label, I, [A, 1], mem, [(A + 0xE0, 12), (A + 0xAA0, 8)])
        result = reference(case, image)
        want = speed + (on if active else off) / hz
        velocity, heading = result["out"]
        observed = struct.unpack("<3f", velocity)
        if heading != floats(0, 0) or not all(abs(x - y) < 1e-6 for x, y in zip(observed, (0, want, .07))):
            raise ValueError(f"{label} expected straight speed {want}, got {observed}, heading {heading!r}")
        yield case, result


def cameras(image):
    """Unarmed lock-on only. Choose the mode before testing its own branch."""
    cam, pad = I, DATA + 0x20000
    mem = pose(0, .15, bone=.17, origin=1.)["mem"]
    # One target joint in the synthetic world. This query uses a different
    # tag from the melee distance check. Use the same slot zero.
    mem.update(vector_mask(image))
    mem.update({H + 512: words(1203), B + 0x29C: words(1 << 24),
                A + 0x224: words(F), F + 0x2E0: words(G), cam + 0x204: words(A),
                cam + 0x140: floats(0, 0, 1, 1), BASE + 0xD7E6E0: words(0), BASE + 0xD60C64: words(0)})
    for other, flag, task, ped, blocked in product((0, B), (0, 1), (431, 432, 433), (0, 192), (0, 1)):
        flags = {G: words(0, task, 0, 0), B + 0x28: words(ped), BASE + 0x131C940: bytes([blocked])}
        name = f"camera_mode/{other}/{flag}/{task}/{ped}/{blocked}"
        mode = 1 if not other else 0 if ped and task == 431 and not (blocked or flag) else 2
        case = sample(0x6252A0, name, cam, [A, other, flag], {**mem, **flags})
        ref = reference(case, image)
        if ref["eax"] != mode:
            raise ValueError(f"{name} expected mode {mode}")
        yield case, ref
    mem[G] = words(0, 431, 0, 0)
    # Identical samples on three candidate axes, no assumption about the
    # physical controller. Measure a fresh start and a nonzero step before
    # clamping. The reference increments at 60 degrees are in radians.
    samples = {0: .015875, 64: .00525, 100: 0., 128: 0., 160: 0., 192: -.005375, 255: -.015875}
    offset, = struct.unpack("<I", floats(.05))
    for rate, stick, fov in product((20, 30, 60, 120), samples, (45., 60.)):
        axes = {pad + at + 4: bytes([0, 0, stick, 0]) for at in (0x27B8, 0x27C8, 0x2C18)}
        control = {**mem, **axes, BASE + 0xD735BC: floats(1 / rate), cam + 0x60: floats(fov)}
        name = f"camera_stick/{rate}/{stick}/{fov}"
        prior = .01 if fov == 45. else 0.
        control[cam + 0x218] = floats(-.1, 0, prior)
        case = sample(0x6248A0, name, cam, [A, B, offset, pad], control, [(cam, 0x300)])
        ref = reference(case, image)
        block, = ref["out"]
        next_fov, = struct.unpack_from("<f", block, 0x60)
        pitch, _, step = struct.unpack_from("<fff", block, 0x218)
        expected = .75 * prior + samples[stick] * fov / 60
        if not (next_fov == (fov + 45) / 2 and abs(pitch + .1 - expected) < 1e-7 and abs(step - expected) < 1e-8):
            raise ValueError(f"{name} unexpected camera update {(next_fov, pitch, step)}")
        yield case, ref
    for rate, fov in product((0, 15, 20, 30, 60), (30., 45., 53.7, 60., 75.)):
        raw, = struct.unpack("<I", floats(fov))
        name = f"camera_zoom/{rate}/{fov}"
        control = {cam + 0x200: words(0), BASE + 0xD735BC: floats(1 / rate if rate else 0.)}
        case = sample(0x628C80, name, cam, [0, 0, raw], control, [(cam + 0x60, 4)])
        ref = reference(case, image)
        if ref["out"] != [floats((fov + 45) / 2)]:
            raise ValueError(f"{name} unexpected zoom")
        yield case, ref


def shoves(image):
    # The carried model matching the phone changes this choice. Neither the
    # weapon slot nor IS_CHAR_ARMED is a substitute. Keep just two model IDs.
    for gait, model, side in product((2, 3, 4), (0, 22, 24), (-1, 0, 1)):
        mem = {A: words(PLAYER), A + 0x20: words(D), A + 0xB80: words(gait),
               A + 0x2C4: words(F if model else 0), A + 0xEAC: words(22), B + 0x20: words(E),
               C + 0x18: words(B), D: floats(1, 0, 0), E + 0x30: floats(side * .32, .45, 0),
               F + 0x2E: struct.pack("<H", model)}
        name = f"shove/{gait}/{model}/{side}"
        case = sample(0x7E5090, name, C, [A], mem)
        clip = 150
        if side:
            clip = (151 if gait == 2 else 153) + (side > 0)
        if model == 22:
            clip = 153 if side <= 0 else 0xFFFFFFFF
        result = reference(case, image)
        if result["eax"] != clip:
            raise ValueError(f"{name} expected {clip}, got {result['eax']}")
        yield case, result

    # Active, before a clip handle exists, versus the completion callback
    # already observed. Priority 2 can interrupt and reset locomotion.
    for gait, priority, done in product((2, 3, 4), (0, 1, 2), (False, True)):
        mem = {A + 0xB80: words(gait), A + 0xA80: words(D), D: words(MOVE_BLEND),
               D + 0x10: floats(gait - 1), D + 0x24: words(A), C + 0x20: bytes([done])}
        name = f"abort/{gait}/{priority}/{done}"
        case = sample(0x7E6B80, name, C, [A, priority, 0], mem, [(A + 0xB80, 4), (D + 0x10, 4)])
        result = reference(case, image)
        state = 1 if not done and priority == 2 else gait
        reset = [words(state), floats(state - 1)]
        if (result["eax"] & 255) != (done or priority == 2) or result["out"] != reset:
            raise ValueError(f"{name} unexpected interrupt or movement")
        yield case, result


def strafes(image):
    # Ask the original queue for its empty state. Feed only the result of
    # dictionary discovery. No pose, player input or animation files here.
    queue = MOVE_QUEUE
    region = (queue, 4 + 9 * 32)
    # The mixer also writes a mode flag, a scalar and the resulting vector.
    outputs = [region, (queue - 0x1A, 1), (queue - 0xC, 4), (queue + 0x128, 8)]
    reset = sample(0x8C2EB0, "queue", queue, [], {}, [region])
    empty, = reference(reset, image)["out"]
    for ways, rate, sector in product((4, 8), (.5, 1., 1.5, 2.), range(16)):
        angle = sector * math.pi / 8
        x, y = rate * math.sin(angle), rate * math.cos(angle)
        flags = 0xA0 if ways == 4 else 0xE0
        mem = {A: words(MOVE_BLEND) + floats(x, y, x, y), A + 0x24: words(B), A + 0x3C: words(58),
               A + 0x48: words(0xFFFFFFFF), A + 0x50: words(2), A + 0x70: floats(3.) + words(1000),
               B: words(PED), B + 0x78: words(C), B + 0xA80: words(A), D + 4: words(0xFFFFFFFF),
               D + 0x378: words(flags), BASE + 0xD735B4: words(1300), BASE + 0xD735BC: floats(1 / 30),
               queue: empty}
        name = f"strafe/{ways}/{rate}/{sector}"
        case = sample(0x8C2830, name, A, [D], mem, outputs)
        result = reference(case, image)
        buf = result["out"][0]
        count, = struct.unpack_from("<I", buf)
        if result["eax"] & 255 or not 1 <= count <= 9:
            raise ValueError(f"{name} missing or invalid requests")
        rows = list(struct.iter_unpack("<i4xf20x", buf[4:4 + 32 * count]))
        # Roundoff can leave one tiny idle contribution at walking speed.
        active = [(i, w) for i, w in rows if w > 1e-6]
        directions = 1 if sector % (16 // ways) == 0 else 2
        expected = directions * (2 if rate == 1.5 else 1) + (rate == .5)
        if (len(active) != expected or len({i for i, _ in active}) != expected
                or not all(i >= 0 and 0 <= w <= 1 for i, w in rows)
                or abs(sum(w for _, w in rows) - 1) > 2e-6):
            raise ValueError(f"{name} unexpected mixture {rows}")
        yield case, result


def turn_pushes(image):
    """CE turn requests, two saved samples and a single-slot physics level."""
    queue = MOVE_QUEUE
    # Each call starts with an independent push, e.g. from another contact.
    # Later processing of the vector by the world is outside this comparison.
    for axis, pending, live in product(((1., 0., 0.), (0., -1., 0.), (.6, .8, 0.)),
                                      (0., .1, -.1), (False, True)):
        previous = last = 0.
        for tick, turn in enumerate((.3, .3, -.15, 0., 0., 0.)):
            rows = {queue + 24 + 32 * i: floats(turn * w)
                    for i, w in enumerate((.25, .125, .125, .5))}
            mem = {**rows, queue: words(4), A + 0x24: words(B), A + 0x60: floats(last, previous),
                   B + 0x20: words(C), C: floats(*axis, 0.), B + 0x38: words(G if live else 0),
                   G + 8: words(0), BASE + 0xEB9C7C: words(D), D + 4: words(D + 0x100),
                   D + 0x126: struct.pack("<H", 1), D + 0x170: words(D + 0x600),
                   D + 0x180: words(D + 0x800),
                   D + 0x800: words(E), E: words(COLLIDER),
                   E + 0x190: floats(pending, 0., 0.)}
            name = f"turn/{axis}/{pending}/{live}/{tick}"
            case = sample(0x8BE990, name, A, [], mem, [(A + 0x60, 8), (E + 0x190, 12)])
            result = reference(case, image)
            history, vector = result["out"]
            increment = .333 * (last - previous) if live else 0.
            # IV suppresses a push along an existing positive projection,
            # even if the new contribution is larger. The transverse part survives.
            x = increment * axis[0]
            y = increment * axis[1]
            x = pending if pending * x > 0 else pending + x
            got = struct.unpack("<5f", history + vector)
            want = turn, last, x, y, 0.
            if result["path"].count(BASE + ADD_PUSH) != int(live) or not all(
                    abs(a - b) < 2e-6 for a, b in zip(got, want)):
                raise ValueError(f"{name} expected {want} observed {got}")
            yield case, result
            previous, last = got[1], got[0]


def check(image):
    nominal = Counter()
    for series in (commands(image), positions(), sectors(), selectors(), windows(), presses(), events()):
        for i, (case, want) in enumerate(series):
            if not i % 12:
                # Bound the lifetime of a previous batch's Unicorn hooks.
                gc.collect()
            result = reference(case, image)
            observed = result["eax"] & 255
            if isinstance(want, list):
                observed = result["out"]
            elif isinstance(want, dict):
                observed = {key: result[key] for key in want}
            elif isinstance(want, tuple):
                slot = result["out"][0]
                observed = observed, slot if case["va"] in (BASE + FIRST, BASE + PRESS_TIME) else slot[12:16]
            elif want is None:
                nominal[observed] += 1
                want = observed
            if observed != want:
                raise ValueError(f"{case['name']} expected {want!r}, observed {observed!r}")
            yield case, result
    if nominal != {0: 20, 1: 28}:
        raise ValueError(f"boundary distribution changed {nominal}")
    yield from approaches(image)
    yield from steps(image)
    for series in (shoves(image), cameras(image), strafes(image), turn_pushes(image)):
        for i, record in enumerate(series):
            if not i % 12:
                gc.collect()
            yield record


# Only the virtual callees exercised by these fixtures are supported.
# Any untested branch out of the selected code must trap, never return success.
VIRTUAL = tuple(METHODS.values())
UNUSED = """
L_01375C00 gta4_native_Matrix34_Set L_0172EC60 L_0172F080 L_017894F9 L_017893AC
L_0172E8B0 L_0172F9F0 L_013BB350 L_00E1FA50 L_00E01A20 L_00F71380
L_01662AB0 L_01662A90 L_016628C0 L_01375CC0 L_00E1F840 L_0172E900 L_0172EF90
L_01352910 L_015F2CD0 L_015F26B0 L_015F2CA0
L_0130B490 L_0130B390 L_012FBCC0 L_01273D50 L_017C9180 L_0130B1E0
L_0178A524 L_017C8FF0 L_01224EB0 L_0130B4F0 L_01220030 L_0132E010
L_017C95C0 L_0123BA00 L_00D9E270 L_012215D0 L_01221150 gta4_native_atStringHash
L_014F4D00 L_014F4E30 L_00E57C10 L_01309A40 L_0130AFE0 L_01215580
L_012ED5C0 L_013808C0
L_012800C0 L_012800F0 L_01280230 L_0172F170 L_0172F230 L_0172F350 L_013D9D40
L_014A26E0 L_0140CEA0 L_0127FE70
L_015F2D40 L_013CB4A0 L_01790EBA L_015F3910 L_015F34A0 L_015F2BC0 L_015F2C80 L_00E29D20
L_014E6170 L_015F2070 L_0172EF20 L_0172EF30
L_014BF940 L_015F2AB0
L_01655590 L_01402DC0 L_014865D0 L_00E0C2E0 L_012869E0 L_014E5C70 L_0164F000
L_00D9E020 L_00D9E040
""".split()


def build(root, work, image, records, *, virtual=VIRTUAL, unused=UNUSED, native=(),
          thread=None, prepare=None, wrappers=()):
    """Keep the original dispatch targets and trap unexercised dependencies."""
    info, _ = lift.checked(root)
    chunks = root / "chunks"
    calls = {case["va"] for case, _ in records}
    for _, result in records:
        calls.update(ce_compare.x86_calls(image, result["path"]))
    if thread is not None:
        # Model only the test thread's storage lookup. Keep the actual CE RNG.
        storage, block = thread
        calls.remove(storage)
    names = {f"{address:08X}" for address in calls}
    blocked = sorted("L_" + x for x in names if "L_" + x in unused)
    missing = sorted(hex(x) for x in virtual if BASE + x not in calls)
    if blocked or missing:
        raise ValueError(f"unexercised virtual targets {missing}, blocked calls reached {blocked}")
    units = port_codegen.locate_leaves(chunks.glob("gta4_chunk_*.c"), dict.fromkeys(names))
    cc = ce_toolchain.toolchain() / ce_toolchain.CC
    flags = ce_toolchain.compile_flags(chunks, "2")
    objects = []
    print("Compiling selected units", info["lowering"], flush=True)
    for path in sorted(set(units.values())):
        obj = work / path.with_suffix(".o").name
        if prepare is not None:
            path = prepare(path, work)
        subprocess.run([cc, *flags, "-c", path, "-o", obj], check=True)
        objects.append(obj)
    for source in native:
        # Some lifted entry points forward to an existing project override.
        path = ce.ROOT / "runtime/native_overrides" / source
        obj = work / path.with_suffix(".o").name
        cpp = [flag for flag in flags if flag != "-std=c11"]
        subprocess.run([cc, *cpp, "-std=c++17", "-fno-exceptions", "-fno-rtti",
                        "-c", path, "-o", obj], check=True)
        objects.append(obj)
    shim = work / "dispatch.c"
    with shim.open("w") as src:
        src.write("""#include "cpu.h"
#include "gta4_lifted_decls.h"
uint8_t *g_gta4_mem_base;
void dispatch_jmp(CPU *c, uint32_t va) { __builtin_trap(); }
void gta4_dispatch_ic_slow(CPU *c, uint32_t va, gta4_ic_slot_t *slot) {
""")
        for rva in virtual:
            src.write(f" if (va == 0x{BASE + rva:08X}) return L_{BASE + rva:08X}(c);\n")
        src.write(" __builtin_trap();\n}\n")
        for symbol in unused:
            src.write(f"void __wrap_{symbol}(CPU *c) {{ __builtin_trap(); }}\n")
        if thread is not None:
            src.write(f"void __wrap_L_{storage:08X}(CPU *c) {{ c->eax={block}u; c->esp+=4; }}\n")
    lib = work / "selected.elf"
    roots = [f"-Wl,-u,L_{addr:08X}" for addr in sorted({case["va"] for case, _ in records})]
    # A different partition can place an unused callee in a selected unit.
    guards = [f"-Wl,--wrap={name}" for name in unused]
    for symbol, source in wrappers:
        guards.append(f"-Wl,--wrap={symbol}")
        objects.append(Path(__file__).resolve().parents[2] / "runtime/motion" / source)
    if thread is not None:
        guards.append(f"-Wl,--wrap=L_{storage:08X}")
    subprocess.run([cc, *flags, "-nostdlib", "-static", "-Wl,--gc-sections", *roots, *guards,
                    f"-Wl,-e,L_{records[0][0]['va']:08X}", *objects, shim, "-o", lib], check=True)
    return lib


def validate_translation(case, expected, actual):
    """Cover writes to the CE image only for byte-compared explicit outputs."""
    ce_compare.validate(case["name"], expected, actual)
    ranges = [(ce_aot.MEM + a, ce_aot.MEM + a + n) for a, n in case["out"] if BASE <= a < DATA]
    trace = actual["trace"]
    if ranges:
        # Keep the existing arena/stack checks for every other access.
        trace = ((pc, op, [(kind, a, n) for kind, a, n in rows
                           if not (kind == "w" and any(lo <= a and a + n <= hi for lo, hi in ranges))])
                 for pc, op, rows in actual["trace"])
    ce_promoted.verify_writes(case["name"], trace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    parser.add_argument("--lift", type=Path, help="optionally compare a trusted, complete translation")
    args = parser.parse_args()
    image = ce_jit.read_image(args.pe)
    records = list(check(image))
    counts = Counter(case["name"].split("/")[0] for case, _ in records)
    print("CE x86", dict(counts), flush=True)
    if args.lift:
        with tempfile.TemporaryDirectory(prefix="ce-motion-") as work:
            lib = build(args.lift.resolve(strict=True), Path(work), image, records)
            symbols = ce_aot._read_elf(lib, lib.stat().st_mtime_ns, lib.stat().st_size, True)[1]
            audio_entry = symbols[f"L_{AUDIO:08X}"][0]
            push_entry = symbols[f"L_{BASE + ADD_PUSH:08X}"][0]
            for i, (case, result) in enumerate(records):
                if not i % 12:
                    gc.collect()
                answer = ce_aot.run(case, image, lib, probe=True)
                validate_translation(case, result, answer)
                if (case["name"].startswith(("strafe/", "turn/"))
                        and result["scratch"] != answer["scratch"]):
                    raise ValueError(f"{case['name']} guest stack changed")
                if (case["name"].startswith("turn/")
                        and result["path"].count(BASE + ADD_PUSH) != answer["path"].count(push_entry)):
                    raise ValueError(f"{case['name']} physics call count changed")
                if case["name"].startswith("steps/"):
                    if (result["path"].count(AUDIO) != answer["path"].count(audio_entry)
                            or result["scratch"] != answer["scratch"]):
                        raise ValueError(f"{case['name']} step calls or guest stack differ")
        print("ARM64 emulated matches", len(records))


if __name__ == "__main__":
    main()
