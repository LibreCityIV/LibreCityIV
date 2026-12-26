"""Check A8xx disk-cache defaults in isolation or summarize earlier FoldBatch logs."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re
import struct
import sys

NAME = "MESA_SHADER_CACHE_DISABLE"
DEBUG = "debug.mesa.shader.cache.disable"
VENDOR = "vendor.mesa.shader.cache.disable"


def probe(data, options, effective_uid=10000):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
                                     UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP)

    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    cpu.mem_map(0, 0xA00000)
    phoff, = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    for n in range(count):
        kind, _, offset, va, _, length = struct.unpack_from("<IIQQQQ", data, phoff + n * size)
        if kind == 1:
            cpu.mem_write(va, data[offset:offset + length])
    end = 0x990000
    cpu.reg_write(UC_ARM64_REG_SP, 0x980000)
    cpu.reg_write(UC_ARM64_REG_LR, end)
    cpu.mem_write(0x87DE50, struct.pack("<Q", 0x910000))  # TLS resolver
    requests = []

    def string(address):
        return bytes(cpu.mem_read(address, 128)).split(b"\0")[0].decode("ascii")

    def mock(uc, pc, _size, _user):
        x0, x1, x2 = map(uc.reg_read, (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        if pc == 0x910000:
            result = 0x920000
        elif pc in (0x7E3610, 0x7E3620, 0x7E3630, 0x7E3640):  # geteuid, getuid, getegid, getgid
            result = effective_uid if pc == 0x7E3610 else 10000
        elif pc in (0x7E3B00, 0x7E3B30):  # getenv and __system_property_get
            name = string(x0)
            requests.append(name)
            value = options.get(name)
            result = 0
            if value is not None:
                addr = x1 if pc == 0x7E3B30 else 0x930000
                uc.mem_write(addr, value.encode("ascii") + b"\0")
                result = len(value) if pc == 0x7E3B30 else addr
        elif pc == 0x7E3660:  # strncmp, equality only
            result = int(string(x0)[:x2] != string(x1)[:x2])
        elif pc == 0x7E3CC0:  # strcasecmp, equality only
            result = int(string(x0).lower() != string(x1).lower())
        elif pc in (0x7E3B10, 0x7E3B20):  # strlcpy, strlcat
            s = (string(x0) if pc == 0x7E3B20 else "") + string(x1)
            if len(s) >= x2:
                raise ValueError("unexpected string truncation")
            uc.mem_write(x0, s.encode("ascii") + b"\0")
            result = len(s)
        else:
            raise RuntimeError(f"Unknown call to 0x{pc:x}")
        uc.reg_write(UC_ARM64_REG_X0, result)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, mock, begin=0x7E3100, end=0x7E4000)
    cpu.hook_add(UC_HOOK_CODE, mock, begin=0x910000, end=0x910000)
    cpu.emu_start(0x6058E4, end, count=10000)
    if cpu.reg_read(UC_ARM64_REG_PC) != end:
        raise ValueError("emulation did not return")
    return cpu.reg_read(UC_ARM64_REG_X0), requests


def batch(root):
    source = Path(__file__).resolve().parents[1] / "evidence/batch-runs.csv"
    writer = csv.writer(sys.stdout, lineterminator="\n")
    keys = ("dxvk_shader_cache", "dxvk_state_cache", "mesa_cache")
    writer.writerow(["run", "log_sha256", "gpl_feature_reports", "dxvk_shaders", "dxvk_MB", *keys])
    with source.open() as f:
        for row in csv.DictReader(f):
            folder = root / row["run"]
            log = (folder / "run.log").read_bytes()
            reports = len(re.findall(rb"graphicsPipelineLibrary +: 1\b", log))
            entry, = re.findall(rb"Cache: (\d+) shaders \(([\d.]+) MB\)", log)
            status = [""] * len(keys)
            if row["profile_sha256"]:
                profile, = folder.glob("fold-profiler-*.csv")
                data = profile.read_bytes()
                if sha256(data).hexdigest() != row["profile_sha256"]:
                    raise ValueError(f"{row['run']}: profile digest mismatch")
                info = dict(re.findall(r"^# (\w+)=(.*)$", data.decode(), re.M))
                status = [info[k] for k in keys]
            writer.writerow([row["run"], sha256(log).hexdigest(), reports,
                             *(s.decode() for s in entry), *status])


def read_driver(path):
    data = path.read_bytes()
    # Hard-coded offsets are valid only for this exact binary.
    if sha256(data).hexdigest() != "bea4a64ad6bfe0ebf1afeb0904ac8eded7b5a146ddf83aad2877330e172eb3f7":
        raise SystemExit("Expected the pinned A8xx libvulkan_freedreno.so")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--batch", type=Path, help="directory with the nine original run folders")
    mode.add_argument("--driver", type=Path, help="pinned Turnip A8xx .so")
    args = parser.parse_args()
    if args.batch:
        batch(args.batch)
        return
    data = read_driver(args.driver)
    for options, uid, expected in [
        ({}, 10000, 0),
        ({"MESA_SHADER_CACHE_DIR": "private"}, 10000, 0),
        ({NAME: "false"}, 10000, 1),
        ({NAME: "true"}, 10000, 0),
        ({DEBUG: "false"}, 10000, 1),
        ({VENDOR: "false"}, 10000, 1),
        ({DEBUG: "true", VENDOR: "false"}, 10000, 0),
        ({NAME: "false", DEBUG: "true"}, 10000, 1),
        ({NAME: "false", "MESA_GLSL_DISABLE_IO_OPT": "1"}, 10000, 0),
        ({NAME: "false"}, 10001, 0),
    ]:
        result, calls = probe(data, options, uid)
        print(options, uid, result, calls)
        if result != expected:
            raise ValueError(f"expected disk_cache_enabled={expected}")


if __name__ == "__main__":
    main()
