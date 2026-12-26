#!/usr/bin/env python3
"""Compare Bink's current plane CRC with zlib on synthetic data, on macOS."""

import argparse
import ctypes
import random
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runtime/video/binkw32_ffmpeg_shim.c"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", action="store_true", help="time synthetic 1080p planes")
    args = parser.parse_args()
    text = SOURCE.read_text()
    start = text.index("static uint32_t bink_plane_crc(")
    end = text.index("\n}\n", start) + 2
    original = text[start:end]
    harness = """#include <stdint.h>
#include <stddef.h>
#include <zlib.h>
""" + original + """
uint32_t current(const uint8_t *p, uint32_t pitch, uint32_t w, uint32_t h) {
    return bink_plane_crc(p, pitch, w, h);
}
uint32_t candidate(const uint8_t *p, uint32_t pitch, uint32_t w, uint32_t h) {
    if (!p || !w || !h) return 0;
    uLong crc = crc32(0L, Z_NULL, 0);
    for (uint32_t y = 0; y < h; ++y) crc = crc32(crc, p + (size_t)y * pitch, w);
    return (uint32_t)crc;
}
"""
    with tempfile.TemporaryDirectory(prefix="fold8-bink-crc-") as temp:
        c_file = Path(temp) / "probe.c"
        library = Path(temp) / "probe.dylib"
        c_file.write_text(harness)
        subprocess.run(["clang", "-O2", "-dynamiclib", str(c_file), "-lz", "-o", str(library)], check=True)
        lib = ctypes.CDLL(str(library))
        for fn in (lib.current, lib.candidate):
            fn.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
            fn.restype = ctypes.c_uint32
        rng = random.Random(20261225)
        cases = [(1, 1, 1), (7, 5, 11), (192, 113, 256), (1920, 1080, 1920)]
        for _ in range(128):
            w, h = rng.randrange(1, 128), rng.randrange(1, 24)
            cases.append((w, h, w + rng.randrange(0, 32)))
        for fn in (lib.current, lib.candidate):
            if fn(None, 0, 0, 0) != 0:
                raise RuntimeError("empty plane did not return zero")
        for w, h, pitch in cases:
            raw = bytes(rng.randrange(256) for _ in range(pitch * h))
            data = ctypes.create_string_buffer(raw)
            actual = lib.current(data, pitch, w, h)
            expected = lib.candidate(data, pitch, w, h)
            if actual != expected:
                raise RuntimeError(f"CRC mismatch {w}x{h} pitch={pitch}: {actual:x} != {expected:x}")
        print(f"PASS: {len(cases)} synthetic planes including padding")
        if args.bench:
            sizes = [(1920, 1080), (960, 540), (960, 540)]
            planes = [(ctypes.create_string_buffer(bytes(rng.randrange(256) for _ in range(w * h))), w, h)
                      for w, h in sizes]
            times = {"current": [], "candidate": []}
            for repetition in range(10):
                order = ("current", "candidate") if repetition % 2 == 0 else ("candidate", "current")
                for name in order:
                    fn = getattr(lib, name)
                    t = time.perf_counter_ns()
                    for data, w, h in planes:
                        fn(data, w, w, h)
                    times[name].append((time.perf_counter_ns() - t) / 1e6)
            for name in ("current", "candidate"):
                print(f"{name}: median {statistics.median(times[name]):.3f} ms per synthetic 1080p YUV frame")


if __name__ == "__main__":
    main()
