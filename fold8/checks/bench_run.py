"""Run bounded CE shot lists through a trusted, external, exclusive Fold session adapter."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import bench_review
import engine_bench
import iv_trial
from pass953_inspect import require, regular
from scene_script import compile_scene

JOBS = {
    "rain-film": ("gust", "gusts", "compare", "film"),
    "road-film": ("wet", "drying", "compare", "dry", "film"),
    "wheel-film": ("ripple", "ripples", "film"),
    "wheel-base": ("A", "stock", "film"),
    "walk-film": ("ripple", "ripples", "docks", "film"),
    "walk-base": ("A", "stock", "docks", "film"),
    "drying": ("wet", "drying", "dry", "compare", "survey"),
    "gusts": ("gust", "gusts", "compare"),
    "wheel": ("ripple", "ripples"),
    "wheel-off": ("A", "stock"),
    "step": ("ripple", "ripples", "docks"),
    "step-off": ("A", "stock", "docks"),
    "wall": ("getup", "getup", "actors", "wall"),
    "wall-off": ("A", "stock", "actors", "wall"),
    "open": ("getup", "getup", "actors"),
}
# Retain the old job names above for offline inspection of existing evidence.
ARCHIVED = {"road-film", "wheel-film", "drying", "wheel", "open", "wall"}
SUITE = [("rain1", "rain-film"), ("base1", "walk-base"), ("water1", "walk-film")]


def checksum(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def write(path, obj):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def receipt(log, name):
    """Match the reservation, working profile and restoration in execution order."""
    apk, = re.findall(r"attempt "+name+r" diagnostic APK ([0-9a-f]{64})\s*$", log, re.M)
    for token in (" reserved\n", "Active default network: none", "owner 18/18", "profile 11/11",
                  "attempt "+name+" diagnostic APK "+apk, "clean stop: True", "original APK restored",
                  "profile 11/11", " verified ", "Active default network: none", "owner 18/18", " released"):
        _, found, log = log.partition(token)
        require(found, "missing or unordered session evidence " + token.strip())
    return apk


def inspect(root, name, job, scene):
    _, arm, *options = JOBS[job]
    take = root/name
    require(not take.is_symlink() and take.is_dir(), "missing take")
    log = regular(root/(name+".log"))
    apk = receipt(log.read_text(), name)
    audit = iv_trial.audit(take, arm)
    if "compare" in options and "film" in options:
        import film_audit
        audit["film"] = film_audit.audit(take, arm)
    elif "compare" in options:
        import weather_audit
        audit["phases"] = weather_audit.audit(take, arm)
    if "docks" in options:
        from scene_audit import docks
        audit["docks"] = docks(take, arm, film="film" in options)
    if job in ("wheel-film", "wheel-base"):
        from scene_audit import curve
        audit["curve"] = curve(take, arm)
    if "actors" in options:
        require("motion" in audit, "missing actor track")
    if "wall" in options:
        from scene_audit import poses
        audit["poses"] = poses(take, scene)
    files = [log, *(take/p for p in ["native.sha256", "run.log", "fold-pass953.csv", "fold-pass953.result", "take.mp4"]),
             *(take/"trace").iterdir()]
    media = {str(f.relative_to(root)): checksum(regular(f, 512*1024**2)) for f in files}
    manifest = {}
    for line in (take/"native.sha256").read_text().splitlines():
        sha, filename = line.split("  ./", 1)
        require(filename not in manifest and "/" not in filename, "bad trace receipt")
        manifest[filename] = sha
    require(manifest == {p.name: media[str(p.relative_to(root))] for p in (take/"trace").iterdir()},
            "trace differs from the device")
    return dict(apk=apk, files=media, audit=audit)


def close_failed(root, name):
    """Distinguish a refused local lock from a restored game operation."""
    require(re.fullmatch(r"[a-z]+[0-9]+", name), "bad job name")
    book = root/"receipts"
    with (book/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = book/(name+".json")
        old = json.loads(regular(path).read_text())
        require(old["state"] == "pending" and old["plan"]["id"] == name, "no pending job")
        log = regular(root/(name+".log"))
        message = log.read_text().strip()
        if (not os.path.lexists(root/name) and message.startswith("Traceback (most recent call last):")
                and " reserved" not in message and "attempt " not in message
                and "fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)" in message
                and message.endswith("BlockingIOError: [Errno 35] Resource temporarily unavailable")):
            old.update(state="failed", outcome="local-lock-busy", log=checksum(log))
            write(path, old)
            print(name, "busy before reservation")
            return
        apk = receipt(log.read_text(), name)
        outcome = regular(root/name/"fold-pass953.result").read_text().strip()
        require(re.fullmatch(r"FAIL [a-z0-9-]+", outcome), "not a recorded game failure")
        old.update(state="failed", apk=apk, outcome=outcome, log=checksum(log))
        write(path, old)
        print(name, outcome, "restoration verified")


def run(root, jobs, adapter=None, scene=None, adopt=False):
    root = root.resolve()
    require(not root.is_relative_to(Path(__file__).resolve().parents[2]), "store observations outside clone")
    require(1 <= len(jobs) <= 16 and len({name for name, _ in jobs}) == len(jobs), "invalid batch")
    catalog = engine_bench.plan()
    for name, job in jobs:
        require(re.fullmatch(r"[a-z]+[0-9]+", name) and job in JOBS, "bad job")
        require(adopt or job not in ARCHIVED, "retired job is available for offline review only")
        if "wall" in JOBS[job]:
            require(scene is not None, "wall requires a survey or scene")
            compile_scene(scene)
    root.mkdir(exist_ok=True, mode=0o700)
    book = root/"receipts"
    book.mkdir(exist_ok=True, mode=0o700)
    require(not book.is_symlink(), "invalid journal")
    with (book/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for name, job in jobs:
            switch, arm, *options = JOBS[job]
            plan = dict(id=name, job=job, arm=arm, options=options, version=1,
                        catalog=bench_review.digest(catalog["cases"]), recipe=checksum(bench_review.SHOTS),
                        scene=scene if "wall" in options else None)
            key = bench_review.digest(plan)
            file = book/(name+".json")
            old = json.loads(regular(file).read_text()) if file.exists() else {}
            if old:
                require(key == old["key"], "recipe changed, use a fresh id")
                if old["state"] == "verified" and not adopt:
                    for path, digest in old["result"]["files"].items():
                        p = root/path
                        require(p.resolve().is_relative_to(root) and checksum(regular(p, 512*1024**2)) == digest,
                                "verified observation changed")
                    print(name, "verified previously", flush=True)
                    continue
            if not adopt:
                require(not old and not any(json.loads(p.read_text())["state"] not in ("verified", "failed")
                                           for p in book.glob("*.json")), "unresolved session, audit before launch")
                require(not (root/name).exists() and not (root/(name+".log")).exists(), "use a fresh id")
                require(not (root/"STOP").exists() and not (root.parent/"STOP").exists(), "STOP")
                require(shutil.disk_usage(root).free > 2*1024**3, "insufficient disk space")
                require(adapter and adapter.is_file(), "missing session adapter")
                if "wall" in options:
                    cfg = root/(name+".json")
                    require(not cfg.exists(), "existing scene")
                    write(cfg, scene)
                write(file, dict(state="pending", plan=plan, key=key, adapter=checksum(adapter)))
                print(name, job, "started", flush=True)
                with (root/(name+".log")).open("xb") as log:
                    subprocess.run([sys.executable, "-Bu", str(adapter.resolve()), name, switch, *options],
                                   env=dict(os.environ, OUT=str(root)), stdout=log, stderr=subprocess.STDOUT,
                                   check=True)
            result = inspect(root, name, job, scene)
            write(file, dict(state="verified", plan=plan, key=key, result=result,
                             adapter=old.get("adapter") if adopt else checksum(adapter)))
            print(name, job, "verified", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("jobs", nargs="*", help="id=job, e.g. rain1=gusts")
    cli.add_argument("--suite", action="store_true", help="rain and footstep comparisons")
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--adapter", type=Path, help="trusted Python session adapter")
    source.add_argument("--adopt", action="store_true", help="audit completed sessions offline")
    source.add_argument("--close-failed", metavar="ID", help="verify restoration after a failed CE scene")
    cli.add_argument("--scene", type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    if args.close_failed:
        if args.suite or args.jobs or args.scene:
            cli.error("--close-failed is a separate offline operation")
        close_failed(args.out, args.close_failed)
    elif args.suite:
        if args.jobs or args.scene:
            cli.error("--suite uses fixed scenes")
        run(args.out, SUITE, args.adapter, adopt=args.adopt)
    else:
        if not args.jobs or any(s.count("=") != 1 for s in args.jobs):
            cli.error("specify --suite or a list of id=job")
        run(args.out, [tuple(job.split("=", 1)) for job in args.jobs], args.adapter,
            json.loads(args.scene.read_text()) if args.scene else None, args.adopt)
