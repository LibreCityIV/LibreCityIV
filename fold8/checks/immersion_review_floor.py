"""Review local Mac duel logs. Heights of bone origins above the surveyed road, in mm."""
import argparse
from decimal import Decimal
from pathlib import Path

import iv_trial


def index(rows):
    by_frame = {(r["ms"], int(r["host_frame"])): r for r in rows}
    if not by_frame or len(by_frame) != len(rows):
        raise ValueError("empty or ambiguous series")
    return by_frame


def review(events):
    chosen, = events["duel_next"]
    if (chosen["same"], chosen["group"], chosen["actor"], chosen["anim"]) not in (
            ("1", "609", "1", "475"), ("1", "609", "1", "476")):
        raise ValueError("expected a tracked paired counter")
    gate = chosen["ms"], int(chosen["host_frame"]) + 1
    fall = index(events["duel_fall"])
    poses = index(events["duel_pose"])
    floor = index(events["duel_floor"])
    samples = sorted(floor)
    start = min(fall)[0]
    if [ms-start for ms, _ in samples] != list(range(2211, 4324, 33)):
        raise ValueError("expected a complete 33 ms road series")
    i = samples.index(gate)
    if i == 0 or i + 2 >= len(samples):
        raise ValueError("missing neighbours of task handover")
    heights = []
    for key in samples:
        pose = poses[key]
        body = ",".join(pose[k] for k in ("head", "left", "right")).split(",")
        ground = floor[key]["z"].split(",")
        if len(ground) != 5 or len(body) != 15 or len(floor[key]["mat"].split(",")) != 5:
            raise ValueError("expected five matched verticals")
        heights.append([float((Decimal(z) - Decimal(g)) * 1000)
                        for z, g in zip(body[2::3], ground)])
        if not all(abs(v) < 1601 for v in heights[-1]):
            raise ValueError("bad floor or bone height")
    print("anim", chosen["anim"], "gate ms", gate[0]-start, "ragdoll", fall[gate]["ragdoll"])
    print("mm: head, left forearm, left hand, right forearm, right hand")
    for j in (i-1, i, i+1, i+2):
        print(samples[j][0]-gate[0], heights[j], floor[samples[j]]["mat"])
    for label, rows in (("before", heights[:i]), ("from gate", heights[i:])):
        print(label, "min", list(map(min, zip(*rows))), "negative counts",
              [sum(h < 0 for h in col) for col in zip(*rows)])
    print("last", heights[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    for path in parser.parse_args().logs:
        with path.open(errors="replace") as log:
            review(iv_trial.parse(log))
