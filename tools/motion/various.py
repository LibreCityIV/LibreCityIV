"""Read-only selection from an IV update directory. No mounting or copying.

The VF 2.5 Overloader release ZIP and the source tag disagree. These are
local SHA-256 fingerprints after a path, size and ZIP CRC check against the
release. Use a separate source for the three original interior tables.
See docs/immersion-various.ru.md for the evidence and limits.
"""
import argparse
from hashlib import sha256
from pathlib import Path


# Relative to update/, common IMG before IV as registered by FusionFix 5.1.2.
FILES = {
    "common/data/ShockingEvents.dat": (2838,
        "c45505451f9bc1684530d826dc62286d8d7df8a6971c22f1b507507ee71de66f"),
    "common/data/maps/scenarios.ipl": (1156666,
        "28f9a026bf17b3f9de427dfa0d1d8cd998f49e643b176e8ee93e727a806a06d0"),
    "pc/data/maps/east/bronx_e2.ide": (125201,
        "9376b9aea2b542db8058d156f435baf37343d0f463da8f2b5a56fc1764767ecc"),
    "pc/data/maps/east/bronx_e2.wpl": (12956,
        "b004b37db4aaf81bb08b87e2ae9f3ab9110d9b2ff86a80bfea1318fb5628134b"),
    "pc/data/maps/east/bronx_w2.ide": (115515,
        "063f9c38b8758931a963d22238c88ebaae3e97c0f6a49622d4e836c262346c64"),
    "pc/data/maps/east/brook_n.ide": (203175,
        "f0ba7d8696af623eff62864773e68693d60028f5423c10089e81d44d973a93c9"),
    "pc/data/maps/east/brook_s.ide": (153123,
        "c783a82a900580f81d8d135ce8d5ca25fbfa21726c4928c7b7776023122d0073"),
    "pc/data/maps/east/brook_s2.wpl": (33288,
        "e69260812e86573564107920bf91d1645ffb9b3721785af55cc3ba48f96f0b65"),
    "pc/data/maps/east/brook_s3.ide": (76638,
        "68050f7a9a7dc7818fb37e901a7ecae3d27616482f92c57bd4b65e0d77133a78"),
    "pc/data/maps/east/brook_s3.wpl": (8256,
        "f4a88b06de28d794ab5cddeff7d27ff67a395a751217d5954b2377c88727d584"),
    "pc/data/maps/east/queens_e.ide": (415435,
        "4096a3532abaac54d65c9fbb06ac1e387bfb72518d0d8e3b7e1de5796e11926b"),
    "pc/data/maps/east/queens_m.wpl": (27180,
        "693b49ec3397c9d3487261bcf754cd719f24b2923215c85c05695592ade26df2"),
    "pc/data/maps/east/queens_w.wpl": (15908,
        "370b6dd69ccf5e553e6d66c6f8ff65c78cc9dda1f7ca5e0fa3f1cdb153b8e3ba"),
    "pc/data/maps/east/queens_w2.ide": (98688,
        "598acee3379b901b28407518ac63d80f8b55b9f1a8dfa4ee78207096d3191daf"),
    "pc/data/maps/east/queens_w2.wpl": (24784,
        "c1b03a2dc625fec928c02c6f489c6c01fc925355105d7cf97cdd8886eee06166"),
    "pc/data/maps/interiors/generic/brownstones.ide": (117000,
        "3a17fc9a0b0654f86ca71799841cc38baa5cecf4d3517bf9df5b37c74ddbd4aa"),
    "pc/data/maps/interiors/generic/retail_2.ide": (37960,
        "b96908dc96aeec6277589277d886feb41bda345db26927eccd2ff77d9c737828"),
    "pc/data/maps/jersey/nj_04e.ide": (88622,
        "ae70e9a6be67ff10ee274f2fc71e8f79b874f85106aba15f2d2cee06a088745c"),
    "pc/data/maps/manhat/manhat04.ide": (109104,
        "a023587e1eff9f55e07d2a32c7c8a54b2f48cf1f440fc08a5fe8ac78912e4205"),
    "pc/data/maps/manhat/manhat05.ide": (263793,
        "3a2490d2d81756c46970763af539426b6606231f4715dde0b94fd99731a7f1ca"),
    "pc/data/maps/manhat/manhat06.wpl": (27548,
        "164e4b5f796949c1504765e243eedb6b640acaf2cf58bc1caf4768e6f43d7580"),
    "pc/data/maps/manhat/manhat07.wpl": (17616,
        "4397f832cd2fcf118c78291d4c02cc3bfc56bceca17b919983aebdd355a51eff"),
    "pc/data/maps/manhat/manhat08.wpl": (26840,
        "c6af17584b2a7dbfd56167f4cfd9e55134f787149c2c8b98a2331b425fe73b9b"),
    "pc/data/maps/manhat/manhat12.wpl": (51928,
        "9d5a87130347633c762c5aeedfa181ba8f405576fce5a3e340b637abeb262311"),
    "pc/data/maps/props/roadside/fences.ide": (39509,
        "e3e36a46a7bcc4b9adce5271bdb1e6509c0ebcbbfe062ff980e8b4b9599ab7eb"),
    "Various Fixes/VariousFixes.img": (1401913344,
        "25cd210d24d50030f57c31cd27eb79d4e54d64fae0f80b03f9118900d154f538"),
    "Various Fixes/IV/IVWPL.img": (82147328,
        "b56695c4f1875060ec0959231075280536f9d9169b72b826978fd9b79531f1ca"),
}
INTERIORS = {
    "pc/data/maps/interiors/generic/bars_1.ide": (102925,
        "8af4cfdb079d53a91681d81e276cac0d0490b476d1f6d92c8eee14ad043e1866"),
    "pc/data/maps/interiors/generic/indust_1.ide": (127868,
        "d2664977a431949f2794ad231ed86bb2e5661c12cd448084651ad3606f1baa30"),
    "pc/data/maps/interiors/mission/level_1.ide": (98158,
        "dadfc4d12a6ba1444d5dc8f7d093ebebafea334c760349957482f1b024286b28"),
}
LOOSE = tuple(name for name in FILES if not name.endswith(".img"))
IMAGES = tuple(name for name in FILES if name.endswith(".img"))
PARTS = {
    "off": (),
    "tree": ("pc/data/maps/east/brook_s2.wpl",),
    "stops": ("pc/data/maps/manhat/manhat08.wpl",),
    "ad": ("pc/data/maps/east/brook_n.ide",),
    "loose": LOOSE,
    "img": IMAGES,
    "verified": LOOSE + IMAGES,
}


def _check(update, fingerprints):
    for name, (size, expected) in fingerprints.items():
        path = Path(update)
        for component in Path(name).parts:
            matches = [f for f in path.iterdir() if f.name.casefold() == component.casefold()]
            if len(matches) != 1 or matches[0].name != component or matches[0].is_symlink():
                raise ValueError(f"expected a unique, exact VF path without links: {name}")
            path = matches[0]
        if not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"wrong VF size or file type: {name}")
        digest = sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"wrong VF SHA-256: {name}")


def select(update, part):
    """Return all relative paths for one probe, or fail before emitting any."""
    if part not in PARTS:
        raise ValueError(f"unknown VF selection: {part}")
    _check(update, {name: FILES[name] for name in PARTS[part]})
    return PARTS[part]


def select_full(update, supplement):
    """Map all 30 destinations to checked sources. Never fall back to mixed IDEs."""
    _check(supplement, INTERIORS)
    select(update, "verified")
    return {name: Path(supplement if name in INTERIORS else update) / name
            for name in (*LOOSE, *INTERIORS, *IMAGES)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("update", type=Path, help="directory containing pc/, common/ and Various Fixes/")
    parser.add_argument("part", choices=(*PARTS, "full"))
    parser.add_argument("--supplement", type=Path, help="update directory with the three release IDEs")
    args = parser.parse_args()
    if (args.part == "full") != (args.supplement is not None):
        parser.error("full requires --supplement, other selections use only update")
    try:
        if args.part == "full":
            for name in select_full(args.update, args.supplement):
                print("supplement" if name in INTERIORS else "update", name, sep="\t")
        else:
            for name in select(args.update, args.part):
                print(name)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
