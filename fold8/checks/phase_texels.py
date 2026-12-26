"""In-memory point samples from three verified CE gta_core.wpfl textures.

Assume mip zero, normalized cells and row-major frame order. Return decoded
RGBA channels without a color-space or alpha conversion. Actual UVs are unknown.
"""
import struct
from typing import NamedTuple

from depth import need
from visual_assets import digest

VIRTUAL, PHYSICAL = 0x6A2000, 0x308000


class Sheet(NamedTuple):
    index: int
    key: int
    side: int
    cells: int
    probes: int
    bc3_sha: str
    rgba_sha: str


SHEETS = {
    "steam_anim": Sheet(4, 0x0F3BC0FA, 512, 7, 6,
        "d6ebbf6f4d7eab9c2bfad37e5b9189076e2df96a350e57c47bd30902a1aefe38",
        "e8040e1dfe0d39ab571a7864c7c12a8bbce118e70ab9f90c6484f4b82ad533c3"),
    "smoke_new_plumes": Sheet(52, 0xD8FE6D54, 256, 2, 24,
        "9c1c576c2b002c09997f09dd48b1107992272b72ceeeee340e86310f05229d0f",
        "371b7e391e44f2a7b7ff2444ef8d387e944a89540ecfcc4c8f77c26e5860046d"),
    "cig_smoke_sheet": Sheet(27, 0x621510F7, 256, 2, 24,
        "26b1bc82abf983ed9ba4c5dd3f6dbad3e1b3f87ac54ba7ffe4b9336e41b78e6e",
        "b05d8247cb95288cd3cf227eb19e97029a7a07d94dffdeb211f32f406c5ddd72"),
}


def level(body, name, sheet):
    """RSC5 virtual texture dictionary and BC3 data in the physical section."""
    need(len(body) == VIRTUAL + PHYSICAL, "unexpected WPFL body length")

    def pointer(field, size, physical=False):
        raw, = struct.unpack_from("<I", body, field)
        tag, offset = raw >> 28, raw & 0x0fffffff
        limit = PHYSICAL if physical else VIRTUAL
        need(tag == (6 if physical else 5) and offset + size <= limit, "bad WPFL texture pointer")
        return offset + (VIRTUAL if physical else 0)

    root = pointer(0, 32)

    def entry(field):
        need(struct.unpack_from("<HH", body, root+field+4) == (59, 59), "unexpected texture count")
        return pointer(root+field, 59*4) + 4*sheet.index

    need(struct.unpack_from("<I", body, entry(0x10))[0] == sheet.key, "wrong texture key")
    tex = pointer(entry(0x18), 0x4c)
    label = name.encode("ascii") + b"\0"
    need(body.startswith(label, pointer(tex+0x14, len(label))), "wrong texture name")
    # OpenRAGE c16dccb texture/wtd_write.rs and ptfxwiz 7bbb505 grcore/Texture.cpp.
    # These three BC3 chains end at 4x4. Each top-level 4x4 block is 16 bytes.
    n = sheet.side
    need(struct.unpack_from("<HH4sHBB", body, tex+0x1c) == (n, n, b"DXT5", n, 0, n.bit_length()-2),
         "unexpected BC3 layout")
    start = pointer(tex+0x48, n*n, physical=True)
    data = body[start:start+n*n]
    need(digest(data) == sheet.bc3_sha, "BC3 SHA-256 mismatch")
    return data


def decode(data, side):
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("use Pillow 13.0.0 for BC3 samples") from exc
    return Image.frombytes("RGBA", (side, side), data, "bcn", (3, "DXT5")).tobytes()


def sample(rgba, side, cells, probes):
    # floor(uv * side) at exact rational centers. 512 is not divisible by 7.
    axis = [(2*i+1)*side // (2*cells*probes) for i in range(cells*probes)]
    previous, result = [], []
    for frame in range(cells*cells):
        y, x = divmod(frame, cells)
        current = []
        for j in axis[y*probes:(y+1)*probes]:
            for i in axis[x*probes:(x+1)*probes]:
                off = 4*(j*side+i)
                current.append(tuple(v/255 for v in rgba[off:off+4]))
        result.extend(zip(previous, current))
        previous = current
    return result


def pairs(body: bytes, name: str):
    need(name in SHEETS, "unknown particle sheet")
    sheet = SHEETS[name]
    rgba = decode(level(body, name, sheet), sheet.side)
    need(digest(rgba) == sheet.rgba_sha, "RGBA SHA-256 mismatch, check Pillow version")
    return sample(rgba, sheet.side, sheet.cells, sheet.probes)
