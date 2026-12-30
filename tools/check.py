"""Run the public checks from a fresh clone. No network, compiler or game required."""
import csv
from html import escape
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def check_overviews(*, sync=False):
    """Keep both project overviews on Pages in sync with their READMEs."""
    releases = "https://github.com/LibreCityIV/LibreCityIV/releases/"
    manifest = json.loads((ROOT / ".recomp.json").read_text(encoding="utf-8"))
    tags = [row["url"] for row in manifest["links"] if row["url"].startswith(releases + "tag/builder-v")]
    if len(tags) != 1:
        sys.exit("Expected one public Builder release in .recomp.json")
    version = tags[0].rsplit("/", 1)[1]
    downloads = [tags[0]] + [
        f"{releases}download/{version}/LibreCity-IV-Builder-{asset}"
        for asset in ("macOS-arm64.zip", "Windows-x64.zip", "Linux-x64.tar.gz")
    ]
    for source, target in (("README.md", "site/index.html"), ("docs/ru.md", "site/ru.html")):
        text = (ROOT / source).read_text(encoding="utf-8")
        page = ROOT / target
        original = page.read_text(encoding="utf-8")
        updated = original
        for section in ("builder", "progress", "lab", "weather", "mods", "roadmap"):
            anchor = f'<a id="{section}"></a>'
            if anchor not in text:
                sys.exit(f"Missing {section} in {source}")
            summary = text.split(anchor, 1)[1].split('<a id="', 1)[0]
            pattern = (r"^\| \*\*(.+?)\*\* \| (.+) \|$" if section == "roadmap"
                       else r"^- \*\*(.+?)\*\* — (.+)$")
            rows = re.findall(pattern, summary, re.M)
            begin = updated.index(f'id="{section}"')
            end = updated.index("</section>", begin)
            heading = re.search(r"^## (.+)$", summary, re.M)
            if not heading:
                sys.exit(f"Missing {section} heading in {source}")
            block = re.sub(r"(<h2>)[^<]+", lambda m: m[1] + escape(heading[1]), updated[begin:end], count=1)
            marker = r"<h3>[^<]+</h3><p>[^<]+</p>"
            if not rows or len(rows) != len(re.findall(marker, block)):
                sys.exit(f"Check the {section} entries in {source} and {target}")
            if section == "builder":
                for url in downloads:
                    if summary.count(f"]({url})") != 1 or block.count(f'href="{url}"') != 1:
                        sys.exit(f"Check the Builder download in {source} and {target}: {url}")
            if section == "mods":
                intro = re.search(r"^## .+\n\n([^\n]+)\n\n- ", summary, re.M)
                if not intro or not re.search(r"</h2>\s*<p>[^<]+</p>", block):
                    sys.exit(f"Missing community mod introduction in {source} or {target}")
                block = re.sub(r"(</h2>\s*<p>)[^<]+", lambda m: m[1] + escape(intro[1]), block, count=1)
            items = iter(f"<h3>{escape(title)}</h3><p>{escape(body[0].upper() + body[1:])}</p>"
                         for title, body in rows)
            updated = updated[:begin] + re.sub(marker, lambda _: next(items), block) + updated[end:]
        if original != updated:
            if not sync:
                sys.exit(f"Refresh {target} from {source}: python3 -B tools/check.py --sync-overview")
            page.write_text(updated, encoding="utf-8")


def check_public_links(tracked):
    # The catalog and Pages use absolute GitHub URLs. Check them against this clone.
    manifest = json.loads((ROOT / ".recomp.json").read_text(encoding="utf-8"))
    links = [row["url"] for row in manifest["links"]]
    for name in sorted(tracked):
        if not (name.startswith("site/") and name.endswith(".html")):
            continue
        page = ROOT / name
        for url in re.findall(r'(?:href|src)="([^"]+)"', page.read_text(encoding="utf-8")):
            links.append(page.name + url if url.startswith("#") else url)
    base = "https://github.com/LibreCityIV/LibreCityIV/blob/main/"
    for url in links:
        if url.startswith(base):
            path, _, anchor = url.removeprefix(base).partition("#")
        elif url.startswith("https://"):
            continue
        else:
            page, _, anchor = url.partition("#")
            path = "site/" + (page or "index.html")
        if path not in tracked:
            sys.exit(f"Broken project website or catalog link: {url}")
        if anchor and f'id="{anchor}"' not in (ROOT / path).read_text(encoding="utf-8"):
            sys.exit(f"Broken project website or catalog link: {url}")


def check_site_charts(tracked):
    images = {}
    for name in sorted(tracked):
        if name.startswith("site/") and name.endswith(".svg"):
            try:
                images[name] = ET.parse(ROOT / name).getroot()
            except ET.ParseError as error:
                sys.exit(f"Invalid XML in {name}: {error}")

    # The chart groups the two control bars, then the two ordered bars.
    with (ROOT / "fold8/evidence/ordered-cpu.csv").open(encoding="utf-8") as file:
        times = {row["run"]: float(row["process_cpu_ms_per_interval"])
                 for row in csv.DictReader(file)}
    cpu = images["site/arm64.svg"]
    bars = [float(node.get("width")) for node in cpu.findall(".//{*}g/{*}rect")]
    expected = [times[name] for name in ("quality01", "quality02", "ordered01", "ordered02")]
    if bars != [round(ms * 4, 2) for ms in expected]:
        sys.exit("Check the CPU bars against ordered-cpu.csv")
    labels = ["".join(node.itertext()) for node in cpu.findall(".//{*}text")]
    for before, after in zip(expected[:2], expected[2:]):
        if f"{before:.2f} → {after:.2f}" not in labels:
            sys.exit("Check the CPU chart labels against ordered-cpu.csv")
        reduction = f"{100 * (1 - after / before):.1f}%"
        for name, value in (("README.md", reduction), ("docs/ru.md", reduction.replace(".", ","))):
            if value not in (ROOT / name).read_text(encoding="utf-8"):
                sys.exit(f"Check the paired CPU reduction in {name}")

    evidence = (ROOT / "fold8/evidence/README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| \[(long0[1-4])\][^|]*\| ([\d,.]+) s \|", evidence, re.M)
    if [run for run, _ in rows] != ["long01", "long02", "long03", "long04"]:
        sys.exit("Expected four measured drives in fold8/evidence/README.md")
    page = (ROOT / "site/results.html").read_text(encoding="utf-8")
    timers = re.findall(r'aria-controls="(long0[1-4])".*?--seconds:([\d.]+)".*?<b>(\d+:\d+)</b>', page)
    expected = []
    for run, value in rows:
        seconds = float(value.replace(",", ""))
        minute, second = divmod(round(seconds), 60)
        expected.append((run, seconds, f"{minute:02}:{second:02}"))
    if [(run, float(duration), time) for run, duration, time in timers] != expected:
        sys.exit("Interactive drive times disagree with fold8/evidence/README.md")
    log = (ROOT / "fold8/STATUS.md").read_text(encoding="utf-8")
    resume = log.split('<a id="lab-resume-dma"></a>')[-1].split('<a id=', 1)[0]
    times = re.findall(r"^\| 0[3-6] [AB] \| [^|]+\| [^|]+\| [^|]+\| ([0-9.]+) \|", resume, re.M)
    chart = images["site/resume.svg"]
    bars = sorted(chart.findall(".//{*}g/{*}rect"), key=lambda bar: int(bar.get("y")))
    values = [float(bar.get("width")) for bar in bars]
    if (len(times) != 4 or values != [float(t) * 2 for t in times]
            or times != [node.text for node in chart.findall(".//{*}text")][-4:]):
        sys.exit("Check the fullscreen resume bars and labels against the Android log")
    section = log.split('<a id="lab-21"></a>')[-1].split('<a id=', 1)[0]
    sample = re.search(r"^\| [\d,.]+ s \| ([\d.]+) \| [\d,]+ \| ([\d.]+) / [^|]+\| [^|]+\| ([\d.]+) \|", section, re.M)
    if not sample:
        sys.exit("Missing long04 display intervals in the project log")
    fps, median, worst = sample.groups()
    for suffix in ("", "-ru"):
        drives, pacing = f"site/drives{suffix}.svg", f"site/pacing{suffix}.svg"
        if drives not in images or pacing not in images:
            sys.exit(f"Missing tracked chart: {drives} or {pacing}")
        groups = images[drives].findall(".//{*}g[@data-run]")
        if [g.get("data-run") for g in groups] != [run for run, _ in rows]:
            sys.exit(f"Drive labels disagree with the evidence in {drives}")
        for group, (run, seconds, time) in zip(groups, expected):
            widths = [bar.get("width") for bar in group.findall("{*}rect")]
            if (time not in group.itertext()
                    or widths != ["450", f"{seconds * 450 / 1260:.2f}"]):
                sys.exit(f"Wrong measured time or bar width for {run} in {drives}")
        bars = [float(node.get("width")) for node in images[pacing].findall(".//{*}g/{*}rect")]
        labels = " ".join(node.text or "" for node in images[pacing].findall(".//{*}text")).replace(",", ".")
        # A millisecond spans three units on the interval chart.
        if (bars != [round(float(value) * 3, 2) for value in (median, worst)]
                or any(value not in labels for value in (median, worst, fps))):
            sys.exit(f"Check the interval chart against long04 in {pacing}")


def check_tree():
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT,
                                          text=True).split("\0")) - {""}
    ignored = subprocess.check_output(
        ["git", "ls-files", "-ci", "--exclude-from=.gitignore", "-z"], cwd=ROOT, text=True)
    if ignored:
        sys.exit(f"Tracked private or build files: {ignored.split(chr(0))[:-1]}")
    check_public_links(tracked)
    check_site_charts(tracked)
    # Check the files Android and the Mac harness compile, even on a host without an NDK.
    inventory = (ROOT / "cmake/Runtime.cmake").read_text()
    inventory += (ROOT / "android/app/src/main/cpp/CMakeLists.txt").read_text()
    runtime = re.findall(r'"\$\{GTA4_RUNTIME_DIR\}/([^"]+\.(?:c|cpp))"', inventory)
    required = {"CMakeLists.txt", "android/app/src/main/AndroidManifest.xml",
                "android/app/src/main/cpp/CMakeLists.txt", "android/app/src/main/cpp/jni_bridge.cpp",
                "android/app/src/main/java/com/gta4recomp/MainActivity.kt",
                "tools/lift/gta4_lift.py", "tools/lift/export_gta4_cfg.py",
                *("runtime/" + name for name in runtime)}
    if not runtime:
        sys.exit("No runtime sources found in the CMake inventory")
    if not required <= tracked:
        sys.exit(f"Missing sources in checkout: {sorted(required - tracked)}")
    count = 0
    for name in sorted(tracked):
        path = ROOT / name
        if (path.is_symlink() or not path.is_file()
                or name.startswith(("analysis/", "build/", "generated/", "lifted/", "game_data/"))
                or path.name.startswith(("SGTA", "chat-")) or path.suffix.lower() in {
                    ".apk", ".exe", ".dll", ".img", ".rpf", ".p12", ".sav", ".asi", ".bin",
                    ".zip", ".so", ".a", ".o", ".gxt", ".jks", ".keystore", ".bik", ".log"}):
            sys.exit(f"Unexpected public file: {name}")
        data = path.read_text(encoding="utf-8")
        if "\0" in data or re.search(r"/(?:Users|home)/[^/\s]+/|-----BEGIN [A-Z ]*PRIVATE KEY-----", data):
            sys.exit(f"Binary data or private material in {name}")
        if path.suffix != ".md":
            continue
        anchors = re.findall(r'<a id="([^"]+)"', data)
        if len(anchors) != len(set(anchors)):
            sys.exit(f"Duplicate section identifier in {name}")
        for link in re.findall(r"\]\(([^)]+)\)", data):
            if link.startswith("https://"):
                continue
            url, _, anchor = link.partition("#")
            dest = (path.parent / url).resolve() if url else path
            rel = dest.relative_to(ROOT).as_posix()
            if dest.is_dir():
                valid = any(key.startswith(rel + "/") for key in tracked)
            else:
                valid = rel in tracked and dest.is_file()
            if not valid or (anchor and f'id="{anchor}"' not in dest.read_text()):
                sys.exit(f"Broken link in {name}: {link}")
            count += 1
    print(f"Checked {len(tracked)} tracked paths and {count} local links", flush=True)


def run(folder, *args):
    subprocess.run([sys.executable, "-B", *args], cwd=ROOT / folder, check=True)


if __name__ == "__main__":
    check_overviews(sync=sys.argv[1:] == ["--sync-overview"])
    check_tree()
    run("tools/audit", "boundaries.py", "--check-core")
    run("fold8/checks", "-m", "unittest", "cadence_test", "iv_save_test", "batch_perf_test",
        "sf_frames_test", "fixture_match_test",
        "scene_passes_test", "frame_diff_test", "rain_paths_test", "iv_ripple_draw_test",
        "rain_xml_test", "assets_test", "ce_test")
    if sys.version_info >= (3, 11):  # Builder uses hashlib.file_digest.
        run("builder", "-m", "unittest", "discover", "-p", "test_*.py")
    run("fold8/evidence", "report_test.py")
    run("fold8/evidence", "report.py", "--lab")
    print("Earlier drives, 22 December 2026 · gaps >49.9 ms / intervals and share", flush=True)
    run("fold8/evidence", "report.py")
