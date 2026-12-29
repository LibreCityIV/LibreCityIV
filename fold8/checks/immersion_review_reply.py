"""Private CE replay of two independent controls and the recoil clock. No game launch."""
import argparse
from itertools import accumulate, cycle, islice
from pathlib import Path

import ce_jit
from motion_ce import A, C, D, clock, floats, reference, sample, words


def control(image, stamps, command, limit):
    # Oldest to newest. One pulse at t=0, guard down strictly before it.
    ring = bytearray(512)
    values = []
    edge = stamps.index(0)
    for i, t in enumerate(stamps):
        values.append(255 * int(t < 0 if command == 6 else t == 0))
        slot = 8 * ((i - edge - 1) % 64)
        ring[slot:slot + 8] = words(values[-1], 10000 + t)
    binding = {1: 59, 2: 60, 6: 63}[command]
    predicate = words(1, command, 2 if command == 6 else 5) + floats(0, 0, limit / 1000)
    state = bytes(values[-2:][::-1]) + words(slot // 8, D)
    mem = {C: predicate, D: bytes(ring), A + 0x2698 + 16 * binding + 6: state}
    query = sample(0x99D6A0, "input", C, [A, 0, 0], mem)
    return bool(reference(query, image)["eax"] & 255)


def recoil(image, t, step):
    case = clock(t / 1000, step / 1000)
    case["mem"][C] = words(0, 0x143, 1) + floats(.297, .396) + words(1, 0)
    return bool(reference(case, image)["eax"] & 255)


def check(image):
    # Rotate the same periodic clock relative to the simultaneous input.
    for pattern, expected in [((33,), 1), ((33, 33, 34), 3), ((34,) * 3 + (33,) * 6, 5),
                              ((16, 17, 17), 3), ((17,) * 6 + (16,) * 3, 5)]:
        passed = 0
        for start in range(len(pattern)):
            steps = pattern[start:] + pattern[:start]
            history = [-steps[0] - i * steps[-1] for i in reversed(range(63))]
            for i, age in enumerate(accumulate(islice(cycle(steps), 16))):
                history.append(age - steps[0])
                if age < 170:
                    continue
                strike, other, old, new = (control(image, history[-64:], cmd, ms)
                                           for cmd, ms in [(1, 200), (2, 200), (6, 200), (6, 197)])
                if (strike, other, old, new) != (age <= 200, age <= 200, age > 200, age > 197):
                    raise ValueError(f"control mismatch: {steps}, age {age}")
                if strike and new:
                    if not recoil(image, 132 + history[-1], steps[i % len(steps)]):
                        raise ValueError("outside recoil window")
                    passed += 1
                if age > 200:
                    break
        if passed != expected:
            raise ValueError(f"unexpected overlap count for {pattern}: {passed}")
        print(pattern, passed, "/", len(pattern))
    valid = [i for i in range(2, 9) if recoil(image, (i + 5) * 33, 33)]
    if valid != [4, 5, 6]:
        raise ValueError(f"unexpected recoil offsets {valid}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(ce_jit.read_image(parser.parse_args().game / "GTAIV.exe"))
