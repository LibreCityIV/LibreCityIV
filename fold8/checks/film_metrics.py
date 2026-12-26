"""Measure streak orientation and red highlight texture in two audited screen recordings."""
import argparse
from datetime import timedelta, timezone
import json
from pathlib import Path
import re
import subprocess

from bench_movie import Clip
from pass953_inspect import require

RAIN = (32, 244, 370, 190)
ROAD = (1150, 956, 360, 260)
RAIN_WINDOWS = ((.1, .7), (1.4, 2.), (2.3, 2.9), (3.5, 4.1), (5.4, 6.))
ROAD_WINDOWS = ((-1., -.3), (.25, 1.25), (3., 4.), (11.5, 12.5))


def decode(clip, zero, roi, left, right):
    """Retain the original presentation timestamps, without resampling the video."""
    import numpy as np
    x, y, w, h = roi
    require(0 < zero+left < zero+right < clip.duration, "cut outside recording")
    filters = (f"trim=end={zero+right:.7f},crop={w}:{h}:{x}:{y},"
               "scale=in_color_matrix=bt709:in_range=tv:out_range=full,format=rgb24,showinfo")
    p = subprocess.run(["ffmpeg", "-nostdin", "-nostats", "-copyts", "-ss", f"{zero+left:.7f}",
                        "-i", clip.movie, "-vf", filters, "-fps_mode", "passthrough",
                        "-an", "-f", "rawvideo", "-"], capture_output=True, check=True)
    t = np.array([float(v) for v in re.findall(rb"\bpts_time:([\d.]+)", p.stderr)]) - zero
    require(len(t) and len(p.stdout) == len(t)*h*w*3 and t[0] >= left-.001 and t[-1] < right+.001 and
            np.all(np.diff(t) > 0) and np.diff([left, *t, right]).max() < .20, "incomplete video samples")
    return t, np.frombuffer(p.stdout, np.uint8).reshape(-1, h, w, 3)


def rain(frames):
    import cv2 as cv
    import numpy as np
    gray = np.stack([cv.cvtColor(im, cv.COLOR_RGB2GRAY) for im in frames])
    background = np.median(gray, axis=0)
    angles = []
    # Geometry of iv_rain_lines.estimate at 80% of the P6 resolution.
    # Pool contours across each short interval, since the crop is small.
    for im in gray:
        mask = (im - background > 4).astype(np.uint8)
        contours, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)
        for c in contours:
            if len(c) < 24:
                continue
            width, length = sorted(cv.minAreaRect(c)[1])
            if 12 <= length <= 88 and .8 <= width <= 5.6 and length >= 5*width:
                vx, vy, _, _ = cv.fitLine(c, cv.DIST_L2, 0, .01, .01).ravel()
                if abs(vy) > .6:
                    angles.append(float(np.degrees(np.arctan(vx/vy))))
    return dict(streaks=len(angles), q25_median_q75_deg=np.percentile(angles, [25, 50, 75]).round(2).tolist()
                if len(angles) >= 30 else None)


def road(frames):
    import cv2 as cv
    import numpy as np
    redness, tail, texture = [], [], []
    for im in frames:
        r, g, b = cv.split(im.astype(np.float32))
        red = r - .5*(g+b)
        redness.append(red.mean())
        tail.append(np.percentile(red, 95))
        texture.append(np.sqrt(np.mean(np.square(red - cv.GaussianBlur(red, (0, 0), 3)))))
    return {k: round(float(np.median(v)), 3) for k, v in
            (("red", redness), ("red_p95", tail), ("texture", texture))}


def measure(clip, lag_ms=100):
    require(clip.job in ("rain-film", "road-film"), "expected a weather film")
    meta = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v",
                                    "-show_streams", "-of", "json", clip.movie])
    stream, = json.loads(meta)["streams"]
    require((stream["width"], stream["height"], stream["color_space"], stream["color_range"])
            == (1632, 1232, "bt709", "tv"), "check viewport and colour conversion")
    roi, windows, analyze = (RAIN, RAIN_WINDOWS, rain) if clip.job == "rain-film" else (ROAD, ROAD_WINDOWS, road)
    report = dict(take=clip.path.name, roi=roi, lag_ms=lag_ms, windows_s=windows)
    for label, stage in (("A", "6"), ("B", "7")):
        zero = clip.point("film_cut", stage=stage) + lag_ms/1000
        t, frames = decode(clip, zero, roi, windows[0][0], windows[-1][1])
        samples = []
        for left, right in windows:
            part = frames[(t >= left) & (t < right)]
            require(len(part) >= 10, "too few video frames")
            samples.append(dict(frames=len(part), **analyze(part)))
        report[label] = dict(zero_s=round(zero, 6), samples=samples)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("take", type=Path)
    cli.add_argument("--utc-offset", type=int, default=3, help="logcat time zone in hours")
    cli.add_argument("--lag-ms", type=int, default=100, help="display lag relative to film_cut")
    args = cli.parse_args()
    take = Clip(args.take, timezone(timedelta(hours=args.utc_offset)))
    print(json.dumps(measure(take, args.lag_ms), allow_nan=False, indent=2))
