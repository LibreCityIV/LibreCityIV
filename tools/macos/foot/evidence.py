"""Recheck one completed MacFoot walk against CE's successful P1 reads."""
import math
from pathlib import Path
import re

from stage import FIELDS, require

HOME = (892.438, -499.805, 19.429)
STREET = (898., -493., 15.3)
P1 = re.compile(r"MacP1 ([0-9]+) ([0-9]+) (-?[0-9]+) (-?[0-9]+) 0")


def _reads(log, start, end):
    last = packet = 0
    reads, axes = {}, {}
    with log.open(errors="replace") as stream:
        for line in stream:
            if not line.startswith("MacP1"):
                continue
            match = P1.fullmatch(line.rstrip("\n"))
            require(match, "malformed P1 read or other controls")
            stamp, number, lx, ly = map(int, match.groups())
            require(stamp >= last and packet <= number < 2**32 and
                    max(abs(lx), abs(ly)) <= 32767, "invalid P1 sequence")
            last, packet = stamp, number
            if start <= stamp <= end:
                require(axes.setdefault(number, (lx, ly)) == (lx, ly), "inconsistent P1 packet")
                reads.setdefault((number, lx, ly), []).append(stamp)
    require(axes and not any(axes[min(axes)]) and not any(axes[max(axes)]),
            "missing initial or final guest neutral")
    return reads, axes


def verify(path: Path, expected: int) -> dict:
    require(expected in (1, 2), "unknown starting slot")
    try:
        table = (path/"fold-drive.csv").read_text()
        require(table.endswith("\n"), "truncated walk table")
        header, *rows = table.splitlines()
        result = (path/"fold-drive.result").read_text()
        require(header == FIELDS and rows, "missing walk samples or wrong header")
        require(result == f"OK MacFoot street 253={expected} 254=0 {len(rows)}\n",
                "wrong MacFoot result or row count")
        reads, axes = _reads(path/"main.log", int(rows[0].split(",")[-1]), int(rows[-1].split(",")[-1]))
    except OSError as error:
        raise ValueError("unreadable MacFoot evidence") from error

    ready = started = outside_stick = False
    first = last = last_stick = stop = None
    distance = outside = 0.
    packets, matched = set(), set()
    initial = street = released = False
    for i, line in enumerate(rows):
        phase, t, f, g, x, y, z, yaw, n, lx, ly, out, passed, failed, stamp = line.split(",")
        ms, frame, game, stamp = map(int, (t, f, g, stamp))
        packet, lx, ly = map(int, (n, lx, ly))
        key = packet, lx, ly
        pos = tuple(map(float, (x, y, z)))
        yaw, out = float(yaw), float(out)
        require((passed, failed) == (str(expected), "0"), "mission counters changed")
        require(all(map(math.isfinite, pos)) and abs(yaw) <= 360 and 0 <= out < 1e5 and
                max(abs(lx), abs(ly)) <= 32767 and 0 <= packet < 2**32, "invalid walk sample")
        if not i:
            require(ms == 0 and frame > 0 and game >= 0 and stamp > 0, "invalid start")
            first = last = pos
            first_game, start = game, stamp
        else:
            dt = ms - prev_ms
            require(50 <= dt < 500 and frame > prev_frame and game >= prev_game and
                    stamp > prev_stamp and packet >= prev_packet, "discontinuous walk")
        require(abs(stamp - start - ms) < 500, "inconsistent walk clock")
        require(axes.setdefault(packet, (lx, ly)) == (lx, ly), "packet changed in place")
        step = math.dist(pos, last)
        require(ms < 45000 and (not i or step <= 1.50002 + .009*dt), "timeout or jump")
        distance += step
        last, prev_ms, prev_frame, prev_game, prev_stamp, prev_packet = pos, ms, frame, game, stamp, packet
        seen = any(abs(stamp - at) < 500 for at in reads.get(key, ()))
        stick = bool(lx or ly)
        if not started:
            require(math.dist(pos, HOME) <= 3.00002 and math.dist(pos, first) <= .50002,
                    "wrong apartment origin")
            if not stick:
                ready = i >= 5 and ms >= 1000
                require(phase == ("foot-ready" if ready else "foot-home") and out == 0,
                        "wrong neutral phase")
                initial |= seen
                continue
            require(ready and initial and phase == "foot-in", "missing neutral or early input")
            started = True
        require(phase in ("foot-in", "foot-out", "foot-stop"), "unexpected walk phase")
        if stick:
            last_stick = pos
            packets.add(packet)
            if seen:
                matched.add(packet)
                street |= phase == "foot-out"
        else:
            require(math.dist(pos, last_stick) <= 1.00002, "uncontrolled movement")
        if outside_stick and phase == "foot-out" and stick:
            outside += step
        outside_stick = phase == "foot-out" and stick
        require(abs(out - outside) <= .0001 + .00002*i, "outside distance mismatch")
        if phase != "foot-stop":
            stop = None
            continue
        drop = first[2] - pos[2]
        require(not stick and out >= 1 and drop >= 1.99998 and
                math.dist(pos, STREET) <= 3.00002 and step < .06002, "bad street stop")
        if stop is None or math.dist(pos, stop) > .10002:
            stop, begin, since, released = pos, i, ms, False
            stop_game = game
        released |= seen
        if i-begin >= 5 and ms-since >= 1000:
            require(i+1 == len(rows), "extra samples after completion")

    require(stop and released and i-begin >= 5 and ms-since >= 1000 and game > stop_game > first_game,
            "missing stable street stop or neutral P1")
    require(street and matched == packets, "missing guest input")
    return dict(rows=len(rows), elapsed_ms=ms, path_m=round(distance, 3), outside_m=out,
                drop_m=round(drop, 3), stop_ms=ms-since, p1_reads=sum(map(len, reads.values())),
                packets=len(packets), matched=len(matched))


def idle(path, expected):
    """Negative control. A timeout alone gives no evidence about the player."""
    header, *rows = (path/"fold-drive.csv").read_text().splitlines()
    require(header == FIELDS and rows and (path/"fold-drive.result").read_text()=="FAIL foot-timeout\n",
            "expected complete neutral control")
    previous = -1
    drift = 0.
    for i, line in enumerate(rows):
        phase, t, f, g, x, y, z, yaw, n, lx, ly, out, passed, failed, stamp = line.split(",")
        t = int(t)
        pos = tuple(map(float, (x, y, z)))
        if not i:
            first, start = pos, int(stamp)
            require(t==0 and math.dist(first, HOME)<=3, "invalid neutral start")
        require(0<t-previous<500 and (lx,ly,passed,failed)==("0","0",str(expected),"0") and
                phase==("foot-ready" if t>=1000 and i>=5 else "foot-home"), "unexpected neutral sample")
        require(math.dist(pos, first)<=.50002, "uncommanded travel")
        drift = max(drift, math.dist(pos, first))
        previous = t
    reads, axes = _reads(path/"main.log", start, int(stamp))
    require(44500<=t<45000 and not any(map(any,axes.values())), "incomplete or active control")
    return dict(rows=len(rows), elapsed_ms=t, drift_m=round(drift,3), p1_reads=sum(map(len, reads.values())))


def steering(path):
    """Match the external feedback loop to P1 without assuming every command survived a stall."""
    import csv
    from pilot import Pilot, WAYPOINTS
    with (path/"fold-drive.csv").open() as stream:
        samples = list(csv.DictReader(stream))
    commands = (path/"input.csv").read_text().splitlines()
    require(len(commands) in (len(samples)-1,len(samples)), "missing sender decisions")
    pilot = Pilot()
    active = 0
    for i, line in enumerate(commands):
        stamp, goal, x, y = line.split(",")
        x, y = float(x), float(y)
        pose = samples[i]
        require(stamp==pose["stamp"] and math.dist(pilot.step(pose),(x,y)) < 1e-6 and int(goal)==pilot.i,
                "command disagrees with route or camera")
        if i+1 == len(samples):
            break
        lx, ly = (int(samples[i+1][axis]) for axis in ("lx","ly"))
        if lx or ly:
            require(math.dist((lx,ly),(x*32767,-y*32767))<=2, "unexpected effective P1")
            active += 1
    require(active and pilot.i==len(WAYPOINTS) and x==y==0, "missing release")
    return dict(p1_poses=active, goals=pilot.i)
