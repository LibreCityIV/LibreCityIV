"""CE x86. Carry a pedestrian through the half-step handoff without setting phase."""
import argparse
import gc
from pathlib import Path
import struct

import ce_cfg
import ce_jit
import motion_avoid_task as task
from ce_cases import _floats as floats, _words as words
from motion_avoid_task import A, B, G, MANAGER, MIXER, TICK, u32

# Three successive calls from the mixer. Time in seconds, passed by value.
BLEND, ADVANCE, REMOVE = 0x14E7AE0, 0x14E7FE0, 0x14E6A60
DT = floats(.033)
DT_ARG = int.from_bytes(DT, "little")


def run(image, tables, groups, seed, dive, carry):
    case = task.scene(tables, groups, 224., 0., dive, True, 47)
    case["mem"].update({G + 20: words(seed), 0x1B035BC: DT})

    def call(state, va, owner, args, extra=None):
        probe = task.resume(case, state, va, owner, args, extra)
        return task.execute(probe, image)[0]["out"][0]

    state = call(task.execute(case, image)[0]["out"][0], TICK, MANAGER, [])
    anim = u32(state, u32(state, A + 8) + 20)
    clip = u32(state, anim + 0x40)
    extra = {clip + 12: floats(1.)}  # synthetic one-second clip
    switch = None
    for frame in range(1, 41):
        state = call(state, BLEND, MIXER, [DT_ARG], extra)
        extra = None
        state = call(state, ADVANCE, MIXER, [B, DT_ARG])
        state = call(state, REMOVE, MIXER, [])
        phase, prev, rate, weight = struct.unpack_from("<4f", state, anim + 0x4C - A)
        if switch and frame == switch[0] + 1:
            if weight != 1 or prev != switch[1]:
                raise ValueError("the new player lost phase or weight")
            switch += (phase - prev,)
        prior = u32(state, A + 8)
        state = call(state, TICK, MANAGER, [])
        child = u32(state, A + 8)
        if child == prior:
            continue
        if u32(state, child) == tables["CTaskSimpleGetUp"]:
            if phase != 1 or task.movement(state) != bytes(16):
                raise ValueError("unexpected recovery")
            return frame, switch, u32(state, G + 20)
        if (switch or dive or u32(state, child) != tables["CTaskSimpleRunNamedAnim"]
                or not prev <= .5 < phase or weight != 1):
            raise ValueError("unexpected handoff")
        switch = (frame, phase, phase - prev)
        anim = u32(state, child + 20)
        if (u32(state, anim + 0x40) != clip or task.movement(state) != task.MOVEMENT
                or struct.unpack_from("<f", state, anim + 0x54 - A)[0] != 1):
            raise ValueError("expected same clip at unit speed")
        if carry:
            extra = {anim + 0x54: floats(rate)}
    raise ValueError("step did not complete")


def check(image):
    tables = {t["class_name"].removeprefix(".?AV").removesuffix("@@"): int(t["vtable_va"], 16)
              for t in ce_cfg.runtime_tables()}
    groups = task.registry(image)
    for seed, dive, expected in ((1, 0, (32, 34)), (10000, 0, (29, 28)), (1, 1, (34, 34))):
        stock, trial = (run(image, tables, groups, seed, dive, carry) for carry in (False, True))
        if (stock[0], trial[0]) != expected or stock[2] != trial[2]:
            raise ValueError("unexpected recovery tick or random state")
        if dive:
            if stock != trial or stock[1] is not None:
                raise ValueError("dive should have no handoff")
        else:
            before, after = stock[1], trial[1]
            if (before[:3] != after[:3] or abs(before[2] - before[3]) < .003
                    or abs(before[3] - .033) > 1e-6 or abs(after[2] - after[3]) > 1e-6):
                raise ValueError("expected only the carry trial to maintain phase increment")
        print("seed", seed, "dive", dive, "handoff and phase increments", stock[1], trial[1],
              "recovery ticks", stock[0], trial[0])
        gc.collect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    check(ce_jit.read_image(parser.parse_args().pe))
