"""Read GTA IV PC CE slot metadata. This does not verify the game's checksum or loadability."""
import argparse
import json
from pathlib import Path
import struct
import sys

from profiles import SLOT, read, require, sha

# PC save layout and stat IDs, checked against the main IV 1.2.0.59 profile.
# https://github.com/Lucasifium/universal-save-editor/blob/726b491ae89bb97fc5c403cad306613a7733e99a/src/fmt/gta4.rs
HEADER = 0x110
STATS_SIZE = 0x1741
MISSIONS_PASSED = 253


def inspect(data):
    require(len(data) >= HEADER and data[12:16] == b"SAVE", "Missing IV save header")
    version, size = struct.unpack_from("<II", data)
    require(version == 0x39, "Unsupported CE save version")
    require(size == len(data), "Save length mismatch")
    title, terminator, _ = data[16:HEADER].decode("utf-16le").partition("\0")
    require(title and terminator, "Invalid save title")
    require(not title.startswith(("TLAD - ", "TBoGT - ")), "Expected a main IV save")

    pos = HEADER
    for index in range(32):
        require(pos + 9 <= size and data[pos:pos+5] == b"BLOCK", f"Missing block {index}")
        length, = struct.unpack_from("<I", data, pos + 5)
        require(9 <= length <= size - pos, f"Invalid block {index} length")
        if index == 13:
            require(length == STATS_SIZE, "Unknown CE statistics layout")
            missions, = struct.unpack_from("<i", data, pos + 5 + 0x6C + 4 * MISSIONS_PASSED)
            require(missions >= 0, "Invalid mission count")
        pos += length
    require(pos + 8 == size and data[-4:] == b"END\0", "Invalid save trailer")
    return dict(version=version, title=title, missions_passed=missions, bytes=size, sha256=sha(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slot", type=Path, help="SGTA4NN file or - for one slot on stdin")
    args = parser.parse_args()
    try:
        if args.slot == Path("-"):
            raw = sys.stdin.buffer.read((16 << 20) + 1)
            require(len(raw) <= 16 << 20, "Oversized slot")
        else:
            require(SLOT.fullmatch(args.slot.name), "Expected an SGTA4NN slot")
            raw = read(args.slot)
        print(json.dumps(inspect(raw), ensure_ascii=False))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Invalid IV slot: {error}\n")
