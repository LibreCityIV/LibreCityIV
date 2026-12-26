"""Index SM3 programs using the CE RGXA directory, respecting slots and lengths."""
from collections import defaultdict
from hashlib import sha256
import struct
from typing import NamedTuple


def fnv64(code):
    value = 14695981039346656037
    for octet in code:
        value = ((value ^ octet) * 1099511628211) & 0xffffffffffffffff
    return value


class Program(NamedTuple):
    stage: str
    slot: int
    count_offset: int
    params: int
    offset: int
    size: int


def directory(data):
    """Include empty slots and the parameter span before each SM3 program."""
    pos = 0

    def take(n):
        nonlocal pos
        start = pos
        pos += n
        if pos > len(data):
            raise ValueError("truncated RGXA shader directory")
        return data[start:pos]

    if take(4) != b"rgxa":
        raise ValueError("expected RGXA")
    for stage, version in (("vs", 0xfffe0300), ("ps", 0xffff0300)):
        count_offset = pos
        for slot in range(take(1)[0]):
            params = pos
            for _ in range(take(1)[0]):
                length = take(5)[4]  # uint16 kind, uint16 index, uint8 name bytes
                if not take(length).endswith(b"\0"):
                    raise ValueError("unterminated RGXA parameter")
            size, copy = struct.unpack("<HH", take(4))
            if size != copy:
                raise ValueError("inconsistent RGXA lengths")
            if size:
                code = take(size)
                if (size < 8 or size % 4 or code[:4] != struct.pack("<I", version)
                        or code[-4:] != struct.pack("<I", 0xffff)):
                    raise ValueError(f"invalid {stage} SM3 boundaries at slot {slot}")
            yield Program(stage, slot, count_offset, params, pos-size, size)


def fragments(data):
    """Follow the FoldInputs RGXA directory. A version marker inside CTAB is not a shader."""
    for rec in directory(data):
        if rec.size:
            code = data[rec.offset:rec.offset+rec.size]
            yield (rec.stage, rec.size, fnv64(code)), rec.offset, rec.slot


def index(path):
    """Extend peer_inputs.shader_names to both stages and all DWORD-aligned lengths."""
    paths = sorted(path.iterdir()) if path.is_dir() else [path]
    files, candidates = {}, defaultdict(list)
    for fx in paths:
        if fx.suffix.lower() != ".fxc" or not fx.is_file():
            continue
        data = fx.read_bytes()
        stats = dict(sha256=sha256(data).hexdigest(), vs=0, ps=0)
        files[fx.name] = stats
        for key, pos, slot in fragments(data):
            candidates[key].append(dict(file=fx.name, offset=pos, slot=slot))
            stats[key[0]] += 1
    if not files:
        raise ValueError("expected an FXC file or a directory containing *.fxc")
    return files, candidates
