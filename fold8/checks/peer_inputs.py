"""Compare two moments in the lifetime of specific captured CE render targets."""
import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path
import struct
import sys

from port_draws import HERE, RECORD, need

TAGS = ("mrt2", "tone0", "mrt3", "tone6")
SHADERS = {(1356, 0xfc0a086eb7aa5ee6): "ps1356", (1612, 0x070cca8da6aa657f): "ps1612"}
FIELDS = ("rt0_runs mrt tone intervening first last ps1356 ps1612 "
          "changed win_changed overlap only_native only_win union delta_g_or_a "
          "motion_changed win_motion_changed evidence_sha256").split()


def readbacks(path, win, digest):
    import numpy as np
    arrays = {}
    for tag in TAGS:
        file = win / (tag + ".raw") if win else path.with_name(path.name + "-" + tag + ".raw")
        data = file.read_bytes()
        digest.update(data)
        dtype = "<u4" if tag in TAGS[:2] else "<u2"
        arrays[tag] = np.frombuffer(data, dtype=dtype).reshape(1540, 2040)
    return arrays


def inspect(data, frame, draws, mrt, tone, ids):
    draws_seen = 0
    last_rt = None
    stats = Counter()
    timeline, state = [], {}

    def finish(n):
        nonlocal last_rt
        if not n:
            return
        need(all(tag in state for tag in ("rt01", "rt23", "depth", "viewport", "shader")),
             "missing state")
        primary = state["rt01"][:4]
        stats["rt0_runs"] += primary != last_rt
        last_rt = primary
        attachments = [state[tag][off:off+8] for tag in ("rt01", "rt23") for off in (0, 8)]
        ps = state["shader"][5:8]
        key = ps[0], ps[1] | (ps[2] << 32)
        if n == mrt:
            need(tuple(x[0] for x in attachments[2:]) == ids, "MRT tokens differ")
        if n == tone:
            need(key[1] == 0x05080a0dc2bf80b3, "unexpected final shader")
        if not mrt < n < tone:
            return
        for slot, rt in enumerate(attachments):
            if rt[0] not in ids or not rt[6]:
                continue
            need(slot == 0 and rt[0] == ids[0] and rt[1:4] == (2040, 1540, 35)
                 and rt[6] == 5, "unexpected writable attachment")
            need(key in SHADERS and state["depth"][6:9] == (1, 0, 5)
                 and state["viewport"][11:15] == (1, 5, 6, 1), "different draw state")
            timeline.append(n)
            stats[SHADERS[key]] += 1

    ended = False
    for i, record in enumerate(RECORD.iter_unpack(data), 1):
        _, _, number, seq, hr, size, op = record[:7]
        op = op.split(b"\0", 1)[0].decode()
        args = record[7:7+size]
        need(not ended and (number, seq) == (frame, i) and size <= 16, "bad record order")
        if i == 1:
            need(op == "frame.begin", "missing begin")
        if op.startswith("dev_draw_"):
            need(hr == 0, "failed draw")
            finish(draws_seen)
            draws_seen += 1
            state = {}
        elif op.startswith("state."):
            need(hr == 0 and size == 16 and op[6:] not in state, "invalid state")
            state[op[6:]] = args
        elif op == "frame.end":
            need(not hr and args == (draws, 0) and draws_seen == draws, "lost draws")
            finish(draws_seen)
            ended = True
        elif mrt <= draws_seen < tone:
            need(op not in ("dev_clear", "dev_stretch_rect", "dev_color_fill",
                            "dev_update_surface", "dev_update_texture"), "recheck external writes")
    need(ended, "truncated capture")
    stats.update(mrt=mrt, tone=tone, intervening=len(timeline),
                 first=min(timeline, default=0), last=max(timeline, default=0))
    return stats


def measure(frames, row):
    import numpy as np
    folder = frames / row["run"] / row["scene"]
    path = folder / row["frame"]
    data = path.with_suffix(".bin").read_bytes()
    need(hashlib.sha256(data).hexdigest() == row["bin_sha256"], "unexpected frame")
    post = path.with_suffix(".post").read_bytes()
    info = {}
    for fields in csv.reader(post.decode().splitlines()):
        tag = fields[1]
        if tag in TAGS:
            expected = (35, 4) if tag in TAGS[:2] else (111, 2)
            need(tag not in info and tuple(map(int, fields[3:5])) == (2040, 1540)
                 and (int(fields[5]), int(fields[8])) == expected
                 and int(fields[-1], 16) == 0, "bad readback")
            info[tag] = (int(fields[0]), int(fields[2], 16))
    mrt, tone = info["mrt2"][0], info["tone0"][0]
    ids = info["mrt2"][1], info["mrt3"][1]
    need(mrt == info["mrt3"][0] < tone == info["tone6"][0] == int(row["tone_draw"])
         and all(ids) and ids[0] != ids[1] and ids == (info["tone0"][1], info["tone6"][1]),
         "unexpected surface identity")
    stats = inspect(data, int(row["frame"]), int(row["draws"]), mrt, tone, ids)
    digest = hashlib.sha256(post)
    native = readbacks(path, None, digest)
    win = readbacks(None, frames / "Win" / row["scene"], digest)
    delta = native["mrt2"] ^ native["tone0"]
    a, b = delta != 0, win["mrt2"] != win["tone0"]
    count = np.count_nonzero
    stats.update(changed=count(a), win_changed=count(b), overlap=count(a & b),
                 only_native=count(a & ~b), only_win=count(~a & b), union=count(a | b),
                 delta_g_or_a=count(delta & 0xc00ffc00),
                 motion_changed=count(native["mrt3"] != native["tone6"]),
                 win_motion_changed=count(win["mrt3"] != win["tone6"]))
    stats["evidence_sha256"] = digest.hexdigest()
    return stats


def shader_names(directory):
    found = set()
    for fx in sorted(directory.glob("*.fxc")):
        data, pos = fx.read_bytes(), 1
        while (pos := data.find(b"\x00\x03\xff\xff", pos+1)) >= 0:
            length, = struct.unpack_from("<H", data, pos-2)
            if length not in (1356, 1612):
                continue
            code = data[pos:pos+length]
            if len(code) != length or not code.endswith(b"\xff\xff\0\0"):
                continue
            h = 14695981039346656037
            for v in code:
                h = ((h ^ v) * 1099511628211) & 0xffffffffffffffff
            if (length, h) in SHADERS:
                found.add((length, h))
                print(f"{length} {h:016x} {fx.name}", file=sys.stderr)
    need(found == set(SHADERS), "shader candidates missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    parser.add_argument("--fxc", type=Path, help="optional original win32_30_nv8 folder")
    opt = parser.parse_args()
    if opt.fxc:
        shader_names(opt.fxc)
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(["run", "scene", "frame", *FIELDS])
    with (HERE.parent / "evidence/post-frames.csv").open() as stream:
        for row in csv.DictReader(stream):
            stats = measure(opt.frames, row)
            output.writerow([row["run"], row["scene"], row["frame"], *(stats[k] for k in FIELDS)])


if __name__ == "__main__":
    main()
