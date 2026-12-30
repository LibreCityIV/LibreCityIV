"""Find a compatible PC executable without changing the selected installation."""
import hashlib
from pathlib import Path
import stat


SHA256 = "9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e"
SIZE = 17_425_752
# Identification only. None of these files are accepted as input.
OTHER = {
    "409b3c973522765d5c7282555b8ea64f514528f11f695bfd0fce1d7b175c29dc": "CE 1.2.0.59 (mapped)",
    "3d90e7c516fa450ca002e5031e62c0f66b404590f33e6cc9793b0da4fffbfd0f": "1.0.8.0",
    "08759a5516f9837920ea504436236bbab89d0826a8e4d04ff106345177b5345d": "Steam CE",
}

# The directory map is finite. A selected library can contain unrelated games.
_BACKUP = {k: {} for k in ("gtaiv", "12059", "original", "vanilla")}
BACKUPS = ("backup", "backups", "original", "originals", "vanilla",
           "stock", "clean", "gtaivbackup", "gtaivoriginal")
_GAME = {k: _BACKUP for k in BACKUPS}
_EDITION = {"gtaiv": _GAME, "gta4": _GAME, **_GAME}
_TITLES = {k: _EDITION for k in ("grandtheftautoiv", "grandtheftautoivthecompleteedition",
                                  "grandtheftautoivcompleteedition", "gtaivcompleteedition")}
_LAYOUTS = {**_EDITION, **_TITLES, "rockstargames": _TITLES, "common": _TITLES,
            "steamapps": {"common": _TITLES}, "gtaivdowngrader": _GAME}
_SEPARATORS = str.maketrans("", "", " -_().:")


def _local(path):
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return None
    return info


def _candidates(folder, layout):
    # Prefer the active EXE over an identical backup, including on case-sensitive disks.
    children = []
    for path in sorted(folder.iterdir(), key=lambda p: (p.name.casefold() != "gtaiv.exe", p.name)):
        name = path.name.casefold()
        key = name.translate(_SEPARATORS)
        info = _local(path)
        if not info:
            continue
        if key in layout and stat.S_ISDIR(info.st_mode):
            children.append((path, layout[key]))
        elif stat.S_ISREG(info.st_mode) and info.st_size <= 64 * 1024**2:
            # Unknown filenames qualify only at the exact supported byte count.
            named = key in ("gtaivexe", "gta4exe", "defaultxex", "gtaivxex", "gta4xex")
            if named or info.st_size == SIZE:
                yield path, named
    for directory, children_layout in children:
        yield from _candidates(directory, children_layout)


def _fingerprint(path):
    with path.open("rb") as stream:
        magic = stream.read(4)
        stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest(), magic


def locate(folder: Path) -> Path:
    """Return the actual pinned EXE, even if a different edition is active."""
    folder = Path(folder)
    info = _local(folder)
    problem = None
    if info and stat.S_ISDIR(info.st_mode):
        for path, named in _candidates(folder.resolve(), _LAYOUTS):
            digest, magic = _fingerprint(path)
            if digest == SHA256:
                return path
            if named and problem is None:
                profile = "Xbox XEX" if magic in (b"XEX1", b"XEX2") else OTHER.get(digest, "PC")
                problem = f"{profile} · {digest[:12]}"
    if problem:
        raise ValueError(f"Unsupported GTAIV.exe. {problem}. Select PC Complete Edition 1.2.0.59 ({SHA256[:12]}).")
    raise ValueError("No compatible GTAIV.exe was found.")
