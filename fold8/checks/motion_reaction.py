"""Private PC CE probe. Distinguish the start of a reaction from target updates."""
import argparse
from pathlib import Path
import struct

from ce_cases import BASE, DATA, ESP, _floats as floats, _words as words, reference
import ce_jit


# RVAs in the CE image accepted by ce_jit. A real message builder and dispatcher
# deliver to a synthetic receiver. No physics integration or character assets.
STEP = BASE + 0x8E2580
SEND = BASE + 0x41CD70
SINK = BASE + 0x2C9A0  # empty callee with three arguments
TLS = BASE + 0xA049C6
NOW = BASE + 0xD735B4
(SERVICE, PED, TASK, HANDLE, WORLD, ROOT, V, AGENT, TABLE, POOL, ENTRY, LISTENER,
 OTHER, POSE, TAGS, BONES, VIEW, THREAD) = (DATA + 0x2000 * i for i in range(18))


def matrix(x, y, z):
    return floats(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1)


def scene(flinch):
    # The first slot returns a task ID. The others are start, update and finish test.
    methods = ((0xC7CE0, 0x8E9090, 0x8DE170, 0x8E0030) if flinch else
               (0x6820C0, 0x8E7750, 0x8DCD50, 0x8DFEF0))
    task = bytearray(0xF0)
    struct.pack_into("<I", task, 0, V)
    struct.pack_into("<H", task, 0x20, 500)
    struct.pack_into("<I", task, 0x28 if flinch else 0xE0, 1 if flinch else 2)  # MELEE
    mem = {
        PED: words(V + 0x300), PED + 0x20: words(VIEW), VIEW: matrix(0, 0, 0),
        PED + 0x224: words(ROOT + 256), PED + 0x7B4: words(HANDLE), HANDLE: words(V + 0x100),
        V + 0x150: words(BASE + 0x1680), V + 0x3A0: words(BASE + 0x1680),
        BASE + 0x14B9B1C: words(WORLD), WORLD: words(ROOT), ROOT + 12: words(SERVICE),
        SERVICE + 8: words(TABLE, 0, POOL), POOL + 4: words(1, 1, AGENT), AGENT: words(1991),
        TABLE + 4: words(1, 1, ENTRY), ENTRY + 4: words(0x79, LISTENER),
        LISTENER: words(V + 0x200), V + 0x21C: words(SINK), THREAD + 0x14: words(1),
        OTHER: words(V + 0x300), OTHER + 0x20: words(VIEW + 64), OTHER + 0x28: words(192),
        VIEW + 64: matrix(-.66, -1.11, 0), POSE + 4: words(TAGS), POSE + 0x14: words(BONES),
        TAGS + 0x1C: words(2, TAGS + 128, 2), TAGS + 128: struct.pack("<4H", 1204, 0, 1205, 1),
    }
    mem.update({V + k: words(BASE + v) for k, v in zip((12, 104, 108, 112), methods)})
    if flinch:
        # Force the optional timed lean, with both ends of its random range equal.
        mem[BASE + 0x131CE4C + 56] = bytes([1])
        mem[BASE + 0x131CE3C + 56] = words(75, 75)
    return task, mem


def read_fields(cpu, packet):
    count = int.from_bytes(cpu.mem_read(packet + 0xCC0, 4), "little")
    if count > 48:
        raise ValueError("unexpected message capacity")
    fields = {}
    for i in range(count):
        raw = bytes(cpu.mem_read(packet + 68 * i, 68))
        key = raw[4:36].split(b"\0")[0].decode("ascii")
        if key not in ("start", "pos", "headLookPos", "dir"):
            continue
        kind = int.from_bytes(raw[:4], "little")
        if key in fields or kind != (3 if key == "start" else 5):
            raise ValueError(f"duplicate or mistyped field {key}")
        fields[key] = raw[36] if key == "start" else raw[36:48]
    return fields


def advance(image, task, mem):
    from unicorn import x86_const as x86

    sent, received = [], []

    def observe(cpu, pc, _size, _context):
        if pc == STEP:
            cpu.mem_map((ESP & ~4095) - 0x4000, 0x4000)
        if pc not in (SEND, SINK, TLS):
            return
        sp = cpu.reg_read(x86.UC_X86_REG_ESP)
        if pc == TLS:
            # Supply only the test thread's storage. CE still chooses the side.
            cpu.reg_write(x86.UC_X86_REG_EAX, THREAD)
            cpu.reg_write(x86.UC_X86_REG_EIP, int.from_bytes(cpu.mem_read(sp, 4), "little"))
            cpu.reg_write(x86.UC_X86_REG_ESP, sp + 4)
        elif pc == SEND:
            name = int.from_bytes(cpu.mem_read(sp + 4, 4), "little")
            sent.append(bytes(cpu.mem_read(name, 48)).split(b"\0")[0].decode("ascii"))
        else:
            agent, _, packet = struct.unpack("<III", cpu.mem_read(sp + 4, 12))
            if agent != 1991 or len(sent) != len(received) + 1:
                raise ValueError("unexpected delivery")
            received.append((sent[-1], read_fields(cpu, packet)))

    mem[TASK] = bytes(task)
    carry = [(TASK, len(task)), (PED + 0x29C, 4), (PED + 0x7BC, 4), (THREAD + 0x14, 4)]
    case = dict(name="reaction", va=STEP, ecx=TASK, mem=mem, args=[PED], out=carry)
    result = reference(case, image, instruction_hook=observe)
    if len(sent) != len(received):
        raise ValueError("undelivered command")
    for (p, _), value in zip(carry, result["out"]):
        mem[p] = value
    task[:] = mem[TASK]
    return received, result["eax"] & 255


def check(image):
    calls = packets = 0
    for flinch in (False, True):
        task, mem = scene(flinch)
        key = "pos" if flinch else "headLookPos"
        topic = "upperBodyFlinch" if flinch else "bodyBalance"
        for tick, ms in enumerate((0, 0, 33, 75, 76, 100)):
            mem[NOW] = words(1000 + ms)
            neck, head = (.2 + tick * .1, -.7, 1.48), (.72, -.66, 1.73 - tick * .1)
            mem[BONES] = matrix(*neck) + matrix(*head)
            mem[OTHER + 0x100] = words(POSE if tick != 2 else 0)
            struct.pack_into("<I", task, 0x2C if flinch else 0x28, OTHER if tick < 4 else 0)
            got, done = advance(image, task, mem)
            calls += 1
            packets += len(got)
            target = floats(-.66, -1.11, 0) if tick == 2 else floats(*(neck if flinch else head))
            want = []
            if not tick:
                want = [("stopAllBehaviours", {}), (topic, {"start": 1, key: target})]
                if flinch:
                    want.extend([("bodyBalance", {"start": 1}), ("leanInDirection", {"start": 1})])
                else:
                    want.append(("configureBalance", {}))
            if tick < 4 and (flinch or tick):
                want.append((topic, {key: target}))
            if flinch and ms == 76:
                want.append(("leanInDirection", {"start": 0}))
            if flinch and not tick:
                if len(got) != len(want) or "dir" not in got[3][1]:
                    raise ValueError("missing timed lean")
                direction = struct.unpack("<fff", got[3][1].pop("dir"))
                if not (direction[0] < 0 < direction[1] and direction[2] == 0):
                    raise ValueError("unexpected lean direction")
            if done or got != want or task[0x24:0x28] != words(1000):
                raise ValueError(f"{topic} tick {tick}: {got!r} != {want!r}")
    return calls, packets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    calls, packets = check(ce_jit.read_image(parser.parse_args().pe))
    print(f"PASS CE x86: {calls} steps, {packets} messages, including same-tick aim and lean expiry")
