"""Reconstruct SurfaceFlinger display intervals from overlapping --latency dumps.

The last display in init is time zero. Each subsequent window includes the
gap to its first new display. Peak times mark the end of gaps >49.9 ms.
Only the directory name, counts and relative times go to stdout.
"""
import argparse
from bisect import bisect_right
import csv
import json
from pathlib import Path
import re
import sys

PACKAGE = "com.gta4recomp.fold8"
LAB_PACKAGE = PACKAGE + ".lab"


def _layers(*packages):
    names = "|".join(map(re.escape, packages))
    return re.compile(r"(?:[\da-fA-F]+ +)?SurfaceView\[(?P<package>" + names + r")/"
                      r"com\.gta4recomp\.MainActivity\]@\d+\(BLAST\)#\d+")


LAYER = _layers(PACKAGE, LAB_PACKAGE)
# Accept the isolated Lab3 archives without expanding the live collector's allowlist.
RECORDED_LAYER = _layers(PACKAGE, LAB_PACKAGE, PACKAGE + ".lab3")
XLAYER = re.compile(r"X\+\+ window#\d+")
FIELDS = ("run i phase overlap duplicates intervals duration_s p95_ms max_ms "
          "over_49_9_ms over_66_5_ms quiet_inner peaks_window_s peaks_run_s").split()


def native_package(layer):
    match = RECORDED_LAYER.fullmatch(layer)
    if not match:
        raise ValueError("expected the Fold8 game BLAST SurfaceView")
    return match["package"]


def canonical_layer(text, package):
    """Unwrap one --list result for --latency, preserving the hex prefix and BLAST number.

    Only the collector crosses this boundary. Recorded evidence must already
    contain the exact unwrapped name that was queried.
    """
    match = re.fullmatch(r"RequestedLayerState\{(?P<layer>" + LAYER.pattern +
                         r") parentId=[0-9]+\}(?:\r?\n)?", text, re.ASCII)
    if not match or match["package"] != package:
        raise ValueError("expected one RequestedLayerState for the exact Fold8 package")
    return match["layer"]


def same_package(roots):
    """Compare native inputs by package, independent of BLAST instance or layer number."""
    if len(roots) > 1 and len({native_package((root/"layer").read_text().strip()) for root in roots}) != 1:
        raise ValueError("native packages differ")


def fixed(ns, digits=9):
    """Exact seconds or milliseconds. Never round before testing a threshold."""
    whole, fraction = divmod(ns, 10**digits)
    return f"{whole}.{fraction:0{digits}d}"


def history(path):
    lines = path.read_text().splitlines()
    if not lines or not lines[0].isdecimal() or not int(lines[0]):
        raise ValueError(f"invalid refresh period in {path.name}")
    times = []
    duplicates = 0
    for line in lines[1:]:
        fields = line.split()
        if len(fields) != 3 or not all(v.isdecimal() for v in fields):
            raise ValueError(f"invalid latency row in {path.name}")
        # A second row for the same display can have ready=0. Only
        # actualPresentTime identifies the display. Skip pending fences.
        t = int(fields[1])
        if not 0 < t < 2**62:
            continue
        if times and t < times[-1]:
            raise ValueError(f"reversed display history in {path.name}")
        if times and t == times[-1]:
            duplicates += 1
        else:
            times.append(t)
    if not times:
        raise ValueError(f"no completed displays in {path.name}")
    return times, duplicates, int(lines[0])


def analyze(root, *, periods=False, winlator=False, intervals=None, p99=False):
    run = root.name or root.resolve().name
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", run):
        raise ValueError("invalid run name")
    layer = (root / "layer").read_text().strip()
    if winlator:
        if not XLAYER.fullmatch(layer):
            raise ValueError("expected the Winlator X++ game window")
    else:
        native_package(layer)
    rows = []
    previous = []
    for i, line in enumerate((root / "sf.jsonl").read_text().splitlines()):
        meta = json.loads(line)
        if (not isinstance(meta, dict) or type(meta.get("i")) is not int or meta["i"] != i or
                meta.get("phase") not in (("quiet", "active") if i else ("init",))):
            raise ValueError(f"invalid index or phase at sample {i}")
        current, duplicates, period = history(root / f"layer{i:02}.txt")
        if i == 0:
            origin = current[-1]
            previous = current
            previous_period = period
            continue

        start, end = previous[-1], current[-1]
        overlap = bisect_right(current, start)
        if not overlap or previous[-overlap:] != current[:overlap]:
            raise ValueError(f"incomplete overlap at sample {i}")
        if end == start:
            raise ValueError(f"no new displays at sample {i}")
        window = current[overlap-1:]
        gaps = [b-a for a, b in zip(window, window[1:])]
        if intervals is not None:
            intervals.append(gaps.copy())
        gaps.sort()
        peaks = [(a, b) for a, b in zip(window, window[1:]) if b-a > 49_900_000]
        phase = meta["phase"]
        # Keep the entire delayed interval outside both 600 ms edge regions.
        inner = sum(min(a-start, end-b) > 600_000_000 for a, b in peaks)
        rows.append(dict(run=run, i=i, phase=phase, overlap=overlap, duplicates=duplicates,
                         intervals=len(gaps), duration_s=fixed(end-start),
                         p95_ms=fixed(gaps[(95*len(gaps)-1)//100], 6),
                         max_ms=fixed(gaps[-1], 6), over_49_9_ms=len(peaks),
                         over_66_5_ms=sum(dt > 66_500_000 for dt in gaps),
                         quiet_inner=inner if phase == "quiet" else 0,
                         peaks_window_s="|".join(fixed(b-start) for _, b in peaks),
                         peaks_run_s="|".join(fixed(b-origin) for _, b in peaks)))
        if periods:
            # The header is a snapshot, not a per-frame measurement. Keep both
            # endpoints so a transition doesn't relabel a whole window.
            rows[-1].update(begin_period_ns=previous_period, end_period_ns=period)
            previous_period = period
        if p99:
            rows[-1]["p99_ms"] = fixed(gaps[(99*len(gaps)-1)//100], 6)
        previous = current
    if not rows:
        raise ValueError("need init and at least one measured window")
    return rows


def triplets(root, windows, *, replacements=None):
    """Return (shown, requested, ready) from the init boundary, including it."""
    # cadence verifies overlap on shown time. Also check the other two columns.
    # A replaced buffer can leave a zero-ready duplicate in pre-run history.
    # Validate all records starting with the baseline display, never earlier.
    origin = history(root / "layer00.txt")[0][-1]
    seen = {}
    for i in range(len(windows)+1):
        lines = (root / f"layer{i:02}.txt").read_text().splitlines()
        records = {}
        pending = {}
        for line in lines[1:]:
            desired, shown, ready = map(int, line.split())
            if not origin <= shown < 2**62:
                continue  # pre-run slot or pending fence
            if replacements is not None and not ready and shown not in records:
                # SurfaceFlinger reports the same actual time for a replaced
                # buffer and its successor. Require a completed successor.
                pending[shown] = pending.get(shown, 0) + 1
                continue
            if (shown in records or not 0 < ready <= shown or not 0 <= desired < 2**62 or
                    seen.setdefault(shown, (desired, ready)) != (desired, ready)):
                raise ValueError("duplicate display or inconsistent latency records")
            records[shown] = (desired, ready)
            if shown in pending:
                # Overlapping dumps can start midway through the same group.
                replacements[shown] = max(replacements.get(shown, 0), pending.pop(shown))
        if pending:
            raise ValueError("unresolved display without readiness")
    times = [(t, *values) for t, values in seen.items()]
    if len(times) != 1 + sum(w["intervals"] for w in windows):
        raise ValueError("latency coverage mismatch")
    return times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--periods", action="store_true",
                        help="include SurfaceFlinger refresh periods at both window boundaries")
    parser.add_argument("--p99", action="store_true",
                        help="append the nearest-rank p99 display interval in ms for each window")
    parser.add_argument("--winlator", action="store_true",
                        help="require the direct X++ layer of an isolated Winlator run")
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if not args.winlator:
        try:
            same_package(args.runs)
        except (OSError, ValueError) as exc:
            parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    rows = []
    seen = set()
    for root in args.runs:
        try:
            block = analyze(root, periods=args.periods, winlator=args.winlator, p99=args.p99)
        except OSError as exc:
            parser.error(f"cannot read sample files ({exc.strerror})")
        except ValueError as exc:
            parser.error(str(exc))
        if block[0]["run"] in seen:
            parser.error("duplicate run name")
        seen.add(block[0]["run"])
        rows.extend(block)
    extra = ["begin_period_ns", "end_period_ns"] if args.periods else []
    if args.p99:
        extra.append("p99_ms")
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS + extra, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
