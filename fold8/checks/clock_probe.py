"""Audit the requested, ready and actual display clocks of the Fold8 tests."""
import argparse
import csv
from itertools import accumulate
from collections import defaultdict
from pathlib import Path
import re
from statistics import median
import sys

import cadence
import versus


def regular(delta):
    return abs(30*delta - 1_000_000_000) < 30_000_000


def side(delta):
    return min(abs(delta-29_166_667), abs(delta-37_500_000)) <= 1_000_000


def switches(root):
    changes = []
    for line in (root/'raw'/'switches').read_text().splitlines():
        state, stamp = map(int, line.split())
        if state not in (0, 1, 2) or (changes and stamp <= changes[-1][1]):
            raise ValueError('bad Grid60 switch history')
        changes.append((state, stamp))
    return changes


def check_state(changes, expected, begin, end):
    before = [state for state, stamp in changes if stamp <= begin]
    if (not before or before[-1] != expected or
            any(begin < stamp <= end for state, stamp in changes)):
        raise ValueError("unconfirmed or unstable Grid60 mode")


def clock_samples(root):
    # The probe writes an observation every 90 frame IDs and on changes.
    pattern = (r'FoldClock id=(\d+) m=(\d+) now=(\d+) host=(\d+) local=(\d+) out=(\d+) '
               r'ref=(\d+)/(\d+) last=(\d+)/(\d+)/(\d+) domain=(\d+)')
    return [tuple(map(int, x)) for x in re.findall(pattern, (root/'run.log').read_text())]


def describe(times):
    n = len(times)-1
    if n <= 0:
        raise ValueError('empty interval')
    ready = [b[2]-a[2] for a, b in zip(times, times[1:])]
    shown = [b[0]-a[0] for a, b in zip(times, times[1:])]
    lags = [b-a for b, a, r in times[1:]]
    return dict(ready_target_pct=100*sum(map(regular, ready))/n,
                ready_side=sum(map(side, ready)), shown_side=sum(map(side, shown)),
                stale_targets=sum(t > 1_000_000_000 for t in lags),
                desired_step_33333333=sum(b[1]-a[1] == 33_333_333 for a, b in zip(times, times[1:])),
                ready_to_show_ms=median(b-r for b, a, r in times[1:])/1e6,
                request_to_show_ms=median(lags)/1e6 if max(lags) < 1_000_000_000 else None)


def analyze(root, reference, *, pool=False):
    windows = []
    rows = cadence.analyze(root, periods=True, reference=reference, intervals=windows)
    if any(w[k] != 16_666_664 for w in rows for k in ('begin_period_ns', 'end_period_ns')):
        raise ValueError('unexpected display period')
    times = cadence.triplets(root, rows)
    edges = [0, *accumulate(map(len, windows))]
    meters = [versus.meter(root/f'meters{i:02}.txt') for i in range(len(rows)+1)]
    baseline = not (root/'blocks').exists()
    if baseline:
        if len(list(versus.analyze(root, reference))) != 3:
            raise ValueError('expected comparison run')
        ranges = [(1, 42, None)]
    else:
        modes = (root/'blocks').read_text().strip()
        if (not re.fullmatch('[012]+' if reference else '[0123]+', modes)
                or len(rows) != len(modes)*8 or any(w['phase'] != 'quiet' for w in rows)):
            raise ValueError('unexpected schedule')
        # Exclude one transition window from every block, including controls.
        ranges = [(8*i+2, 8*i+8, int(mode)) for i, mode in enumerate(modes)]
        if reference:
            changes = switches(root)
        else:
            samples = clock_samples(root)
    selected = defaultdict(list)
    for first, last, mode in ranges:
        section = times[edges[first-1]:edges[last]+1]
        summary = versus.summarize(windows, meters, first, last, strict=False)
        start, end = section[0][0], section[-1][0]
        if summary['n']+1 != len(section):
            raise ValueError('history span mismatch')
        extra = describe(section)
        diagnostics = dict(samples=None, zero_ref=None, local_only_reports=None,
                           lead_ms=None, retimed=None)
        if not baseline and reference:
            check_state(changes, mode, start, end)
        if not baseline and not reference:
            subset = [s for s in samples if start <= s[2] < end]
            if not subset or any(s[1] != mode for s in subset):
                raise ValueError('unconfirmed timing probe mode')
            diagnostics.update(samples=len(subset), zero_ref=sum(bool(s[6]) and not s[7] for s in subset),
                               local_only_reports=sum(bool(s[9]) and not s[10] for s in subset),
                               lead_ms=median(s[3]-s[2] for s in subset)/1e6,
                               retimed=sum(s[4] != s[5] for s in subset))
        key = dict(run=root.name, platform='Reference 150' if reference else 'ARM64', mode=mode)
        if pool:
            selected[mode].append((section, meters[first-1], meters[last]))
        else:
            yield dict(**key, **summary, **extra, **diagnostics)
    for mode, segments in selected.items():
        yield dict(run=root.name, platform='Reference 150' if reference else 'ARM64',
                   mode=mode, **pooled(segments))


def pooled(segments):
    """Pool deltas only within selected blocks. Never bridge two distant frames."""
    dt = sum(stop[0]-start[0] for _, start, stop in segments)
    us = [sum(stop[1][i]-start[1][i] for _, start, stop in segments)
          for i in range(len(versus.MHZ))]
    gaps = [b[0]-a[0] for frames, _, _ in segments for a, b in zip(frames, frames[1:])]
    waits = [b-r for frames, _, _ in segments for b, _, r in frames[1:]]
    n = len(gaps)
    active = sum(us)
    cycles = sum(t*f for t, f in zip(us, versus.MHZ))
    shares = {f'active_{f}_pct': 100*us[versus.MHZ.index(f)]/active
              for f in (222, 282, 342)}
    return dict(blocks=len(segments), n=n, fps=n*1e9/sum(gaps),
                target_pct=100*sum(map(regular, gaps))/n,
                over_49_9_ms=sum(g > 49_900_000 for g in gaps),
                over_66_5_ms=sum(g > 66_500_000 for g in gaps),
                max_ms=max(gaps)/1e6, ready_to_show_ms=median(waits)/1e6,
                gpu_pct=active/(dt*1e4), gpu_mhz=cycles/active,
                gpu_mcycles_per_display=cycles/(n*1e6), **shares)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pool', action='store_true', help='combine repeated blocks within each run')
    parser.add_argument('--arm', type=Path, nargs='+', default=[])
    parser.add_argument('--reference', type=Path, nargs='+', default=[])
    args = parser.parse_args()
    roots = args.arm + args.reference
    if not roots or len(set(p.name for p in roots)) != len(roots):
        parser.error('specify unique run names')
    try:
        cadence.same_package(args.arm)
        results = [r for p in roots for r in analyze(p, p in args.reference, pool=args.pool)]
    except (OSError, ValueError, IndexError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=results[0].keys(), lineterminator='\n')
    writer.writeheader()
    for row in results:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == '__main__':
    main()
