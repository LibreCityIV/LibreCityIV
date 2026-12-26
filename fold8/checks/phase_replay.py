"""Replay a recorded QueuePresentKHR schedule. This does not predict actual FPS."""
import argparse
import csv
import io
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile

import cadence
from deadline_audit import histories, P, SEED
import deadline_trace


PROBE = r"""
#include <iostream>
#include "fold8_clock.h"
int main() {
  constexpr uint64_t p = 33333333;
  uint64_t now, frame = 2;
  FoldPresentClock c;
  c.id = frame;
  c.domain = 1;
  if (!(std::cin >> c.target)) return 1;
  c.phase = c.target;
  while (std::cin >> now) {
    // Input is a continuous stream. Fresh reports exercise only the
    // scheduling formula. Epoch and age checks have separate tests.
    ++frame;
    auto due = c.deadline(frame, now, p, 1, frame-1, now-p);
    std::cout << due << " " << c.phase << "\n";
  }
}
"""


def metrics(targets, stamps):
    if len(targets) != len(stamps):
        raise ValueError("incomplete replay")
    delta = [b-a for a, b in zip(targets, targets[1:])]
    lead = sorted(a-b for a, b in zip(targets[1:], stamps[1:]))
    if min(delta) <= 0 or min(lead) <= 0:
        raise ValueError("duplicate, stale or reversed target")
    return dict(exact_steps=delta.count(P), within_1ms=sum(abs(v-P) < 1_000_000 for v in delta),
                below_refresh=sum(v < P//2 for v in delta),
                over_49_9ms=sum(v > 49_900_000 for v in delta),
                above_period_lead=sum(v > P for v in lead),
                lead_median_ms=round(median(lead)/1e6, 4),
                lead_p95_ms=round(lead[(95*len(lead)-1)//100]/1e6, 4),
                lead_max_ms=round(max(lead)/1e6, 4))


def replay(raw, frames=()):
    observed, queue = map(list, zip(*raw))
    result = dict(steps=len(raw)-1, measured=metrics(observed, queue))
    # Evaluate only the recorded comparison at the preceding SF commit.
    # The following fence check and the effect on future submits are unknown.
    checks = []
    for prev, frame in zip(frames, frames[1:]):
        prior = frame["prior"]
        slot = prev["shown"]+P
        due = frame["requested"]
        if (frame["shown"]-prev["shown"] > 49_900_000 and frame["ready"] <= slot < due
                and prior and due in prior["deferred"]):
            ts, expected = prior["deferred"][due]
            checks.append((due, expected, frame["ready"] <= ts))

    def evaluate(targets, stamps):
        mapped = dict(zip(observed, targets))
        return dict(**metrics(targets, stamps), checks=len(checks),
                    before_expected=sum(mapped[d] < e for d, e, _ in checks),
                    before_expected_and_ready=sum(mapped[d] < e and ok for d, e, ok in checks))

    with tempfile.TemporaryDirectory() as work:
        exe = Path(work)/"replay"
        tools = Path(__file__).resolve().parents[2]/"tools/android"
        subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-I", tools, "-x", "c++", "-", "-o", exe], input=PROBE, text=True, check=True)
        # Bracket the unobserved short gap from clock sample to Vulkan entry.
        for offset in (0, 50_000, 100_000):
            stamps = [q-offset for q in queue]
            old = [observed[0]]
            for now in stamps[1:]:
                nxt = old[-1]+P
                old.append(nxt if now+2_000_000 < nxt <= now+P+P//4 else max(old[-1]+1, now+SEED))
            payload = " ".join(map(str, [observed[0], *stamps[1:]]))
            output = subprocess.check_output([exe], input=payload, text=True)
            targets, grid = zip(*(map(int, row.split()) for row in output.splitlines()))
            result[f"clock_lead_us_{offset//1000}"] = dict(
                previous=evaluate(old, stamps), send_grid_time=evaluate([observed[0], *(max(t, s+2_000_000) for t, s in zip(grid, stamps[1:]))], stamps),
                send_safe_time=evaluate([observed[0], *targets], stamps))
    return result


def analyze(root, tool):
    times, groups = histories(root)
    layer = (root/"layer").read_text().strip()
    if not cadence.LAYER.fullmatch(layer):
        raise ValueError("invalid game layer")
    sql = deadline_trace.SQL.replace("LAYER", layer)
    text = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                           root/"trace.pftrace", sql], check=True, capture_output=True, text=True).stdout
    tables = [list(csv.DictReader(io.StringIO(s))) for s in text.strip().split("\n\n")]
    frames, raw, _ = deadline_trace.match(times, groups, *tables)
    return replay(raw, frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, args.tool), indent=2))
    except (OSError, ValueError, IndexError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(f"failed deadline replay ({type(error).__name__})")
