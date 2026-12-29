"""CE x86. Would refreshing both foot probes on a reversal improve support?"""
import argparse
import gc
from itertools import product
from pathlib import Path

import ce_jit
import motion_edge as edge
import motion_support as legs
from ce_cases import BASE, _floats as floats


def trace(image, template, offset, order, refresh):
    # Shift the same 160 mm step sideways to put one foot at its corner.
    mem = {**template, edge.BODIES[1] + 16: legs.matrix(offset / 1000, .54, .03),
           BASE + 0xD735BC: floats(.033)}
    state = legs.INITIAL
    result = []
    for frame, y in enumerate([0., .011] + [.005] * 5 + [0.] * 5):
        if refresh and frame == 2:
            # First tick back. Restore only the two saved probe points
            # (IK + 0x150, +0x160), leaving all weights and heights live.
            state = state[:0x50] + legs.INITIAL[0x50:]
        state, probes, z, feet = edge.advance(image, mem, state, y, order)
        if frame not in (6, 11):
            continue
        center = .0925 if refresh else (.0985 if frame == 6 else .0875)
        if any(abs(q - center) > 1e-6 for q, _ in probes):
            raise ValueError(f"unexpected support history {probes}")
        ankles = tuple(round((foot[2] - .09) * 1000) for foot in feet[::2])
        lift = round((z - 1) * 1000)
        # Separate position gates with the observed target spine height.
        narrow, wide = (legs.reply(image, z, height=h) for h in (.15, .30))
        if lift != min(ankles) or narrow != int(lift == 0) or not wide:
            raise ValueError(f"unexpected lift or vertical gate {ankles}, {lift}")
        result.append(ankles)
    return result


def check(image):
    template = edge.scene(image)
    flat, both = (0, 0), (160, 160)
    for offset, order in product((0, 431, 432, -431, -432), ((0, 1), (1, 0))):
        stock, trial = (trace(image, template, offset, order, refresh) for refresh in (False, True))
        one = (0, 160) if offset > 0 else (160, 0)
        if stock != [both if abs(offset) < 432 else one, flat]:
            raise ValueError(f"unexpected stock approach or return {stock}")
        if trial != [one if offset else both] * 2:
            raise ValueError(f"expected support to persist after a single refresh {trial}")
        print("offset mm", offset, "order", order, "ankle lift mm before and after return", stock, trial)
        gc.collect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, required=True)
    check(ce_jit.read_image(parser.parse_args().pe))
