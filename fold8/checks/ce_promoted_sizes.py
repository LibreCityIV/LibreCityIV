"""Audit unchanged functions and compare ARM64 function sizes for two CE lifts."""
import argparse
from pathlib import Path
import re

import archive
import ce_compare
import pgo
import port_codegen

DEFINITION = re.compile(rb"^void L_([0-9A-F]{8}(?:_orig)?)\(CPU \* __restrict c\)\n\{.*?^\}", re.M | re.S)


def definitions(unit):
    result = {}
    for match in DEFINITION.finditer(unit.read_bytes()):
        name = match[1].decode("ascii")
        if name in result:
            raise ValueError(f"{unit}: duplicate {name}")
        result[name] = match[0]
    return result


def compare_sources(base, promoted):
    """Include the original bodies behind native wrappers in the source audit."""
    for name in ("gta4_lifted_table.c", "gta4_lifted_decls.h"):
        if (base / name).read_bytes() != (promoted / name).read_bytes():
            raise ValueError(f"generated ABI changed in {name}")
    seen, changed = set(), set()
    for i in range(256):
        name = f"gta4_chunk_{i:03}.c"
        old, new = definitions(base / name), definitions(promoted / name)
        if old.keys() != new.keys() or seen.intersection(old):
            raise ValueError(f"function set or packing changed in {name}")
        seen.update(old)
        for va, body in old.items():
            promoted_body = b"/* local guest registers */" in new[va]
            if promoted_body != (body != new[va]) or b"/* local guest registers */" in body:
                raise ValueError(f"unexpected change or wrong baseline for {va}")
            if promoted_body:
                changed.add(va)
    pgo.check_dispatch(sorted(k for k in seen if not k.endswith("_orig")))
    if not changed:
        raise ValueError("no promoted functions")
    print(f"{len(changed)} promoted, {len(seen)-len(changed)} byte-identical definitions")
    return seen, changed


def sizes(lib):
    info = pgo.read(lib)
    if info["mode"] != "OFF" or info["thinlto"] or info["opt"] != "2":
        raise ValueError("expected -O2 machine code without PGO")
    data = port_codegen.symbols(archive.toolchain(), lib)
    pgo.check_dispatch(sorted(data))
    return data


def summarize(group, keys, a, b):
    before, after = sum(a[v] for v in keys), sum(b[v] for v in keys)
    return dict(group=group, count=len(keys), before=before, after=after,
                change_pct=round(100*(after-before)/before, 2),
                smaller=sum(b[v] < a[v] for v in keys),
                same=sum(b[v] == a[v] for v in keys),
                larger=sum(b[v] > a[v] for v in keys))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("baseline", "promoted", "before", "after", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--original", type=Path, help="Also compare both archives with the pre-SSE archive")
    opt = parser.parse_args()
    seen, changed = compare_sources(opt.baseline, opt.promoted)
    a, b = sizes(opt.before), sizes(opt.after)
    # The VA table addresses the wrappers, not the separate L_..._orig symbols.
    selected = changed & a.keys()
    other = a.keys() - selected
    rows = [summarize("dispatch", a.keys(), a, b), summarize("promoted", selected, a, b),
            summarize("unchanged", other, a, b)]
    if opt.original:
        original = sizes(opt.original)
        rows.extend([summarize("original_to_ordered", a.keys(), original, a),
                     summarize("original_to_precise", b.keys(), original, b)])
    print(f"{len(seen)-len(a)} _orig symbols outside the dispatch totals")
    for group in (min, max):
        va = group(sorted(selected), key=lambda k: b[k] - a[k])
        print(f"{va} {a[va]} -> {b[va]}")
    ce_compare.write_csv(opt.out, rows)


if __name__ == "__main__":
    main()
