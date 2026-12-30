"""Data mods for GTA IV. No ASI, executables, shaders or episode overrides."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import threading
import zipfile

import sources

PREFIX = "assets/librecity/"
INDEX = PREFIX + "index.tsv"
TABLE = Path(__file__).with_name("assets.tsv")
# Stable IDs for CLI and cache. Index order lives in assets.tsv, independently of UI order.
LABELS = (
    ("fusionfix", "FusionFix 5.1.2 · IMG", True,
     "Исправления моделей и текстур. Без ASI и постобработки.",
     "Model and texture fixes. No ASI or post-processing."),
    ("various", "Various Fixes 2.5", True,
     "Исправляет ошибки геометрии, коллизий и размещения объектов.",
     "Fixes geometry, collision and misplaced objects around the city."),
    ("clothing", "Clothing Props Fix", True,
     "Исправляет отображение аксессуаров на одежде.",
     "Corrects how clothing accessories appear."),
    ("ray", "Ray’s Shirt", True, "Исправляет рубашку Рэя.", "Fixes Ray’s shirt."),
    ("statue", "Statue LOD", True, "Исправляет вид Статуи Счастья издалека.",
     "Corrects the distant model of the Statue of Happiness."),
    ("trees", "Better Tree LODs", True, "Сглаживает переход между ближними и дальними моделями деревьев.",
     "Reduces visible changes as distant trees come into view."),
    ("roads", "Vanilla Friendly Roads", False, "Заменяет текстуры дорожного покрытия.",
     "Replaces road surface textures."),
    ("graffiti", "Restored Graffiti", False, "Возвращает граффити на стены города.",
     "Restores graffiti on city walls."),
    ("vegetation", "Restored Vegetation", False, "Возвращает недостающую растительность.",
     "Restores missing vegetation."),
    ("grass", "Better Grass", False, "Меняет внешний вид травы.", "Changes the appearance of grass."),
    ("glass", "Project Glass", False, "Меняет оформление окон и витрин.",
     "Changes windows and storefront glass."),
    ("interiors", "More Visible Interiors", False, "Делает интерьеры заметнее с улицы.",
     "Makes interiors more visible from the street."),
    ("misc", "Ash HiRes Misc", False, "Повышает детализацию текстур городских объектов.",
     "Adds higher-resolution textures to city props."),
    ("vehicles", "Ash HiRes Vehicles", False, "Добавляет текстуры машин в высоком разрешении.",
     "Adds higher-resolution vehicle textures."),
    ("radar", "Radar", False, "Заменяет текстуры мини-карты.", "Replaces minimap textures."),
    ("anims", "Console Animations", False, "Возвращает анимации из консольной версии.",
     "Restores animations from the console version."),
    ("fences", "Console Fences", False, "Заменяет ограды консольными вариантами.",
     "Uses fences from the console version."),
    ("peds", "Console Pedestrians", False, "Возвращает консольный облик прохожих.",
     "Restores the console appearance of pedestrians."),
    ("console-trees", "Console Vegetation", False, "Меняет растительность на консольный вариант.",
     "Uses vegetation from the console version."),
)
IDS = tuple(row[0] for row in LABELS)
DEFAULTS = tuple(row[0] for row in LABELS if row[2])


@dataclass(frozen=True)
class Asset:
    owners: frozenset
    kind: str
    size: int
    sha: str
    path: str

    def line(self):
        return f"{self.kind}\t{self.size}\t{self.sha}\t{self.path}\n"


def assets():
    items = []
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        key, kind, size, sha, path = line.split("\t")
        owners = frozenset(key.split("+"))
        if not (owners <= set(IDS) and re.fullmatch(r"[a-f0-9]{64}", sha)
                and re.fullmatch(r"update/[A-Za-z0-9 ._+()/-]{1,126}", path)
                and all(part not in ("", ".", "..") for part in path.split("/"))
                and 0 < int(size) <= 1_600_000_000
                and ((kind == "img" and path.endswith(".img")) or
                     (kind == "file" and Path(path).suffix in {".dat", ".ide", ".ipl", ".wpl"}))):
            raise ValueError("Invalid Builder asset list.")
        items.append(Asset(owners, kind, int(size), sha, path))
    return items


def select(ids):
    chosen = frozenset(ids)
    if chosen - set(IDS):
        raise ValueError("Unknown mod: " + ", ".join(sorted(chosen - set(IDS))))
    result = {}
    if chosen:
        for item in assets():
            if item.owners <= chosen:
                # The three shared IDEs have separate VF, MVI and combined versions.
                name = item.path.lower()
                if name not in result or len(item.owners) > len(result[name].owners):
                    result[name] = item
        if not result or sum(a.size for a in result.values()) > 3_900_000_000:
            raise ValueError("Invalid Builder pack size.")
    return tuple(result.values())


def catalog(base):
    if not (base / "mods").is_dir():
        return []
    return [dict(id=key, name=name, default=enabled, ru=ru, en=en,
                 size=sum(a.size for a in select([key])))
            for key, name, enabled, ru, en in LABELS]


def index(items):
    return ("fold8-mod-1\tdata\n" + "".join(a.line() for a in items)).encode("ascii")


def expected(items):
    if not items:
        return {}
    return {INDEX: hashlib.sha256(index(items)).hexdigest(),
            **{PREFIX + a.sha: a.sha for a in items}}


_zip_lock = threading.Lock()


@contextmanager
def apk_writer(path):
    # CPython defaults to a signed 31-bit offset. Android requires plain ZIP32,
    # including for an APK between 2 and 4 GiB. Never emit a ZIP64 record.
    with _zip_lock:
        before = zipfile.ZIP64_LIMIT
        try:
            zipfile.ZIP64_LIMIT = 0xffffffff
            with zipfile.ZipFile(path, "a", allowZip64=False) as archive:
                yield archive
        finally:
            zipfile.ZIP64_LIMIT = before


def aligned(archive, name, size):
    entry = zipfile.ZipInfo(name)
    entry.file_size = size
    pad = -(archive.fp.tell() + 30 + len(name.encode("ascii"))) % 4
    if pad:
        entry.extra = struct.pack("<HH", 0xcafe, pad) + bytes(pad)
    return entry


def append(archive, directory, items, report, stop, cache=None):
    if not items:
        return
    total = sum(a.size for a in items)
    done = 0
    data = index(items)
    archive.writestr(aligned(archive, INDEX, len(data)), data)
    seen = set()
    for item in items:
        if item.sha in seen:
            continue
        seen.add(item.sha)
        stop()
        location = directory if item.owners <= sources.BUNDLED or cache is None else cache
        path = location / item.sha
        if cache is not None and location == directory and not path.is_file():
            path = cache / item.sha
        if not path.is_file() or path.is_symlink() or path.stat().st_size != item.size:
            raise ValueError("Missing or incomplete mod: " + item.path)
        h = hashlib.sha256()
        entry = aligned(archive, PREFIX + item.sha, item.size)
        with path.open("rb") as src, archive.open(entry, "w") as dst:
            while block := src.read(1024 * 1024):
                stop()
                h.update(block)
                dst.write(block)
                done += len(block)
                report("mods", done, total)
        if h.hexdigest() != item.sha:
            raise ValueError("Damaged mod: " + item.path)
