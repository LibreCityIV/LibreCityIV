"""Bounded Fold8 IV route. Caller owns the lease, process lifecycle, heat and slot checks."""
import argparse
import json
import math
from pathlib import Path
import re
import signal
import subprocess
import time

PACKAGE = "com.gta4recomp.fold8"
ACTIVITY = PACKAGE + "/com.gta4recomp.MainActivity"
PRIVATE = f"run-as {PACKAGE} "
MARKER = "files/fold-teleport"
RESULT = MARKER + ".result"
TARGET = (912.08, -554.58, 14.16)
ROOT = Path(__file__).resolve().parents[2]


def classify(png):
    # Normalize the full unfolded screen. No game assets or reference images needed.
    import cv2
    import numpy as np
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if image is None or not 1.28 <= image.shape[1] / image.shape[0] <= 1.38:
        raise ValueError("invalid PNG or unexpected screen aspect")
    frame = cv2.resize(image, (320, 240), interpolation=cv2.INTER_AREA)
    y = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    b, g, r = cv2.split(frame)
    yellow = (r > 165) & (g > 75) & (g < 225) & (b < 96)
    play = yellow[180:211, 45:130].mean()
    # IV's second menu has a yellow Play label on a black footer and a gold corner logo.
    iv_play = yellow[218:229, 7:39].mean()
    footer = (y[215:239, :190] < 10).mean()
    logo = yellow[7:29, 290:311].mean()
    # Left health arc around the radar. Its interior gains detailed roads outside.
    theta = np.linspace(2, 4.35, 40)
    radius = np.arange(19, 25)[:, None]
    arc = y[(204.5 + np.sin(theta)*radius).round().astype(int),
            (44.5 + np.cos(theta)*radius).round().astype(int)]
    health = (arc.max(axis=0) > 73).mean()
    radar = y[189:219, 30:60]
    # The apartment exit has a dark transom with a lit horizontal frame.
    door = max(y[26:35, 121:177].mean(), y[54:65, 121:177].mean()) - y[37:50, 121:177].mean()
    jamb = abs(np.diff(y[40:120, 178:220].mean(axis=0))).max()
    sky = y[:70].mean()
    ground = y[143:239, 71:]
    flat = np.bincount(ground.ravel()).max() / ground.size
    stats = dict(play=play, iv_play=iv_play, footer=footer, logo=logo,
                 arc=health, radar=radar.mean(), detail=radar.std(), door=door,
                 jamb=jamb, sky=sky, ground=ground.std(), flat=flat)
    if play > .10 and y[10:65, 105:180].mean() > 165 and y[65:155].std() > 45:
        label = "menu"
    elif iv_play > .10 and footer > .68 and logo > .35:
        label = "iv_play"
    elif y.mean() < 5 and y[215:233, 162:300].mean() > 7:
        label = "loading_text"
    elif y.mean() > 95 and sky > 150 and flat < .40:
        label = "loading_art"
    elif (health > .80 and 22 < radar.mean() < 48 and 10 < radar.std() < 26
          and door > 9 and jamb > 4):
        label = "apartment"
    elif health > .80 and radar.mean() > 60 and radar.std() > 30:
        if sky > 90 and (flat > .6 or ground.std() < 3):
            label = "broken"
        elif flat < .40 and ground.std() > 18 and sky < 145:
            label = "street"
        else:
            label = "unknown"
    else:
        label = "unknown"
    return label, {key: round(float(value), 3) for key, value in stats.items()}


def coordinates(line):
    parts = line.split()
    if len(parts) < 4 or parts[0] != "OK":
        raise ValueError("teleport response: " + line[:240])
    x, y, z = map(float, parts[1:4])
    if not (math.hypot(x - TARGET[0], y - TARGET[1]) <= 3 and abs(z - TARGET[2]) <= 3):
        raise ValueError(f"outside checkpoint: {x} {y} {z}")
    return x, y, z


def focused_pid(status, expected):
    # The inactive display on the unfolded phone reports a separate null focus.
    lines = [line for line in status.splitlines() if line.strip() != "mCurrentFocus=null"]
    if len(lines) != 2 or not re.fullmatch(r"[1-9]\d*", lines[0]):
        raise RuntimeError("no unique game PID and focus")
    pid = int(lines[0])
    if expected is not None and pid != expected:
        raise RuntimeError(f"PID changed from {expected} to {pid}")
    if not re.search(r"mCurrentFocus=.*\s" + re.escape(ACTIVITY) + r"(?=[}\s])", lines[1]):
        raise RuntimeError("test activity lost focus")
    return pid


class Route:
    def __init__(self, args):
        self.args = args
        self.pid = args.pid
        self.start = time.monotonic()
        self.deadline = self.start + args.timeout
        self.state = "start"
        self.frame = 0
        self.position = None
        self.log = (args.out / "events.jsonl").open("x", encoding="utf-8")

    def event(self, kind, **data):
        entry = dict(t=round(time.monotonic()-self.start, 3), epoch_ms=time.time_ns()//1_000_000, event=kind,
                     state=self.state, pid=self.pid, **data)
        print(json.dumps(entry), file=self.log, flush=True)
        if kind != "frame":
            print(json.dumps(entry), flush=True)

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("route deadline")
        return left

    def adb(self, *args, cleanup=False):
        timeout = 5 if cleanup else min(10, self.remaining())
        cmd = ["adb", "-s", self.args.serial, *args]
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        if proc.returncode:
            raise RuntimeError("adb: " + (proc.stderr or proc.stdout).decode(errors="replace")[:200])
        return proc.stdout

    def guard(self):
        status = self.adb("shell", f"pidof {PACKAGE}; dumpsys window | grep mCurrentFocus")
        self.pid = focused_pid(status.decode().strip(), self.pid)

    def sample(self):
        self.guard()
        data = self.adb("exec-out", "screencap", "-p")
        self.guard()
        png = data[data.index(b"\x89PNG\r\n\x1a\n"):]
        self.frame += 1
        path = self.args.out / f"frame-{self.frame:03d}.png"
        path.write_bytes(png)
        label, stats = classify(png)
        self.event("frame", file=path.name, label=label, stats=stats)
        self.remaining()
        return label

    def wait(self, seconds):
        time.sleep(min(seconds, self.remaining()))
        self.remaining()

    def move(self, state):
        self.state = state
        self.event("transition", frame=self.frame)

    def load(self):
        self.move("menu")
        presses = 0
        while True:
            label = self.sample()
            if label in ("menu", "iv_play"):
                if label == "iv_play" and self.state != "selected":
                    raise RuntimeError("IV Play without preceding menu selection")
                if self.state == "loading" or presses >= 2:
                    raise RuntimeError("IV menu persisted or returned")
                self.guard()
                self.adb("shell", "input keyboard keyevent --duration 180 KEYCODE_ENTER")
                presses += 1
                self.event("enter", count=presses, screen=label)
                self.move("selected")
                self.wait(2)
                continue
            if self.state == "selected" and label in ("loading_art", "loading_text"):
                self.move("loading")
            if label == "apartment":
                if self.state != "loading":
                    raise RuntimeError("apartment without verified menu and loading")
                self.move("apartment")
                return
            self.wait(1.5)

    def teleport(self):
        self.guard()
        self.adb("shell", PRIVATE + "rm -f " + RESULT)
        self.guard()
        self.adb("shell", PRIVATE + "touch " + MARKER)
        self.move("teleport")
        until = time.monotonic() + 20
        while time.monotonic() < until:
            self.guard()
            cmd = PRIVATE + f"sh -c 'if [ -f {RESULT} ]; then cat {RESULT}; fi'"
            line = self.adb("shell", cmd).decode().strip()
            if line:
                self.event("response", line=line[:240])
                self.position = coordinates(line)
                self.move("checkpoint")
                self.event("under_overpass", xyz=self.position)
                break
            self.wait(.5)
        else:
            raise TimeoutError("no fresh teleport result")
        self.wait(2)
        last = None
        for _ in range(8):
            label = self.sample()
            if label in ("street", "broken") and label == last:
                self.move(label)
                return label
            last = label
            self.wait(1.5)
        raise RuntimeError("no stable street or broken scene at checkpoint")

    def run(self):
        code, outcome, error = 1, "failed", None
        armed = False
        try:
            self.guard()
            armed = True
            self.adb("shell", PRIVATE + f"rm -f {MARKER} {RESULT}")
            self.event("reset", observe=self.args.observe, timeout=self.args.timeout)
            self.load()
            outcome = "observed" if self.args.observe else self.teleport()
            code = 3 if outcome == "broken" else 0
        except (Exception, KeyboardInterrupt) as exc:
            error = f"{type(exc).__name__}: {exc}"
            self.event("failure", error=error)
        finally:
            if armed:
                try:
                    self.adb("shell", PRIVATE + "rm -f " + MARKER, cleanup=True)
                    self.event("disarmed")
                except (Exception, KeyboardInterrupt) as exc:
                    code = 1
                    error = f"{error or ''} cleanup: {exc}"
                    self.event("failure", error=error)
            result = dict(ok=code == 0, code=code, outcome=outcome, state=self.state,
                          pid=self.pid, frames=self.frame, xyz=self.position, error=error)
            self.event("result", **{k: v for k, v in result.items() if k not in ("state", "pid")})
            self.log.close()
            (self.args.out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        return code


def interrupt(signum, frame):
    raise KeyboardInterrupt("signal " + str(signum))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--out", type=Path, required=True, help="empty external directory")
    parser.add_argument("--pid", type=int, help="expected PID, otherwise pin the first one")
    parser.add_argument("--timeout", type=int, default=130)
    parser.add_argument("--observe", action="store_true", help="stop upon detecting apartment")
    args = parser.parse_args()
    args.out = args.out.resolve()
    if args.out == ROOT or ROOT in args.out.parents or args.timeout <= 0 or not args.serial:
        parser.error("require an external directory, a positive timeout and a serial")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("--out must be empty")
    signal.signal(signal.SIGTERM, interrupt)
    return Route(args).run()


if __name__ == "__main__":
    raise SystemExit(main())
