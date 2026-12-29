"""Synthetic CE support-point and GJK boundaries, x86 versus NDK ARM64.

Run on trusted, external chunks only. No game code or geometry in the report.
"""
import argparse
from pathlib import Path
import struct
import tempfile

import ce_aot
import ce_cases as ce
import ce_compare
import ce_jit
import ce_promoted


SUPPORT = 0x01153270
UNPACK = 0x010BFF30
PRE_CRT_COUNT = 80
AXES = {"px": (1, 0, 0), "nx": (-1, 0, 0), "py": (0, 1, 0), "ny": (0, -1, 0),
        "pz": (0, 0, 1), "nz": (0, 0, -1), "zero": (0, 0, 0)}


def cases():
    """Return additional, deterministic inputs in ce_cases format."""
    templates = {tc["name"]: tc for tc in ce.cases()}
    a = templates["support"]["ecx"]
    b = struct.unpack("<I", templates["support"]["mem"][a + 0xB0])[0]
    point, direction, _ = templates["support"]["args"]
    result = []

    def add(source, name, writes, **overrides):
        tc = templates[source]
        result.append(dict(tc, name=name, mem={**tc["mem"], **writes}, **overrides))

    def vertices(name, points, axis=(1, 0, 0), *, scale=(1, 1, 1), bias=(0, 0, 0)):
        packed = b"".join(struct.pack("<3h", *xyz) for xyz in points)
        add("support", name, {a + 0x90: ce._floats(*scale), a + 0xA0: ce._floats(*bias),
                              a + 0xC8: ce._words(len(points)), b: packed, direction: ce._floats(*axis)})

    # Include tails on both sides of vector widths. Changing the order changes
    # how often a new best point is found, even for the same final coordinates.
    for n in (0, 1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33):
        points = [(i - 8, 2 * i, -i) for i in range(n)]
        vertices(f"ascending_{n}", points)
        if n > 1:
            vertices(f"descending_{n}", points[::-1])
    tied = [(2, 3, 4), (2, -3, 5)]
    vertices("tie", tied)
    vertices("tie_reverse", tied[::-1])
    vertices("tie_across_groups", [(0, 0, 0)] * 3 + tied + [(2, 1, 7)] * 4)
    vertices("duplicate", tied * 4)
    vertices("negative_zero", tied[::-1], (-0.0, 0.0, -0.0))
    vertices("int16_limits", [(-32768, 0, 1), (32767, 1, 2)], (-1, 0, 0))
    vertices("scale_bias", [(3, -1, 4), (-7, 3, -2)], (3, 4, 0),
             scale=(0.5, 4, 0.25), bias=(2, -3, 4))
    add("support", "optional_index", {direction: ce._floats(0, -1, 0)},
        args=[point, direction, 0], out=[(point, 16)])

    # Compare parallel and oblique directions. Small perpendicular components
    # straddle the extra-record path's squared-length threshold.
    for tag, axis in {**AXES, "small": (2**-10, 1, 0), "large": (2**-9, 1, 0)}.items():
        if tag != "nx":  # this one is already in ce_cases
            add("support_extra", "extra_" + tag, {direction: ce._floats(*axis)})
    extra = struct.unpack("<2I", templates["support_extra"]["mem"][a + 0xE0])[1]
    for count in (1, 2, 4):
        for radius in (0, 1):
            item = ce._floats(0, 0, 0, 0, 0, 1, 0, 0, radius) + ce._words(0, 1, 0)
            add("support_extra", f"records_{count}_{radius}",
                {a + 0xEC: ce._words(count), extra: item * count})

    # Keep both shapes and both transforms fixed while changing the initial
    # direction of each search. All cases stop before the game callback.
    for source, shift in (("gjk", 4.5), ("gjk_search", 0.5)):
        tc = templates[source]
        d = tc["args"][0]
        matrices = tc["mem"][d]

        def translated(x):
            return matrices[:48] + ce._floats(x) + matrices[52:]

        for tag, axis in AXES.items():
            add(source, f"{source}_{tag}", {tc["ecx"] + 16: ce._floats(*axis), d: translated(shift)})
        # Adjacent binary32 values straddle a vertex coinciding with the point.
        for tag, x in (("below", 1 - 2**-24), ("exact", 1), ("above", 1 + 2**-23)):
            add(source, f"{source}_{tag}", {d: translated(x)})
        turn = ce._floats(0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0)
        add(source, f"{source}_turn", {d: turn + matrices[48:]})
        # CE type 13 selects the other support point among three float4s.
        # Its SIMD comparisons are frequent in a6 and absent for a point.
        other = struct.unpack("<3I", tc["mem"][tc["ecx"] + 0x24])[2]
        for tag in ("px", "nx", "py", "pz"):
            add(source, f"{source}_triangle_{tag}",
                {tc["ecx"] + 16: ce._floats(*AXES[tag]), other + 4: ce._words(13),
                 other + 0x80: ce._floats(0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)})
    return result


def decode_inputs():
    """Stress the two reads of a single vertex, including live scratch aliases."""
    tc = next(item for item in ce.cases() if item["name"] == "support")
    obj = tc["ecx"]
    src, = struct.unpack("<I", tc["mem"][obj + 0xB0])
    # Pinned CE stack pointer just before pushing the decoder's arguments.
    stack = ce.ESP - 0x200
    fields = {**tc["mem"], obj + 0xC8: ce._words(1), src: tc["mem"][src][:6]}
    for offset in (100, 112, 116, 120, 256, 288, 368, 224, 208, -12, -8):
        mem = dict(fields)
        mem[obj + 0xB0] = ce._words(stack + offset)
        mem[stack + offset] = mem.pop(src)
        yield dict(tc, mem=mem), "vertex", offset
    # Object +112 makes the original x86 read unmapped memory.
    for offset in (-32, 208):
        base = stack + offset
        mem = {base + addr - obj if obj <= addr < obj + 256 else addr: val
               for addr, val in fields.items()}
        yield dict(tc, mem=mem, ecx=base), "object", offset
    for offset, kind in ((0x90, "scale"), (0xa0, "bias")):
        for word in (0x80000000, 1, 0x7f800000, 0x7fc00003, 0xff800005, 0x3f800001, 0x7f7fffff):
            mem = {**fields, obj + offset: ce._words(word) + fields.get(obj + offset, bytes(12))[4:]}
            yield dict(tc, mem=mem), kind, f"{word:08x}"


def _observe(tc, ref, calls):
    row = dict(case=tc["name"], va=f"{tc['va']:08X}", x86=ref["count"],
               calls=len(calls), support=calls.count(SUPPORT), unpack=calls.count(UNPACK),
               index="", xyz="")
    if tc["va"] == SUPPORT:
        if len(ref["out"]) > 1:
            row["index"], = struct.unpack("<i", ref["out"][1])
        xyz = ref["out"][0][:12]
    else:
        xyz = ref["out"][0][16:28]
    row["xyz"] = xyz.hex()
    return row


def check_observations(rows):
    """Fail if the synthetic tests stop exercising the intended CE paths."""
    by_name = {r["case"]: r for r in rows}
    names = {tc["name"] for tc in cases()}
    if len(rows) != PRE_CRT_COUNT or len(by_name) != len(rows) or by_name.keys() != names:
        raise ValueError("incomplete or duplicated geometry cases")
    for name, row in by_name.items():
        if name.startswith(("ascending_", "descending_")):
            n = int(name.split("_")[-1])
            expected = (n - 1, 2*n) if name.startswith("ascending") else (0, n + 1)
            if (row["index"], row["unpack"]) != expected:
                raise ValueError(f"{name}: wrong vertex or decode count")
    for name, idx, xyz in (("tie", 0, (2, 3, 4)), ("tie_reverse", 0, (2, -3, 5)),
                           ("tie_across_groups", 3, (2, 3, 4))):
        if by_name[name]["index"] != idx or by_name[name]["xyz"] != ce._floats(*xyz).hex():
            raise ValueError(f"{name}: unstable equal projection")
    if by_name["extra_small"]["unpack"] >= by_name["extra_large"]["unpack"]:
        raise ValueError("perpendicular threshold was not crossed")
    for prefix in ("gjk", "gjk_search"):
        if by_name[prefix + "_px"]["xyz"] == by_name[prefix + "_nx"]["xyz"]:
            raise ValueError(f"{prefix}: expected direction-dependent result")
        sizes = {by_name[prefix + "_" + tag]["x86"] for tag in ("below", "exact", "above")}
        if len(sizes) != 3:
            raise ValueError(f"{prefix}: missing boundary path")


def geometry_globals(image, *probes):
    """Replay the relevant CE initializers in CRT table order in fresh guests."""
    mem = {}
    # Scalar mask (and adjacent FP constants), XYZ mask, simplex tolerance.
    for va, addr, size in ((0x017EBF20, 0x0213D148, 16), (0x017EBDF0, 0x02262190, 12),
                           (0x017F22D0, 0x024DA9A0, 12)):
        tc = dict(name=f"init_{va:08X}", va=va, args=[], ecx=0, mem=mem, out=[(addr, size)])
        ref = ce.reference(tc, image)
        for probe in probes:
            if probe is not None:
                ce_compare.validate(tc["name"], ref, ce_aot.run(tc, image, probe[0], probe=True))
        mem[addr] = ref["out"][0]
    if mem[0x0213D148][:4] != b"\xff" * 4 or mem[0x02262190] != b"\xff" * 12:
        raise ValueError("CE geometry masks were not initialized")
    return mem


def initialized_cases(mem):
    # Keep zero-filled runs as separate controls. For example, the original
    # below/exact/above cases need not take distinct paths after startup.
    for tc in ce.cases() + cases():
        if tc["name"].startswith(("gjk", "extra_", "records_", "support_extra")):
            yield dict(tc, name="init_" + tc["name"], mem={**tc["mem"], **mem})


def check_initialized(rows):
    by_name = {r["case"]: r for r in rows}
    names = {c["name"] for c in initialized_cases({})}
    if len(rows) != 47 or len(by_name) != len(rows) or by_name.keys() != names:
        raise ValueError("incomplete or duplicated initialized cases")
    if (by_name["init_extra_px"]["xyz"] != ce._floats(2, 0, 0).hex()
            or by_name["init_gjk_search_triangle_py"]["support"] != 4):
        raise ValueError("missing initialized support or simplex path")


def compare(image, baseline, candidate=None):
    """Arguments are the triples returned by ce_promoted.build with geometry=True."""
    mem = geometry_globals(image, baseline, candidate)
    rows = []
    for tc in cases() + list(initialized_cases(mem)):
        ref = ce.reference(tc, image)
        calls = ce_compare.x86_calls(image, ref["path"])
        row = _observe(tc, ref, calls)
        for label, probe in (("base", baseline), ("candidate", candidate)):
            if probe is None:
                continue
            elf, entries, _ = probe
            answer = ce_aot.run(tc, image, elf, probe=True)
            ce_promoted.verify_writes(tc["name"], answer["trace"])
            ce_compare.check_calls(answer["trace"], calls, entries)
            row[label] = answer["count"]
            row[label + "_x86"] = " ".join(
                k for k in ce_compare.KEYS if ref.get(k) != answer.get(k))
            if label == "base":
                control = answer
            else:
                row["changed"] = " ".join(k for k in ("state", "scratch", "memory")
                                         if control[k] != answer[k])
        rows.append(row)
    check_observations(rows[:PRE_CRT_COUNT])
    check_initialized(rows[PRE_CRT_COUNT:])
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("exe", "baseline", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    opts = parser.parse_args()
    image = ce_jit.read_image(opts.exe)
    with tempfile.TemporaryDirectory() as work:
        base = ce_promoted.build(opts.baseline, Path(work) / "base", "2", opts.jobs, True, geometry=True)
        other = None
        if opts.candidate:
            other = ce_promoted.build(opts.candidate, Path(work) / "candidate", "2", opts.jobs, False,
                                      geometry=True)
        rows = compare(image, base, other)
    ce_compare.write_csv(opts.out, rows)
    failed = False
    for key in ("base_x86", "candidate_x86", "changed"):
        if key in rows[0]:
            count = sum(bool(r[key]) for r in rows)
            print(f"{key}: {count}/{len(rows)} differ")
            failed |= bool(count)
    if failed:
        raise SystemExit("geometry comparison failed")


if __name__ == "__main__":
    main()
