"""Private CE replay of unarmed hit events and recovery sweeps."""
import argparse
import gc
from itertools import product
import math
from pathlib import Path
import struct
from unittest.mock import patch

import ce_cases
import ce_cfg
import ce_jit
from ce_cases import BASE, DATA, _floats as floats, _words as words
from motion_ce import VECTOR_MASK, vector_mask
from motion_support import matrix


# Only the image and RTTI with hashes checked by ce_jit and ce_cfg. Positions,
# collision geometry, joint poses and actor state are invented for this test.
(ATTR, ATTACKER, TASK, FRAG, TYPE, INSTANCE, METHODS, STRIKE, THREAD, CLIP,
 LIMBS, BOUNDS, SHAPES, TODAY, BEFORE, CHILDREN, SKELETON, SKIN, TAGS, ROOT,
 CAPSULES, SWEEPS, NEW, OLD, POINTERS, BOXES, LEVEL, BODY, TARGET, SPHERES,
 MODEL, INDEX, GROUP) = (DATA + 0x2000 * i for i in range(33))
DISPATCH = DATA + 0x70000
SERVICES, IDS, SLOTS, AI, BRAIN, POOL, FREE, EVENTS, MATERIAL, MARKS, PLAYER = (
    DISPATCH + i * 0x1000 for i in (1, 2, 6, 8, 10, 12, 13, 16, 24, 26, 30))
COLLISIONS = BASE + 0x8D3680
CONTACT = BASE + 0x8D5A30
FOLEY = (BASE + 0x57D390, BASE + 0x57D5C0)
FIRST, NEXT = BASE + 0x3379A0, BASE + 0x337A00
LOCK, ALLOC = BASE + 0x3C10, BASE + 0x2C9A0
WORLD, SHAPE, BOX = BASE + 0x6535E0, BASE + 0x33B7D0, BASE + 0x375C00
OBJECT = BASE + 0x6586D0
GJK = BASE + 0x409040
EPSILON = BASE + 0x174A9A0


def read(cpu, address):
    return int.from_bytes(cpu.mem_read(address, 4), "little")


def environment(cpu, regs):
    """Provide Win32 thread storage. Catch null reads even on the mapped FS page."""
    import unicorn

    def valid(machine, kind, address, size, value, data):
        ip = machine.reg_read(regs.UC_X86_REG_EIP)
        if address not in (0, 44) or size != 4 or bytes(machine.mem_read(ip, 1)) != b"\x64":
            raise ValueError(f"unexpected low address {address:#x} at {ip:#x}")

    cpu.mem_map(0, 4096, unicorn.UC_PROT_READ | unicorn.UC_PROT_WRITE)
    cpu.mem_write(0, words(0xFFFFFFFF))
    cpu.mem_write(44, words(THREAD))
    cpu.mem_write(THREAD, words(THREAD + 128))
    cpu.mem_write(THREAD + 136, words(THREAD + 256))
    cpu.mem_write(THREAD + 256, words(METHODS))
    cpu.mem_write(THREAD + 160, words(DATA + 0x55000))
    cpu.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE,
                 valid, begin=0, end=4095)


def collect(records, cpu, pc, regs, mem, pending, entry, reply):
    """Snapshot one outer geometry call on the synthetic arena, in memory."""
    if pending and pc == pending[0]:
        _, case = pending
        actual = [bytes(cpu.mem_read(k, size)) for k, size in case["out"]]
        value = cpu.reg_read(regs.UC_X86_REG_EAX) & 255 if entry == SHAPE else None
        records.append((case, actual, value))
        pending.clear()
    if pc != entry or pending:
        return
    sp = cpu.reg_read(regs.UC_X86_REG_ESP)
    ctx = cpu.reg_read(regs.UC_X86_REG_ECX)
    args = [read(cpu, sp + 4), read(cpu, sp + 8)]
    if entry == GJK:
        out = [(ctx, 48), (read(cpu, args[1] + 4), 0x4A4)]
    else:
        if args not in ([SPHERES, BODY], [GROUP, BODY]):
            raise ValueError("unexpected sweep shape")
        out = [(ctx, 0x9C0), (reply, 128)]
    if not all(DATA <= k <= DATA + 0x100000 - n for k, n in out):
        raise ValueError("unexpected contact buffer")
    snapshot = {DATA: bytes(cpu.mem_read(DATA, 0x100000)),
                EPSILON: mem[EPSILON], VECTOR_MASK: mem[VECTOR_MASK]}
    pending.extend([read(cpu, sp), dict(name=f"sweep/{len(records)}", va=pc,
                    ecx=ctx, args=args, mem=snapshot, out=out)])


def run(image, fn, owner, args, mem, out, capture=None, *, order=(0,), observe=None):
    """Only substitute the allocator, uncontended lock and level candidate list."""
    from unicorn import x86_const as regs
    pending = []
    entry, reply = (SHAPE, args[4]) if fn in (WORLD, OBJECT) else (GJK, None)
    contacts, allocations, candidates = [], [], []
    remaining = iter(())

    def boundary(cpu, pc, size, data):
        nonlocal remaining
        if observe is not None:
            observe(cpu, pc, regs)
        if pc == fn and fn in (COLLISIONS, OBJECT, BOX, BASE + 0x400320):
            environment(cpu, regs)
        if capture is not None and (pc == entry or (pending and pc == pending[0])):
            collect(capture, cpu, pc, regs, mem, pending, entry, reply)
        if pc not in (FIRST, NEXT, LOCK, ALLOC, CONTACT):
            return
        sp = cpu.reg_read(regs.UC_X86_REG_ESP)
        if pc == CONTACT:
            actor, other, hit, known, pair = struct.unpack("<5I", cpu.mem_read(sp + 4, 20))
            if (actor, other) != (ATTACKER, TARGET) or read(cpu, hit) != BODY:
                raise ValueError("unexpected participant")
            contacts.append((read(cpu, hit + 0x52) & 65535, known & 255, pair & 255))
            return
        if pc == ALLOC:
            size = read(cpu, sp + 4)
            if fn == BOX and not allocations and 0 < size <= 1024:
                value, pop = owner + 2048, 12
            elif fn == BASE + 0x400320 and len(allocations) < 7 and size <= 32:
                value, pop = DISPATCH + 1024 + 32 * len(allocations), 12
            else:
                raise ValueError("unexpected collision allocation")
            allocations.append(value)
        elif pc == LOCK:
            flag = read(cpu, sp + 4)
            if read(cpu, flag):
                raise ValueError("unexpected contended lock")
            cpu.mem_write(flag, words(1))
            value, pop = 0, 0
        else:
            if cpu.reg_read(regs.UC_X86_REG_ECX) != LEVEL:
                raise ValueError("unexpected level query")
            if pc == FIRST:
                remaining = iter(order)
            candidates.append(pc)
            value, pop = next(remaining, 65535), 4
        cpu.reg_write(regs.UC_X86_REG_EAX, value)
        cpu.reg_write(regs.UC_X86_REG_EIP, read(cpu, sp))
        cpu.reg_write(regs.UC_X86_REG_ESP, sp + 4 + pop)

    case = dict(name="hit", va=fn, ecx=owner, args=args, mem={METHODS + 8: words(ALLOC), **mem}, out=out)
    # This CE call needs more than the default 2 KiB below the simulated ESP.
    with patch.object(ce_cases, "ESP", DATA + 0x100800):
        result = ce_cases.reference(case, image, instruction_hook=boundary)
    if fn == BASE + 0x400320 and len(allocations) != 7:
        raise ValueError("incomplete dispatcher")
    if fn == BOX and len(allocations) != 1:
        raise ValueError("missing box data")
    if pending:
        raise ValueError("unfinished narrow phase")
    return result, contacts, candidates


def fixture(image):
    tables = ce_cfg.runtime_tables()

    def table(name):
        return int(next(t["vtable_va"] for t in tables if t["class_name"] == name), 16)

    def construct(fn, address, size, args=()):
        result, _, _ = run(image, BASE + fn, address, args, {}, [(address, size)])
        return result["out"][0]

    def sphere(radius):
        return construct(0x381D20, SPHERES, 160, struct.unpack("<I", floats(radius)))

    # Let the original constructors fill shape margins, support points and
    # dispatcher slots. The CE process also runs an initializer for GJK.
    capsule = construct(0x38C4B0, CAPSULES, 224)
    sphere_target = sphere(.08)
    ped = words(table(".?AVCPed@@"))
    composite = words(table(".?AVphBoundComposite@rage@@"), 12) + floats(1)
    mem = {
        **vector_mask(image), EPSILON: construct(0xA622D0, EPSILON, 12),
        DISPATCH: construct(0x400320, DISPATCH, 1280),
        BASE + 0x14B99AC: words(SERVICES),
        SERVICES + 16: words(DISPATCH), BASE + 0xEB9C78: words(LEVEL),
        LEVEL + 0x70: words(INDEX), INDEX: words(0x1FFF0000, BODY | 1),
        # Synthetic AI and the event pool. Leave the two audio paths silent.
        BASE + 0xD5F848: words(IDS), IDS + 0x28A0: words(SLOTS),
        BASE + 0x12669C8: words(POOL), POOL: words(EVENTS, FREE, 32, 512, 31, 0),
        FREE: bytes([128] * 32), BASE + 0xDF7060: words(1),
        BASE + 0xC36F14: words(0), BASE + 0xDA8808: words(PLAYER),
        BASE + 0xE95CD8: words(ATTR), ATTR + 0xF4: floats(1),
        BASE + 0x14B8968: words(MATERIAL), MATERIAL: words(METHODS + 0x400),
        MATERIAL + 0x14: words(MATERIAL + 256),
        METHODS + 0x414: words(BASE + 0x8F2BC0), METHODS + 0x434: words(BASE + 0x8F2BF0),
        # Run the native group initializer. No mission/relationship rules supplied.
        BASE + 0x127E3B4: words(DATA + 0xA0000), BASE + 0x127E310: struct.pack("<H", 1) * 54,
        DATA + 0xA0004: construct(0x547D50, DATA + 0xA0004, 0x8FC) * 57,
        # A player with two moving bounds and a live, single-channel result.
        TASK + 0x14: words(STRIKE), TASK + 0x21: bytes([1]), TASK + 0x24: words(CLIP),
        CLIP + 0x40: words(1, 1), STRIKE + 0x80: floats(15), STRIKE + 0x88: floats(.5),
        STRIKE + 0xC4: words(1, 1232) + floats(.05) + words(1, 1225) + floats(.06),
        ATTACKER: ped, ATTACKER + 0x7B4: words(FRAG), ATTACKER + 0x100: words(SKIN),
        ATTACKER + 0x20: words(ROOT), ROOT: matrix(0, 0, 0), ATTACKER + 0x28: words(192),
        ATTACKER + 0x219: bytes([1]), ATTACKER + 0x1F0: floats(200),
        ATTACKER + 0x21C: words(MARKS + 8192), ATTACKER + 0x224: words(AI),
        AI + 0x40: words(ATTACKER), AI + 0x88: words(ATTACKER),
        BRAIN + 0x88: words(TARGET), FRAG: words(METHODS + 512),
        METHODS + 0x2E0: words(BASE + 0x1FB8B0), FRAG + 4: words(INSTANCE),
        FRAG + 16: matrix(0, 0, 0), FRAG + 0x64: words(FRAG + 1024),
        FRAG + 0x560: words(SKIN), FRAG + 0x6C: words(TYPE),
        INSTANCE + 12: words(BOUNDS), SKIN + 4: words(SKELETON),
        SKELETON + 0x1C: words(2, TAGS, 2), TAGS: struct.pack("<4H", 1225, 1, 1232, 0),
        TYPE + 0x1F3: bytes([2]), TYPE + 0xD4: words(CHILDREN),
        CHILDREN: words(CHILDREN + 32, CHILDREN + 64), CHILDREN + 78: words(1),
        BOUNDS: composite, BOUNDS + 0x80: words(LIMBS, TODAY, BEFORE, BOUNDS + 512, 0x20002),
        LIMBS: words(SHAPES, SHAPES + 256), SHAPES: sphere(.03), SHAPES + 256: sphere(.035),
        SHAPES + 0x90: words(22), SHAPES + 0x190: words(23),
        # Empty reusable capsule pool for CE to fill.
        BASE + 0x131C93C: words(SWEEPS), SWEEPS: composite,
        SWEEPS + 0x80: words(POINTERS, NEW, OLD, BOXES, 16),
        # Two spherical parts on the same target.
        BODY + 4: words(MODEL, 0x400000, TARGET), BODY + 0x10: matrix(.85, 0, 1.4),
        MODEL + 12: words(GROUP), TARGET: ped, TARGET + 0x28: words(192),
        TARGET + 0x1F0: floats(200), TARGET + 0x20: words(TARGET + 4096),
        TARGET + 4096: matrix(.85, 0, 1.4), TARGET + 0x21C: words(MARKS),
        TARGET + 0x224: words(BRAIN), BRAIN + 0x40: words(TARGET), GROUP: composite,
        GROUP + 16: floats(.6, .6, .6, 0, -.6, -.6, -.6, 0, 0, 0, 0, 0),
        GROUP + 0x80: words(GROUP + 512, GROUP + 1024, GROUP + 1280, GROUP + 1536, 0x20002),
        GROUP + 512: words(SPHERES, SPHERES + 256),
    }
    if not all(0 < x < 1.e-5 for x in struct.unpack("<3f", mem[EPSILON])):
        raise ValueError("unexpected GJK tolerance")
    for i in range(2):
        mem[SPHERES + i * 256] = sphere_target[:0x90] + words(24 + i) + sphere_target[0x94:]
        mem[GROUP + 1536 + i * 32] = sphere_target[32:48] + sphere_target[16:32]
    for i in range(16):
        mem[POINTERS + 4 * i] = words(CAPSULES + i * 256)
        mem[CAPSULES + i * 256] = capsule
    return mem, words(table(".?AVCEventDamage@@"))


def check(image, capture=None):
    base, damage_type = fixture(image)
    totals = [0, 0, 0]

    def step(bits, parts, queued, *, flip=False, mirror=False, carry=None, full=0, extra=None,
             coords=(-.196, .184), skip=False):
        if not totals[0] % 8:
            gc.collect()
        y = -.21 if mirror else .21
        old = matrix(.65, y, 1.4) + matrix(.66, -y, 1.4)
        new = matrix(1, y, 1.4) + matrix(1, -y, 1.4)
        pose = b"".join(matrix(0, dy, 0) for dy in (coords[::-1] if flip else coords))
        state = carry or (bytes(3) + words(full) +
                          b"".join(words(TARGET + 32 + i * 8, i) for i in range(full)))
        mem = {**base, CLIP + 0x74: words(bits), TASK + 0x5D: state, BEFORE: old, TODAY: new,
               GROUP + 1024: pose, GROUP + 1280: pose, **(extra or {})}
        out = [(TASK + 0x5D, 71), (POOL + 20, 4), (EVENTS, 1024),
               (BRAIN + 0x8C, 12), (TARGET + 0x1F0, 4)]
        result, hits, candidates = run(image, COLLISIONS, TASK, [ATTACKER], mem, out, capture)
        task, count, events, queue, health = result["out"]
        expected = [(p, int(skip or (i > 0 and full < 8)), int(skip and p == 0))
                    for i, p in enumerate(parts)]
        if hits != expected:
            raise ValueError(f"unexpected contacts {bits:#x} {hits} vs {expected}")
        if (count != words(queued) or queue[:4] != count or health != floats(200)
                or any(events[i * 512:i * 512 + 4] != damage_type
                       or queue[4 + i * 4:8 + i * 4] != words(EVENTS + i * 512)
                       for i in range(queued))):
            raise ValueError("unexpected damage queue or premature health write")
        if (any(result["path"].count(pc) != queued for pc in FOLEY)
                or candidates != [FIRST, NEXT] * (len(candidates) // 2)
                or (hits and not candidates)):
            raise ValueError("unexpected audio calls or missing level query")
        totals[0] += 1
        totals[1] += len(hits)
        totals[2] += queued
        return task

    for mirror, flip in product((False, True), repeat=2):
        second = int(mirror != flip)
        step(512, [1 - second], 1, mirror=mirror, flip=flip)
        step(1024, [second], 1, mirror=mirror, flip=flip)
        step(1536, [0, 1], 1, mirror=mirror, flip=flip)
    state = step(0, [], 0)
    state = step(1536, [0, 1], 1, carry=state)
    state = step(0, [0, 1], 0, carry=state, skip=True)
    state = step(1536, [], 0, carry=state)
    step(1536, [0, 1], 0, carry=state, skip=True)
    for off in (0x2C, 0x2D):
        step(1536, [], 0, extra={STRIKE + off: bytes([1])})
    step(1536, [], 0, extra={CLIP + 0x40: words(0)})
    step(1536, [0, 1], 1, extra={STRIKE + 0x80: floats(0)})
    step(512, [1], 1, coords=(-.196, .21 - .129))
    step(512, [], 0, coords=(-.196, .21 - .131))
    for sign in (-1, 1):
        step(512, [1], 1, coords=(-.196, .21 + sign * .001))

    # Turn a forearm around without changing its volume. The fist sweeps
    # across its interior. Neither end is within the contact radius.
    args = struct.unpack("<II", floats(.056, .353))
    rod, = run(image, BASE + 0x38C730, SPHERES, args, {SPHERES: base[CAPSULES]},
               [(SPHERES, 224)])[0]["out"]
    for sign, gap in product((-1, 1), (.105, .107)):
        basis = ((1, 0, 0), (0, 0, sign), (0, -sign, 0))
        pose = matrix(.03, .21 - gap, .02, basis) + matrix(0, -.196, 0)
        extra = {SPHERES: rod, GROUP + 1536: rod[32:48] + rod[16:32],
                 GROUP + 1024: pose, GROUP + 1280: pose}
        step(512, [0] if gap < .106 else [], int(gap < .106), extra=extra)
    # Characterize the existing finite history, not an instruction to deal twice.
    step(1536, [0, 1], 1, full=7)
    step(1536, [0, 1], 2, full=8)
    return totals


def level_box(image, size, address=SPHERES):
    """Use CE to construct the wall and its vertex data on the test arena."""
    dimensions = DATA + 0x42000
    result, _, _ = run(image, BOX, address, [dimensions], {dimensions: floats(*size, 0)},
                       [(address, 3072)])
    if result["eax"] != address:
        raise ValueError("unexpected box constructor")
    return result["out"][0]


def sweep_fixture(image):
    base, _ = fixture(image)
    start, end, hit = DATA + 0x42000, DATA + 0x42100, DATA + 0x42200
    base[hit] = run(image, BASE + 0xC7C10, hit, [], {}, [(hit, 128)])[0]["out"][0]
    return base, start, end, hit


def recovery(image, capture=None):
    """Check the query used by ce_sweep.c. The iterator offers one instance."""
    base, start, end, hit = sweep_fixture(image)
    base.update({ATTACKER + 0x7B0: words(FRAG), MODEL + 12: words(SPHERES),
                 BODY + 16: matrix(-.08, 0, 1.15)})
    count = 0

    def query(a, b, expected, radius=.10, *, moving=1, initial=0):
        nonlocal count
        shape_args = [start, end, struct.unpack("<I", floats(radius))[0], ATTACKER,
                      hit, 0x8E, 0xFFFFFFFF, moving, initial]
        mem = {**base, start: floats(a[0], 0, a[1], 0), end: floats(b[0], 0, b[1], 0)}
        result, _, candidates = run(image, WORLD, 0, shape_args, mem, [(hit, 128)], capture)
        record = result["out"][0]
        if (FIRST not in candidates or (result["eax"] & 255) != expected or
                (struct.unpack_from("<I", record)[0] == BODY) != bool(expected)):
            raise ValueError(f"CE query disagreed for {a} to {b} at radius {radius}")
        count += 1
        return struct.unpack_from("<f", record, 64)[0]

    for shape in (base[SPHERES], level_box(image, (.16, 1.8, 1.8))):
        base[SPHERES] = shape
        for a, b, moving, capsule in ((.3, -.4, 1, 1), (.3, .11, 0, 0),
                                      (.099, .3, 0, 1), (.101, .07, 1, 1),
                                      (.04, .02, 0, 1), (.04, .12, 0, 1),
                                      (-.3, .3, 1, 1)):
            query((a, 1.15), (b, 1.15), moving)
            query((a, 1.15), (b, 1.15), capsule, moving=0)
    # Both bends share the same endpoints and the same widened chord.
    # The static capsule and the extra overlap check see both as occupied.
    a, b = (.11, 1), (.11, 1.2)
    query(a, b, 0, .115)
    query(a, b, 1, .115, moving=0)
    query(a, b, 1, .115, initial=1)
    if not math.isclose(query(a, (.095, 1.1), 1), 2/3, abs_tol=1.e-5):
        raise ValueError("unexpected contact fraction")
    query((.095, 1.1), b, 0)
    query(a, (.125, 1.1), 0)
    query((.125, 1.1), b, 0)
    return count


def object_parts(image, capture=None):
    """Resolve two candidates on one object without asking the level again."""
    base, start, end, hit = sweep_fixture(image)
    obj = next(t for t in ce_cfg.runtime_tables() if t["class_name"] == ".?AVCObject@@")
    base.update({TARGET: words(int(obj["vtable_va"], 16)), TARGET + 0x28: words(256),
                 TARGET + 0x38: words(BODY)})
    count = 0
    for sign, swap in product((-1, 1), (False, True)):
        # Two disjoint 8 cm spheres. Change the index order independently
        # of the approach. At 20 cm the start already overlaps the near one.
        dx = -.12 if swap else .12
        pose = matrix(dx, 0, 0) + matrix(-dx, 0, 0)
        near = int(sign * dx < 0)
        for span, moving, part, depth in ((.34, 1, near, .09/.68),
                                          (.20, 1, 1 - near, .19/.40),
                                          (.20, 0, near, 0.)):
            mem = {**base, GROUP + 1024: pose, GROUP + 1280: pose,
                   start: floats(.85 + sign * span, 0, 1.4, 0),
                   end: floats(.85 - sign * span, 0, 1.4, 0)}
            args = [TARGET, start, end if moving else start,
                    struct.unpack("<I", floats(.05))[0], hit, moving, 1]
            result, _, level = run(image, OBJECT, 0, args, mem, [(hit, 128)], capture)
            record, = result["out"]
            if (level or result["eax"] & 255 != 1 or record[:4] != words(BODY)
                    or struct.unpack_from("<H", record, 0x52)[0] != part
                    or not math.isclose(struct.unpack_from("<f", record, 64)[0], depth, abs_tol=1.e-5)):
                raise ValueError("unexpected local component or contact fraction")
            count += 1
    return count


def replay(root, image, captured):
    """Repeat the real narrow phase alone before comparing the lifted code."""
    import tempfile
    import ce_aot
    import ce_compare
    import ce_geometry
    import ce_promoted
    from motion_ce import build

    if not captured:
        raise ValueError("no limb sweeps")
    records = []
    for case, actual, value in captured:
        result = ce_cases.reference(case, image)
        if result["out"] != actual or (value is not None and (result["eax"] & 255) != value):
            raise ValueError(f"{case['name']} standalone contact does not match the call in context")
        records.append((case, result))
    # Also replay the existing support-point and GJK suite with CE startup.
    # Preserve the original microbenchmarks and their historical baselines.
    globals_ = {key: captured[0][0]["mem"][key] for key in (VECTOR_MASK, EPSILON)}
    changed = vectors = 0
    for case in ce_cases.cases() + ce_geometry.cases():
        if case["va"] not in (GJK, ce_geometry.SUPPORT):
            continue
        if not len(records) % 12:
            gc.collect()
        before = ce_cases.reference(case, image)
        case = dict(case, mem={**globals_, **case["mem"]})
        result = ce_cases.reference(case, image)
        if result["out"] != before["out"]:
            changed += 1
            if case["va"] == GJK:
                vectors += int(result["out"][0][16:28] != before["out"][0][16:28])
        records.append((case, result))
    if not changed or not vectors:
        raise ValueError("missing geometry initialisation control")
    n_world = sum(case["va"] == SHAPE and case["args"][0] == SPHERES for case, _, _ in captured)
    n_local = sum(case["va"] == SHAPE and case["args"][0] == GROUP for case, _, _ in captured)
    n_gjk = len(captured) - n_world - n_local
    if (n_world, n_local, n_gjk) != (34, 12, 33):
        raise ValueError("unexpected number of CE shape calls")
    print("GJK in context", n_gjk, "recovery shapes", n_world, "object shapes", n_local,
          "extra geometry", len(records) - len(captured),
          "changed cases", changed, "changed directions", vectors, flush=True)

    # Only the observed virtual targets may dispatch. Trap paths for other shapes.
    virtual = (0x408CA0, 0x416C40, 0x4006E0, 0x381D00, 0x375AE0)
    unused = "L_010CEA40 L_010CEB30 L_0112C940 L_011A80C0 L_011A9650 L_00D965B0".split()
    unused += """L_01004C10 L_01005470 L_010C2B20 L_010C3770 L_010C37C0
                 L_010F7020 L_010F7640 L_010F76A0 L_010FC990 L_010FDA30 L_01105B20 L_0111EBA0
                 L_01139400 L_01139F50 L_0178B950 gta4_crt_native_memmove""".split()
    with tempfile.TemporaryDirectory(prefix="ce-strike-") as work:
        lib = build(root, Path(work), image, records, virtual=virtual, unused=unused)
        for i, (case, expected) in enumerate(records):
            if not i % 12:
                gc.collect()
            got = ce_aot.run(case, image, lib, probe=True)
            ce_compare.validate(case["name"], expected, got)
            ce_promoted.verify_writes(case["name"], got["trace"])
    print("PASS emulated ARM64 narrow phase and geometry", len(records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    parser.add_argument("--lift", type=Path, help="optionally compare trusted ARM64 geometry")
    args = parser.parse_args()
    image = ce_jit.read_image(args.pe)
    captured = [] if args.lift else None
    calls, contacts, events = check(image, captured)
    print(f"PASS CE x86: {calls} steps, {contacts} contacts, {events} queued damage events")
    print("PASS CE x86 recovery queries", recovery(image, captured), flush=True)
    print("PASS CE x86 single-object queries", object_parts(image, captured), flush=True)
    if args.lift:
        replay(args.lift.resolve(strict=True), image, captured)
