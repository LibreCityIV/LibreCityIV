"""Run the public checks from a fresh clone. No network, compiler or game required."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def check_public_links(tracked):
    # The catalog and Pages use absolute GitHub URLs. Check them against this clone.
    manifest = json.loads((ROOT / ".recomp.json").read_text(encoding="utf-8"))
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    links = [row["url"] for row in manifest["links"]]
    links.extend(re.findall(r'(?:href|src)="([^"]+)"', html))
    base = "https://github.com/LibreCityIV/LibreCityIV/blob/main/"
    for url in links:
        if url.startswith(base):
            path = url.removeprefix(base).partition("#")[0]
        elif url.startswith("https://"):
            continue
        else:
            path = "site/" + url
        if path not in tracked:
            sys.exit(f"Broken project website or catalog link: {url}")


def check_tree():
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT,
                                          text=True).split("\0")) - {""}
    ignored = subprocess.check_output(
        ["git", "ls-files", "-ci", "--exclude-from=.gitignore", "-z"], cwd=ROOT, text=True)
    if ignored:
        sys.exit(f"Tracked private or build files: {ignored.split(chr(0))[:-1]}")
    check_public_links(tracked)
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


def check_staged_tools():
    # A fresh Actions checkout has an empty diff. Run every group there.
    names = subprocess.check_output(["git", "diff", "--cached", "--no-renames", "--name-only", "-z"],
                                    cwd=ROOT)
    staged = set(os.fsdecode(names).split("\0"))
    all_groups = os.environ.get("GITHUB_ACTIONS") == "true" or "tools/check.py" in staged
    if all_groups or staged.intersection({"tools/team.py", "tools/team_test.py"}):
        run("tools", "team_test.py")
    checks = {name.removeprefix("fold8/checks/") for name in staged if name.startswith("fold8/checks/")}
    if (all_groups or checks.intersection({"build_record.py", "drive_series.py"})
            or any(name.startswith("native_") for name in checks)):
        run("fold8/checks", "-m", "unittest", "native_identity_test", "native_series_test")
    if all_groups or checks.intersection({"copy_order.py", "copy_order_test.py", "playground_perfetto.py"}):
        run("fold8/checks", "copy_order_test.py")
    if all_groups or any(name.startswith(("tools/macos/", "host_pc/visual/")) or name in {
            "cmake/MacVisual.cmake", "android/app/src/main/cpp/CMakeLists.txt"} for name in staged):
        run("tools/macos", "-m", "unittest", "rage_run_test", "rage_report_test")


if __name__ == "__main__":
    check_tree()
    run("tools/audit", "boundaries.py", "--check-core")
    run("fold8/checks", "-m", "unittest", "cadence_test", "iv_save_test", "batch_perf_test",
        "scene_passes_test", "frame_diff_test", "rain_paths_test", "iv_ripple_draw_test",
        "rain_xml_test", "assets_test", "ce_test")
    check_staged_tools()
    run("fold8/evidence", "report.py")
