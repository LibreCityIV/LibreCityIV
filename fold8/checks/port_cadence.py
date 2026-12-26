"""Summarize 120 existing FoldTrace timestamps immediately before each CE capture."""
import argparse
import csv
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WINDOW = 120
FIELDS = ("first last intervals min_draws max_draws p50_us p95_us max_us max_end_frame "
          "over_50ms over_66666us over_2s capture_gap_us").split()


def window(rows, frame, draws):
    i, = [j for j, r in enumerate(rows) if int(r["frame"]) == frame]
    capture = rows[i]
    if (i < WINDOW or capture["capture"] != "ok" or int(capture["draws"]) != draws
            or int(capture["hr"]) or int(capture["dropped"])):
        raise ValueError("incomplete capture")
    before = rows[i-WINDOW:i]
    for n, r in enumerate(before, frame-WINDOW):
        if (n != int(r["frame"]) or r["capture"] != "off"
                or any(int(r[k]) for k in ("hr", "dropped", "events", "inputs"))):
            raise ValueError("non-contiguous or instrumented window")
    times = [int(r["ns"]) for r in before] + [int(capture["ns"])]
    gaps = [b-a for a, b in zip(times, times[1:])]
    if min(gaps) <= 0:
        raise ValueError("non-monotonic timestamps")
    # Keep the instrumented interval separate. Preserve every other gap, even a pause.
    capture_gap = gaps.pop()
    ordered = sorted(gaps)
    count = len(ordered)
    sizes = [int(r["draws"]) for r in before]

    def percentile(p):
        return ordered[(count*p+99)//100 - 1] // 1000

    return [frame-WINDOW, frame-1, count, min(sizes), max(sizes), percentile(50),
            percentile(95), percentile(100), frame-WINDOW+1+gaps.index(ordered[-1]),
            *(sum(g > t*1000 for g in gaps) for t in (50000, 66666, 2000000)), capture_gap//1000]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    frames = parser.parse_args().frames
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(["run", "scene", "frame", *FIELDS, "csv_sha256"])
    with (HERE.parent / "evidence/post-frames.csv").open() as stream:
        for row in csv.DictReader(stream):
            path = frames / row["run"] / row["scene"] / "frames.csv"
            data = path.read_bytes()
            rows = list(csv.DictReader(data.decode().splitlines()))
            summary = window(rows, int(row["frame"]), int(row["draws"]))
            output.writerow([row["run"], row["scene"], row["frame"], *summary,
                             hashlib.sha256(data).hexdigest()])


if __name__ == "__main__":
    main()
