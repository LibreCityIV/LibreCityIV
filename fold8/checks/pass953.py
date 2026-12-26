"""Preflight the fixed pass953 pilot, or trigger it inside the operator's guarded session."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import time
from types import SimpleNamespace

import capture


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nearby(root):
    """Rank stock overpass samples, excluding edge hits and extreme tilt from wheel tests."""
    from route import TARGET
    from visual_assets import checked_path

    record = struct.Struct("<i8xb7x3f")  # RRR: elapsed ms, signed right.z, world XYZ
    candidates = []
    files = sorted((root / "common/data/paths").glob("carrec*.rrr"))
    for path in files:
        with checked_path(root, path.relative_to(root)).open("rb") as src:
            data = src.read(1024**2 + 1)
        require(0 < len(data) <= 1024**2 and len(data) % record.size == 0, "bad RRR length")
        points = list(record.iter_unpack(data))
        distance, at = min((math.dist(TARGET, point[2:]), point[0]) for point in points)
        if distance >= 3:
            continue
        tilt = max(abs(p[1]) for p in points if abs(p[0] - at) <= 1000)
        margin = min(at - points[0][0], points[-1][0] - at)
        candidates.append(dict(file=path.name, at_ms=at, distance_m=round(distance, 4),
                               margin_ms=margin, max_abs_right_z_byte=tilt,
                               wheel_candidate=margin >= 1000 and tilt <= 16))
    return dict(scanned=len(files), nearby=sorted(candidates, key=lambda p: p["distance_m"]))


def preflight(root):
    import ce
    import motion_handoff
    import pass953_thunks
    import pefile
    from visual_assets import checked_path

    root = root.resolve(strict=True)
    with checked_path(root, Path("GTAIV.exe")).open("rb") as src:
        data = src.read(ce.CE_SIZE + 1)
    require(hashlib.sha256(data).hexdigest() == ce.CE_SHA256, "expected stock CE 1.2.0.59")
    pe = pefile.PE(data=data, fast_load=True)
    section, = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".text"]
    base = pe.OPTIONAL_HEADER.ImageBase
    lifted = int(ce.check_contract()["image_base"], 16)
    code = section.get_data()
    addresses = {}
    for module in ("drive", "pass953"):
        header = (ce.ROOT / f"runtime/win32/fold8_{module}.h").read_text()
        entries = re.findall(r"FD_(\w+) = 0x([0-9A-F]{8}), /\* ([0-9A-F]{8}) \*/", header)
        require(len(entries) == header.count(" = 0x015") and entries, "missing registration")
        for name, addr, key in entries:
            rva = motion_handoff.registration(code, section.VirtualAddress, base, int(key, 16))
            require(rva + lifted == int(addr, 16) and pe.get_data(rva, 1) != b"\xc3",
                    f"wrong CE handler for {name}")
            addresses[name] = addr
    raw = pass953_thunks.recording(root)
    with checked_path(root, Path("common/data/cdimages/carrec.img")).open("rb") as src:
        archive = src.read(16 * 1024**2 + 1)
    require(len(archive) <= 16 * 1024**2 and archive.count(raw) == 1, "wrong carrec.img")
    pts = list(struct.iter_unpack("<i16xfff", raw))
    return dict(ce=ce.CE_VERSION, registrations=len(addresses), recording=953,
                sha256=pass953_thunks.STOCK, duration_ms=pts[-1][0], points=len(pts),
                near_camera_ms=pts[16][0], capture_frames=3, scope="offline", **nearby(root))


def trigger(serial, pid, guard, timeout=None, *, actors=False, dry=False, compare=False, survey=False, scene=None, docks=False, film=False):
    """Call only after Route.load on a copied profile. The operator owns cleanup."""
    from scene_script import compile_scene
    require(scene is None or (actors and not dry), "scene needs actors only")
    require(not docks or not (actors or dry or compare or survey), "docks must run independently")
    require(not film or (not actors and not survey and (compare or not dry)), "film needs valid mode")
    wire = compile_scene(scene) if scene is not None else None

    def check():
        guard()
        capture.guard(serial, pid)

    check()
    trace = capture.recent(serial)
    require(set(capture.listing(serial, trace)) == {"actions.csv", "frames.csv"}, "trace already used")
    base = capture.PREFIX + "sh -c 'cd files && "
    require(not (actors and compare) and (not survey or compare), "invalid observation mix")
    extras = ("fold-pass953-actors", "fold-pass953-dry", "fold-pass953-compare", "fold-pass953-survey", "fold-pass953-docks", "fold-pass953-film")
    selected = [k for k, v in zip(extras, (actors, dry, compare, survey, docks, film)) if v]
    if timeout is None:
        timeout = 85 + (35 if actors else 0) + (110 if dry else 0) + (85 if docks else 0)
    unused = (*extras, "fold-pass953-scene", "fold-pass953", "fold-pass953.csv", "fold-pass953.result", "fold-pass953.result.tmp",
              "fold-play", "fold-drive", "fold-teleport", "fold-capture")
    checks = " && ".join(f"test ! -e {name}" for name in unused)
    request = " && ".join("touch " + name for name in [*selected, "fold-pass953"])
    if wire:
        request = "printf %s " + wire + " > fold-pass953-scene && " + request
    check()
    capture.shell(serial, base + "test -d ports_base && test -f fold-watch && " +
                  checks + " && " + request + "'")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        check()
        line = capture.shell(serial, base + "if test -f fold-pass953.result; then cat fold-pass953.result; fi'")
        if line:
            require(capture.recent(serial) == trace, "recorder changed")
            require(re.fullmatch(r"OK 953 [1-9]\d*", line), line)
            return trace
        time.sleep(.35)
    raise TimeoutError("pass953 result missing, close this diagnostic process")


def shoot(serial, pid, directory, *, actors=False, dry=False, compare=False, survey=False, scene=None, docks=False, film=False):
    """Run after the operator starts the isolated IV process, before menu selection."""
    import playground
    import route

    directory = directory.resolve()
    require(not directory.is_relative_to(Path(__file__).resolve().parents[2]),
            "use a fresh directory outside the clone")
    guard = playground.attached_guard(serial, pid, directory, phase=False)
    guard()
    directory.mkdir(mode=0o700, exist_ok=False)
    runner = route.Route(SimpleNamespace(serial=serial, pid=pid, timeout=160, out=directory))
    runner.guard = guard
    try:
        runner.load()
    finally:
        runner.log.close()
    for _ in range(4):
        guard()
        time.sleep(1)
    run = trigger(serial, pid, guard, actors=actors, dry=dry, compare=compare, survey=survey, scene=scene, docks=docks, film=film)
    (directory/"trace-id").write_text(run + "\n")
    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ce", type=Path, help="stock external game directory (offline)")
    mode.add_argument("--serial", help="already reserved, isolated diagnostic USB session")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--actors", action="store_true", help="walk and attempt a fall after playback")
    parser.add_argument("--dry", action="store_true", help="change to clear weather after the scene")
    parser.add_argument("--compare", action="store_true", help="six A/B phases for rain or drying")
    parser.add_argument("--survey", action="store_true", help="survey the road during a comparison")
    parser.add_argument("--film", action="store_true", help="time-resolved weather or walk")
    parser.add_argument("--docks", action="store_true", help="survey and walk material 97 after the gate")
    parser.add_argument("--scene", type=Path, help="SC01 JSON from scene_script.py, requires --actors")
    args = parser.parse_args()
    if args.ce:
        print(json.dumps(preflight(args.ce), indent=2))
    elif not args.pid or not args.out:
        parser.error("--serial requires --pid and --out")
    else:
        print(shoot(args.serial, args.pid, args.out, actors=args.actors, dry=args.dry,
                    compare=args.compare, survey=args.survey,
                    docks=args.docks, film=args.film, scene=json.loads(args.scene.read_text()) if args.scene else None))
