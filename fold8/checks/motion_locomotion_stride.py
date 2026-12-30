"""CE skinning palette and optional player stop. Artificial rig, no game launch."""
import argparse
import ctypes
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP

import ce_jit
from ce_cases import RETURN
from motion_ce import A, B, C, D, DATA, E, F, G, H, I, J, floats, reference, shoves, words
import motion_edge as edge
import motion_support as legs
from motion_support import matrix

ROOT = Path(__file__).resolve().parents[2]
PED, SKEL, WORLD, BANK, MAT, OUT = A, B, D, E, G, H
SP = DATA + 0x30000


def pose(image, n, bind, width=.4, reach=0., lean=0., both_low=False):
    # No game assets. One free arm, one raised by default, in world space.
    tags = {0x4B2: 2, 0x4B4: 3, 0x4B5: 4, 0x1A4: 5, 0x1A9: 6,
            0x4C8: 7, 0x4C9: 8, 0x4D0: 9, 0x4C1: 10, 0x4C2: 11, 0x4C3: 12}
    parents = [0, 0, 1, 2, 3, 1, 1, 2, 7, 8, 2, 10, 11] + [1]*(n-13)
    points = [(0, 0, 0), (0, 0, .9), (0, 0, 1), (0, 0, 1.48),
              (0, .65*math.sin(lean), 1+.65*math.cos(lean)),
              (-width/2, 0, .1), (width/2, .3, .1), (.3, 0, 1.4),
              (.3+reach/2, -.10, 1.15), (.3+reach, 0, .86), (-.3, 0, 1.4),
              (-.3, .15, 1.18), (-.3, .38, 1.38)]
    if both_low:
        points[10:13] = [(-x, y, z) for x, y, z in points[7:10]]
    world = b"".join(matrix(x+12, y+5, z+3) for x, y, z in points)
    mem = {PED+0x100: words(SKEL), PED+0x20: words(MAT), PED+0x219: b"\1", PED+0x1F0: floats(200),
           SKEL+4: words(C), SKEL+16: words(n, WORLD, BANK), BANK: words(WORLD),
           C: words(0, I, 0, J), I: words(*parents), J: matrix(0, 0, 0)*n,
           C+0x14: words(n), C+0x1C: words(14 if bind else 2, F, len(tags)),
           F: b"".join(struct.pack("<HH", k, v) for k, v in sorted(tags.items())),
           WORLD: world + matrix(12, 5, 3)*(n-13), OUT: words(n),
           SP: words(RETURN, SKEL, int(bind), 1)}
    if bind:
        mem[SKEL+0x24] = words(BANK+16)
        mem[BANK+20] = words(BANK+32)
        mem[BANK+32] = floats(0, 0, .5, 0)*n
    return submit(image, mem, n)


def submit(image, mem, n):
    # The bind-pose path needs room for CE's temporary matrix array.
    def stack(cpu, pc, size, data):
        if pc == 0xDE93E0:
            cpu.reg_write(UC_X86_REG_ESP, SP)

    case = dict(name="stride", ecx=OUT, va=0xDE93E0, args=[], mem=mem, out=[(OUT, 32+48*n)])
    mem[OUT], = reference(case, image, instruction_hook=stack)["out"]
    return mem


def native(work):
    # __real has already run in Unicorn. Verify its output alone is changed.
    lib = work / "stride.so"
    link = "-dynamiclib" if sys.platform == "darwin" else "-shared"
    subprocess.run(["clang", "-O2", "-Wall", "-Wextra", "-Werror", "-fPIC", link,
                    "-DGTA4_STRIDE_PROPS", "-DGTA4_MAC_CITY", "-DGTA4_MAC_DUEL_PROBE",
                    "-I", ROOT / "runtime/core", ROOT / "runtime/motion/ce_stride.c",
                    "-x", "c", "-", "-o", lib], check=True, input=b"""
#include "mem.h"
uint8_t *g_gta4_mem_base;
int gta4_mem_query(uint32_t p, uint32_t *b, uint32_t *n, int *a) {
    *b=0x03000000; *n=0x100000; *a=GTA4_PROT_RW; return p-*b < *n;
}
void __real_L_00DE93E0(CPU *c) { c->ecx=0; c->esp+=16; }
void __wrap_L_00DE93E0(CPU *);
void draw(uint32_t dst, uint32_t sp) {
    CPU c={0}; c.ecx=dst; c.esp=sp; __wrap_L_00DE93E0(&c);
}
void __real_L_01449BC0(CPU *c) { c->esp+=4; }
void __wrap_L_01449BC0(CPU *);
void props(uint32_t sp) {
    CPU c={0}; c.esp=sp; __wrap_L_01449BC0(&c);
}
""")
    dll = ctypes.CDLL(str(lib))
    memory = ctypes.create_string_buffer(DATA+0x100000)
    ctypes.c_void_p.in_dll(dll, "g_gta4_mem_base").value = ctypes.addressof(memory)
    return dll, memory


def sleeves(image, dll, memory, n):
    # Compare against a second CE submission with intact auxiliary bones.
    # Use different bind transforms on wrist, foretwist and upper arm roll.
    def rx(deg, elbow=False):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        if elbow:  # forearm bent 90 degrees about Z
            return (0, 1, 0), (-c, 0, s), (s, 0, c)
        return (1, 0, 0), (0, c, s), (0, -s, c)

    def rig(broken):
        m = pose(image, n, True)
        tags = dict(struct.iter_unpack("<HH", m[F]))
        tags.update({0x4C0: 13, 0x4C7: 14, 0x38A1: 15, 0x39A1: 16, 0x3DF1: 17, 0x3E01: 18})
        m[F] = b"".join(struct.pack("<HH", *item) for item in sorted(tags.items()))
        m[C+0x1C] = words(14, F, len(tags))
        world, bind, parents = map(bytearray, (m[WORLD], m[J], m[I]))
        offsets = bytearray(n*16)
        gap = .016 if n == 80 else .008
        for side, arm in enumerate((10, 7)):
            clav, twist, roll = 13+side, 15+side, 17+side
            for child, parent in ((arm, clav), (twist, arm), (roll, clav)):
                struct.pack_into("<I", parents, 4*child, parent)
            sign = (-1, 1)[side]
            reset = side in broken
            bent = n == 80 or side == 0
            for index, value in (
                    (clav, matrix(12, 5, 4)),
                    (arm, matrix(12, 5, 4, rx(20*sign))),
                    (arm+1, matrix(12.3, 5, 4, rx(0, bent))),
                    (arm+2, matrix(12.3 if bent else 12.56, 5.26 if bent else 5, 4, rx(60*sign, bent))),
                    (twist, matrix(12.3, 5, 4, rx(0) if reset else rx(-15*sign, bent))),
                    (roll, matrix(12, 5+gap if reset else 5, 4, rx(0 if reset else 15*sign)))):
                world[64*index:64*(index+1)] = value
            for index, deg in ((arm+2, -90*sign), (twist, 20*sign)):
                bind[64*index:64*(index+1)] = matrix(0, 0, 0, rx(deg))
            # At reset the actual CE palette must coincide with both parents.
            struct.pack_into("<f", offsets, 16*twist, .3)
            struct.pack_into("<f", offsets, 16*roll+4, gap)
        m[BANK+32] = bytes(offsets)
        m[WORLD], m[J], m[I] = map(bytes, (world, bind, parents))
        return submit(image, m, n)

    def draw(m, change=False):
        for p, data in m.items():
            memory[p:p+len(data)] = data
        before = memory[DATA:DATA+0x100000]
        dll.draw(OUT, SP)
        after = memory[DATA:DATA+0x100000]
        lo, hi = OUT-DATA+32+48*15, OUT-DATA+32+48*19
        if not change:
            assert before == after
            return
        assert before[:lo] == after[:lo] and before[hi:] == after[hi:]
        for i in range(15, 19):
            p = 32+48*i
            expected = struct.unpack_from("<12f", intact[OUT], p)
            seen = struct.unpack_from("<12f", after, OUT-DATA+p)
            assert math.dist(expected, seen) < .00001, (i, expected, seen)
            assert seen != struct.unpack_from("<12f", m[OUT], p)

    intact, bad = rig(()), rig((0, 1))
    dll.gta4_stride_sleeve(0, 0)
    draw(bad)
    dll.gta4_stride_sleeve(PED, 1234)
    draw(bad, True)
    draw(intact)
    for side in (0, 1):
        draw(rig((side,)))
    for p, value in ((SP, 0x016F92BD), (SP+4, SKEL+256), (SP+8, 0), (SP+12, 0),
                     (I+4*16, 0), (C+4, 0), (C+0x14, 81), (C+0x24, n+1),
                     (OUT+32+48*16+12, 0x3D000000),
                     (WORLD+64*16, 0x40000000), (OUT+32+48*18, 0x7FC00000)):
        draw({**bad, p: words(value)})
    dll.gta4_stride_sleeve(0, 0)
    draw(bad)
    print(n, "sleeve reset matches intact CE, isolated arms and unrelated submissions unchanged")


def breaths(image, gait, step):
    """Six seconds moving, six at rest. IV owns the timer, audio and weather are off."""
    clock = []
    frames = round(6000/step)

    def tick(cpu, pc, size, data):
        if pc == 0x137E444:  # Frame complete. Re-enter with the same caller.
            clock.append(bytes(cpu.mem_read(PED+0xB20, 8)))
            if len(clock) == frames:
                cpu.mem_write(PED+0xB80, words(1))
            if len(clock) < 2*frames:
                cpu.reg_write(UC_X86_REG_ECX, PED)
                cpu.reg_write(UC_X86_REG_EIP, 0x137E220)

    mem = {PED: words(0x182BBCC), PED+0x78: words(C), PED+0xB20: floats(0, 4),
           PED+0xB80: words(gait), 0x1B035BC: floats(.001*step),
           0x1B87060: words(1), 0x1B04790: words(0), 0x1F789E4: floats(15)}
    case = dict(va=0x137E220, args=[], name="clock", ecx=PED, mem=mem, out=[])
    reference(case, image, instruction_hook=tick)
    if len(clock) != 2*frames:
        raise ValueError("unexpected breath timer update")
    return clock[frames:]


def vehicle_clips(image):
    """Resolve the actual veh@base registration with CE's own index and hashes."""
    reg = DATA+0x20000
    fields = {0x206D640: words(reg-81*88), reg+56: words(102, 0x19DA838, reg+128, 0x19DA9D0)}
    case = dict(va=0x15FE7E0, name="vehicle", args=[81], ecx=0, mem=fields, out=[(reg+128, 102*8)])
    data, = reference(case, image)["out"]
    lookup = {key: slot for slot, key in struct.iter_unpack("<II", data)}
    for name in ("HEAVY_BRAKE_DS", "HEAVY_BRAKE_PS", "LEAN_RIGHT_DS", "LEAN_LEFT_PS",
                 "SHOCK_LEFT", "SHUNT_DS", "JUMP", "sit_pass"):
        tag = dict(case, va=0xD9BA60, args=[reg, 0], mem={reg: name.encode()+b"\0"}, out=[])
        yield name, lookup[reference(tag, image)["eax"]]


def receive(image, dll, memory):
    """Ask CE to replace one full-weight clip, then update both players."""
    import motion_avoid_task as anim

    hit, jab, recoil = 0x320C2C27, 0xFB079A68, 0x12BF2C27
    player, task, npc, result = B, E, H, anim.EVENT
    change = dll.gta4_stride_receive_start
    # Reuse two neighbouring slots with synthetic one-second clips.
    # This exercises the real melee task and mixer without a character.
    mem = anim.registry(image)
    for i in range(8):
        mem[anim.CLIPS+0x500+i*128+12] = floats(1)
    mem.update({player+0x78: words(anim.MIXER), player+0x219: b"\1", player+0x1F0: floats(196),
                result: words(hit), task: words(0x186A96C), task+0x14: words(result),
                task+0x1C: words(npc), task+0x21: b"\1",
                task+0x34: words(137, 175, 0)+floats(0, 1, 1, 8, -2)})
    first = dict(name="incoming jab", va=0x1665730, ecx=task, args=[player, 1], mem=mem, out=anim.ARENA)
    arena, = reference(first, image)["out"]
    old = anim.u32(arena, task+0x24)
    if old != anim.ANIM:
        raise ValueError("missing first animation player")
    memory[A:A+len(arena)] = arena
    memory[old+0x58:old+0x5C] = floats(1)
    memory[task+0x24:task+0x28] = words(0)
    memory[task+0x38:task+0x3C] = words(176)
    memory[task+0x4C:task+0x50] = floats(1000)
    stock = memory[A:A+len(arena)]
    for actor, other, at, patch in (
            (npc, jab, 0, b""), (player, 0x8F6D27BF, 0, b""), (player, 0, 0, b""),
            (player, jab, result, words(0x2A8B556E)), (player, jab, player+0x1F0, floats(99)),
            (player, jab, player+0x26C, b"\x04"),
            *((player, jab, task+off, data) for off, data in (
                (0, words(0)), (0x14, words(0)), (0x1C, words(C)), (0x21, b"\0"),
                (0x24, words(old)), (0x34, words(0xFFFFFFFF)), (0x38, words(0xFFFFFFFF)),
                (0x3C, words(1)), (0x40, floats(.04)), (0x44, floats(.8)), (0x4C, floats(32))))):
        memory[at:at+len(patch)] = patch
        before = memory[A:A+len(arena)]
        if change(player, actor, task, npc, other) or memory[A:A+len(arena)] != before:
            raise ValueError(f"unrelated reaction edited at {at:#x}")
        memory[A:A+len(arena)] = stock
    for other in (jab, recoil):
        memory[A:A+len(arena)] = stock
        if not change(player, player, task, npc, other) or change(player, player, task, npc, other):
            raise ValueError("incoming jab must be edited exactly once")
        edited = memory[A:A+len(arena)]
        offset = task+0x4C-A
        if edited != stock[:offset]+floats(16)+stock[offset+4:]:
            raise ValueError("changed more than the pending blend rate")

    # Reverse the exchange. Transfer the synthetic mixer to the NPC.
    # In guard-e2 the same player recoil feeds a block as well as two hits.
    target = dll.gta4_stride_jab_target
    memory[A:A+len(arena)] = stock
    memory[player+0x78:player+0x7C] = words(0)
    memory[npc+0x78:npc+0x7C] = words(anim.MIXER)
    memory[npc+0x1F0:npc+0x1F4] = floats(178)
    memory[task+0x1C:task+0x20] = words(player)
    reverse = memory[A:A+len(arena)]
    punch, back = 0xC43CA0E8, 0x9F660A0B
    for actor, move, at, patch in (
            (player, punch, 0, b""), (C, punch, 0, b""), (npc, jab, 0, b""),
            (npc, 0, 0, b""), (npc, back, result, words(0xCE16B555)),
            (npc, punch, result, words(0x0EF75F3D)), (npc, back, task+0x1C, words(C)),
            (npc, punch, player+0x219, b"\0"), (npc, back, npc+0x219, b"\1"),
            (npc, back, npc+0x1F0, floats(99)), (npc, punch, player+0x1F0, floats(0)),
            (npc, back, npc+0x26C, b"\4"), (npc, punch, player+0x26C, b"\4")):
        memory[at:at+len(patch)] = patch
        before = memory[A:A+len(arena)]
        if target(player, actor, task, npc, move) or memory[A:A+len(arena)] != before:
            raise ValueError(f"unrelated jab target edited at {at:#x}")
        memory[A:A+len(arena)] = reverse
    for move in (punch, back):
        memory[A:A+len(arena)] = reverse
        if not target(player, npc, task, npc, move) or target(player, npc, task, npc, move):
            raise ValueError("NPC reaction must be edited exactly once")
        hit_npc = memory[A:A+len(arena)]
        if hit_npc != reverse[:offset]+floats(16)+reverse[offset+4:]:
            raise ValueError("changed more than the pending NPC blend rate")

    # J1 at 8360 and 6032 ms: both actors lost HP before their tasks
    # changed. In E2 at 13889 only the opponent lost HP. In J2 at 11748
    # only the player did. H2 and E2 also catch both hook/uppercut chains.
    trade = dll.gta4_stride_trade
    trade.restype = ctypes.c_uint32
    enter = dll.gta4_stride_trade_start
    cross, right, hurt = 0x9C896FEF, 0xF8CA225D, 0x027479CA
    hook, upper = 0x31F6BFED, 0xEC7D2427
    left, hook_l, hook_r = 0x220DDB00, 0xBFEB0FFB, 0x41B7E5CD
    tough_hook_l = 0xE7ED0493
    if (trade(cross, right, 169, 169, 169, 178) or trade(cross, right, 169, 193, 176, 192)
            or trade(0, tough_hook_l, 189, 200, 196, 200)  # H2, from stance
            or trade(hurt, tough_hook_l, 178, 180, 185, 189)
            or trade(0, right, 186, 180, 192, 180) or trade(hook, upper, 176, 200, 186, 200)
            or trade(hook_l, left, 181, 200, 189, 200) or trade(hook_r, upper, 169, 200, 179, 200)
            or trade(hook_l, upper, 181, 190, 189, 200) or trade(hook_r, left, 99, 200, 179, 200)
            or trade(cross, right, 169, 99, 176, 192) or trade(hook, upper, 99, 192, 186, 200)
            or trade(hook, right, 169, 183, 176, 192) or trade(cross, upper, 169, 183, 176, 192)):
        raise ValueError("unrelated swing, opponent-only hit or fall accepted")
    # Idle at 2277, 10164 and 2475 ms. C1 is in stance, J2 bent over.
    entry = dll.gta4_stride_entry_hit
    entry.restype = ctypes.c_uint32
    push, front, low = 0x34D37BBD, 0x5CE748E1, 0x5F7C662E
    tough_low_l, hit_low_l = 0x14134882, 0x93EA53DB
    low_l, hit_low_r = 0xE6068078, 0x861CC089
    body = dll.gta4_stride_body_hit
    body.restype = ctypes.c_uint32
    # K3 at 3642 and L1 at 3587 interrupt a reaction, not a punch.
    for own in (low, low_l):
        if (body(own, hit_low_r, 200, 181, 200, 192) or body(own, hook_l, 196, 179, 196, 189)
                or body(own, tough_low_l, 192, 192, 200, 200)
                or body(own, tough_low_l, 200, 99, 200, 200)
                or body(own, tough_low_l, 99, 192, 99, 200)
                or body(own, tough_low_l, 200, 192, 200, 192)
                or trade(own, tough_low_l, 200, 192, 200, 200)):
            raise ValueError("unrelated body shot or wrong option")
    if body(cross, tough_low_l, 200, 192, 200, 200):
        raise ValueError("straight punch selected as body shot")
    cover = dll.gta4_stride_cover_hit
    cover.restype = ctypes.c_uint32
    motion_cover, front_block, left_block = 0x985D384A, 0xCE16B555, 0x2A8B556E
    for own in (punch, cross):
        if (cover(own, motion_cover, 182, 116, 182, 118)  # C2 leaves combat
                or cover(own, motion_cover, 200, 124, 200, 127)
                or cover(own, motion_cover, 200, 180, 200, 180)
                or cover(own, motion_cover, 190, 180, 200, 183)
                or cover(own, motion_cover, 99, 180, 99, 183)
                or cover(own, 0xE015DF2B, 200, 180, 200, 183)
                or body(own, motion_cover, 200, 180, 200, 183)
                or trade(own, motion_cover, 200, 180, 200, 183)):
            raise ValueError("unrelated guard, simultaneous hit or combat exit")
    if cover(low, motion_cover, 200, 180, 200, 183):
        raise ValueError("body shot selected as guarded straight")
    combo = dll.gta4_stride_combo_hit
    combo.restype = ctypes.c_uint32
    upper_r, receive_r = 0xC4CF6699, 0x94A590B3
    upper_l, receive_l = 0xEC87D52A, 0xC9A8D740
    # C1 (116) left combat. Both C2 follow-ups kept the fighters standing.
    if (combo(upper_r, hook_l, 190, 116, 190, 129) or combo(upper_r, hook_l, 174, 124, 174, 137)
            or combo(upper_r, hook_l, 99, 176, 99, 189) or combo(upper_r, hook_l, 170, 176, 174, 189)
            or combo(upper_r, hook_r, 174, 176, 174, 189) or combo(cross, hook_l, 174, 176, 174, 189)
            or combo(upper_l, hook_l, 185, 176, 185, 189) or combo(upper_l, hook_r, 185, 124, 185, 137)
            or trade(upper_r, hook_l, 174, 176, 174, 189)):
        raise ValueError("unrelated swing, mutual hit or falling target in uppercut")
    for swing in (push, jab, right):
        if (entry(0, swing, 1, 1) or entry(0, swing, 0, 1) != (hurt if swing == right else 0)
                or entry(0, swing, 1, 0)
                or entry(low, swing, 0, 0) or entry(low, swing, 1, 0)
                or entry(cross, swing, 1, 1) or entry(hurt, swing, 0, 0)):
            raise ValueError("wrong pre-hit stance")
    if (entry(low, right, 1, 1) or entry(low, jab, 1, 1) or entry(0, recoil, 0, 0)
            or entry(0, 0x80FFEF3E, 0, 0) or entry(0, tough_hook_l, 0, 0) or entry(0, upper, 0, 0)):
        raise ValueError("wrong attack at entry")
    # E1 at 4125: already fighting, although the last hit just ended.
    if (entry(0, tough_low_l, 1, 1) or entry(0, tough_low_l, 0, 0)
            or entry(hook_r, tough_low_l, 0, 1)):
        raise ValueError("low left outside the pre-combat lock")
    trades = []
    # A previous HP pair denotes live combat. On entry, None is a
    # free player and () a player locked on before joining the fight.
    for own, other, hp, previous, reactions in (
            (cross, right, (169, 183), (176, 192), (hurt, hurt)),
            (hook, upper, (176, 192), (186, 200), (0x94A590B3, hook_r)),
            (cross, right, (186, 180), (192, 180), (hurt, None)),
            (hurt, tough_hook_l, (178, 189), (185, 189), (hook_l, None)),  # Builder C2
            (hook_l, upper, (181, 200), (189, 200), (0x94A590B3, None)),
            (hook_r, left, (169, 200), (179, 200), (0xC9A8D740, None)),
            (low, tough_low_l, (200, 192), (200, 200), (None, hit_low_r)),  # K3
            (low_l, tough_low_l, (190, 189), (190, 200), (None, hit_low_l)),  # Factory B1
            (punch, motion_cover, (169, 155), (169, 158), (None, front_block)),  # E2
            (cross, motion_cover, (149, 146), (149, 149), (None, left_block)),  # D1
            (upper_r, hook_l, (174, 176), (174, 189), (None, receive_r)),  # ff-chain-c2
            (upper_r, hook_l, (174, 152), (174, 165), (None, receive_r)),
            (upper_l, hook_r, (185, 176), (185, 189), (None, receive_l)),  # ff-recoil-r1
            (0, jab, (193, 200), None, (hit, None)),
            (0, right, (162, 200), None, (hurt, None)),
            (0, push, (200, 200), None, (front, None)),
            (0, tough_low_l, (192, 200), (), (hit_low_l, None)),  # Builder C2
            (0, right, (193, 200), (), (hurt, None)),  # U6, S1, S2
            (low, push, (192, 189), (), (front, None))):
        locked = previous is not None
        select = trade
        if reactions[0] is None:
            select = {motion_cover: cover, hook_l: combo, hook_r: combo}.get(other, body)
        token = select(own, other, *hp, *previous) if previous else entry(own, other, bool(own), locked)
        if not token or select(own, other, *hp, *hp):
            raise ValueError("missed or repeated exchange")
        for actor, state, reaction in zip((player, npc), (stock, reverse), reactions):
            memory[A:A+len(arena)] = state
            memory[player+0x398:player+0x39C] = words(npc if locked else 0)
            memory[player+0x1F0:player+0x1F4] = floats(hp[0])
            memory[npc+0x1F0:npc+0x1F4] = floats(hp[1])
            expected = reaction or reactions[0] or reactions[1]
            memory[result:result+4] = words(expected)
            # CE copies Playback Rate to +44, independently of BlendInFactor.
            playback = {0x41B7E5CD: 1.2, front: 1.25}.get(expected, 1.)
            memory[task+0x44:task+0x48] = floats(playback)
            before = memory[A:A+len(arena)]
            if reaction is None:
                if enter(player, actor, task, npc, token) or memory[A:A+len(arena)] != before:
                    raise ValueError("one-sided hit changed the attacker")
                continue
            if select in (cover, combo):
                memory[npc+0x1F0:npc+0x1F4] = floats(124.9)
                if enter(player, actor, task, npc, token) or memory[task+0x4C:task+0x50] != floats(1000):
                    raise ValueError("edited reaction after the opponent dropped below 125")
                memory[A:A+len(arena)] = before
            for who, kind, at, patch in (
                    (C, token, 0, b""), (actor, 0, 0, b""), (actor, token, task+0x1C, words(C)),
                    (actor, token, task+0x44, floats(1. if playback != 1. else 1.2)),
                    (actor, token, player+0x398, words(0 if locked else npc)),
                    (actor, token, player+0x398, words(C)), (actor, token, actor+0x1F0, floats(99)),
                    (actor, token, actor+0x26C, b"\4"),
                    (actor, token, result, words(front_block if reaction == left_block else left_block)),
                    (actor, token, result, words(0xA99E277F)),  # hook-blend profile
                    (actor, token, result, words(hurt if reaction == hit else hit)),
                    (actor, token, result, words(hit_low_l if reaction == hit_low_r else hit_low_r)),
                    (actor, token, result, words(0x0EF75F3D))):
                memory[at:at+len(patch)] = patch
                initial = memory[A:A+len(arena)]
                if enter(player, who, task, npc, kind) or memory[A:A+len(arena)] != initial:
                    raise ValueError("unrelated task changed after exchange")
                memory[A:A+len(arena)] = before
            if not enter(player, actor, task, npc, token) or enter(player, actor, task, npc, token):
                raise ValueError("reaction must be edited exactly once per task")
            after = memory[A:A+len(arena)]
            if after != before[:offset]+floats(16)+before[offset+4:]:
                raise ValueError("exchange changed more than one rate")
            trades.append((after, actor, 16, 16))

    for state, actor, fade_out, fade_in in (
            (stock, player, 1000, 1000), (stock, player, 1000, 16), (edited, player, 16, 16),
            (reverse, npc, 1000, 1000), (hit_npc, npc, 16, 16), *trades):
        start = anim.resume(first, state, first["va"], task, [actor, 1])
        pair, = reference(start, image)["out"]
        new = anim.u32(pair, task+0x24)
        if new != old+0x100 or anim.u32(pair, new) != 0x185B7CC:
            raise ValueError("missing second animation player")
        if anim.u32(pair, new+0x54) != anim.u32(state, task+0x44):
            raise ValueError("blend changed the authored playback rate")
        if actor == player and fade_in == 16 and anim.u32(state, result) == hit:
            late = dll.gta4_stride_receive
            memory[A:A+len(pair)] = pair
            if (late(player, npc, hit, new, jab) or late(player, player, hit, new, 0x8F6D27BF)
                    or late(player, player, 0x2A8B556E, new, jab) or late(player, player, hit, old, jab)
                    or memory[A:A+len(pair)] != pair):
                raise ValueError("unrelated track changed in the late jab trial")
            if late(player, player, hit, new, recoil) != (fade_in != fade_out):
                raise ValueError("late trial failed or overwrote the earlier task edit")
            k = new+0x60-A
            pair = pair[:k]+floats(16)+pair[k+4:]
            if late(player, player, hit, new, recoil) or memory[A:A+len(pair)] != pair:
                raise ValueError("late edit changed more than one incoming rate")
        # The first Hit_Jab update in street-factory-b1 spans two 30 Hz
        # intervals. Even the slower blend reaches full weight in one tick.
        for hz in (15, 20, 30, 60):
            frame = pair
            for tick in range(1, 5):
                for clip, rate in ((old, fade_out), (new, fade_in)):
                    call = anim.resume(first, frame, 0x15F2EE0, clip, [], {0x1B035BC: floats(1/hz)})
                    frame, = reference(call, image)["out"]
                    weight, = struct.unpack_from("<f", frame, clip-A+0x58)
                    progress = min(1., tick*rate/hz)
                    expected = progress if clip == new else 1-progress
                    if not math.isclose(weight, expected, abs_tol=1e-6):
                        raise ValueError(f"unexpected CE hit reaction at {hz} Hz")
    print("jab, mutual hits, interrupted cross, uppercuts, shove, body shots, cover, stock, late edit, block, KO"
          " and both CE tracks at 15/20/30/60 Hz passed")


def check(image, dll, memory, n, bind):
    mem = pose(image, n, bind)
    for address, data in mem.items():
        memory[address:address+len(data)] = data

    def draw(active, driver=False):
        raw = mem[OUT]
        memory[OUT:OUT+len(raw)] = raw
        arena = memory[DATA:SP+16]
        count = dll.gta4_stride_applied()
        dll.draw(OUT, SP)
        result = memory[OUT:OUT+len(raw)]
        changed = result != raw
        if (active is not None and changed != active) or dll.gta4_stride_applied() != count + changed:
            raise ValueError("unexpected palette edit")
        for i in ((3, 4) if driver else (2, 3, 4, 7, 8, 9, 10, 11, 12)):
            slot = OUT + 32 + 48*i
            memory[slot:slot+48] = raw[slot-OUT:slot-OUT+48]
        if arena != memory[DATA:SP+16]:
            raise ValueError("changed feet, root, simulation or unrelated palette bytes")
        return result

    def sample(ms, x, y):
        memory[MAT:MAT+64] = matrix(x, y, 0)
        dll.gta4_stride_sample(PED, ms, 1)

    if n == 80 and not bind:
        # Stop just before the jump task requests its clip. Then let CE
        # end the same task. Neither phase needs an actual player model.
        def before_clip(cpu, pc, size, data):
            if pc == 0x16D2200:
                cpu.reg_write(UC_X86_REG_EIP, RETURN)

        for task, mask in ((0x16D1680, 0x2000), (0x16D1740, 0x4000)):
            flags = words(0)
            for phase in (0, 2):
                case = dict(name="jump", va=task, ecx=I, args=[PED], out=[(PED+0x26C, 4)],
                            mem={I+0x14: words(phase, 0xFFFFFFFF, 0x57), I+0x70: words(4),
                                 PED+0x26C: flags})
                flags, = reference(case, image, instruction_hook=before_clip)["out"]
                assert bool(int.from_bytes(flags, "little") & mask) == (phase == 0)
                dll.gta4_stride_sample(0, 0, 0)
                for i in range(-12, 7):
                    memory[PED+0x26C:PED+0x270] = flags if 0 <= i < 6 else words(1)
                    sample(1000+i*33, 0, min(i, 0)*.1188)
                    if i in (4, 6):
                        draw(phase == 2)  # a blocked stop must not resume on release
        memory[PED+0x26C:PED+0x270] = words(0)
        print("jump and landing exclude the stop, ground controls passed")

    if n == 80 and bind:
        # CE's shoulder check distinguishes an occupied phone hand even
        # when the weapon slot is empty. Follow its three model controls.
        held = DATA+0x44000
        pending = {f"shove/2/{model}/1" for model in (0, 22, 24)}
        for case, ref in shoves(image):
            name = case["name"]
            if name not in pending:
                continue
            pending.remove(name)
            original = case["mem"]
            prop = int.from_bytes(original[PED+0x2C4], "little")
            memory[PED+0xEAC:PED+0xEB0] = original[PED+0xEAC]
            memory[held+0x2E:held+0x30] = original.get(prop+0x2E, bytes(2))
            blocked = ref["eax"] == 0xFFFFFFFF
            for approach in (False, True):
                dll.gta4_stride_sample(0, 0, 0)
                for i in range(-12, 6):
                    memory[MAT:MAT+64] = matrix(0, min(i, 0)*.1188, 0)
                    memory[PED+0x2C4:PED+0x2C8] = words(held if prop and 0 <= i < 5 else 0)
                    if approach:
                        dll.gta4_stride_approach(PED, 1000+i*33, 0)
                    else:
                        dll.gta4_stride_sample(PED, 1000+i*33, 15)
                    if i >= 4:
                        draw(not blocked)  # no stale lean after putting the phone away
            if not pending:
                break
        else:
            raise ValueError("missing phone controls")
        memory[PED+0xEAC:PED+0xEB0] = words(0)
        print("phone, empty hand, unrelated model and release passed on foot and on approach")

    travel = []
    for step in (16, 33, 50):
        for dx, dy in ((1, 0), (0, -1), (-.6, .8)):
            for speed in (1.5, 3.6):
                dll.gta4_stride_sample(0, 0, 0)
                for i in range(-12, 1):
                    sample(1000+i*step, speed*dx*i*step/1000, speed*dy*i*step/1000)
                draw(False)
                for i in range(1, round(120/step)+1):
                    sample(1000+i*step, 0, 0)
                result = draw(speed > 2)
                if speed > 2:
                    def origin(k):
                        row = struct.unpack_from("<12f", result, 32+48*k)
                        return [row[i+3]+(.5*row[i+2] if bind else 0) for i in (0, 4, 8)]
                    head, waist = origin(4), origin(2)
                    distance = dx*head[0]+dy*head[1]
                    travel.append(distance)
                    if not (.096 < distance < .110 and abs(math.dist(head, waist)-.65) < 1e-5):
                        raise ValueError(f"unexpected head travel {distance}")
                    memory[SP+4:SP+8] = words(SKEL+512)
                    draw(False)
                    memory[SP+4:SP+8] = words(SKEL)
                    # Restart across the original trajectory. Keep residual
                    # momentum on the original axis while the player turns.
                    sample(1000+(i+1)*step, -dy*step*.004, dx*step*.004)
                    resumed = draw(True)
                    if abs(struct.unpack_from("<f", resumed, 32+48*4+8)[0]*dy -
                           struct.unpack_from("<f", resumed, 32+48*4+24)[0]*dx) > .0001:
                        raise ValueError("residual steered into the next step")
                    if step == 33:
                        for k in range(i+2, 24):
                            sample(1000+k*step, -dy*step*.004, dx*step*.004)
                    else:
                        dll.gta4_stride_sample(PED, 1200, 0)
                    draw(False)
    print(n, "bones", "bind" if bind else "direct",
          "head %.1f to %.1f mm" % (1000*min(travel), 1000*max(travel)),
          "run, walk, restart, other actor and off passed")

    def free_arm(raw):
        for k in (7, 8, 9):
            row = struct.unpack_from("<12f", raw, 32+48*k)
            yield [row[i+3]+(.5*row[i+2] if bind else 0) for i in (0, 4, 8)]

    # First two starts in city-stride-a1, speeds per 132 ms interval.
    # The log doesn't include gait or foot spacing. Vary them independently.
    for step in (16, 33, 50):
        for foot, gait, delay, lock, flags, end in (
                (-.30, 3, 0, False, 16, 580), (.30, 4, 0, False, 31, 580),
                (-.30, 3, 150, False, 16, 580), (0., 3, 0, False, 16, 580),
                (.30, 2, 0, False, 16, 580), (.30, 3, 0, True, 16, 580),
                (.30, 3, 0, False, 15, 580), (-.30, 3, 0, False, 16, 220)):
            dll.gta4_stride_sample(0, 0, 0)
            memory[WORLD+6*64:WORLD+7*64] = matrix(12.2, 5+foot, 3.1)
            memory[PED+0x398:PED+0x39C] = words(C if lock else 0)
            y = peak = previous = 0.
            eligible = foot and gait >= 3 and not lock and flags & 16
            for t in range(-10*step, 580, step):
                speed = .02 if t <= 0 or t > end else (.44, 1.33, 1.93, 2.44, 2.88)[(t-1)//132]
                y += speed*step*.001
                memory[MAT:MAT+64] = matrix(0, y, 0)
                memory[PED+0xB80:PED+0xB84] = words(gait if t > delay else 1)
                dll.gta4_stride_sample(PED, 1100+t, flags)
                result = draw(None if eligible and delay < t < min(440, end+150) else False)
                if result[:32+48*7] != mem[OUT][:32+48*7] or result[32+48*10:] != mem[OUT][32+48*10:]:
                    raise ValueError("running start changed the trunk, feet or raised arm")

                a, b, hand = free_arm(result)
                if (abs(math.dist(a, b)-math.hypot(.25, .10)) > 1e-5 or
                        abs(math.dist(b, hand)-math.hypot(.29, .10)) > 1e-5 or
                        abs(hand[1]-previous) > .00155*step):
                    raise ValueError(f"arm stretched or snapped at {t} ms of a {end} ms start")
                if t > end and hand[1] > previous + 1e-5:
                    raise ValueError("arm swung forward again after a cancelled start")
                previous = hand[1]
                peak = max(peak, -math.copysign(1, foot)*hand[1])
            if eligible and not (.08 if foot < 0 else .04) < peak < .18:
                raise ValueError(f"unexpected arm lead {peak}")
        # A lock at peak swing cancels the running start. A tap must
        # finish releasing it too, as must a jab or block one tick later.
        for foot, rival, release, move, target in (
                (-.3, True, 500, 0, C), (.3, True, 500, 0, C),
                (-.3, True, 275, 0, C), (-.3, False, 500, 0, C),
                (-.3, True, 500, 0xC43CA0E8, C), (.3, True, 500, 0xE015DF2B, C),
                (-.3, True, 500, 0xC43CA0E8, C+4), (-.3, True, 500, 0x93EA53DB, C)):
            dll.gta4_stride_sample(0, 0, 0)
            memory[WORLD+6*64:WORLD+7*64] = matrix(12.2, 5+foot, 3.1)
            y = 0.
            for t in range(-10*step, 490, step):
                y += step*.001*(.02 if t <= 0 else (.44, 1.33, 1.93, 2.44)[(t-1)//132])
                lock = 220 < t <= release
                memory[MAT:MAT+64] = matrix(0, y, 0)
                action = move != 0 and t > 220+step
                memory[PED+0x398:PED+0x39C] = words((target if action else C) if lock else 0)
                memory[PED+0xB80:PED+0xB84] = words(3)
                if action:
                    dll.gta4_stride_guard(PED, 1100+t, move, 4)
                else:
                    dll.gta4_stride_approach(PED, 1100+t, rival and lock)
                cancel = action and (target != C or move == 0x93EA53DB)
                raw = draw(False if cancel or t >= 370 or (not rival and lock) else None)
                _, _, hand = free_arm(raw)
                if 220-step < t <= 220 and abs(hand[1]) < .04:
                    raise ValueError("missed the swing before target lock")
                if t > 220 and rival and not cancel and (
                        math.dist(previous, hand) > .0016*step or abs(hand[1]) > abs(previous[1])+.0001):
                    raise ValueError("target lock interrupted or repeated the first swing")
                previous = hand
    memory[PED+0xB80:PED+0xB84] = words(0)
    memory[WORLD:WORLD+n*64] = mem[WORLD]
    print("first step, mirrored feet, delayed gait, walk, target, raised hand and off passed")

    # The first Jab_Res from idle lifts the right hand while hitting
    # with the left. Never re-arm on a held jab or on the next press.
    for flags, lock, speed in ((4, True, 0), (7, True, .2), (3, True, 0),
                               (4, False, 0), (4, True, 1.)):
        dll.gta4_stride_guard(0, 0, 0, 0)
        memory[PED+0x398:PED+0x39C] = words(C)
        for i in range(-4, 0):
            memory[MAT:MAT+64] = matrix(0, i*speed*.033, 0)
            dll.gta4_stride_approach(PED, 1000+i*33, lock)
            draw(False)
        for age in (0, 33, 66, 66, 99, 132, 165, 198, 231, 264, 297):
            feint = flags == 7 and 132 <= age < 231
            result = 0xE015DF2B if feint else 0 if age == 231 else 0xC43CA0E8
            dll.gta4_stride_guard(PED, 1000+age, result, flags)
            active = bool(flags & 4 and lock and speed < .5 and 0 < age < 165 and not feint)
            if active and age == 33:
                # Already raised, no elbow correction.
                memory[WORLD+9*64:WORLD+10*64] = matrix(12.3, 5, 4.35)
                draw(False)
                memory[WORLD:WORLD+n*64] = mem[WORLD]
            raw = draw(active)
            if not active:
                continue
            if raw[:32+48*7] != mem[OUT][:32+48*7] or raw[32+48*10:] != mem[OUT][32+48*10:]:
                raise ValueError("opening jab changed the striking side, head or feet")
            a, b, hand = free_arm(raw)
            wrist = struct.unpack_from("<12f", raw, 32+48*9)
            if (not -.067 < hand[1] < -.025 or
                    abs(math.dist(a, b)-math.hypot(.25, .10)) > 1e-5 or
                    abs(math.dist(b, hand)-math.hypot(.29, .10)) > 1e-5 or
                    abs(wrist[6])+abs(wrist[9]) > 1e-6):
                raise ValueError("unexpected offhand travel, length or twist")
    memory[PED+0x398:PED+0x39C] = words(0)
    print("opening offhand, lock, movement, repeated tick and second jab passed")

    # In guard-e2 and builder-h2 the right arm stays down under LT until
    # the first action. Keep the elbow fixed, then yield to the real clip.
    # K3 has the same 8/s start for a cross, both body punches and long hooks.
    openings = (0xC43CA0E8, 0xE015DF2B, 0x9C896FEF, 0xE6068078, 0x5F7C662E,
                0xD89A7251, 0xB386984E)
    for step in (16, 33, 50):
        memory[MAT:MAT+64] = matrix(0, 0, 0)
        for move in (*openings, 0x320C2C27, 0x93EA53DB, 0x027479CA, 0):
            dll.gta4_stride_guard(0, 0, 0, 0)
            memory[PED+0x398:PED+0x39C] = words(C)
            previous = 0
            for t in range(0, 800, step):
                dll.gta4_stride_approach(PED, 1000+t, 1)
                raw = draw(False if t <= 320 else True if t >= 640 else None)
                if raw[:32+48*8] != mem[OUT][:32+48*8] or raw[32+48*10:] != mem[OUT][32+48*10:]:
                    raise ValueError("preparation changed more than the low forearm")
                _, elbow, wrist = free_arm(raw)
                if (abs(math.dist(elbow, wrist)-math.hypot(.29, .10)) > 1e-5 or
                        not -.0001 <= wrist[1]-previous < .0011*step):
                    raise ValueError("forearm snapped or stretched before lock-on attack")
                previous = wrist[1]
            _, _, rest = free_arm(mem[OUT])
            if not (.14 < wrist[1]-rest[1] < .16 and .10 < wrist[2]-rest[2] < .13):
                raise ValueError(f"unexpected prepared wrist {wrist}")
            memory[WORLD+9*64:WORLD+10*64] = matrix(12.3, 5, 4.35)
            draw(False)
            memory[WORLD:WORLD+n*64] = mem[WORLD]
            for age in range(0, 201, step):
                if move:
                    dll.gta4_stride_guard(PED, 1000+t+step+age, move, 4)
                else:
                    memory[PED+0x398:PED+0x39C] = words(0)
                    dll.gta4_stride_approach(PED, 1000+t+step+age, 0)
                # Builder C2 (low left), jab U6/S1/S2 (right cross).
                # The first reaction still has zero weight for one tick.
                if move in (0x93EA53DB, 0x027479CA):
                    if draw(not age) != (mem[OUT] if age else raw):
                        raise ValueError(f"wrong release at the first hit {move:08x}")
                    continue
                done = age >= (125 if move else 160)
                result = draw(False if move == 0x320C2C27 or done else None)
                _, _, hand = free_arm(result)
                if move in openings and not age and result != raw:
                    raise ValueError(f"wrong handoff for {move:08x} at {age} ms")
                if move != 0x320C2C27 and not -.002*step < hand[1]-previous < .0001:
                    raise ValueError(f"unexpected offhand release at {age} ms")
                previous = hand[1]
        # A step under LT starts lowering the prepared hand. Carry its
        # last visible angle into a zero-weight clip on the same target.
        for move, lock, target in ((0xE015DF2B, 1, C), (0xC43CA0E8, 1, C),
                                   (0x9C896FEF, 1, C), (0x9C896FEF, 1, C+4),
                                   (0xD89A7251, 1, C), (0xB386984E, 0, C),
                                   (0x93EA53DB, 1, C), (0x027479CA, 1, C),
                                   (0x027479CA, 1, C+4), (0x027479CA, 0, C),
                                   (0xE015DF2B, 0, C),
                                   (0xE015DF2B, 1, C+4)):
            dll.gta4_stride_guard(0, 0, 0, 0)
            memory[PED+0x398:PED+0x39C] = words(C)
            memory[MAT:MAT+64] = matrix(0, 0, 0)
            for t in range(-48*step, 0, step):
                dll.gta4_stride_approach(PED, 2000+t, 1)
            memory[MAT:MAT+64] = matrix(0, 1.33*step*.001, 0)
            dll.gta4_stride_approach(PED, 2000, lock)
            raw = draw(True)
            memory[PED+0x398:PED+0x39C] = words(target)
            dll.gta4_stride_guard(PED, 2000+step, move, 4)
            if draw(lock and target == C) != (raw if lock and target == C else mem[OUT]):
                raise ValueError("lost the prepared hand in motion or carried it to another target")
    print("prepared forearm, early hit, opening block, straights, body punches, long hooks and release passed")

    # Release LT as the first walking step turns. Take the first three
    # speed intervals from city-stride-a1 and vary the heading separately.
    for step in (16, 33, 50):
        for yaw in (1.2, -1.2, 3., -3.):
            baseline = {}
            for prepared in (False, True):
                dll.gta4_stride_sample(0, 0, 0)
                x = y = 0.
                for t in range(-48*step, 235, step):
                    a = yaw*max(t, 0)*.001
                    u, v = math.sin(a), math.cos(a)
                    speed = 0 if t <= -132 else .44 if t <= 0 else 1.33 if t < 132 else 1.93
                    x += u*speed*step*.001
                    y += v*speed*step*.001
                    memory[MAT:MAT+64] = matrix(x, y, 0, basis=((v, -u, 0), (u, v, 0), (0, 0, 1)))
                    lock = prepared and t <= 0
                    memory[PED+0x398:PED+0x39C] = words(C if lock else 0)
                    dll.gta4_stride_approach(PED, 3000+t, lock)
                    if t < 0:
                        continue
                    raw = draw(None)
                    head = struct.unpack_from("<12f", raw, 32+4*48)[3::4]
                    _, _, wrist = free_arm(raw)
                    if not prepared:
                        baseline[t] = head, wrist
                    elif (math.dist(head, baseline[t][0]) > .002 or
                          (not t and wrist[1] < .14) or
                          (t and math.dist(previous, wrist) > .0021*step) or
                          (t >= 160 and wrist != baseline[t][1])):
                        raise ValueError(f"interrupted turn or forearm release at {t} ms")
                    previous = wrist
            if abs(head[0]) < .005:
                raise ValueError("missed the turn on exit")

    # In J2 and H2 both hands are still by the thighs under LT. A hand
    # already up (tested above) or a forward lean needs no extra pitch.
    original = mem
    for lean in (0., .32):
        mem = pose(image, n, bind, lean=lean, both_low=True)
        for address, data in mem.items():
            memory[address:address+len(data)] = data
        memory[MAT:MAT+64] = matrix(0, 0, 0)
        memory[PED+0x398:PED+0x39C] = words(C)
        for step in (16, 33, 50):
            dll.gta4_stride_sample(0, 0, 0)
            for t in range(-48*step, 0, step):
                dll.gta4_stride_approach(PED, 2000+t, 1)
            held = draw(True)
            for age in range(0, 126+step, step):
                dll.gta4_stride_guard(PED, 2000+age, 0xE015DF2B, 4)
                raw = draw(None)
                head = struct.unpack_from("<12f", raw, 32+4*48)
                forward = head[7]+(.5*head[6] if bind else 0)-.65*math.sin(lean)
                expected = 0 if lean else .052*max(0., 1-age/125)
                if abs(forward-expected) > .003 or (not age and raw != held):
                    raise ValueError(f"unexpected prepared lean at {age} ms: {forward}")
    memory[PED+0x398:PED+0x39C] = words(0)
    print("low hands, stance before high block and existing pitch passed")
    if n != 80 or bind:
        return
    mem = original
    for address, data in mem.items():
        memory[address:address+len(data)] = data
    # CDrawPedPropsDC compresses out absent slots. Compare world-space
    # transforms against the body with padding and a foot as controls.
    props = DATA+0x20000
    indices, dst = props+0x100, props+0x200
    dll.gta4_stride_sample(0, 0, 0)
    for i in range(-10, 5):
        sample(1000+i*33, 0, min(i, 0)*.12)
    body = draw(True)
    memory[SP:SP+4] = words(0x16F92BD)
    draw(False)
    for pair in ((4, 5), (0xFFFFFFFF, 4), (5, 4)):
        state = {**mem, indices: words(*pair), props+0x14: words(0xFFFFFFFF),
                 props+0x54: words(0xFFFFFFFF), dst: b"\x7f"*128}
        case = dict(va=0x1449BC0, ecx=0, mem=state, args=[dst, SKEL, indices, props],
                    name="props", out=[(dst, 128)])
        raw, = reference(case, image)["out"]
        memory[indices:indices+8] = words(*pair)
        for pc, owner in ((0x126B2C9, SKEL), (0x16F931D, SKEL), (0x126B2C9, SKEL+512)):
            memory[dst:dst+128] = raw
            memory[SP:SP+20] = words(pc, dst, owner, indices, props)
            before = memory[DATA:SP+20]
            dll.props(SP)
            if pc == 0x126B2C9 and owner == SKEL:
                pos = dst+(64 if pair[0] == 5 else 0)
                head = struct.unpack_from("<12f", body, 32+4*48)
                for k in range(4):
                    v = struct.unpack_from("<3f", memory, pos+k*16)
                    offset = (12, 5, 3) if k == 3 else (0, 0, 0)
                    if math.dist(v, [head[k+4*j]+offset[j] for j in range(3)]) > 1e-5:
                        raise ValueError("prop left behind by the head")
                    p = pos+k*16
                    memory[p:p+12] = raw[p-dst:p-dst+12]
            if before != memory[DATA:SP+20]:
                raise ValueError("changed padding, another prop or the wrong draw")
    memory[SP:SP+16] = mem[SP]
    print("head prop matched, empty slot, padding, foot, other caller and actor passed")
    # Match CE's actual targeting native. It can report a target before
    # either fighter has started a melee action.
    ctx, info = DATA+0x44000, DATA+0x47000
    for target in (0, C):
        state = {ctx: words(ctx+16, 1, ctx+32), ctx+32: words(0), ctx+16: words(0xFFFFFFFF),
                 0x1B38808: words(info), info+0x598: words(PED), PED+0x398: words(target)}
        case = dict(name="target", va=0x15425D0, args=[ctx], ecx=0, mem=state, out=[(ctx+16, 4)])
        if reference(case, image)["out"] != [words(int(bool(target)))]:
            raise ValueError("unexpected CE target state")
    for step in (16, 33, 50):
        for at in (0, 120):
            dll.gta4_stride_sample(0, 0, 0)
            previous = 0.
            for i in range(-12, 1):
                memory[MAT:MAT+64] = matrix(0, 3.6*i*step*.001, 0)
                dll.gta4_stride_sample(PED, 1000+i*step, 31)
            for t in range(step, 420, step):
                memory[PED+0x398:PED+0x39C] = words(C if at <= t < 340 else 0)
                dll.gta4_stride_sample(PED, 1000+t, 31)
                if not at or t >= 340:
                    draw(False)
                elif t < at+step:
                    head = struct.unpack_from("<f", draw(True), 32+4*48+28)[0]
                    if t >= at and not 0 < head < previous:
                        raise ValueError("lock interrupted or amplified an existing stop")
                    previous = head
    print("target before stop, during lean and release passed")
    # In the street preview LT can precede the player's first action.
    # Turn to face the opponent while braking across the previous heading.
    for step in (16, 33, 50):
        for speed, rival, delay, side, expected in (
                (3.6, 1, 0, 1, True), (3.6, 1, 100, -1, True),
                (3.6, 0, 0, 1, False), (1.5, 1, 0, 1, False), (3.6, 1, 500, 1, False)):
            dll.gta4_stride_guard(0, 0, 0, 0)
            memory[PED+0x398:PED+0x39C] = words(0)
            for i in range(-12, 1):
                memory[MAT:MAT+64] = matrix(side*speed*i*step*.001, 0, 0)
                dll.gta4_stride_approach(PED, 1000+i*step, 0)
            draw(False)
            memory[PED+0x398:PED+0x39C] = words(C)
            coast = (delay//step)*step
            for t in range(step, coast+1, step):
                memory[MAT:MAT+64] = matrix(side*speed*t*.001, 0, 0)
                dll.gta4_stride_approach(PED, 1000+t, rival)
                draw(False)
            # Sample the apex, then let go and re-lock without running.
            apex = round(140/step)*step
            for t in range(step, 440, step):
                target = t < 300 or t >= 370
                memory[PED+0x398:PED+0x39C] = words(C if target else 0)
                dll.gta4_stride_approach(PED, 1000+coast+t, rival and target)
                if expected and t == apex:
                    result = draw(True)
                    head = struct.unpack_from("<12f", result, 32+4*48)
                    if not .080 < side*head[3] < .085 or abs(head[7]) > .0001:
                        raise ValueError(f"unexpected stance entry {head}")
                    if side < 0:
                        # The opening jab owns the pose, even at peak lean.
                        dll.gta4_stride_guard(PED, 1000+coast+t+step, 0xC43CA0E8, 3)
                        draw(False)
                        dll.gta4_stride_guard(PED, 1000+coast+t+2*step, 0x2A8B556E, 3)
                        draw(False)
                        dll.gta4_stride_guard(PED, 1000+coast+t+3*step, 0x2A8B556E, 3)
                        draw(True)
                        break
                elif not expected or t >= 280:
                    draw(False)
        # A one-tick delay in LT used to hold the arm down for an extra
        # 440 ms, even though the free stop had already faded from view.
        # Also enter from city gait 15, with no known opponent before LT.
        for at, city in ((0, False), (step, False), (100, False),
                         (0, True), (step, True), (100, True)):
            dll.gta4_stride_sample(0, 0, 0)
            for t in range(-12*step, 1100, step):
                memory[MAT:MAT+64] = matrix(0, min(t, 0)*.0036, 0)
                lock = t > at
                memory[PED+0x398:PED+0x39C] = words(C if lock else 0)
                if city and not lock:
                    dll.gta4_stride_sample(PED, 1000+t, 15)
                else:
                    dll.gta4_stride_approach(PED, 1000+t, lock)
                if 0 < t <= 150:
                    result = draw(True)
                    if city and not at and t == round(140/step)*step:
                        assert .08 < struct.unpack_from("<f", result, 32+4*48+28)[0] < .085
                if 400 <= t <= 530:
                    draw(False)
                if 800 <= t < 800+step:
                    _, _, hand = free_arm(draw(None))
                    if hand[1] < .02:
                        raise ValueError(f"late LT still blocked the arm at {t} ms, delay {at}")
            ready = draw(True)
            _, _, hand = free_arm(ready)
            if not .14 < hand[1] < .16:
                raise ValueError("the expired stop still owns the arm")
            dll.gta4_stride_guard(PED, 1000+t+step, 0xC43CA0E8, 4)
            if draw(True) != ready:
                raise ValueError("opening jab broke the settled stance after braking")
        print("approach", step, "ms, walk, wrong target, re-lock and preparation after braking passed")
        # At the first city stop, LT may land just after speed dips
        # below running pace. A turn or prolonged jog cancels the carry.
        ticks = round(132/step)
        for coast, slow, turn, expected in ((1, ticks, False, True), (ticks, ticks, False, True),
                                            (1, ticks, True, False), (ticks, 450//step, False, False),
                                            (200//step+1, 200//step+1, False, False)):
            dll.gta4_stride_sample(0, 0, 0)
            x = y = 0.
            speeds = [3.91]*13 + [2.44]*slow + [1.33]*round(140/step)
            for i, speed in enumerate(speeds):
                if turn and i >= 13:
                    x += speed*step*.001
                else:
                    y += speed*step*.001
                lock = i >= 13+coast
                memory[MAT:MAT+64] = matrix(x, y, 0)
                memory[PED+0x398:PED+0x39C] = words(C if lock else 0)
                dll.gta4_stride_approach(PED, 1000+i*step, lock)
            head = struct.unpack_from("<f", draw(expected), 32+4*48+28)[0]
            if expected and not .032 < head < .060:
                raise ValueError(f"unexpected carry through deceleration {head}")
    # First city stop, segment speeds interpolated on the 33 ms tick.
    # Change direction during the same interval for the negative control.
    for opening in (*openings, None):
        turn = opening is None
        dll.gta4_stride_guard(0, 0, 0, 0)
        x = y = 0.
        for i, speed in enumerate([3.83]*9 + [3.91]*4 + [2.44]*4 + [1.33]*4):
            lock = i > 8
            if turn and lock:
                x += speed*.033
            else:
                y += speed*.033
            memory[MAT:MAT+64] = matrix(x, y, 0)
            memory[PED+0x398:PED+0x39C] = words(C if lock else 0)
            dll.gta4_stride_approach(PED, 2640+33*i, lock)
        head = struct.unpack_from("<f", draw(not turn), 32+4*48+28)[0]
        if not turn and not .056 < head < .060:
            raise ValueError(f"unexpected braking into lock {head}")
        if not turn:
            for t in (33, 33, 66, 99, 132, 231):
                dll.gta4_stride_guard(PED, 3300+t, opening, 7)
                now = struct.unpack_from("<f", draw(t < 99), 32+4*48+28)[0]
                if abs(now - head*max(0., 1-t/100)) > .001:
                    raise ValueError(f"last step into {opening:08x} at {t} ms: {now}")
    # Never carry a running correction into a hit, loss of target or
    # another skeleton. Guard flags 0 and 3 still clear the jab immediately.
    for move, flags, target, skel in ((0x320C2C27, 7, C, SKEL), (0xC43CA0E8, 7, 0, SKEL),
                                      (0xC43CA0E8, 7, C, SKEL+512), (0xC43CA0E8, 0, C, SKEL),
                                      (0xC43CA0E8, 4, C, SKEL), (0xE015DF2B, 4, C, SKEL),
                                      (0xE015DF2B, 3, C, SKEL)):
        dll.gta4_stride_sample(0, 0, 0)
        for i in range(-10, 5):
            memory[MAT:MAT+64] = matrix(0, min(i, 0)*.12, 0)
            memory[PED+0x398:PED+0x39C] = words(C if i > 0 else 0)
            dll.gta4_stride_approach(PED, 1000+i*33, i > 0)
        draw(True)
        memory[PED+0x398:PED+0x39C] = words(target)
        memory[PED+0x100:PED+0x104] = words(skel)
        dll.gta4_stride_guard(PED, 1165, move, flags)
        draw(flags == 4)
        memory[PED+0x100:PED+0x104] = words(SKEL)
        dll.gta4_stride_guard(PED, 1198, 0x320C2C27, flags)
        draw(False)
    print("opening jab and block, repeated tick, interruption, target and skeleton change passed")
    memory[PED+0x398:PED+0x39C] = words(C)  # Keep the target for guard and dodge.
    for step in (16, 33, 50):
        for reaction, side in ((0x2A8B556E, 1), (0x167CD08F, -1), (0x98C68CB2, 0),
                               (0x08244132, 0), (0x62223371, 0)):
            dll.gta4_stride_guard(0, 0, 0, 0)
            memory[MAT:MAT+64] = matrix(0, 0, 0)
            dll.gta4_stride_guard(PED, 500-step, 0, 1)
            peak = 0
            for age in range(0, 500, step):
                dll.gta4_stride_guard(PED, 500+age, reaction, 1)
                result = draw(bool(side and 0 < age < 220))
                head = struct.unpack_from("<12f", result, 32+48*4)
                if side*head[3] > peak:
                    peak, back = side*head[3], -head[7]
            if side and not (.056 < peak < .063 and .07 < back < .078):
                raise ValueError(f"unexpected guard deflection {peak}")
            if side == 1:
                print("block", step, "ms head %.1f mm across, %.1f mm back" % (peak*1000, back*1000))
        for flags in (2, 3):
            for dodge, side in ((0x4B84D107, 1), (0x08244132, -1)):
                dll.gta4_stride_guard(PED, 2000-step, 0, flags)
                peak = 0
                for age in range(0, 594, step):
                    dll.gta4_stride_guard(PED, 2000+age, dodge, flags)
                    result = draw(0 < age < 160)
                    head = struct.unpack_from("<12f", result, 32+48*4)
                    peak = max(peak, side*head[3])
                if not .062 < peak < .071:
                    raise ValueError(f"unexpected early slip {peak}")
                dll.gta4_stride_guard(PED, 2594, 0x55A71CAC, flags)
                draw(False)
        print("slip", step, "ms head %.1f mm, native from 165 ms" % (peak*1000))
    for enabled in (0, 1):
        dll.gta4_stride_guard(PED, 1000, 0x2A8B556E, enabled)
        dll.gta4_stride_guard(PED, 1066, 0x2A8B556E, enabled)
        draw(False)  # Already active on entry.
        dll.gta4_stride_guard(PED, 1099, 0, enabled)
        dll.gta4_stride_guard(PED, 1132, 0x2A8B556E, enabled)
        dll.gta4_stride_guard(PED, 1198, 0x2A8B556E, enabled)
        draw(bool(enabled))
        dll.gta4_stride_guard(PED, 1231, 0xC43CA0E8, enabled)
        draw(False)  # Early interruption by another move.
    memory[PED+0x398:PED+0x39C] = words(0)

    for step in (16, 33, 50):
        motion = {}
        for flags in (1, 17):
            dll.gta4_stride_sample(0, 0, 0)
            for i in range(-12, 1):
                memory[MAT:MAT+64] = matrix(0, 3.6*i*step*.001, 0)
                dll.gta4_stride_sample(PED, 1000+i*step, flags)
            series = []
            for t in range(step, 780, step):
                dll.gta4_stride_sample(PED, 1000+t, flags)
                result = draw(t < 720)

                def joint(k):
                    m = struct.unpack_from("<12f", result, 32+48*k)
                    return m[3], m[7], m[11]

                if abs(math.dist(joint(7), joint(9))-.54) > .00001:
                    raise ValueError("arm stretched during release")
                series.append((joint(7)[1], joint(9)[1], joint(12)[1], joint(8)[0], joint(12)[0]))
            motion[flags] = list(zip(*series))
        shoulder, wrist, raised, elbow, raised_x = motion[17]
        lag = step*(wrist.index(max(wrist))-shoulder.index(max(shoulder)))
        if not (min(motion[1][1]) < -.02 and .098 < max(wrist) < .11 and 0 < lag < 100
                and max(abs(a-b) for a, b in zip(raised, motion[1][2])) < .0005):
            raise ValueError(f"unexpected wrist follow-through at {step} ms")
        opening = max(elbow)-max(motion[1][3])
        if not .045 < opening < .061 or max(abs(x+.3) for x in raised_x) > .0001:
            raise ValueError(f"unexpected elbow opening at {step} ms")
        print("wrist", step, "ms forward %.1f mm, lag %d ms, elbow %.1f mm out" %
              (max(wrist)*1000, lag, opening*1000))

    original = mem
    # Second slowdown in city-stride-b2, before the pole. Replay interval
    # speeds on a straight line. Vary heading independently of travel.
    # At the lean limit a residual turn must not steer the elbow opening.
    for flags, width, reach, active, yaw in (
            (21, .45, 0., True, 0.), (5, .45, 0., False, 0.),
            (21, .15, 0., False, 0.), (21, .45, .28, False, 0.),
            (21, .45, 0., True, -.06), (21, .45, 0., True, .06)):
        mem = pose(image, n, bind, width, reach, lean=.32)
        memory[WORLD:WORLD+n*64] = mem[WORLD]
        dll.gta4_stride_sample(0, 0, 0)
        y = peak = 0.
        # A turn can lean the chest again once the runner accelerates.
        # Check the locked-out lean only during braking in the yaw cases.
        for i in range(28 if yaw else 32):
            y += .033*(5.16, 5.17, 5.14, 4.65, 3.18, 1.35, 1.69, 2.19)[i//4]
            angle = yaw*min(4, max(0, 23-i))
            c, s = math.cos(angle), math.sin(angle)
            memory[MAT:MAT+64] = matrix(0, y, 0, basis=((c, -s, 0), (s, c, 0), (0, 0, 1)))
            dll.gta4_stride_sample(PED, 6501+i*33, flags)
            if i < 20:
                continue
            result = draw(active)
            if result[:32+48*7] != mem[OUT][:32+48*7] or result[32+48*10:] != mem[OUT][32+48*10:]:
                raise ValueError("elbow balance moved the upper body or raised hand")
            _, elbow, hand = free_arm(result)
            peak = max(peak, elbow[0]-.3)
            if active and abs(hand[1]) > .0001:
                raise ValueError("arm compensated for a suppressed lean")
        if active and not .032 < peak < .040:
            raise ValueError(f"lost balance at the lean limit {peak}")
    for width, reach in ((.15, 0.), (.5, .28)):
        mem = pose(image, n, bind, width, reach)
        memory[WORLD:WORLD+n*64] = mem[WORLD]
        dll.gta4_stride_sample(0, 0, 0)
        for i in range(-10, 6):
            memory[MAT:MAT+64] = matrix(0, min(i, 0)*.12, 0)
            dll.gta4_stride_sample(PED, 1000+i*33, 17)
        result = draw(True)
        if abs(struct.unpack_from("<f", result, 32+48*8+12)[0]-(.3+reach/2)) > .0001:
            raise ValueError("elbow opened on a narrow step or an already extended arm")
    mem = original
    memory[WORLD:WORLD+n*64] = mem[WORLD]

    for step in (16, 33, 50):
        peaks = []
        for duration in (250, 1000, None):
            dll.gta4_stride_sample(0, 0, 0)
            for i in range(-round(600/step), 1):
                sample(1000+i*step, i*.0036*step, 0)
            if duration is None:
                # Moving across the original line for a second, then a short
                # push, must not reuse momentum from the old run.
                y = 0
                for t in range(step, 1400, step):
                    speed = 2.25 if t < 1000 else 3.2 if t < 1090 else 0
                    y += .001*step*speed
                    sample(1000+t, 0, y)
                    draw(False)
                continue
            x = peak = 0
            for t in range(step, round(duration*4/9)+250, step):
                speed = max(0, 3.6*(1-t/duration))
                x += .001*step*speed
                sample(1000+t, x, 0)
                result = draw(speed < 2.)
                peak = max(peak, struct.unpack_from("<f", result, 32+48*4+12)[0])
            peaks.append(peak)
        if not (.065 < peaks[0] < .082 and .017 < peaks[1] < .026):
            raise ValueError(f"unexpected braking curve {peaks}")
        print("brake", step, "ms head mm for 250/1000 ms", [round(d*1000, 1) for d in peaks])

    # CPed render submission uses E4C9C0. Give it two different skeletons
    # and keep the fragment cache at an independent address.
    frag, cache, link = DATA+0x21000, DATA+0x22000, DATA+0x23000
    for direct, owner, flags, expected in ((SKEL, 0, None, SKEL), (0, frag, None, SKEL),
                                           (SKEL+512, frag, 0x30000000, SKEL),
                                           (SKEL, frag, 0x10000000, 0)):
        state = {PED: words(0x182BBCC), PED+0x100: words(direct), PED+0x7B4: words(owner),
                 frag: words(0x186994C), frag+0x5C: words(0 if flags is None else link),
                 frag+0x64: words(cache, 0, link), cache+0x160: words(SKEL),
                 link: words(cache, 0, flags or 0)}
        actual = reference(dict(va=0xE4C9C0, args=[], name="player skin", ecx=PED,
                                mem=state, out=[]), image)["eax"]
        if actual != expected:
            raise ValueError(f"unexpected CE player skeleton {actual:x}")
        for address, data in state.items():
            memory[address:address+len(data)] = data
        dll.gta4_stride_sample(0, 0, 0)
        for i in range(-6, 1):
            sample(1000+i*33, 0, i*.12)
        sample(1033, 0, 0)
        draw(actual == SKEL)
    memory[PED+0x7B4:PED+0x7B8] = words(0)
    print("CPlayerPed direct, fragment, redirected and unavailable skin passed")

    memory[MAT:MAT+64] = matrix(0, 0, 0)
    for step in (16, 33, 50):
        for gait in (2, 3, 4):
            clock = breaths(image, gait, step)
            for block in (("none", "speech", "walk") if gait == 4 else ("none",)):
                dll.gta4_stride_sample(0, 0, 0)
                peaks = []
                previous = 0
                for i, state in enumerate(clock):
                    ms = i*step
                    speaking = ms > 1000 and block == "speech"
                    walk = max(0, ms-1000)*.0015 if block == "walk" else 0
                    memory[MAT:MAT+64] = matrix(0, walk, 0)
                    memory[PED+0x5D0:PED+0x5D4] = words(speaking)
                    memory[PED+0xB20:PED+0xB28] = state
                    dll.gta4_stride_sample(PED, ms, 8)
                    t, period = struct.unpack("<ff", state)
                    if previous < .5 <= t/period and ms > 300:
                        result = draw(gait == 4 and not speaking and not walk)
                        peaks.append(struct.unpack_from("<f", result, 32+48*7+28)[0])
                    previous = t/period
                draw(False)
                if gait == 4 and block == "none":
                    if not (len(peaks) == 4 and .029 > peaks[0] > peaks[1] > peaks[2] > peaks[3] > 0):
                        raise ValueError(f"unexpected recovery {peaks}")
                    print("exhale", step, "ms arm origin mm", [round(d*1000, 1) for d in peaks])
    memory[PED+0x5D0:PED+0x5D4] = words(0)

    for step in (16, 33, 50):
        for flags in (0, 4, 5, 21):
            dll.gta4_stride_sample(0, 0, 0)
            x = y = yaw = 0.
            ms = 1000

            def stride(rate, duration, speed=3.6, lock=False):
                nonlocal x, y, yaw, ms
                for _ in range(round(duration/step)):
                    yaw += rate*step*.001
                    c, s = math.cos(yaw), math.sin(yaw)
                    x += speed*step*.001*s
                    y += speed*step*.001*c
                    memory[MAT:MAT+64] = matrix(x, y, 0, ((c, -s, 0), (s, c, 0), (0, 0, 1)))
                    ms += step
                    if lock:
                        dll.gta4_stride_approach(PED, ms, 1)
                    else:
                        dll.gta4_stride_sample(PED, ms, flags)

            def shoulder_turn(active=bool(flags)):
                head = struct.unpack_from("<12f", draw(active), 32+48*4)
                return head[3]*math.cos(yaw) - head[7]*math.sin(yaw)

            stride(0, 300)
            draw(False)
            stride(3, 500)
            right = shoulder_turn()
            # A pose with an existing lean must not receive the full bank again.
            p = WORLD+64*4+48
            saved = memory[p:p+12]
            memory[p:p+12] = floats(12+.21*math.cos(yaw), 5-.21*math.sin(yaw), 4.65)
            draw(False)
            memory[p:p+12] = saved
            stride(-3, 150)
            if flags and not shoulder_turn() < 0:
                raise ValueError("lean remained on the wrong side after reversing direction")
            stride(-3, 350)
            left = shoulder_turn()
            if flags and not (.102 < right < .105 and -.105 < left < -.102):
                raise ValueError(f"unexpected turn {right} {left}")
            stride(0, 120, 0)
            head = struct.unpack_from("<12f", draw(bool(flags)), 32+48*4)
            if (math.hypot(head[3], head[7]) > .09) != bool(flags & 1):
                raise ValueError("unexpected stop after turn")
            stride(0, 800, 0)
            draw(False)
            if flags == 4:
                print("turn", step, "ms head %.1f and %.1f mm" % (1000*right, 1000*left))
            if flags == 21:
                # LT for a single moving step. The opening punch can
                # precede braking, while the bank is still visible.
                for rate, target in ((1.25, C), (-1.25, C), (1.25, C+4)):
                    dll.gta4_stride_sample(0, 0, 0)
                    stride(rate, 500, 4.)
                    memory[PED+0x398:PED+0x39C] = words(C)
                    stride(0, step, 4., lock=True)
                    before = shoulder_turn()
                    if not .038 < abs(before) < .068 or before*rate < 0:
                        raise ValueError(f"unexpected bank under LT: {before}")
                    memory[PED+0x398:PED+0x39C] = words(target)
                    for age in range(step, 125+step, step):
                        dll.gta4_stride_guard(PED, ms+age, 0xD89A7251, 4)
                        expected = before*max(0., 1-age/100) if target == C else 0
                        actual = shoulder_turn(None if expected else False)
                        if abs(actual-expected) > .002:
                            raise ValueError(f"bank interrupted at {age} ms: {actual}")
                    memory[PED+0x398:PED+0x39C] = words(0)

    # Carry the actual two-leg CE history, never infer contact from
    # the synthetic skin. Use its neutral torso to measure just the tilt.
    template = legs.scene(image)
    ik = PED + 0xBB0
    memory[ik+64:ik+68] = words(PED)
    for levels, side in (((-.16, 0), -1), ((0, -.16), 1), ((.16, 0), 0),
                         ((-.16, -.16), 0), ((-.04, 0), 0), ((0, 0), 0)):
        history = legs.INITIAL
        dll.gta4_stride_sample(0, 0, 0)
        for i in range(7):
            height = levels if i >= 2 else (0, 0)
            history, _, _ = legs.advance(image, template, history, height, .04*i, hz=30)
            memory[ik+256:ik+256+len(history)] = history
            memory[MAT:MAT+64] = matrix(0, .04*i, 0)
            dll.gta4_stride_sample(PED, 5000+i*33, 2)
        result = draw(bool(side))
        dx = struct.unpack_from("<f", result, 32+48*4+12)[0]
        if side and not .048 < side*dx < .060:
            raise ValueError(f"unexpected side at {levels}: {dx}")
        dll.gta4_stride_sample(PED, 5198, 1)
        draw(False)
        print("support", levels, "extra lateral head travel %.1f mm" % (dx*1000))

    # A finite edge produces an oblique sweep normal before the lower
    # landing. Stop translating precisely when the foot clears the lip.
    scene = edge.scene(image)
    scene[edge.BODIES[0]+16] = matrix(0, 0, -.26)
    scene[edge.BASE+0xD735BC] = floats(1/30)
    for rotation, end, side in ((.8, .04, 1), (-.8, .04, -1), (.6, .06, 0)):
        c, s = math.cos(rotation), math.sin(rotation)
        scene[edge.BODIES[1]+16] = matrix(-s*.35, .19+c*.35, -.13,
                                          ((c, s, 0), (-s, c, 0), (0, 0, 1)))
        history = legs.INITIAL
        dll.gta4_stride_sample(0, 0, 0)
        for i in range(-6, 5):
            y = end-.04*min(i, 0)
            history, _, _, _ = edge.advance(image, scene, history, y, (0, 1))
            memory[ik+256:ik+256+len(history)] = history
            memory[MAT:MAT+64] = matrix(0, y, 0)
            dll.gta4_stride_sample(PED, 5000+i*33, 2)
            if i <= 0 or not side:
                draw(False)
        result = draw(bool(side))
        dx = struct.unpack_from("<f", result, 32+48*4+12)[0]
        if side and not .048 < side*dx < .060:
            raise ValueError(f"lost support at the edge {rotation}: {dx}")
        print("stopped at edge", rotation, "rad head %.1f mm" % (dx*1000))

    # Avenue R2 climbs 522 mm in 5.431 m. Retain the two CE sweeps
    # on a tilted upper face, then feed their normals to a running rig.
    scene[edge.BODIES[0]+16] = matrix(0, 0, -.24)
    slope = .522/5.431
    c = 1/math.hypot(1, slope)
    s = c*slope
    scene[edge.BODIES[1]+16] = matrix(0, 0, -.13/c, ((1, 0, 0), (0, c, s), (0, -s, c)))
    ramp, _, _, _ = edge.advance(image, scene, legs.INITIAL, 0, (0, 1))
    for step in (16, 33, 50):
        for grade, gait, flags, normals, active in (
                (slope, 4, 6, ramp, True), (slope, 3, 15, ramp, True),
                (slope, 4, 2, ramp, False), (slope, 4, 4, ramp, False),
                (slope, 2, 6, ramp, False), (0., 4, 6, ramp, False),
                (slope, 4, 6, ramp[:32]+floats(0), False),  # no IK weight
                (slope, 4, 6, ramp[:16]+floats(0, 0, 1), False),
                (-slope, 4, 6, floats(0, s, c, 0)*2, False),
                (slope, 4, 6, floats(-s, 0, c, 0)*2, False)):
            dll.gta4_stride_sample(0, 0, 0)
            memory[ik+256:ik+256+len(ramp)] = ramp
            memory[ik+256:ik+256+len(normals)] = normals
            memory[PED+0xB80:PED+0xB84] = words(gait)
            for t in range(0, 700, step):
                y = .00514*t
                memory[MAT:MAT+64] = matrix(0, y, y*grade)
                dll.gta4_stride_sample(PED, 5000+t, flags)
            out = draw(active)
            if active:
                head = struct.unpack_from("<12f", out, 32+48*4)
                forward = head[7]+(.5*head[6] if bind else 0)
                if not .055 < forward < .075:
                    raise ValueError(f"unexpected uphill lean at {step} ms: {forward}")
                p = WORLD+64*4+48
                saved = memory[p:p+12]
                memory[p:p+12] = floats(12, 5.21, 4.65)
                draw(False)  # IV is already leaning into the hill.
                memory[p:p+12] = saved
                print("uphill", step, "ms head %.1f mm" % (1000*forward))
            for t in range(t+step, 1550, step):
                memory[MAT:MAT+64] = matrix(0, .00514*t, y*grade)
                dll.gta4_stride_sample(PED, 5000+t, flags)
            draw(False)

    car = DATA+0x20000
    mixer, node = car+0x2000, car+0x4000
    memory[PED+0x78:PED+0x7C] = words(mixer)
    memory[PED+0xB30:PED+0xB34] = words(car)
    memory[car+32:car+36] = words(MAT)
    for driver in (False, True):
        memory[car+0xF50:car+0xF54] = words(PED if driver else PED+1024)
        for step in (16, 33, 50):
            def seated(ms, speed, yaw=0.):
                c, s = math.cos(yaw), math.sin(yaw)
                memory[MAT:MAT+64] = matrix(0, 0, 0, ((c, -s, 0), (s, c, 0), (0, 0, 1)))
                dll.gta4_stride_seated(PED, ms, ctypes.c_float(speed), 1)

            memory[PED+0x26C] = 4
            seated(0, 10)
            seated(step, 10)
            draw(False)
            for i in range(1, round(400/step)+1):
                seated((i+1)*step, 10-.006*i*step)
            brake = draw(True, driver)
            travel = struct.unpack_from("<f", brake, 32+48*4+28)[0]
            expected = (.028, .031) if driver else (.060, .065)
            if not expected[0] < travel < expected[1]:
                raise ValueError(f"unexpected braking travel {travel}")
            seated((i+2)*step, 0)  # Impulse outside the ordinary driving range.
            draw(False)
            for j in range(1, round(400/step)+2):
                seated(2000+j*step, 10, .0005*j*step)
            turn = draw(True, driver)
            if struct.unpack_from("<f", turn, 32+48*4+12)[0] >= -.02:
                raise ValueError("leaned into the turn")
            memory[PED+0x26C] = 0
            seated(2000+(j+1)*step, 10)
            draw(False)
            print("driver" if driver else "passenger", step, "ms brake %.1f mm" % (travel*1000))

            memory[PED+0x26C] = 4
            for lateral, flags, side in ((False, 1, 1), (False, 2, 1), (True, 3, -1)):
                def slope(t, angle):
                    c, s = math.cos(angle), side*math.sin(angle)
                    axes = (((c, 0, s), (0, 1, 0), (-s, 0, c)) if lateral else
                            ((1, 0, 0), (0, c, s), (0, -s, c)))
                    memory[MAT:MAT+64] = matrix(0, 0, 0, axes)
                    dll.gta4_stride_seated(PED, t, ctypes.c_float(8), flags)

                slope(0, -.10)
                slope(step, -.10)
                draw(False)  # Enable while already on a constant grade.
                for i in range(1, round(100/step)+1):
                    slope((i+1)*step, -.10+i*.001*step)
                result = draw(flags != 1, driver)
                offset = 32+48*4+(12 if lateral else 28)
                displacement = side*struct.unpack_from("<f", result, offset)[0]
                limits = (.008, .015) if driver else (.025, .045)
                if flags != 1 and not limits[0] < displacement < limits[1]:
                    raise ValueError(f"unexpected seat correction {displacement}")
                for j in range(1, round(600/step)+1):
                    slope((i+1+j)*step, -.10+i*.001*step)
                draw(False)
            print("driver" if driver else "passenger", step, "ms bank %.1f mm" % (displacement*1000))

    memory[PED+0x26C] = 4
    memory[car+0xF50:car+0xF54] = words(PED+1024)
    memory[mixer+0x1A28:mixer+0x1A2C] = words(node)
    memory[node+0x44:node+0x4C] = words(node+0x100, 1)
    for name, clip in vehicle_clips(image):
        for weight, group in ((1., 81), (.5, 132), (1., 47)):
            memory[node+0x10:node+0x18] = words(clip, group)
            memory[node+0x5C:node+0x60] = floats(weight)
            dll.gta4_stride_seated(0, 0, ctypes.c_float(0), 0)
            for i in range(13):
                memory[MAT:MAT+64] = matrix(0, 0, 0)
                dll.gta4_stride_seated(PED, i*33, ctypes.c_float(10-.198*i), 1)
            room = 1 if name == "sit_pass" or group == 47 else 1-weight
            result = draw(bool(room))
            travel = struct.unpack_from("<f", result, 32+48*4+28)[0]
            if abs(travel-.0634*room) > .0005:
                raise ValueError(f"{name} group {group} weight {weight} travel {travel}")
    print("vehicle clip priority, partial blend and unrelated group passed")
    memory[PED+0x26C] = 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    image = ce_jit.read_image(parser.parse_args().pe)
    with tempfile.TemporaryDirectory() as work:
        dll, memory = native(Path(work))
        receive(image, dll, memory)
        for n in (80, 90):
            sleeves(image, dll, memory, n)
            for bind in (False, True):
                check(image, dll, memory, n, bind)
