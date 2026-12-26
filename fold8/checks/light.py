"""Compare fixed RGB samples of the Hove Beach starting camera on Fold8."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess


REGIONS = ((950, 620), (1390, 620), (2000, 840), (2120, 1410))
WIDTH, HEIGHT, SIZE = 2448, 1848, 100


def samples(path):
    with path.open("rb") as file:
        header = file.read(24)
    if (header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR"
            or header[16:24] != WIDTH.to_bytes(4, "big") + HEIGHT.to_bytes(4, "big")):
        raise ValueError(f"{path.name} must be an unscaled {WIDTH}x{HEIGHT} PNG")
    rgb = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path.resolve()), "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
    ])
    if len(rgb) != WIDTH * HEIGHT * 3:
        raise ValueError("Incomplete RGB frame")
    for x, y in REGIONS:
        region = b"".join(rgb[p:p + SIZE * 3] for p in
                          ((row * WIDTH + x) * 3 for row in range(y, y + SIZE)))
        yield "/".join(str(round(sum(region[c::3]) / (SIZE * SIZE))) for c in range(3))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("png", nargs="+", type=Path)
    print("image", "left", "right", "wall", "table", sep="\t")
    for image in parser.parse_args().png:
        print(image.name, *samples(image), sep="\t")
