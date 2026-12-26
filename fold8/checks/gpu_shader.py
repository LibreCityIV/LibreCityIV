"""Generate and validate SPIR-V trials. A smaller module is not a GPU timing.

FXC mode validates offline translations and joins optional archived draws
and FusionShaders register annotations. Capture mode
processes linked SPIR-V from a private DXVK training run. Only the latter
can be used to generate a trial table, with a second explicit opt-in.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory
import zipfile

import frame_diff
import gpu_shader_index as sm3

ROOT = Path(__file__).resolve().parents[2]
FUSION_SHA = "794aad40e72cddcc90dfc3c5b350abc5a3b4a017cec63a70435b4550b2333fb8"
VARIANTS = {
    "cse": ["--redundancy-elimination"],
    "clean": ["--redundancy-elimination", "--eliminate-dead-inserts",
              "--eliminate-dead-branches", "--eliminate-dead-code-aggressive"],
}
# Keep entry points, execution modes, annotations, types, specialization
# constants, variables, memory model, extensions and decorations exact.
FIXED = {10, 11, 14, 15, 16, 17, 59, 331, 332, 5632, 5633,
         *range(19, 40), *range(48, 53), *range(71, 76)}
DEBUG = {2, 3, 4, 5, 6, 7, 8, 317, 330}
LIMIT = 4 * 1024 * 1024


def digest(data):
    return sha256(data).hexdigest()


def words(data):
    if len(data) % 4 or not 20 <= len(data) <= LIMIT or data[:4] != b"\x03\x02\x23\x07":
        raise ValueError("invalid SPIR-V header")
    return struct.unpack(f"<{len(data)//4}I", data)


def capture_name(data):
    value = 14695981039346656037
    for word in words(data):
        value = ((value ^ word) * 1099511628211) & 0xffffffffffffffff
    return f"fold8-{value:016x}-{len(data)//4}.spv"


def inspect(data):
    """Count static instructions, including function bodies, excluding debug."""
    w = words(data)
    contract = [w[:3]]
    counts = Counter()
    stage = None
    pos = 5
    while pos < len(w):
        code, size = w[pos] & 65535, w[pos] >> 16
        if not size or pos + size > len(w):
            raise ValueError("truncated SPIR-V instruction")
        op = w[pos:pos+size]
        if code == 15:
            if stage or size < 4 or op[1] not in (0, 4):
                raise ValueError("expected one vertex or pixel entry point")
            stage = "ps" if op[1] == 4 else "vs"
        if code in FIXED:
            contract.append(op)
        if code not in DEBUG:
            counts[code] += 1
        pos += size
    if not stage:
        raise ValueError("missing entry point")
    return stage, contract, counts


def eligible(before, after):
    stage, fixed, counts = inspect(before)
    other, new_fixed, new_counts = inspect(after)
    return (stage == other and fixed == new_fixed and len(after) < len(before)
            and new_counts < counts)


def sampler_slots(data):
    """SM3 first comment CTAB. Only named sampler registers are relevant."""
    if len(data) < 40 or data[4:6] != b"\xfe\xff" or data[8:12] != b"CTAB":
        return set()
    length, = struct.unpack_from("<H", data, 6)
    end = 8 + length * 4
    if end > len(data) or end < 40:
        raise ValueError("invalid CTAB")
    payload = data[12:end]
    count, start = struct.unpack_from("<II", payload, 12)
    if start + count*20 > len(payload):
        raise ValueError("truncated CTAB table")
    result = set()
    for i in range(count):
        name, kind, slot = struct.unpack_from("<IHH", payload, start+i*20)
        if kind == 3:
            result.add((payload[name:payload.index(b"\0", name)].decode("ascii"), slot))
    return result


def semantic_inputs(fusion):
    """Name and sampler slot agreement is a ranking hint, never a rewrite rule."""
    asm = {}
    if fusion:
        if digest(fusion.read_bytes()) != FUSION_SHA:
            raise ValueError("expected the pinned FusionShaders a851405 archive")
        with zipfile.ZipFile(fusion) as z:
            for path in z.namelist():
                if path.startswith("win32_30_nv8/") and path.endswith(".asm"):
                    records = re.findall(rb"^//[ \t]+(\w+)[ \t]+s(\d+)[ \t]+\d+",
                                         z.read(path), re.M)
                    asm[path.lower()] = {(n.decode("ascii"), int(s)) for n, s in records}
    return asm


def draws(archive):
    stats = Counter()
    if not archive:
        return stats
    with (ROOT / "fold8/evidence/post-frames.csv").open() as f, \
            TemporaryDirectory() as tmp, zipfile.ZipFile(archive) as z:
        path = Path(tmp)/"draw.bin"
        for row in csv.DictReader(f):
            filename = "Frames/{run}/{scene}/{frame}.bin".format(**row)
            if z.getinfo(filename).file_size > 196609 * frame_diff.RECORD.size:
                raise ValueError("oversized frame")
            data = z.read(filename)
            if digest(data) != row["bin_sha256"]:
                raise ValueError("archive does not match the CE manifest")
            path.write_bytes(data)
            for draw in frame_diff.draws(frame_diff.read(path)):
                shader = draw.states["state.shader"].args
                for stage, off in (("vs", 0), ("ps", 4)):
                    _, size, lo, hi = shader[off:off+4]
                    if size:
                        stats[(stage, size, hi << 32 | lo)] += 1
    return stats


def archive_inputs(args):
    refs, coverage = semantic_inputs(args.fusion), draws(args.frames)
    files, index = sm3.index(args.fxc)
    missed = sum(n for k, n in coverage.items() if k not in index)
    print(f"FXC files={len(files)} slots={sum(map(len,index.values()))} "
          f"unique={len(index)} unmatched_draw_stages={missed}", flush=True)
    programs = {}
    for key, entries in sorted(index.items()):
        stage, size, _ = key
        copies = set()
        aliases = []
        for e in entries:
            path = args.fxc / e["file"]
            copies.add(path.read_bytes()[e["offset"]:e["offset"]+size])
            aliases.append(f"win32_30_nv8/{path.stem}/{path.stem}{stage}{e['slot']+1}.asm".lower())
        if len(copies) != 1:
            raise ValueError("ambiguous SM3 signature")
        data = copies.pop()
        slots = sampler_slots(data)
        same = bool(slots and any(refs.get(p) == slots for p in aliases))
        programs[digest(data)] = (data, dict(stage=stage, slots=len(entries), draws=coverage[key],
                                    samplers=len(slots), fusion_slots=same))
    return programs


def captures(root):
    programs = {}
    for path in sorted(root.glob("fold8-*.spv")):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
            raise ValueError("invalid capture file")
        data = path.read_bytes()
        if path.name != capture_name(data):
            raise ValueError("truncated or mismatched SPIR-V capture")
        programs[digest(data)] = (data, dict(stage=inspect(data)[0]))
    if not programs:
        raise ValueError("no SPIR-V captures")
    return programs


def tool(args, dst):
    result = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
    if result.returncode:
        dst.write_bytes(result.stderr)
        raise ValueError(f"{Path(args[0]).name} failed, see private {dst.name}")


def validate(bin_dir, path):
    tool([bin_dir/"spirv-val", "--target-env", "vulkan1.3", "--scalar-block-layout",
          "--uniform-buffer-standard-layout", path], path.with_suffix(".val.log"))


def optimize(bin_dir, src, dst, variant):
    tool([bin_dir/"spirv-opt", "--target-env=vulkan1.3", "--scalar-block-layout",
          "--preserve-spec-constants", "--preserve-bindings", *VARIANTS[variant],
          src, "-o", dst], dst.with_suffix(".opt.log"))
    validate(bin_dir, dst)


def compile_one(args, item):
    key, (data, flags) = item
    subdir = args.out / key
    subdir.mkdir(mode=0o700)
    src = subdir / "original.spv"
    row = dict(source=key, **flags)
    if args.fxc:
        code = subdir / "shader.sm3"
        code.write_bytes(data)
        tool([args.tools / "dxbc_compiler", "--spv", src, code], subdir / "sm3.log")
    else:
        src.write_bytes(data)
    validate(args.bin, src)
    original = src.read_bytes()
    stage, _, counts = inspect(original)
    if stage != flags["stage"]:
        raise ValueError("SM3 / SPIR-V stage mismatch")
    row.update(original=digest(original), size=len(original), ops=counts.total(), choice="original")
    best = (counts.total(), len(original))
    for variant in VARIANTS:
        dest = subdir / (variant+".spv")
        optimize(args.bin, src, dest, variant)
        result = dest.read_bytes()
        _, _, other = inspect(result)
        row[variant] = dict(sha=digest(result), size=len(result), ops=other.total(),
                            eligible=eligible(original, result))
        if row[variant]["eligible"] and (other.total(), len(result)) < best:
            best = (other.total(), len(result))
            row["choice"] = variant
    return row


def summary(rows, mode):
    result = []
    for stage in ("vs", "ps"):
        group = [r for r in rows if r["stage"] == stage]
        if not group:
            continue
        def total(key):
            return sum(r[key] for r in group)
        def selected(key):
            return sum((r if r["choice"] == "original" else r[r["choice"]])[key] for r in group)
        report = dict(source=mode, stage=stage, modules=len(group),
                      original_bytes=total("size"), trial_bytes=selected("size"),
                      original_ops=total("ops"), trial_ops=selected("ops"),
                      **{k: sum(r["choice"] == k for r in group) for k in ("original", *VARIANTS)})
        if mode == "sm3":
            report.update(slots=total("slots"), draw_bindings=total("draws"),
                          seen_modules=sum(r["draws"] > 0 for r in group),
                          fusion_register_matches=total("fusion_slots"))
        result.append(report)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--fxc", type=Path, help="CE common/shaders/win32_30_nv8 folder")
    source.add_argument("--capture", type=Path, help="private folder of fold8-*.spv")
    parser.add_argument("--tools", type=Path, help="directory made by gpu_shader_build.sh")
    parser.add_argument("--frames", type=Path, help="reference Frames.zip")
    parser.add_argument("--fusion", type=Path, help="FusionShaders a851405-asm.zip")
    parser.add_argument("--bin", required=True, type=Path, help="NDK shader-tools/<host>")
    parser.add_argument("--out", type=Path, required=True, help="new directory outside the clone")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.fxc and not args.tools:
        parser.error("SM3 mode needs --tools")
    if args.capture and any((args.fusion, args.frames, args.tools)):
        parser.error("capture mode takes no SM3 inputs")
    if args.out.resolve().is_relative_to(ROOT) or not 1 <= args.jobs <= 16:
        parser.error("use private output outside the clone and 1 to 16 jobs")
    args.out.mkdir(mode=0o700)
    programs = archive_inputs(args) if args.fxc else captures(args.capture)
    mode = "sm3" if args.fxc else "capture"
    with ThreadPoolExecutor(args.jobs) as executor:
        rows = list(executor.map(lambda item: compile_one(args, item), programs.items()))
    (args.out/"variants.json").write_text(json.dumps(dict(mode=mode, rows=rows), indent=2)+"\n")
    report = summary(rows, mode)
    with (args.out/"summary.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(report[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(report)
    print((args.out/"summary.csv").read_text(), end="")


if __name__ == "__main__":
    main()
