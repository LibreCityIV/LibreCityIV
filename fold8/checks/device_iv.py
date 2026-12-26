"""Populate a newly installed Fold8 app from a verified on-device source. Caller holds the USB reservation."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess

import assets

APP = "com.gta4recomp.fold8"
FILES = f"/sdcard/Android/data/{APP}/files"
GROUPS = ("GTAIV.exe", "common", "movies", "pc")


def iv_files(inventory):
    rows = json.loads(inventory.read_text(encoding="utf-8"))
    selected = {name: pair for name, pair in rows.items() if assets.group(name) in GROUPS}
    assets.compare(selected, json.loads(assets.REFERENCE.read_text()), GROUPS)
    assets.require(all(re.fullmatch(r"[a-zA-Z0-9._+/\-]+", name)
                       and ".." not in name.split("/") for name in selected), "Unsafe path")
    return selected


def verify(sh, rows, folder):
    result = sh(f"cd {folder} && find . -type f -print0 | xargs -0 sha256sum", timeout=300)
    found = {}
    for line in result.splitlines():
        checksum, name = line.split(maxsplit=1)
        found[name.removeprefix("./")] = checksum
    assets.require(found == {path: pair[1] for path, pair in rows.items()}, "Device copy mismatch")
    print(f"IV verified: {len(rows)} files, {sum(v[0] for v in rows.values())} bytes")


def check_owner(sh, folder):
    uid = sh(f"run-as {APP} id -u")
    assets.require(uid.isdigit(), "Missing application UID")
    other = sh(f"find {folder} ! -user {uid} -print")
    assets.require(not other, "Unexpected file owner in game directory")


def stage(sh, inventory, source):
    rows = iv_files(inventory)
    assets.require(source.startswith("/sdcard/Download/") and ".." not in source.split("/"), "Invalid source")
    assets.require(sh(f"pm path {APP}").startswith("package:"), "Install the separate APK first")
    free = int(sh("df -k /sdcard |tail -1").split()[3]) * 1024
    assets.require(free > sum(v[0] for v in rows.values()) + 4 * (1 << 30), "Not enough free storage")
    temp = FILES + "/iv.incoming"
    dest = FILES + "/game"
    sh(f"test ! -e {dest} && test ! -e {temp} && mkdir -p {FILES}")
    # Android grants the game process access by owner. A shell-created tree
    # can pass every checksum and still be unreadable by the regular app.
    sh(f"run-as {APP} mkdir {temp}")
    paths = ("\n".join(sorted(rows)) + "\n").encode()
    sh(f"cd {shlex.quote(source)} && tar -cf - -T - | run-as {APP} tar -xof - -C {temp}",
       input=paths, timeout=600)
    check_owner(sh, temp)
    verify(sh, rows, temp)
    sh(f"test ! -e {dest} && mv {temp} {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--serial", required=True, help="Reserved USB device")
    parser.add_argument("--source", help="Copy only IV from /sdcard/Download/... into an empty installation")
    args = parser.parse_args()
    adb = ["adb", "-s", args.serial]
    if not subprocess.check_output(adb + ["get-devpath"]).startswith(b"usb:"):
        parser.error("USB transport required")

    def shell(command, *, timeout=25, input=None):
        return subprocess.check_output(adb + ["shell", command], input=input, timeout=timeout).decode().strip()

    if args.source:
        stage(shell, args.inventory, args.source)
    else:
        check_owner(shell, FILES + "/game")
        verify(shell, iv_files(args.inventory), FILES + "/game")
