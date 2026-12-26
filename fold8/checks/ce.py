"""Read-only CE fingerprint and comparison with the published relative addresses."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools.asset_check.verify_gta4_assets import verify_gtaiv_exe

CE_SHA256 = "9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e"
CE_SIZE = 17_425_752
CE_VERSION = "1.2.0.59"
ANALYSIS = ROOT / "analysis"


def check_contract():
    """Keep the independent PE checks, the native layout and the APK in sync."""
    spec = json.loads((HERE.parent / "ce.json").read_bytes())
    if (spec["abi"], spec["version"], spec["size"], spec["sha256"]) != (
            1, CE_VERSION, CE_SIZE, CE_SHA256):
        raise ValueError("CE input or guest ABI differs from fold8/ce.json")
    core = ROOT / "runtime/core"
    header = (core / "fold8_ce.h").read_text() + "\n" + (core / "mem.h").read_text()
    # The first size and upper bound in mem.h are inside GTA4_FOLD8_CE.
    def constant(key):
        match = re.search(rf"^#define\s+{key}\s+(0x[\da-fA-F]+|\d+)u\b", header, re.M)
        if not match:
            raise ValueError(f"Missing CE constant {key}")
        return int(match[1], 0)
    values = {k: int(spec[k], 16) for k in
              ("disk_base", "image_base", "image_size", "image_max_end", "entry_rva")}
    if (constant("CE_FILE_SIZE") != spec["size"] or constant("CE_DISK_BASE") != values["disk_base"]
            or any(constant("GTA4_" + k.upper()) != values[k] for k in
                   ("image_base", "image_size", "image_max_end"))
            or constant("GTA4_ENTRY_POINT_RVA") != values["entry_rva"]
            or constant("GTA4_ENTRY_POINT_VA") != values["image_base"] + values["entry_rva"]):
        raise ValueError("C layout differs from fold8/ce.json")
    layout = (HERE.parent / "evidence/layout.txt").read_text()
    expected = f"file bytes {CE_SIZE} mapped size {values['image_size']} base {values['disk_base']:#x}"
    main = ROOT / "android/app/src/main"
    kotlin = (main / "java/com/gta4recomp/Fold8Ce.kt").read_text()
    jni = (main / "cpp/jni_bridge.cpp").read_text()
    if (expected not in layout or CE_SHA256 not in layout
            or f'const val SHA256 = "{CE_SHA256}"' not in kotlin
            or f"const val SIZE = {CE_SIZE}" not in kotlin.replace("_", "")
            or f"GetArrayLength(jVerifiedExe) != {CE_SIZE}" not in jni):
        raise ValueError("CE evidence, Kotlin or JNI fingerprint differs from fold8/ce.json")
    return spec


def versions(resources: bytes) -> tuple[str, str]:
    # The pinned .rsrc has one DWORD-aligned VS_VERSIONINFO with a fixed binary value.
    key = "VS_VERSION_INFO\0".encode("utf-16le")
    start = resources.find(key) - 6
    if start < 0 or start % 4 or resources.count(key) != 1:
        raise ValueError("missing or ambiguous version resource")
    length, size, kind = struct.unpack_from("<3H", resources, start)
    if kind or size != 52 or length < 40 + size or start + length > len(resources):
        raise ValueError("invalid version resource")
    signature, _, fms, fls, pms, pls = struct.unpack_from("<6I", resources, start + 40)
    if signature != 0xFEEF04BD:
        raise ValueError("invalid VS_FIXEDFILEINFO signature")

    def format_version(ms, ls):
        return f"{ms >> 16}.{ms & 65535}.{ls >> 16}.{ls & 65535}"

    return format_version(fms, fls), format_version(pms, pls)


def match_slots(section, rva, targets, delta):
    """Compare one table at its relative position, including repeated targets."""
    section_rva, content = section
    offset = rva - section_rva
    if offset < 0 or offset + 4 * len(targets) > len(content):
        raise ValueError(f"table outside section at RVA {rva:#x}")
    for i, target in enumerate(targets):
        actual, = struct.unpack_from("<I", content, offset + 4 * i)
        if actual != int(target, 16) + delta:
            raise ValueError(f"target mismatch at RVA {rva + 4 * i:#x}")
    return len(targets)


def compare_layout(data: bytes) -> dict:
    # Parse only after the caller has checked the exact CE digest.
    pe, = struct.unpack_from("<I", data, 60)
    opt = pe + 24
    count, = struct.unpack_from("<H", data, pe + 6)
    size, = struct.unpack_from("<H", data, pe + 20)
    entry, _, _, base = struct.unpack_from("<4I", data, opt + 16)
    sections = {}
    for i in range(count):
        name, virtual, rva, raw, start = struct.unpack_from("<8s4I", data, opt + size + 40 * i)
        sections[name.rstrip(b"\0")] = (rva, memoryview(data)[start:start + min(virtual, raw)])

    file_version, product_version = versions(bytes(sections[b".rsrc"][1]))
    if (file_version, product_version) != (CE_VERSION, CE_VERSION):
        raise ValueError("unexpected file or product version")

    def load(name):
        return json.loads((ANALYSIS / name).read_text(encoding="utf-8"))

    summary = load("gta4_cfg_summary.json")
    reference = int(summary["pe_image_base"], 16)
    text_rva, text = sections[b".text"]
    if (reference + text_rva != int(summary["text_start_va"], 16)
            or reference + text_rva + len(text) != int(summary["text_end_va"], 16)
            or reference + entry != int(summary["crt_entry_va"], 16)):
        raise ValueError(".text or entry RVA differs from published metadata")

    methods = jumps = 0
    delta = base - reference
    for table in load("rtti_seeds.json")["vtables"]:
        rva = int(table["vtable_va"], 16) - reference
        match_slots(sections[b".rdata"], rva - 4, [table["col_va"]], delta)
        methods += match_slots(sections[b".rdata"], rva, table["methods"], delta)
    for table in load("GTAIV_jumptables.json").values():
        rva = int(table["table"], 16) - reference
        jumps += match_slots(sections[b".text"], rva, table["targets"], delta)
    if (methods, jumps) != (42_780, 22_252):
        raise ValueError("incomplete published tables")
    return dict(file_version=file_version, product_version=product_version,
                entry_rva=hex(entry), text_size=len(text), method_slots=methods,
                switch_slots=jumps, reference_base=hex(reference), va_delta=delta)


def loader_probe(header: bytes) -> str:
    """Check for the known refusal and verify the guard with a positive control."""
    with tempfile.TemporaryDirectory(prefix="fold8-pe-") as tmp:
        exe = Path(tmp) / "probe"
        core = ROOT / "runtime/core"
        subprocess.run(["clang", "-std=c11", "-O1", "-Wall", "-Werror", "-I", core,
                        HERE / "ce_loader.c", core / "pe_loader.c", "-o", exe], check=True)

        def run(buf):
            return subprocess.run([exe], input=buf, capture_output=True, check=True)

        actual = run(header)
        error = actual.stderr.decode().strip()
        if (actual.stdout != b"rc=-1 commit=0\n"
                or error != "[pe_loader] FATAL: expected fixed ImageBase 0x00D90000, got 0x00400000"):
            raise ValueError("loader behaviour changed, review baseline")

        # Synthetic PE32 with the expected base. The first commit must hit our stub.
        control = bytearray(1024)
        control[:2] = b"MZ"
        struct.pack_into("<I", control, 60, 64)
        struct.pack_into("<4sH14xH2xH", control, 64, b"PE\0\0", 0x14C, 224, 0x10B)
        struct.pack_into("<I", control, 64 + 24 + 28, 0x00D90000)
        if run(control).stdout != b"rc=-1 commit=1\n":
            raise ValueError("loader control did not reach memory commit")
        return error


def check_exe(path: Path, *, loader=False) -> dict:
    result = dict(ok=False, upstream_ok=False, sha256=None, size=None)
    try:
        stock = verify_gtaiv_exe(path)
        result.update(upstream_ok=stock["ok"], sha256=stock.get("sha256", "").lower(),
                      size=stock.get("size"))
        if "error" in stock:
            raise ValueError(stock["error"])
        for key in ("laa", "machine", "image_base", "size_of_image"):
            result[key] = stock[key]
        if result["size"] != CE_SIZE or result["sha256"] != CE_SHA256:
            raise ValueError("input differs from the Fold8 CE fingerprint")
        with path.open("rb") as src:
            data = src.read(CE_SIZE + 1)
        if hashlib.sha256(data).hexdigest() != CE_SHA256:
            raise ValueError("input changed during verification")
        result.update(compare_layout(data))
        if loader:
            result["loader_refusal"] = loader_probe(data[:1024])
        result["ok"] = True
    except (OSError, subprocess.CalledProcessError) as exc:
        result["error"] = f"{type(exc).__name__} (check inputs and tools)"
    except (KeyError, ValueError, TypeError, struct.error) as exc:
        result["error"] = str(exc)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--loader", action="store_true", help="reproduce fixed-base refusal with Clang")
    options = parser.parse_args()
    report = check_exe(options.exe, loader=options.loader)
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 1)
