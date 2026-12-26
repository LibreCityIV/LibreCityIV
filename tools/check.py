"""Run the public checks from a fresh clone. No network, compiler or game required."""
from pathlib import Path
import re
import subprocess
import sys

import base

ROOT = base.ROOT


def check_tree():
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT,
                                          text=True).split("\0")) - {""}
    sources = set(base.manifest())
    if sources & tracked:
        sys.exit(f"Upstream files in index: {sorted(sources & tracked)}")
    ignored = subprocess.check_output(["git", "check-ignore", "--no-index", "--stdin"], cwd=ROOT,
                                      text=True, input="\n".join(sorted(sources)) + "\n")
    if set(ignored.splitlines()) != sources:
        sys.exit("Imported files must be ignored")
    count = 0
    for name in sorted(tracked):
        path = ROOT / name
        if name.startswith("upstream/edits/") and (
                not name.endswith(".diff") or name.removeprefix("upstream/edits/").removesuffix(".diff") not in sources):
            sys.exit(f"Unknown upstream edit: {name}")
        if (path.is_symlink() or name.startswith(("analysis/", "build/", "generated/", "game_data/"))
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


if __name__ == "__main__":
    check_tree()
    run("tools", "base_test.py")
    run("fold8/checks", "-m", "unittest", "cadence_test", "iv_save_test", "batch_perf_test")
    run("fold8/evidence", "report.py")
