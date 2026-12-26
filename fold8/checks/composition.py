"""Check game-layer composition in one Perfetto trace. Null means no evidence.

RUN needs trace.pftrace and layer. If sf.jsonl and layerNN.txt are available,
match the measured displays as well. Never count capture or sampling as output.
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
import io
from itertools import accumulate, chain
import json
from pathlib import Path
import re
import subprocess

import cadence


SQL = """
SELECT (SELECT coalesce(sum(abs(value)),0) FROM stats WHERE severity='data_loss') lost,
       count(*) ticks, cast(median(clock_value-ts) as integer) off,
       max(clock_value-ts)-min(clock_value-ts) drift
FROM clock_snapshot WHERE clock_name='MONOTONIC';
SELECT d.display_frame_token token, d.ts+d.dur shown, d.gpu_composition gpu,
       d.jank_type jank, d.layer_name IS NULL AS display
FROM actual_frame_timeline_slice d
WHERE d.dur>0 AND d.display_frame_token>0 AND d.present_type NOT LIKE '%Dropped%'
  AND (d.layer_name IS NULL OR
       (d.layer_name IN ('{layer}', 'TX - {layer}') AND extract_arg(d.arg_set_id,'Is Buffer?')='Yes'))
ORDER BY d.ts;
SELECT s.name, s.ts, s.dur, parent.name parent
FROM slice s JOIN thread_track b ON b.id=s.track_id
JOIN thread t USING(utid) JOIN process p USING(upid)
LEFT JOIN slice parent ON s.parent_id=parent.id
WHERE p.name='/system/bin/surfaceflinger' AND s.dur>=0
  AND (s.name GLOB 'commit [0-9]*' OR s.name GLOB 'composite [0-9]*'
       OR s.name='DrawLayer: {layer}'
       OR s.name LIKE 'latchBuffer {layer} - %')
ORDER BY s.ts;
SELECT c.ts,t.name,c.value FROM counter_track t JOIN counter c ON t.id=c.track_id
WHERE t.name GLOB 'hasClientComposition*' ORDER BY c.ts;
"""


def query(trace, layer, tool):
    if not (cadence.LAYER.fullmatch(layer) or cadence.XLAYER.fullmatch(layer)):
        raise ValueError("need one exact Fold8 SurfaceView or X++ layer with number")
    text = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                           trace, SQL.format(layer=layer)], capture_output=True, text=True, check=True).stdout
    tables = [list(csv.DictReader(io.StringIO(s))) for s in text.strip().split("\n\n")]
    if len(tables) != 4 or len(tables[0]) != 1:
        raise ValueError("unexpected trace_processor output")
    return tables


def history(root, layer):
    if not (root / "sf.jsonl").exists():
        return None
    windows = []
    cadence.analyze(root, reference=bool(cadence.XLAYER.fullmatch(layer)), intervals=windows)
    start = cadence.history(root / "layer00.txt")[0][-1]
    return list(accumulate(chain.from_iterable(windows), initial=start))


def hwc_snapshot(path, layer):
    """A single HWC observation, never extrapolated to all trace frames."""
    if not path.is_file():
        return None
    lines = path.read_text().splitlines()
    matches = []
    for i, line in enumerate(lines):
        if not re.fullmatch(r"\s*- Output Layer 0x[\da-fA-F]+\(" + re.escape(layer) + r"\)\s*", line):
            continue
        if i+2 >= len(lines):
            raise ValueError("truncated output layer")
        status = re.match(r"\s*hwc: layer=\S+ composition=([A-Z_]+)\b", lines[i+2])
        force = re.match(r"\s*forceClientComposition=(true|false)\b", lines[i+1])
        if status and force:
            matches.append(dict(composition=status[1], force_client=force[1] == "true"))
    if len(matches) > 1:
        raise ValueError("ambiguous HWC snapshot")
    return matches[0] if matches else None


def bind(slices, prefix, markers):
    """Relate a latch to commit N, or a display draw/counter to composite N."""
    spans = []
    for row in slices:
        match = re.fullmatch(prefix + r" (\d+)", row["name"])
        if match and int(row["dur"]) > 0:
            start = int(row["ts"])
            spans.append((start, start+int(row["dur"]), int(match[1])))
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError(f"ambiguous {prefix} intervals")
    starts = [s for s, _, _ in spans]
    result = {}
    for marker in markers:
        t = int(marker["ts"])
        i = bisect_right(starts, t)-1
        if i < 0 or t >= spans[i][1]:
            continue  # possible partial slice at a trace boundary
        token = spans[i][2]
        if token in result:
            raise ValueError(f"multiple markers for one {prefix}")
        result[token] = marker
    return result


def summarize(layer, times, clocks, timeline, slices, counters):
    clock, = clocks
    if int(clock["lost"]):
        raise ValueError("trace data loss")
    display = {}
    surfaces = set()
    for row in timeline:
        token = int(row["token"])
        if int(row["display"]):
            if token in display:
                raise ValueError("ambiguous DisplayFrame token")
            display[token] = row
        else:
            surfaces.add(token)
    latch = [r for r in slices if re.fullmatch(r"latchBuffer " + re.escape(layer) + r" - \d+", r["name"])]
    commits = bind(slices, "commit", latch)
    # Only the unnamed physical output carries this form on the Fold.
    # ScreenCapture and RegionSampling also draw the game, sometimes during a display frame.
    physical = set()
    draws, flags = [], []
    excluded = Counter()
    for row in slices:
        if row["name"] != "DrawLayer: " + layer:
            continue
        match = re.fullmatch(r"drawLayersInternal for\s+\((\d+)\)", row["parent"])
        if match:
            physical.add(match[1])
            draws.append(row)
        else:
            kind = next((k for k in ("ScreenCapture", "RegionSampling") if k in row["parent"]), "other")
            excluded[kind] += 1
    for row in counters:
        match = re.fullmatch(r"hasClientComposition\s+\((\d+)\)", row["name"])
        if match:
            physical.add(match[1])
            if float(row["value"]) not in (0, 1):
                raise ValueError("invalid client composition flag")
            flags.append(row)
    if len(physical) > 1:
        raise ValueError("multiple physical displays")
    drawn = bind(slices, "composite", draws)
    client = bind(slices, "composite", flags)
    candidates = (surfaces | commits.keys()) & display.keys()
    missing = []
    for key, source in [("DisplayFrame", display), ("SurfaceFrame", surfaces),
                        ("latchBuffer", latch), ("game_display_DrawLayer", draws),
                        ("display_hasClientComposition", flags)]:
        if not source:
            missing.append(key)

    selected = candidates
    skew = []
    if times is not None and display:
        if int(clock["ticks"]) < 2 or int(clock["drift"]) > 100_000:
            raise ValueError("unable to align MONOTONIC to the trace")
        ends = sorted((int(row["shown"])+int(clock["off"]), n) for n, row in display.items())
        shown = [t for t, _ in ends]
        selected = set()
        for t in times:
            i = bisect_left(shown, t-100_000)
            if bisect_right(shown, t+100_000) > i+1:
                raise ValueError("ambiguous display time")
            if i == len(ends) or abs(shown[i]-t) > 100_000:
                continue
            token = ends[i][1]
            if token in selected:
                raise ValueError("repeated DisplayFrame")
            selected.add(token)
            skew.append(abs(shown[i]-t))
    if times is not None and len(selected) != len(times):
        missing.append("incomplete_latency_match")
    if not selected:
        missing.append("matched_game_displays")
    elif selected - candidates:
        # A timestamp from the layer history is useful even without SurfaceFrame,
        # but cannot replace a missing token when attributing a draw to the game.
        missing.append("incomplete_game_token_match")

    gpu = Counter(display[n]["gpu"] for n in selected)
    if selected and gpu["0"]+gpu["1"] != len(selected):
        missing.append("display_gpu_composition")
    active = [float(client[n]["value"]) for n in selected & client.keys()]
    confirmed = selected & drawn.keys() & client.keys()
    # A display-wide flag alone cannot tell which layers went through RenderEngine.
    return dict(layer_kind="X++" if cadence.XLAYER.fullmatch(layer) else "SurfaceView",
                missing=missing,
                trace=dict(display_frames=len(display), target_surface_frames=len(surfaces),
                           target_latches=len(latch), target_display_draws=len(draws) or None,
                           target_draws_excluded=dict(sorted(excluded.items())),
                           display_client_samples=len(flags) or None,
                           display_client_active=sum(float(r["value"]) == 1 for r in flags) if flags else None),
                scope="latency" if times is not None else "latched_or_submitted_game_frames",
                latency_samples=len(times) if times is not None else None,
                max_display_skew_ns=max(skew, default=None), matched=len(selected),
                target_token_matches=len(selected & candidates),
                target_latch_matches=len(selected & commits.keys()) if commits else None,
                target_surface_matches=len(selected & surfaces) if surfaces else None,
                display_gpu_yes=gpu["1"] if gpu["0"]+gpu["1"] else None,
                display_gpu_no=gpu["0"] if gpu["0"]+gpu["1"] else None,
                display_gpu_unknown=len(selected)-gpu["0"]-gpu["1"],
                display_client_samples=len(active) or None,
                display_client_active=active.count(1) if active else None,
                game_draws=len(selected & drawn.keys()) if drawn else None,
                game_draws_with_client_active=sum(float(client[n]["value"]) == 1 for n in confirmed)
                    if confirmed else None,
                stuffing=sum(display[n]["jank"] == "SurfaceFlinger Stuffing" for n in selected)
                    if selected else None)


def analyze(root, tool):
    layer = (root / "layer").read_text().strip()
    result = summarize(layer, history(root, layer), *query(root / "trace.pftrace", layer, tool))
    result["hwc_snapshot"] = hwc_snapshot(root / "hwc.txt", layer)
    if result["hwc_snapshot"] is None:
        result["missing"].append("hwc_snapshot")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, args.tool), indent=2))
    except (OSError, KeyError, ValueError, TypeError, csv.Error, subprocess.CalledProcessError) as error:
        parser.error(str(error))
