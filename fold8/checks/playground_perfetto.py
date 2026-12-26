"""Export one local Playground run as Chrome Trace JSON for Perfetto.

Times are relative to the successful teleport. Frame boundaries are recorder
timestamps after Present, not display times. Track IDs are local to this file.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys


FRAMES = "frame ns draws tex vb ib rt vs ps states hits constants inputs hr events dropped capture"
ACTIONS = "frame ns op a b"


def rows(path, fields, label):
    with path.open(newline="", encoding="utf-8") as src:
        reader = csv.reader(src, strict=True)
        names = fields.split()
        if next(reader, None) != names:
            raise ValueError(f"{path.name}: unexpected header")
        for i, row in enumerate(reader, 2):
            if len(row) != len(names):
                raise ValueError(f"{path.name}:{i}: wrong field count")
            values = dict(zip(names, row))
            for key, raw in values.items():
                if key != label:
                    if not raw.isascii() or not raw.isdigit() or len(raw) > 20:
                        raise ValueError(f"{path.name}:{i}: invalid {key}")
                    values[key] = int(raw)
                    width = 64 if key in ("ns", "states", "hits", "constants") else 32
                    if values[key] >= 1 << width:
                        raise ValueError(f"{path.name}:{i}: out-of-range {key}")
            yield values


def export(run):
    trace = run / "trace"
    frames = list(rows(trace / "frames.csv", FRAMES, "capture"))
    times = [0]
    for n, f in enumerate(frames, 1):
        if f["frame"] != n or not times[-1] < f["ns"] < 2**63:
            raise ValueError(f"gap or invalid time at frame {n}")
        off = f["capture"] == "off" and f["events"] == 0
        captured = f["capture"] == "ok" and 2 <= f["events"] <= 196609
        if f["hr"] or f["dropped"] or not (off or captured):
            raise ValueError(f"failed or incomplete frame {n}")
        times.append(f["ns"])

    counts = Counter()
    arrival = down = arm = None
    walks = []
    last_ns = last_frame = 0
    for row in rows(trace / "actions.csv", ACTIONS, "op"):
        n, ns = row["frame"], row["ns"]
        if row["op"] not in ("teleport", "input.key", "input.button", "input.axis", "play.arm"):
            raise ValueError("unrecognized action")
        if (not 1 <= n < len(times) or n < last_frame or ns < last_ns
                or not times[n-1] <= ns <= times[n]):
            raise ValueError("action outside its frame or out of order")
        last_ns, last_frame = ns, n
        counts[n] += 1
        if row["op"] == "teleport":
            if arrival or row["b"] not in (0, 1):
                raise ValueError("failed or repeated arrival")
            if row["b"] == 1:
                arrival = row
        elif row["op"] == "play.arm":
            if not arrival or arm or down or walks or not 1 <= row["a"] <= 3 or row["b"]:
                raise ValueError("invalid W release request")
            arm = row
        elif arrival and row["op"] == "input.key" and row["a"] == 17:
            if row["b"] == 1 and not down:
                down = row
            elif row["b"] == 0 and down and ns > down["ns"]:
                walks.append((down, row))
                down = None
            else:
                raise ValueError("invalid W sequence")
    if not arrival or down or any(f["inputs"] != counts[f["frame"]] for f in frames):
        raise ValueError("missing arrival, W release or recorded actions")

    tracks = ("Playground input", "Present boundaries", "FoldInputs captures")
    events = [dict(ph="M", name="thread_name", pid=1, tid=i, args=dict(name=name))
              for i, name in enumerate(tracks, 1)]

    def mark(track, name, ns, frame, end=None, **args):
        # Chrome Trace timestamps are microseconds. Subtract before conversion.
        event = dict(pid=1, tid=track, name=name, ts=(ns-arrival["ns"])/1000,
                     args=dict(frame=frame, **args))
        if end is None:
            event.update(ph="i", s="t")
        else:
            event.update(ph="X", dur=(end-ns)/1000)
        events.append(event)

    mark(1, "arrival", arrival["ns"], arrival["frame"])
    if arm:
        if len(walks) != 1 or walks[0][1]["ns"] - arm["ns"] >= 30_000_000_000:
            raise ValueError("missing or late W release")
        up = walks[0][1]["frame"]
        if [f["frame"] for f in frames if f["capture"] == "ok"] != list(range(up+1, up+arm["a"]+1)):
            raise ValueError("capture outside W release group")
        mark(1, "Capture armed", arm["ns"], arm["frame"], frames=arm["a"])
    for start, stop in walks:
        mark(1, "W held", start["ns"], start["frame"], stop["ns"], end_frame=stop["frame"])
        mark(1, "W released", stop["ns"], stop["frame"])
    captures = 0
    for f in frames[arrival["frame"]-1:]:
        n, ns = f["frame"], f["ns"]
        if n == arrival["frame"]:
            mark(2, "First boundary", ns, n)
        else:
            mark(2, "Present interval", times[n-1], n, ns, draws=f["draws"])
        if f["capture"] == "ok":
            mark(3, "Capture recorded", ns, n, events=f["events"])
            captures += 1
    if not captures or any(trace.glob("*.part")):
        raise ValueError("no capture after arrival or unfinished trace")
    return {"traceEvents": events}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="directory containing trace/frames.csv and trace/actions.csv")
    try:
        json.dump(export(parser.parse_args().run), sys.stdout, separators=(",", ":"))
        print()
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
