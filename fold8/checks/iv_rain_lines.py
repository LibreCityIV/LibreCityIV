"""Estimate bright streak angles in the preselected upper quarter of three 953 frames."""
import argparse
import json
from pathlib import Path

import pass953_inspect as pilot
import playground_framing as framing


def estimate(frames):
    import cv2 as cv
    import numpy as np

    pilot.require(len(frames) == 3, "expected three images")
    data = np.stack(frames).astype(np.float32)
    background = np.median(data, axis=0)
    samples = []
    for diff in data - background:
        mask = (diff > 4).astype(np.uint8)
        contours, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)
        angles = []
        for contour in contours:
            if len(contour) < 30:
                continue
            width, length = sorted(cv.minAreaRect(contour)[1])
            if not (15 <= length <= 110 and 1 <= width <= 7 and length >= 5*width):
                continue
            vx, vy, _, _ = cv.fitLine(contour, cv.DIST_L2, 0, .01, .01).ravel()
            if abs(vy) > .6:
                angles.append(float(np.degrees(np.arctan(vx/vy))))
        item = dict(streaks=len(angles))
        if len(angles) >= 30:
            item["degrees_q25_q50_q75"] = np.percentile(angles, [25, 50, 75]).round(3).tolist()
        samples.append(item)
    return samples


def measure(path):
    report = pilot.inspect(path)
    frames = [framing.read(path / "trace" / f"{n}.ppm")[60:385, 60:1980]
              for n in report["captured_frames"]]
    return estimate(frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    print(json.dumps(measure(parser.parse_args().take), indent=2))
