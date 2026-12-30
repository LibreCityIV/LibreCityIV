"""Verify the FP16 colour changes from one CE ripple strip per 953 frame."""
import argparse
import base64
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct

import frame_diff
import iv_ripple_draw
import iv_trial
import pass953_inspect as pilot
import pass953_pair
from pass953_inspect import require
from playground_framing import HEIGHT, WIDTH


# Fixed before the pixel experiment, using the original 953 gate. This is
# an area of interest, not a segmentation of a particular vehicle or wheel.
ROAD = (552, 728, 800, 400)  # left, top, width, height
MASK_BYTES = WIDTH * HEIGHT // 8
MARKER = re.compile(r"\[FoldTrace\] frame=(\d+) events=(\d+) dropped=0 capture=ok\b")
LIFE_MS = 680  # iv_ripples.c, including the tail that can round down to zero alpha


def describe(data, *, size=(WIDTH, HEIGHT)):
    """Top row first, least significant bit on the left. Bounds are inclusive."""
    w, h = size
    require(w > 0 and h > 0 and not w % 8 and len(data) == w*h//8, "wrong RGB mask length")
    left, top, width, height = ROAD
    rgb = road = 0
    column_bits = 0
    y0 = y1 = -1
    stride = w // 8
    for y in range(h):
        row = int.from_bytes(data[y*stride:(y+1)*stride], "little")
        if not row:
            continue
        if not rgb:
            y0 = y
        y1 = y
        rgb += row.bit_count()
        column_bits |= row
        if top <= y < top + height:
            road += ((row >> left) & ((1 << width) - 1)).bit_count()
    x0 = (column_bits & -column_bits).bit_length() - 1
    x1 = column_bits.bit_length() - 1
    return dict(rgb=rgb, road_rgb=road, bounds=[x0, y0, x1, y1],
                sha256=hashlib.sha256(data).hexdigest())


def raw_ppm(path, *, size=(WIDTH, HEIGHT)):
    raw = pilot.regular(path).read_bytes()
    header = f"P6\n{size[0]} {size[1]}\n255\n".encode()
    require(raw.startswith(header) and len(raw) == len(header) + 3*size[0]*size[1], "wrong P6 layout")
    return raw[len(header):]


def verify_preview(before, after, data, *, width=WIDTH):
    # Quantization can lose small changes, but cannot create new ones.
    changed = peak = 0
    for row in range(0, len(before), 3*width):
        a = before[row:row+3*width]
        b = after[row:row+3*width]
        if a == b:
            continue
        for offset in range(0, len(a), 3):
            x, y = a[offset:offset+3], b[offset:offset+3]
            if x == y:
                continue
            bit = (row+offset)//3
            require(data[bit//8] & (1 << (bit%8)), "preview change outside the FP16 mask")
            peak = max(peak, *(abs(i-j) for i, j in zip(x, y)))
            changed += 1
    return dict(rgb8=changed, max_rgb8=peak)


def verify_samples(path, before, after, data, event, *, width=WIDTH):
    """Recompute the reported extrema and the HDR previews at every marked pixel."""
    count = int(event["rgb"])
    require(event["curve"] == "hdr1" and int(event["raw"]) == int(count != 0),
            "missing raw FP16 samples or unsupported curve")
    peak = brighter = darker = 0
    low, high = (math.inf, -math.inf) if count else (0, 0)
    sample = None
    if count:
        raw = pilot.regular(path, count*12).read_bytes()
        require(len(raw) == count*12, "wrong FP16 sample count")
        samples = struct.iter_unpack("<6e", raw)
        for i, byte in enumerate(data):
            while byte:
                pos = 8*i + (byte & -byte).bit_length()-1
                byte &= byte-1
                item = next(samples)
                require(all(map(math.isfinite, item)), "non-finite sample")
                a, b = item[:3], item[3:]
                require(a != b, "mask marks an unchanged RGB sample")
                brighter += all(w >= v for v, w in zip(a, b))
                darker += all(w <= v for v, w in zip(a, b))
                for j, (v, w) in enumerate(zip(a, b)):
                    for value, image in ((v, before), (w, after)):
                        x = max(value, 0.)
                        require(abs(image[3*pos+j] - 255*x/(1+x)) <= .5001,
                                "exposure or position mismatch in RT0 preview")
                    if v == w:
                        continue
                    low, high = min(low, v, w), max(high, v, w)
                    if abs(v-w) > peak:
                        peak = abs(v-w)
                        sample = dict(x=pos % width, y=pos // width, before=a, after=b)
    else:
        require(not path.exists(), "unexpected samples for empty mask")
    for key, value in (("low", low), ("high", high), ("max_rgb", peak)):
        require(math.isclose(iv_trial.number(event[key]), value, rel_tol=2e-7),
                "FP16 samples disagree with logged extrema")
    return dict(curve="hdr1", low=low, high=high, strongest=sample,
                brighter=brighter, darker=darker, mixed=count-brighter-darker)


def pixels(trace, draw, event, *, mac_foot=False):
    size = (960, 540) if mac_foot else (WIDTH, HEIGHT)
    w, h = size
    require(event["status"] == "ok" and event["mask"] == "1", "probe or mask write failed")
    require(all(int(event[k]) == draw[k] for k in ("frame", "draw", "primitives")),
            "pixel probe does not match the recorded strip")
    require(int(event["nonfinite"]) == 0, "non-finite FP16 change")
    stem = f"{draw['frame']}-{draw['draw']}"
    data = pilot.regular(trace / (stem + ".mask"), w*h//8).read_bytes()
    values = describe(data, size=size)
    if mac_foot:
        del values["road_rgb"]  # The Fold road rectangle is outside this camera.
    require(int(event["rgb"]) == values["rgb"] and
            [int(event[k]) for k in ("x0", "y0", "x1", "y1")] == values["bounds"],
            "RGB mask disagrees with device count or bounds")
    alpha = int(event["alpha"])
    require(0 <= alpha <= w * h, "invalid alpha count")
    peaks = {}
    for key, count in (("max_rgb", values["rgb"]), ("max_alpha", alpha)):
        delta = iv_trial.number(event[key])
        require(0 <= delta <= 131008 and bool(delta) == bool(count), "invalid FP16 delta")
        peaks[key] = delta
    hdr_fields = {"curve", "raw", "low", "high"}
    require(not hdr_fields.intersection(event) or hdr_fields.union({"pair"}).issubset(event),
            "incomplete FP16 probe metadata")
    if "pair" in event:
        require(event["pair"] == "1", "RT0 preview capture failed")
        before, after = [raw_ppm(trace / f"{stem}-{name}.ppm", size=size) for name in ("pre", "A")]
        values.update(verify_preview(before, after, data, width=w))
        require(values["max_rgb8"] <= math.ceil(peaks["max_rgb"] * 255), "impossible preview change")
        if "curve" in event:
            values.update(verify_samples(trace / (stem + ".f16"), before, after, data, event, width=w))
    return dict(**draw, **values, **peaks, alpha=alpha)


def mask_names(take):
    return {f.name for f in (take / "trace").iterdir() if f.suffix == ".mask"}


def compare(stock, take):
    """Pair by capture ordinal, never by smallest apparent movement."""
    control = iv_ripple_draw.audit(stock)
    log = pilot.regular(stock / "run.log").read_text(errors="replace")
    require(not control["ripples"] and not mask_names(stock)
            and not iv_trial.parse(log.splitlines())["ripple_pixels"], "not a clean control")
    pair = pass953_pair.compare(stock, take)
    paths = []
    for path in (stock, take):
        with pilot.regular(path / "fold-pass953.csv").open(newline="", encoding="ascii") as src:
            paths.append({int(row["frame"]): row for row in csv.DictReader(src)})
    for sample in pair["upper_half"]:
        a, b = [path[n] for path, n in zip(paths, sample["frames"], strict=True)]
        sample["play_delta_ms"] = abs(int(a["play_ms"]) - int(b["play_ms"]))
        coords = [[float(r[k]) for k in ("x", "y", "z")] for r in (a, b)]
        sample["car_delta_m"] = round(math.dist(*coords), 4)
    return dict(upper_half=pair["upper_half"], p90_limit_px=pair["p90_limit_px"])


def player_trigger(events, frames):
    trigger, = events["foot_capture"]
    require(int(trigger["first"]) == frames[0] and trigger["material"] in ("96", "97"),
            "expected player contact with puddle material")
    require(len(events["docks_walk"]) == len(events["docks_end"]) in (1, 2), "missing completed walk")
    windows = [(a,b) for a,b in zip(events["docks_walk"], events["docks_end"])
               if a["ms"] <= trigger["ms"] < b["ms"]]
    require(len(windows) == 1, "step outside the completed walk")
    walk, end = windows[0]
    require(walk["site"] == end["site"] and
            end["crossed"] == "1" and iv_trial.number(end["along"]) >= 1.9,
            "step outside the completed walk")
    return player_contact(events, trigger, walk)


def player_contact(events, trigger, walk):
    """Match the actual foot, support material and first accepted ring in a walk."""
    def matches(r):
        return (r.get("step") == trigger["step"] and r.get("player") == "1"
                and r["ms"] == trigger["ms"] and r["material"] == trigger["material"])
    steps = [r for r in events["step_raw"] if matches(r)]
    require(len(steps) == 1, "missing or ambiguous player step")
    step = steps[0]
    contacts = [r for r in events["ripple_contact"] if matches(r)]
    require(len(contacts) == 1, "missing or ambiguous player contact at trigger")
    contact = contacts[0]
    require(contact["result"] == "created",
            f"step {int(step['step'])} did not create a wave at trigger ({contact['result']})")
    require(trigger.get("trigger") == "contact", "capture was not armed by the player contact")
    accepted = [r for r in events["ripple_contact"]
                if r.get("player") == "1" and r["ms"] >= walk["ms"] and r["result"] == "created"
                and r["material"] in ("96", "97") and r["active"] == "1"]
    require(accepted and accepted[0] == contact, "missed an earlier player puddle contact")
    require(step["water"] == "1" and step["mode"] in ("2", "3", "4") and
            contact["active"] == "1" and contact["wheel"] == "0" and
            contact.get("eligible", "1") == "1",
            "player step did not create an active puddle wave")
    result = dict(step=int(step["step"]), material=int(step["material"]), trigger="contact",
                  foot=int(step["foot"]), ms=step["ms"], mode=int(step["mode"]), site=int(walk["site"]))
    if "center_z" in contact:
        # Both heights are rounded to millimetres. An older log has only the bone.
        center = [iv_trial.number(contact[k]) for k in ("x", "y", "center_z")]
        require(round(abs(center[2] - iv_trial.number(contact["z"])), 3) <= .351,
                "step too far from the support plane")
        result["center_xyz"] = center
    return result


def player_waves(events, trigger):
    """Include the previous walk. Count creations even if absent from the strip."""
    return sum(r.get("player") == "1" and r["result"] == "created"
               and r["ms"] > trigger["ms"] - LIFE_MS for r in events["ripple_contact"])


def mac_step(out, events, log):
    """Three full Mac FF frames for one player step. No phone or final-image claim."""
    trigger, = events["foot_capture"]
    walk, = events["puddle_start"]
    end, = events["puddle_end"]
    require(walk["ms"] <= trigger["ms"] < end["ms"] and walk["site"] == end["site"] == "21"
            and end["crossed"] == "1" and trigger["material"] in ("96", "97"), "wrong walk")
    contact = player_contact(events, trigger, walk)
    first = int(trigger["first"])
    frames = list(range(first, first+3))
    require(first > 0 and [int(r["frame"]) for r in events["ripple_pixels"]] == frames,
            "expected three consecutive Mac ripple samples")
    trace, = (out / "fold-traces").iterdir()
    require({p.name for p in trace.glob("*.bin")} == {f"{n}.bin" for n in frames},
            "unexpected Mac command streams")
    # Check the clip range during the walk, not during loading or teardown.
    street = log.partition("IvTrial: city_start ")[2].partition("IvTrial: city_end ")[0]
    samples = [dict(p.split("=", 1) for p in line.split() if "=" in p)
               for line in street.splitlines() if "[FF512] post=" in line]
    frusta = {(iv_trial.number(r["clip"]),iv_trial.number(r["ratio"])) for r in samples}
    require(len(frusta) == 1, "missing or ambiguous FF street camera")
    near, ratio = frusta.pop()
    result = []
    for n, event in zip(frames, events["ripple_pixels"], strict=True):
        data = frame_diff.read(trace / f"{n}.bin")
        require(data[-1].frame == n and f"[FoldTrace] frame={n} events={len(data)} dropped=0 capture=ok" in log,
                "incomplete Mac foot frame")
        strip = iv_ripple_draw.ff512_foot(data, frustum=(near,near*ratio))
        require(strip.states["state.rt01"].args[1:4] == (960,540,113), "wrong Mac foot target")
        # Mac host_frame counts finished Presents. Both events describe the next one.
        submit, = [r for r in events["ripple_submit"] if int(r["host_frame"])+1 == n]
        require(int(event["host_frame"])+1 == n and submit["subject"] == "3" and submit["wheels"] == "0"
                and submit["feet"] == submit["total"] == submit["player"] == "1" and submit["vertices"] == "6"
                and 0 <= submit["ms"]-contact["ms"] < LIFE_MS and event.get("curve") == "hdr1",
                "strip does not match the foot submission")
        draw = dict(frame=n, draw=strip.number, primitives=strip.call.args[3])
        result.append(pixels(trace, draw, event, mac_foot=True))
    return dict(contact=contact, near=near, far=near*ratio, samples=result)


def foot_draw(n, draws, submit, trigger):
    strip, = iv_ripple_draw.strips(draws)
    total, vertices = int(submit["total"]), int(submit["vertices"])
    require(submit["subject"] == "3" and submit["wheels"] == "0" and
            1 <= int(submit["player"]) == int(submit["feet"]) == total <= 12,
            "expected the player's waves only")
    require(0 <= submit["ms"] - trigger["ms"] < LIFE_MS and
            vertices == total * 6 == strip.call.args[3] + 2, "wrong time or strip size")
    return dict(frame=n, game_ms=submit["ms"], draws=1, draw=strip.number, wheels=0,
                feet=total, total=total, player=total, vertices=vertices, primitives=vertices-2)


def audit(take, stock=None, *, foot=False, gate_only=False):
    require(not (foot and stock), "the separate stock take only covers the wheel gate")
    require(not gate_only or not (stock or foot), "gate-only mode accepts just the failed take")
    info = pilot.inspect(take, gate_only=gate_only)
    ids = info["captured_frames"]
    foot_ids = info.get("foot_frames") or []
    selected = foot_ids if foot else ids
    require(len(selected) == 3 and selected == list(range(selected[0], selected[0]+3)),
            "missing three consecutive frames for requested subject")
    log = pilot.regular(take / "run.log").read_text(errors="replace")
    events = iv_trial.parse(log.splitlines())
    iv_trial.startup(events, "ripples")
    trigger = player_trigger(events, selected) if foot else None
    with pilot.regular(take / "fold-pass953.csv").open(newline="", encoding="ascii") as src:
        times = {int(r["frame"]): int(r["game_ms"]) for r in csv.DictReader(src)}
    markers = list(MARKER.finditer(log))
    require([int(m[1]) for m in markers] == ids + foot_ids, "capture markers do not match trace")
    probes = events["ripple_pixels"]
    sampled = [int(r["frame"]) for r in probes if int(r["frame"]) in selected]
    for n in selected:
        if n not in sampled:
            # The native probe only logs the audited program pair. Check the
            # trace for another waterFx variant before reporting a missing probe.
            records = frame_diff.read(take / "trace" / f"{n}.bin")
            strips = list(iv_ripple_draw.strips(frame_diff.draws(records)))
            raise ValueError(f"frame {n}: missing pixel probe, {len(strips)} matching strips")
    require(sampled == selected, "expected one pixel probe per selected frame")
    require(all(int(r["frame"]) in ids + foot_ids for r in probes) and
            mask_names(take) == {f"{r['frame']}-{r['draw']}.mask" for r in probes if r.get("mask") == "1"},
            "missing or stale RGB mask")
    require({p.name for p in (take / "trace").glob("*.f16")} ==
            {f"{r['frame']}-{r['draw']}.f16" for r in probes if r.get("raw") == "1"},
            "missing or stale raw FP16 samples")
    frames = []
    previous = 0
    created = 0
    isolated = True
    for marker in markers:
        n = int(marker[1])
        segment = log[previous:marker.start()]
        previous = marker.end()
        if n not in selected:
            if foot:
                created += player_waves(iv_trial.parse(segment.splitlines()), trigger)
            continue
        window = iv_trial.parse(segment.splitlines())
        probe, = window["ripple_pixels"]
        require(int(probe["frame"]) == n, "probe outside capture interval")
        records = frame_diff.read(take / "trace" / f"{n}.bin")
        require(len(records) == int(marker[2]), "inconsistent binary event count")
        draws = frame_diff.draws(records)
        if foot:
            # The CE hook logs a submission synchronously after the probed draw.
            pre, _, post = segment.partition("event=ripple_pixels")
            # Drop the probe's unfinished log prefix before parsing.
            before = iv_trial.parse(pre.splitlines()[:-1])
            after = iv_trial.parse(post.splitlines())
            if n == selected[0]:
                # Game time can stay fixed across a draw and the next step.
                require(any(r.get("player") == "1" and r["ms"] == trigger["ms"]
                            and int(r["step"]) == trigger["step"] and r["result"] == "created"
                            and int(r["material"]) == trigger["material"]
                            for r in before["ripple_contact"]),
                        "missing player contact before first pixel probe")
            submit, = after["ripple_submit"]
            d = foot_draw(n, draws, submit, trigger)
            created += player_waves(before, trigger)
            isolated = isolated and created == d["player"] == 1
            d["step_age_ms"] = d["game_ms"] - trigger["ms"] if isolated else None
            created += player_waves(after, trigger)
        else:
            submissions = [r for r in events["ripple_submit"] if r["ms"] == times[n]]
            require(submissions == [r for r in window["ripple_submit"] if r["ms"] == times[n]],
                    "wheel submission outside frame")
            d = iv_ripple_draw.correlate(n, times[n], draws, submissions, True)
            subject = submissions[0].get("subject", "0")
            require(subject in ("0", "1"), "wrong ripple subject for wheel draw")
            if subject == "1":
                require(d["wheels"] == d["total"] and submissions[0]["player"] == "0",
                        "other sources in isolated wheel draw")
        frames.append(pixels(take / "trace", d, probe))
    times = [f["game_ms"] for f in frames]
    require(times == sorted(set(times)), "repeated or misordered game time")
    require(len({("rgb8" in f, f.get("curve")) for f in frames}) == 1, "partial RT0 preview series")
    scope = "player" if foot else "vehicle" if all(f["wheels"] == f["total"] for f in frames) else "all_waves"
    report = dict(scope=f"single_draw_rt0_fp16_{scope}", final_visibility_checked=False,
                  road_xywh=list(ROAD), frames=frames)
    if trigger:
        report["step"] = trigger
    if gate_only:
        report["scene_failure"] = pilot.regular(take / "fold-pass953.result", 256).read_text("ascii")[5:].strip()
        require(report["scene_failure"] in ("world-changed", "docks-no-floor"), "unexpected failure")
    if stock is not None:
        report["control"] = compare(stock, take)
    return report


def encode_ppm(path):
    """Lossless transport for an original 953 P6, without colour or size changes."""
    import cv2
    import numpy as np

    rgb = np.frombuffer(raw_ppm(path), np.uint8).reshape(HEIGHT, WIDTH, 3)
    ok, image = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    require(ok, "PNG encoding failed")
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii")


def gallery(take, stock, report, out):
    require(not out.resolve().is_relative_to(Path(__file__).resolve().parents[2]),
            "keep original game frames outside the clone")
    images = []
    for i, d in enumerate(report["frames"]):
        trace = take / "trace"
        data = pilot.regular(trace / f"{d['frame']}-{d['draw']}.mask", MASK_BYTES).read_bytes()
        require(hashlib.sha256(data).hexdigest() == d["sha256"], "mask changed after audit")
        item = dict(mask=base64.b64encode(data).decode("ascii"),
                    target=encode_ppm(trace / f"{d['frame']}.ppm"))
        if "rgb8" in d:
            stem = f"{d['frame']}-{d['draw']}"
            item["before"] = encode_ppm(trace / (stem + "-pre.ppm"))
            item["after"] = encode_ppm(trace / (stem + "-A.ppm"))
        if stock is not None:
            a, b = report["control"]["upper_half"][i]["frames"]
            require(b == d["frame"], "target frame changed after pairing")
            item["stock"] = encode_ppm(stock / "trace" / f"{a}.ppm")
        images.append(item)
    payload = json.dumps(dict(stats=report, images=images), separators=(",", ":"), allow_nan=False)
    with open(out, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as dst:
        dst.write(HTML.replace("/*DATA*/", payload))


HTML = r"""<!doctype html>
<html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<title>GTA IV · Рябь под колёсами</title>
<style>
*{box-sizing:border-box}
body{margin:0 auto;padding:24px;max-width:1520px;color:#eff4f1;background:#101719;
 font:15px/1.48 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header,.row,nav{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
nav{justify-content:flex-start;gap:6px}
small{font-size:12px;letter-spacing:.1em;color:#91dbca;font-weight:650}
h1{font-size:clamp(25px,3vw,38px);letter-spacing:-.04em;margin:4px 0 8px;line-height:1.15}
#verdict{font-size:clamp(17px,2vw,22px);font-weight:550;letter-spacing:-.015em;margin:18px 0 8px}
p{color:#bdcccc;margin:8px 0}#guide{max-width:1020px}
button{color:#edf5f2;background:#243334;cursor:pointer;border:none;padding:9px 14px;
 border-radius:8px;font:inherit;font-weight:570}
button:hover{background:#324749}
button[aria-pressed=true]{color:#102821;background:#91e7cd}
button:disabled{opacity:.55;cursor:default}
button:focus-visible,canvas:focus-visible{outline:2px solid white;outline-offset:3px}
#mask[aria-pressed=true]{background:#ffcb73;color:#362500}
.toolbar{border-top:1px solid #364444;padding-top:16px;margin-top:18px}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:14px}
figure{margin:0}figcaption{color:#c3d0cf;font-size:14px;padding:0 0 6px}
canvas{display:block;width:100%;height:auto;background:#243334;border-radius:10px;cursor:zoom-in}
canvas.pixels{image-rendering:pixelated}
.meta{color:#a7bbbb;font-size:14px}#drift{color:#ffc884}#coords{white-space:nowrap}
dl{display:grid;grid-template-columns:repeat(4,1fr);margin:18px 0 14px;background:#1a2629;border-radius:12px;padding:16px;gap:14px}
dt{color:#adc3c2;font-size:13px}dd{font-size:clamp(18px,2.1vw,27px);font-weight:600;letter-spacing:-.02em;margin:3px 0 0}
details{padding:10px 0;border-top:1px solid #364444}summary{cursor:pointer;color:#91e7cd}
@media(max-width:850px){body{padding:14px}.pair{grid-template-columns:1fr}dl{grid-template-columns:repeat(2,1fr)}button{padding:7px 10px}}
</style>
<header><div><small id="scene">GTA IV &nbsp; / &nbsp; FOLD8 &nbsp; / &nbsp; ПРОЕЗД 953</small><h1 id="title">Рябь под колёсами</h1></div>
<nav id="frames" aria-label="Номер кадра"><button>Кадр 1</button><button>Кадр 2</button><button>Кадр 3</button></nav></header>
<div id="failure" style="color:#ffcb73"></div>
<div id="verdict" aria-live="polite"></div>
<p id="guide"></p>
<div class="row toolbar">
<nav aria-label="Область кадра"><button id="trail">След целиком</button><button id="road">Под машиной</button><button id="full">Весь кадр</button><button id="zoom">Крупнее</button><button id="hot" hidden>Пик изменения</button></nav>
<nav aria-label="Сравнение"><button id="rt" hidden>До и после в RT0</button><button id="final" hidden>Кадр игры</button>
<button id="control" hidden>Слева без ряби</button><button id="blink" hidden>Чередовать</button><button id="mask">Подсветка RT0</button></nav>
</div>
<div class="pair">
<figure><figcaption id="labelA"></figcaption><canvas width="800" height="400" id="a" aria-label="Исходный снимок"></canvas></figure>
<figure><figcaption id="labelB"></figcaption><canvas width="800" height="400" id="b" aria-label="Снимок с переключаемой маской"></canvas></figure>
</div>
<div class="row meta"><p>Нажмите на нужное место для увеличения. Стрелки ← → переключают кадры.</p><span id="coords"></span></div>
<div id="drift"></div>
<dl>
<div><dt>Пиксели RGB во всём RT0</dt><dd id="total"></dd></div>
<div><dt>Пиксели RGB во фрагменте</dt><dd id="local"></dd></div>
<div><dt>Макс. изменение канала RGB</dt><dd id="peak"></dd></div>
<div><dt>Пиксели с изменением альфы</dt><dd id="alpha"></dd></div>
</dl>
<p id="sources"></p>
<p id="conversion"></p><p id="sample"></p>
<p>Измерение сделано до и после одной отрисовки в промежуточном цветовом буфере RT0. Подсветка отмечает координаты изменений. Последующие проходы могут изменить и закрыть след. Видимость в финальном цвете не установлена.</p>
<details><summary>Как проверены данные</summary><p id="audit"></p>
<p>Сравнивались численные значения FP16 по каналам. Для подсветки достаточно изменения одного из трёх цветовых каналов. В счётчик альфы входят и точки с одновременным изменением цвета. Максимальная разница указана в линейных единицах RT0. Маска не измеряет яркость экрана.</p>
<p>«След целиком» охватывает границы трёх масок с запасом. Оба окна используют одни координаты и масштаб. Исходные кадры 2040 × 1540 без коррекции контраста и выравнивания.</p></details>
<script>
const {stats,images}=/*DATA*/;
const paired=!!images[0].before, foot=stats.step;
const el=id=>document.getElementById(id), txt=(id,s)=>el(id).textContent=s;
if(stats.scene_failure)txt("failure","Проезд завершён. Следующий этап в доках остановлен с кодом "+stats.scene_failure+". Здесь показаны только колёса.");
const press=(id,on)=>el(id).setAttribute("aria-pressed",on);
const fmt=x=>x.toLocaleString("ru-RU",{maximumSignificantDigits:5});
const buttons=[...el("frames").children], full=[0,0,2040,1540];
const fit=(v,limit)=>Math.max(0,Math.min(limit,Math.round(v)));
function extent(){
 const rows=stats.frames.filter(f=>f.rgb);
 if(!rows.length)return foot?full:stats.road_xywh;
 const axis=(k,limit,min)=>{
  const lo=Math.min(...rows.map(f=>f.bounds[k]));
  const hi=Math.max(...rows.map(f=>f.bounds[k+2]));
  const size=Math.min(limit,Math.max(min,hi-lo+81));
  return [fit((lo+hi+1-size)/2,limit-size),size];
 };
 const [x,w]=axis(0,2040,foot?480:paired?440:840), [y,h]=axis(1,1540,foot?274:paired?220:400);
 if(foot){
  const top=Math.min(...rows.map(f=>f.bounds[1])), bottom=Math.max(...rows.map(f=>f.bounds[3]));
  const height=Math.min(1540,Math.max(h,bottom-top+185));
  return [x,fit(bottom+58-height,1540-height),w,height];
 }
 return [x,y,w,h];
}
const trail=extent(), distinct=stats.frames.some(f=>f.rgb8>0);
function detail(f){
 const [x,y,r,b]=f.bounds;
 return [fit((x+r)/2-108,1824),fit((y+b)/2-64,1412),216,128];
}
const direct=!!(foot&&paired&&stats.frames[2].rgb8);
let i=foot?2:1, region=direct?detail(stats.frames[2]):trail;
let light=!direct, stock=false, rt=direct, revision=0;
let blink=0, pre=false, hot=false;
el("blink").hidden=!distinct;
el("control").hidden=!stats.control;
el("trail").hidden=trail===stats.road_xywh||trail===full;
el("road").hidden=!!foot;
el("rt").hidden=el("final").hidden=!paired;
if(foot){
 document.title="GTA IV · Рябь от шагов";
 txt("title","Рябь от шагов игрока");
 txt("trail","Стопа и след");
 buttons.forEach((b,j)=>b.textContent="Кадр "+(j+1)+" · "+fmt(stats.frames[j].rgb)+" пкс");
 txt("scene","GTA IV  /  FOLD8  /  "+([21,22].includes(foot.site)?"БОХАН  /  ":"")+"ТОЧКА "+foot.site);
}
function decode(url){
 return new Promise((ok,fail)=>{
  const image=new Image();
  image.onload=()=>ok(image);
  image.onerror=()=>{txt("verdict","Браузер не открыл снимок. Попробуйте открыть файл локально.");fail()};
  image.src=url;
 });
}
function layer(image){
 const bytes=atob(image.mask), canvas=document.createElement("canvas");
 canvas.width=2040;canvas.height=1540;
 const ctx=canvas.getContext("2d"), pixels=ctx.createImageData(2040,1540);
 for(let j=0;j<bytes.length;j++){
  const bits=bytes.charCodeAt(j);if(!bits)continue;
  for(let k=0;k<8;k++)if(bits & (1<<k)){
   const p=(j*8+k)*4;
   pixels.data[p]=255;pixels.data[p+1]=188;pixels.data[p+2]=60;pixels.data[p+3]=221;
  }
 }
 ctx.putImageData(pixels,0,0);
 return {bytes,canvas};
}
function painted(bits,box){
 if(box===full)return stats.frames[i].rgb;
 if(box===stats.road_xywh)return stats.frames[i].road_rgb;
 const [x,y,w,h]=box;let n=0;
 for(let row=y;row<y+h;row++)for(let p=row*2040+x;p<row*2040+x+w;p++)
  n+=(bits.charCodeAt(p>>3)>>(p&7))&1;
 return n;
}
function render(id,image,overlay){
 const c=el(id),ctx=c.getContext("2d");
 c.width=region[2];c.height=region[3];
 c.classList.toggle("pixels",c.width<=320);
 ctx.drawImage(image,...region,0,0,c.width,c.height);
 if(overlay)ctx.drawImage(overlay,...region,0,0,c.width,c.height);
}
async function show(){
 const version=++revision, f=stats.frames[i], im=images[i], pair=stats.control?.upper_half[i];
 if(!f.strongest)hot=false;
 if(hot)region=[fit(f.strongest.x-48,1944),fit(f.strongest.y-24,1492),96,48];
 el("hot").hidden=!f.strongest;
 press("hot",hot);press("blink",!!blink);
 txt("blink",blink?"Остановить":"Чередовать");
 buttons.forEach((b,j)=>b.setAttribute("aria-pressed",j===i));
 press("road",region===stats.road_xywh);press("full",region===full);
 press("trail",region===trail);press("zoom",!hot&&region!==stats.road_xywh&&region!==full&&region!==trail);
 press("control",stock);press("mask",light&&!!f.rgb);el("mask").disabled=!f.rgb;
 press("rt",rt);press("final",!rt&&!stock);
 im.layers??=layer(im);
 im.cache??={};
 const load=name=>im.cache[name]??=decode(im[name]);
 const [left,right]=await Promise.all([load(rt?"before":stock?"stock":"target"),load(rt?(pre?"before":"after"):"target")]);
 if(version!==revision)return;
 const on=light&&!!f.rgb, local=painted(im.layers.bytes,region);
 render("a",left);render("b",right,on?im.layers.canvas:null);
 txt("labelA",rt?"До отрисовки ряби · RT0 · кадр "+f.frame:
  stock?"Все эффекты выключены · кадр "+pair.frames[0]:"Кадр игры без подсветки · "+f.frame);
 txt("labelB",(rt?(pre?"До":"После")+" отрисовки ряби · RT0":stock?"Снимок игры":"Тот же кадр игры")+(on?" + маска":"")+" · кадр "+f.frame);
 txt("verdict",!f.rgb?"Цвет RT0 не изменился ни в одном пикселе":
  !local?"В выбранном фрагменте цвет RT0 не изменился":
  "В этом фрагменте изменено "+fmt(local)+" из "+fmt(region[2]*region[3])+" пикселей RT0");
 txt("guide",!f.rgb?(f.alpha?"Изменился только альфа-канал. В этой отрисовке нет изменений RGB.":"Вызов отрисовки состоялся, но цвет и альфа остались прежними. Подсвечивать нечего."):
  !local?"Выберите «Весь кадр», чтобы найти изменения за пределами фрагмента.":
  blink?"Справа чередуются две копии одного кадра до и после команды ряби. Слева остаётся исходная копия.":
  on?"Жёлтым отмечены точки, где рябь изменила цвет RT0. "+(f.strongest&&f.rgb8?"Выберите «Пик изменения», затем «Чередовать», чтобы сравнить исходные цвета.":"Отключите подсветку, чтобы увидеть исходные цвета."):
  rt&&foot?"Слева и справа один кадр до и после отрисовки ряби. «Подсветка RT0» покажет все изменённые точки.":
  rt?"Слева и справа один игровой кадр с разницей в один вызов отрисовки. Нажмите «Подсветка RT0», чтобы найти все изменения.":
  "Подсветка отключена. Нажмите «Подсветка RT0», чтобы увидеть расположение изменений.");
 txt("drift",stock?"Два отдельных проезда. Разница по записи "+pair.play_delta_ms+" мс, по положению машины "+fmt(pair.car_delta_m*100)+" см. "+
  (pair.p90_px==null?"Недостаточно ориентиров для оценки сдвига.":"Сдвиг 90% ориентиров верхней половины до "+fmt(pair.p90_px)+" пкс при допуске "+stats.control.p90_limit_px+" пкс.")+
  " Различия между снимками нельзя целиком приписать ряби.":"");
 txt("coords",region[2]+" × "+region[3]+" пкс · x "+region[0]+" · y "+region[1]);
 txt("total",fmt(f.rgb));txt("local",fmt(local));txt("peak",fmt(f.max_rgb));txt("alpha",fmt(f.alpha));
 txt("sources",foot?"Захват запущен шагом № "+foot.step+" (материал "+foot.material+"). "+
  (f.step_age_ms==null?"Привязать рябь к одному шагу нельзя.":"До этой пробы прошло "+f.step_age_ms+" мс.")+
  " В отрисовке только волны от ног игрока, всего "+f.total+".":
  "В заранее выбранной области под машиной изменилось "+fmt(f.road_rgb)+" пикселей RT0. "+
  (f.wheels===f.total?"Все волны в этой отрисовке принадлежат красной машине.":
   "На колёса красной машины приходится "+f.wheels+" из "+f.total+" волн. Маска включает все волны в вызове. По ней нельзя разделить источники."));
 const mapping=f.curve==="hdr1"?"Для обеих копий RT0 применена одна кривая яркости x / (1 + x) для положительных значений.":"В обеих копиях RT0 значения ограничены диапазоном от 0 до 1.";
 txt("conversion",!paired?"":mapping+" После перевода в 8 бит различаются "+fmt(f.rgb8)+" из "+fmt(f.rgb)+" пикселей. "+
  (f.rgb&&!f.rgb8?"Копии выглядят одинаково. Маска получена до преобразования.":"Максимальная разница канала в копиях составляет "+f.max_rgb8+" из 255."));
 const p=f.strongest;
 const direction=f.brighter===f.rgb?"Все изменённые пиксели RT0 стали светлее.":
  "В RT0 посветлело "+fmt(f.brighter)+" пикселей, потемнело "+fmt(f.darker)+", ещё у "+fmt(f.mixed)+" каналы изменились разнонаправленно.";
 txt("sample",p?direction+" Пик в точке ("+p.x+", "+p.y+"). RGB до отрисовки — "+p.before.map(fmt).join(" / ")+", после — "+p.after.map(fmt).join(" / ")+".":"");
 txt("audit","Кадр "+f.frame+" · игровой таймер "+f.game_ms+" мс · вызов "+f.draw+" · "+f.vertices+" вершин · максимальное изменение альфы "+fmt(f.max_alpha)+". Число отмеченных пикселей и границы маски сверены с журналом устройства.");
}
function zoom(x,y){
 hot=false;
 region=[fit(x-160,1720),fit(y-80,1380),320,160];
 show();
}
for(const id of ["a","b"])el(id).onclick=e=>{
 const rect=e.currentTarget.getBoundingClientRect();
 zoom(region[0]+region[2]*(e.clientX-rect.left)/rect.width,region[1]+region[3]*(e.clientY-rect.top)/rect.height);
};
buttons.forEach((b,j)=>b.onclick=()=>{i=j;show()});
function stop(){clearInterval(blink);blink=0;pre=false}
el("blink").onclick=()=>{
 if(blink)stop();
 else {rt=true;light=stock=false;blink=setInterval(()=>{pre=!pre;show()},650)}
 show();
};
el("mask").onclick=()=>{stop();light=!light;show()};
el("control").onclick=()=>{stop();stock=!stock;rt=false;show()};
el("rt").onclick=()=>{stop();rt=true;stock=light=false;show()};
el("final").onclick=()=>{stop();rt=stock=false;light=true;show()};
el("hot").onclick=()=>{hot=true;show()};
el("trail").onclick=()=>{hot=false;region=trail;show()};
el("road").onclick=()=>{hot=false;region=stats.road_xywh;show()};
el("full").onclick=()=>{hot=false;region=full;show()};
el("zoom").onclick=()=>{
 const f=stats.frames[i];
 if(foot&&f.rgb){
  hot=false;
  region=detail(f);
  show();
 }else zoom(region[0]+region[2]/2,region[1]+region[3]/2);
};
document.addEventListener("keydown",e=>{
 if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
  i=(i+(e.key==="ArrowRight"?1:2))%3;show();e.preventDefault();
 }
});
show();
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--take", required=True, type=Path, help="ripples enabled, including .mask files")
    parser.add_argument("--foot", action="store_true", help="inspect the second block, triggered by a player step")
    parser.add_argument("--gate-only", action="store_true",
                        help="inspect only the completed drive after a dock survey failure")
    parser.add_argument("--stock", type=Path, help="optional independent control with all effects off")
    parser.add_argument("--html", type=Path, help="new offline viewer outside the repository")
    args = parser.parse_args()
    try:
        result = audit(args.take, args.stock, foot=args.foot, gate_only=args.gate_only)
        if args.html:
            gallery(args.take, args.stock, result, args.html)
        print(json.dumps(result, separators=(",", ":"), allow_nan=False))
    except (OSError, ValueError, KeyError, csv.Error, IndexError, ImportError) as error:
        parser.error(str(error))
