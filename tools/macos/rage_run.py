"""Run one private stock Mac visibility diagnostic without recording video."""
import argparse
import csv
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import bench
from bench import require, write
from rage_report import DEVICE_LOST, SIZE, finish


def signature(paths, recipe):
    inputs = bench.signature(paths, recipe, None, SIZE)
    if "dxvk" in paths:
        inputs["dxvk"] = bench.checksum(paths["dxvk"])
    return inputs


def record(paths, path, stride, timeout, sessions=0, wait=600):
    command = [paths["host"], paths["game"], path, paths["vk"], *map(str, SIZE)]
    if sessions:
        command.append(str(sessions))
    # Keep unrelated build, capture and game path overrides out of this take.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GTA4_", "DW8_", "DXVK_", "VK_", "MVK_", "DYLD_", "SDL_"))}
    env["GTA4_RAGE_STRIDE"] = str(stride)
    queued = bool(sessions)
    end = time.monotonic() + (wait if queued else timeout)
    cancel = path.parent/"stop"
    require(not cancel.exists(), "cancelled")
    logfile = path/"main.log"
    with logfile.open("xb") as log, logfile.open("rb") as monitor:
        tail = b""
        with subprocess.Popen(command, env=env, stdout=log, stderr=log) as child:
            try:
                while child.poll() is None and not (path/"fold-pass953.result").exists():
                    require(not cancel.exists() and not (path/"stop").exists(), "cancelled")
                    chunk = tail + monitor.read()
                    require(DEVICE_LOST not in chunk, "Vulkan device lost")
                    tail = chunk[-80:]
                    if queued and b"MacVisual admitted " in chunk:
                        queued = False
                        end = time.monotonic() + timeout
                    require(time.monotonic() < end, "queue timeout" if queued else "guest timeout")
                    require(shutil.disk_usage(path).free > 2*1024**3, "less than 2 GiB free")
                    time.sleep(.2)
            finally:
                try:
                    bench.stop(child, path)
                except (OSError, KeyboardInterrupt):
                    if child.poll() is None:
                        child.kill()
                        child.wait()
                    raise
        require(not cancel.exists(), "cancelled")
        require(child.returncode == 0, f"guest exit {child.returncode}")


def run(paths, case, stride, timeout, sessions=0, wait=600):
    runs = paths["runs"]
    runs.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (runs/".queue").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("a benchmark is already running") from None
        session = Path(tempfile.mkdtemp(prefix="rage-", dir=runs))
        lock.truncate(0)
        lock.write(session.name+"\n")
        lock.flush()
        path = session/case
        print(path, flush=True)
        meta = dict(scope="mac_rage", status="failed", stride=stride, case=case)
        try:
            recipe = bench.stage(paths, path, case, "A")
            meta["inputs"] = signature(paths, recipe)
            record(paths, path, stride, timeout, sessions, wait)
            require(signature(paths, recipe) == meta["inputs"], "host or driver changed")
            if sessions:
                meta["inputs"]["sessions"] = sessions
            hashes, *_ = finish(path, case, stride, sessions=sessions)
            meta.update(hashes=hashes, status="ok")
        except (Exception, KeyboardInterrupt) as error:
            meta["reason"] = str(error) or "interrupted"
            raise
        finally:
            if path.is_dir():
                write(path/"take.json", meta)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    cli.add_argument("--case", choices=("transition", "wheel"), default="transition")
    cli.add_argument("--stride", type=int, choices=(0, 1, 16, 64), default=16)
    cli.add_argument("--timeout", type=int, default=300)
    cli.add_argument("--sessions", type=int, choices=(1, 2, 3, 4), default=0,
                     help="queue for an unattended host, 1 for exclusive, 2–4 for shared diagnostics")
    cli.add_argument("--wait", type=int, default=600, help="maximum queue wait in seconds")
    args = cli.parse_args()
    require(args.timeout > 0 and args.wait > 0, "timeout and wait must be positive")
    run(bench.verify(json.loads(args.config.read_text())), args.case, args.stride, args.timeout,
        args.sessions, args.wait)


if __name__ == "__main__":
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error, subprocess.SubprocessError) as error:
        sys.exit(str(error))
