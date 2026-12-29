"""Run two synthetic host sessions, merge and link Android PGO archives without a device."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

import archive
import ce
import pgo

CORE = ce.ROOT / "runtime/core"
COMPOSITION = ce.ROOT / "runtime/composition"

GAME = """#include "cpu.h"
void L_0178922B(CPU *p) { p->eax++; }
"""
HOST = """#include "cpu.h"
#include "training.h"
#include <setjmp.h>
extern void L_0178922B(CPU *p);
static jmp_buf guest_exit;
int main(int argc, char **argv) {
    static CPU cpu;
    if (argc != 2 || gta4_pgo_begin("relative") == 0 || gta4_pgo_finish() == 0) return 2;
    if (gta4_pgo_begin(argv[1]) != 0) return 3;
    if (gta4_pgo_finish() == 0) return 4;  /* No counters, even though a raw header has bytes. */
    for (unsigned n = 1; n <= 2; ++n) {
        if (gta4_pgo_begin(argv[1]) != 0) return 5;
        if (setjmp(guest_exit) == 0) {
            for (unsigned i = 0; i < n; ++i) L_0178922B(&cpu);
            if (gta4_pgo_begin(argv[1]) == 0) return 6;  /* Must not reset this run. */
            gta4_pgo_flush_profile();  /* Legacy ExitProcess hook. */
            longjmp(guest_exit, 1);
        }
        if (gta4_pgo_finish() != 0 || gta4_pgo_finish() == 0) return 7;
        if (n == 1) {
            if (gta4_pgo_begin(argv[1]) != 0) return 8;
            L_0178922B(&cpu);  /* Abandoned run, skipped by JNI. */
            gta4_pgo_cancel();
            if (gta4_pgo_finish() == 0) return 9;
        }
    }
    return cpu.eax == 4 ? 0 : 1;
}
"""


def run(*args, **opts):
    subprocess.run(args, check=True, **opts)


def probe(root, tools, thin, android_profile=False):
    root.mkdir()
    game = root / "mini.c"
    game.write_text(GAME)
    host = root / "host.c"
    host.write_text(HOST)
    train, use = root / "train", root / "use"

    def compile_game(out, profile=None, *, instrument=False):
        archive.compile_units(root, [game], ["0178922B"], out, 1, "2", local_registers=False,
                              reuse=None, thinlto=thin, pgo_generate=instrument, pgo_use=profile,
                              host_probe=not android_profile)
        lib = out / "libgta4lifted.a"
        members = subprocess.check_output([tools / "llvm-ar", "t", lib], text=True).splitlines()
        symbols = subprocess.check_output([tools / "llvm-nm", "-g", "-j", "--defined-only", lib],
                                          text=True).splitlines()
        pgo.check_members(members, symbols, pgo.config(lib))
        return lib

    training = compile_game(train, instrument=True)
    _, key, _ = pgo.config(training)
    define = f'-DGTA4_FOLD8_PGO_ID="{key}"'
    flags = ["-O2", "-fvisibility=hidden", "-I", CORE, "-I", COMPOSITION, define]
    run("clang", *flags, "-fprofile-generate", "-fprofile-update=atomic", "-c", game, "-o", root / "game.o")
    run("clang", *flags, "-c", COMPOSITION / "training.c", "-o", root / "training.o")
    run("clang", *flags, "-c", host, "-o", root / "host.o")
    run("clang", "-fprofile-generate", root / "host.o", root / "training.o",
        root / "game.o", "-o", root / "host")
    run(root / "host", root, cwd=root,
        env={**os.environ, "LLVM_PROFILE_FILE": str(root / "unused-%p.profraw")})
    runs = sorted(root.glob("ce-*.profraw"))
    if len(runs) != 2 or list(root.glob("ce-*.part")) or list(root.glob("unused-*.profraw")):
        raise ValueError("expected two complete independent profiles")
    tool = tools / "llvm-profdata"
    profile = root / "game.profdata"
    pgo.merge(tool, training, profile, runs, apk=None)
    for count, path in enumerate([*runs, profile], 1):
        output = subprocess.check_output([tool, "show", "--counts", "--function=L_0178922B", path], text=True)
        if f"Block counts: [{count}]" not in output:
            raise ValueError(output)
    cc = tools / "aarch64-linux-android29-clang"
    # IR PGO can discard the counters for a changed function, warn and still
    # emit a usable object. Require the compiler itself to stop in that case.
    changed = root / "changed.c"
    changed.write_text(GAME.replace("p->eax++;", "if (p->eax) *(volatile unsigned *)&p->eax = 2;"))
    result = subprocess.run([cc, *flags, *pgo.flags("USE", profile), "-c", changed,
                             "-o", root / "changed.o"], capture_output=True, text=True)
    if not result.returncode or "hash mismatch" not in result.stderr:
        raise ValueError(f"expected profile mismatch to block compilation: {result.stderr}")
    # Match the APK: the profile owner participates in ThinLTO but is never instrumented.
    run(cc, *flags, "-fPIC", "-ffunction-sections", "-flto=thin", "-DGTA4_FOLD8_CE=1",
        "-c", COMPOSITION / "training.c", "-o", root / "android-training.o")
    artifacts = {}
    for expected in ("OFF", "GEN", "USE"):
        if expected == "OFF":
            lib = compile_game(root / "plain")
        else:
            lib = training if expected == "GEN" else compile_game(use, profile)
        mode, _, data = pgo.config(lib)
        if expected != mode:
            raise ValueError(f"expected {expected}, got {mode}")
        target = root / f"{mode}.so"
        extra = (["-fprofile-generate", root / "android-training.o",
                  "-Wl,-u,gta4_pgo_begin,-u,gta4_pgo_finish,-u,gta4_pgo_cancel"]
                 if mode == "GEN" else [f"-fprofile-use={data}"] if mode == "USE" else [])
        if android_profile and mode == "GEN":
            extra += ["-Wl,--build-id=sha1,-u,__llvm_profile_write_buffer,-u,__llvm_profile_get_size_for_buffer"]
        run(cc, "-fPIC", "-fvisibility=hidden", "-O2",
            "-ffunction-sections", "-flto=thin", "-shared", "-Wl,--no-undefined,--gc-sections,-u,L_0178922B",
            *extra, lib, "-o", target)
        elf = subprocess.check_output([tools / "llvm-readelf", "-SW", target], text=True)
        counts = re.findall(r"__llvm_prf_cnts\s+PROGBITS\s+\w+\s+\w+\s+(\w+)", elf)
        if [int(size, 16) for size in counts] != ([8] if mode == "GEN" else []):
            raise ValueError(f"{mode}: unexpected ELF training sections")
        for path in (lib, pgo.metadata(lib), target):
            artifacts[str(path.relative_to(root))] = pgo.digest(path)
        if android_profile and mode == "GEN":
            import pgo_elf
            profile = pgo_elf.check(root, tools, training, target)
            for path in (profile, pgo.metadata(profile)):
                artifacts[path.name] = pgo.digest(path)
    print(f"PASS: game ThinLTO={thin}, host 1 + 2 = 3, Android OFF, GEN and USE linked")
    return artifacts


def check_local(chunks, root):
    # Compile the files containing audited leaves plus a single unchanged control.
    import port_codegen
    selected = port_codegen.locate_leaves(chunks.glob("gta4_chunk_*.c"))
    paths = sorted(set(selected.values()))
    paths.append(min((p for p in chunks.glob("gta4_chunk_*.c") if p not in paths),
                     key=lambda p: p.stat().st_size))
    vas = sorted(va for p in paths for va in re.findall(r"^void L_([0-9A-F]{8})\(", p.read_text(), re.M))
    for local in (False, True):
        archive.compile_units(chunks, paths, vas, root / ("local" if local else "base"), 2, "2",
                              local_registers=local, reuse=root / "base" if local else None,
                              thinlto=True, pgo_generate=False, pgo_use=None)
    if (root / "local" / paths[-1].with_suffix(".log").name).exists():
        raise ValueError("unchanged control was recompiled")
    print(f"PASS: -O2 --thinlto --local-registers --reuse, {len(selected)} leaves")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, help="Also test selected files of a trusted Fold8 lift")
    parser.add_argument("--android-profile", action="store_true",
                        help="Also run NDK profiling in Unicorn (requires unicorn and pyelftools)")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        for enabled in (False, True):
            name = f"thin-{enabled}"
            first = probe(Path(work) / name, archive.toolchain(), enabled, args.android_profile)
            if args.android_profile:
                # Exercise a separate build root, including the compiler-rt
                # writer, the training ZIP identity and the final USE link.
                with tempfile.TemporaryDirectory() as repeat:
                    second = probe(Path(repeat) / name, archive.toolchain(), enabled, True)
                if first != second:
                    changed = sorted(k for k in first.keys() | second.keys() if first.get(k) != second.get(k))
                    raise ValueError(f"non-reproducible {name} outputs: {changed}")
                print(f"PASS: {len(first)} identical Android outputs across two roots, ThinLTO={enabled}")
        if args.chunks:
            check_local(args.chunks.resolve(), Path(work))
