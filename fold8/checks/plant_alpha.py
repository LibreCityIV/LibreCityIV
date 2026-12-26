"""Compare generated alpha mips on two verified CE grass tiles, entirely in memory."""
import argparse
from pathlib import Path
import zlib

from alpha_coverage import compare, reference
from visual_assets import checked_path, digest

SOURCE = Path("pc/textures/plantsmgr.wtd")
SOURCE_SHA256 = "3a1cf16fc977134be723cc4f317dde52af234d1192a14d63291f56169db5c89e"
# The two square BC3 mip-zero slices in this specific uncompressed RSC5 body.
# Dictionary entry name, side, offset and SHA-256 of Pillow 13.0.0 A8 output.
TILES = (
    ("txgrass1_0", 128, 167936, "d79e9b4de83f67392bbbb55c31b1d74eed92d5b86d2dce45e1187aa43ff5dd7c"),
    ("txgrass0_3", 256, 4096, "60c02db58063db8debd5fd7192601b762d9ad3c16b05958a75f26750b4a0d072"),
)


def decode(bc3, side):
    from PIL import Image
    image = Image.frombytes("RGBA", (side, side), bc3, "bcn", (3, "DXT5"))
    return image.getchannel("A").tobytes()


def masks(root):
    with checked_path(root, SOURCE).open("rb") as f:
        source = f.read(160425 + 1)
    if digest(source) != SOURCE_SHA256:
        raise ValueError("Unexpected plantsmgr.wtd SHA-256")
    body = zlib.decompress(source[12:])
    if len(body) != 364544:
        raise ValueError("Unexpected RSC5 body size")
    result = {}
    for name, side, offset, expected in TILES:
        alpha = decode(body[offset:offset + side * side], side)
        if digest(alpha) != expected:
            raise ValueError(f"{name} A8 SHA-256 mismatch, check Pillow version")
        result[name] = alpha
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", required=True, type=Path, help="Local CE copy containing pc/")
    parser.add_argument("--threshold", type=reference, default=0.5,
                        help="Strict alpha cutoff, e.g. 45/255 or 0.5")
    args = parser.parse_args()
    if not 0 < args.threshold < 1:
        parser.error("Expected 0 < threshold < 1")
    try:
        tiles = masks(args.ce)
    except ImportError:
        parser.error("Use an environment with Pillow 13.0.0")
    except (OSError, ValueError, zlib.error) as error:
        parser.error(str(error))
    print("alpha >", args.threshold)
    print("tile       factor method scale   area%  err.pp swing.pp jump.pp empty/17 jump4.pp empty4/17")
    for name, data in tiles.items():
        for m in compare(data, args.threshold):
            print(f"{name} {m['factor']:6} {m['method']:6} {m['scale']:5.3f} "
                  f"{100*m['area']:7.3f} {100*m['error']:7.3f} {100*m['swing']:8.3f} "
                  f"{100*m['jump']:7.3f} {m['empty']:8} {100*m['jump4']:8.3f} {m['empty4']:9}")


if __name__ == "__main__":
    main()
