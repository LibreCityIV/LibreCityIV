"""Distribution policy for data files, separate from the user's selection."""
from pathlib import Path
import os
import subprocess
import sys
import hashlib

# No web sessions, credentials, site scraping or third-party mirrors.
FF = "https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/releases/"
VF = "https://github.com/valentyn-l/GTAIV.EFLC.Various.Fixes/releases/"
CONSOLE = "https://github.com/Tomasak/Console-Visuals/releases/"
TREES = "https://discord.com/channels/693286101686812722/1551212072711225345/1551212560999522326"
NEXUS = "https://www.nexusmods.com/gta4/mods/"
DIRECT = {
    "fusionfix": [
        (FF + "download/v5.1.2/GTAIV.EFLC.FusionFix.zip", 213539085,
         "138f4067a2d2f09df2df80c4378407ad7c742be0e3b99f090633d50820bb2450")],
    "various": [
        (VF + f"download/verified_2.5/Installation.through.Fusion.Overloader.zip.{i:03}", size, sha)
        for i, (size, sha) in enumerate((
            (1073741824, "2d08c5ebe7487ab15e59c756a9a4bd42049e4a3d1abcd20a53ed1111135bdd7d"),
            (1073741824, "8943c35e5a24ba8f1d0e851a4dff0d60b48279c79d0e46b8995f60d1274dab09"),
            (133733054, "d75187ecb002e5ddab2c6b4f6ccb38e84252727240ecab83f128399f4a18b498")), 1)],
    "anims": [(CONSOLE + "download/latest/Console.Anims.zip", 25243416,
                    "98e0df1c643fe87660550fbcd8eb05427c8a879136e98b6f9bc643fddbc973df")],
    "fences": [(CONSOLE + "download/latest/Console.Fences.zip", 1350249,
                    "201c1c88987375085a6e1e8ecbc6120983ce19b7894cabba19ad1254ce14b37f")],
    "peds": [(CONSOLE + "download/latest/Console.Peds.zip", 91869186,
                    "a16def19ab0b5156ff424ea2887ab78966d47442d02871014d8dbb4a91429c21")],
    "console-trees": [(CONSOLE + "download/latest/Console.Vegetation.zip", 13290075,
                    "2b5e59ba09f98b60842ec8ca64a1dd34779e58e4a9e6891d92413de27c39075d")],
}
# Author pages that require a browser. Never automate a login or a download gate.
BROWSER = {
    "ray": (959, "Ray Boccino Shirt Fix"),
    "roads": (846, "Vanilla Friendly Roads"),
    "clothing": (1354, "Clothing Props Fix Overhaul"),
    "statue": (1756, "Statue of Happiness LOD Fix"),
    "grass": (1489, "Better Procedural Grass"),
    "graffiti": (1021, "Restored Graffiti"),
    "glass": (845, "Project Glass"),
    "interiors": (910, "More Visible Interiors"),
    "radar": (456, "UHD Vanilla Map and Radar"),
    "misc": (357, "Higher Resolution Miscellaneous Pack"),
    "vehicles": (282, "Complete Edition Vehicle Pack"),
    "vegetation": (806, "Restored Vegetation"),
}
# Only the private --modpack mode can copy these files. Public builds use --catalog.
BUNDLED = {"trees", "ray", "roads",
           "anims", "fences", "peds", "console-trees"}


def request(key, name):
    if key in BROWSER:
        number, title = BROWSER[key]
        hint_en, hint_ru = {
            "clothing": ("IV 1.1 · Clothing Props Fix Overhaul", "IV 1.1 · Clothing Props Fix Overhaul"),
            "statue": ("StatueLODFix · main file", "StatueLODFix · основной файл"),
            "vehicles": ("Complete Edition · without LibertyCityPlates", "Complete Edition · без LibertyCityPlates"),
            "graffiti": ("Version 1.2", "Версия 1.2"),
            "interiors": ("Version 2.0", "Версия 2.0"),
            "vegetation": ("Version 1.0", "Версия 1.0"),
        }.get(key, (title, title) if title != name else ("Main file", "Основной файл"))
        return dict(name=name, url=f"{NEXUS}{number}?tab=files", hint_en=hint_en, hint_ru=hint_ru)
    if key == "various":
        return dict(name=name, url=VF + "tag/verified_2.5",
                    hint_en="Fusion Overloader · all three ZIP parts",
                    hint_ru="Fusion Overloader · все три части ZIP")
    if key == "fusionfix":
        return dict(name=name, url=FF + "tag/v5.1.2",
                    hint_en="GTAIV.EFLC.FusionFix.zip", hint_ru="GTAIV.EFLC.FusionFix.zip")
    if key == "trees":
        return dict(name=name, url=TREES, hint_en="Better Tree LODs · nidzo (Discord)",
                    hint_ru="Better Tree LODs · nidzo (Discord)")
    if key in DIRECT:
        filename = DIRECT[key][0][0].rsplit("/", 1)[1]
        return dict(name=name, url=CONSOLE + "tag/latest", hint_en=filename, hint_ru=filename)
    return dict(name=name, url=None, hint_ru="Выберите папку с модом", hint_en="Select the mod folder")


def _linux_transfer(url, target, size, report, stop):
    """Use the bundled interpreter and system CA roots even without curl."""
    from http.client import HTTPException
    from urllib.request import HTTPRedirectHandler, build_opener

    class HTTPSOnly(HTTPRedirectHandler):
        max_redirections = 5

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not newurl.startswith("https://"):
                raise ValueError("Expected HTTPS download.")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    if not url.startswith("https://"):
        raise ValueError("Expected HTTPS download.")
    try:
        with build_opener(HTTPSOnly()).open(url, timeout=15) as response, target.open("xb") as out:
            done = 0
            while True:
                stop()
                block = response.read(min(1024 * 1024, size - done + 1))
                if not block:
                    break
                done += len(block)
                if done > size:
                    raise ValueError("Unexpected download size.")
                out.write(block)
                report(done)
    except HTTPException as exc:
        raise OSError("Official download unavailable.") from exc


def transfer(url, target, size, report, stop):
    """Use OS trust roots. Do not load per-user curl configuration or execute payloads."""
    if sys.platform == "linux":
        return _linux_transfer(url, target, size, report, stop)
    windows = sys.platform == "win32"
    curl = Path(os.environ["SystemRoot"]) / "System32/curl.exe" if windows else Path("/usr/bin/curl")
    command = [curl, "-q", "--fail", "--silent", "--location", "--max-redirs", "5",
               "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "15",
               "--speed-limit", "1024", "--speed-time", "40", "--max-filesize", str(size),
               "--output", target.name, url]
    with subprocess.Popen(command, cwd=target.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW if windows else 0) as process:
        try:
            while process.poll() is None:
                stop()
                n = target.stat().st_size if target.exists() else 0
                if n > size:
                    raise ValueError("Unexpected download size.")
                report(n)
                try:
                    process.wait(timeout=.25)
                except subprocess.TimeoutExpired:
                    pass
        except BaseException:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise
        if process.returncode:
            raise OSError("Official download unavailable.")


def fetch(key, directory, report, stop):
    """The first part is also the entry point of a split ZIP."""
    parts = DIRECT[key]
    total = sum(size for _, size, _ in parts)
    done = 0
    for url, size, digest in parts:
        stop()
        target = directory / url.rsplit("/", 1)[1]
        transfer(url, target, size, lambda n: report("download", done + n, total), stop)
        if target.stat().st_size != size:
            raise ValueError("Incomplete download.")
        h = hashlib.sha256()
        with target.open("rb") as stream:
            while block := stream.read(1024 * 1024):
                stop()
                h.update(block)
        if h.hexdigest() != digest:
            raise ValueError("Unexpected download digest.")
        done += size
        report("download", done, total)
    return directory / parts[0][0].rsplit("/", 1)[1]
