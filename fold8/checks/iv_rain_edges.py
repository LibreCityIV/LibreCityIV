"""Compare edges in a verified 960x540 City-02 rain take, starting at a zero-based frame."""
import argparse
import json
from pathlib import Path

from pass953_inspect import require


def measure(movie, first):
    import cv2 as cv
    import numpy as np

    video = cv.VideoCapture(str(movie))
    roof, frame_bar, cable = [], [], []
    try:
        require(first >= 0 and video.set(cv.CAP_PROP_POS_FRAMES, first), "cannot seek to window")
        for _ in range(31):
            ok, image = video.read()
            require(ok and image.shape == (540, 960, 3), "expected original City-02 frames")
            g = cv.cvtColor(image[:146], cv.COLOR_BGR2GRAY).astype(np.float32)

            # Follow the upper lit window to the left of the traffic light.
            _, cols = np.where(g[34:71, 329:376] > 95)
            require(cols.size, "lit window missing")
            x = 329 + round(float(np.median(cols)))
            line = g[:, x-2:x+3].mean(axis=1)
            y = 32 + int(np.argmax(line[32:75] > 85))
            require(52 <= y <= 62, "check window alignment")
            pane = line[y:y+15]
            frame_bar.append(.5*(pane[3:7].mean()+pane[12:].mean()) - pane[7:12].min())

            # Locate the cornice against the sky. A straight slope has
            # constant horizontal advance per row, regardless of pitch.
            rows = g[y-29:y-9, x+14:x+65]
            i = np.arange(len(rows))
            j = rows.shape[1] - np.argmax(rows[:, ::-1] < 45, axis=1)
            require(np.all((j > 0) & (j < rows.shape[1])), "roof edge missing")
            edge = j + (45-rows[i, j]) / (rows[i, j]-rows[i, j-1])
            roof.append(np.std(np.diff(edge)))

            # Track the upper wire, allowing for vertical camera bob.
            u = np.arange(532, 569)
            v = np.rint(115+(u-545)/5).astype(int)
            band = g[v[:, None]+np.arange(-5, 6), u[:, None]]
            center = 2 + np.argmin(band[:, 2:9].mean(axis=0))
            cable.append(np.median(g[90:100, 532:569]) - band[:, center-2:center+3].min(axis=1))
    finally:
        video.release()
    return dict(roof_step_sd_px=round(float(np.median(roof)), 3),
                window_contrast=round(float(np.median(frame_bar)), 2),
                wire_contrast=round(float(np.mean(cable)), 2),
                wire_change=round(float(np.abs(np.diff(cable, axis=0)).mean()), 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("first", type=int)
    options = parser.parse_args()
    print(json.dumps(measure(options.movie, options.first)))
