"""Validate and summarize a single anonymous fold-wvp road interval."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import fmean, median

SEED = 0x71D62A39
LIMIT = 2**32 - 1
ROUTES = ("no_device", "dispatch", "direct", "wrapped", "declined")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def numbers(line, n, prefix=""):
    fields = line.removeprefix(prefix).split(",")
    require(line.startswith(prefix) and len(fields) == n and
            all(v.isascii() and v.isdecimal() and len(v) <= 20 for v in fields), "bad CSV row")
    return list(map(int, fields))


def replay(seed, calls, groups, tail):
    """Reconstruct the schedule from the call count. No reroll on a rejected lane."""
    arms, probes, marks = [0, 0], 0, []
    draws = calls - 3 * groups - max(tail - 1, 0)
    require(0 <= draws <= 80000000, "invalid schedule length")
    r = seed
    for i in range(draws):
        r ^= (r << 13) & LIMIT
        r ^= r >> 17
        r ^= (r << 5) & LIMIT
        if r & 4095 == 1:
            probes += 1
        elif r & 2047 == 0:
            kind, first = (r >> 12) & 7, (r >> 11) & 1
            mode = kind + 1 if kind < 2 else 0
            lanes = [mode - 1] * 4 if mode else [first, 1-first, 1-first, first]
            if len(marks) == groups:
                require(tail and i == draws - 1, "unexpected final group")
                lanes = lanes[:tail]
            marks.append((mode, first, lanes))
            for lane in lanes:
                arms[lane] += 1
        else:
            arms[(r >> 16) & 1] += 1
    require(len(marks) == groups + bool(tail), "missing scheduled group")
    return arms, probes, marks


def stats(pairs):
    """Keep zeros and preemptions. Use chronological, equal-count batch means."""
    n = len(pairs)
    if not n:
        return {"n": 0}
    k = min(n, 24)
    batches = [pairs[i*n//k:(i+1)*n//k] for i in range(k)]
    left, right, da, db = zip(*pairs)
    delta = sorted(fmean(x-y for x, y, _, _ in batch) for batch in batches)
    return dict(n=n, a_ns=fmean(left), b_ns=fmean(right),
                b_over_a=sum(right)/sum(left) if sum(left) else None,
                changed_a=fmean(da), changed_b=fmean(db),
                delta_ns=median(delta), low_ns=delta[k//4], high_ns=delta[(3*k-1)//4])


def analyze(path):
    data = path.read_bytes()
    require(data.endswith(b"\n") and len(data) <= 8_000_000, "truncated or oversized file")
    lines = data.decode("ascii").splitlines()
    require(len(lines) >= 3, "missing header")
    (seed, elapsed, calls, warm, checks, refused, wrapped, split, repeats,
     errors, overlap, count, tail) = numbers(lines[0], 13, "wvp1,")
    require(not errors and not overlap, f"invalid trial, errors={errors} overlap={overlap}")
    require(seed == SEED and 0 < elapsed <= LIMIT*1000000, "seed or duration")
    require(count < 32768 and tail <= 3 and len(lines) == count + 3, "saturated or incomplete")
    road = checks - 256
    misses = refused - (warm - 256)
    require(256 <= warm <= 2048 and misses >= 0 and road >= max(wrapped, split + repeats),
            "proof counts or incomplete preflight")
    arms = [numbers(lines[i+1], 5, f"arm,{i},") for i in range(2)]
    require(not arms[0][4] and sum(map(sum, arms)) + checks + refused == calls, "arm totals")
    planned, probes, marks = replay(seed, calls-warm, count, tail)
    require(planned == list(map(sum, arms)) and probes == road + misses, "schedule totals")
    sampled = [[0]*5 for _ in arms]
    last, zeros = 0, 0
    timers, pairs = [], {key: [] for key in ("mixed", "ABBA", "BAAB", "AA", "BB", "direct", "wrapped")}
    excluded = Counter()
    for line, (mode, first, lanes) in zip(lines[3:], marks):
        values = numbers(line, 16)
        ms, timer, m, f = values[:4]
        require((mode, first) == (m, f) and last <= ms <= elapsed//1000000 and timer < LIMIT,
                "mode, order or clock")
        last = ms
        timers.append(timer)
        paths, changed, ns = values[4::3], values[5::3], values[6::3]
        require(max(changed) <= 32 and max(ns) < LIMIT, "register count or clock")
        for arm, p in zip(lanes, paths):
            route = p & 7
            require(p < 32 and route < 5 and (route != 4 or arm) and
                    (route not in (2, 3) or not p & 16 or p & 8), "illegal route or counter")
            sampled[arm][route] += 1
        if len(set(paths)) != 1 or paths[0] not in (2, 3):
            excluded["flag" if max(paths) >= 8 else "fallback" if min(paths) < 2 or max(paths) > 3
                     else "mixed_route"] += 1
            continue
        def means(v):
            out = ((v[0]+v[3])/2, (v[1]+v[2])/2)
            return out[::-1] if first else out
        item = (*means(ns), *means(changed))
        if mode:
            pairs["AA" if mode == 1 else "BB"].append(item)
        else:
            zeros += ns.count(0)
            for key in ("mixed", "BAAB" if first else "ABBA", ROUTES[paths[0]]):
                pairs[key].append(item)
    require(all(x <= y for sample, arm in zip(sampled, arms) for x, y in zip(sample, arm)),
            "inconsistent sampled routes")
    summary = {k: stats(v) for k, v in pairs.items()}
    reasons = []
    # A can accept a non-owner via backend submission, which is not an
    # eligible pair. Use the fraction actually accepted by B, not A's count.
    accepted = arms[1][2] + arms[1][3]
    fraction = accepted / planned[1] if planned[1] else 0
    uncovered = (arms[1][3] and not wrapped) or (arms[1][2] and wrapped == road)
    if road < 256 or 20*misses > road+misses or uncovered:
        reasons.append("proof coverage")
    if fraction < .95 or sum(excluded.values()) > .05*count:
        reasons.append("paths")
    if any(summary[k]["n"] < n for k, n in (("AA", 240), ("BB", 240), ("ABBA", 720), ("BAAB", 720))):
        reasons.append("short interval")
    scenario = None
    if all(summary[k]["n"] for k in ("AA", "BB", "ABBA", "BAAB")):
        mixed, ab, ba, aa, bb = [summary[k] for k in ("mixed", "ABBA", "BAAB", "AA", "BB")]
        signal = mixed["delta_ns"]
        if zeros > mixed["n"]*2 or min(ab["low_ns"], ba["low_ns"], signal) <= 0:
            reasons.append("weak or inconsistent advantage")
        if abs(ab["delta_ns"]-ba["delta_ns"]) > .5*abs(signal):
            reasons.append("order")
        if 4*max(abs(aa["delta_ns"]), abs(bb["delta_ns"])) >= abs(signal):
            reasons.append("placebo")
        if any(abs(s["changed_a"]-s["changed_b"]) > 1 for s in (ab, ba)):
            reasons.append("register imbalance")
        if not reasons:
            scenario = signal * sum(planned) * fraction * 1000 / elapsed
    return dict(calls=calls, duration_ns=elapsed, warm_checks=256, warm_refused=warm-256,
                road_checks=road, road_refused=misses, road_wrapped=wrapped, road_split=split,
                road_repeat=repeats, groups=count, tail=tail, excluded=dict(excluded),
                arms=[dict(zip(ROUTES, a)) for a in arms], timer_ns=median(timers) if timers else None,
                mixed_zero_ns=zeros, fraction_b_accepted=fraction, summary=summary, issues=reasons,
                scenario_ms_per_s=scenario)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    try:
        result = analyze(cli.parse_args().report)
    except ValueError as exc:
        cli.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
