"""Offline workspace checks. Use --host for the isolated native probes."""
import argparse
import csv
import ctypes
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ROOT = PROJECT.parent


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def table(name):
    with (PROJECT / name).open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src, delimiter="\t" if name.endswith(".tsv") else ","))


def workspace():
    for audit in (["cleanroom_repo_audit.py"], ["boundaries.py", "--check-core"]):
        subprocess.run([sys.executable, "-B", ROOT / "tools/audit" / audit[0], *audit[1:]],
                       cwd=ROOT, check=True)
    links = 0
    for doc in [*ROOT.glob("*.md"), *PROJECT.rglob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            if link.startswith(("https://", "http://")):
                continue
            name, _, anchor = link.partition("#")
            target = (doc.parent / name).resolve() if name else doc
            require(target.is_relative_to(ROOT) and target.exists(), f"{doc.name}: {link}")
            if anchor:
                require(f'id="{anchor}"' in target.read_text(encoding="utf-8"),
                        f"Unknown section in {doc.name}: {link}")
            links += 1
    profiles = table("mods/profiles.tsv")
    changed = {r["key"] for r in profiles if r["ff1"] != r["ff2"]}
    require(changed == {"VolumetricFog", "SunShafts", "AmbientOcclusion", "Antialiasing"}
            and all(r["ff1"] == r["personal150"] for r in profiles), "Profile mismatch")
    archives = table("mods/archives.tsv")
    extra = [a for a in archives if a["path_class"] == "extra"]
    require(len(archives) == len({a["relative_path"] for a in archives}) == 46
            and len(extra) == 45 and sum(int(a["bytes_20261221"]) for a in extra) == 3904264192,
            "Incomplete archive inventory")
    require(len(table("mods/g5.tsv")) == 6, "G5 inventory mismatch")
    runs = table("graphics/pacing.csv")
    require(len(runs) == 40 and len({r["run"] for r in runs}) == 10
            and len({(r["run"], r["scene"]) for r in runs}) == 40, "Incomplete scene data")
    require(len(table("graphics/shadow.csv")) == 57, "Shadow reference mismatch")
    sources = (HERE / "android_sources.txt").read_bytes()
    fingerprint = hashlib.sha256(sources).hexdigest()
    require(len(sources.splitlines()) == 15 and
            f"android_sources.txt SHA-256: {fingerprint}" in
            (PROJECT / "evidence/android.txt").read_text(encoding="utf-8"),
            "Review Android dependency pins against the link evidence")
    print(f"PASS: {links} local links, profiles, archive inventory, reference scenes", flush=True)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover",
                    "-s", HERE, "-p", "*_test.py"], cwd=ROOT, check=True)


def call(args):
    return subprocess.check_output(args, cwd=HERE, text=True)


def check_alpha(tmp):
    for name in ("alpha_mesh", "alpha_scan", "alpha_draw", "alpha_track", "pack_sources", "pace", "shadow_span", "shadow_box", "shadow_meter"):
        call(["xcrun", "clang++", "-std=c++20", "-O1", "-fsanitize=address,undefined",
              "-fno-sanitize-recover=all", name + ".cpp", "-o", tmp / name])
        print(call([tmp / name]).strip(), flush=True)


def check_buffers(tmp):
    for source, signature in [("dxvk_backend.cpp", "HRESULT flush_dyn_slot_spans"),
                              ("dxvk_backend.cpp", "HRESULT flush_pending_dynamic_buffers"),
                              ("dxvk_backend.cpp", "void dyn_arena_flip"),
                              ("d3d9_shim.c", "void flush_dirty_float_bank")]:
        code = (ROOT / "runtime/d3d9_bridge" / source).read_text(encoding="utf-8")
        name = signature.split()[-1]
        start = code.index(f"static {signature}(")
        end = code.index("\n}", start) + 2
        (tmp / (name + ".inc")).write_text(code[start:end], encoding="utf-8")
    call(["clang++", "-std=c++20", "-O1", "-fsanitize=address,undefined",
          "-fno-sanitize-recover=all", "-I", tmp, "probe.cpp", "-o", tmp / "probe"])
    observed = call([tmp / "probe"])
    print(observed, end="")
    require("matches=20000" in observed, "Constant test failed")
    require("ordered and retried=10000" in observed, "Buffer regression test failed")


def check_peers(tmp):
    flags = ["-std=c11", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden", "-Wl,-dead_strip",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    for level in ("-O1", "-O2"):
        call(["clang", level, *flags, "peer_flags.c", "-o", tmp / "flags"])
        print(level, call([tmp / "flags"]).strip())
    for mode in ([], ["-DGTA4_USE_LOCAL_MEM=1"]):
        call(["clang", "-O2", *flags, *mode, "peer_round.c", "-o", tmp / "round"])
        print("local" if mode else "global", call([tmp / "round"]).strip())
    call(["clang", "-O1", *flags, "-DGTA4_CE_NAV_WAKE=1", "nav_wait.c", "-o", tmp / "navigation"])
    print(subprocess.check_output([tmp / "navigation"], text=True, timeout=15).strip())
    call(["clang", "-O1", *flags, "peer_wait.c", "-o", tmp / "wait"])
    print(subprocess.check_output([tmp / "wait"], text=True, timeout=15).strip())


def check_fold_runtime(tmp):
    flags = ["-O2", "-DGTA4_FOLD8_CE=1", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all"]
    call(["clang", "-std=c11", *flags, "-Werror=invalid-noreturn", "-I", ROOT / "runtime/core",
          ROOT / "tests/lifter_diff_test.c", "-o", tmp / "lift"])
    print(call([tmp / "lift"]).strip())
    call(["clang", "-std=c11", *flags, "-I", ROOT / "runtime/core",
          "roundps_probe.c", "-o", tmp / "mxcsr"])
    print(call([tmp / "mxcsr"]).strip())
    call(["clang", "-std=c11", *flags, "-fvisibility=hidden", "-Wl,-dead_strip",
          "stream_wait.c", "-o", tmp / "loader"])
    sample = subprocess.check_output([tmp / "loader"], text=True, timeout=30)
    require(len(list(csv.DictReader(sample.splitlines()))) == 120, "Missing loader samples")
    print("PASS: CE loader call sites, timeout and one-shot consumption")
    call(["clang", "-std=c11", *flags, "-D__ANDROID__", "-fvisibility=hidden", "-Wl,-dead_strip",
          "xinput_packet.c", "-o", tmp / "xinput"])
    print(call([tmp / "xinput"]).strip())
    runtime = ROOT / "runtime"
    call(["clang++", "-std=c++17", *flags, "-fvisibility=hidden", "-Wl,-dead_strip",
          "wave_mix.cpp", runtime / "native_overrides/rage_hash_math.cpp", "-o", tmp / "wave"])
    print(call([tmp / "wave"]).strip())
    call(["clang", "-O1", "-std=gnu11", "-D_DARWIN_C_SOURCE", "-DGTA4_FOLD8_CE=1",
          "-Wl,-dead_strip", "-fvisibility=hidden", "-fsanitize=undefined",
          "-fno-sanitize-recover=all", ROOT / "tests/win32_worker_shutdown_test.c",
          *[runtime / "core" / name for name in ("mem.c", "dispatch.c", "tls_seh.c")],
          runtime / "composition/training.c", runtime / "composition/guest_entry.c",
          *sorted((runtime / "win32").glob("*.c")), runtime / "vcomp/sched_rp6.c",
          "-o", tmp / "shutdown"])
    print(subprocess.check_output([tmp / "shutdown"], text=True, timeout=15).strip())
    call(["clang", "-std=c11", *flags, "-c", "adpf_threads.c", "-o", tmp / "sched.o"])
    call(["clang++", "-std=c++17", *flags, "-I", ROOT / "runtime/vcomp",
          "adpf.cpp", tmp / "sched.o", "-o", tmp / "adpf"])
    print(call([tmp / "adpf"]).strip())
    call(["clang++", "-std=c++17", *flags, "guest_stop.cpp",
          runtime / "composition/session.cpp", "-o", tmp / "guest-stop"])
    print(subprocess.check_output([tmp / "guest-stop"], text=True, timeout=15).strip())
    call(["clang++", "-std=c++17", *flags, "-DGTA4_ENABLE_SDL2=1", '-DGTA4_FOLD8_PGO_ID="test"',
          "session_resources.cpp", runtime / "composition/session.cpp",
          runtime / "composition/guest_runtime.cpp", "-o", tmp / "resources"])
    print(subprocess.check_output([tmp / "resources"], text=True, timeout=15).strip())


def check_stream(tmp):
    lib = tmp / "chunks.dylib"
    call(["clang", "-O2", "-dynamiclib", "stream-compat.c", "-lz", "-o", lib])
    test = ctypes.CDLL(str(lib)).test_chunks
    test.argtypes = [ctypes.c_void_p, ctypes.c_uint] * 2 + [
        ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_ulong)]
    raw = bytes(range(256)) * 2048
    packed = zlib.compress(raw)
    for i, o in [(4096, 65536), (1021, 4093), (65536, 4096)]:
        for valid, src in [(True, packed), (False, packed[:-1]), (False, packed + b"!"),
                           (False, packed[:-1] + bytes([packed[-1] ^ 1]))]:
            calls = ctypes.c_ulong()
            ok = test(src, len(src), raw, len(raw), i, o, ctypes.byref(calls))
            require(bool(ok) == valid and calls.value > 0, "Stream mismatch")
    print("PASS: synthetic zlib streams (3 valid, 9 invalid)")


def check_vulkan(tmp):
    roots = [Path(os.environ["VULKAN_HEADERS"])] if "VULKAN_HEADERS" in os.environ else []
    roots += sorted((Path.home() / "Library/Android/sdk/ndk").glob(
        "*/toolchains/llvm/prebuilt/*/sysroot/usr/include"), reverse=True)
    for root in roots:
        core = root / "vulkan/vulkan_core.h"
        if core.exists() and b"VkPhysicalDeviceMapMemoryPlacedPropertiesEXT" in core.read_bytes():
            break
    else:
        print("SKIP: Vulkan probe requires VULKAN_HEADERS with recent vulkan/ and vk_video/")
        return
    for name in ("vulkan", "vk_video"):
        (tmp / name).symlink_to((root / name).resolve(), target_is_directory=True)
    call(["clang", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
          "-I", tmp, "mock-caps.c", "-o", tmp / "caps"])
    print(call([tmp / "caps"]).splitlines()[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true", help="Run native checks on macOS")
    opt = parser.parse_args()
    workspace()
    if opt.host:
        require(sys.platform == "darwin", "--host requires macOS and Apple Clang")
        subprocess.run([sys.executable, "-B", HERE / "profiles_host.py"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "batch.py"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "batch_draw.py"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "shadow_check.py"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "shadow_timer.py"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "submit.py"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "present_test.py", "--sanitize"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-B", HERE / "mesa_loader.py"], cwd=ROOT, check=True)
        with tempfile.TemporaryDirectory(prefix="fold8-qa-") as work:
            for check in (check_stream, check_vulkan, check_buffers, check_alpha, check_peers, check_fold_runtime):
                check(Path(work))
