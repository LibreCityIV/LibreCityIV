"""Screen measurements of six alternating weather phases in one fixed 953 view.

The CLI verifies the in-game controls and timestamps. Each phase has three
successive native P6 frames. No alignment, best-pair search or visual pass grade.
"""
import argparse
import base64
import json
import os
from pathlib import Path
from statistics import median

import iv_rain_lines
from pass953_inspect import require
import playground_framing as framing
from weather_audit import MODES, audit, sources


# x, y, width, height. Chosen on the earlier stock1 control of this camera.
RAIN = (60, 60, 1920, 325)
DOORS = (60, 432, 370, 198)
ROAD = (1170, 1000, 620, 285)
FACADE = (320, 100, 430, 185)


def region(frame, box):
    x, y, w, h = box
    return frame[y:y+h, x:x+w]


def phase(frames, mode):
    if mode == "gusts":
        rows = iv_rain_lines.estimate([region(f, RAIN) for f in frames])
        values = [r.get("degrees_q25_q50_q75", [None]*3)[1] for r in rows]
        return dict(frames=values, streaks=[r["streaks"] for r in rows],
                    value=None if None in values else median(values))
    import numpy as np

    road_frames = [region(f, ROAD) for f in frames]
    # Exploratory motion veto motivated by a taxi in dry1. It only compares
    # consecutive frames within each phase, never the size of the A/B change.
    unstable = float((np.ptp(road_frames, axis=0) >= 8).mean())
    road = [float(f.mean()) for f in road_frames]
    wall = [float(region(f, FACADE).mean()) for f in frames]
    return dict(frames=[round(v, 3) for v in road], value=round(median(road), 3),
                facade=round(median(wall), 3), unstable_fraction=round(unstable, 6),
                unstable=unstable > .05)


def changes(values):
    return [None if a is None or b is None else round(b-a, 3)
            for a, b in zip(values[::2], values[1::2], strict=True)]


def analyze(take, mode):
    require(mode in MODES, "unknown weather mode")
    rows = [phase([framing.read(p) for p in group], mode) for group in sources(take)]
    values = [None if r.get("unstable") else r["value"] for r in rows]
    controls = values[::2]
    report = dict(mode=mode, scope="image_only", order="ABABAB", phases=rows,
                  metric="streak_degrees" if mode == "gusts" else "mean_gray_8bit",
                  roi=RAIN if mode == "gusts" else ROAD, zoom=DOORS if mode == "gusts" else ROAD,
                  delta_b_minus_a=changes(values), control_range=None if None in controls else
                  round(max(controls) - min(controls), 3))
    if mode == "drying":
        report.update(facade_roi=FACADE, facade_delta=changes([r["facade"] for r in rows]),
                      motion_screen=dict(min_gray_range=8, max_fraction=.05, exploratory=True))
    return report


def png(path):
    import cv2
    import numpy as np

    raw = path.read_bytes()
    require(raw.startswith(framing.HEADER) and
            len(raw) == len(framing.HEADER) + framing.WIDTH * framing.HEIGHT * 3, "bad P6 frame")
    pixels = np.frombuffer(raw, np.uint8, offset=len(framing.HEADER)).reshape(
        framing.HEIGHT, framing.WIDTH, 3)
    ok, packed = cv2.imencode(".png", cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR))
    require(ok, "could not encode lossless PNG")
    return "data:image/png;base64," + base64.b64encode(packed).decode("ascii")


def gallery(take, report, out):
    require(not out.resolve().is_relative_to(Path(__file__).resolve().parents[2]),
            "keep game images outside the clone")
    before, after = Path(__file__).with_suffix(".html").read_text(encoding="utf-8").split("/*IMAGES*/")
    groups = sources(take)
    with open(out, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as dst:
        dst.write(before.replace("/*REPORT*/", json.dumps(report, allow_nan=False)))
        dst.write("[")
        for i, group in enumerate(groups):
            if i:
                dst.write(",")
            dst.write(json.dumps([png(p) for p in group]))
        dst.write("]" + after)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--html", type=Path, help="new private HTML outside the repository")
    args = parser.parse_args()
    try:
        controls = audit(args.take, args.mode)
        result = analyze(args.take, args.mode)
        result.update(scope="audited_weather_sequence", audit=controls)
        if args.html:
            gallery(args.take, result, args.html)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, OSError, ImportError) as error:
        parser.error(str(error))
