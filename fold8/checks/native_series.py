"""Opt-in native FoldDrive comparison for one same-boot trace. No promotion decision.

Freeze a fold8.drive.fifo30.v1 plan before collection. It names change (none,
pgo or stream_wait), arms (apk_sha256, record_sha256, stream_wait), order,
unique session directory names, distance_m and drive-relative capture_ms bounds.
Use apk.py's records/ beside the plan. Each session has the usual drive inputs,
one FoldProfiler CSV and a separate observations.json. Use build_record.encode
for canonical JSON. See native_series_test.example for the file layout. The
collector must independently observe the session profile digest, conditions and
scene. Legacy FoldDrive alone cannot provide them. A digest binds these claims
to the input bytes but cannot authenticate the observer or the collection order.

The contract compares 100 complete 60 Hz display windows within a 190 s drive,
not the unobserved remainder. Endpoints must be within 250 ms of the plan.
Require equal settings, cache states, conditions and scene at every window,
1 C maximum spread at launch and capture start, camera within 1 m, angles
within 2 degrees and FOV within 1 degree. Match at least 80% of moving windows
on each side at 10 m and 3 m/s. A/A may differ by at most 5 long gaps per 1000.
Exit 0 for eligible evidence, 1 for a violation, 2 for insufficient evidence.
"""
import argparse
import csv
from itertools import combinations
import json
import math
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

import build_record as record
import drive_series as series
from native_identity import builds, check, Missing, need, Rejected, runtime


SCHEMA = "fold8.drive.fifo30.v1"
ORDERS = {controls+orders for controls in ("AA", "AAAA")
          for orders in ("", "ABBA", "BAAB", "ABBABAAB", "BAABABBA")}


def capture_id(root):
    """Bind observations to the controller, raw samples, launch and profiler."""
    names = ["run.log", "sf.jsonl", "layer", "heat.csv", "sample-span.txt", "game.cfg",
             "fold-drive.csv", "fold-drive.result"]
    for pattern in ("layer*.txt", "meters*.txt", "fold-profiler-*.csv"):
        names.extend(p.name for p in root.glob(pattern))
    return record.identity([record.digest(root.with_suffix(".log")), record.hashes(root, names)])


def contract(plan):
    keys = {"schema", "order", "change", "arms", "sessions", "capture_ms", "distance_m"}
    need(keys <= plan.keys(), "missing_plan_fields")
    check(plan["schema"] == SCHEMA and plan["order"] in ORDERS and set(plan) == keys,
          "contract_or_order")
    order, sessions = plan["order"], plan["sessions"]
    check(("B" not in order) == (plan["change"] == "none"), "control_or_comparison")
    check(isinstance(sessions, list) and isinstance(plan["arms"], dict), "plan_shape")
    need(len(sessions) >= len(order), "missing_attempt")
    check(len(sessions) == len(order) == len(set(sessions))
          and all(re.fullmatch(r"[a-zA-Z0-9][\w-]*", s) for s in sessions), "session_list")
    for key in ("capture_ms", "distance_m"):
        lo, hi = plan[key]
        check(type(lo) is int and type(hi) is int and 0 <= lo < hi, "bounds")
    check(plan["capture_ms"][1] <= series.drive_path.LIMIT_MS, "capture_bounds")


def scene(data, display):
    """Monotonic ns at display midpoint ±50 ms, XYZ metres and angles in degrees."""
    need(isinstance(data, list) and len(data) >= 100, "scene_coverage")
    check(len(data) == 100, "extra_scene_samples")
    fields = {"i", "observed_ns", "camera", "angles", "fov", "traffic", "weather", "minute", "mission"}
    windows, times, _ = display
    j = 0
    for window, row in zip(windows, data, strict=True):
        check(isinstance(row, dict), "scene_row")
        need(all(row.get(k) is not None for k in fields), "scene_fields")
        check(row.keys() == fields, "unknown_scene_fields")
        start = times[j][0]
        j += window["intervals"]
        end = times[j][0]
        stamp = row["observed_ns"]
        check(type(stamp) is int and start < stamp <= end and abs(2*stamp-start-end) <= 100_000_000,
              "scene_time")
        xyz, angles = row["camera"], row["angles"]
        check(type(row["i"]) is int and row["i"] == window["i"] and len(xyz) == len(angles) == 3 and
              all(type(v) in (float, int) and math.isfinite(v) for v in [*xyz, *angles, row["fov"]])
              and 0 < row["fov"] < 180 and type(row["traffic"]) is int and row["traffic"] >= 0
              and type(row["minute"]) is int and 0 <= row["minute"] < 1440, "scene_values")
        need(all(isinstance(row[k], str) and row[k].strip().lower() not in ("", "unknown")
                 for k in ("mission", "weather")), "scene_context")
    return data


def scene_mismatch(a, b):
    if (math.dist(a["camera"], b["camera"]) > 1 or abs(a["fov"]-b["fov"]) > 1
            or any(abs(math.remainder(x-y, 360)) > 2 for x, y in zip(a["angles"], b["angles"]))):
        return "camera"
    if any(a[k] != b[k] for k in ("traffic", "weather", "minute", "mission")):
        return "scene"


def observe(root, arm, plan, data, offsets, zone):
    need((root/"observations.json").is_file(), "missing_observations")
    obs = record.read(root/"observations.json")
    check((root/"observations.json").read_bytes() == record.encode(obs), "observation_format")
    check(obs["session"] == root.name and obs["arm"] == arm, "attempt_identity")
    if obs["outcome"] in ("failed", "stopped", "skipped"):
        raise Rejected(obs["outcome"])
    need(obs["outcome"] == "complete", "unknown_outcome")
    check(obs.keys() <= {"session", "arm", "outcome", "plan_sha256", "capture_sha256",
                         "profile_sha256", "panel", "charging", "brightness", "scene"}, "unknown_fields")
    check(obs["plan_sha256"] == record.identity(plan), "plan_changed")
    check(obs["capture_sha256"] == capture_id(root), "capture_changed")
    need(record.is_digest(obs["profile_sha256"]) and obs["panel"] in ("inner", "outer")
         and type(obs["charging"]) is bool and type(obs["brightness"]) is int, "conditions")
    check(0 <= obs["brightness"] <= 100, "brightness")
    conditions = tuple(obs[k] for k in ("profile_sha256", "panel", "charging", "brightness"))
    samples = len((root/"sf.jsonl").read_text().splitlines())
    need(samples >= 101, "incomplete_capture")
    check(samples == 101, "unexpected_capture_length")
    run = series.load(root, offsets, zone, plan["distance_m"], 100)
    check(not run.win and run.build == data["apk_sha256"], "controller_target")
    check(run.package == data["package"], "layer_package")
    rows, times, _ = run.display
    need(len(rows) == 100 and len(run.meters) == 101 and run.heat["window_first_c"] is not None,
         "incomplete_capture")
    rb, bm = offsets
    start, _, _ = series.motion.arm_start(root, run.meters[0][0]+rb/1e9, zone, rb+bm)
    bounds = [((times[i][0]+rb+bm)/1e9-start)*1000 for i in (0, -1)]
    check(all(abs(x-y) <= 250 for x, y in zip(bounds, plan["capture_ms"])), "capture_span")
    first, last, meta, initial = runtime(root, data, plan["arms"][arm]["stream_wait"], times, start, rb+bm, zone)
    run.initial_refresh_millihz = initial
    run.present_path = meta["path"]
    size = re.search(r"Buffer size:\s+(\S+)", (root/"run.log").read_text(errors="replace"))[1]
    run.conditions = (conditions, meta, size)
    run.scene = scene(obs["scene"], run.display)
    run.span = (first, last, start)
    return run


def pacing(run, selected=None):
    """Pool raw intervals. A stall outside the matched sample stays in the full capture."""
    rows, times, replacements = run.display
    ids = {w["i"] for w in (rows if selected is None else selected)}
    need(ids, "no_moving_windows")
    gaps = []
    start = replaced = longest = streak = 0
    for row in rows:
        stop = start + row["intervals"]
        if row["i"] in ids:
            for i in range(start+1, stop+1):
                gap = times[i][0]-times[i-1][0]
                gaps.append(gap)
                replaced += replacements.get(times[i][0], 0)
                streak = streak+1 if gap > 49_900_000 else 0
                longest = max(longest, streak)
        else:
            streak = 0
        start = stop
    gaps.sort()
    n = len(gaps)
    count = sum(x > 49_900_000 for x in gaps)
    return dict(windows=len(ids), n=n, duration_ns=sum(gaps), over_49_9_ms=count,
                replaced=replaced, longest_over_49_9_ms_streak=longest,
                over_66_5_ms=sum(x > 66_500_000 for x in gaps), long_per_1000=1000*count/n,
                gaps_ge_500_ms=sum(x >= 500_000_000 for x in gaps), max_ns=gaps[-1],
                **{f"p{p}_ns": gaps[(n*p-1)//100] for p in (50, 95, 99)})


def compare(runs, plan, full):
    series.validate(runs, diagnostic=True)  # Existing chronology and settings checks only.
    for a, b in zip(runs, runs[1:]):
        check(a.span[1] < b.span[0] and a.span[2]+190 <= b.span[2], "overlapping_sessions")
    check(len({r.heat["skin_source"] for r in runs}) == 1, "temperature_source")
    for key in ("launch_skin_c", "window_first_c"):
        samples = [run.heat[key] for run in runs]
        check(max(samples)-min(samples) <= 1, "initial_temperature")
    for run in runs[1:]:
        check(run.conditions == runs[0].conditions, "conditions")
        try:
            series.dp.check_route(runs[0].path, run.path, plan["distance_m"])
        except ValueError as exc:
            raise Rejected("route") from exc
    for a, b in combinations(runs, 2):
        for left, right in zip(a.scene, b.scene, strict=True):
            if reason := scene_mismatch(left, right):
                raise Rejected(reason)

    pairs, controls, moving = [], [], []
    for i in range(0, len(runs), 2):
        order = plan["order"][i:i+2]
        x, y = (i+1, i) if order == "BA" else (i, i+1)
        a, b = runs[x], runs[y]
        def compatible(left, right):
            return not scene_mismatch(a.scene[left["i"]-1], b.scene[right["i"]-1])

        matched = series.dp.match(a.windows, b.windows, speed_delta=3, compatible=compatible)
        need(matched, "no_moving_matches")
        check(5*len(matched) >= 4*max(len(a.windows), len(b.windows)), "motion_mismatch")
        left, right = [pacing(run, subset) for run, subset in zip((a, b), zip(*matched))]
        # Positive deltas mean more long gaps on B, regardless of collection order.
        delta = full[y]["long_per_1000"]-full[x]["long_per_1000"]
        moving_delta = right["long_per_1000"]-left["long_per_1000"]
        if order == "AA":
            controls.extend([full[x]["long_per_1000"], full[y]["long_per_1000"]])
            moving.extend([left["long_per_1000"], right["long_per_1000"]])
            check(all(max(v)-min(v) <= 5 for v in (controls, moving)), "unstable_control")
        pairs.append(dict(order=order, sequence=[x+1, y+1], matched=[left, right],
                          full_delta_per_1000=delta, matched_delta_per_1000=moving_delta))
    return pairs


def audit(path, offsets, zone):
    attempts = []
    try:
        need(path.is_file(), "missing_plan")
        plan = record.read(path)
        contract(plan)
        info = builds(path.parent/"records", plan["arms"], plan["change"])
        runs = []
        for i, (name, arm) in enumerate(zip(plan["sessions"], plan["order"]), 1):
            attempt = dict(sequence=i, arm=arm)
            attempts.append(attempt)
            try:
                run = observe(path.parent/name, arm, plan, info[arm], offsets, zone)
                attempt.update(status="complete", drive_ms=run.path[-1].ms, capture=pacing(run), heat=run.heat,
                               initial_refresh_millihz=run.initial_refresh_millihz, present_path=run.present_path)
                runs.append(run)
            except (Missing, Rejected) as exc:
                attempt.update(status="insufficient" if isinstance(exc, Missing) else "rejected", reason=str(exc))
            except (OSError, KeyError, IndexError):
                attempt.update(status="insufficient", reason="missing_artifact")
            except series.InvalidSeries as exc:
                status = "insufficient" if str(exc) == "incomplete thermal history" else "rejected"
                attempt.update(status=status, reason=str(exc))
            except (ValueError, TypeError, OverflowError, AttributeError, csv.Error):
                attempt.update(status="rejected", reason="invalid_capture")
        check(not any(r["status"] == "rejected" for r in attempts), "attempt_failed")
        need(len(runs) == len(attempts), "attempt_incomplete")
        pairs = compare(runs, plan, [r["capture"] for r in attempts])
        ranges = {}
        for key in ("full_delta_per_1000", "matched_delta_per_1000"):
            deltas = [pair[key] for pair in pairs if pair["order"] != "AA"]
            if deltas:
                ranges[key] = [min(deltas), max(deltas)]
        return dict(status="eligible", scope="display_capture", change=plan["change"], order=plan["order"],
                    attempts=attempts, pairs=pairs, comparison_ranges=ranges)
    except (Missing, OSError, KeyError, IndexError) as exc:
        reason = str(exc) if isinstance(exc, Missing) else "missing_evidence"
        return dict(status="insufficient", reason=reason, attempts=attempts)
    except (ValueError, TypeError, OverflowError, AttributeError, csv.Error) as exc:
        reason = str(exc) if isinstance(exc, (Rejected, series.InvalidSeries)) else "invalid_series"
        return dict(status="rejected", reason=reason, attempts=attempts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--log-zone", required=True)
    args = parser.parse_args()
    try:
        offsets = series.motion.clocks(args.tool, args.trace)
        report = audit(args.plan, offsets, ZoneInfo(args.log_zone))
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError):
        report = dict(status="insufficient", reason="clock_evidence")
    print(json.dumps(report, indent=2, allow_nan=False))
    return {"eligible": 0, "rejected": 1, "insufficient": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
