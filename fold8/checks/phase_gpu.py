"""Offscreen Mac probe of the translated CE particle pixel shaders.

Neutral lighting, synthetic interpolants. Optional in-memory atlas probes.
Use visual_sm3.sh NEW_TEMP_DIRECTORY --metal for the pinned tools.
"""
import argparse
from collections import Counter
from itertools import product
import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile

from depth import need
import phase_rules
import phase_texels
import visual_spirv

HERE = Path(__file__).resolve().parent
MODES = ("ps", "gray", "blend", "straight")
ROWS = ((0.04, 0), (4, 0), (30, 0), (4, 1), (1, 0))  # two additional controls
BG = (32, 64, 96)
RED, GREEN, BLUE = (1, 0, 0, 1), (0, 1, 0, 1), (0, 0, 1, 1)
CLEAR, HIDDEN = (0, 0, 0, 0), (0, 0, 1, 0)
PAIRS = ((RED, GREEN), (GREEN, BLUE), (RED, RED), (RED, CLEAR), (RED, HIDDEN),
         (HIDDEN, RED), (CLEAR, HIDDEN), ((0.75, 0.25, 1, 0.5), (1, 1, 0, 0.25)),
         ((0.25, 0, 0.5, 1/255), (1, 0.125, 0, 0.75)))
CASES = list(product(PAIRS, (-0.25, 0, 0.25, 0.5, 0.75, 1, 1.25),
                     (-0.25, 0, 0.125, 0.25, 0.5, 1, 5), ((1, 1), (0.5, 0.25), (0, 0.5))))


def scales(ce, frames):
    rules = phase_rules.rules(phase_rules.load(ce)[1])
    counts = Counter()
    for row in phase_rules.archive(frames, phase_rules.registers(ce), rules):
        need(row["hybrid"] == 0 and len(row["candidates"]) == 1, "review particle candidates")
        counts[round(row["gSoftness"], 6)] += 1
    need(counts == {0.04: 4, 4: 2, 30: 1}, "review particle scales")
    return dict(counts)


def expected(mode, row, case):
    """Scalar oracle. Directly sum premultiplied contributions for straight."""
    need(mode in MODES, "unexpected shader mode")
    (a, b), phase, gap, (opacity, tint) = case
    scale, flag = row
    w = min(1, max(0, phase))
    t = w if mode in ("blend", "straight") else 0.5
    mixed = [(1-t)*x + t*y for x, y in zip(a, b)]
    rgb, alpha = mixed[:3], mixed[3]
    if mode == "gray":
        rgb = [w]*3
    else:
        if mode == "straight" and alpha:
            rgb = [((1-t)*a[3]*a[i] + t*b[3]*b[i])/alpha for i in range(3)]
        elif mode == "straight":
            rgb = list(a[:3])  # zero coverage, finite fallback
        rgb[1] *= tint
    alpha *= min(1, scale*gap**2)*opacity
    if flag:
        rgb = [v*alpha for v in rgb]
        alpha *= 0.75
    return (*rgb, alpha)


def composite(pixel):
    alpha = pixel[3]
    rgb = [round(255*alpha*c + (1-alpha)*bg) for c, bg in zip(pixel, BG)]
    return (*rgb, round(255*alpha))


def payload(cases):
    atlas = b"".join(struct.pack("<8f", *a, *b) for (a, b), *_ in cases)
    args = b"".join(struct.pack("<4f", w, gap, *color) for _, w, gap, color in cases)
    return struct.pack("<I", len(cases)) + atlas + args


def verify(mode, data, cases=CASES):
    n = len(ROWS) * len(cases)
    need(len(data) == n*20, "incomplete Metal output")
    peak, levels = 0, 0
    for i, (row, case) in enumerate(product(ROWS, cases)):
        ref = expected(mode, row, case)
        rgba = struct.unpack_from("<4f", data, 16*i)
        code = struct.unpack_from("4B", data, 16*n+4*i)
        need(all(math.isfinite(x) for x in rgba), f"nonfinite output {mode} #{i}")
        delta = max(abs(x-y) for x,y in zip(rgba, ref))
        err = max(abs(x-y) for x,y in zip(code, composite(ref)))
        need(delta < 0.00001 and err <= 1, f"unexpected {mode} #{i}: float error {delta}, RGBA8 error {err}")
        peak, levels = max(peak, delta), max(levels, err)

    return dict(max_float_error=peak, max_unorm_error=levels)


def controls(data):
    n = len(ROWS) * len(CASES)

    def sample(pair, w):
        i = len(CASES) + CASES.index((pair, w, 1, (1, 1)))  # scale 4, no depth attenuation
        return struct.unpack_from("4B", data, 16*n+4*i)

    def distance(a, b):
        return max(abs(x-y) for x,y in zip(a[:3], b[:3]))

    black, blue = (sample((RED, end), 0.5) for end in (CLEAR, HIDDEN))
    def alpha(scale, gap):
        i = len(CASES)*ROWS.index((scale, 0)) + CASES.index(((RED, RED), 0.5, gap, (1, 1)))
        return struct.unpack_from("<f", data, 16*i+12)[0]

    return dict(alpha_at_half_gap=[alpha(scale, 0.5) for scale in (4, 1)], hidden_rgb_delta=distance(black, blue),
                over_black_cell=black, over_blue_cell=blue,
                seam=distance(sample((RED, GREEN), 1), sample((GREEN, BLUE), 0)))


def atlas_probe(body, name, draw):
    # Compare only the effect of alpha weighting at the midpoint. The grid
    # spans possible consecutive neighbours, not measured playback order.
    cases = [(pair, 0.5, 5, (1, 1)) for pair in phase_texels.pairs(body, name)]
    need(len(cases) == 1728, "unexpected atlas test length")
    normal, corrected = (draw(mode, cases) for mode in ("blend", "straight"))
    for mode, data in (("blend", normal), ("straight", corrected)):
        verify(mode, data, cases)
    start = len(ROWS)*len(cases)*16
    diff = []
    for pos in range(start, start+4*len(cases), 4):
        need(normal[pos+3] == corrected[pos+3], "lost opacity")
        diff.append(max(abs(normal[pos+j]-corrected[pos+j]) for j in range(3)))
    return dict(pairs=len(cases), different_alpha=sum(a[3]!=b[3] for (a,b), *_ in cases),
                max_rgb8=max(diff), over_one=sum(d > 1 for d in diff), unchanged=diff.count(0))


def metal_probe(tools, tmp, modes):
    gpu = tmp / "probe"
    subprocess.run(["xcrun", "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fobjc-arc",
                    "-framework", "Metal", "-framework", "Foundation", HERE / "phase_metal.mm",
                    "-o", gpu], check=True)

    def draw(mode, cases=CASES):
        return subprocess.check_output([gpu, tmp / (mode+".metal")], input=payload(cases), timeout=45)

    for mode in modes:
        subprocess.run([tools / "spirv-cross", tmp / (mode+".spv"), "--msl", "--msl-version", "20300",
                        "--msl-decoration-binding", "--output", tmp / (mode+".metal")], check=True)
    return draw


def run(ce, tools, validator, frames, tmp, atlases=False):
    result = dict(samples_per_shader=len(ROWS)*len(CASES), archived_scales=scales(ce, frames) if frames else None)
    result["translation"] = visual_spirv.validate(ce, tools, validator, tmp)
    draw = metal_probe(tools, tmp, MODES)
    outputs = {}
    for mode in MODES:
        outputs[mode] = draw(mode)
        result[mode] = dict(**verify(mode, outputs[mode]), **controls(outputs[mode]))
    if atlases:
        body = phase_rules.load(ce)[1]
        result["sheets"] = {name: atlas_probe(body, name, draw) for name in phase_texels.SHEETS}
    need(draw("ps") == outputs["ps"], "baseline rerun mismatch")
    result["baseline_repeat"] = True
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("ce", "tools", "validator", "frames"):
        p.add_argument("--"+key, type=Path, required=key != "frames")
    p.add_argument("--atlases", action="store_true", help="also sample three CE sheets (Pillow 13)")
    args = p.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="phase-metal-") as work:
            print(json.dumps(run(args.ce, args.tools, args.validator, args.frames, Path(work), args.atlases), indent=2))
    except (OSError, ValueError, struct.error, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        p.error(str(error))
