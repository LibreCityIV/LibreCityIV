"""Numerical fence probe. Supply an optional square power-of-two raw A8 tile.

Reference: DirectXTex 95231b6eec2af31d74ef71454059efcac9402849,
DirectXTexMipmaps.cpp lines 181-329. Use its 8x8 bilinear samples and
ten-step search. Here edges wrap, output is rounded to A8, and we retain
the closest tested scale (including unmodified alpha) on discrete plateaus.
No compression, trilinear filtering, shadows or game inputs are simulated.
"""
import argparse
from collections import Counter
from fractions import Fraction
import math
from pathlib import Path


def grid():
    return bytes(255 if 1 <= x % 16 <= 3 or 1 <= y % 16 <= 3 else 0
                 for y in range(64) for x in range(64))


def quads(data, n, stride=1):
    for y in range(0, n, stride):
        i, j = y*n, ((y+1) % n)*n
        for x in range(0, n, stride):
            u = (x+1) % n
            yield data[i+x], data[i+u], data[j+x], data[j+u]


def downsample(data, n):
    return bytes((sum(block)+2)//4 for block in quads(data, n, 2))


def passes(block, x, y, cutoff):
    a, b, c, d = block
    top = a + x*(b-a)
    bottom = c + x*(d-c)
    return top + y*(bottom-top) > cutoff


def coverage(data, n, cutoff):
    # Group repeated neighbourhoods so tiled synthetic patterns are cheap.
    counts = Counter(quads(data, n))
    offsets = [(i+0.5)/8 for i in range(8)]
    return sum(count * sum(passes(block, x, y, cutoff) for x in offsets for y in offsets)
               for block, count in counts.items()) / (64*n*n)


def fit(data, n, cutoff, target):
    low, scale, high = 0.0, 1.0, 4.0
    best = None
    for _ in range(10):
        scaled = bytes(min(255, int(a*scale+0.5)) for a in data)
        area = coverage(scaled, n, cutoff)
        score = abs(area-target), abs(scale-1)
        if best is None or score < best[0]:
            best = score, scale, scaled, area
        if area == target:
            break
        if area < target:
            low = scale
        else:
            high = scale
        scale = (low+high)/2
    return best[1:]


def widths(row):
    """Longest opaque and transparent runs across one periodic scanline."""
    doubled = row + row
    return tuple(min(len(row), max(map(len, doubled.split(separator))))
                 for separator in (b"\x00", b"\x01"))


def area4(blocks, cutoff):
    """Four alpha tests per pixel using Vulkan's standard 4-sample pattern.

    https://docs.vulkan.org/spec/latest/chapters/primsrast.html#primsrast-multisampling
    This models supersampling. Ordinary MSAA need not evaluate alpha per sample.
    Whole-pixel translations cancel only for the aggregate of a repeated tile.
    """
    counts = Counter(blocks)
    offsets = ((-1, -3), (3, -1), (-3, 1), (1, 3))  # eighths about the centre
    for i in range(17):
        samples = [((i/16+x/8) % 1, (i/16+y/8) % 1) for x, y in offsets]
        yield sum(c * sum(passes(b, x, y, cutoff) for x, y in samples)
                  for b, c in counts.items()) / (4*len(blocks))


def jump(areas):
    return max(abs(a-b) for a, b in zip(areas, areas[1:]))


def motion(data, n, cutoff, factor):
    # Independent diagonal sweep, one screen pixel over 16 camera steps.
    # Area changes are a proxy. Equal area can still hide moving pixels.
    blocks = list(quads(data, n))
    areas, bars, gaps = [], [], []
    for i in range(17):
        t = i/16
        mask = bytes(passes(block, t, t, cutoff) for block in blocks)
        areas.append(sum(mask)/len(mask))
        # A horizontal cut through the most open row avoids the crossbars.
        bar, gap = widths(min((mask[j:j+n] for j in range(0, n*n, n)), key=sum))
        bars.append(bar*factor)
        gaps.append(gap*factor)
    four = list(area4(blocks, cutoff))
    return dict(swing=max(areas)-min(areas), empty=areas.count(0), jump=jump(areas),
                jump4=jump(four), empty4=four.count(0),
                bar=(min(bars), max(bars)), gap=(min(gaps), max(gaps)))


def compare(data, threshold=0.5):
    n = math.isqrt(len(data))
    if n*n != len(data) or n < 2 or n & (n-1):
        raise ValueError("need a square power-of-two A8 tile, side >= 2")
    if not 0 < threshold < 1:
        raise ValueError("expected 0 < threshold < 1")
    factor, cutoff = 1, 255*threshold
    target = coverage(data, n, cutoff)
    while True:
        for name in ("plain", "scaled"):
            if name == "plain":
                scale, tile, area = 1.0, data, coverage(data, n, cutoff)
            else:
                scale, tile, area = fit(data, n, cutoff, target)
            yield dict(factor=factor, method=name, scale=scale, area=area,
                       error=abs(area-target), **motion(tile, n, cutoff, factor))
        if n == 1:
            break
        # Do not feed fitted values into the next level.
        data, n, factor = downsample(data, n), n//2, factor*2


def reference(value):
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise argparse.ArgumentTypeError("expected an alpha fraction") from exc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tile", nargs="?", type=Path)
    p.add_argument("--threshold", type=reference, default=0.5,
                   help="strict alpha > threshold, e.g. 45/255")
    args = p.parse_args()
    try:
        source = args.tile.read_bytes() if args.tile else grid()
        print("A8 tile" if args.tile else "Synthetic grid", "alpha >", args.threshold)
        print("factor method scale   area%   err.pp  swing.pp jump.pp  empty/17   bar/gap (base texels)  jump4.pp empty4")
        for m in compare(source, args.threshold):
            print(f"{m['factor']:6} {m['method']:6} {m['scale']:5.3f} "
                  f"{100*m['area']:7.3f} {100*m['error']:7.3f} {100*m['swing']:8.3f} "
                  f"{100*m['jump']:7.3f}  {m['empty']:8}   {str(m['bar']):8} / {str(m['gap']):8}  "
                  f"{100*m['jump4']:8.3f} {m['empty4']:6}")
        print("Check peak area changes and missing bars even when mean error decreases.")
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
