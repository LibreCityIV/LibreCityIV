"""Audit chronological FoldDrive pairs offline, without publishing capture paths.

--pair is exploratory. --aa checks two runs of the same ARM64 package and
optionally four subsequent drives in ARM64 / Reference 150 / Reference 150 / ARM64 order.
A single reference trace is valid only on the same uninterrupted clock base.
"""
import argparse
from bisect import bisect_left
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

import cadence
import ce_fold_ab
import display_cost
import drive_motion as motion
import drive_pairs as dp
import drive_path
import launch_stop
import road
import versus


class InvalidSeries(ValueError):
    """Fixed diagnostic safe to print without including private inputs."""


@dataclass
class Run:
    win: bool
    build: str
    cfg: bytes
    heat: dict
    path: list
    windows: list
    meters: list
    display: tuple
    origin: float | None
    package: str | None


def identity(root, win):
    """Identify what ran, not the package present before a temporary install."""
    if win:
        log = (root/"raw/GTAIV_d3d9.log").read_text(errors="replace")
        setup = (root/"raw/setup").read_text()

        def checksum(suffix):
            matches = [line[:64] for line in setup.splitlines()
                       if re.match(r"^[0-9a-f]{64}  ", line) and line.endswith(suffix)]
            if len(matches) != 1:
                raise InvalidSeries("missing or ambiguous Reference 150 checksum")
            return matches[0]

        if checksum("  GTAIV.exe") != launch_stop.VERIFIED.split("=")[1]:
            raise InvalidSeries("unexpected Reference 150 CE")
        build = checksum("/syswow64/d3d9.dll")
        arch = "x86"
    else:
        log = (root/"run.log").read_text(errors="replace")
        launch_stop.verify(log.splitlines())
        if launch_stop.VERIFIED not in log:
            raise InvalidSeries("unverified native CE")
        control = (root.parent/(root.name+".log")).read_text(errors="replace")
        targets = re.findall(r"^target ([0-9a-f]{64})$", control, re.M)
        if len(targets) != 1:
            raise InvalidSeries("expected one target APK hash in controller log")
        build = targets[0]
        arch = "aarch64"
    if (f"Build: {arch} " not in log or
            set(re.findall(r"Enabling frame rate limiter \(([^)]+)\)", log)) != {"30.0 FPS"} or
            set(re.findall(r"Present mode:\s+(\S+)", log)) != {"VK_PRESENT_MODE_FIFO_KHR"} or
            set(re.findall(r"Buffer size:\s+(\S+)", log)) not in ({"2040x1540"}, {"1540x2040"})):
        raise InvalidSeries("check DXVK architecture, limiter, FIFO and dimensions")
    return build


def load(root, offsets, zone, limits, pad, *, scan=False):
    layer = (root/"layer").read_text().strip()
    win = bool(cadence.XLAYER.fullmatch(layer))
    package = None if win else cadence.native_package(layer)
    rows = cadence.analyze(root, reference=win, periods=True)
    if any(r["phase"] != "quiet" or not 16_600_000 <= r[k] <= 16_750_000
           for r in rows for k in ("begin_period_ns", "end_period_ns")):
        raise InvalidSeries("expected automated drive at 60 Hz")
    cfg = (root/"game.cfg").read_bytes()
    if len(cfg) != 1469 or cfg[628:632] != bytes(4):
        raise InvalidSeries("unexpected settings or clips enabled")
    build = identity(root, win)
    seconds = sum(float(r["duration_s"]) for r in rows)
    heat = ce_fold_ab.thermal(root, seconds)
    # Older captures have no collector span. These can be explored, never
    # accepted as a temperature-checked repeat of the same build.
    with (root/"heat.csv").open() as stream:
        samples = [float(r["t"]) for r in csv.DictReader(stream)]
    if samples[-1]-samples[0] < drive_path.LIMIT_MS/1000:
        raise InvalidSeries("incomplete thermal history")
    if heat["session_peak_c"] >= 45 or heat["session_status_max"] >= 3:
        raise InvalidSeries("thermal stop reached")
    path = drive_path.read(root/("events.json" if win else "fold-drive.csv"), win)[0]
    if scan:
        # start_s is the drive-relative time of the last display in layer00.
        origin = next(motion.analyze(root, win, offsets, zone, pad))["start_s"]
        meters = [versus.meter(root/f"meters{i:02}.txt") for i in range(len(rows)+1)]
        moving = []
    else:
        moving, meters = dp.moving_windows(root, win, offsets, zone, pad, limits, path)
        origin = None
    replacements = {}
    times = cadence.triplets(root, rows, replacements=replacements)
    return Run(win, build, cfg, heat, path, moving, meters, (rows, times, replacements), origin, package)


def validate(runs, diagnostic):
    if len({r.package for r in runs if not r.win}) > 1:
        raise InvalidSeries("native packages differ")
    if not diagnostic and (len(runs) not in (2, 6) or
                           any(r.win != (i in (3, 4)) for i, r in enumerate(runs))):
        raise InvalidSeries("expected native A/A then optionally A/B B/A")
    for left, right in zip(runs, runs[1:]):
        if (left.meters[-1][0] >= right.meters[0][0] or
                left.display[1][-1][0] >= right.display[1][0][0]):
            raise InvalidSeries("overlapping, repeated or out-of-order drives")
        if left.cfg[52:64] != right.cfg[52:64] or left.cfg[580:632] != right.cfg[580:632]:
            raise InvalidSeries("colour, traffic or graphics settings differ")
    for win in (False, True):
        group = [r for r in runs if r.win == win]
        if not diagnostic and len({r.build for r in group}) > 1:
            raise InvalidSeries("build changed within control platform")
        if len({r.cfg for r in group}) > 1:
            raise InvalidSeries("settings changed within platform")
    if not diagnostic and any(r.heat["window_first_c"] is None for r in runs):
        raise InvalidSeries("control requires thermal coverage via sample-span.txt")
    if not diagnostic and any(len(r.meters) != 101 for r in runs):
        raise InvalidSeries("expected 100 complete windows per drive")


def metrics(run, selected):
    ids = {w["i"] for w in selected}
    cost = display_cost.summarize(*run.display, ids, pacing=True)
    pooled = dp.summarize(selected, run.meters)
    counts = {key: sum(w[key] for w in selected) for key in road.long_intervals([])}
    if (len(ids) != len(selected) or cost["n"] != pooled["n"] or
            cost["replaced"] != pooled["replaced"] or
            cost["long"] != pooled["over_49_9_ms"] or sum(counts.values()) != cost["long"]):
        raise InvalidSeries("window and display counts disagree")
    return dict(platform="Reference 150" if run.win else "ARM64", build_sha256=run.build,
                **{k: run.heat[k] for k in ("launch_skin_c", "session_peak_c", "session_status_max",
                                           "window_first_c", "window_last_c", "window_peak_c")},
                **{k: pooled[k] for k in ("pairs", "speed_mps", "seconds", "n", "fps", "gpu_mhz",
                                           "gpu_pct", "cpu_pct", "over_49_9_ms", "over_66_5_ms")},
                **{k: cost[k] for k in ("p95_ms", "p99_ms", "wait_p95_ms", "wait_p99_ms",
                                         "replaced", "long_with_replacement", "steady_with_replacement",
                                         "replaced_with_context", "replacement_near_long")},
                long_per_1000=1000*cost["long"]/cost["n"], **counts)


def analyze(runs, limits, pad, *, diagnostic=False):
    if diagnostic and len(runs) != 2:
        raise InvalidSeries("expected one diagnostic pair")
    validate(runs, diagnostic)
    labels = ["pair"] if diagnostic else ["AA", "AB", "BA"]
    for i, (a, b) in enumerate(zip(runs[::2], runs[1::2], strict=True)):
        if i:
            for run in (a, b):
                dp.check_route(runs[0].path, run.path, limits)
        dp.check_route(a.path, b.path, limits)
        # Keep tie-breaking in the same platform order for AB and BA.
        if a.win and not b.win:
            pairs = [(x, y) for y, x in dp.match(b.windows, a.windows, speed_delta=3)]
        else:
            pairs = dp.match(a.windows, b.windows, speed_delta=3)
        if not pairs:
            raise InvalidSeries("no moving pairs at 10 m and 3 m/s")
        close = [(x, y) for x, y in pairs if abs(x["gpu_mhz"]-y["gpu_mhz"]) <= 5]
        for selection, subset in (("speed3", pairs), ("speed3_mhz5", close)):
            if not subset:
                continue
            both = sum(min(x["over_49_9_ms"], y["over_49_9_ms"]) > 0 for x, y in subset)
            for side, run in enumerate((a, b)):
                yield dict(order=labels[i], sequence=2*i+side+1, selection=selection,
                           from_m=limits[0], to_m=limits[1], pad_ms=pad,
                           max_gap_m=max(dp.gap(x, y) for x, y in subset),
                           both_long_windows=both,
                           **metrics(run, [pair[side] for pair in subset]))


def scan_route(runs, limits, pad):
    """Localize gaps along the driven path. No speed matching or A/B estimates."""
    validate(runs, diagnostic=True)
    for sequence, run in enumerate(runs, 1):
        if sequence > 1:
            dp.check_route(runs[0].path, run.path, limits)
        path = run.path
        _, events, replaced = run.display
        ts = [p.ms/1000 for p in path]
        ds = drive_path.distances(path)
        margin = (max(b.ms-a.ms for a, b in zip(path, path[1:]))+pad)/1000
        shown = [run.origin+(t-events[0][0])/1e9 for t, _, _ in events]
        for start in range(*limits, 20):
            end = min(start+20, limits[1])
            left, right = motion.distance_bounds(path, (start, end))
            if left < shown[0] or right > shown[-1]:
                raise InvalidSeries("incomplete display coverage for scan")
            # Keep entire adjacent intervals, with the same guard as the
            # motion test at both ends. Stops and edge cases are excluded.
            gaps, counts = [], road.long_intervals([])
            changes = 0
            for j in range(bisect_left(shown, left+margin)+1, bisect_left(shown, right-margin)):
                a, b = shown[j-1:j+1]
                k = max(0, bisect_left(ts, a-margin)-1)
                if motion.state(path[k:bisect_left(ts, b+margin)+1], a, b,
                                a-margin, b+margin)[0] != "moving":
                    continue
                gap = events[j][0]-events[j-1][0]
                gaps.append(gap)
                changes += replaced.get(events[j][0], 0)
                if gap > 49_900_000:
                    for key, n in road.long_intervals(events[j-1:j+1]).items():
                        counts[key] += n
            # The centre fixes the location across runs even if traffic
            # changes the amount of time spent inside the distance band.
            x, y, z, _ = dp.interpolate(path, ds, ts, (start+end)/2)
            yield dict(sequence=sequence, platform="Reference 150" if run.win else "ARM64",
                       build_sha256=run.build, from_m=start, to_m=end, pad_ms=pad,
                       mid_x=x, mid_y=y, mid_z=z, n=len(gaps), seconds=sum(gaps)/1e9,
                       over_49_9_ms=sum(counts.values()), replaced=changes,
                       max_ms=max(gaps)/1e6 if gaps else None, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--log-zone", required=True)
    parser.add_argument("--distance-m", type=int, nargs=2, default=(100, 750))
    parser.add_argument("--pad-ms", type=int, default=100)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pair", nargs=2, type=Path, metavar=("FIRST", "SECOND"))
    mode.add_argument("--aa", nargs=2, type=Path, metavar=("A1", "A2"))
    mode.add_argument("--scan", nargs="+", type=Path, metavar="RUN",
                      help="exploratory 20 m bands, in chronological order")
    parser.add_argument("--abba", nargs=4, type=Path, metavar=("A3", "B1", "B2", "A4"))
    args = parser.parse_args()
    if args.abba and not args.aa:
        parser.error("--abba requires --aa")
    if not 0 <= args.distance_m[0] < args.distance_m[1] or args.pad_ms < 0:
        parser.error("invalid distance or padding")
    try:
        offsets = motion.clocks(args.tool, args.trace)
        zone = ZoneInfo(args.log_zone)
        roots = args.scan or args.pair or args.aa + (args.abba or [])
        runs = [load(p, offsets, zone, args.distance_m, args.pad_ms, scan=bool(args.scan))
                for p in roots]
        rows = list(scan_route(runs, args.distance_m, args.pad_ms) if args.scan else
                    analyze(runs, args.distance_m, args.pad_ms, diagnostic=bool(args.pair)))
    except InvalidSeries as error:
        parser.error(str(error))
    except (OSError, KeyError, TypeError, IndexError, ValueError, OverflowError, csv.Error,
            subprocess.CalledProcessError) as error:
        # Never pass through a private file name, log line or identifier.
        parser.error("check drive inputs, order, builds, settings, route and same-boot clocks "
                     f"({type(error).__name__})")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
