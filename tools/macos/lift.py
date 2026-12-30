#!/usr/bin/env python3
"""Build a native Apple Silicon CE archive from the Android project's translation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "fold8/checks"))
from fold8.checks import lift as generation
from build_record import digest as sha
from ce_hooks import visual_hooks

CORE = ROOT / "runtime/core"
FLAGS = ["-arch", "arm64", "-std=c11", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden",
         "-Wno-parentheses-equality", "-I", str(CORE)]


def build(src, out, jobs, opt, *, melee_dodge=False, duel=False, counter_fall=False, city=False, mods=False,
          fusion=None, emissive=False):
    if emissive and not fusion:
        raise ValueError("the emissive trial requires FusionFix")
    if out.is_relative_to(ROOT) or out.is_relative_to(src) or src.is_relative_to(out):
        raise ValueError("use a separate output directory outside the clone and the input directory")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        manifest, _ = generation.checked(src)
        if manifest["lowering"]["promote_registers"] == "experimental-fp":
            raise ValueError("diagnostic floating point translation is unsuitable for visual comparisons")
        hooks = visual_hooks(ROOT, melee_dodge=melee_dodge, duel=duel, counter_fall=counter_fall,
                             city=city, mods=mods)
        if fusion and (not mods or manifest["lowering"] != dict(promote_registers="precise", ordered_sse=True)):
            raise ValueError("FusionFix requires --mods and an ordered precise lift")
        compile_library(src, out, jobs, opt, manifest, hooks, counter_fall=counter_fall,
                        fusion=fusion, emissive=emissive)


def compile_library(src, out, jobs, opt, manifest, hooks, *, counter_fall=False, fusion=None, emissive=False):
    chunks = src / "chunks"
    units = [chunks / name for name in (*generation.CHUNKS, generation.TABLE)]
    decls = chunks / generation.DECLS
    # Keep local calls within the defining unit bound to the original, like
    # ELF --wrap. Other units and the dispatch table reach the wrapper.
    pattern = re.compile(rb"^void (" + b"|".join(s.encode() for s in hooks) + rb")\(", re.M)
    owners = {}
    inputs = {}
    for unit in [*units, decls]:
        data = unit.read_bytes()
        inputs[unit.name] = hashlib.sha256(data).hexdigest()
        if inputs[unit.name] != manifest["outputs"]["chunks/" + unit.name]:
            raise ValueError("translation changed: " + unit.name)
        if unit != decls:
            for name in pattern.findall(data):
                if name.decode() in owners:
                    raise ValueError("duplicate CE hook")
                owners[name.decode()] = unit
    if sorted(owners) != hooks:
        raise ValueError("missing CE hook")
    fall = None
    if counter_fall:
        from fold8.checks.counter_fall import stage
        fall, replacement = stage(chunks, manifest)
        inputs[fall.name] = hashlib.sha256(replacement).hexdigest()
    remapped = {}
    if fusion:
        import ff_stage
        folder, ff_key = ff_stage.stage(fusion, chunks, out, emissive=emissive)
        if fall:
            from fold8.checks import counter_fall as cf
            owners_ff = {row[3] for row in json.loads((folder/"bindings.json").read_text())["sites"]}
            if owners_ff.intersection({cf.TASK, *cf.PROVENANCE}):
                raise ValueError("FF modifies a reviewed fall function")
        for unit in units:
            path = folder/unit.name
            if not path.is_file():
                continue
            if unit == fall:
                # Unit 254 also contains the FF shader at 010332E0. The CE
                # function hash must still match after applying that change.
                replacement = cf.with_fall(path.read_text()).encode()
                inputs[unit.name] = hashlib.sha256(replacement).hexdigest()
            else:
                inputs[unit.name] = sha(path)
            remapped[unit] = path
        if len(remapped) != 32 + int(emissive):
            raise ValueError("unexpected number of FusionFix translations")
    objects = out / ("O" + opt)
    objects.mkdir(exist_ok=True)
    adapter = objects / "lift_wrap.c"
    adapter.write_text('#include "cpu.h"\n' + "".join(
        f"void __wrap_{h}(CPU *);\nvoid {h}(CPU *c) {{ __wrap_{h}(c); }}\n" for h in hooks))
    units.append(adapter)
    inputs[adapter.name] = sha(adapter)
    compiler = subprocess.check_output(["xcrun", "--sdk", "macosx", "--find", "clang"], text=True).strip()
    sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True).strip()
    sdk_version = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-build-version"], text=True).strip()
    flags = [*FLAGS, "-isysroot", sdk, "-O" + opt]
    common = [sha(Path(compiler)), sdk_version, os.getenv("MACOSX_DEPLOYMENT_TARGET"), flags, inputs[decls.name],
              [(x.name, sha(x)) for x in sorted(CORE.glob("*.h"))]]
    environment = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "CCC_OVERRIDE_OPTIONS", "DEPENDENCIES_OUTPUT", "COMPILER_PATH"):
        environment.pop(key, None)

    def compile_unit(unit):
        args = [compiler, *flags, *(f"-D{h}=__real_{h}" for h in hooks if owners[h] == unit)]
        if unit == fall or unit in remapped:
            args.extend(["-I", str(chunks)])
        if unit in remapped:
            args.extend(["-I", str(folder), "-include", str(folder/"iv_ce_bindings.h")])
        key = hashlib.sha256(json.dumps([common, inputs[unit.name], args]).encode()).hexdigest()
        dest = objects / (unit.stem + ".o")
        stamp = dest.with_suffix(".key")
        if stamp.is_file() and dest.is_file() and stamp.read_bytes() == (key + sha(dest)).encode():
            return dest
        with tempfile.TemporaryDirectory(dir=objects) as tmp:
            staged = Path(tmp) / dest.name
            if unit == fall:
                unit = Path(tmp) / unit.name
                unit.write_bytes(replacement)
            else:
                unit = remapped.get(unit, unit)
            subprocess.run([*args, "-c", unit, "-o", staged], check=True, env=environment)
            staged.replace(dest)
            stamp.write_text(key + sha(dest))
        return dest

    results = []
    with ThreadPoolExecutor(jobs) as pool:
        for i, obj in enumerate(pool.map(compile_unit, units), 1):
            results.append(obj)
            if i % 32 == 0:
                print(i, "of", len(units), flush=True)
    archive = out / "libgta4lifted.a"
    receipt = out / "lifted.json"
    contents = dict(objects={obj.name: sha(obj) for obj in results}, opt=opt,
                    source=sha(src / "lift.json"), hooks={h: owners[h].name for h in hooks})
    if fall:
        contents["counter_fall"] = {fall.name: inputs[fall.name]}
        contents["paired_fall"] = True
    if fusion:
        ff_stage.checked(out, ff_key)
        contents["ff512"] = ff_key
    if receipt.is_file() and archive.is_file():
        expected = dict(contents, archive=sha(archive))
        if receipt.read_bytes() == json.dumps(expected, indent=2).encode():
            print("reused", archive)
            return
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        staged = Path(tmp) / archive.name
        subprocess.run(["xcrun", "libtool", "-static", "-D", "-o", staged, *results], check=True)
        symbols = subprocess.check_output(["xcrun", "nm", "-g", staged], text=True)
        for hook in hooks:
            for kind, prefix in (("T", ""), ("T", "__real_"), ("U", "__wrap_")):
                if f" {kind} _{prefix}{hook}\n" not in symbols:
                    raise ValueError("lost CE hook " + prefix + hook)
        if generation.checked(src)[0] != manifest:
            raise ValueError("translation changed during build")
        proof = Path(tmp) / receipt.name
        proof.write_text(json.dumps(dict(contents, archive=sha(staged)), indent=2))
        staged.replace(archive)
        proof.replace(receipt)
    print(archive)


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lift", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--opt", default="1", choices=["0", "1"])
    p.add_argument("--jobs", default=4, type=int, choices=range(1, 5))
    p.add_argument("--melee-dodge", action="store_true", help="include the optional CE player dodge hook")
    p.add_argument("--duel", action="store_true", help="enable Mac-only sparring observations")
    p.add_argument("--city", action="store_true", help="add the street particle and skinning hooks to --duel")
    p.add_argument("--mods", action="store_true", help="add the optional CE IMG list hook to --city")
    p.add_argument("--fusion", nargs=3, type=Path, metavar=("SDK", "SOURCE", "GAME"),
                   help="bind the private FF 5.1.2 renderer to an ordered precise lift")
    p.add_argument("--ff-emissive", action="store_true", help="include the optional FF emissive depth trial")
    p.add_argument("--counter-fall", action="store_true", help="test IV's episode-2 transition for the player's two KO B counters only")
    a = p.parse_args()
    build(a.lift.resolve(), a.out.resolve(), a.jobs, a.opt, melee_dodge=a.melee_dodge,
          duel=a.duel, counter_fall=a.counter_fall, city=a.city, mods=a.mods, fusion=a.fusion,
          emissive=a.ff_emissive)
