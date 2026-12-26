"""Private PC CE control for a removable part. No game resources or live scene."""
import argparse
import gc
import math
from pathlib import Path
import struct
import tempfile

import ce_aot
from ce_cases import BASE, DATA, _floats as floats, _words as words, reference
import ce_compare
import ce_jit
import ce_promoted
import motion_ce


# In the relocated, digest-checked CE only. Exercise a local segment, not the
# level broadphase. The effect dictionary stays empty. Count lookups, no draws.
IMPACT, DAMAGE, PREPARE, SEGMENT = 0x1F4D20, 0x8C79A0, 0x367840, 0x33A370
LOOKUP, RANDOM = BASE + 0x921730, BASE + 0xD101A0
TAG = 9123
(ENTITY, MODEL, INSTANCE, CACHE, TYPE, GROUPS, ROOT, LEAF, CHILDREN, BASE_PART, TIP,
 HEALTH, MASK, BOUNDS, SHAPES, SPHERE, MATRICES, SKIN, SKEL, BONES, WORLD, V, FX,
 EVENT, RAY, HIT, LINE) = (DATA + 0x2000 * i for i in range(27))
# Synthetic tables for the attributes, skeleton, spheres, compound and inertia.
METHODS = {4: 0x1690, 0x1C: 0x65E0, 0x4E0: 0x1FB8B0, 0x4F0: DAMAGE, 0x84C: 0x382130,
           0x85C: 0x381D00, 0x944: 0x330430, 0xA40: 0x3815D0}
# Other geometry types, drawing, particles and level services must not run.
UNUSED = """
L_00D9E040 L_00DA1EF0 L_00DE93E0 L_00DF6BD0 L_00E0C2E0 L_00E0C350 L_00E1B0B0 L_00F829A0
L_00F83230 L_00F83350 L_00F84050 L_00F8BE30 L_00F8BF20 L_00F8BFE0 L_00F8C040 L_00F8D720
L_00F8DBB0 L_00F96F50 L_00F97150 L_00F97250 L_00F97870 L_00F97BF0 L_00FC11A0 L_01008420
L_010BFE80 L_010BFF30 L_010C2B20 L_010C3770 L_010C37C0 L_010C5AE0 L_010D96B0 L_010EDF40
L_010F6890 L_010F7020 L_010F85D0 L_010F8720 L_010F8840 L_01105180 L_011051D0 L_0111EBA0
L_01178450 L_012E2DE0 L_012E31F0 L_012ECA80 L_012EF340 L_013C0C50 L_013F6DA0 L_0142F2D0
L_0142F410 L_01441A10 L_015A9220 L_015A9920 L_015AA640 L_01789151 L_0178B950 L_017C8FF0
gta4_crt_native_memmove
""".split()


def fixture(removable, tags, spheres):
    # A small sphere outside the root sphere but inside its bounding box.
    # This keeps the broadphase extent fixed and makes the two rays disjoint.
    axes = floats(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    identity = axes + floats(0, 0, 0, 1)
    root = axes + floats(0, 1, 2, 1)
    local = axes + floats(.33, .33, .33, 1)
    together = root + axes + floats(.33, 1.33, 2.33, 1)
    memory = {
        INSTANCE: words(V + 0x400, CACHE + 0x20, 0x400001, ENTITY) + identity,
        INSTANCE + 0x64: words(CACHE, 0, TYPE),
        # Two groups, one physical child per group. No alternate damaged mesh.
        TYPE + 0xC4: words(0xFFFFFFFF), TYPE + 0xD0: words(GROUPS, CHILDREN),
        TYPE + 0xF0: words(BONES + 0x1000), TYPE + 0x1DC: words(SKIN),
        TYPE + 0x1F2: bytes([2, 2, 1, 1, 2]),
        GROUPS: words(ROOT, LEAF), CHILDREN: words(BASE_PART, TIP),
        ROOT + 0x10C: bytes([1, 255, 0, 1, 1, 0, 0, 0]) + floats(100, 5250),
        LEAF + 0x10C: bytes([255, 0, 1, 1, 0, 0, 0, int(removable)]) + floats(100, 5250),
        BASE_PART + 4: floats(5, 5), TIP + 4: floats(1, .5) + bytes([1, 0, 1, 0]),
        CACHE + 0x104: words(HEALTH), CACHE + 0x10C: words(MASK),
        MASK: words(MASK + 16), HEALTH: floats(5250, 5250),
        # The bounds, current pose and local transforms have independent storage.
        CACHE + 0x20: words(V + 0xA00), CACHE + 0x2C: words(BOUNDS),
        CACHE + 0x3C: floats(6), CACHE + 0xE4: words(BOUNDS, INSTANCE),
        CACHE + 0x160: words(SKIN), SKIN + 4: words(SKEL, SKIN + 0x100, SKIN + 0x200),
        SKIN + 0x14: words(MATRICES), SKIN + 0x100: identity,
        SKIN + 0x200: root + bytes(16) + local + bytes(16),
        SKEL: words(BONES, SKEL + 0x200), SKEL + 0x14: words(2),
        SKEL + 0x200: words(0xFFFFFFFF, 0), BONES + 0xF6: struct.pack("<H", TAG),
        BONES + 0x1000: floats(.32, .32, .32, 0, .06, .06, .06, 0),
        MATRICES: together, MATRICES + 0x200: together, MATRICES + 0x300: together,
        # CE computes the radius of the root box in single precision.
        BOUNDS: words(V + 0x900, 12) + floats(.6928203701972961),
        BOUNDS + 0x10: floats(.4, 1.4, 2.4, 0, -.4, .6, 1.6, 0, 0, 1, 2, 0),
        BOUNDS + 0x80: words(SHAPES, MATRICES + 0x200, MATRICES + 0x300,
                              SHAPES + 0x1000, 0x20002),
        SHAPES: words(SPHERE, SPHERE + 0x200),
        # Inert level slot, empty listener, no replay, effect IDs invented.
        BASE + 0x17B6664: words(0), BASE + 0x14B7448: words(WORLD + 0x500),
        WORLD + 0x858: words(BASE + 0x1690), BASE + 0x14B99AC: words(WORLD),
        WORLD + 4: words(WORLD + 0x100), WORLD + 0x126: struct.pack("<H", 2),
        WORLD + 0x170: words(WORLD + 0x300), WORLD + 0x308: words(0x1FFF0000, INSTANCE | 1),
        BASE + 0x14B896C: words(WORLD + 0x100), BASE + 0x14B99B8: words(0),
        BASE + 0xE95CD8: words(MODEL), MODEL + 0x5A: bytes([len(tags), 16]),
        BASE + 0xC3ADE4: words(FX), RANDOM: words(250, 300),
        EVENT: floats(1, 0, 0, 0, .33, 1.27, 2.33, 1), EVENT + 0x38: words(1),
    }
    memory.update({BASE + k: words(0) for k in (0xDF7060, 0xE088B4, 0xB1C040, 0xC37720)})
    memory.update({V + k: words(BASE + method) for k, method in METHODS.items()})
    for i, shape in enumerate(spheres):
        s = SPHERE + 0x200 * i
        memory[s] = words(V + 0x800) + shape[4:0x90] + words(22 + i) + shape[0x94:]
    for i, tag in enumerate(tags):
        slot = FX + 0x100 + i * 0x70
        memory[FX + 4 * i] = words(slot)
        memory[slot] = words(V)
        memory[slot + 0x20] = words(74, 4, tag) + floats(.5) + words(100)
    return memory


def check(image):
    records = []

    def step(name, entry, owner, args, mem, out):
        if not len(records) % 12:
            gc.collect()
        case = dict(name=name, va=BASE + entry, ecx=owner, args=args, mem=mem, out=out)
        result = reference(case, image)
        records.append((case, result))
        return result

    def cast(mem, name, coord, direction, expected):
        lo, hi = (-.5, 2.5) if direction == 1 else (2., -.6)
        line = floats(coord, 1 + lo, 2 + coord, 1, coord, 1 + hi, 2 + coord, 1)
        # Native setup supplies the clip volume. A zeroed volume silently
        # filters hits with three negative or three positive local coordinates.
        query, blank = step(name + "/init", PREPARE, RAY, [LINE, HIT, 1],
                            {LINE: line}, [(RAY, 0xA4), (HIT, 96)])["out"]
        local = {**mem, RAY: query[:0x80] + line + query[0xA0:], HIT: blank,
                 RAY + 0x9A0: words(0xFFFFFFFF, 0xFFFFFFFF)}
        shot = step(name, SEGMENT, RAY, [BOUNDS, INSTANCE], local, [(HIT, 96)])
        hit, = shot["out"]
        index = struct.unpack_from("<H", hit, 0x52)[0] if shot["eax"] else -1
        if index != expected:
            raise ValueError(f"{name} expected component {expected}, got {index}")
        if expected >= 0:
            fraction = struct.unpack_from("<f", hit, 64)[0]
            y = struct.unpack_from("<f", hit, 20)[0]
            if (hit[:4] != words(INSTANCE) or hit[72:76] != words(22 + index)
                    or not 0 <= fraction <= 1 or not math.isclose(1 + lo + fraction * (hi - lo),
                                                                  y, abs_tol=.0001)):
                raise ValueError(f"{name} wrong instance, material or position")

    # A radius and a local box suffice for the line test but omit the
    # convex margin used when the same part receives a melee contact.
    spheres = []
    for radius in (.4, .06):
        args = struct.unpack("<I", floats(radius))
        shape, = step(f"sphere/{radius}", 0x381D20, SPHERE, args, {}, [(SPHERE, 160)])["out"]
        if shape[8:16] != floats(radius, radius):
            raise ValueError("unexpected sphere radius or margin")
        spheres.append(shape)

    for label, removable, tags, hits in (
            ("paired", True, [TAG], [(100, 5250, 0), (2625, 2625, 0),
                                     (2625, 0, 1), (250, 0, 0)]),
            ("solid", False, [TAG], [(5251, 0, 0)]),
            ("other", True, [TAG + 1], [(5250, 0, 0)]),
            ("duplicate", True, [TAG, TAG], [(5250, 0, 2)])):
        mem = fixture(removable, tags, spheres)
        gone = False
        for i in range(len(hits) + 1):
            name = f"{label}/{i}"
            for direction in (1, -1):
                for coord, expect in ((.25, 0), (.314, -1 if gone else 1), (.42, -1)):
                    cast(mem, f"{name}/{direction}/{coord}", coord, direction, expect)
            if i == len(hits):
                break
            amount, remaining, lookups = hits[i]
            state = {**mem, EVENT + 0x34: floats(amount)}
            result = step(name, DAMAGE, INSTANCE, [EVENT, 0], state, [(RANDOM, 8), (DATA, 0x100000)])
            # Carry all object state, including both shapes and bones, to the
            # next contact. The harness also compares the entire arena digest.
            arena = result["out"].pop()
            records[-1][0]["out"].pop()
            mem = {p: b for p, b in state.items() if p < DATA}
            mem.update({RANDOM: result["out"][0], DATA: arena})
            gone = removable and remaining == 0
            tip = struct.unpack_from("<16f", arena, MATRICES + 64 - DATA)
            active = any(v for j, v in enumerate(tip) if j % 4 != 3)
            if (struct.unpack_from("<2f", arena, HEALTH - DATA) != (5250., remaining)
                    or struct.unpack_from("<I", arena, MASK + 16 - DATA)[0] != (2 if gone else 0)
                    or struct.unpack_from("<2I", arena, SHAPES - DATA) !=
                    (SPHERE, 0 if gone else SPHERE + 0x200)
                    or struct.unpack_from("<f", arena, CACHE + 0x3C - DATA)[0] != (5 if gone else 6)
                    or active == gone or result["path"].count(LOOKUP) != lookups):
                raise ValueError(f"{name} unexpected group, bounds, mass, pose or effect")
        print(label, "steps", len(hits), "removed", gone, "lookups", sum(h[2] for h in hits))
    # Damage alone cannot say if a fist's impulse should have reached the
    # part. Exercise the original conversion and the live virtual call.
    # Initial zero and depletion on this blow are distinct states.
    for label, initial, gate, impulse, scale, remaining, removed in (
            ("weak", 150, 100, 56, 1.5, 150, False),
            ("exact gate", 150, 100, 50, 2, 150, False),
            ("strong", 150, 100, 60, 2, 30, False),
            ("depleted", 120, 100, 60, 2, 0, True),
            ("zero", 0, .001, 56, 1.5, 0, False),
            ("fragile", .001, .001, 56, 1.5, -83.999, True)):
        mem = fixture(True, [TAG], spheres)
        mem[LEAF + 0x10C] = mem[LEAF + 0x10C][:8] + floats(gate, initial)
        mem[HEALTH] = floats(5250, initial)
        mem[BASE + 0x17B6664] = words(V + 0xB00)
        mem[V + 0xB1C] = floats(1)  # damage scale before the per-group test
        mem[V + 0xB28] = floats(5000, 0, 5000)
        mem[EVENT] = floats(0, impulse, 0, 0, .33, 1.27, 2.33, 1)
        args = [EVENT, EVENT + 16, 1, int.from_bytes(floats(scale), "little")]
        name = "impact/" + label
        result = step(name, IMPACT, INSTANCE, args, mem,
                      [(HEALTH, 8), (MASK + 16, 4), (CACHE + 0x3C, 4), (RANDOM, 8)])
        health, mask, mass, _ = result["out"]
        if (result["path"].count(BASE + DAMAGE) != 1
                or result["path"].count(LOOKUP) != int(removed)
                or health != floats(5250, remaining) or mask != words(2 if removed else 0)
                or mass != floats(5 if removed else 6)):
            raise ValueError(f"{name} unexpected impulse response")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    parser.add_argument("--lift", type=Path, help="optionally compare a trusted, complete translation")
    args = parser.parse_args()
    image = ce_jit.read_image(args.pe)
    records = check(image)
    print("CE x86", len(records), flush=True)
    if not args.lift:
        return
    with tempfile.TemporaryDirectory(prefix="ce-fragment-") as work:
        lib = motion_ce.build(args.lift.resolve(strict=True), Path(work), image, records,
                              virtual=METHODS.values(), unused=UNUSED,
                              native=("rage_hash_math.cpp", "rage_hotspots_neon.cpp"))
        symbols = ce_aot._read_elf(lib, lib.stat().st_mtime_ns, lib.stat().st_size, True)[1]
        lookup = symbols[f"L_{LOOKUP:08X}"][0]
        for i, (case, expected) in enumerate(records):
            if not i % 12:
                gc.collect()
            got = ce_aot.run(case, image, lib, probe=True)
            ce_compare.validate(case["name"], expected, got)
            if (got["scratch"] != expected["scratch"]
                    or got["path"].count(lookup) != expected["path"].count(LOOKUP)):
                raise ValueError(f"{case['name']} guest stack or lookup count changed")
            # The only additional writes allowed are the eight RNG bytes in
            # the explicit output of DAMAGE, already compared by validate.
            extra = (RANDOM, 8) in case["out"]
            start = ce_aot.MEM + RANDOM
            remaining = ((pc, op, [(kind, a, n) for kind, a, n in rows
                                   if not (extra and start <= a and a + n <= start + 8)])
                         for pc, op, rows in got["trace"])
            ce_promoted.verify_writes(case["name"], remaining)
        print("ARM64 emulated matches", len(records))


if __name__ == "__main__":
    main()
