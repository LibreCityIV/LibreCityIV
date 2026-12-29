"""Private CE replay. Ask the original press scan for its optional timestamp."""
import argparse
from itertools import accumulate, cycle, islice
from pathlib import Path

from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP

import ce_jit
from motion_ce import C, DATA, clock, floats, reference, words
from motion_guard_reply import accepts, guard, request, roster, rows

STAMP = DATA + 0x32000


def number(cpu, address, size=4):
    return int.from_bytes(cpu.mem_read(address, size), "little")


def interval(cpu, strike, block):
    # Fail back to reply's 200 ms if the clocks cannot be compared. Follow
    # each ring's own head, checking only as far as the returned timestamp.
    before = number(cpu, STAMP)
    rings = [(number(cpu, p + 8, 1), number(cpu, p + 12)) for p in (strike, block)]
    if not before or any(head >= 64 or not ring for head, ring in rings):
        return 200
    def stamps(i):
        return [number(cpu, ring + 8 * ((head - i) % 64) + 4) for head, ring in rings]

    previous = None
    for i in range(64):
        a, b = stamps(i)
        if a != b or a < before or (previous is not None and a >= previous):
            return 200
        if not i:
            now = a
        if a == before:
            # A second identical timestamp might be the actual older
            # sample. In that case the order cannot be inferred by time.
            if i == 63 or max(stamps(i + 1)) >= before:
                return 200
            return now - before - 1 if 0 < now - before <= 200 else 200
        previous = a
    return 200


def ordered(image, case):
    # Only the two generated reply fixtures use this hook. Both scans and
    # the final AND still execute in CE. No instructions are replaced.
    pad = case["args"][-2]
    strike = None

    def observe(cpu, pc, size, data):
        nonlocal strike
        if pc not in (0x13D9C00, 0x172F170):
            return
        sp, control = cpu.reg_read(UC_X86_REG_ESP), cpu.reg_read(UC_X86_REG_ECX)
        if pc == 0x13D9C00:
            if (control - pad - 0x2698) not in (59 * 16, 60 * 16) or number(cpu, sp + 8):
                raise ValueError("unexpected pressed query")
            strike = control
            cpu.mem_write(sp + 8, words(STAMP))
        else:
            if not strike or control != pad + 0x2698 + 63 * 16 or number(cpu, sp + 4) != 200:
                raise ValueError("unexpected heldUp query")
            cpu.mem_write(sp + 4, words(interval(cpu, strike, control)))

    result = reference(dict(case, out=[(STAMP, 4)]), image, instruction_hook=observe)
    return bool(result["eax"] & 255), int.from_bytes(result["out"][0], "little")


def recoil(image, t, step):
    case = clock(t / 1000, step / 1000)
    case["mem"][C] = words(0, 0x143, 1) + floats(.297, .396) + words(1, 0)
    return bool(reference(case, image)["eax"] & 255)


def controls(image, rule, full):
    # A one-ms gap between the last up and the first down of the punch.
    # A is still down during that punch. The fixed 197 ms test misses it.
    ages = [0, 33, 66, 99, 132, 198] + list(range(199, 199 + 58 * 33, 33))
    if not reference(request(full, ages, 5, 4), image)["eax"] & 255:
        raise ValueError("missing short-gap counterexample")
    if not ordered(image, request(rule, ages, 5, 5))[0]:
        raise ValueError("lost valid one-ms transition")
    mismatch = request(rule, ages, 5, 5)
    mismatch["mem"][DATA + 0x31000 + 4] = words(9999)
    duplicate = ages.copy()
    duplicate[6] = duplicate[5]
    for bad in (request(rule, ages, 5, 4), request(rule, ages, 5, 5, rearm=True),
                request(rule, ages, 6, 7), request(rule, duplicate, 5, 4), mismatch):
        if ordered(image, bad)[0]:
            raise ValueError("late release, rearm, expiry or ambiguous chronology")


def follow_up(image, stock, reply, full, name):
    """Bound reuse of the same edge. Do not invent a hit to start recoil."""
    rule = reply[name]
    hook = stock[rule[39]]
    recoil_action = stock[hook[34]]
    recovery = stock[recoil_action[39]]
    uppercut = stock[recovery[34]]
    for row in (hook, recoil_action, recovery, uppercut):
        if row != reply[row[0]] or row != full[row[0]]:
            raise ValueError("changed stock follow-up")
    if (recoil_action[8] != "1" or uppercut[16:20] != rule[16:20]
            or any(r[36:40:2] != ["None", "None"] for r in (hook, recovery))):
        raise ValueError("expected only contact recoil, then a strike on the same button")
    for step, early, remaining in ((16, 10, 16), (33, 5, 0), (34, 4, 0)):
        ages = [step * i for i in range(64)]
        for at, age, tail in ((132, early, remaining), (300, 0, (200 // step - 1) * step)):
            first = at + step * age
            if not recoil(image, first, step) or (age and recoil(image, first - step, step)):
                raise ValueError("unexpected first overlap")
            if (not ordered(image, request(rule, ages, age, age))[0]
                    or not accepts(image, rule, step, age, age + 20)):
                raise ValueError("missing ordered or previously unguarded response")
            last = age + tail // step
            if (not accepts(image, uppercut, step, last, last)
                    or accepts(image, uppercut, step, last + 1, last + 1)):
                raise ValueError("unexpected remaining press history")
            print(name, uppercut[0], "step", step, "press", at, "remaining ms", tail)


def check(game):
    image = ce_jit.read_image(game / "GTAIV.exe")
    files = roster.loose(game)
    stock = rows(files[guard.TABLE])
    reply, full = (rows(guard.generate(files, mode)) for mode in ("reply", "full"))
    for name in ("MotionReplyR", "MotionReplyL"):
        controls(image, reply[name], full[name])
        follow_up(image, stock, reply, full, name)
    for pattern in ((33,), (33, 33, 34), (34,) * 3 + (33,) * 6, (16, 17, 17), (17,) * 6 + (16,) * 3):
        counts = [0, 0, 0]
        for offset in range(len(pattern)):
            steps = pattern[offset:] + pattern[:offset]
            # R3's press at 132 ms. Stop at the last readable sample.
            history = [t for t in accumulate(islice(cycle(steps), 16)) if t <= 200]
            elapsed = history[-1] - history[0]
            press = len(history) - 1
            ages = [history[-1] - t for t in reversed(history)]
            ages.extend(history[-1] + steps[-1] * i for i in range(64 - len(ages)))
            window = recoil(image, 132 + elapsed, ages[1])
            for side in "RL":
                name = "MotionReply" + side
                rule = reply[name]
                query = request(rule, ages, press, press)
                old = bool(reference(query, image)["eax"] & 255)
                new = bool(reference(request(full[name], ages, press, press), image)["eax"] & 255)
                trial, before = ordered(image, query)
                if old or new != (history[-1] > 197) or not trial or before != 10000 - history[-1]:
                    raise ValueError("incorrect simultaneous response or press time")
                for i, passed in enumerate((old, new, trial)):
                    counts[i] += int(window and passed)
                for release in (press - 1, press + 1, -1):
                    probe = request(rule, ages, press, release, hold=True)
                    if ordered(image, probe)[0] != (release > press):
                        raise ValueError("guard released after command or earlier release lost")
        total = 2 * len(pattern)
        if counts != [0, 10 if len(pattern) == 9 else total, total]:
            raise ValueError(f"{pattern}: unexpected recoil overlap {counts}")
        print(pattern, counts, "of", total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(parser.parse_args().game)
