"""Read the numeric wave1 file from a single Lab3 road. No audio or guest addresses.

Each row contains first call index (one-based), ms from begin, clock cost in
ns, mode and virtual starting label, then five (count, rows) pairs, four wall
times in ns, and ONLY for call five FPCR, eligible rows, first two eligibility
bits, eligible zeros, opposite zeros, subnormal starts and steps, error bits.
"""
import csv
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys


def schedule(seed):
    # Four timed calls and a separate untimed proof take five consecutive
    # positions but only the first of them consumes a random number.
    ordinal = 0
    while True:
        ordinal += 1
        seed ^= (seed << 13) & 0xffffffff
        seed ^= seed >> 17
        seed ^= (seed << 5) & 0xffffffff
        if not seed & 255:
            kind = (seed >> 9) & 7
            yield ordinal, kind + 1 if kind < 2 else 0, (seed >> 8) & 1
            ordinal += 4


def read(path):
    with Path(path).open(encoding="ascii", newline="") as src:
        reader = csv.reader(src, strict=True)
        header = next(reader, [])
        if len(header) != 4 or header[0] != "wave1":
            raise ValueError("format")
        seed, total, valid = map(int, header[1:])
        if not (0 < seed < 2**32 and 0 < total <= 32768 and valid == 1):
            raise ValueError("inactive, multiple workers, overflow or failed proof")
        plan = schedule(seed)
        rows = []
        for line in reader:
            r = tuple(map(int, line))
            if len(rows) == total or len(r) != 27 or min(r) < 0 or max(r) >= 0xffffffff:
                raise ValueError("malformed group or clock failure")
            if (r[0], r[3], r[4]) != next(plan) or (rows and r[1] < rows[-1][1]):
                raise ValueError("seed, call order or clock order")
            if 0 in r[5:15]:
                raise ValueError("empty call")
            n = r[14]
            fixed, mask, zero, opposite, tiny, step, bad = r[20:]
            if (bad or mask >= (1 << min(n, 2)) or zero > fixed or
                    not mask.bit_count() <= fixed <= mask.bit_count() + max(n-2, 0) or
                    fixed + opposite + tiny > n or fixed + opposite + step > n):
                raise ValueError("gain proof")
            rows.append(r)
        if len(rows) != total:
            raise ValueError("truncated")
        return seed, rows


def work(count, rows):
    return ((count + 7) // 8) * rows


def imbalance(rows):
    # 512x2 and 8x128 have identical padded work but different row overhead.
    # Compare exact shapes by number of calls, row setups and blocks of eight.
    diff = Counter()
    totals = [0, 0, 0]
    for r in rows:
        for i in range(4):
            shape = r[5+2*i:7+2*i]
            diff[shape] += 1 if r[4] ^ (i in (1, 2)) else -1
            totals[0] += 1
            totals[1] += shape[1]
            totals[2] += work(*shape)
    return max(sum(abs(d) * (1, s[1], work(*s))[i] for s, d in diff.items()) / total
               for i, total in enumerate(totals))


def cost(rows):
    # Virtual ABBA or BAAB labels also split sham AAAA and BBBB groups.
    units = [0, 0]
    ns = [0, 0]
    for r in rows:
        for i in range(4):
            k = r[4] ^ (i in (1, 2))
            units[k] += work(r[5+2*i], r[6+2*i])
            ns[k] += r[15+i]
    if min(*units, *ns) <= 0:
        raise ValueError("unresolved clock")
    ratio = ns[1] * units[0] / (ns[0] * units[1])
    return ratio, units[1] / units[0], ns[0] / (2*len(rows)), ns[1] / (2*len(rows))


def parts(rows):
    return [rows[i*len(rows)//24:(i+1)*len(rows)//24] for i in range(24)]


def coverage(rows):
    eligible = sum(work(r[13], r[20]) for r in rows)
    return eligible / sum(work(r[13], r[14]) for r in rows)


def pure_ratio(rows):
    # A separate directional check with no A/B switch inside a quartet.
    # Compare real BBBB against real AAAA within each chronological block.
    ns = [0, 0]
    units = [0, 0]
    for r in rows:
        if r[3]:
            k = r[3] - 1
            ns[k] += sum(r[15:19])
            units[k] += sum(work(r[i], r[i+1]) for i in (5, 7, 9, 11))
    if min(*units, *ns) <= 0:
        return None
    return ns[1] * units[0] / (ns[0] * units[1])


def analyse(path):
    seed, rows = read(path)
    mixed, aa, bb = ([r for r in rows if r[3] == m] for m in range(3))
    orders = [[r for r in mixed if r[4] == rev] for rev in (0, 1)]
    if min(len(aa), len(bb)) < 240 or min(map(len, orders)) < 720:
        raise ValueError("insufficient groups")
    ratio, balance, a, b = cost(mixed)
    ratios = sorted(cost(block)[0] for block in parts(mixed))
    med, low, high = median(ratios), ratios[6], ratios[17]
    ab, ba, p, q = (median(cost(block)[0] for block in parts(group))
                    for group in (*orders, aa, bb))
    timer = sum(r[2] for r in rows) / len(rows)
    zeros = sum(t == 0 for r in rows for t in r[15:19]) / (4*len(rows))
    fp = Counter(r[19] for r in rows)
    gap = imbalance(mixed)
    order_gap = max(imbalance(group) for group in (*orders, aa, bb))
    pure_blocks = [pure_ratio(block) for block in parts(rows)]
    pure = None if None in pure_blocks else median(pure_blocks)
    if (pure is None or len(fp) > 1 or zeros > .5 or 2*timer/(a+b) > 1/3 or abs(balance-1) > .05
            or gap > .05 or order_gap > .10
            or max(abs(cost(group)[1]-1) for group in orders) > .10
            or max(abs(p-1), abs(q-1)) > .06 or abs(ab-ba) > .10):
        screen = "unclear"
    elif max(ab, ba, high) < .90 and ratio < 1 and pure < .95:
        screen = "faster"
    elif min(ab, ba, low) > 1.10 and ratio > 1 and pure > 1.05:
        screen = "slower"
    elif min(ab, ba, low) > .95 and ratio > .95 and pure > .90:
        screen = "no-large-gain"
    else:
        screen = "unclear"
    spans = [coverage(block) for block in parts(rows)]
    return dict(seed=seed, groups=len(rows), through_call=rows[-1][0]+4,
                last_group_ms=rows[-1][1], mixed=len(mixed), AAAA_count=len(aa), BBBB_count=len(bb),
                ns_A=a, ns_B=b, median=med, ordered7=low, ordered18=high, raw=ratio,
                ABBA=ab, BAAB=ba, AAAA=p, BBBB=q, pure_B_over_A=pure, work_ratio=balance,
                shape_gap=gap, order_gap=order_gap, timer_ns=timer, timer_fraction=2*timer/(a+b), zeros=zeros,
                timed_512x2=sum(r[i:i+2] == (512, 2) for r in rows for i in (5, 7, 9, 11)),
                screen=screen, audit=dict(
                    fpcr={hex(k): v for k, v in fp.items()},
                    masks_512x2=Counter(r[21] for r in rows if r[13:15] == (512, 2)),
                    rows=sum(r[14] for r in rows), fixed=sum(r[20] for r in rows),
                    units=sum(work(r[13], r[14]) for r in rows),
                    fixed_units=sum(work(r[13], r[20]) for r in rows),
                    zero_units=sum(work(r[13], r[22]) for r in rows),
                    fixed_fraction=coverage(rows), block_range=[min(spans), max(spans)],
                    opposite=sum(r[23] for r in rows), tiny_start=sum(r[24] for r in rows),
                    tiny_step=sum(r[25] for r in rows)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected one wave1 CSV")
    try:
        print(json.dumps(analyse(sys.argv[1]), indent=2))
    except (ValueError, csv.Error) as exc:
        raise SystemExit(f"Rejected wave trial ({exc})") from None
