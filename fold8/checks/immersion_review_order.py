"""Both reply rules see the same synthetic pad. Evaluate eligibility, never choose a move.

Releasing guard into Y then tapping B can leave both eligible. Going back
to A between them must leave only B. Never share a press stamp across rules.
"""
import argparse
from pathlib import Path

import ce_jit
from motion_ce import DATA, reference, words
from motion_guard_order import STAMP, ordered
from motion_guard_reply import guard, request, roster, rows


def history(keys, heads, ages):
    """Newest first. Begin with sustained guard. The two presses may overlap."""
    mem = {}
    controls = {}
    for key, binding, head, offset in zip("BYA", (59, 60, 63), heads, (0x30000, 0x33000, 0x31000)):
        samples = [255 * int(key in state) for state in keys]
        ring = DATA + offset
        if ring <= STAMP < ring + 512:
            raise ValueError("ring overlaps timestamp output")
        for i, value in enumerate(samples):
            mem[ring + 8 * ((head - i) % 64)] = words(value, 10000 - ages[i])
        controls[binding] = bytes([0, 0, *samples[:2]]) + words(head, ring)
    return mem, controls


def expected(keys, button, ages):
    # Find the newest rising edge and veto any guard from that sample on.
    for i, (new, old) in enumerate(zip(keys, keys[1:])):
        if ages[i+1] > 200:
            break
        if button in new and button not in old:
            return not any("A" in state for state in keys[:i+1]), 10000 - ages[i+1]
    return False, 0


def check(game):
    image = ce_jit.read_image(game / "GTAIV.exe")
    rules = rows(guard.generate(roster.loose(game), "reply"))
    trials = ("A B - Y -", "A Y - B -", "A B A Y -", "A Y A B -", "A B - A -", "A B A B -",
              "A B A AB -", "A A AB - Y", "A Y A B A", "A B Y - -", "A BY - - -", "A Y Y Y -",
              "A Y Y BY -", "A B - B -", "A - - A -", "A Y A Y -", "A Y - A Y", "A AB B B B")
    counts = [0, 0, 0]
    for heads in ((63, 1, 7), (1, 60, 62)):
        for step in (16, 33):
            ages = [0] + [i * step + i % 3 - 1 for i in range(1, 64)]
            for trial in trials:
                keys = (["A"] * 64 + trial.split())[-64:][::-1]
                rings, controls = history(keys, heads, ages)
                eligible = 0
                for button, side in (("B", "R"), ("Y", "L")):
                    case = request(rules["MotionReply" + side], ages, 0, 0)
                    pad = case["args"][-2]
                    case["mem"].update(rings)
                    for binding, data in controls.items():
                        case["mem"][pad + 0x2698 + 16 * binding + 4] = data
                    if reference(case, image)["eax"] & 255:
                        raise ValueError("unexpected ordinary reply during recent guard")
                    actual = ordered(image, case)
                    if actual != expected(keys, button, ages):
                        raise ValueError(f"{trial} / {button} / {heads} / {step}: {actual}")
                    eligible += int(actual[0])
                counts[eligible] += 1
    print("trials with zero, one or both inputs eligible", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(parser.parse_args().game)
