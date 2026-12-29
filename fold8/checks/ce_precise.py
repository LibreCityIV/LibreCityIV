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
from tools.lift import lift_inputs


def check_mode(folder, variant):
    """Do not accidentally compare the same or mixed translations."""
    promotion = {"baseline": None, "ordered": None, "precise": "precise",
                 "precise_ordered": "precise-ordered", "precise_chain": "precise-chain"}[variant]
    mode = lift_inputs.lowering(promotion, variant == "ordered")
    expected = (lift_inputs.chunk_header(**mode) + "\n").encode()
    for i in range(lift_inputs.CHUNK_COUNT):
        with (folder / f"gta4_chunk_{i:03}.c").open("rb") as file:
            header = file.read(len(expected))
        if expected != header:
            raise ValueError(f"{variant}: unexpected headers in chunk {i}")


def check_accesses(image, elf, *, extended=False):
    """Compare operand order and widths, including reads and stack writes."""
    from unicorn import UC_MEM_READ
    from unicorn.x86_const import UC_X86_REG_EIP

    def observe(cpu, kind, addr, size, value, data):
        # RET is lowered to a host return plus a guest ESP adjustment.
        pc = cpu.reg_read(UC_X86_REG_EIP)
        if image[pc - ce_cases.BASE] not in (0xC2, 0xC3):
            expected.append(("r" if kind == UC_MEM_READ else "w", addr, size))

    cases = ce_cases.cases()
    if extended:
        cases.extend(ce_geometry.cases())
        cases.extend(ce_geometry.initialized_cases(ce_geometry.geometry_globals(image)))
        cases.extend(case for case, _, _ in ce_geometry.decode_inputs())
        cases.extend(case for case, _, _ in ce_promoted.stress_inputs())
    for case in cases:
        expected = []
        ce_cases.reference(case, image, memory_hook=observe)
        trace = ce_aot.run(case, image, elf, probe=True)["trace"]
        actual = [(kind, addr - ce_aot.MEM, size) for _, _, accesses in trace
                  for kind, addr, size in accesses if ce_aot.MEM <= addr < ce_aot.CPU]
        if expected != actual:
            raise ValueError(f"{case['name']}: unexpected guest memory accesses")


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
    # Fusion checks replay the original 80 rows in order.
    ce_compare.write_csv(out / "ce-precise-geometry.csv", geometry[:ce_geometry.PRE_CRT_COUNT])
    ce_compare.write_csv(out / "ce-precise-geometry-init.csv", geometry[ce_geometry.PRE_CRT_COUNT:])
    if len(checks) != 80 or len(decode) != 27:
        raise ValueError("unexpected set of inputs")
    if any(row[k] for row in geometry for k in ("base_x86", "candidate_x86", "changed")):
        raise ValueError("geometry mismatch")
    if any(row[k] for row in checks + decode for k in ("ordered_intel", "precise_intel", "ordered_precise")):
        raise ValueError("SSE result or state mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("exe", "baseline", "ordered", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    candidate = parser.add_mutually_exclusive_group(required=True)
    candidate.add_argument("--precise", type=Path)
    candidate.add_argument("--precise-ordered", type=Path)
    candidate.add_argument("--precise-chain", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    opt = parser.parse_args()
    image = ce_jit.read_image(opt.exe)
    chosen = next(name for name in ("precise", "precise_ordered", "precise_chain") if getattr(opt, name))
    modes = ("baseline", "ordered", chosen)
    for name in modes:
        check_mode(getattr(opt, name), name)
    with tempfile.TemporaryDirectory() as work:
        probes = [ce_promoted.build(getattr(opt, name), Path(work) / name, "2", opt.jobs,
                                    name == "baseline", geometry=name != "ordered")
                  for name in modes]
        if opt.precise_ordered or opt.precise_chain:
            check_accesses(image, probes[-1][0], extended=bool(opt.precise_chain))
        compare(image, *probes, opt.out)


if __name__ == "__main__":
    main()
