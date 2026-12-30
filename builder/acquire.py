"""Import only known data from the user's installation, downloads or author releases."""
from collections import defaultdict
import errno
from functools import cache
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import archives
import engine
import inputs
import mods
import sources


@cache
def download_folder():
    # The desktop's download directory may be localized or moved. Resolve once
    # so the background watcher doesn't start a new process on every poll.
    if sys.platform == "linux":
        try:
            name = subprocess.check_output(["/usr/bin/xdg-user-dir", "DOWNLOAD"],
                                           stderr=subprocess.DEVNULL, text=True, timeout=2)
            folder = Path(name.rstrip("\n"))
            if folder.is_absolute() and folder not in (Path.home(), Path("/")):
                return folder
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return Path.home() / "Downloads"


def candidate(path, ids):
    """Limit automatic scans of Downloads to known mod names, IDs and archive names."""
    name = path.name.lower()
    if name.endswith((".002", ".003")):
        name = name[:-3] + "001"
    if any(name == part[0].rsplit("/", 1)[1].lower() for k in ids for part in sources.DIRECT.get(k, [])):
        return True
    if "trees" in ids and name == "better.tree.lods.img":
        return True
    if not name.endswith((".zip", ".7z", ".rar")):
        return False

    def plain(text):
        return "".join(c for c in text.lower() if c.isalnum())
    if "trees" in ids and "bettertreelods" in plain(name):
        return True
    for key in ids:
        if key in sources.BROWSER:
            number, title = sources.BROWSER[key]
            if f"-{number}-" in name or plain(title) in plain(name):
                return True
    return "fusionfix" in plain(name) and "fusionfix" in ids


def safe_tree(folder):
    """Only descend into explicitly chosen directories or the game's update tree."""
    if not folder.is_dir() or engine.forwarded(folder):
        return
    for root, dirs, names in os.walk(folder):
        root = Path(root)
        dirs[:] = [d for d in dirs if not engine.forwarded(root / d)] if len(root.relative_to(folder).parts) < 12 else []
        for name in names:
            yield root / name


class Library:
    def __init__(self, base, home, report, stop):
        self.bundled = base / "mods"
        self.cache = home / "mod-cache"
        if engine.forwarded(self.cache):
            raise ValueError("Redirected mod cache.")
        self.cache.mkdir(mode=0o700, exist_ok=True)
        self.report, self.stop = report, stop
        self.names = {row[0]: row[1] for row in mods.LABELS}
        self.ready = set()
        self.seen = set()

    def has(self, item):
        if item.sha in self.ready:
            return True
        parents = (self.bundled, self.cache) if item.owners <= sources.BUNDLED else (self.cache,)
        for parent in parents:
            path = parent / item.sha
            if (path.is_file() and not engine.forwarded(path) and path.stat().st_size == item.size
                    and engine.digest(path) == item.sha):
                self.ready.add(item.sha)
                return True
        return False

    def missing(self, selected):
        return [a for a in mods.select(selected) if not self.has(a)]

    def consume(self, stream, size):
        """Hash before publishing, never trust archive entry names or execute files."""
        h = hashlib.sha256()
        with tempfile.TemporaryDirectory(dir=self.cache) as work:
            part = Path(work) / "data"
            with part.open("xb") as target:
                left = size
                while left:
                    self.stop()
                    block = stream.read(min(left, 1024 * 1024))
                    if not block:
                        raise ValueError("Incomplete mod file.")
                    h.update(block)
                    target.write(block)
                    left -= len(block)
                    if size > 1024 * 1024:
                        self.report("import", size - left, size)
            digest = h.hexdigest()
            if digest in self.wanted[size]:
                part.replace(self.cache / digest)
                self.ready.add(digest)

    def scan(self, paths, selected):
        self.wanted = defaultdict(set)
        for item in mods.assets():
            if item.owners <= set(selected) and not self.has(item):
                self.wanted[item.size].add(item.sha)
        if not self.wanted:
            return
        self.report("import")
        for path in paths:
            self.stop()
            if path.name.lower().endswith((".002", ".003")):
                path = path.with_suffix(".001")
            if engine.forwarded(path) or not path.is_file():
                continue
            stat = path.stat()
            key = path, stat.st_size, stat.st_mtime_ns
            if key in self.seen and path.suffix != ".001":
                continue
            self.seen.add(key)
            if stat.st_size in self.wanted:
                with path.open("rb") as stream:
                    self.consume(stream, stat.st_size)
            elif path.name.lower().endswith((".zip", ".7z", ".rar", ".zip.001")):
                try:
                    archives.read(path, set(self.wanted), self.consume, self.stop)
                except ValueError:
                    # An unrelated, incomplete or unsupported archive cannot satisfy the manifest.
                    continue

    def combine(self, game):
        """Apply MVI changes to the three overlapping VF files on the user's computer."""
        rows = mods.assets()
        for pair in rows:
            if len(pair.owners) != 2 or self.has(pair):
                continue
            stock = game / Path(pair.path).relative_to("update")
            parts = {next(iter(a.owners)): a for a in rows if a.path == pair.path and len(a.owners) == 1}
            if not all(self.has(a) for a in parts.values()) or not stock.is_file():
                continue
            if stock.stat().st_size > 512 * 1024 or not stock.resolve().is_relative_to(game.resolve()):
                continue
            files = [stock, self.cache / parts["various"].sha, self.cache / parts["interiors"].sha]
            lines = [p.read_bytes().splitlines(keepends=True) for p in files]
            if len({len(v) for v in lines}) != 1:
                continue
            data = b"".join(vf if orig == mvi else mvi for orig, vf, mvi in zip(*lines))
            if hashlib.sha256(data).hexdigest() == pair.sha:
                self.consume(io.BytesIO(data), len(data))

    def resolve(self, game, selected, ask, extras=(), offline=False):
        if not self.missing(selected):
            return selected
        self.scan(safe_tree(game / "update"), selected)

        def scan_user(paths):
            for path in paths:
                self.scan(safe_tree(path) if path.is_dir() else [path], selected)
            if {"various", "interiors"} <= set(selected):
                self.combine(game)

        def downloads():
            folder = download_folder()
            if self.missing(selected) and folder.is_dir() and not engine.forwarded(folder):
                try:
                    ids = set().union(*(row.owners for row in self.missing(selected)))
                    scan_user(p for p in folder.iterdir() if candidate(p, ids))
                except PermissionError:
                    pass  # The file chooser can grant access to specific archives.

        scan_user(extras)
        downloads()
        if not offline:
            for key in sources.DIRECT:
                # A missing combined IDE may be waiting only for an Interiors archive.
                if key not in selected or not self.missing([key]) or not self.missing(selected):
                    continue
                try:
                    with tempfile.TemporaryDirectory(dir=self.cache) as work:
                        path = sources.fetch(key, Path(work), self.report, self.stop)
                        scan_user([path])
                except InterruptedError:
                    raise
                except (OSError, ValueError) as exc:
                    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                        raise
                    self.stop()  # Network failure falls back to the official release page.
        retry = False
        while pending := self.missing(selected):
            self.stop()
            keys = set().union(*(row.owners for row in pending))
            if {"various", "interiors"} <= keys and not self.missing(["various"]):
                keys.remove("various")
            requests = [sources.request(k, name) for k, name in self.names.items() if k in keys]
            if retry:
                requests[0]["retry"] = True
            if ask is None:
                raise ValueError("Select the downloaded archives with --import-mods.\n" + "\n".join(
                    f"{m['name']}  {m['url'] or ''}" for m in requests))
            files = ask(requests)
            self.stop()
            if files is None:
                selected = tuple(k for k in selected if k not in keys)
                retry = False
            else:
                scan_user(files)
                downloads()
                retry = len(self.missing(selected)) >= len(pending)
        return selected


def prepare(base, home, folder, report, cancel, selected, ask=None, extras=(), offline=False):
    if not selected:
        return ()
    exe = inputs.locate(folder)
    engine.require(not home.resolve().is_relative_to(folder.resolve()), "Choose a separate game folder.")

    def stop():
        if cancel.is_set():
            raise InterruptedError("Cancelled.")

    with engine.lock(home):
        stop()
        library = Library(base, home, report, stop)
        game = exe.parent
        for directory in exe.parents:
            if not directory.is_relative_to(folder.resolve()):
                break
            if (directory / "pc").is_dir() or (directory / "update").is_dir():
                game = directory
                break
        return library.resolve(game, selected, ask, extras, offline)
