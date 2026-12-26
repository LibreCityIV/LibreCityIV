"""Find the decoded frame nearest to each logged screenshot in a small time window."""
import argparse
from datetime import timedelta, timezone
import json
from pathlib import Path
import re
import subprocess

from bench_movie import Clip
from pass953_inspect import require


def sync(clip):
    import cv2
    import numpy as np
    # Compare downsampled central screen. Difference from a still includes postprocessing,
    # YUV conversion, device UI and compression. Do not equate it to effect strength.
    width, height = 408, 308
    matches = []
    for key in ("track_frame", "docks_photo", "film_frame", "pose_frame"):
        for t, row in clip.events.get(key, ()):
            slot = int(row["slot"])
            require(slot in range(16), "unknown anchor")
            src = clip.path/"trace"/("shot-%d-0.p6" % slot)
            gray = cv2.imread(str(src),cv2.IMREAD_GRAYSCALE)
            require(gray is not None and gray.shape == (1540,2040), "invalid image")
            ref = cv2.resize(gray,(width,height),interpolation=cv2.INTER_AREA).astype(np.float32)
            p = subprocess.run(["ffmpeg","-v","info","-nostdin","-nostats","-ss",f"{t-.25:.7f}","-copyts",
                    "-i", clip.movie,"-vf",f"trim=end={t+.46:.7f},scale={width}:{height}:flags=area,format=gray,showinfo",
                    "-an","-fps_mode","passthrough","-f","rawvideo","-"], capture_output=True, check=True)
            stamps = np.array([float(v) for v in re.findall(rb"\bpts_time:([\d.]+)",p.stderr)])-t
            frames = np.frombuffer(p.stdout,np.uint8).reshape((-1,height,width))
            require(len(stamps) == len(frames) >= 6 and np.all(np.diff(stamps) > 0), "bad frame times")
            error = (frames-ref)[:,10:-10,10:-10]
            error -= np.median(error,axis=(1,2),keepdims=True)
            score = np.sqrt(np.mean(error**2,axis=(1,2)))
            best = int(score.argmin())
            matches.append(dict(event=key,slot=slot,offset_ms=round(stamps[best]*1000),
                                rms=round(float(score[best]),3),margin=round(float(np.partition(score,1)[1]-score[best]),3)))
    require(matches,"no anchors")
    return matches


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("take",type=Path)
    cli.add_argument("--utc-offset",type=int,default=3)
    args = cli.parse_args()
    print(json.dumps(sync(Clip(args.take,timezone(timedelta(hours=args.utc_offset)))),indent=2))
