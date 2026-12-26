"""Compile a measured wall position and a bounded camera and pose list for CE."""
import argparse
import json
import math
from pathlib import Path


def require(value):
    if not value:
        raise ValueError("invalid or out-of-range SC01 scene")


def compile_scene(scene):
    require(set(scene) == {"site", "camera", "poses"})
    x, y, z, nx, ny = scene["site"]
    side, distance, height = scene["camera"]
    poses = scene["poses"]
    require(1 <= len(poses) <= 5)

    def mm(q, lo, hi):
        require(type(q) in (float, int) and math.isfinite(q) and lo <= q <= hi)
        return round(q*1000)

    values = [mm(x-919, -24, 24), mm(y+563, -24, 24), mm(z-13.1, -1.15, 1.15),
              mm(nx, -1, 1), mm(ny, -1, 1), mm(side, -4, 4), mm(distance, 2.4, 6.5),
              mm(height, .7, 4), len(poses)]
    require(abs(values[3]**2+values[4]**2-1000000) <= 2500)
    for gap, angle in poses:
        require(type(angle) is int and 0 <= angle < 360)
        values.extend((mm(gap, .3, 1.2), angle))
    values.extend([0]*(19-len(values)))
    return "SC01" + "".join(f"{n+50000:05d}" for n in values)


def from_survey(take):
    import iv_trial
    events = iv_trial.parse((take/"run.log").read_text().splitlines())
    start, = events["compare_start"]
    end, = events["compare_end"]
    sites = [s for s in events["site"] if s["kind"] == "wall" and start["ms"] <= s["ms"] <= end["ms"]]
    require(sites and start["survey"] == "1")
    site = [float(sites[0][key]) for key in ("x", "y", "z", "nx", "ny")]
    front = round(math.degrees(math.atan2(site[3], -site[4])))
    plan = dict(site=site, camera=[1.25, 3.2, 1.55],
                poses=[[gap, (front+offset) % 360] for gap, offset in
                       [(.42, 0), (.36, 90), (.36, -90), (.42, 180), (.32, 45)]])
    compile_scene(plan)
    return plan


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("take", type=Path)
    print(json.dumps(from_survey(cli.parse_args().take), indent=2))
