"""Rehearse one asset in isolation. Never install into a game or an existing folder."""
from contextlib import contextmanager
import csv
import hashlib
import json
from pathlib import Path
import tempfile

from profiles_host import ROOT


def inventory():
    with (ROOT / "fold8/mods/g5.tsv").open(encoding="utf-8", newline="") as src:
        rows = list(csv.DictReader(src, delimiter="\t"))
    for row in rows:
        path = row["relative_path"]
        if not path.startswith("update/") or any(p in ("", ".", "..") for p in path.split("/")):
            raise SystemExit(f"Unexpected asset path: {path}")
    return rows


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_path(root, relative, *, create=False):
    if (not root.is_dir() or root.is_symlink() or relative.is_absolute()
            or ".." in (root / relative).parts):
        raise ValueError("Invalid path")
    path = root
    for part in relative.parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f"Symlink in {relative}")
    if create and path.exists():
        raise ValueError("Output directory already exists")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError(f"Expected a private regular file at {relative}")
    return path


@contextmanager
def override(work, asset, source, changed):
    target = checked_path(work, asset)
    target.parent.mkdir(parents=True, exist_ok=True)
    previous = target.read_bytes() if target.exists() else None
    if previous is not None and previous != source:
        raise ValueError("Foreign override")
    with target.open("xb" if previous is None else "wb") as stream:
        stream.write(changed)
    try:
        yield target
    finally:
        if checked_path(work, asset).read_bytes() != changed:
            raise ValueError("Override changed before rollback")
        if previous is None:
            target.unlink()
        else:
            target.write_bytes(previous)


def export(out, roots, asset, changed, report):
    export_bundle(out, roots, {asset: changed}, report)


def export_bundle(out, roots, assets, report):
    """Make writable/ visible only once every member has passed readback."""
    if not assets or any(p.is_absolute() or ".." in p.parts or not p.name for p in assets):
        raise ValueError("Invalid asset path")
    out = out.absolute()
    tmp = Path(tempfile.gettempdir())
    # macOS exposes /tmp and /var via links into /private.
    for root in (tmp, tmp.resolve(), Path("/tmp"), Path("/tmp").resolve()):
        if out.is_relative_to(root):
            dst = checked_path(root.resolve(), out.relative_to(root), create=True)
            break
    else:
        raise ValueError("Output must be under the temporary directory or /tmp")
    if any(dst.is_relative_to(p.resolve()) for p in (ROOT, *roots.values())):
        raise ValueError("Output inside project or input tree")
    dst.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=dst) as stage:
        pending = Path(stage) / "writable"
        for asset, changed in assets.items():
            target = pending / asset
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(changed)
            if target.read_bytes() != changed:
                raise ValueError("Export readback failed")
        (dst / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        pending.rename(dst / "writable")


def rollback_test(asset, source, changed):
    with tempfile.TemporaryDirectory(prefix="fold8-asset-") as tmp:
        work = Path(tmp)
        target = work / asset
        for before in (None, source):
            if before is not None:
                target.write_bytes(before)
            with override(work, asset, source, changed) as active:
                if active.read_bytes() != changed:
                    raise ValueError("Override differs from variant")
            if (target.read_bytes() if target.exists() else None) != before:
                raise ValueError("Rollback failed")
