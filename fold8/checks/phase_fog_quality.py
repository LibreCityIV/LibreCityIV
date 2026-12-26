"""Numerical fog midpoints on all stored CE BC3 levels. No image output.

Compare all six distinct pairs of a 2x2 atlas at a fixed symmetric weight
of 0.5 with the midpoint of the two independently composited cells in code
space. Each pair represents both orders. Errors are the largest
absolute RGB channel differences per sample on a 0..255 scale, before rounding.
The spatial control composites the texels before bilinear filtering instead.
"""
import argparse
import csv
from itertools import combinations
import math
from pathlib import Path
import sys

from depth import need
import phase_gpu as gpu
import phase_rules
import phase_texels as tex
from visual_assets import digest

NAME = "smoke_new_plumes"
START = 0x822000
SIDES = (256, 128, 64, 32, 16, 8, 4)
PAIRS = tuple(combinations(range(4), 2))
BC3 = "62151a8fdf8bad3ecf3be3c7858064c1558e056a1554418e5b188a315f6400e4"
RGBA = "b4837daa73a0acedf347b79c864b94468766844df5ec1e7515986c618dfb24ce"
# Distinguish exact ties at one code value from floating-point roundoff.
# The smallest nonzero step of the midpoint error here is 1/(255*4*4*4).
EPS = 1e-10


def chain(body):
    """Pinned offsets in decompressed gta_core.wpfl. Confirm the top via the dictionary."""
    fog, = [r for r in phase_rules.rules(body) if r["name"] == "fog"]
    need(fog["texture"] == NAME and fog["frames"] == (0, 3, 3, 2, 2), "review fog rule")
    top = tex.level(body, NAME, tex.SHEETS[NAME])
    data = body[START:START+sum(s*s for s in SIDES)]
    need(data.startswith(top) and digest(data) == BC3, "unexpected fog BC3 chain")
    levels, pos = [], 0
    for side in SIDES:
        levels.append(tex.decode(data[pos:pos+side*side], side))
        pos += side*side
    need(digest(b"".join(levels)) == RGBA, "unexpected decoded fog chain, check Pillow 13.0.0")
    return levels


def over(rgba):
    """Source-over with opaque background. https://www.w3.org/TR/compositing-1/"""
    alpha = rgba[3]
    return tuple(bg + alpha*(255*v-bg) for bg, v in zip(gpu.BG, rgba))


def average(samples):
    return tuple(sum(values)/len(samples) for values in zip(*samples))


def distance(a, b):
    return max(abs(x-y) for x, y in zip(a, b))


def render(a, b, mode):
    # Full visibility for the nominal fog gSoftness=0.04 and gap=5.
    return gpu.expected(mode, (0.04, 0), ((a, b), 0.5, 5, (1, 1)))


def measure(data, side, bilinear):
    """Test every texel center or the center of every in-cell 2x2 footprint."""
    need(side >= 4 and side % 2 == 0 and len(data) == side*side*4, "invalid fog level")
    cell = side//2
    extent = cell - int(bilinear)
    offsets = (0, 1, side, side+1) if bilinear else (0,)
    samples = [tuple(v/255 for v in data[i:i+4]) for i in range(0, len(data), 4)]
    cells = (0, cell, cell*side, cell*side+cell)
    ordinary, weighted, edge, rim = [], [], [], []
    spatial_a, spatial_b = [], []
    unchanged = 0
    for y in range(extent):
        for x in range(extent):
            # At the midpoint D3D9 bilinear weights are exactly 1/4 per tap.
            footprints = [[samples[origin+y*side+x+d] for d in offsets] for origin in cells]
            frames = [average(taps) for taps in footprints]
            endpoints = [over(pixel) for pixel in frames]
            spatial = [average([over(t) for t in taps]) for taps in footprints]
            for i, a in enumerate(frames):
                for mode in ("ps", "straight"):
                    unchanged = max(unchanged, distance(over(render(a, a, mode)), endpoints[i]))
            for i, j in PAIRS:
                a, b = frames[i], frames[j]
                target = average([endpoints[i], endpoints[j]])
                alternate = average([spatial[i], spatial[j]])
                raw, fixed = render(a, b, "ps"), render(a, b, "straight")
                need(raw[3] == fixed[3] == (a[3]+b[3])/2, "opacity changed")
                first, second = over(raw), over(fixed)
                ordinary.append(distance(first, target))
                weighted.append(distance(second, target))
                spatial_a.append(distance(first, alternate))
                spatial_b.append(distance(second, alternate))
                if (a[3] == 0) != (b[3] == 0):
                    edge.append(ordinary[-1])
                if x in (0, extent-1) or y in (0, extent-1):
                    rim.append(ordinary[-1])

    def mean(values):
        return math.fsum(values)/len(values) if values else None

    need(unchanged < EPS and max(weighted) < EPS, "unexpected midpoint or repeat error")
    return dict(cell=cell, filtering="bilinear" if bilinear else "point", pairs=len(ordinary),
                ps_mean=mean(ordinary), ps_max=max(ordinary), ps_gt1=sum(x > 1+EPS for x in ordinary),
                **{f"ps_{a}{b}_max": max(ordinary[i::len(PAIRS)]) for i, (a, b) in enumerate(PAIRS)},
                straight_mean=mean(weighted), straight_max=max(weighted), same_max=unchanged,
                edge=len(edge), edge_mean=mean(edge), edge_max=max(edge, default=None),
                rim=len(rim), rim_mean=mean(rim), rim_max=max(rim),
                spatial_ps_mean=mean(spatial_a), spatial_ps_max=max(spatial_a),
                spatial_straight_mean=mean(spatial_b), spatial_straight_max=max(spatial_b),
                spatial_worse_gt1=sum(b-a > 1+EPS for a, b in zip(spatial_a, spatial_b)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ce", required=True, type=Path)
    args = p.parse_args()
    try:
        levels = chain(phase_rules.load(args.ce)[1])
        rows = [measure(data, side, linear) for data, side in zip(levels, SIDES) for linear in (False, True)]
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()})
    except (OSError, ValueError) as exc:
        p.error(str(exc))
