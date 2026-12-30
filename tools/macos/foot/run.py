"""One private technical Mac take. No standard scene, camera or teleport markers."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

from stage import FIELDS, ROOT, changes, lock, require, role_dir

sys.path.insert(0, str(ROOT/"fold8/checks"))
import iv_save


def stamp():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)//1_000_000


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(slot, pin, expected):
    require(expected in (1, 2), "unexpected campaign")
    require(slot.is_file() and not slot.is_symlink() and slot.stat().st_nlink==1
            and slot.stat().st_size <= 16 << 20, "expected independent slot")
    data = slot.read_bytes()
    info = iv_save.inspect(data)
    require(info["sha256"] == pin, "slot changed")
    pos = iv_save.HEADER
    for _ in range(13):
        pos += struct.unpack_from("<I", data, pos+5)[0]
    stats = struct.unpack_from("<ii", data, pos+5+0x6C+4*iv_save.MISSIONS_PASSED)
    require(stats == (expected, 0), "unexpected campaign counters")


def unchanged(path, source, copy, pin, expected):
    require(list(path.rglob("SGTA4*")) == [copy] and copy.resolve()==copy
            and not source.samefile(copy), "unexpected campaign files")
    for slot in (source, copy):
        validate(slot, pin, expected)
    for name in ("fold-teleport*", "fold-pass953*", "fold-park*", "fold-play*", "camera.txt"):
        require(not list(path.glob(name)), "unrelated scenario")


def send(path, when, x, y):
    (path/"p1.tmp").write_text(f"{when} {x:.7f} {y:.7f}\n")
    os.replace(path/"p1.tmp", path/"p1.txt")


def record(bench, paths, path, pilot):
    from rage_report import SIZE, DEVICE_LOST
    cmd = [paths["host"], paths["game"], path, paths["vk"], *map(str, SIZE), "1"]
    env = {k:v for k,v in os.environ.items()
           if not k.startswith(("GTA4_", "DW8_", "DXVK_", "VK_", "MVK_", "DYLD_", "SDL_"))}
    env["GTA4_RAGE_STRIDE"] = "0"
    logfile = path/"main.log"
    queue, end = True, stamp()+900000
    offset = check = 0
    table = path/"fold-drive.csv"
    tail = b""
    with logfile.open("xb") as log, logfile.open("rb") as monitor, (path/"input.csv").open("x") as trace:
        with subprocess.Popen(cmd, env=env, stdout=log, stderr=log) as child:
            try:
                while child.poll() is None and not (path/"fold-drive.result").exists():
                    require(not (path.parent/"stop").exists() and not (path/"stop").exists(), "cancelled")
                    chunk = tail + monitor.read()
                    tail = chunk[-80:]
                    require(DEVICE_LOST not in chunk, "lost Vulkan device")
                    if queue and b"MacVisual admitted limit=1 slot=0 pad=off" in chunk:
                        queue, end = False, stamp()+300000
                    require(stamp()<end, "queue timeout" if queue else "guest timeout")
                    if stamp()>=check:
                        require(shutil.disk_usage(path).free>2*1024**3, "less than 2 GiB free")
                        check = stamp()+500
                    if table.exists() and table.stat().st_size>offset:
                        with table.open() as f:
                            f.seek(offset)
                            for line in f:
                                if not line.endswith("\n"):
                                    break
                                offset += len(line)
                                if line.rstrip()==FIELDS:
                                    continue
                                row = dict(zip(FIELDS.split(","), line.rstrip().split(","), strict=True))
                                t = int(row["stamp"])
                                require(0<=stamp()-t<200, "stale pose")
                                if pilot:
                                    x, y = pilot.step(row)
                                    send(path, t, x, y)
                                    print(t, pilot.i, x, y, sep=",", file=trace, flush=True)
                    time.sleep(.005)
            finally:
                try:
                    send(path, stamp(), 0, 0)
                    bench.stop(child, path)
                except (OSError, KeyboardInterrupt):
                    if child.poll() is None:
                        child.kill()
                        child.wait()
                    raise
        require(child.returncode==0 and not queue and not (path.parent/"stop").exists(), "unclean session")
    log = logfile.read_bytes()
    stops = [line for line in log.splitlines() if line.startswith((b"MacVisual done=", b"[host] Reached"))]
    require(len(stops)==1 and re.fullmatch(rb"\[host\] Reached --max-frames [1-9][0-9]* cleanly; exiting with code 0\.",
                                          stops[0]) and DEVICE_LOST not in log, "unclean guest")


def run(d, slot, pin, neutral):
    subprocess.run([d.parent/"lab", d.name, "check"], check=True)
    kit = d.parent/"source"
    sys.path.insert(0, str(kit/"tools/macos"))
    os.environ["PATH"] = str(d.parent/"base/prefix/bin")+":"+os.environ["PATH"]
    import bench
    with (d/".access").open("a+") as access:
        lock(access)
        paths = bench.verify(json.loads((d/"profile.json").read_text()))
        require(paths["runs"] == d/"local/runs" and paths["host"] == d/"mac_visual"
                and paths["slot"] == d/"input-slot" and paths["game"] == d/"local/game", "wrong stand")
        for name, modified in changes(kit):
            require((d/"src"/name).read_text()==modified, "expected prepared foot snapshot")
        expected = 2 if slot else 1
        if slot:
            require(d.name=="core" and pin and slot.resolve()==d/"foot2-copy", "expected Core's pinned copy")
        else:
            require(not pin, "pin needs a Core copy")
            slot, pin = paths["slot"], bench.SLOT
        validate(slot, pin, expected)
        with (paths["runs"]/".queue").open("a+") as queue:
            lock(queue)
            session = Path(tempfile.mkdtemp(prefix="walk-", dir=paths["runs"]))
            queue.truncate(0)
            queue.write(session.name+"\n")
            queue.flush()
            mode = "foot"+str(expected)
            path = session/mode
            path.mkdir()
            print(path, flush=True)
            docs = path/"documents/Rockstar Games"
            copy = docs/"GTA IV/Profiles/F0000001/SGTA411"
            for src, dst in ((slot, copy), (paths["social"], docs/"Social Club"/paths["social"].name)):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            unchanged(path, slot, copy, pin, expected)
            (path/".mac-visual").touch()
            (path/"fold-drive").write_text(mode)
            from pilot import Pilot
            host = bench.checksum(paths["host"])
            try:
                record(bench, paths, path, None if neutral else Pilot())
            finally:
                unchanged(path, slot, copy, pin, expected)
                require(bench.checksum(paths["host"])==host, "host changed")
            result = (path/"fold-drive.result").read_text().strip()
            print(result, flush=True)
            from evidence import verify, idle, steering
            summary = (idle if neutral else verify)(path, expected)
            if not neutral:
                summary.update(steering(path))
            receipt = dict(mode=mode, neutral=neutral, binary=host, slot=pin, summary=summary,
                           files={key:checksum(path/key) for key in
                                  ("main.log", "fold-drive.csv", "fold-drive.result", "input.csv")})
            (path/"foot.json").write_text(json.dumps(receipt, indent=2)+"\n")
            print(summary)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("role", type=Path)
    cli.add_argument("--copy", type=Path)
    cli.add_argument("--sha")
    cli.add_argument("--neutral", action="store_true")
    args = cli.parse_args()
    run(role_dir(args.role), args.copy, args.sha, args.neutral)
