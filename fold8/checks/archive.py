"""Cross-compile a completed Fold8 CE lift outside the source tree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time

import build_record as records
from build_record import digest
import ce
import ce_toolchain
from ce_toolchain import compile_flags, toolchain
import lift as generation
import pgo

LIB = "libgta4lifted.a"
BASELINE = "fold8.baseline.v1"


def compiler_env():
    env = os.environ.copy()
    for name in ("CFLAGS", "CXXFLAGS", "LDFLAGS", "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH",
                 "CCC_OVERRIDE_OPTIONS", "DEPENDENCIES_OUTPUT", "COMPILER_PATH"):
        env.pop(name, None)
    return dict(env, SOURCE_DATE_EPOCH="946684800", LC_ALL="C", TZ="UTC")


def dependencies_of(cc, flags, units, jobs):
    def dependencies(group):
        dep = subprocess.check_output([cc, *flags, "-M", "-MT", "unit", *group], text=True, env=compiler_env())
        paths = set()
        lines = dep.replace("\\\n", "").splitlines()
        if len(lines) != len(group):
            raise ValueError("incomplete NDK dependency output")
        for line in lines:
            if not line.startswith("unit: "):
                raise ValueError("unexpected NDK dependency output")
            paths.update(map(Path, shlex.split(line[6:])))
        if not set(group) <= paths:
            raise ValueError("missing unit in NDK dependency output")
        return paths

    files = set()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for paths in pool.map(dependencies, (units[i:i+32] for i in range(0, len(units), 32))):
            files.update(paths)
    return files - set(units)


def build_key(cc, flags, units, jobs, *, portable=False):
    """Full paths for object reuse. The one-unit synthetic PGO probe can move."""
    files = {cc, cc.with_name("clang"), *units, *dependencies_of(cc, flags, units, jobs)}
    for flag in map(str, flags):
        if flag.startswith("-fprofile-use="):
            files.add(Path(flag.split("=", 1)[1]))
    name = (lambda p: Path(p).name) if portable else str
    return records.identity([list(map(name, flags)), sorted((name(p), digest(p)) for p in files)])


def verify_object(obj, objects):
    if objects.get(obj.name) != digest(obj):
        raise ValueError(f"baseline object changed: {obj.name}")


def build(lift, out, jobs, opt, *, local_registers=False, hot_registers=False, reuse=None, thinlto=False,
          pgo_generate=False, pgo_use=None, diagnostic=False):
    ce_toolchain.check_options(opt, thinlto, local_registers, hot_registers, diagnostic)
    if reuse is not None and not local_registers:
        raise ValueError("--reuse requires --local-registers")
    if pgo_use and reuse:
        raise ValueError("a local-register PGO build needs its own training profile, omit --reuse")
    if diagnostic and (pgo_generate or pgo_use):
        raise ValueError("diagnostic archives require PGO OFF")
    lift, out = lift.resolve(), out.resolve()
    if out.exists() or out.is_relative_to(ce.ROOT) or out.is_relative_to(lift):
        raise ValueError("choose a new output directory outside the clone and the lift")
    translation, addresses = generation.checked(lift)
    ce_toolchain.check_options(opt, thinlto, local_registers, hot_registers, diagnostic,
                               lowering=translation["lowering"])
    src = lift / "chunks"
    units = [src / name for name in (*generation.CHUNKS, generation.TABLE)]
    pgo.check_dispatch(addresses)
    compile_units(src, units, addresses, out, jobs, opt, local_registers, reuse,
                  thinlto, pgo_generate, pgo_use, hot_registers=hot_registers,
                  translation=translation, diagnostic=diagnostic)


def compile_units(src, units, addresses, out, jobs, opt, local_registers, reuse,
                  thinlto, pgo_generate, pgo_use, *, host_probe=False, hot_registers=False,
                  translation=None, diagnostic=False):
    if pgo_use and (reuse or pgo_generate):
        raise ValueError("PGO use requires a fresh build without instrumentation or reuse")
    tools = toolchain()
    cc = tools / ce_toolchain.CC
    scripts = ce_toolchain.scripts(local_registers, hot_registers) if translation else None
    out.mkdir(mode=0o700)
    replacements = {}
    if local_registers:
        import port_codegen
        replacements = port_codegen.prepare(src, out / "local", set(addresses))
        if hot_registers:
            import hot_stage
            hot_stage.prepare(src, out / "local", set(addresses), replacements)
    actual = [replacements.get(path, path) for path in units]
    common = compile_flags(src, opt, thinlto)

    def inputs(flags):
        rewritten = {path.name: digest(path) for path in replacements.values()}
        if translation is None:  # Standalone pgo_probe.py, never an APK input.
            return rewritten
        headers = ce_toolchain.header_names(dependencies_of(cc, flags, actual, jobs), src, tools)
        return ce_toolchain.recipe(translation, tools, opt, thinlto, local_registers, hot_registers,
                                   diagnostic, rewritten, headers)

    recipe = inputs(common)
    if translation and (scripts != recipe["scripts"] or ce_toolchain.portable_flags(common, src) != recipe["flags"]):
        raise ValueError("compiler flags or register transformations changed during staging")
    signature = records.identity(recipe) if translation else None
    if not translation and (pgo_generate or pgo_use):
        signature = build_key(cc, common, actual, jobs, portable=True)
    training = pgo.read(pgo_use) if pgo_use else None
    mode, profile_hash, pgo_flags = pgo.prepare(out, signature, pgo_generate, pgo_use,
                                               tool=tools / "llvm-profdata", host_probe=host_probe,
                                               probe=translation is None)
    if pgo_flags != pgo.flags(mode, out / "game.profdata"):
        raise ValueError("inconsistent profile flags")
    flags = common + pgo_flags
    print(f"CE -O{opt} ThinLTO={thinlto} PGO={mode} signature={signature}", flush=True)
    key = build_key(cc, flags, units, jobs)
    if reuse is not None:
        baseline = records.read(reuse / "baseline.json")
        records.validate(baseline, BASELINE, {"inputs", "objects", "archive_sha256"})
        if baseline["inputs"] != key or baseline["archive_sha256"] != digest(reuse / LIB):
            raise ValueError("baseline build inputs differ")
        if translation:
            base = pgo.archive_info(reuse / LIB, diagnostic=diagnostic)
            if base["mode"] != mode or base["lift"] != translation or base["recipe"]["local_registers"]:
                raise ValueError("unrelated baseline archive")

    def compile_unit(path):
        dest = out / (path.stem + ".o")
        if reuse is not None and path not in replacements:
            shutil.copyfile(reuse / dest.name, dest)
            verify_object(dest, baseline["objects"])
        else:
            # Clang keeps the input filename in ThinLTO IR even with -ffile-prefix-map.
            source = replacements.get(path, path)
            with (out / (path.stem + ".log")).open("wb") as log:
                subprocess.run([cc, *flags, "-c", source.name, "-o", dest], cwd=source.parent,
                               stderr=log, check=True, env=compiler_env())
        return dest, digest(dest)

    start = time.monotonic()
    objs = []
    objects = {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for obj, checksum in pool.map(compile_unit, units):
            objs.append(obj)
            objects[obj.name] = checksum
            if len(objs) % 16 == 0:
                print(f"{len(objs)}/{len(units)} objects at {time.monotonic()-start:.1f}s", flush=True)
    if reuse is not None:
        for path in replacements:
            verify_object(reuse / (path.stem + ".o"), baseline["objects"])
        if thinlto or pgo_generate:
            # Bitcode has no machine-code symbol sizes. Check this invariant on
            # a matching uninstrumented native build of just the edited units.
            with tempfile.TemporaryDirectory(dir=out) as control:
                before, after = Path(control) / "before", Path(control) / "after"
                def measure(path):
                    folder = before if path in replacements else after
                    subprocess.run([cc, *compile_flags(src, opt), "-c", path,
                                    "-o", folder / path.with_suffix(".o").name], check=True, env=compiler_env())

                before.mkdir()
                after.mkdir()
                with ThreadPoolExecutor(max_workers=jobs) as pool:
                    list(pool.map(measure, [*replacements, *replacements.values()]))
                port_codegen.compare(tools, before, after, replacements)
        else:
            port_codegen.compare(tools, reuse, out, replacements)
    if translation or mode == "USE":
        # Keep the original table object name for --reuse. Bind the archive
        # member itself to the recipe, including for uninstrumented bitcode.
        member = out / pgo.table_member(mode, signature, profile_hash)
        member.hardlink_to(objs[-1])
        objs[-1] = member
    lib, staged = out / LIB, out / ("." + LIB)
    subprocess.run([tools / "llvm-ar", "rcsD", staged, *objs], check=True)
    archive_hash = digest(staged)
    symbols = subprocess.check_output([tools / "llvm-nm", "-g", "--defined-only", staged], text=True)
    linked = sorted(re.findall(r" T L_([0-9A-F]{8})$", symbols, re.M))
    if linked != addresses:
        raise ValueError("ARM64 symbols must match the dispatch table exactly once")
    if translation:
        names = re.findall(r" \w (\S+)$", symbols, re.M)
        if not {"g_gta4_lifted_count", "g_gta4_lifted_funcs"} <= set(names):
            raise ValueError("missing dispatch table in CE archive")
        pgo.check_members([obj.name for obj in objs], names, (mode, signature, out / "game.profdata"))
    if (key != build_key(cc, flags, units, jobs) or inputs(flags) != recipe
            or records.hashes(out, objects) != objects or digest(staged) != archive_hash
            or (pgo_use and pgo.read(pgo_use) != training)):
        raise ValueError("archive inputs changed during compilation")
    pgo.record(staged, mode, signature, profile_hash, thinlto, opt, translation=translation,
               recipe=recipe, training=training)
    if translation:
        pgo.archive_info(staged, diagnostic=diagnostic)
        if generation.checked(src.parent) != (translation, addresses):
            raise ValueError("lift changed during compilation")
    if not local_registers:
        manifest = records.seal(schema=BASELINE, inputs=key, objects=objects, archive_sha256=archive_hash)
        records.publish(out / "baseline.json", records.encode(manifest))
    pgo.metadata(staged).replace(pgo.metadata(lib))
    staged.replace(lib)
    print(f"{len(linked)} functions, {len(objs)} objects, {lib.stat().st_size} bytes, "
          f"{time.monotonic()-start:.1f}s, {lib}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--lift", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=5)
    parser.add_argument("--opt", choices=["0", "1", "2", "3"], default="2")
    parser.add_argument("--thinlto", action="store_true", help="Emit LLVM ThinLTO bitcode for the game")
    parser.add_argument("--diagnostic", action="store_true", help="Mark a non-PGO diagnostic archive; allow experimental-fp")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--pgo-generate", action="store_true", help="Instrument CE for device training")
    profile.add_argument("--pgo-use", type=Path, help="Use a matching CE profile from pgo.py")
    parser.add_argument("--local-registers", action="store_true",
                        help="Use the measured Fold8 register allowlist on private copies (-O1 or -O2)")
    parser.add_argument("--hot-registers", action="store_true",
                        help="Also promote reviewed straight-line transfers from the Fold8 CPU profile")
    parser.add_argument("--reuse", type=Path, help="Reuse unchanged objects from a matching baseline directory")
    args = parser.parse_args()
    build(args.lift, args.out, args.jobs, args.opt, local_registers=args.local_registers, reuse=args.reuse,
          thinlto=args.thinlto, pgo_generate=args.pgo_generate, pgo_use=args.pgo_use,
          hot_registers=args.hot_registers, diagnostic=args.diagnostic)


if __name__ == "__main__":
    main()
