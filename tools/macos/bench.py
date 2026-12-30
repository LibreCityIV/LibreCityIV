"""Local CE visual takes. No device discovery or automatic Android fallback."""
import argparse
import csv
import hashlib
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

import scenes
from bench_run import checksum, write

ROOT = scenes.ROOT
CONFIG = ROOT / "build/mac-visual.json"
SLOT = "acf40c5d6f81e346d3de789e18a32031798a6091369fd42c6c6dad98ba3137b7"
SOCIAL = "b0d37c9cc7b5d47d0d7122c201060422b5b265bd30339f9d56b3e430b5f28372"
CE = "9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e"
CASES = ("gusts", "step", "transition")
FILES = ("source.mkv", "main.log", "frames.csv", "scene.json", "fold-pass953.csv", "fold-pass953.result")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def verify(config):
    paths = {k: Path(v).resolve() for k, v in config.items()}
    for key in ("runs", "game"):
        require(not paths[key].is_relative_to(ROOT), f"{key} must stay outside the clone")
    require(not paths["runs"].is_relative_to(paths["game"]), "runs inside the game")
    # The user supplies an isolated copy of the original support directory.
    # Preserve the name from that copy and only stage the validated file.
    support = paths["support"]
    matches = [f for f in support.iterdir() if f.is_file() and not f.is_symlink()
               and f.suffix.lower() == ".dll" and f.stat().st_size == 1586152 and checksum(f) == SOCIAL]
    require(len(matches) == 1, "expected the original CE support library in --support")
    paths["social"] = matches[0]
    for path, want in [(paths["game"]/"GTAIV.exe", CE), (paths["slot"], SLOT), (paths["social"], SOCIAL)]:
        require(path.is_file() and checksum(path) == want, "unexpected file: "+str(path))
    for path in (paths["host"], paths["vk"]/"libvulkan.dylib", paths["vk"]/"libMoltenVK.dylib",
                 paths["vk"]/"MoltenVK_icd.json"):
        require(path.is_file(), f"missing {path}")
    require(os.access(paths["host"], os.X_OK), "Mac host not executable")
    for name in ("ffmpeg", "ffprobe"):
        require(shutil.which(name), "missing "+name)
    return paths


def job_order(case, variant, quick):
    if case in scenes.STOCK:
        require(variant != "B", "only stock A is available for this scene")
        return ["A"]
    if case in scenes.WEATHER:
        return ["B"] if quick or variant else ["B", "B"]
    if variant:
        return [variant]
    return ["A","B"] if quick else ["A","A","B","A"]


def stage(paths, directory, case, variant, camera=None, wall=None, *, full=False, stride=False):
    recipe = scenes.stage(case, directory, variant, wall, full=full, stride=stride)
    (directory/".mac-visual").touch()
    docs = directory/"documents/Rockstar Games"
    for src, dst in ((paths["slot"], docs/"GTA IV/Profiles/F0000001/SGTA411"),
                     (paths["social"], docs/"Social Club"/paths["social"].name)):
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    if camera:
        (directory/"camera.txt").write_text(" ".join(map(str, camera))+"\n")
    return recipe


def signature(paths, recipe, camera, size):
    return dict(binary=checksum(paths["host"]), game=CE, slot=SLOT, social=SOCIAL, size=size,
                recipe=recipe["recipe"], wall=recipe["wall"], camera=camera,
                driver=checksum(paths["vk"]/"libMoltenVK.dylib"))


def encode_cmd(out, size):
    return ["ffmpeg", "-nostdin", "-v", "error", "-analyzeduration", "0", "-probesize", "32",
            "-threads","1","-f","image2pipe","-c:v","ppm","-framerate","30","-i","pipe:0",
            "-vf",f"scale={size[0]}:{size[1]}:flags=lanczos","-an","-threads","3",
            "-c:v","libx264","-preset","ultrafast","-crf","12","-pix_fmt","yuv420p",
            "-tune","zerolatency","-g","12","-cluster_time_limit","50","-flush_packets","1",out]


def stop(child, directory):
    if child.poll() is None:
        (directory/"stop").touch()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def check_graphics(log, start):
    """Scan only new output without moving the guest's shared file position."""
    lost = b"VK_ERROR_DEVICE_LOST"
    while True:
        chunk = os.pread(log.fileno(), 65536, start)
        require(lost not in chunk, "VK_ERROR_DEVICE_LOST in Mac graphics, see main.log")
        # A driver message may span two reads or arrive in separate writes.
        start += max(0, len(chunk) - len(lost) + 1)
        if len(chunk) < 65536:
            return start


def record(paths, path, size, timeout, watch):
    command = [paths["host"], paths["game"], path, paths["vk"], *map(str, size)]
    end = time.monotonic()+timeout
    with (path/"main.log").open("x+b", buffering=0) as log, (path/"encode.log").open("xb") as enc:
        with subprocess.Popen(encode_cmd(path/"source.mkv",size), stdin=subprocess.PIPE, stderr=enc) as encoder:
            fd = encoder.stdin.fileno()
            env = dict(os.environ, GTA4_MAC_FD=str(fd), GTA4_MAC_WATCH=str(int(watch)))
            for key in ("DXVK_CONFIG", "DXVK_CONFIG_FILE", "DXVK_HUD", "DXVK_FILTER_DEVICE_NAME"):
                env.pop(key, None)
            with subprocess.Popen(command, env=env, stdout=log, stderr=log, pass_fds=(fd,)) as child:
                encoder.stdin.close()
                position = 0
                try:
                    while child.poll() is None and not (path/"fold-pass953.result").exists():
                        if (path.parent/"stop").exists() or (path/"stop").exists():
                            break
                        position = check_graphics(log, position)
                        require(encoder.poll() is None, "encoder exited")
                        require(time.monotonic() < end, "guest timeout")
                        require(shutil.disk_usage(path).free > 2*1024**3, "less than 2 GiB free")
                        time.sleep(.25)
                    if child.poll() is None:
                        time.sleep(.35)
                finally:
                    stop(child,path)
                check_graphics(log, position)
            require(encoder.wait(timeout=30) == 0, "cannot finalize capture")
        require(child.returncode == 0, f"guest exit {child.returncode}")


def recorded_frames(path, size):
    require((path/"fold-pass953.result").is_file(), "stopped before the scene completed")
    result = (path/"fold-pass953.result").read_text().strip()
    require(result.startswith("OK "), result)
    with (path/"frames.csv").open() as f:
        rows = [list(map(int,r)) for r in csv.reader(f)]
    require(rows and all(len(r) == 5 and r[2:4] == list(size) for r in rows), "size mismatch")
    n = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-count_packets",
                                 "-show_entries","stream=nb_read_packets","-of","csv=p=0",path/"source.mkv"])
    require(int(n) == len(rows), "frame count mismatch")
    return rows


def finish(path, meta):
    rows = recorded_frames(path, meta["inputs"]["size"])
    audit = scenes.audit(path, path/"main.log")
    for cut in audit["cuts"]:
        frames = [r[0] for r in rows if cut["first"] <= r[0] <= cut["last"]]
        require(frames == list(range(cut["first"],cut["last"]+1)), "incomplete event recording")
    write(path/"audit.json", audit)
    meta.update(frames=len(rows), trigger=audit["triggered"], status="ok",
                hashes={f:checksum(path/f) for f in FILES})
    write(path/"take.json",meta)


def take(paths, path, case, variant, args):
    recipe = stage(paths,path,case,variant,args.camera,args.wall if case=="getup" else None,
                   full=case=="transition" and not args.quick, stride=getattr(args, "stride", False))
    inputs = signature(paths,recipe,args.camera,args.size)
    meta = dict(scope="mac_visual", status="started", interactive=args.watch, inputs=inputs, fingerprint=digest(inputs))
    write(path/"take.json",meta)
    print("Recording",path,flush=True)
    try:
        record(paths,path,args.size,args.timeout,args.watch)
        finish(path,meta)
        print(path.name,"event",meta["trigger"],flush=True)
        return True
    except KeyboardInterrupt:
        meta.update(status="cancelled")
        write(path/"take.json",meta)
        raise
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
        meta.update(status="failed",reason=str(e))
        write(path/"take.json",meta)
        print(path.name,"failed",e,file=sys.stderr,flush=True)
        return False


def setup(args):
    require(not args.config.exists(), "configuration already exists")
    workspace = args.out.resolve()
    require(not workspace.is_relative_to(ROOT) and not workspace.is_relative_to(args.game.resolve()),
            "choose a new workspace outside the repository and game directories")
    config = dict(host=args.host, game=args.game, slot=args.slot, support=args.support, vk=args.vk, runs=workspace/"runs")
    paths = verify(config)
    workspace.mkdir(mode=0o700,parents=True,exist_ok=False)
    # APFS copy-on-write. Never use hard links to the original installation.
    private = workspace/"game"
    subprocess.run(["cp","-cR",paths["game"],private],check=True)
    require(not any(p.is_symlink() for p in private.rglob("*")), "game contains symbolic links")
    paths["game"] = private
    verify(paths)
    paths.pop("social")
    args.config.parent.mkdir(mode=0o700,exist_ok=True,parents=True)
    write(args.config,{k:str(v) for k,v in paths.items()})
    print(args.config)


def validate_camera(numbers):
    if numbers is None:
        return
    require(len(numbers)==7 and all(-1200 <= n <= 1200 for n in numbers[:6]) and
            numbers[2] >= -600 and (numbers[-1] == 0 or 250 <= numbers[-1] <= 700), "invalid camera")


def control(args):
    path = args.take.resolve()
    meta = json.loads((path/"take.json").read_text())
    require(meta["scope"]=="mac_visual" and meta.get("interactive") and meta["status"]=="started"
            and (path/".mac-visual").is_file(), "not a live interactive take")
    if args.camera:
        validate_camera(args.camera)
        with tempfile.NamedTemporaryFile("w",dir=path,delete=False) as f:
            f.write(" ".join(map(str,args.camera))+"\n")
        os.replace(f.name,path/"camera.txt")
    if args.action == "resume":
        (path/"step").unlink(missing_ok=True)
        (path/"pause").unlink(missing_ok=True)
    elif args.action:
        if args.action == "step":
            (path/"pause").touch()
        (path/args.action).touch()


def confirm(paths, args):
    import bench_run
    import movie
    require(args.device and args.adapter and args.adapter.is_file(), "supply --device and trusted --adapter")
    path = paths["runs"]/args.run
    require(path.is_dir() and path.resolve().parent == paths["runs"], "unknown run")
    series=json.loads((path/"series.json").read_text())
    require(series["scope"]=="mac_visual" and not series.get("cancelled")
            and not series["incomplete"], "wrong platform or incomplete run")
    cases={}
    candidates={}
    for name in series["ok"]:
        folder = path/name
        require(folder.resolve().parent==path, "invalid take path")
        meta=json.loads((folder/"take.json").read_text())
        recipe=json.loads((folder/"scene.json").read_text())
        inputs=meta["inputs"]
        require(meta.get("status")=="ok" and meta.get("trigger") and not meta.get("interactive") and not inputs["camera"],
                "replay only validated shots with a shared camera")
        require(all(checksum(folder/f)==meta["hashes"][f] for f in FILES), "changed run")
        require("fold-pass953-stride" not in recipe["markers"], "long run-up is a Mac diagnostic")
        if recipe["case"] in scenes.STOCK:
            require(recipe["case"] == "transition" and recipe["order"] == "A", "not a portable comparison")
            continue
        require(recipe["case"] in CASES, "archived comparison")
        for cue in movie.cues(movie.Take(folder)):
            candidates.setdefault(cue.tag, []).append(cue)
        require(meta["fingerprint"]==digest(signature(paths, recipe, None, inputs["size"])), "stale take")
        require(recipe==scenes.plan(recipe["case"], recipe["order"][0],
                                    args.wall if recipe["case"]=="getup" else None), "different scene")
        cases.setdefault(recipe["case"],set()).update(recipe["order"])
    require(cases and all(v=={"A","B"} for v in cases.values()), "need both sides of each comparison")
    for case in cases:
        for tag in (("step21","step22") if case == "step" else (case,)):
            movie.select(candidates.get(tag, []))
    # Only the existing external session adapter owns Android reservation, offline
    # checks, APK installation, profile isolation, capture and restoration.
    os.environ["ANDROID_SERIAL"]=args.device
    work=path/"android"
    jobs=[]
    for case in cases:
        for i,job in enumerate(dict.fromkeys(scenes.JOBS[case]),1):
            jobs.append((case+str(i),job))
    bench_run.run(work,jobs,args.adapter,json.loads((args.wall or scenes.WALL).read_text()))


def cancel(runs):
    """Cancel this workspace's active series, including retries, without starting a guest."""
    with (runs/".queue").open("r") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            name = lock.read().strip()
            path = (runs/name).resolve(strict=True)
            require(path.parent == runs and not (runs/name).is_symlink(), "invalid queue")
            (path/"stop").touch()
            print("Stopping", name)
            return
        raise ValueError("no active benchmark")


def completed(path):
    """Resolve a series or a single take without needing the game installation."""
    path = path.resolve(strict=True)
    if (path/"take.json").is_file():
        return [path]
    series = json.loads((path/"series.json").read_text())
    require(series["scope"] == "mac_visual", "not a Mac series")
    takes = [(path/name).resolve(strict=True) for name in series["ok"]]
    require(takes and all(t.parent == path for t in takes), "empty or invalid series")
    return takes


def review(out, takes, show):
    cmd = [sys.executable, "-B", Path(__file__).with_name("movie.py"), "--out", out, *takes]
    rc = subprocess.run(cmd).returncode
    if show and (out/"index.html").exists() and rc in (0, 2):
        subprocess.run(["open",out/"index.html"],check=True)
    return rc


def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config",type=Path,default=CONFIG)
    subs=cli.add_subparsers(dest="action",required=True)
    subs.add_parser("stop", help="stop the running take and cancel all remaining jobs")
    rp=subs.add_parser("review", help="combine saved captures without launching CE")
    rp.add_argument("folders", type=Path, nargs="+")
    rp.add_argument("--out", type=Path, required=True)
    rp.add_argument("--open", action="store_true")
    cfg=subs.add_parser("setup",help="prepare one private copy of game data on APFS")
    for arg in ("host","game","slot","support","out"):
        cfg.add_argument("--"+arg,type=Path,required=True)
    cfg.add_argument("--vk",type=Path,default=Path(os.environ.get("ANDROID_SDK_ROOT",
        Path.home()/"Library/Android/sdk"))/"emulator/lib64/vulkan")
    cp=subs.add_parser("control")
    cp.add_argument("take",type=Path)
    cp.add_argument("command",choices=["pause","resume","step","stop"],nargs="?")
    cp.add_argument("--camera",nargs=7,type=int)
    sub=subs.add_parser("confirm",help="explicit Android confirmation via the project's session adapter")
    sub.add_argument("run")
    sub.add_argument("--device",required=True)
    sub.add_argument("--adapter",type=Path,required=True)
    sub.add_argument("--wall",type=Path)
    for case in (*scenes.JOBS,"all"):
        s=subs.add_parser(case)
        if case == "step":
            s.add_argument("--stride",action="store_true",help="probe the longer run-up on Mac")
        s.add_argument("--variant",choices=["A","B"])
        s.add_argument("--timeout",type=int,default=300)
        s.add_argument("--size",type=int,nargs=2,default=[960,720])
        s.add_argument("--camera",type=int,nargs=7)
        s.add_argument("--wall",type=Path)
        s.add_argument("--quick",action="store_true",help="skip repeat controls for preview")
        s.add_argument("--watch",action="store_true",help="interactive preview, not acceptance")
        s.add_argument("--video",action="store_true",help="render comparison after collection")
        s.add_argument("--open",action="store_true",help="open the review after rendering")
        s.add_argument("--attempts",type=int,default=2)
    args=cli.parse_args()
    if args.action=="review":
        require(not args.out.exists(), "choose a new review directory")
        return review(args.out, [t for p in args.folders for t in completed(p)], args.open)
    if args.action=="setup":
        setup(args)
        return 0
    if args.action=="control":
        args.action=args.command
        control(args)
        return 0
    if not args.config.exists():
        cli.error("run ./bench setup --help to register a private CE installation")
    config=json.loads(args.config.read_text())
    if args.action=="stop":
        cancel(Path(config["runs"]).resolve())
        return 0
    paths=verify(config)
    if args.action=="confirm":
        confirm(paths,args)
        return 0
    if args.video or args.open:
        import importlib.util
        for module in ("cv2", "numpy", "PIL"):
            require(importlib.util.find_spec(module), f"missing {module} in {sys.executable}")
    validate_camera(args.camera)
    require(1<=args.attempts<=4 and 10<=args.timeout<=1800, "invalid retry count or timeout")
    require(640<=args.size[0]<=1920 and 480<=args.size[1]<=1080 and
            4*args.size[1]==3*args.size[0] and all(x%2==0 for x in args.size), "use an even 4:3 frame")
    require(not args.watch or args.action!="all", "watch one scene at a time")
    require(not args.watch or not (args.video or args.open), "interactive camera takes are previews")
    require(not (args.action=="all" and args.variant), "select a specific scene for --variant")
    if args.watch and args.action not in scenes.WEATHER + scenes.STOCK:
        args.variant=args.variant or "B"
    paths["runs"].mkdir(mode=0o700,parents=True,exist_ok=True)
    with (paths["runs"]/".queue").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            cli.error("a benchmark is already running")
        return run_series(paths,args,lock)


def run_series(paths,args,lock):
    session=Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"),dir=paths["runs"]))
    lock.truncate(0)
    lock.write(session.name+"\n")
    lock.flush()
    series=dict(scope="mac_visual",ok=[],failed=[],incomplete=[])
    print("Run",session.name,flush=True)
    for case in CASES if args.action=="all" else [args.action]:
        for index,variant in enumerate(job_order(case,args.variant,args.quick or args.watch)):
            for retry in range(1,1+(1 if args.watch else args.attempts)):
                name=f"{case}-{variant}{index}-{retry}"
                if (session/"stop").exists():
                    series["cancelled"]=True
                    write(session/"series.json",series)
                    return 2
                good=take(paths,session/name,case,variant,args)
                series["ok" if good else "failed"].append(name)
                if (session/"stop").exists():
                    series["cancelled"]=True
                    write(session/"series.json",series)
                    return 2
                write(session/"series.json",series)
                if good: break
            else:
                series["incomplete"].append(name)
    write(session/"series.json",series)
    if (args.video or args.open) and series["ok"]:
        rc=review(session/"review", completed(session), args.open)
        if rc: return rc
    return 2 if series["incomplete"] else 0


if __name__=="__main__":
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as error:
        sys.exit(str(error))
