"""Read-only validation of the private Fold8 Frames directory. Python 3, OpenCV, NumPy."""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import cv2 as cv
import numpy as np

SHAPE = 1540, 2040
FAR = 0xffffff
LAYOUT = np.dtype([("draw", "<u4"), ("hr", "<u4", 2),
                   ("vs", "<f4", (256, 4)), ("ps", "<f4", (224, 4))])
PS = "05080a0dc2bf80b3"
METHODS = ("tone_out", "bright", "contrast", "sat", "all", "bloom", "both", "control")
RECORD = struct.Struct("<QQIIII48s16I")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pixels(path, dtype, shape=SHAPE):
    return np.fromfile(path, dtype=dtype).reshape(shape)


def depth(path):
    return pixels(path, "<i4") & FAR


def bgr(path):
    return pixels(path, "u1", (*SHAPE, 4))[:, :, :3]


def gray(b):
    return cv.cvtColor(b, cv.COLOR_BGR2GRAY)


def compare(first, second, mask):
    a, b = gray(first), gray(second)
    delta = cv.absdiff(a, b)[mask]
    return dict(n=int(delta.size), mean_win=float(a[mask].mean()), mean_test=float(b[mask].mean()),
                mae=float(delta.mean()), rgb_mae=float(cv.absdiff(first, second)[mask].mean()),
                within_one=int((delta <= 1).sum()), whole_mae=float(cv.absdiff(a, b).mean()))


def read_draw(path):
    regs = np.memmap(path.with_suffix(".regs"), dtype=LAYOUT, mode="r")
    need(not regs["hr"].any() and np.array_equal(regs["draw"], np.arange(1, len(regs)+1)), "register gaps")
    actual, cached = pixels(path.with_suffix(".constants"), "<f4", (2, 224, 4))
    need(actual.tobytes() == cached.tobytes(), "cache disagrees with device")
    shaders, count, ends = [], 0, []
    for i, row in enumerate(RECORD.iter_unpack(path.read_bytes()), 1):
        need(row[2] == int(path.stem) and row[3] == i, "record order")
        tag = row[6].split(b"\0", 1)[0]
        if tag.startswith(b"dev_draw_"):
            need(row[4] == 0, "draw error")
            count += 1
        if tag == b"state.shader":
            need(row[4] == 0, "unreadable shader")
            shaders.append(f"{row[14]:08x}{row[13]:08x}")
        if tag == b"frame.end":
            ends.append((row[4], row[7], row[8]))
    need(ends == [(0, count, 0)] and count == len(regs) == len(shaders), "incomplete frame")
    need(shaders.count(PS) == 1, "ambiguous tone pass")
    index = shaders.index(PS)
    need(regs[index]["ps"].tobytes() == actual.tobytes(), "register order")
    with path.with_suffix(".post").open() as stream:
        readback = list(csv.reader(stream))
    need(all(row[-1] == "00000000" for row in readback), "failed readback")
    for row in readback:
        f = path.parent / (path.stem + "-" + row[1] + ".raw")
        need(f.stat().st_size == int(row[3])*int(row[4])*int(row[8]), f.name)
        if row[1].startswith("tone"):
            need(int(row[0]) == index + 1, "tone draw index")
    return actual, count, index + 1


def surface_delta(win, native, mask):
    # Compare the RGB inputs of tone mapping in FP32, before quantisation to BGRA.
    d = {}
    close = mask.copy()
    for name, shape in (("tone2", SHAPE), ("tone3", (385, 510))):
        x, y = [pixels(file(name), "<f2", (*shape, 4))[:, :, :3].astype("f4")
                for file in (win, native)]
        delta = np.max(abs(x - y), axis=2)
        peak = np.maximum(0.01, np.maximum(x.max(2), y.max(2)))
        ratio = delta / peak
        if name == "tone3":
            ratio = cv.resize(ratio, SHAPE[::-1], interpolation=cv.INTER_LINEAR)
        d[name] = float(np.median(ratio[mask]))
        close &= ratio < 0.01
    return d, close


def shared_mask(root, scene, runs):
    sources = [depth(root / "Win" / scene / "depth.raw")]
    for run in runs:
        file, = (root / run / scene).glob("*-0.z24")
        sources.append(depth(file))
    high = np.maximum.reduce(sources)
    return (high < FAR) & (high - np.minimum.reduce(sources) <= 3)


def inspect(root, scene, run, shared):
    w = root / "Win" / scene
    folder = root / run / scene
    path, = folder.glob("*.bin")
    actual, draws, tone = read_draw(path)

    def win(tag):
        return w / (tag + ".raw")

    def native(tag):
        return folder / (path.stem + "-" + tag + ".raw")

    def image(tag):
        return bgr(native(tag))

    def stage(i):
        item, = folder.glob(f"{path.stem}-*-{i}.z24")
        return depth(item)

    need(digest(native("tone_out")) == digest(native("control")), "control replay changed")
    for container in (w, folder):
        need(digest(container / (scene+".png")) == digest(container / (scene+"-2.png")), "moving screen")
    ref = depth(win("depth"))
    src, dst = stage(0), stage(1)
    near = abs(src-ref) <= 3
    match = near & (src < FAR) & (ref < FAR)
    need(match.any(), "no matching scene depth")
    before = bgr(win("tone_out"))
    methods = METHODS if run == "B" else ("tone_out", "bloom") if run == "C" else ("tone_out",)
    errors = {tag: compare(before, image(tag), match) for tag in methods}
    final = cv.imread(str(path.with_suffix(".ppm")))
    present = compare(bgr(win("input")), final, match)
    relative, close = surface_delta(win, native, match)
    comparison = None
    if close.any():
        comparison = compare(before, image("both" if run == "B" else "tone_out"), close)
    need(shared.any(), "no shared pixels")
    common = {tag: compare(before, image(tag), shared) for tag in methods if tag != "control"}
    planes, packed_delta = {}, {}
    for tag in ("mrt0", "mrt1", "mrt2", "mrt3", "tone0", "tone6"):
        fmt = "<u2" if tag in ("mrt3", "tone6") else "<u4"
        x, y = pixels(win(tag), fmt)[match], pixels(native(tag), fmt)[match]
        planes[tag] = int((x == y).sum())
        if fmt == "<u4":
            diff = np.maximum.reduce([abs(((x >> s) & 1023).astype("i2") - ((y >> s) & 1023).astype("i2"))
                                      for s in (0, 10, 20)])
            packed_delta[tag] = dict(mean_max_channel=float(diff.mean()), gt4=int((diff > 4).sum()))
    need(digest(native("mrt3")) == digest(native("tone6")), "unexpected motion target")
    screen = cv.imread(str(folder / (scene+".png")))
    resized = cv.resize(final, (screen.shape[1], screen.shape[0]), interpolation=cv.INTER_LINEAR)
    return dict(run=run, scene=scene, frame=int(path.stem), draws=draws, tone=tone,
                depth_distinct=[int(np.unique(x).size) for x in (src, dst)],
                changed_z=int((src != dst).sum()), z_over_one=int((abs(src-dst) > 1).sum()),
                win_z_changes_in_scope=int((ref != depth(win("copy_z"))).sum()),
                near=int(near.sum()), pixels=int(near.size), matched=int(match.sum()),
                same_packed=planes, same_noise=digest(win("tone5")) == digest(native("tone5")),
                c66=float(actual[66, 0]), c81_z=float(actual[81, 2]), c82=actual[82].tolist(),
                c83=actual[83].tolist(), adaptation=[float(pixels(f("tone4"), "<f4", (1,))[0])
                                                   for f in (win, native)],
                post=errors, final=present, input_median_relative=relative, similar_light=comparison,
                shared=common, shared_final=compare(bgr(win("input")), final, shared),
                delta10=packed_delta,
                display_rgb_mae=float(cv.absdiff(resized, screen).mean()))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    parser.add_argument("--runs", default="ABCD", help="subset of ABCD")
    args = parser.parse_args()
    if not args.runs or set(args.runs) - set("ABCD"):
        parser.error("choose A, B, C and/or D")
    cv.setNumThreads(3)
    masks = {scene: shared_mask(args.frames, scene, args.runs) for scene in ("flat", "road")}
    print(json.dumps([inspect(args.frames, scene, run, masks[scene]) for run in args.runs
                      for scene in ("flat", "road")], allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
