"""Build the offline player page, refresh the mod catalog and run local checks."""
import argparse
import base64
import csv
import hashlib
import html
import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {
    "bundle": "В комплект",
    "direct": "Автозагрузка",
    "guided": "С участием игрока",
    "hold": "Отложено",
}
IDS = {
    "matched": "Есть совпадение SHA-256",
    "version": "Установлена версия",
    "named": "Известно название",
    "local": "Локальный прототип",
    "candidate": "Предположение",
}
OUTSIDE = {"base-game", "audio", "local", "unverified-map", "unverified-art",
           "unverified-text", "unverified-data"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read():
    def load(name):
        return json.loads((ROOT / "catalog" / (name + ".json")).read_text(encoding="utf-8"))
    with (ROOT / "catalog/files.tsv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    return load("mods"), load("archives"), load("audit"), rows


def path_ok(name):
    return (bool(name) and not re.search(r"[\\:\x00-\x1f]", name)
            and all(part not in ("", ".", "..") for part in name.split("/")))


def check_sha(value):
    require(re.fullmatch("[a-f0-9]{64}", value), f"Invalid SHA-256 {value!r}")


def validate(mods, pins, meta, rows):
    require(meta["scope"] == "private-audit" and meta["release_allowlist"] == [],
            "No release has been approved")
    check_sha(meta["baseline_sha256"])
    ids = {m["id"] for m in mods}
    require(len(ids) == len(mods) and not ids & OUTSIDE, "Duplicate or reserved ID")
    for m in mods:
        key = m["id"]
        require(re.fullmatch("[a-z][a-z0-9-]*", key), key)
        require(m["route"] in ROUTES and m["identity"] in IDS, key)
        require(all(m[k].strip() for k in ("name", "author", "redistribution",
                                           "modification", "note", "evidence")), key)
        for link in (m["source"], m["evidence"]):
            url = urlsplit(link)
            require(link == "lab/README.md" or (url.scheme == "https" and url.hostname
                    and not url.username and not re.search(r"[\s<>|]", link)), key)
        require(set(m["requires"]) <= ids - {key}, f"Invalid dependency {key}")
        if m["identity"] in ("candidate", "local"):
            require(m["route"] == "hold", f"Unverified item {key}")
        if m["route"] == "bundle":
            require(key in {"loader", "vegetation", "misc", "cars", "logos", "screens"},
                    f"Review rights before adding {key}")
        if m["route"] == "direct":
            require(urlsplit(m["source"]).hostname == "github.com" and
                    "/releases/tag/" in m["source"], f"Missing upstream release {key}")
    paths = {r["path"] for r in rows}
    require(len({n.casefold() for n in paths}) == len(rows), "Colliding paths")
    require(ids <= {r["group"] for r in rows}, "Missing file group")
    refs = Counter()
    flags = Counter()
    common = set()
    for r in rows:
        path = r["path"]
        require(path_ok(path) and r["group"] in ids | OUTSIDE, f"Bad row {path}")
        check_sha(r["sha256"])
        if "/audio/" in path or path == "GTAIV.exe" or path.endswith(".log"):
            require(r["group"] in {"audio", "base-game", "local"} and
                    not r["exact_reference"], f"Excluded input {path}")
        require(r["source_set"] in {"baseline", "supplement"}, path)
        seen = set(filter(None, r["exact_reference"].split(",")))
        require(seen <= (set(pins) - {"cleo"}) | {"vf-tree", "vf-zip"}, path)
        refs.update(seen)
        labels = set(filter(None, r["flags"].split(",")))
        require(labels <= {"g5", "ff-baseline", "vf-diff", "alias"}, path)
        flags.update(labels)
        if {"g5", "ff-baseline"} <= labels:
            common.add(path)
    require(sum(r["source_set"] == "baseline" for r in rows) == meta["baseline_rows"],
            "Baseline row count changed")
    require(flags["g5"] == meta["g5_rows"] and flags["ff-baseline"] == 154, "Overlay counts")
    require(sorted(common) == meta["ff_g5_overlap"] and len(common) == 6, "Lighting collision")
    require(refs["vf-tree"] == 28 and flags["vf-diff"] == 19, "Various Fixes tree")
    require(set(meta["exclusive_files"]) == {"plugins/DLSS-IV.asi", "plugins/DLSS-IV.cfg"}
            and set(meta["exclusive_providers"]) == {"FoldFSR", "DLSS-IV"}, "Provider collision")
    require(refs["vf-zip"] == 51 and
            {k for k, p in pins.items() if p["mod"] == "various"} ==
            {"various-1", "various-2", "various-3"}, "Incomplete split archive")
    for item in mods:
        if item["route"] == "direct":
            for pin in pins.values():
                if pin["mod"] == item["id"]:
                    base = item["source"].replace("/releases/tag/", "/releases/download/")
                    require(pin["url"].startswith(base + "/"), f"Release mismatch {item['id']}")
            require(any(p["mod"] == item["id"] for p in pins.values()), item["id"])
    for key, pin in pins.items():
        check_sha(pin["sha256"])
        url = urlsplit(pin["url"])
        require(pin["mod"] in ids | {"cleo"} and pin["bytes"] > 0 and
                url.scheme == "https" and url.netloc == "github.com" and
                "/releases/download/" in url.path and not url.query, key)
        require(pin["local_verified"], key)
        if pin["mod"] == "various":
            require(pin["publisher_digest"] and
                    key == f"various-{pin['part']}" and pin["parts"] == 3, key)
            continue
        if key == "cleo":
            require(pin["scope"] == "diagnostics", key)
            continue
        require(pin["matched"] == refs[key] == pin["entries"] - len(pin["other"]), key)
        if "skip" in pin:
            require(key in {"console-anims", "console-peds"} and pin["skip"] == pin["other"], key)
        require(set(pin["renamed"].values()) <= paths, key)
        require(all(path_ok(p) for p in pin["other"] + list(pin["renamed"])), key)


def archive_check(pin, path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == pin["bytes"],
            "Unexpected size or file type")
    require(digest(path) == pin["sha256"], "Archive SHA-256 mismatch")


def link(url):
    return url if url.startswith("https://") else "../" + url


def generate(mods, rows):
    lines = ["# Каталог модов", "",
             "20 декабря 2026 · [Методика](../docs/audit.md) · [Условия](../docs/rights.md) · [Все пути](files.tsv)", "",
             "В 0.3 авторские архивы скачиваются с GitHub или выбираются вручную с Nexus. Метки указывают условия распространения.",
             "У каждого мода есть ссылка на источник или на проверяемого кандидата. В подробностях указаны ограничения на изменения.", ""]
    counts = Counter(m["route"] for m in mods)
    buttons = ['<button type="button" aria-pressed="true" data-filter="all">Все <b>%d</b></button>' % len(mods)]
    blocks = []
    esc = html.escape
    for route, label in ROUTES.items():
        lines += [f"## {label} · {counts[route]}", "", "| Мод | Автор | Условие |",
                  "|---|---|---|"]
        buttons.append(f'<button type="button" data-filter="{route}" aria-pressed="false">{label} <b>{counts[route]}</b></button>')
        details = []
        for m in sorted((m for m in mods if m["route"] == route), key=lambda m: m["name"].casefold()):
            name, key = m["name"], m["id"]
            version = m["version"] or "версия не подтверждена"
            state = IDS[m["identity"]]
            source, evidence = link(m["source"]), link(m["evidence"])
            extra = f" · [Основание]({evidence})" if source != evidence else ""
            lines.append(f'| [{name}]({source}) | {m["author"]} | {m["redistribution"]}{extra} |')
            details += [f'**{name}** · {version} · {state}<br>',
                        f'{m["note"]} Изменения — {m["modification"].removesuffix(".")}.', ""]
            files = [r["path"] for r in rows if r["group"] == key or
                     (key == "solitude" and "g5" in r["flags"]) or
                     (key == "fusion" and "ff-baseline" in r["flags"])]
            links = f'<a href="{esc(source)}" rel="noreferrer">Источник ↗</a>'
            if source != evidence:
                links += f'<a href="{esc(evidence)}" rel="noreferrer">Основание ↗</a>'
            blocks.append(f"""<details class="item {route}" data-route="{route}">
<summary><span class="dot"></span><span class="who"><strong>{esc(name)}</strong><small>{esc(m["author"])}</small></span>
<span class="status">{label}</span><span class="plus" aria-hidden="true"></span></summary>
<div class="body"><small>{esc(version)} · {state}</small><p>{esc(m["note"])}</p>
<dl><dt>Распространение</dt><dd>{esc(m["redistribution"])}</dd>
<dt>Изменения</dt><dd>{esc(m["modification"])}</dd></dl>
<div class="links">{links}</div>
<details class="paths"><summary>Файлы для проверки · {len(files)}</summary><pre>{esc(chr(10).join(files))}</pre></details>
</div></details>""")
        lines += ["", "<details>", "<summary>Версии, ограничения и следующие действия</summary>", "",
                  *details, "</details>", ""]
    template = (ROOT / "site/template.html").read_text(encoding="utf-8")
    page = template.replace("<!--FILTERS-->", "\n".join(buttons)).replace("<!--CARDS-->", "\n".join(blocks))
    return {"catalog/README.md": "\n".join(lines), "site/catalog.html": page,
            "site/index.html": make_player()}


def nexus_list():
    mods, _, _, files = read()
    index = {m["id"]: m for m in mods}
    items = json.loads((ROOT / "profiles/nexus.json").read_text(encoding="utf-8"))
    seen = set()
    for item in items:
        key = item["id"]
        require(key in index and key not in seen and re.fullmatch("[a-z0-9-]+", key), key)
        seen.add(key)
        mod = index[key]
        source = mod["source"].split("?")[0]
        require(re.fullmatch(r"https://www\.nexusmods\.com/gta4/mods/[0-9]+", source), key)
        require(item.get("strict") or mod["route"] == "guided", key)
        names = {Path(f["path"]).name.lower() for f in files if f["group"] == key}
        require(item["required"] and set(item["required"]) <= names, key)
        item.update(name=mod["name"].split(" · ")[0], url=source + "?tab=files")
    return json.dumps([{k: item[k] for k in ("id", "name", "url")} for item in items], ensure_ascii=False).replace("<", "\\u003c")


def make_player():
    profile = json.loads((ROOT / "profiles/graphics.json").read_text(encoding="utf-8"))
    require(all(re.fullmatch(r"[1-9][0-9]{2,3}x[1-9][0-9]{2,3}", s) for s in profile["sizes"]), "Invalid size")
    require(profile["exe_sha256"] == read()[3][0]["sha256"], "Game version mismatch")
    note = (ROOT / "README.md").read_text(encoding="utf-8").split("## Why I started LibreCity IV\n", 1)[1]
    story = note.split("\n---\n", 1)[0].strip().split("\n\n")
    require(len(story) >= 2, "Missing founder story")
    source = (ROOT / "site/player.html").read_text(encoding="utf-8")
    link = re.search(r'\[Android\]\((https://github.com/LibreCityIV/LibreCityIV/releases/download/[^)]+\.apk)\)', (ROOT / "README.md").read_text(encoding="utf-8"))
    require(link, "Android download")
    return (source.replace("/*WINLATOR*/", (ROOT / "site/winlator.js").read_text(encoding="utf-8"))
            .replace("<!--ANDROID_URL-->", link.group(1))
            .replace("<!--QR-->", base64.b64encode((ROOT / "site/phone.png").read_bytes()).decode())
            .replace("/*MANAGER*/", (ROOT / "site/manager.js").read_text(encoding="utf-8"))
            .replace("/*SIZES*/", json.dumps(profile["sizes"]))
            .replace("/*DEVICES*/", json.dumps(json.loads((ROOT / "profiles/devices.json").read_text(encoding="utf-8")), ensure_ascii=False).replace("<", "\\u003c"))
            .replace("/*NEXUS*/", nexus_list())
            .replace("<!--MARK-->", (ROOT / "site/mark.svg").read_text(encoding="utf-8"))
            .replace("<!--ICON-->", base64.b64encode((ROOT / "site/icon.svg").read_bytes()).decode())
            .replace("<!--LICENSES-->", html.escape((ROOT / "LICENSE").read_text(encoding="utf-8")
                                    + "\n" + (ROOT / "docs/dependencies.txt").read_text(encoding="utf-8")))
            .replace("<!--STORY-->", "\n".join(f"<p>{html.escape(s)}</p>" for s in story)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate Markdown and HTML")
    parser.add_argument("--archive", nargs=2, metavar=("ID", "FILE"))
    args = parser.parse_args()
    mods, pins, meta, rows = read()
    validate(mods, pins, meta, rows)
    require(digest(ROOT / "catalog/files.tsv") == meta["inventory_sha256"], "Inventory SHA-256 mismatch")
    if args.archive:
        key, path = args.archive
        require(key in pins, "Unknown archive ID")
        archive_check(pins[key], Path(path))
        print(f"Verified {key} · SHA-256 {pins[key]['sha256']}")
    for name, value in generate(mods, rows).items():
        target = ROOT / name
        require(not target.is_symlink(), name)
        if args.write:
            target.write_text(value, encoding="utf-8")
        else:
            require(target.read_text(encoding="utf-8") == value, f"Run --write to refresh {name}")
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        sys.exit(1)
    print(f"{len(mods)} records · {len(rows)} paths · {len(pins)} archive fingerprints · no mod redistribution")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f"Audit failed · {exc}")
