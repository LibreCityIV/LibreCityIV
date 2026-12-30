"""Offline comparison of native CE walks or drives with the same game settings.

Complete native runs require a verified F10 stop and new displays in every window.
Optional Winlator controls use the direct X++ layer and the same graphics
words. They lack native F10 and process CPU data, so those cells stay empty.
--prefix N is diagnostic only. Never assign whole-run CPU or heat to a prefix.
Task CPU is expressed in occupied cores over each pair of /proc snapshots.
Temperature endpoints use the current SKIN reading when recorded. Peaks
retain the hotter of the guard and live readings, even outside the window.
"""
import argparse
import csv
import math
from pathlib import Path
import re
import sys
import tempfile

import cadence
import drive_path
import launch_stop
import road
import versus


def task(line):
    """stat 14, 15, 22. comm may contain spaces and closing parentheses."""
    m = re.fullmatch(r"(\d+) \((.*)\) (.+)", line)
    if not m:
        raise ValueError("invalid proc stat")
    fields = m[3].split()
    if len(fields) < 20:
        raise ValueError("short proc stat")
    user, system, start = (int(fields[n-3]) for n in (14, 15, 22))
    if min(user, system, start) < 0:
        raise ValueError("negative proc field")
    return (int(m[1]), m[2], start), user+system


def snapshot(path):
    lines = path.read_text().splitlines()
    if len(lines) < 5:
        raise ValueError("incomplete task snapshot")
    hz = int(lines[0])
    t0, t1 = [float(line.split()[0]) for line in (lines[1], lines[-1])]
    if hz <= 0 or not 0 < t0 <= t1 or not 0 <= t1-t0 <= .5:
        raise ValueError("invalid or very slow task snapshot")
    pid, ticks = task(lines[2])
    by_tid = dict(map(task, lines[3:-1]))
    if len({k[0] for k in by_tid}) != len(lines)-4:
        raise ValueError("duplicate task ID")
    return hz, (t0+t1)/2, pid, ticks, by_tid


def cpu(root, first, last):
    before, after = [root / f"tasks-{x}.txt" for x in ("before", "after")]
    blank = dict(task_span_s=None, task_extra_s=None, app_cores=None, main_cores=None, render_cores=None)
    if first is None or not (before.exists() or after.exists()):
        return blank
    hz, t0, pid, start, old = snapshot(before)
    hz2, t1, pid2, end, new = snapshot(after)
    if hz != hz2 or pid != pid2 or end <= start or t1 <= t0:
        raise ValueError("restarted process or invalid task clock")
    # Guard work after the last sample may extend the snapshot by several
    # tenths of a second. Show the difference rather than treating spans as equal.
    if not -.05 <= first-t0 <= 1 or not -.05 <= t1-last <= 2:
        raise ValueError("task snapshots do not bracket the measured windows")
    scale = hz*(t1-t0)

    def cores(name):
        keys = {k for k in old if k[1] == name}
        if not keys or keys != {k for k in new if k[1] == name}:
            raise ValueError(f"{name} missing or changed identity")
        deltas = [new[k]-old[k] for k in keys]
        if min(deltas) < 0:
            raise ValueError("decreasing task ticks")
        return sum(deltas)/scale

    return dict(task_span_s=t1-t0, task_extra_s=(t1-t0)-(last-first), app_cores=(end-start)/scale,
                main_cores=cores("GTA4_Main"), render_cores=cores("GTA4_Render"))


def thermal(root, seconds):
    # Older captures have only the guard value, which can retain a cached
    # high temperature long after the phone has cooled.
    data = []
    with (root / "heat.csv").open() as file:
        rows = csv.DictReader(file)
        fields = rows.fieldnames or []
        if not {"t", "status", "skin"} <= set(fields) or len(set(fields)) != len(fields):
            raise ValueError("invalid thermal columns")
        source = "live" if "live" in fields else "skin"
        for r in rows:
            if None in r or None in r.values():
                raise ValueError("incomplete thermal sample")
            t, level = float(r["t"]), int(r["status"])
            guard, current = float(r["skin"]), float(r[source])
            if not math.isfinite(t) or level < 0 or not (0 < guard < 100 and 0 < current < 100):
                raise ValueError("invalid thermal samples")
            data.append((t, level, current, max(guard, current)))
    if not data:
        raise ValueError("invalid thermal samples")
    if any(b[0] <= a[0] for a, b in zip(data, data[1:])):
        raise ValueError("non-increasing thermal clock")
    summary = dict(skin_source=source, launch_skin_c=data[0][2], session_peak_c=max(x[3] for x in data),
                   session_status_max=max(x[1] for x in data), window_first_c=None,
                   window_last_c=None, window_peak_c=None, window_status_max=None)
    span = root / "sample-span.txt"
    if seconds is not None and span.exists():
        t0, t1 = map(float, span.read_text().split())
        part = [x for x in data if t0 <= x[0] <= t1]
        if (not -.2 <= t1-t0-seconds <= 2 or not part or part[0][0]-t0 > 3 or
                t1-part[-1][0] > 3 or any(b[0]-a[0] > 4 for a, b in zip(part, part[1:]))):
            raise ValueError("thermal trace does not cover the measurement")
        summary.update(window_first_c=part[0][2], window_last_c=part[-1][2],
                       window_peak_c=max(x[3] for x in part), window_status_max=max(x[1] for x in part))
    return summary


def windows(root, records, prefix):
    if not prefix:
        return cadence.analyze(root, periods=True)
    # Restrict only the index read by the existing history validator. Do not
    # edit the original capture or silently drop a stall from a full run.
    with tempfile.TemporaryDirectory() as work:
        view = Path(work) / "prefix"
        view.mkdir()
        (view / "sf.jsonl").write_text("\n".join(records[:prefix+1]))
        for name in ["layer", *(f"layer{i:02}.txt" for i in range(prefix+1))]:
            (view / name).symlink_to((root / name).resolve())
        return cadence.analyze(view, periods=True)


def route(root, winlator=False):
    """Whole 190 s drive, deliberately separate from the display sample."""
    path = root / ("events.json" if winlator else "fold-drive.csv")
    info = drive_path.summarize(*drive_path.read(path, winlator))
    if not winlator:
        with path.open() as stream:
            last = list(csv.DictReader(stream))[-1]
        if (root / "fold-drive.result").read_text().split() != ["OK", last["car"], last["goal"]]:
            raise ValueError("missing or mismatched FoldDrive result")
    return {"drive_" + k: info[k] for k in ("seconds", "distance_m", "moving_s", "goals_reached")}


def analyze(root, drive=False, prefix=None, *, winlator=False):
    records = (root / "sf.jsonl").read_text().splitlines()
    count = len(records)-1
    expected = 100 if drive else 42
    if not (0 < (prefix or expected) <= count <= expected):
        raise ValueError(f"expected {expected} windows, found {count}")
    if winlator and prefix is not None:
        raise ValueError("Winlator control requires a complete recording")
    rows = cadence.analyze(root, periods=True, winlator=True) if winlator else windows(root, records, prefix)
    if any((w["phase"] == "active") != (not drive and w["i"] in (15, 29)) for w in rows):
        raise ValueError("unexpected movement windows")
    if any(not 16_600_000 <= w[k] <= 16_750_000 for w in rows for k in ("begin_period_ns", "end_period_ns")):
        raise ValueError("expected 60 Hz")
    replaced = {}
    shown = cadence.triplets(root, rows, replacements=replaced)
    meters = [versus.meter(root / f"meters{i:02}.txt") for i in range(len(rows)+1)]
    info = road.summarize(shown, meters)
    if abs(info["seconds"] - info["meter_s"]) > .20:
        raise ValueError("display span diverges from counters, check for a stall")
    if info["cpu_pct"] is None:
        raise ValueError("system CPU accounting incomplete")
    clean = None
    if not winlator:
        try:
            with (root / "run.log").open(errors="replace") as log:
                launch_stop.verify(log)
            clean = True
        except ValueError:
            if not prefix:
                raise
            clean = False
    first, last = (None, None) if prefix or winlator else (meters[0][0], meters[-1][0])
    return dict(run=root.name, mode="drive" if drive else "walk", scope="prefix" if prefix else "full",
                recorded_windows=count, windows=len(rows), clean_stop=clean,
                replaced=sum(replaced.get(t, 0) for t, _, _ in shown[1:]),
                **{k: info[k] for k in ("n", "seconds", "fps", "target_pct", "p95_ms", "p99_ms",
                                        "max_ms", "over_49_9_ms", "over_66_5_ms", "ready_to_show_p95_ms",
                                        "cpu_pct", "gpu_pct", "gpu_mhz", "gpu_mcycles_per_display")},
                **cpu(root, first, last), **thermal(root, None if prefix else info["meter_s"]),
                **(route(root, winlator) if drive and not prefix else {}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drive", action="store_true")
    parser.add_argument("--prefix", type=int, help="first N windows only, ignoring later exit errors")
    parser.add_argument("--winlator", type=Path, action="append", default=[],
                        help="additional complete Winlator control directory, repeatable")
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if args.prefix is not None and args.prefix <= 0:
        parser.error("prefix must be positive")
    roots = args.runs + args.winlator
    if len({p.name for p in roots}) != len(roots):
        parser.error("duplicate run name")
    if args.prefix is not None and args.winlator:
        parser.error("Winlator control requires a complete recording")
    try:
        cadence.same_package(args.runs)
    except (OSError, ValueError) as error:
        parser.error(error.strerror if isinstance(error, OSError) else str(error))
    rows = []
    settings = None
    for root in roots:
        try:
            win = root in args.winlator
            cfg = (root / ("raw/road.cfg" if win else "game.cfg")).read_bytes()
            if settings is None:
                settings = cfg
            # Compare the graphics block across platforms, the entire file
            # between native runs. This layout is specific to the reference SETTINGS.CFG.
            matches = settings[580:632] == cfg[580:632] if win else settings == cfg
            if len(cfg) != 1469 or cfg[628:632] != bytes(4) or not matches:
                raise ValueError("settings differ or clips enabled")
            row = analyze(root, args.drive, args.prefix, winlator=win)
            if args.winlator:
                row["platform"] = "Winlator" if win else "ARM64"
            rows.append(row)
        except (OSError, ValueError, KeyError, IndexError, OverflowError) as error:
            parser.error(f"{root.name}: " + (error.strerror if isinstance(error, OSError) else str(error)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
