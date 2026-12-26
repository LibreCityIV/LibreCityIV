"""Private PC-only control. Does the height used for a reply change after leg IK?"""
import argparse
import gc
import math
from pathlib import Path
import struct

from ce_cases import BASE, DATA, ESP, _floats as floats, _words as words, reference
import ce_jit
import motion_ce as duel


# All actor, model, skeleton and collision data live in the Unicorn arena.
PED, TASK, RIG, SHAPE, MODEL, WORLD, VT, INFO, FLOOR = (DATA + 0x8000 * i for i in range(9))
IK = PED + 0xBB0
IDENTITY = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))


def matrix(x, y, z, basis=IDENTITY):
    return b"".join(floats(*axis, 0) for axis in basis) + floats(x, y, z, 1)


def scene(image):
    # Initialise the vector mask through the original math startup routine.
    mask = BASE + 0x13AD148
    setup = duel.sample(0xA5BF20, "math", 0, [], {}, [(mask, 4)])
    pattern, = reference(setup, image)["out"]
    if pattern != words(0xFFFFFFFF):
        raise ValueError("unexpected vector initialisation")

    # Let the model resolve its own tags against synthetic joint numbers.
    # Both auxiliary model objects already exist. No streaming or allocation.
    keys = struct.unpack_from("<36I", image, 0xC3DAF0)
    if len(set(keys)) != len(keys) or keys[2] != 1202:
        raise ValueError("unexpected joint map")
    tags = b"".join(struct.pack("<HH", tag, slot) for slot, tag in sorted(enumerate(keys), key=lambda p: p[1]))
    mem = {mask: pattern, PED: words(VT), VT + 0xA0: words(BASE + 0x1D4FC0), VT + 0xEC: words(BASE + 0x725190),
           PED + 0x100: words(RIG), RIG + 4: words(INFO), RIG + 0x14: words(WORLD),
           INFO: words(INFO + 0x1000), INFO + 0x10: words(INFO + 0x4000, len(keys)),
           INFO + 0x1C: words(2, INFO + 0x6000, len(keys)), INFO + 0x6000: tags,
           BASE + 0xE95CD8: words(MODEL), MODEL: words(VT + 0x200), VT + 0x238: words(BASE + 0x5DC5D0),
           MODEL + 8: words(SHAPE), SHAPE + 0xB4: words(SHAPE + 0x800), SHAPE + 0x80C: words(INFO),
           MODEL + 0x128: words(INFO + 128, INFO + 256),
           PED + 0x20: words(WORLD + 0x1000), PED + 0x264: words(1 << 29), PED + 0x224: words(TASK),
           TASK + 0x40: words(PED), IK + 0x40: words(PED), BASE + 0xD735B4: words(4000)}
    slots = MODEL + 0x134
    bind = duel.sample(0x8746F0, "model", MODEL, [], mem, [(slots, len(keys))])
    mem[slots], = reference(bind, image)["out"]
    if mem[slots] != bytes(range(len(keys))):
        raise ValueError("unexpected binding")
    return mem


def local(basis, vector):
    return [sum(r * p for r, p in zip(axis, vector)) for axis in basis]


def pose(mem, forward):
    # Simple upright subject with bent knees. Each upper and lower leg
    # spans 43 cm vertically. Rebuild the authored pose on every update.
    root = matrix(0, forward, 1)
    mem[WORLD + 0x1000] = root
    for i in range(36):
        mem[WORLD + 64 * i] = root
    mem[WORLD + 64] = matrix(0, forward, .95)
    c, s = .43 / math.hypot(.43, .086), .086 / math.hypot(.43, .086)
    a, b = .175 / math.hypot(.175, .07), .07 / math.hypot(.175, .07)
    axes = [((0, s, -c), (0, c, s), (1, 0, 0)), ((0, -s, -c), (0, c, -s), (1, 0, 0)),
            ((0, -b, -a), (-1, 0, 0), (0, a, -b)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
    for first, x in ((16, -.108), (20, .108)):
        origin, parent = (0, 0, .95), IDENTITY
        for k, point in enumerate(((x, 0, .95), (x, .086, .52), (x, 0, .09), (x, .175, .02))):
            i = first + k
            offset = local(parent, [p - q for p, q in zip(point, origin)])
            mem[WORLD + 64 * i] = matrix(x, forward + point[1], point[2], axes[k])
            mem[INFO + 0x1000 + 0xE0 * i + 32] = floats(*offset, 0)
            mem[INFO + 0x4000 + 64 * i] = matrix(*offset, basis=[local(parent, r) for r in axes[k]])
            origin, parent = point, axes[k]


def advance(image, template, history, levels, forward=0., hz=60):
    from unicorn import x86_const as x86

    mem = {**template, BASE + 0xD735BC: floats(1 / hz), IK + 0x100: history}
    pose(mem, forward)
    points = []
    first = BASE + 0x89B4E0

    def floor(cpu, pc, size, data):
        # The nested query needs an extra page below the usual test stack.
        if pc == first:
            cpu.mem_map((ESP & ~4095) - 4096, 4096)
        # Model only the two world queries in this in-memory x86 call.
        # Clear path to the ankle. One flat surface under each foot.
        if pc not in (BASE + 0x338880, BASE + 0x338A80):
            return
        sp = cpu.reg_read(x86.UC_X86_REG_ESP)
        count = 8 if pc == BASE + 0x338880 else 11
        ret, *args = struct.unpack(f"<{count + 1}I", cpu.mem_read(sp, (count + 1) * 4))
        if count == 11:
            start, end, size_bits, hit = args[:4]
            x, y, top = struct.unpack("<3f", cpu.mem_read(start, 12))
            bottom, = struct.unpack("<f", cpu.mem_read(end + 8, 4))
            radius, = struct.unpack("<f", words(size_bits))
            z = levels[int(x > 0)]
            if not (0 < radius < .2 and bottom < z + radius < top and sp <= hit <= sp + 2048):
                raise ValueError("unexpected ground request")
            points.append((x, y))
            cpu.mem_write(hit, words(FLOOR))
            cpu.mem_write(hit + 16, floats(x, y, z, 1))
            cpu.mem_write(hit + 32, floats(0, 0, 1, 0))
            cpu.mem_write(hit + 64, floats((top - z - radius) / (top - bottom)))
        cpu.reg_write(x86.UC_X86_REG_EAX, int(count == 11))
        cpu.reg_write(x86.UC_X86_REG_ESP, sp + 4 * (count + 1))
        cpu.reg_write(x86.UC_X86_REG_EIP, ret)

    outputs = [(IK + 0x100, 112)] + [(WORLD + 64 * j, 64) for j in (0, 1, 2, 18, 22)]
    case = dict(name="two legs", va=first, ecx=IK, args=[0], mem=mem, out=outputs)
    state, root, pelvis, spine, left, right = reference(case, image, instruction_hook=floor)["out"]
    if len(points) != 2 or not points[0][0] < 0 < points[1][0] or root != mem[WORLD]:
        raise ValueError("unexpected support selection or root motion")
    return state, points[0][1], [struct.unpack_from("<3f", b, 48) for b in (pelvis, spine, left, right)]


def reply(image, spine, *, cached=False, own=False, height=.15):
    # Feed the measured level to a separate position query. It has no
    # knowledge of tick order or the time at which IV caches the point.
    case = duel.pose(0., height, origin=1., bone=0., own=0. if own else None,
                     cache="primed" if cached else "empty")
    base = duel.G if own else duel.H
    case["mem"][base + 512] = struct.pack("<HH", 1202, 2)
    case["mem"][base + 768 + 128] = matrix(0, 0 if own else 1.1, spine)
    result = reference(case, image)
    actual, = struct.unpack_from("<f", result["out"][0], 12)
    if not math.isclose(actual, 0. if cached or own else spine - 1., abs_tol=1e-6):
        raise ValueError("unexpected reference point")
    return result["eax"] & 255


def check(image):
    template = scene(image)
    # Full starting weights. From here on carry only the native IK state.
    initial = bytes(32) + floats(1, 1, 1, 0, 0, -1) + bytes(56)
    first, y0, _ = advance(image, template, initial, (0., 0.))
    for mm in (5, 9, 11, 20):
        _, y, (_, _, left, _) = advance(image, template, first, (0., 0.), mm / 1000)
        if not (math.isclose(1000 * (y - y0), 0 if mm < 10 else mm, abs_tol=.001)
                and math.isclose(1000 * left[1], mm, abs_tol=.001)):
            raise ValueError(f"{mm} mm, query and ankle no longer separate as expected")
    for levels, change in (((0., 0.), 0.), ((.16, 0.), 0.), ((-.14, 0.), -.14),
                           ((-.16, 0.), -.16), ((0., -.16), -.16), ((.16, .16), .16)):
        history = initial
        for i in range(18):
            if not i % 4:
                gc.collect()
            history, _, (pelvis, spine, left, right) = advance(image, template, history, levels)
        changes = (pelvis[2] - .95, spine[2] - 1., left[2] - .09, right[2] - .09)
        if not all(abs(a - b) < 1e-5 for a, b in zip(changes, (change, change, *levels))):
            raise ValueError(f"{levels}, unexpected pose {changes}")
        fresh = reply(image, spine[2])
        if fresh != (abs(change) <= .15) or not all(reply(image, spine[2], **opt)
                                                    for opt in (dict(own=True), dict(cached=True), dict(height=.30))):
            raise ValueError(f"{levels}, unexpected melee height decision")
        print("Ground mm", tuple(round(1000 * z) for z in levels), "spine mm", round(1000 * changes[1]),
              "fresh reply height accepted", bool(fresh))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", required=True, type=Path)
    check(ce_jit.read_image(parser.parse_args().pe))
