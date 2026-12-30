"""Compare verified outputs of the same kit, independently signed on two desktops."""
import argparse
import hashlib
from pathlib import Path
import struct
from zipfile import ZipFile

from engine import LIB, require

NATIVE = "lib/arm64-v8a/" + LIB


def sections(data):
    """ELF64 little endian. Uninitialized data has a size but no bytes in the file."""
    require(data[:6] == b"\x7fELF\x02\x01" and data[18:20] == b"\xb7\x00", "Expected AArch64 ELF")
    start, = struct.unpack_from("<Q", data, 40)
    stride, count, strings = struct.unpack_from("<HHH", data, 58)
    require(stride == 64 and 0 < strings < count and start + count * stride <= len(data),
            "Invalid section headers")
    table, length = struct.unpack_from("<QQ", data, start + strings * stride + 24)
    require(table + length <= len(data), "Invalid string table")
    result = {}
    for index in range(1, count):
        name, kind, flags, address, offset, size = struct.unpack_from(
            "<IIQQQQ", data, start + index * stride)
        if not flags & 2:  # SHF_ALLOC
            continue
        label = data[table + name:data.index(b"\0", table + name, table + length)].decode()
        if label == ".note.gnu.build-id":
            continue
        require(label not in result and (kind == 8 or offset + size <= len(data)), "Invalid section")
        block = b"" if kind == 8 else memoryview(data)[offset:offset + size]
        result[label] = (kind, flags, address, size, hashlib.sha256(block).digest())
    require({".text", ".rodata", ".data", ".bss"} <= set(result), "Incomplete library")
    return result


def compare(first, second):
    with ZipFile(first) as a, ZipFile(second) as b:
        def payload(archive):
            names = archive.namelist()
            require(len(set(names)) == len(names), "Duplicate ZIP entries")
            return {name for name in names if not name.startswith("META-INF/")}

        names = payload(a)
        require(names == payload(b) and {NATIVE, "classes.dex", "resources.arsc", "AndroidManifest.xml"} <= names,
                "Different or incomplete APK contents")
        for name in sorted(names - {NATIVE}):
            with a.open(name) as left, b.open(name) as right:
                require(hashlib.file_digest(left, "sha256").digest() ==
                        hashlib.file_digest(right, "sha256").digest(), f"Different file: {name}")
        left, right = sections(a.read(NATIVE)), sections(b.read(NATIVE))
        for name in sorted(left.keys() | right.keys()):
            require(left.get(name) == right.get(name), f"Different native section: {name}")
        return len(names) - 1, len(left)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mac", type=Path)
    cli.add_argument("windows", type=Path)
    args = cli.parse_args()
    files, segments = compare(args.mac, args.windows)
    print(f"Match: {files} payload files and {segments} allocated native sections (excluding build ID)")
