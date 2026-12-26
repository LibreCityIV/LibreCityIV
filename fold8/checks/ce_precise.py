"""Measure the cost of SSE ordering separately from register promotion on CE."""
import argparse
from pathlib import Path
import tempfile

import ce_aot
import ce_cases
import ce_compare
import ce_geometry
import ce_jit
import ce_promoted
import ce_sse_reference


def check_mode(folder, variant):
    """Do not accidentally compare the same or mixed translations."""
    for i in range(256):
        with (folder / f"gta4_chunk_{i:03}.c").open("rb") as file:
            header = file.read(512)
        expected = {"baseline": set(), "ordered": {"sse"},
                    "precise": {"sse", "registers", "flags"}}[variant]
        found = {name for name in ("sse", "registers", "flags")
                 if f'#include "lifted_{name}.h"'.encode() in header}
        if expected != found:
            raise ValueError(f"{variant}: unexpected headers in chunk {i}")


def stress(image, baseline, ordered, precise, *, decode=False):
    observed = ce_compare.KEYS + (("scratch",) if decode else ())

    def diff(a, b, keys=observed):
        return " ".join(k for k in keys if a.get(k) != b.get(k))

    for case, kind, i in (ce_geometry.decode_inputs() if decode else ce_promoted.stress_inputs()):
        raw = ce_cases.reference(case, image)
        corrections = []
        ref = ce_sse_reference.reference(case, image, corrections=corrections)
        calls = ce_compare.x86_calls(image, ref["path"])
        results = []
        for lib, entries, _ in (baseline, ordered, precise):
            answer = ce_aot.run(case, image, lib, probe=True)
            ce_promoted.verify_writes(case["name"], answer["trace"])
            ce_compare.check_calls(answer["trace"], calls, entries)
            results.append(answer)
        old, control, candidate = results
        yield dict(case=case["name"], kind=kind, trial=i, corrected_ops=len(corrections),
                   unicorn_intel=diff(raw, ref), old_unicorn=diff(old, raw),
                   old_intel=diff(old, ref), ordered_intel=diff(control, ref),
                   precise_intel=diff(candidate, ref),
                   ordered_precise=diff(control, candidate, ("state", "scratch", "memory")))


def compare(image, baseline, ordered, precise, out):
    out.mkdir(exist_ok=True, parents=True)
    ordinary = ce_promoted.compare(image, baseline, precise, "2")
    controls = ce_promoted.compare(image, baseline, ordered, "2")
    for row, control in zip(ordinary, controls, strict=True):
        if row["case"] != control["case"] or row["total_before"] != control["total_before"]:
            raise ValueError("inconsistent path or baseline")
        row.update({k[:-6] + "_ordered": v for k, v in control.items() if k.endswith("_after")})
        print(row["case"], row["total_before"], row["total_ordered"], row["total_after"])
    ce_compare.write_csv(out / "ce-precise.csv", ordinary)
    checks = list(stress(image, baseline, ordered, precise))
    ce_compare.write_csv(out / "ce-precise-stress.csv", checks)
    decode = list(stress(image, baseline, ordered, precise, decode=True))
    ce_compare.write_csv(out / "ce-precise-decode.csv", decode)
    for key in ("unicorn_intel", "old_unicorn", "old_intel", "ordered_intel",
                "precise_intel", "ordered_precise"):
        print(key, sum(bool(row[key]) for row in checks), "/", len(checks))
    geometry = ce_geometry.compare(image, baseline, precise)
    ce_compare.write_csv(out / "ce-precise-geometry.csv", geometry)
    if len(checks) != 80 or len(geometry) != 80 or len(decode) != 27:
        raise ValueError("unexpected set of inputs")
    if any(row[k] for row in geometry for k in ("base_x86", "candidate_x86", "changed")):
        raise ValueError("geometry mismatch")
    if any(row[k] for row in checks + decode for k in ("ordered_intel", "precise_intel", "ordered_precise")):
        raise ValueError("SSE result or state mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("exe", "baseline", "ordered", "precise", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    opt = parser.parse_args()
    image = ce_jit.read_image(opt.exe)
    modes = ("baseline", "ordered", "precise")
    for name in modes:
        check_mode(getattr(opt, name), name)
    with tempfile.TemporaryDirectory() as work:
        probes = [ce_promoted.build(getattr(opt, name), Path(work) / name, "2", opt.jobs,
                                    name == "baseline")
                  for name in modes]
        compare(image, *probes, opt.out)


if __name__ == "__main__":
    main()
