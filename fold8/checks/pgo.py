"""Merge complete Fold8 CE training runs with the NDK used to build the game."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

import build_record as records
from build_record import digest
import ce
import ce_toolchain
import lift

ARCHIVE = "fold8.archive.v1"
PROBE = "fold8.probe.v1"
PROFILE = "fold8.profile.v1"
RAW_MAGIC = b"\x81rforpl\xff"  # LLVM InstrProfData.inc: INSTR_PROF_RAW_MAGIC_64, little-endian
BASE_FIELDS = {"mode", "signature", "profile_sha256", "thinlto", "opt", "sha256"}
FIELDS = {
    ARCHIVE: BASE_FIELDS | {"lift", "recipe", "pgo_flags", "training"},
    PROBE: BASE_FIELDS,
    PROFILE: {"signature", "archive", "archive_manifest_sha256", "apk_sha256", "build_id",
              "runs", "sha256", "probe"},
}


def check_dispatch(addresses):
    """SHA-256 of the sorted CE table VAs, one uppercase hex word per line, no final LF."""
    expected = "c72a068a8cc3c1bb6abca5db2749e1b9155ee0f6a025cd68c5f1144dac510ba4"
    if hashlib.sha256("\n".join(addresses).encode("ascii")).hexdigest() != expected:
        raise ValueError("expected the 47333 reviewed Fold8 CE dispatch addresses")


def use_member(signature, profile_sha256):
    # USE and OFF expose identical LLVM symbols. Preserve the profile identity
    # in the existing table member's name, including for ThinLTO bitcode.
    return f"fold8-use-{signature}-{profile_sha256}.o"


def table_member(mode, signature, profile_sha256):
    if mode == "USE":
        return use_member(signature, profile_sha256)
    return f"fold8-{mode.lower()}-{signature}.o"


def check_members(members, symbols, config):
    mode, key, profile = config
    expected = [use_member(key, digest(Path(profile)))] if mode == "USE" else []
    if [m for m in members if m.startswith("fold8-use-")] != expected:
        raise ValueError("PGO USE archive, manifest and profile differ")
    marked = [m for m in members if m.startswith(("fold8-gen-", "fold8-off-"))]
    if marked and (not key or marked != [table_member(mode, key, None)]):
        raise ValueError("archive member and build signature differ")
    if symbols.count("__llvm_profile_raw_version") != (len(members) if mode == "GEN" else 0):
        raise ValueError("CE instrumentation does not match the archive manifest")


def metadata(path):
    return path.with_suffix(path.suffix + ".json")


def read(path):
    info = records.read(metadata(path))
    if "schema" in info:
        schema = info["schema"]
        if not isinstance(schema, str) or schema not in FIELDS:
            raise ValueError(f"unknown build record for {path.name}")
        records.validate(info, schema, FIELDS[schema])
    if info.get("sha256") != digest(path):
        raise ValueError(f"{path.name} changed after its manifest was written")
    return info


def write(path, **fields):
    fields["sha256"] = digest(path)
    metadata(path).write_bytes(records.encode(records.seal(**fields) if "schema" in fields else fields))


def check_profile(info, signature, *, probe=False, host_probe=False):
    if not isinstance(info, dict) or info.get("signature") != signature or not info.get("runs"):
        raise ValueError("unrelated training profile, regenerate with matching sources, NDK and flags")
    build_id = info.get("build_id")
    host = probe and host_probe and build_id is None
    if not host and (not isinstance(build_id, str) or not re.fullmatch("(?:[0-9a-f]{2})+", build_id)):
        raise ValueError("missing training APK build ID, merge again with the matching APK")
    records.validate(info, PROFILE, FIELDS[PROFILE])
    runs = info["runs"]
    if (info["probe"] is not probe or not isinstance(runs, dict)
            or not all(records.is_digest(info[k]) for k in ("signature", "archive", "archive_manifest_sha256", "sha256"))
            or (info["apk_sha256"] is not None if host else not records.is_digest(info["apk_sha256"]))
            or not all(re.fullmatch(rf"ce-{signature}-[0-9]+-[0-9]+\.profraw", name)
                       and records.is_digest(value) for name, value in runs.items())
            or len(set(runs.values())) != len(runs)):
        raise ValueError("invalid training profile provenance")


def flags(mode, profile="game.profdata"):
    if mode == "USE":
        # NDK 28.2 reports IR counter and indirect-call mismatches via the backend.
        return [f"-fprofile-use={profile}", "-Werror=profile-instr-out-of-date", "-Werror=backend-plugin"]
    if mode == "GEN":
        return ["-fprofile-generate", "-fprofile-update=atomic"]
    return []


def prepare(out, signature, generate, profile, *, tool=None, host_probe=False, probe=False):
    if generate and profile:
        raise ValueError("cannot combine PGO generate and use")
    if profile:
        info = read(profile)
        check_profile(info, signature, probe=probe, host_probe=host_probe)
        # Carry the exact linker input beside the archive, independent of the original path.
        dest = out / "game.profdata"
        shutil.copyfile(profile, dest)
        if digest(dest) != info["sha256"]:
            raise ValueError("profile changed while copying")
        if tool:
            check_run(tool, dest, info["build_id"])
        return "USE", info["sha256"], flags("USE", dest)
    if generate:
        return "GEN", None, flags("GEN")
    return "OFF", None, []


def record(lib, mode, signature, profile_hash, thinlto, opt, *, translation=None, recipe=None, training=None):
    if mode == "USE" and digest(lib.parent / "game.profdata") != profile_hash:
        raise ValueError("training profile changed during compilation")
    fields = dict(mode=mode, signature=signature, profile_sha256=profile_hash, thinlto=thinlto, opt=opt)
    if translation is None:
        write(lib, schema=PROBE, **fields)
    else:
        write(lib, schema=ARCHIVE, **fields, lift=translation, recipe=recipe,
              pgo_flags=flags(mode), training=training)


def _config(lib, info):
    if not BASE_FIELDS <= info.keys():
        raise ValueError("incomplete CE archive settings")
    mode = info["mode"]
    signature = info["signature"]
    needs_key = mode != "OFF" or info.get("schema") == ARCHIVE
    if (mode not in ("OFF", "GEN", "USE") or type(info["thinlto"]) is not bool
            or info["opt"] not in ("0", "1", "2", "3")
            or (not records.is_digest(signature) if needs_key else signature not in (None, ""))
            or (mode != "USE" and info["profile_sha256"] is not None)):
        raise ValueError("invalid CE archive PGO settings")
    profile = ""
    if mode == "USE":
        profile = lib.parent / "game.profdata"
        if profile.is_symlink() or not profile.is_file() or digest(profile) != info["profile_sha256"]:
            raise ValueError("profile differs from archive training input")
    return mode, signature or "", str(profile)


def config(lib):
    """Linker arguments, also for historical controls and the isolated PGO probes."""
    if not lib or not metadata(lib).exists():
        return "OFF", "", ""
    return _config(lib, read(lib))


def archive_info(lib, *, legacy=False, diagnostic=False) -> dict:
    """Recheck a self-contained archive record against this clone, NDK and profile."""
    lib = Path(lib)
    if not lib.is_file():
        raise ValueError("missing CE archive")
    if not metadata(lib).exists() and not metadata(lib).is_symlink():
        if not legacy:
            raise ValueError("missing archive manifest; use --legacy-archive only for a separate control")
        return dict(legacy=True, mode="OFF", sha256=digest(lib), manifest_sha256=None)
    info = read(lib)
    mode, signature, profile = _config(lib, info)
    if mode == "GEN" and (legacy or diagnostic):
        raise ValueError("training requires a current, non-diagnostic archive")
    if legacy:
        if info.keys() != BASE_FIELDS:
            raise ValueError("expected a historical control archive")
        return dict(info, legacy=True, manifest_sha256=digest(metadata(lib)))
    if info.get("schema") != ARCHIVE:
        raise ValueError("expected a current Fold8 CE archive manifest")
    translation, recipe = info["lift"], info["recipe"]
    lift.validate(translation)
    if (not isinstance(recipe, dict) or signature != records.identity(recipe)
            or not isinstance(recipe.get("headers"), dict)
            or not {"diagnostic", "local_registers", "hot_registers", "rewritten"} <= recipe.keys()):
        raise ValueError("incomplete archive recipe or wrong input signature")
    if recipe["diagnostic"] and (not diagnostic or mode != "OFF"):
        raise ValueError("diagnostic archive requires --diagnostic and PGO OFF")
    tools = ce_toolchain.toolchain()
    expected = ce_toolchain.recipe(translation, tools, info["opt"], info["thinlto"],
                                   recipe["local_registers"], recipe["hot_registers"], recipe["diagnostic"],
                                   recipe["rewritten"], recipe["headers"])
    if recipe != expected or info["pgo_flags"] != flags(mode):
        raise ValueError("archive inputs, compiler, headers or flags changed")
    training = info["training"]
    if mode == "USE":
        check_profile(training, signature)
        if training["sha256"] != info["profile_sha256"]:
            raise ValueError("training profile digest differs from archive")
        check_run(tools / "llvm-profdata", Path(profile), training["build_id"])
    elif training is not None:
        raise ValueError("unexpected training inputs for GEN/OFF")
    members = subprocess.check_output([tools / "llvm-ar", "t", lib], text=True).splitlines()
    table = table_member(mode, signature, info["profile_sha256"])
    if members != [*(Path(name).with_suffix(".o").name for name in lift.CHUNKS), table]:
        raise ValueError("archive members do not match CE inputs or profile")
    return dict(info, legacy=False, manifest_sha256=records.identity(info))


def training_build_id(readelf, apk, signature):
    """Tie the lifted input signature to the actual stripped training DSO."""
    with zipfile.ZipFile(apk) as package:
        name = "lib/arm64-v8a/libgta4recomp.so"
        if package.namelist().count(name) != 1:
            raise ValueError("expected exactly one training library")
        binary = package.read(name)
    if signature.encode("ascii") not in binary:
        raise ValueError("training APK and archive signatures differ")
    notes = subprocess.check_output([readelf, "-WSn", "-"], input=binary).decode()
    ids = re.findall(r"^\s*Build ID: ([0-9a-f]+)$", notes, re.M)
    if len(ids) != 1 or "__llvm_prf_cnts" not in notes:
        raise ValueError("expected an instrumented training APK with one ELF build ID")
    return ids[0]


def check_run(tool, path, build_id=None):
    text = subprocess.check_output([tool, "show", "--counts", "--binary-ids",
                                    "--function=L_0178922B", path], text=True)
    entry = re.search(r"^  L_0178922B:\n(?:    .*\n)*?    Block counts: \[([^\]]+)\]", text, re.M)
    if ("Instrumentation level: IR" not in text or not entry
            or not re.fullmatch(r"[0-9]+(?:,\s*[0-9]+)*", entry[1].strip())
            or not any(int(n) > 0 for n in entry[1].split(","))):
        raise ValueError(f"missing active CE entry point in {path.name}")
    if build_id and text.partition("Binary IDs:")[2].split() != [build_id]:
        raise ValueError(f"training APK build ID mismatch in {path.name}")


def merge(tool, archive, out, raw, *, apk):
    before = read(archive)
    mode, key, _ = _config(archive, before)
    if mode != "GEN":
        raise ValueError("expected the training archive")
    probe = before.get("schema") == PROBE
    if not probe:
        checked = archive_info(archive)
        if (not apk or checked["manifest_sha256"] != records.identity(before)
                or digest(tool) != checked["recipe"]["compiler"]["llvm-profdata"]
                or digest(tool.with_name("llvm-readelf")) != checked["recipe"]["compiler"]["llvm-readelf"]):
            raise ValueError("expected the matching training archive, APK and NDK")
    if out.resolve().is_relative_to(ce.ROOT) or out.exists() or metadata(out).exists():
        raise ValueError("choose a new profile outside the clone")
    if not raw or len({p.resolve() for p in raw}) != len(raw):
        raise ValueError("expected distinct training runs")
    # Only the synthetic Mach-O probe lacks an Android training package.
    apk_hash = digest(apk) if apk else None
    build_id = training_build_id(tool.with_name("llvm-readelf"), apk, key) if apk else None
    raw = sorted(raw, key=lambda path: path.name)
    runs = {}
    for path in raw:
        if not re.fullmatch(rf"ce-{key}-[0-9]+-[0-9]+\.profraw", path.name) or path.name in runs:
            raise ValueError(f"wrong build or duplicate training run: {path.name}")
        checksum = digest(path)
        # llvm-profdata also accepts indexed profiles, which can count a run twice.
        with path.open("rb") as stream:
            if stream.read(len(RAW_MAGIC)) != RAW_MAGIC:
                raise ValueError(f"expected a 64-bit little-endian LLVM raw profile: {path.name}")
        if checksum in runs.values():
            raise ValueError(f"duplicate training data: {path.name}")
        runs[path.name] = checksum
        check_run(tool, path, build_id)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        merged = Path(tmp) / "game.profdata"
        subprocess.run([tool, "merge", "--failure-mode=any", "--num-threads=1", "-o", merged, *raw], check=True)
        merged_hash = digest(merged)
        check_run(tool, merged, build_id)
        if (runs != {p.name: digest(p) for p in raw} or digest(merged) != merged_hash
                or (apk and digest(apk) != apk_hash)):
            raise ValueError("training files changed during merge")
        if read(archive) != before or (not probe and archive_info(archive) != checked):
            raise ValueError("training archive changed during merge")
        write(merged, schema=PROFILE, signature=key, archive=before["sha256"],
              archive_manifest_sha256=records.identity(before), apk_sha256=apk_hash,
              build_id=build_id, runs=runs, probe=probe)
        check_profile(read(merged), key, probe=probe, host_probe=not apk)
        # Another merge can finish after the initial existence check. Publish
        # only complete files on the same filesystem, without replacing either.
        out.hardlink_to(merged)
        try:
            metadata(out).hardlink_to(metadata(merged))
        except OSError:
            if out.samefile(merged):
                out.unlink()
            raise
    print(f"{len(raw)} runs, SHA-256 {digest(out)}, {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path, help="Instrumented libgta4lifted.a")
    parser.add_argument("--apk", required=True, type=Path, help="Exact fold8-ce-gen.apk that collected these runs")
    parser.add_argument("--out", required=True, type=Path, help="New .profdata file outside the clone")
    parser.add_argument("raw", nargs="+", type=Path, help="Private CE .profraw files")
    args = parser.parse_args()
    merge(ce_toolchain.toolchain() / "llvm-profdata", args.archive, args.out, args.raw, apk=args.apk)
