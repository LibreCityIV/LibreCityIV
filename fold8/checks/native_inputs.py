"""Record the exact Android dependency set produced by one Fold8 build."""
import argparse
import os
from pathlib import Path
import platform
import subprocess

from android import HERE, ROOT, PREFIXES, require
import build_record as record
from build_record import digest as sha, encode as encoded, identity as digest

VARIANTS = ("game", "trace", "gpu-capture", "gpu-post")
SCHEMA = "fold8.native.v1"
MANIFEST = "fold8-native.json"
FIELDS = {"variant", "builder", "recipe", "tools", "inputs", "sdl_pkgconfig"}
SHARED = ("sdl2/lib/libSDL2.so", "dxvk/lib/libdxvk_d3d9.so", "openal-soft/lib/libopenal.so")
STATIC = tuple(f"ffmpeg/lib/libav{name}.a" for name in ("format", "codec", "util")) + (
    "ffmpeg/lib/libswresample.a", "ffmpeg/lib/libswscale.a", "zlib-ng/lib/libz.a")
DXVK = "dxvk/lib/libdxvk_d3d9.so"


def tree(path):
    files = {str(p.relative_to(path)): sha(p) for p in path.rglob("*")
             if p.is_file() and p.name != ".DS_Store"}
    require(files, f"Missing or empty native dependency: {path}")
    return digest(files)


def inputs(deps, *, include_dxvk=True):
    libs = {name: sha(deps / name) for name in SHARED + STATIC
            if include_dxvk or name != DXVK}
    headers = {}
    for folder in PREFIXES.values():
        if not include_dxvk and folder == "dxvk":
            continue
        subdir = {"DirectXMath": "Inc", "libadrenotools": ""}.get(folder, "include")
        headers[folder] = tree(deps / folder / subdir)
    return {"libraries": libs, "includes_and_sources": headers}


def recipe(builder, variant):
    require(variant in VARIANTS and builder in ("android_deps", "vk_draw_build")
            and (builder != "android_deps" or variant == "game"), "Unknown DXVK recipe")
    tools = ROOT / "tools/android"
    files = [HERE / "native_inputs.py", HERE / "build_record.py", HERE / "android_sources.txt",
             HERE / f"{builder}.sh",
             tools / "build_env.sh", tools / "meson_dxvk_arm64.txt",
             tools / "apply_dxvk_android_patch.py", tools / "fold8_clock.h",
             tools / "fold8_frame_event.h", tools / "fold8_frame_dxvk.h",
             tools / "fold8_rotation.py"]
    if builder == "android_deps":
        files += [tools / f"build_{x}.sh" for x in ("sdl2_dxvk", "openal_soft", "ffmpeg", "zlib_ng")]
        files += [tools / "stage_adrenotools.py", tools / "fold8-adrenotools.patch"]
    if variant == "trace":
        files += [HERE / x for x in ("vk_draw_patch.py", "vk_draw.h", "vk_draw.inc")]
    elif variant.startswith("gpu-"):
        files += [HERE / x for x in ("gpu_pass_patch.py", "gpu_pass_counts.h")]
        extra = (("gpu_shader_patch.py", "gpu_shader.h") if variant == "gpu-capture"
                 else ("gpu_shader_post.py", "gpu_shader_index.py", "gpu_shader.py"))
        files += [HERE / x for x in extra]
    return {str(p.relative_to(ROOT)): sha(p) for p in files}


def verify_dxvk(binary, variant="game"):
    for token in (b"Fold8 missing Vulkan hook", b"Fold8 requires Mesa Turnip",
                  b"Fold8 Android refresh", b"Fold8 texture budget", b"Fold8 display clock",
                  b"FoldRotate current=", b"Fold8 acquire v3", b"gta4_dxvk_window_api_v1",
                  b"gta4_android_acquire_window_v1", b"gta4_android_release_window_v1",
                  b"gta4_android_frame_v1"):
        require(token in binary, f"Rebuild DXVK with the Fold8 Android patch. Missing {token!r}")
    flags = (b"fold8_dxvk_marker" in binary, b"FOLD8_PASS_STATS" in binary,
             b"fold8_post_control" in binary, b"Fold8Shader" in binary)
    require(variant in VARIANTS and flags == (variant == "trace", variant.startswith("gpu-"),
            variant == "gpu-post", variant == "gpu-capture"), f"Wrong DXVK variant: expected {variant}")


def read_manifest(deps):
    path = deps / MANIFEST
    require(path.is_file(), f"Missing {path}. Rebuild with android_deps.sh from the pinned source cache.")
    return record.read(path)


def check_base(deps, base, tools):
    """A DXVK-only rebuild may reuse only the verified non-DXVK inputs from stage 1."""
    record.validate(base, SCHEMA, FIELDS)
    require(base["builder"] == "android_deps" and base["variant"] == "game",
            "Expected an android_deps.sh base build")
    require(all(tools.get(k) and base["tools"].get(k) == tools[k] for k in ("ndk", "compiler_sha256")),
            "Stage 1 NDK or compiler changed")
    # The new DXVK code is compiled below; its previous patch is irrelevant.
    dxvk_only = {"apply_dxvk_android_patch.py", "fold8_clock.h", "fold8_rotation.py",
                 "fold8_frame_event.h", "fold8_frame_dxvk.h", "meson_dxvk_arm64.txt"}
    for name, checksum in recipe("android_deps", "game").items():
        if Path(name).name not in dxvk_only:
            require(base["recipe"].get(name) == checksum, f"Stage 1 recipe changed: {name}")
    reused = inputs(deps, include_dxvk=False)
    require(all(base["inputs"][group].get(k) == value
                for group, files in reused.items() for k, value in files.items()),
            "Stage 1 libraries, headers or sources changed")
    require(base["sdl_pkgconfig"] == sdl_config(deps), "Stage 1 SDL2 settings changed")


def checked(deps, variant):
    data = read_manifest(deps)
    fields = FIELDS.copy()
    if data.get("builder") == "vk_draw_build":
        fields.add("base")
    if data.get("variant") == "gpu-post":
        fields.add("post")
    record.validate(data, SCHEMA, fields)
    require(data.get("variant") == variant and data.get("tools")
            and data.get("recipe") == recipe(data.get("builder"), variant),
            "DXVK variant or build recipe changed; rebuild native dependencies")
    require(data.get("inputs") == inputs(deps), "Native libraries, headers or sources changed")
    require(data["sdl_pkgconfig"] == sdl_config(deps), "SDL2 settings changed")
    if "base" in data:
        check_base(deps, data["base"], data["tools"])
    verify_dxvk((deps / DXVK).read_bytes(), variant)
    return data


def sdl_config(deps):
    # vk_draw_build.sh replaces the original installation prefix before use.
    lines = (deps / "sdl2/lib/pkgconfig/sdl2.pc").read_text().splitlines()
    return digest([line for line in lines if not line.startswith("prefix=")])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("begin", "finish"))
    cli.add_argument("out", type=Path)
    cli.add_argument("variant", choices=VARIANTS)
    cli.add_argument("--stage", type=Path, help="Reuse all dependencies except DXVK")
    cli.add_argument("--post", type=Path, nargs=3, metavar=("FXC", "DXBC", "SPIRV"))
    args = cli.parse_args()
    require(not args.out.resolve().is_relative_to(ROOT), "Private build directory required")
    builder = "vk_draw_build" if args.stage else "android_deps"
    ndk = Path(os.environ["ANDROID_NDK_HOME"])
    versions = {k: subprocess.check_output([k, "--version"], text=True).splitlines()[0]
                for k in ("meson", "ninja", "pkg-config", "glslangValidator")}
    if not args.stage:
        for cmd in ("cmake", "make"):
            versions[cmd] = subprocess.check_output([cmd, "--version"], text=True).splitlines()[0]
    versions["ndk"] = (ndk / "source.properties").read_text().strip()
    tag = platform.system().lower() + "-x86_64"
    versions["compiler_sha256"] = record.hashes(ndk / "toolchains/llvm/prebuilt" / tag / "bin",
                                               ("clang", "ld.lld", "llvm-ar"))
    data = {"schema": SCHEMA, "variant": args.variant, "builder": builder, "tools": versions,
            "recipe": recipe(builder, args.variant)}
    if args.stage:
        data["base"] = read_manifest(args.stage / "deps")
        check_base(args.stage / "deps", data["base"], versions)
    require(bool(args.post) == (args.variant == "gpu-post"), "Missing or unexpected GPU post inputs")
    if args.post:
        fxc, dxbc, spv = args.post
        data["post"] = {p.name: sha(p) for p in (fxc / "rage_postfx.fxc", dxbc / "dxbc_compiler",
                        dxbc / "dxbc_disasm", spv / "spirv-val", spv / "spirv-dis")}
    stamp = args.out / ".fold8-building.json"
    if args.action == "begin":
        with stamp.open("xb") as f:
            f.write(encoded(data))
        return
    require(stamp.read_bytes() == encoded(data), "Native inputs changed during build")
    deps = args.out / "deps"
    verify_dxvk((deps / DXVK).read_bytes(), args.variant)
    data["inputs"] = inputs(deps)
    data["sdl_pkgconfig"] = sdl_config(deps)
    if args.stage:
        check_base(deps, data["base"], versions)
    stamp.write_bytes(encoded(record.seal(**data)))
    stamp.replace(deps / MANIFEST)


if __name__ == "__main__":
    main()
