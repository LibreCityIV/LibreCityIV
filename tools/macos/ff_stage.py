"""Bind the historical project SDK to a private Mac lift, outside the source tree.

Run in a separate interpreter. Both projects have their own lift.py and ce.py.
Only the reviewed renderer is enabled. No plugin binaries or gameplay changes.
"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CHECKS = "5bc91314b1adf28eea0f07622c5adca62db7bfc31f3ca4bd83ee182fe06f2aa5"
BRIDGE = "9b3e244067b05483a4bc3db56462c4c3aedaa099be25d5404924f001e19644ed"
REV = "cad0970e2c82712d86c849974b62d078331ddd88"
BINDINGS = "af7b2a93f2cbb40f74ebd9c1946c666f9396c0b6526f76b7e91a88418958ebdc"


def pinned(directory, digest, python=False):
    files = sorted(p for p in directory.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                   and (not python or p.suffix == ".py"))
    data = "".join(f"{p.relative_to(directory)} {sha256(p.read_bytes()).hexdigest()}\n" for p in files)
    if any(p.is_symlink() for p in files) or sha256(data.encode()).hexdigest() != digest:
        raise ValueError(f"expected unmodified SDK6 source in {directory}")


def fingerprint(folder):
    digest = sha256()
    for path in sorted(folder.iterdir()):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"unverified FF input {path.name}")
        digest.update(path.name.encode("ascii")+b"\0"+sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def checked(out, key):
    if not isinstance(key, str) or len(key) != 64 or set(key) - set("0123456789abcdef"):
        raise ValueError("invalid FusionFix receipt")
    folder = out/("ff-"+key)
    if folder.is_symlink() or fingerprint(folder) != key:
        raise ValueError("modified FusionFix bindings")
    return folder


def stage(inputs, chunks, out, *, emissive=False):
    with tempfile.TemporaryDirectory(dir=out) as base:
        work = Path(base)/"fusion"
        extra = ["--ff-emissive"] if emissive else []
        subprocess.run([sys.executable, "-B", __file__, *inputs, chunks, work, *extra], check=True)
        key = fingerprint(work)
        dest = out/("ff-"+key)
        if not dest.exists():
            work.rename(dest)
        return checked(out, key), key


def prepare(sdk, source, game, chunks, output, *, emissive=False):
    if any(output.is_relative_to(p) for p in (sdk, source, game, chunks, Path(__file__).resolve().parents[2])):
        raise ValueError("use a new private output outside the checkout and all inputs")
    checks, bridge = sdk/"fold8/checks", sdk/"runtime/fusionfix"
    pinned(checks, CHECKS, True)
    pinned(bridge, BRIDGE)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from fold8.checks.iv_weather_clock import scene_weather

    sys.path.insert(0, str(checks))
    import ff_hooks
    import ff_night
    import ff_post

    if ff_hooks.REV != REV:
        raise ValueError("expected FusionFix 5.1.2")
    sdk_bind = ff_hooks.verify_patterns(source, game, chunks)
    # The same entry is provided by --mods for staged data and shaders. Never
    # register the same IMG twice on a shader-enabled run.
    images = [site for site in sdk_bind.sites if site.module == "imgloader"]
    if len(images) != 1 or len(sdk_bind.sites) != 47 or len(sdk_bind.references) != 17:
        raise ValueError("unexpected FusionFix binding set")
    sites = [site for site in sdk_bind.sites if site.module != "imgloader"]
    units, report = ff_hooks.stage(chunks, sites)
    if len(units) != 32 or len(report) != len(sites):
        raise ValueError("unexpected FusionFix CE translations")
    output.mkdir(mode=0o700)
    for name, data in units.items():
        (output/name).write_bytes(data)
    for p in sorted(bridge.iterdir()):
        if p.suffix in (".h", ".def") or p.name in (
                "ce_hooks.c", "commands.c", "settings.c", "lighting.c",
                "night.cpp", "weather.c", "shader_params.c"):
            shutil.copyfile(p, output/p.name)
    # Keep both clock paths in one immutable, fingerprinted translation.
    # The unmodified SDK stays outside the clone and is never edited.
    weather = scene_weather((bridge/"weather.c").read_bytes(), (bridge/"ce_hooks.c").read_bytes())
    (output/"weather.c").write_bytes(
        weather+b"\nint gta4_ff_scene_clock(void) { return ff_follow_scene; }\n")
    (output/"iv_ce_bindings.h").write_bytes(sdk_bind.header)
    ff_post.generate(source, output)
    ff_night.generate(source, output)
    (output/"bindings.json").write_text(json.dumps(dict(
        revision=REV, sdk=CHECKS, bridge=BRIDGE, sites=report, references=sdk_bind.references,
        shadow_writes=len(sdk_bind.writes)), indent=2, sort_keys=True))
    if sha256((output/"bindings.json").read_bytes()).hexdigest() != BINDINGS:
        raise ValueError("different FF owners, sites or callbacks in precise Mac lift")
    if emissive:
        from ff_emissive import prepare_emissive
        prepare_emissive(source, game, chunks, output)


if __name__ == "__main__":
    args = sys.argv[1:]
    extra = args[-1:] == ["--ff-emissive"]
    prepare(*(Path(p).resolve() for p in (args[:-1] if extra else args)), emissive=extra)
