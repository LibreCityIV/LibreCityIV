"""Validate one ps3_scene stdout stream and compare fragment invocation counts.

The ratios describe invocations only. They do not measure elapsed time.
"""
import argparse
import json
from pathlib import Path
import re
import sys


HEADER = re.compile(r"scene width=(127|2040) height=(73|1540) depth=(24|32) stats=([01]) host=([01])")
NUMBER = r"(?:0|[1-9][0-9]{0,19})"
TRIAL = re.compile(r"trial scene=([a-z]+) query=(samples|fs) mask=([01]) "
                   rf"value=({NUMBER}) diffs=({NUMBER}(?:,{NUMBER}){{5}})")


def invocations(values):
    a, b, c, d = values
    identical = a == d and b == c
    return dict(pairs=[dict(order="01", mask0=a, mask1=b, mask1_over_mask0=b/a),
                       dict(order="10", mask0=d, mask1=c, mask1_over_mask0=c/d)],
                sum_mask1_over_sum_mask0=(b+c)/(a+d), identical_repeats=identical,
                observation=("unstable" if not identical else
                             "fewer" if b < a else "more" if b > a else "equal"))


def summarize(log, *, host=False, mesh=False):
    lines = iter(log.replace("\r\n", "\n").removesuffix("\n").split("\n"))
    line = next(lines)
    if re.fullmatch(r"Turnip A8xx HAL: [^\r\n]+", line):
        line = next(lines, "")
    header = HEADER.fullmatch(line)
    if not header:
        raise ValueError("invalid scene header")
    w, h, depth, stats, on_host = map(int, header.groups())
    if (w, h) not in ((127, 73), (2040, 1540)):
        raise ValueError("unsupported extent")
    if mesh and (w, h) != (2040, 1540):
        raise ValueError("indexed mesh requires High")
    if on_host and not host:
        raise ValueError("host results require --host")
    if not on_host and not stats:
        raise ValueError("device run requires pipeline statistics")
    if not on_host:
        for mask, kill in ((0, 1), (1, 0)):
            if next(lines, "") != f"code mask={mask} nir={kill} ir3={kill} tag={kill}":
                raise ValueError("unexpected compiled discard controls")
    pixels = w*h
    samples, fs = {}, {}

    def trial(scene, query, mask):
        row = TRIAL.fullmatch(next(lines, ""))
        if not row or row.group(1, 2, 3) != (scene, query, mask):
            raise ValueError(f"expected scene={scene} query={query} mask={mask}")
        value = int(row[4])
        diffs = list(map(int, row[5].split(",")))
        negative = scene == "fade" and mask == "1"
        if any(n > pixels or bool(n) != negative for n in diffs):
            raise ValueError(f"invalid differences for {scene} {query} mask={mask}")
        if query == "samples":
            expected = 3*pixels if scene in ("visible", "tie") else pixels
            if scene == "reverse":
                expected += pixels//2
            if scene == "fade" and mask == "0":
                expected = 0
            if value != expected:
                raise ValueError(f"wrong passing samples for {scene} mask={mask}")
        elif not 0 < value < (1 << 64):
            raise ValueError(f"invalid fragment count for {scene} mask={mask}")
        return value

    scenes = (("bare", "remote", "nearby", "paired", "reverse", "fade") if mesh else
              ("visible", "tie", "blocked", "split", "fade"))
    for scene in scenes:
        samples[scene] = [trial(scene, "samples", mask) for mask in "001"]
        if stats and scene not in ("reverse", "fade"):
            fs[scene] = invocations([trial(scene, "fs", mask) for mask in "0110"])
    if next(lines, "") != "PASS" or list(lines) not in ([], ["RC=0"]):
        raise ValueError("expected PASS and at most one final RC=0")
    return dict(extent=f"{w}x{h}", depth=depth, host=bool(on_host), stats=bool(stats),
                samples=samples, fs=fs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, help="stdout file (default stdin)")
    parser.add_argument("--host", action="store_true", help="allow host results without device evidence")
    parser.add_argument("--mesh", action="store_true", help="require indexed High scene and reverse witness")
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(args.path.read_text() if args.path else sys.stdin.read(),
                                   host=args.host, mesh=args.mesh)))
    except (OSError, ValueError) as error:
        parser.error(str(error))
