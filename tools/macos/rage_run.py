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


def record(paths, path, stride, timeout):
    command = [paths["host"], paths["game"], path, paths["vk"], *map(str, SIZE)]
    # Keep unrelated build, capture and game path overrides out of this take.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GTA4_", "DW8_", "DXVK_", "VK_", "MVK_", "DYLD_", "SDL_"))}
    env["GTA4_RAGE_STRIDE"] = str(stride)
    end = time.monotonic() + timeout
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
                    tail = chunk[-(len(DEVICE_LOST)-1):]
                    require(time.monotonic() < end, "guest timeout")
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


def run(paths, case, stride, timeout):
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
            meta["inputs"] = bench.signature(paths, recipe, None, SIZE)
            record(paths, path, stride, timeout)
            require(bench.signature(paths, recipe, None, SIZE) == meta["inputs"], "host or driver changed")
            hashes, *_ = finish(path, case, stride)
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
    args = cli.parse_args()
    require(args.timeout > 0, "timeout must be positive")
    run(bench.verify(json.loads(args.config.read_text())), args.case, args.stride, args.timeout)


if __name__ == "__main__":
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error, subprocess.SubprocessError) as error:
        sys.exit(str(error))
