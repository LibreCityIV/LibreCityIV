"""Reproduce the Fold8 A-D archive check in one pass with a shared FXC index."""
import argparse
from contextlib import contextmanager, nullcontext
import csv
from hashlib import sha256
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
import zipfile

from depth import need
import frame_diff
import visual_compare
from visual_phase import ASSET, FXC_SHA256, PS_FNV
import visual_shaders

REFERENCE = Path(__file__).resolve().parents[1] / "evidence/post-frames.csv"


@contextmanager
def inputs(root, row, full=False):
    """Stage only one reference frame, from a Frames directory or Frames.zip."""
    root = Path(root)
    run, scene, frame = (row[k] for k in ("run", "scene", "frame"))
    need(run in ("A", "B", "C", "D") and scene in ("flat", "road")
         and frame.isascii() and frame.isdecimal(), "invalid archive key")
    # Fold8 v1 capture limit and the register count in the reference manifest.
    limits = {".bin": 196609 * frame_diff.RECORD.size,
              ".regs": min(4096, int(row["draws"])) * visual_shaders.REG_BYTES}
    if full:
        limits[".post"] = 65536
        for tag in ("tone_out", "bloom", "control"):
            limits[f"-{tag}.raw"] = 2040 * 1540 * 4
    with TemporaryDirectory(prefix="fold8-frame-") as tmp:
        src = Path(tmp) / frame
        with nullcontext() if root.is_dir() else zipfile.ZipFile(root) as archive:
            for suffix, limit in limits.items():
                rel = Path(run) / scene / (frame + suffix)
                if archive is None:
                    path = root / rel
                    need(path.is_file() and path.resolve().is_relative_to(root.resolve()),
                         f"missing or external input {rel}")
                    size = path.stat().st_size
                else:
                    name = f"Frames/{rel.as_posix()}"
                    members = [m for m in archive.infolist() if m.filename == name]
                    need(len(members) == 1, f"missing or duplicate input {name}")
                    member = members[0]
                    need(member.orig_filename == name and not (member.flag_bits & 1)
                         and stat.S_IFMT(member.external_attr >> 16) in (0, stat.S_IFREG),
                         f"invalid archive member {name}")
                    size = member.file_size
                need(0 < size <= limit, f"invalid input size for {rel}")
                with path.open("rb") if archive is None else archive.open(member) as stream:
                    data = stream.read(size + 1)
                need(len(data) == size, f"incomplete input {rel}")
                (src.parent / rel.name).write_bytes(data)
                del data
        yield src


def check_draw(draw):
    for stage, expected in (("vs", "8f93c18544f2aa5b"), ("ps", f"{PS_FNV:016x}")):
        data = draw[stage]
        need(data["status"] == "single" and data["fnv64"] == expected
             and data["candidates"][0]["file"] == ASSET.name, "review shader candidates")
    depth = draw["depth"]
    need((depth["zEnable"], depth["zWrite"], depth["zFunc"]) == (1, 0, 4)
         and draw["blend"] == dict(blendEnable=1, srcBlend=5, dstBlend=6, blendOp=1)
         and draw["ps"]["textures"][12] and not any(draw["vs_c227"] + draw["ps_c209"]),
         "review depth, blending, s12 and projection constants")


def replay(row, src, catalog):
    run, scene, frame = (row[k] for k in ("run", "scene", "frame"))
    result = visual_shaders.match(*catalog, src.with_suffix(".bin"), src.with_suffix(".regs"))
    need(all(result[k] == row[k] for k in ("bin_sha256", "regs_sha256"))
         and result["frame"] == int(frame) and len(result["draws"]) == int(row["draws"]),
         "unrecognized capture")
    hits = [d for d in result["draws"] if any(c["file"] == ASSET.name
            for stage in ("vs", "ps") for c in d[stage]["candidates"])]
    for hit in hits:
        check_draw(hit)
    need(not result["family_draws"]["gpuptfx_update"], "review new GPU particle candidate")
    size, paths, info = visual_compare.post(src.with_suffix(".post"), "bloom")
    need(info["draw"] == int(row["tone_draw"]) and size == (2040, 1540)
         and sha256(paths[0].read_bytes()).hexdigest() == row["tone_sha256"], "wrong tone pass")
    control = visual_compare.compare(paths, size, None, (510, 385, 1020, 770))
    need(control["restored"] and not control["ok"], "expected a negative locality control")
    return dict(run=run, scene=scene, frame=frame, draws=len(result["draws"]),
                litsprite_draws=" ".join(str(d["draw"]) for d in hits),
                changed_rgb=control["changed_rgb"], outside_max=control["outside_max"],
                restored=int(control["restored"]))


def archive(ce, root):
    catalog = visual_shaders.index(ce / ASSET.parent)
    need(catalog[0].get(ASSET.name, {}).get("sha256") == FXC_SHA256, "unexpected NV8 FXC")
    results = []
    with REFERENCE.open(newline="") as stream:
        for row in csv.DictReader(stream):
            with inputs(root, row, full=True) as src:
                results.append(replay(row, src, catalog))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", type=Path, required=True)
    parser.add_argument("--frames", type=Path, required=True, help="Frames directory or Frames.zip")
    args = parser.parse_args()
    try:
        rows = archive(args.ce, args.frames)
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile) as error:
        parser.error(str(error))
