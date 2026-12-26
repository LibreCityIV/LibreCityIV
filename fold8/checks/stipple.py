"""Model CE cutout shadow s10 at two point-sampling phases. No game files written.

Counts describe the green-channel test alone. Texture bindings, sampler filtering,
depth and output alpha tests require independent observation.
"""
import argparse
import json
from pathlib import Path
import struct
import zlib

from visual_assets import checked_path, digest
from visual_shaders import fragments


FXC = Path("common/shaders/win32_30_nv8/gta_cutout_fence.fxc")
WTD = Path("pc/textures/stipple.wtd")
FXC_SHA = "ddb2ed779e1978ef455f8d5cdf33ea943ea566623e498c4d0322c6b1cdc1027c"
CE_SHA = "6b9da4fc9b9efc4c1a9b3a8709f921e799a15c0381ee068bea3522c73d6a4d21"
G5_SHA = "14f1f6c4b34e39c99523d68db896cdbd215cea25eec304c16d664f1ad7cff92f"


def verified(root, path, length, expected):
    with checked_path(root, path).open("rb") as stream:
        data = stream.read(length + 1)
    if len(data) != length or digest(data) != expected:
        raise ValueError(f"Unexpected SHA-256 for {path}")
    return data


def green_bc1(data):
    """Only the two endpoint selectors present in the pinned CE texture."""
    if len(data) != 512:
        raise ValueError("Unexpected BC1 size")
    green = bytearray(32 * 32)
    for i, (a, b, indices) in enumerate(struct.iter_unpack("<HHI", data)):
        for j in range(16):
            selector = (indices >> (2 * j)) & 3
            if selector > 1:
                raise ValueError("Unexpected BC1 interpolation")
            value = ((a, b)[selector] >> 5) & 63
            x, y = 4 * (i % 8) + j % 4, 4 * (i // 8) + j // 4
            green[y * 32 + x] = (value << 2) | (value >> 4)
    return green


def measure(green, width):
    # PS5/6 DWORDs 91–116: t = saturate(s0.a * c39.x) * 3.996.
    # Cell (floor(frac(t)*4), floor(t)). 120–153 sample StippleTexture
    # at (cell + frac(VPOS/8))/4, LOD 0, and discard G <= 0.
    if width not in (32, 1024) or len(green) != width * 32:
        raise ValueError("Unexpected mask size")
    step = width // 32

    def counts(offset):
        hits = [0] * 16
        for y in range(32):
            for x in range(32):
                hits[4 * (y // 8) + x // 8] += green[y * width + x * step + offset] > 0
        return hits

    return dict(width=width, height=32, positive=sum(v > 0 for v in green),
                point_integer=counts(0), point_half=counts(step // 2))


def compare(ce, g5):
    fxc = verified(ce, FXC, 45811, FXC_SHA)
    ps = ("ps", 648, 0x8044da768a1008a4)
    if [slot for key, _, slot in fragments(fxc) if key == ps] != [5, 6]:
        raise ValueError("Unexpected cutout PS")
    # Pinned RSC5 dictionaries each contain only all_stips mip 0 at offset 4096.
    original = zlib.decompress(verified(ce, WTD, 284, CE_SHA)[12:])
    update = zlib.decompress(verified(g5, Path("update") / WTD, 36205, G5_SHA)[12:])
    if len(original) != 8192 or len(update) != 135168:
        raise ValueError("Unexpected dictionary size")
    a = measure(green_bc1(original[4096:4608]), 32)
    b = measure(update[4097::4], 1024)
    return dict(ce=dict(a, format="DXT1"), g5=dict(b, format="A8R8G8B8"),
                point_counts_equal=all(a[k] == b[k] for k in ("point_integer", "point_half")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", required=True, type=Path, help="copy with pc/ and common/")
    parser.add_argument("--g5", required=True, type=Path, help="copy with update/")
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.ce, args.g5)))
    except (OSError, ValueError, zlib.error) as error:
        parser.error(str(error))
