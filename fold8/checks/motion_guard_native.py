"""Private host trial of ce_reply.c at the CE x86 second-term return."""
import argparse
import ctypes
from itertools import accumulate, cycle, islice
from pathlib import Path
import subprocess
import sys
import tempfile

from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESP

import ce_jit
from motion_ce import A, C, DATA, floats, reference, words
from motion_guard_order import guard, recoil, request, roster, rows

ROOT = Path(__file__).resolve().parents[2]
PADS = (0x1B0E700, 0x1B15C08)
RETURN = 0x172FC06


def native(work, adaptive=False):
    lib = work / "reply.so"
    link = "-dynamiclib" if sys.platform == "darwin" else "-shared"
    subprocess.run(["clang", "-O2", "-Wall", "-Wextra", "-Werror", "-fPIC", link,
                    ROOT / "runtime/motion/ce_reply.c", "-x", "c", "-", "-o", lib],
                   input=b"unsigned char *g_gta4_mem_base;\n", check=True)
    dll = ctypes.CDLL(str(lib))
    memory = ctypes.create_string_buffer(DATA + 0x100000)
    ctypes.c_void_p.in_dll(dll, "g_gta4_mem_base").value = ctypes.addressof(memory)
    fn = dll.gta4_reply_adaptive if adaptive else dll.gta4_reply_same_sample
    fn.argtypes = [ctypes.c_uint32] * 3
    return fn, memory


def tag(image, key):
    # Use IV's name lookup on strings read from the private table.
    query = dict(name="tag", va=0x1264E50, ecx=0, args=[DATA], mem={DATA: key.encode() + b"\0"}, out=[])
    return reference(query, image)["eax"]


def fixture(rule, ids, pad, ages, press, release, **options):
    case = request(rule, ages, press, release, **options)
    old = case["args"][-2]
    case["args"][-2] = pad
    mem = case["mem"]
    for addr in list(mem):
        if old <= addr < old + 0x3000:
            mem[pad + addr - old] = mem.pop(addr)
    mem[C] = words(ids[rule[0]])
    mem[C + 4] = words(int(rule[1]))
    # Construct the actor checks as in CE's row loader. Blocking is an
    # input to the action test and distinct from holding A right now.
    case["args"][7] = 1
    mem[A + 0x1F0] = floats(200)
    mem[C + 0x13] = bytes([int(rule[7])])
    mem[C + 0x18] = floats(*(float(v) for bounds in rule[9:13] for v in bounds.split(":")))
    mem[C + 0xC8] = words(ids[rule[39]]) + mem[C + 0xC8][4:]
    return case


def trial(image, host, case):
    fn, memory = host
    base = ctypes.addressof(memory)
    saved = []
    grants = []

    def boundary(cpu, pc, size, data):
        if pc == 0x172D6A0:
            sp = cpu.reg_read(UC_X86_REG_ESP)
            saved[:] = [int.from_bytes(cpu.mem_read(sp + i, 4), "little") for i in (0, 4)]
            saved.insert(1, cpu.reg_read(UC_X86_REG_ECX))
        elif pc == RETURN and not (cpu.reg_read(UC_X86_REG_EAX) & 255):
            if saved != [RETURN, C + 0x60, case["args"][-2]]:
                raise ValueError("unexpected second term")
            for addr, n in ((C, 0xD0), (saved[2] + 0x2698, 1024), (DATA + 0x30000, 0x3200)):
                ctypes.memmove(base + addr, bytes(cpu.mem_read(addr, n)), n)
            grant = fn(*saved)
            if grant != fn(*saved) or fn(0x172FBE0, *saved[1:]):
                raise ValueError("consumed input or affected first term")
            grants.append(grant)
            if grant:
                cpu.reg_write(UC_X86_REG_EAX, cpu.reg_read(UC_X86_REG_EAX) | 1)

    result = reference(case, image, instruction_hook=boundary)
    return bool(result["eax"] & 255), sum(grants)


def controls(image, host, ids, pad, rule, hook, full, adaptive):
    def make(row=rule, release=5, **kwargs):
        return fixture(row, ids, pad, [33 * i for i in range(64)], 5, release, **kwargs)

    # Preserve CE's refusals, unrelated moves and already valid inputs.
    checks = [make(hook), make(full), make(release=4), make(release=6), make(release=-1),
              make(rearm=True), fixture(full, ids, pad, [16 * i for i in range(64)], 11, 11)]
    for addr, value in ((C, ids[hook[0]]), (C + 0xC8, 0),
                        (DATA + 0x31000 + 4, 9999),       # different clocks
                        (DATA + 0x31000 + 62 * 8, 255),  # brief return to guard
                        (DATA + 0x30000 + 62 * 8, 255)): # newer strike without release
        case = make()
        case["mem"][addr] = words(value) + case["mem"].get(addr, b"")[4:]
        checks.append(case)
    for i in ((1, 7) if adaptive else (1,)):
        duplicate = make()
        for offset in (0x30000, 0x31000):
            duplicate["mem"][DATA + offset + (64 - i) * 8 + 4] = words(10000 - 33 * (i - 1))
        checks.append(duplicate)
    # A 16 ms edge followed by 50 ms samples skips the initial grant
    # (166 -> 216). The observed order is valid only through 166.
    for i in range(5):
        ages = [j * 50 for j in range(i + 1)]
        ages.extend(50 * i + 16 * j for j in range(1, 64 - i))
        query = fixture(rule, ids, pad, ages, i, i)
        if trial(image, host, query) != ((True, 1) if adaptive and i < 4 else (False, 0)):
            raise ValueError("wrong press lifetime across a rate change")
    for case in checks:
        stock = bool(reference(case, image)["eax"] & 255)
        if trial(image, host, case) != (stock, 0):
            raise ValueError(f"{rule[0]} changed a control")
    if trial(image, host, make(hold=True)) != (True, 1):
        raise ValueError("lost fresh held strike")
    unblocked, dead, unlocked = make(), make(), make()
    unblocked["args"][7] = 0
    dead["mem"][A + 0x1F0] = floats(0)
    unlocked["args"][10] = 0
    if (trial(image, host, unblocked) != (False, 0) or trial(image, host, dead) != (False, 0)
            or trial(image, host, unlocked) != (False, 1)):
        raise ValueError("an input grant must not override actor or lock checks")
    # Invert both physical controls without changing the logical edges.
    case = make()
    for binding, offset in ((59 if rule[16] == "attack" else 60, 0x30000), (63, 0x31000)):
        control = pad + 0x2698 + binding * 16 + 4
        raw = case["mem"][control]
        case["mem"][control] = bytes([255, 0, raw[2] ^ 255, raw[3] ^ 255]) + raw[4:]
        for i in range(64):
            slot = DATA + offset + i * 8
            value = case["mem"][slot]
            case["mem"][slot] = bytes([value[0] ^ 255]) + value[1:]
    if trial(image, host, case) != (True, 1):
        raise ValueError("lost inverted bindings")


def histories():
    for pattern in ((16,), (33,), (34,), (33, 33, 34), (34,) * 3 + (33,) * 6,
                    (16, 17, 17), (17,) * 6 + (16,) * 3):
        for start in range(len(pattern)):
            steps = pattern[start:] + pattern[:start]
            yield list(accumulate(islice(cycle(steps), 16))), None
    # Expected grant time and overlap with recovery for the initial trial.
    yield [16, 50, 83, 116, 150, 183, 216], []
    yield [16, 33, 50, 66, 83, 100, 116, 133, 150, 166, 183, 216], []
    yield [33, 50, 67, 83, 100, 117, 133, 150, 167, 183, 200, 217], [(167, False)]
    yield [16, 49, 82, 115, 148, 181, 185, 195, 211], [(185, True)]


def first_reply(image, host, ids, pad, rule, adaptive):
    # transfer-y-adapt1: guard up and Y down 165 ms into block recoil.
    # Test the original window and press queries together, without a hit.
    ages = [33 * i for i in range(64)]
    window = [t for t in range(231, 430, 33) if recoil(image, t, 33)]
    for at in range(99, 364, 33):
        granted = []
        for t in window:
            if t < at:
                continue
            age = (t - at) // 33
            if trial(image, host, fixture(rule, ids, pad, ages, age, age))[0]:
                granted.append(t)
            if adaptive:
                for release in (age - 1, age + 1):
                    q = fixture(rule, ids, pad, ages, age, release)
                    if trial(image, host, q)[0] != (release > age and age <= 5):
                        raise ValueError(f"{rule[0]} wrong release order at {at}/{t}")
        valid = range(0, 166, 33) if adaptive else (165,)
        expected = [t for t in (297, 330, 363) if t - at in valid]
        if granted != expected:
            raise ValueError(f"{rule[0]} unexpected recoil overlap at {at}: {granted}")


def check(game, host, adaptive=False):
    image = ce_jit.read_image(game / "GTAIV.exe")
    files = roster.loose(game)
    stock = rows(files[guard.TABLE])
    reply, full = (rows(guard.generate(files, mode)) for mode in ("reply", "full"))
    names = ("MotionReplyR", "MotionReplyL")
    hooks = {reply[name][39] for name in names}
    actions = [r for r in stock.values() if len(r) == 42 and not r[0].startswith("//")]
    if (len(actions) != 1186 or {r[0] for r in actions if r[39] in hooks} != {"hook_R_Act", "hook_L_Act"}
            or any(r[16] in ("attack", "attack2") and r[21] == "block" for r in actions)):
        raise ValueError("unexpected stock hook or input pair")
    ids = {tagname: tag(image, tagname) for name in names
           for tagname in (name, reply[name][39], "hook_" + name[-1] + "_Act")}
    for pad, name in zip(PADS, names):
        rule = reply[name]
        controls(image, host, ids, pad, rule, stock["hook_" + name[-1] + "_Act"], full[name], adaptive)
        first_reply(image, host, ids, pad, rule, adaptive)
        for history, expected in histories():
            grants = []
            for i, t in enumerate(history):
                ages = [t - k for k in reversed(history[:i + 1])]
                ages.extend(t + 33 * j for j in range(64 - len(ages)))
                query = fixture(rule, ids, pad, ages, i, i)
                allowed, extra = trial(image, host, query)
                if allowed != bool(extra):
                    raise ValueError("unexpected unmodified response")
                if adaptive and allowed != (t <= 200):
                    raise ValueError(f"{name}/{history}: changed press lifetime at {t}")
                if extra:
                    grants.append((t, recoil(image, 132 + t - history[0], ages[1])))
                if t > 200:
                    break
            if adaptive:
                if not any(opened for _, opened in grants):
                    raise ValueError(f"{name}/{history}: missed recovery")
            elif expected is not None:
                if grants != expected:
                    raise ValueError(f"{name}/{history}: expected {expected}, got {grants}")
            elif len(grants) != 1 or not grants[0][1]:
                raise ValueError(f"{name}/{history}: expected one crossing in recovery, got {grants}")
        print(name, "adaptive" if adaptive else "initial", "validated through expiry")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--adaptive", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        check(args.game, native(Path(work), args.adaptive), args.adaptive)
