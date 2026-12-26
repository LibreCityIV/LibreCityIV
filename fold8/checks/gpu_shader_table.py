"""Generate a private trial table using exact linked SPIR-V, never SM3 output.

Rebuild each selected candidate with SPIRV-Tools and require its two recorded
digests. The generated header contains private shader bytes. Keep it outside
the clone. Working through a table requires FOLD8_SHADER_USE=1 at runtime.
"""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import gpu_shader as shader


def render(pairs):
    lines = ["// Private generated shader trials. Do not commit."]
    initializers = []
    for i, (src, dst) in enumerate(pairs):
        if not shader.eligible(src, dst):
            raise ValueError("unapproved change in SPIR-V declarations or instruction counts")
        key = shader.capture_name(src).split("-")[1]
        for kind, code in (("src", src), ("dst", dst)):
            lines.append(f"static constexpr uint32_t {kind}{i}[] = {{")
            data = shader.words(code)
            for pos in range(0, len(data), 12):
                lines.append(",".join(hex(w)+"u" for w in data[pos:pos+12])+",")
            lines.append("};")
        initializers.append(f"  {{0x{key}ull, {len(src)//4}, src{i}, {len(dst)//4}, dst{i}}},")
    if not initializers:
        raise ValueError("no eligible variants")
    lines.extend(["static constexpr Entry table[] = {", *initializers, "};", ""])
    return "\n".join(lines)


def select(manifest, programs, choice, budget):
    if manifest["mode"] != "capture":
        raise ValueError("runtime tables only accept captured linked shaders")
    rows = manifest["rows"]
    if len(rows) != len(programs) or {r["source"] for r in rows} != programs.keys():
        raise ValueError("recording set differs from captures")
    candidates = []
    for row in rows:
        mode = row["choice"] if choice == "best" else choice
        if mode == "original":
            continue
        if mode not in shader.VARIANTS:
            raise ValueError("unexpected optimizer mode")
        src, _ = programs[row["source"]]
        trial = row[mode]
        if shader.digest(src) != row["original"]:
            raise ValueError("original linked module mismatch")
        if trial["eligible"]:
            candidates.append((row["ops"]-trial["ops"], row["source"], mode, trial))
    # Limit binary size, favoring a larger static reduction. No timing claims.
    for _, key, mode, trial in sorted(candidates, reverse=True):
        src, _ = programs[key]
        cost = len(src) + trial["size"]
        if 0 < trial["size"] < len(src) and cost <= budget:
            yield src, mode, trial
            budget -= cost


def build(capture, report, bin_dir, choice, budget):
    programs = shader.captures(capture)
    manifest = json.loads(report.read_text())
    pairs = []
    with tempfile.TemporaryDirectory() as tmp:
        src_path, dst_path = Path(tmp)/"source.spv", Path(tmp)/"candidate.spv"
        for src, mode, trial in select(manifest, programs, choice, budget):
            src_path.write_bytes(src)
            shader.validate(bin_dir, src_path)
            shader.optimize(bin_dir, src_path, dst_path, mode)
            dst = dst_path.read_bytes()
            if shader.digest(dst) != trial["sha"] or len(dst) != trial["size"]:
                raise ValueError("optimizer output differs from validated trial")
            pairs.append((src, dst))
    return pairs


def check_host(capture, output, pairs):
    """Run the actual DXVK hook with every module, both off and on."""
    expected = dict(pairs)
    original, trial = bytearray(), bytearray()
    for data, _ in shader.captures(capture).values():
        changed = expected.get(data, data)
        original += struct.pack("<I", len(data)//4) + data
        trial += struct.pack("<I", len(changed)//4) + changed
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"fold8_shader_table.h").write_text(output)
        (root/"fold8_shader.h").write_bytes(Path(__file__).with_name("gpu_shader.h").read_bytes())
        (root/"main.cpp").write_text(r"""
#include "fold8_shader.h"
int main() {
  uint32_t size;
  while (std::fread(&size, 4, 1, stdin)) {
    std::vector<uint32_t> code(size);
    if (std::fread(code.data(), 4, size, stdin) != size) return 1;
    fold8_shader::process(code);
    size = code.size();
    if (!std::fwrite(&size, 4, 1, stdout)) return 1;
    if (std::fwrite(code.data(), 4, size, stdout) != size) return 1;
  }
  return std::ferror(stdin) ? 1 : 0;
}
""")
        exe = root/"test"
        subprocess.run(["c++", "-std=c++17", root/"main.cpp", "-o", exe], check=True)
        for use, wanted in (("0", original), ("1", trial)):
            env = dict(os.environ, FOLD8_SHADER_CAPTURE="", FOLD8_SHADER_USE=use)
            actual = subprocess.check_output([exe], input=original, env=env)
            if actual != wanted:
                raise ValueError(f"host mismatch with FOLD8_SHADER_USE={use}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True, help="capture-mode variants.json")
    parser.add_argument("--bin", type=Path, required=True)
    parser.add_argument("--choice", choices=["best", *shader.VARIANTS], default="cse")
    parser.add_argument("--check-host", action="store_true", help="replay all modules with host C++17")
    parser.add_argument("--budget-kib", type=int, default=8192)
    parser.add_argument("--out", type=Path, required=True, help="new, private C++ header")
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(shader.ROOT) or not 1 <= args.budget_kib <= 65536:
        parser.error("expected a private output and 1 to 65536 KiB")
    pairs = build(args.capture, args.report, args.bin, args.choice, args.budget_kib*1024)
    output = render(pairs)
    if args.check_host:
        check_host(args.capture, output, pairs)
    with open(args.out, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(output)
    print(f"modules={len(pairs)} source={sum(len(a) for a,b in pairs)} "
          f"trial={sum(len(b) for a,b in pairs)}")
