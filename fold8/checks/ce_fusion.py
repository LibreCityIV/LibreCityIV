"""Replay three trusted, unstripped CE libraries in Unicorn on the same inputs.

The installed and precise controls are compared with the earlier path measurements.
FEX counts are carried over from ce-paths.csv. No APK, profiles or game code exported.
"""
import argparse
import csv
from pathlib import Path
import re

import ce_aot
import ce_cases
import ce_compare
import ce_jit
import ce_geometry
import ce_promoted
import ce_sse_reference
import pgo


# Fingerprint this experiment by the sizes of the 47,333 dispatch entries.
# Full ELF build IDs may change with the build directory.
SIZES = {"installed": 44806468, "precise": 54189516, "fusion": 52080508}


def entries(lib, version):
    stats = lib.stat()
    syms = ce_aot._read_elf(lib, stats.st_mtime_ns, stats.st_size, True)[1]
    result = {pc: int(name[2:], 16) for name, (pc, _) in syms.items()
              if re.fullmatch("L_[0-9A-F]{8}", name)}
    pgo.check_dispatch(sorted(f"{va:08X}" for va in result.values()))
    size = sum(syms[f"L_{va:08X}"][1] for va in result.values())
    if size != SIZES[version]:
        raise ValueError(f"{lib}: unexpected guest code size for {version}")
    return result


def compare(image, libs, out):
    targets = {key: entries(lib, key) for key, lib in libs.items()}
    path = Path(ce_compare.__file__).resolve().parents[1] / "evidence"
    with (path / "ce-paths.csv").open() as stream:
        measured = {row["case"]: row for row in csv.DictReader(stream)}
    with (path / "ce-precise.csv").open() as stream:
        precise = {row["case"]: row for row in csv.DictReader(stream)}
    rows, ops, parts = [], [], []
    for case in ce_cases.cases():
        name = case["name"]
        ref = ce_cases.reference(case, image)
        calls = ce_compare.x86_calls(image, ref["path"])
        control = None
        row = dict(case=name, va=f'{case["va"]:08X}', x86=ref["count"], calls=len(calls))
        for key, lib in libs.items():
            answer = ce_aot.run(case, image, lib, probe=True)
            ce_promoted.verify_writes(name, answer["trace"])
            ce_compare.check_calls(answer["trace"], calls, targets[key])
            ce_compare.validate(name + "/" + key, ref, answer)
            actual = answer["state"], answer["scratch"]
            if control is not None and actual != control:
                raise ValueError(f"{name}/{key}: guest state or stack changed")
            control = actual
            details = ce_compare.metrics(answer["trace"], True)
            ops.append(dict(case=name, version=key, **details))
            if calls:
                parts.extend(dict(case=name, version=key, **item) for item in
                             ce_compare.exclusive(answer["trace"], case["va"], targets[key]))
            row[key] = answer["count"]
        if (row["installed"] != int(measured[name]["use"]) or row["x86"] != int(measured[name]["x86"])
                or row["precise"] != int(precise[name]["total_after"])):
            raise ValueError(f"{name}: previous result no longer reproduced")
        row["fex11"] = int(measured[name]["fex11"])
        for key in ("installed", "precise"):
            row["pct_vs_" + key] = round(100 * (row["fusion"] - row[key]) / row[key], 2)
        print(name, row["installed"], row["precise"], row["fusion"], flush=True)
        rows.append(row)
    for suffix, data in (("paths", rows), ("ops", ops), ("calls", parts)):
        ce_compare.write_csv(out / f"ce-fusion-{suffix}.csv", data)
    return targets


def stress(image, libs, targets, out):
    tests = [(case, "geometry", i) for i, case in enumerate(ce_geometry.cases())]
    tests.extend(ce_promoted.stress_inputs())
    tests.extend(ce_geometry.decode_inputs())
    rows = []
    for case, kind, i in tests:
        name = case["name"]
        ref = ce_sse_reference.reference(case, image)
        calls = ce_compare.x86_calls(image, ref["path"])
        row = dict(case=name, kind=kind, trial=i)
        control = None
        for key in ("precise", "fusion"):
            answer = ce_aot.run(case, image, libs[key], probe=True)
            ce_promoted.verify_writes(name, answer["trace"])
            ce_compare.check_calls(answer["trace"], calls, targets[key])
            ce_compare.validate(f"{name}/{kind}/{i}/{key}", ref, answer)
            if kind in ("vertex", "object", "scale", "bias") and ref["scratch"] != answer["scratch"]:
                raise ValueError(f"{name}/{kind}/{i}/{key}: decode stack differs from x86")
            actual = answer["state"], answer["scratch"]
            if control is not None and actual != control:
                raise ValueError(f"{name}/{kind}/{i}: guest state or stack changed")
            control = actual
            row[key] = answer["count"]
        rows.append(row)
    if len(rows) != 187:
        raise ValueError("unexpected set of extra inputs")
    ce_compare.write_csv(out / "ce-fusion-extra.csv", rows)
    print("Validated 187 additional pairs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    keys = tuple(SIZES)
    for key in (*keys, "exe", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--stress", action="store_true")
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(ce_jit.ROOT):
        parser.error("choose an external output directory")
    args.out.mkdir(exist_ok=True, parents=True)
    libs = {key: getattr(args, key) for key in keys}
    image = ce_jit.read_image(args.exe)
    targets = compare(image, libs, args.out)
    if args.stress:
        stress(image, libs, targets, args.out)


if __name__ == "__main__":
    main()
