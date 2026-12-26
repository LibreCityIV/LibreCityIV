r"""Check one deterministic A/B/A replay or model a flipbook on scalar samples.

    visual_compare.py phase 0 64 128 --steps 4
    visual_compare.py post 1619.post bloom --rect 510 385 1020 770
    visual_compare.py raw --size 2 1 --a a.raw 7 cam1 --b b.raw 7 cam1 \
        --restore c.raw 7 cam1 --mask mask.raw

Packed BGRA8, row major. For raw, pass the recorded source frame number and
camera signature per readback. For post, use the three outputs of ONE draw.
The camera is implicit in this replay. Do not compare live runs this way.
Exit 1 on no effect, a change outside the mask or a failed return, 2 on
invalid inputs. A successful comparison only establishes locality and return.
"""
import argparse
import csv
import json
from pathlib import Path
import sys

from depth import need


def phase(cells, steps):
    """Uniform intervals of 1/N per adjacent pair, including the last endpoint."""
    need(len(cells) >= 3 and steps > 0, "need two successive pairs and positive steps")
    need(all(0 <= v <= 255 for v in cells), "expected scalar values in [0,255]")
    # A half-weight pair is constant until the next pair. A linear ramp
    # moves by one step even at the boundary, with equal limiting values.
    jump = max(abs(c - a) * 0.5 for a, c in zip(cells, cells[2:]))
    step = max(abs(b - a) / steps for a, b in zip(cells, cells[1:]))
    return dict(cells=cells, steps=steps,
                fixed=dict(max_seam=jump, max_step=jump),
                linear=dict(max_seam=0, max_step=step))


def post(path, variant):
    # post.py::read_draw, restricted to packed D3DFMT_A8R8G8B8 replays.
    tags = ["tone_out", variant, "control"]
    need(variant.isidentifier() and len(set(tags)) == 3, "invalid variant")
    with path.open(newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    need(all(len(r) == 10 and r[-1] == "00000000" for r in rows), "invalid readback")
    selected = [r for r in rows if r[1] in tags]
    need([r[1] for r in selected] == tags, "missing, duplicate or reordered pass")
    draw, width, height = (int(selected[0][i]) for i in (0, 3, 4))
    need(draw > 0 and all([int(r[i]) for i in (0, 3, 4, 5, 7, 8)] ==
                          [draw, width, height, 21, width * 4, 4] for r in selected),
         "different draws, sizes or unsupported format")
    paths = [path.with_name(f"{path.stem}-{tag}.raw") for tag in tags]
    return (width, height), paths, dict(frame=int(path.stem), draw=draw, variant=variant)


def region(size, mask, rect):
    width, height = size
    need(width > 0 and height > 0, "invalid size")
    if mask:
        data = mask.read_bytes()
        need(len(data) == width * height and set(data) <= {0, 1, 255}, "invalid mask")
    else:
        x, y, w, h = rect
        need(0 <= x < x+w <= width and 0 <= y < y+h <= height, "invalid rectangle")
        data = bytearray(width * height)
        for row in range(y, y+h):
            start = row * width + x
            data[start:start+w] = b"\1" * w
    need(0 < data.count(0) < len(data), "need both target and background")
    return data


def compare(paths, size, mask_path, rect):
    a, b, control = paths
    need(not control.samefile(a) and not control.samefile(b), "need a separate return")

    def read(path):
        data = path.read_bytes()
        need(len(data) == 4 * size[0] * size[1], f"invalid length: {path.name}")
        return data

    base = read(a)
    restored = base == read(control)
    test = read(b)
    mask = region(size, mask_path, rect)
    changed = peak = alpha = outside = 0
    # Skip unchanged pixels as packed words. Compare BGRA bytes separately
    # so a change in alpha cannot masquerade as visible RGB improvement.
    for i, (src, dst) in enumerate(zip(memoryview(base).cast("I"), memoryview(test).cast("I"))):
        if src == dst:
            continue
        j = i * 4
        rgb = max(abs(base[j] - test[j]), abs(base[j+1] - test[j+1]),
                  abs(base[j+2] - test[j+2]))
        da = abs(base[j+3] - test[j+3])
        if mask[i]:
            changed += rgb > 0
            peak = max(peak, rgb)
            alpha = max(alpha, da)
        else:
            outside = max(outside, rgb, da)
    return dict(target_pixels=len(mask) - mask.count(0), changed_rgb=changed,
                max_rgb=peak, max_alpha=alpha, outside_max=outside, restored=restored,
                ok=changed > 0 and outside == 0 and restored)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="mode", required=True)
    model = commands.add_parser("phase")
    model.add_argument("cells", nargs="+", type=float)
    model.add_argument("--steps", type=int, default=4, help="intervals per cell pair")
    replay = commands.add_parser("post")
    replay.add_argument("path", type=Path)
    replay.add_argument("variant")
    raw = commands.add_parser("raw")
    raw.add_argument("--size", nargs=2, type=int, required=True, metavar=("WIDTH", "HEIGHT"))
    for name in ("--a", "--b", "--restore"):
        raw.add_argument(name, nargs=3, required=True, metavar=("FILE", "FRAME", "CAMERA"))
    for command in (raw, replay):
        area = command.add_mutually_exclusive_group(required=True)
        area.add_argument("--mask", type=Path, help="one byte per pixel, 0 outside, 1 or 255 inside")
        area.add_argument("--rect", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    args = parser.parse_args(argv)
    try:
        if args.mode == "phase":
            result = phase(args.cells, args.steps)
        else:
            if args.mode == "post":
                size, paths, info = post(args.path, args.variant)
            else:
                files, frames, cameras = zip(args.a, args.b, args.restore)
                need(len(set(frames)) == 1, "different source frames")
                need(cameras[0].strip() and len(set(cameras)) == 1, "camera mismatch")
                size, paths, info = args.size, list(map(Path, files)), dict(frame=int(frames[0]))
            need(info["frame"] >= 0, "invalid frame")
            result = dict(**info, **compare(paths, size, args.mask, args.rect))
        print(json.dumps(result, allow_nan=False))
        return 0 if result.get("ok", True) else 1
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
