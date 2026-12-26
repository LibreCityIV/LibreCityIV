"""Compare two validated takes by capture order. No image alignment or effect score."""
import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path

import pass953_inspect as pilot
import playground_framing as framing


def take(root):
    report = pilot.inspect(root)
    _, gate, _, _, _ = pilot.scene(root)
    frames = root / "trace" / "frames.csv"
    report["history_sha256"] = hashlib.sha256(frames.read_bytes()).hexdigest()
    report["capture"]["xyz"] = [gate[k] for k in ("x", "y", "z")]
    report["capture"]["wet"] = gate["wet"]
    return report


def compare(a, b):
    first, second = take(a), take(b)
    pilot.require(first["history_sha256"] != second["history_sha256"], "repeated frame history")
    pilot.require(first["image_size"] == second["image_size"] == [framing.WIDTH, framing.HEIGHT],
                  "expected 2040x1540 captures")
    pairs, facades = [], []
    for i, j in zip(first["captured_frames"], second["captured_frames"], strict=True):
        x = framing.read(a / "trace" / f"{i}.ppm")
        y = framing.read(b / "trace" / f"{j}.ppm")
        pairs.append(dict(frames=[i, j], **framing.measure(x, y, 2)))
        facades.append(dict(frames=[i, j], **framing.measure(x, y, 2, bottom=framing.HEIGHT//4)))
    g, h = first["capture"], second["capture"]
    return dict(takes=[first, second], trigger_delta_ms=abs(g["play_ms"] - h["play_ms"]),
                position_delta_m=round(math.dist(g["xyz"], h["xyz"]), 4),
                speed_delta_mps=round(abs(g["speed"] - h["speed"]), 3),
                upper_half=pairs, upper_quarter_exploratory=facades, p90_limit_px=2)


def gallery(a, b, report, out):
    """Make an offline slider from the audited P6 frames. No local paths in the output."""
    import cv2
    import numpy as np

    pilot.require(not out.resolve().is_relative_to(Path(__file__).resolve().parents[2]),
                  "keep game images outside the clone")
    images = []
    for root, item in zip((a, b), report["takes"], strict=True):
        group = []
        for n in item["captured_frames"]:
            raw = (root / "trace" / f"{n}.ppm").read_bytes()
            pilot.require(raw.startswith(framing.HEADER), "unexpected P6 format")
            rgb = np.frombuffer(raw, np.uint8, offset=len(framing.HEADER)).reshape(
                framing.HEIGHT, framing.WIDTH, 3)
            ok, png = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            pilot.require(ok, "could not encode lossless PNG")
            group.append("data:image/png;base64," + base64.b64encode(png).decode("ascii"))
        images.append(group)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    payload = json.dumps(dict(stats=report, images=images), allow_nan=False)
    with open(out, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as dst:
        dst.write(template.replace("/*DATA*/", payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--html", type=Path, help="new private HTML outside the repository")
    args = parser.parse_args()
    try:
        report = compare(args.first, args.second)
        if args.html:
            gallery(args.first, args.second, report, args.html)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, OSError) as error:
        parser.error(str(error))
