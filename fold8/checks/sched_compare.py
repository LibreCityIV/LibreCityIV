"""Join per-CPU scheduled intervals to frequency counters on the measured Fold8 displays.

No PIDs, file paths, absolute times or non-game process names in the output.
"""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import subprocess

import cadence

CLOCK = """
SELECT cast(median(ts-clock_value) as int) AS off, max(ts-clock_value)-min(ts-clock_value) AS drift,
       count(*) AS ticks, (SELECT coalesce(sum(abs(value)),0) FROM stats WHERE severity='data_loss') AS lost
FROM clock_snapshot WHERE clock_name='MONOTONIC';
"""
USAGE = """CREATE PERFETTO TABLE dvfs AS
WITH samples AS ( SELECT c.ts,m.cpu,cast(c.value AS INT) khz, row_number() over (partition by m.cpu,c.ts order by c.id desc) as rn
FROM counter c JOIN cpu_counter_track m ON c.track_id=m.id WHERE m.name='cpufreq' )
SELECT ts,lead(ts,1,trace_end()) over (partition by cpu order by ts)-ts dur,cpu,khz FROM samples WHERE rn=1;
CREATE PERFETTO VIEW sc AS SELECT ts,dur,utid,cpu FROM sched WHERE dur>0;
CREATE VIRTUAL TABLE sfreq USING SPAN_JOIN(sc PARTITIONED cpu, dvfs PARTITIONED cpu);
CREATE PERFETTO TABLE periods AS
  WITH bounds(seq, start, span) AS (VALUES $bounds)
  SELECT start AS ts, span AS dur, seq FROM bounds ORDER BY start;
CREATE VIRTUAL TABLE clipped USING SPAN_JOIN(sfreq PARTITIONED cpu, periods);
SELECT f.cpu, f.khz, CASE WHEN f.utid=0 THEN 'idle' WHEN p.uid=$uid THEN 'app'
 WHEN p.name='/system/bin/surfaceflinger' THEN 'sf' WHEN p.name IN ('traced','traced_probes','perfetto','/system/bin/traced','/system/bin/traced_probes','/system/bin/perfetto') THEN 'trace' ELSE 'other' END AS role,
 CASE WHEN p.uid=$uid AND p.pid=$pid THEN 1 ELSE 0 END AS game,
 CASE WHEN p.uid=$uid THEN f.utid ELSE 0 END AS th,
 CASE WHEN p.uid=$uid THEN t.name ELSE '' END AS thread_name, f.seq, SUM(f.dur) AS ns
FROM clipped f JOIN thread t ON t.utid=f.utid LEFT JOIN process p USING(upid)
GROUP BY 1,2,3,4,5,6,7 ORDER BY role,cpu,khz,th;"""


def query(root, tool, sql):
    result = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                             root/"trace.pftrace", sql], check=True, text=True, capture_output=True)
    return list(csv.DictReader(io.StringIO(result.stdout)))


def clocks(root, tool):
    row, = query(root, tool, CLOCK)
    if int(row["lost"]) or int(row["ticks"]) < 2 or int(row["drift"]) > 1_000_000:
        raise ValueError("loss or unreliable clock conversion")
    return int(row["off"])


def limits(root, n):
    samples = [list(map(int, (root/f"policy{i:02}.txt").read_text().split())) for i in range(n+1)]
    if not all(len(s) == 4 and min(s) > 0 for s in samples):
        raise ValueError("expected max and current frequencies on two policies")
    return [dict(cores=k, max_khz_at_boundaries=dict(sorted(Counter(freqs).items())))
            for k, freqs in zip(("0-5", "6-7"), zip(*samples))]


def totals(rows, seconds, displays):
    time_ns = sum(int(r["ns"]) for r in rows)
    # kHz * ns / 1e12 is millions of clock cycles. Not instructions or energy.
    cycles = sum(int(r["ns"])*int(r["khz"]) for r in rows)/1e12
    return dict(cpu_s=round(time_ns/1e9, 5), core_equivalents=round(time_ns/1e9/seconds, 5),
                ms_per_display=round(time_ns/1e6/displays, 5),
                estimated_mcycles_per_display=round(cycles/displays, 5),
                mean_mhz=round(1e9*cycles/time_ns, 3) if time_ns else None)


def summarize(rows, duration, displays):
    if duration <= 0 or displays < 1:
        raise ValueError("empty display interval")
    spans = Counter()
    roles = ("app", "sf", "trace", "other", "idle")
    for r in rows:
        if r["role"] not in roles:
            raise ValueError("unaccounted CPU time")
        if not (0 <= int(r["cpu"]) < 8 and 0 < int(r["khz"]) < 6_000_000 and int(r["ns"]) > 0):
            raise ValueError("bad scheduling sample")
        spans[int(r["cpu"])] += int(r["ns"])
    if len(spans) != 8 or any(abs(s-duration) > .005*duration for s in spans.values()):
        raise ValueError("incomplete or overlapping scheduling history")

    def pool(selection):
        return totals(list(selection), duration/1e9, displays)

    app = [r for r in rows if r["role"] == "app"]
    if not app:
        raise ValueError("missing app activity")
    groups = {g: pool(r for r in rows if r["role"] == g) for g in roles}
    groups["device_busy"] = pool(r for r in rows if r["role"] != "idle")
    groups["app_cpu_0_5"] = pool(r for r in app if int(r["cpu"]) < 6)
    groups["app_cpu_6_7"] = pool(r for r in app if int(r["cpu"]) >= 6)
    # Keep only fixed labels, including the game under Wine and the APK.
    # The busiest single thread is comparable in concentration, not necessarily role.
    game = [r for r in app if r["game"] == "1"]
    if not game:
        raise ValueError("missing game process")
    busy = Counter()
    for r in game:
        busy[r["th"]] += int(r["ns"])
    hottest = busy.most_common(1)[0][0]
    groups["game"] = pool(game)
    groups["app_other_processes"] = pool(r for r in app if r["game"] != "1")
    groups["game_busiest_thread"] = pool(r for r in game if r["th"] == hottest)
    dxvk = [r for r in game if r["thread_name"].startswith("dxvk-")]
    groups["game_dxvk_named"] = pool(dxvk)
    groups["game_rest"] = pool(r for r in game if not r["thread_name"].startswith("dxvk-"))
    for name in ("GTA4_Main", "GTA4_Render", "dxvk-frame", "dxvk-cs", "dxvk-submit"):
        matching = [r for r in game if r["thread_name"] == name]
        if matching:
            groups[name] = pool(matching)
    return dict(displays=displays, seconds=duration/1e9, min_core_coverage=min(spans.values())/duration,
                max_core_coverage=max(spans.values())/duration, groups=groups)


ANDROID_PACKAGE = re.compile(r"[A-Za-z]\w*(?:\.[A-Za-z]\w*)+", re.ASCII)


def check_reference_package(package):
    if (not package or not ANDROID_PACKAGE.fullmatch(package) or package.lower().endswith(".exe")
            or package in (cadence.PACKAGE, cadence.LAB_PACKAGE)):
        raise ValueError("expected a non-native Android package for the reference recording")


def ids(policy, reference, native=cadence.PACKAGE, *, reference_package=None):
    if not reference:
        match, = set(re.findall(r"^[ \t]*(\d+) +(\d+) +"+re.escape(native)+r"$", policy, re.M))
        return match
    check_reference_package(reference_package)
    processes = re.findall(r"^[ \t]*([0-9]+)[ \t]+([0-9]+)[ \t]+(.+)$", policy, re.M)
    owners = {uid for uid, _, name in processes if name == reference_package}
    if len(owners) != 1:
        raise ValueError("expected exactly one UID for the reference package")
    uid = owners.pop()
    # App totals cover the whole UID. Sharing it with a second host would mix runs.
    names = {name for u, _, name in processes if u == uid and ANDROID_PACKAGE.fullmatch(name)
             and not name.lower().endswith(".exe")}
    if names != {reference_package}:
        raise ValueError("ambiguous reference package ownership")
    games = {pid for u, pid, name in processes if u == uid
             and re.fullmatch(r"(?:.*[\\/])?GTAIV\.exe", name, re.I)}
    if len(games) != 1:
        raise ValueError("expected exactly one game PID for the reference package")
    return uid, games.pop()


def analyze(root, tool, reference, *, reference_package=None):
    native = None if reference else cadence.native_package((root/"layer").read_text().strip())
    uid, pid = ids((root/"policy").read_text(), reference, native, reference_package=reference_package)
    windows = cadence.analyze(root, reference=reference, periods=True)
    if len(windows) != 42 or [r["i"] for r in windows if r["phase"] == "active"] != [15,29]:
        raise ValueError("expected 42 windows and two W inputs")
    times = cadence.triplets(root, windows, replacements={})
    shift = clocks(root, tool)
    gaps = [b[0]-a[0] for a, b in zip(times, times[1:])]
    blocks, spans = {}, []
    pos = 0
    for w in windows:
        i, n = w["i"], w["intervals"]
        blocks[i] = gaps[pos:pos+n]
        spans.append(f"({i},{times[pos][0]+shift},{sum(blocks[i])})")
        pos += n
    if pos != len(gaps):
        raise ValueError("unaccounted intervals")
    sql = USAGE.replace("$bounds", ",".join(spans)).replace("$uid", uid).replace("$pid", pid)
    rows = query(root, tool, sql)
    report = summarize(rows, sum(gaps), len(gaps))
    report["limits"] = limits(root, len(windows))
    return report, rows, blocks


def common_clock(rows, blocks, pct=100):
    # Check each of the six CPUs independently, including idle time.
    covered = Counter()
    for r in rows:
        if int(r["khz"]) == 998400:
            covered[int(r["seq"]), int(r["cpu"])] += int(r["ns"])
    return {i for i, gaps in blocks.items()
            if all(100*covered[i, c] >= pct*sum(gaps) for c in range(6))}


def subset(rows, blocks, indices):
    gaps = [g for i in indices for g in blocks[i]]
    report = summarize([r for r in rows if int(r["seq"]) in indices], sum(gaps), len(gaps))
    report.update(window_numbers=sorted(indices), over_49_9_ms=sum(g > 49_900_000 for g in gaps),
                  target_pct=round(100*sum(abs(30*g-10**9) < 30_000_000 for g in gaps)/len(gaps), 5))
    return report


def compare(arm, reference, tool, *, reference_package):
    check_reference_package(reference_package)
    a, ar, ab = analyze(arm, tool, False)
    w, wr, wb = analyze(reference, tool, True, reference_package=reference_package)
    for pct in (90, 95, 99, 100):
        shared = common_clock(ar, ab, pct) & common_clock(wr, wb, pct)
        if shared:
            for report, rows, blocks in ((a, ar, ab), (w, wr, wb)):
                section = subset(rows, blocks, shared)
                if pct != 100:
                    section["groups"] = {k: v for k, v in section["groups"].items()
                                         if k in ("app", "game_dxvk_named", "game_rest")}
                report[f"common_998400_khz_{pct}pct"] = section
    return {"ARM64": a, "Reference 150": w}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--arm", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--reference-package", metavar="PACKAGE", required=True,
                        help="exact Android host package from the Reference 150 recording")
    args = parser.parse_args()
    try:
        report = compare(args.arm, args.reference, args.tool, reference_package=args.reference_package)
    except (OSError, ValueError, subprocess.CalledProcessError):
        parser.error("check both recordings, the exact reference package and trace processor")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
