"""Audit Mac CE takes and cut paired or stock-only videos on the game clock."""
import argparse
import bisect
from collections import defaultdict
import csv
from dataclasses import dataclass
import hashlib
import html
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import scenes
from bench_run import checksum
from pass953_inspect import regular, require

FPS = 30
PANEL = 800
PICTURE = 600
TOP = 114
FOOT = 62
WIDTH = 2*PANEL+4
HEIGHT = TOP+PICTURE+FOOT
# Tick ranges in game ms relative to an independently observed cue. Normalized
# crop centre and size derived from the corresponding fixed cameras in 953.
SPECS = {
    "step": ("Шаг по луже", "Рябь у стопы после контакта с водой", (-1200, 1300), (-240, 760), .2, (.50, .51, .27, .27)),
    # Curve 953. The front tyre crosses the bottom half of the frame. The
    # rings trail it below the stock sparks, long before the second marker.
    "wheel": ("След колеса", "Кольца на воде за передним колесом, ниже искр", (-1050, 900),
              (-240, 260), .125, (536/960, 462/720, 400/960, 300/720)),
    "gusts": ("Порыв дождя", "Наклон капель на фоне тёмной витрины", (0, 6500), (600, 4900), .6, (.14, .28, .25, .22)),
    "drying": ("Высыхание дороги", "Красное отражение внизу справа после дождя", (0, 13800), (0, 4300), .65, (.81, .85, .32, .28)),
    "transition": ("От дождя к ясной погоде", "Смена погоды в GTA IV", (0, 42000), None, 5, (.72, .735, .37, .31)),
    "getup": ("Подъём у стены", "Движение плеча при подъёме после падения", (-1000, 2800), (-180, 1550), .45, (.50, .48, .64, .75)),
}


def probe(movie):
    info = subprocess.check_output(["ffprobe", "-v", "error", "-count_packets", "-show_streams",
                                    "-show_chapters", "-of", "json", movie])
    meta = json.loads(info)
    streams = meta["streams"]
    require(not any(s["codec_type"] == "audio" for s in streams), "unexpected audio")
    video, = [s for s in streams if s["codec_type"] == "video"]
    require(video["codec_name"] == "h264", "expected H.264")
    return video, meta.get("chapters", [])


def closest(times, t):
    j = bisect.bisect_left(times, t)
    if not j or j < len(times) and times[j]-t < t-times[j-1]:
        return j
    return j-1


def timeline(rows, events):
    require(rows and len(rows[0]) in (4, 5) and all(len(r) == len(rows[0]) for r in rows),
            "invalid frame index")
    host = [r[0] for r in rows]
    require(all(a[0] < b[0] and a[1] <= b[1] and a[2:4] == b[2:4] for a, b in zip(rows, rows[1:])),
            "nonmonotonic frame index or resized capture")
    if len(rows[0]) == 5:
        return [r[4] for r in rows], "game_ms"
    # Fallback for four-column captures. Interpolate time only, never pixels.
    anchors = {int(r["host_frame"]): r["ms"] for r in events["trajectory"]}
    frames = sorted(anchors)
    require(len(frames) >= 3, "missing game clock")
    require(all(anchors[i] <= anchors[j] for i, j in zip(frames, frames[1:])), "clock reset")
    out = []
    for frame in host:
        i = bisect.bisect_right(frames, frame)
        if i and frame == frames[i-1]:
            out.append(anchors[frame])
        elif not i or i == len(frames) or anchors[frames[i]]-anchors[frames[i-1]] > 320:
            out.append(-1)
        else:
            a, b = frames[i-1], frames[i]
            out.append(round(anchors[a]+(anchors[b]-anchors[a])*(frame-a)/(b-a)))
    return out, "trajectory"


class Take:
    def __init__(self, path):
        self.path = path
        manifest = json.loads(regular(path/"take.json", 1048576).read_text())
        self.fingerprint = manifest["fingerprint"]
        require(manifest["scope"] == "mac_visual" and not manifest.get("interactive") and
                manifest["status"] == "ok" and
                re.fullmatch("[a-f0-9]{64}", self.fingerprint), "unverified Mac take")
        inputs = manifest["inputs"]
        settings = json.dumps(inputs, sort_keys=True, allow_nan=False).encode()
        require(hashlib.sha256(settings).hexdigest() == self.fingerprint, "changed build or scenario")
        self.audit = scenes.audit(path, path/"main.log")
        self.case = self.audit["case"]
        recipe = json.loads(regular(path/"scene.json", 16384).read_text())
        require(inputs["recipe"] == recipe["recipe"] and inputs["wall"] == recipe["wall"] and
                self.audit["triggered"] == manifest["trigger"], "take and scenario disagree")
        self.events = scenes.iv_trial.parse(regular(path/"main.log").read_text(errors="replace").splitlines())
        self.source = regular(path/"source.mkv", 16*1024**3)
        movie, _ = probe(self.source)
        with regular(path/"frames.csv").open(newline="") as src:
            self.rows = [tuple(map(int, row)) for row in csv.reader(src)]
        require(len(self.rows) == manifest["frames"] == int(movie["nb_read_packets"]), "video/index count mismatch")
        self.ticks, self.clock = timeline(self.rows, self.events)
        self.shape = self.rows[0][2:4]
        require(self.shape == (movie["width"], movie["height"]) == tuple(inputs["size"]), "wrong image size")
        self.files = {name: checksum(path/name) for name in
                      ("source.mkv", "main.log", "frames.csv", "scene.json", "take.json",
                       "fold-pass953.csv", "fold-pass953.result")}
        require(manifest["hashes"] == {k:v for k,v in self.files.items() if k != "take.json"},
                "recording or diagnostics changed after the run")
        self.id = scenes.bench_review.digest(manifest["hashes"])
        self.host = [r[0] for r in self.rows]
        self.path_rows = sorted(self.events["trajectory"], key=lambda r: r["ms"])
        self.path_ms = [r["ms"] for r in self.path_rows]
        require(bool(self.path_rows), "no recorded camera path")

    def index(self, anchor, t0, times):
        # Restrict the search to this event. CE time may jump at the save load.
        i = closest(self.host, anchor)
        require(abs(self.host[i]-anchor) <= 1 and abs(self.ticks[i]-t0) <= 180, "anchor clock mismatch")
        a, b = i, i
        while a > 0 and self.ticks[a] > times[0]:
            a -= 1
        while b+1 < len(self.ticks) and self.ticks[b] < times[-1]:
            b += 1
        span = self.ticks[a:b+1]
        require(span[0] <= times[0]+45 and span[-1] >= times[-1]-45 and
                all(0 <= y-x <= 200 for x, y in zip(span, span[1:])) and
                self.host[b]-self.host[a] == b-a, "missing frames inside clip")
        return [a+closest(span, t) for t in times]

    def trajectory(self, t):
        ix = closest(self.path_ms, t)
        require(abs(self.path_ms[ix]-t) <= 180, "trajectory gap")
        r = self.path_rows[ix]
        columns = ("x", "y", "z", "eye_x", "eye_y", "eye_z", "target_x", "target_y", "target_z", "fov")
        xyz = lambda row: np.array([scenes.iv_trial.number(row[k]) for k in columns])
        # Interpolate the measured trajectory for comparison only.
        j = bisect.bisect_right(self.path_ms, t)
        if 0 < j < len(self.path_ms):
            left, right = self.path_rows[j-1:j+1]
            dt = right["ms"]-left["ms"]
            if 0 < dt <= 240 and left["role"] == right["role"]:
                return r["role"], xyz(left)+(xyz(right)-xyz(left))*(t-left["ms"])/dt
        return r["role"], xyz(r)


@dataclass
class Cue:
    take: Take
    tag: str
    variant: str
    t: int
    frame: int
    detail: tuple = ()
    point: tuple = ()
    diagnostic: bool = False

    @property
    def id(self):
        return scenes.bench_review.digest([self.take.id, self.variant, self.tag, self.t])


def cues(take, *, include_diagnostic=False):
    case, events = take.case, take.events
    for cut in take.audit["cuts"]:
        if not cut["observed"]:
            continue
        a, b = cut["start_ms"], cut["end_ms"]
        variant = cut.get("variant", take.audit["order"])
        if case == "transition":
            seconds = (b-a)//1000
            require(variant == "A" and seconds in (42, 118), "incomplete stock transition")
            yield Cue(take, case, variant, a, cut["first"], (seconds,))
        elif case in scenes.WEATHER:
            yield Cue(take, case, variant, a, cut["first"])
        elif case == "step":
            legs = [a]+[r["ms"] for r in events["docks_leg"] if a < r["ms"] < b]+[b]
            require(len(legs) == 4, "incomplete walk")
            raw = {(r["ms"], r["step"]): r for r in events["step_raw"] if r["player"] == "1"}
            for c in events["ripple_contact"]:
                t = c["ms"]
                if not (a <= t < b and c.get("player") == "1" and c.get("eligible") == "1"):
                    continue
                leg = bisect.bisect_right(legs, t)-1
                if t-legs[leg] < 1200 or legs[leg+1]-t < 1300:
                    continue
                original = raw.get((t, c["step"]))
                if not original or original["mode"] not in ("2", "3", "4") or original["material"] != c["material"]:
                    continue
                if c["material"] not in ("96", "97") or c["result"] != ("created" if variant == "B" else "off"):
                    continue
                if variant == "B" and not any(t <= r["ms"] <= t+160 and int(r["player"]) > 0
                                              for r in events["ripple_submit"]):
                    continue
                tag = case+cut["site"]
                if "running_contact" in cut and leg == 1 and cut["site"] == "21":
                    if original["mode"] not in ("3", "4"):
                        continue
                    tag = "stepRun"
                yield Cue(take, tag, variant, t, int(c["host_frame"]),
                          (leg, original["mode"], original["foot"], c["material"]), tuple(float(c[k]) for k in "xyz"))
        elif case == "wheel":
            shots = events["track_frame"]
            require(len(shots) == 2, "missing tracking shots")
            origin = [r["ms"]-int(r["play"]) for r in shots]
            require(abs(origin[1]-origin[0]) <= 120, "tracking clock drift")
            t = round(sum(origin)/2)+4090
            wide, detail = SPECS[case][2:4]
            lo, hi = t+detail[0], t+detail[1]
            require(a <= t+wide[0] and t+wide[1] <= b and any(lo <= r["ms"] < hi and r["wheel"] == "1"
                    and r["result"] == ("created" if variant == "B" else "off")
                    for r in events["ripple_contact"]), "no wet tyre in close-up")
            if variant == "B":
                require(any(lo <= r["ms"] < hi and int(r["wheels"]) > 0 for r in events["ripple_submit"]),
                        "no tyre draw in close-up")
            shot = shots[1]
            yield Cue(take, case, variant, t, int(shot["host_frame"]), (shot["ms"],))
        elif case == "getup":
            if len(cut["stock"]) != 1:
                continue
            diagnostic = variant == "B" and cut["blocked"] and cut["stock"] == cut["final"]
            if variant == "B" and not (cut["changed"] and cut["blocked"]):
                if not (include_diagnostic and diagnostic):
                    continue
            r, = [r for r in events["getup"] if a <= r["ms"] < b and "stock" in r]
            yield Cue(take, case, variant, r["ms"], int(r["host_frame"]),
                      (cut["take"], cut["stock"][0]), diagnostic=diagnostic)


def indices(cue, times):
    anchor_ms = cue.detail[0] if cue.tag == "wheel" else cue.t
    return cue.take.index(cue.frame, anchor_ms, [cue.t+t for t in times])


def contact_center(cue):
    # Project the *measured* world-space contact into this camera. The two
    # clips receive the same crop, fixed for the duration of the entire replay.
    _, pose = cue.take.trajectory(cue.t)
    eye, target, fov = pose[3:6], pose[6:9], pose[9]
    forward = target-eye
    require(np.linalg.norm(forward) >= .5 and 20 <= fov <= 75, "invalid scene camera")
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0., 0., 1.])
    require(np.linalg.norm(right) > .05, "vertical view")
    right /= np.linalg.norm(right)
    delta = np.array(cue.point)-eye
    depth = np.dot(delta,forward)
    require(depth > .3, "contact behind camera")
    w, h = cue.take.shape
    scale = .5/math.tan(math.radians(fov/2))/depth
    x = float(.5+scale*np.dot(delta,right)*h/w)
    y = float(.5-scale*np.dot(delta,np.cross(right,forward)))
    require(.18 < x < .82 and .18 < y < .82, "contact outside safe crop area")
    return x, y


def compare(a, b):
    require(a.tag == b.tag and a.take.fingerprint == b.take.fingerprint and a.take.shape == b.take.shape,
            "different scene, build or viewport")
    require(a.take.case == "wheel" or a.detail == b.detail, "different gesture")
    distance = math.dist(a.point, b.point)
    require(distance <= .16, "contact drift")
    case = a.take.case
    _, _, (lo, hi), *_ = SPECS[case]
    # Position changes after selection are precisely what the wall test measures.
    camera, subject = [], []
    for t in range(lo, hi, 120):
        left, x = a.take.trajectory(a.t+t)
        right, y = b.take.trajectory(b.t+t)
        require(left == right, "different subjects")
        camera.append(max(math.dist(x[3:6], y[3:6]), math.dist(x[6:9], y[6:9]), abs(x[9]-y[9])))
        if case not in scenes.WEATHER and (case != "getup" or t <= 0):
            subject.append(math.dist(x[:3], y[:3]))
    max_cam = max(camera)
    rms = math.sqrt(sum(d*d for d in subject)/max(1, len(subject)))
    require(max_cam <= .05 and rms <= (.48 if case == "wheel" else .19), "camera or subject drift")
    for cue in (a, b):
        indices(cue, [lo, hi])
    return dict(camera_peak=round(max_cam, 4), subject_rms_m=round(rms, 4), contact_m=round(distance, 4))


def select(items):
    pairs, errors = [], defaultdict(int)
    for a in items:
        if a.variant != "A":
            continue
        for b in items:
            if b.variant != "B" or (a.take.case in scenes.WEATHER and a.take is not b.take):
                continue
            try:
                match = compare(a, b)
                controls = [c for c in items if c.variant == "A" and c.take is not a.take
                            and c.take.fingerprint == a.take.fingerprint]
                valid = []
                for c in controls:
                    try:
                        test = compare(a, c)
                        valid.append((sum(test.values()), test, c))
                    except ValueError:
                        pass
                require(not controls or valid, "stock repeats diverged")
                _, aa, control = min(valid, key=lambda x:x[0]) if valid else (None, None, None)
                center = max(math.dist(contact_center(c), (.5, .5)) for c in (a, b)) if a.point else 0
                score = (b.diagnostic, control is None, sum(match.values())+center*.5, a.take.id, b.take.id, a.t, b.t)
                pairs.append((score, a, b, control, match, aa))
            except ValueError as exc:
                errors[str(exc)] += 1
    require(pairs, "; ".join(sorted(errors)) or "no confirmed A/B events")
    return min(pairs, key=lambda x:x[0])[1:]


def select_stock(items):
    """Prefer a complete long transition to its short preview."""
    def priority(cue):
        length = cue.detail[0] if cue.tag == "transition" else 0
        return -length, cue.take.id, cue.t

    for cue in sorted(items, key=priority):
        if cue.variant == "A":
            try:
                indices(cue, (0, cue.detail[0]*1000) if cue.tag == "transition" else SPECS[cue.tag][2])
            except ValueError:
                continue
            return cue
    raise ValueError("no complete stock event")


def decode(take, rows):
    """Read requested source frames in order, repeating frames for slow motion."""
    options = [cv2.CAP_PROP_N_THREADS, 2] if hasattr(cv2, "CAP_PROP_N_THREADS") else []
    cap = cv2.VideoCapture(str(take.source), cv2.CAP_FFMPEG, options)
    try:
        require(cap.isOpened(), "decoder cannot open source")
        # No keyframe/PTS seeking. The first row always refers to decoded frame 0.
        index, image = -1, None
        for row in rows:
            require(row >= index, "reversed decode request")
            if row > index:
                while index < row:
                    require(cap.grab(), "capture ended before indexed frame")
                    index += 1
                ok, image = cap.retrieve()
                require(ok and image.shape[1::-1] == take.shape, "bad source frame")
            yield image
    finally:
        cap.release()


def crop_overrides(items):
    output = {}
    for case, *coords in items:
        require(case in SPECS and case != "step" and case not in output,
                "use --crop once per weather, wheel or getup scene")
        x, y, w, h = map(float, coords)
        require(0 <= x < 1 and 0 <= y < 1 and .1 <= w <= 1-x+1e-8 and .1 <= h <= 1-y+1e-8,
                "crop outside frame or less than 10 percent of frame")
        output[case] = (x+w/2, y+h/2, w, h)
    return output


def crop_rect(shape, crop):
    w, h = shape
    if not crop:
        return (0, 0, w, h)
    x, y, sw, sh = crop
    # Cover the complete area, keeping the same pixel aspect on both sides.
    cw = min(w, round(max(w*sw, h*sh*PANEL/PICTURE)))
    ch = min(h, round(max(h*sh, w*sw*PICTURE/PANEL)))
    left = min(w-cw, max(0, round(x*w-cw/2)))
    top = min(h-ch, max(0, round(y*h-ch/2)))
    return (left, top, cw, ch)


def letterbox(image, box):
    x, y, w, h = box
    target = np.zeros((PICTURE, PANEL, 3), dtype=np.uint8)
    ratio = min(PICTURE/h, PANEL/w)
    rw, rh = round(w*ratio), round(h*ratio)
    l, t = (PANEL-rw)//2, (PICTURE-rh)//2
    mode = cv2.INTER_AREA if ratio < 1 else cv2.INTER_LINEAR
    target[t:t+rh, l:l+rw] = cv2.resize(image[y:y+h, x:x+w], (rw, rh), interpolation=mode)
    return target


def font(size, bold=False):
    for base, regular_name, heavy_name in [
        ("/System/Library/Fonts/Supplemental", "Arial.ttf", "Arial Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ]:
        path = Path(base)/(heavy_name if bold else regular_name)
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    raise ValueError("need a Cyrillic font (Arial or DejaVu Sans)")


def title(tag):
    if tag == "stepRun":
        return "Бег по луже"
    name = SPECS["step" if tag.startswith("step") else tag][0]
    return name+{"step21": " · первая лужа", "step22": " · вторая лужа"}.get(tag, "")


def label(cue, *, stock=False):
    if stock and cue.tag == "wheel":
        return "Поворот на мокрой дороге", "Контакт переднего колеса с мокрой дорогой"
    if cue.tag == "stepRun":
        return title(cue.tag), "Волна от бегового шага у края лужи"
    if cue.tag == "transition":
        return title(cue.tag), f"Отражения на асфальте за {cue.detail[0]} с игрового времени"
    if cue.tag == "gusts" and any("tech" in r for r in cue.take.events["fixed_rain"]):
        return title(cue.tag), "Капли отклоняются по-разному в разных частях кадра"
    if cue.diagnostic:
        return "У стены · Анимация не изменилась", "Препятствие обнаружено. В обоих дублях выбран один и тот же подъём."
    return title(cue.tag), SPECS[cue.take.case][1]


def layout(a, b, speed):
    image = Image.new("RGB", (WIDTH, HEIGHT), "#10161D")
    draw = ImageDraw.Draw(image)
    ink, faint, accent = "#F2F5FB", "#BAC4D1", "#83E4D2"
    heading, caption = label(b or a, stock=b is None)
    draw.text((24, 14), heading, font=font(32, True), fill=ink)
    mode = "Общий план   1×" if speed == 1 else f"Крупный план   {speed:g}×".replace(".", ",")
    if not b:
        variant = "Только B · рябь включена" if a.variant == "B" else "Штатная игра"
        mode = f"{variant}   {speed:g}×".replace(".", ",")
    draw.text((WIDTH-24, 20), mode, anchor="ra", font=font(24, True), fill=accent)
    draw.line((24, 65, WIDTH-24, 65), fill="#38434D", width=1)
    if b:
        right = "B    Проверка у стены" if b.diagnostic else "B    Эффект включён"
        panels = ((a, "A    Исходный вариант"), (b, right))
    else:
        panels = ((a, "Общий план"), (a, "Тот же кадр крупно"))
    for i, (cue, panel) in enumerate(panels):
        x = i*(PANEL+4)
        draw.text((x+24, 76), panel, font=font(24, True), fill=ink)
        draw.text((x+PANEL-24, 80), cue.id[:10], anchor="ra", font=font(19), fill=faint)
    draw.text((24, HEIGHT-42), caption, font=font(23), fill=ink)
    draw.text((WIDTH-24, HEIGHT-39), "Mac  /  CE  1.2.0.59", anchor="ra", font=font(19, True), fill=faint)
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def pair_indices(cues, times):
    # A fixes the reference ticks independently of the effect. Match B and
    # any A repeat to those *same* ticks using the same acceptance window.
    # No interpolation of images or selection based on pixel differences.
    streams = [indices(cue, times) for cue in cues]
    base = cues[0]
    for j, t in enumerate(times):
        reference = base.take.ticks[streams[0][j]]-base.t
        for cue, mapping in zip(cues[1:], streams[1:]):
            ticks = cue.take.ticks
            i = mapping[j]
            prev = mapping[j-1] if j else 0
            choices = [k for k in range(max(prev, i-2), min(len(ticks), i+3))
                       if abs(ticks[k]-cue.t-t) <= 23]
            def score(k):
                dt = ticks[k]-cue.t
                return abs(dt-reference)+.45*abs(dt-t)
            mapping[j] = min(choices, key=score) if choices else max(prev, i)
    return streams


def weather_caption(a, b, ms_a, ms_b):
    """Use the nearest audited CE samples, never extrapolate from screen brightness."""
    rain = b.tag == "gusts"
    key = "fixed_rain" if rain else "reflection"

    def nearest(cue, ms):
        samples = [r for r in cue.take.events.get(key, [])
                   if r["ms"] > cue.t and abs(r["ms"]-ms) <= 165]
        return min(samples, key=lambda r: abs(r["ms"]-ms)) if samples else None

    x, y = nearest(a, ms_a), nearest(b, ms_b)
    if not x or not y:
        return ""
    elapsed = f"{max(0,ms_b-b.t)/1000:.1f} с"
    if rain and "tech" in y:
        ax, bx = (scenes.iv_trial.number(r["power"]) for r in (x, y))
        detail = f"Амплитуда порыва    A  {ax:.2f}     B  {bx:.2f}"
    elif rain:
        delta = math.hypot(*(float(y["out_"+k])-float(x["out_"+k]) for k in "xy"))
        detail = f"Изменение скорости по горизонтали   {delta:.2f}"
    else:
        detail = f"Сила отражения    A  {float(x['result']):.2f}     B  {float(y['result']):.2f}"
    return (elapsed+"    ·    "+detail).replace(".", ",")


def transition_reading(cue, ms):
    events = cue.take.events
    samples = events["transition_start"] + events["transition_sample"]
    row = min(samples, key=lambda r: abs(r["ms"]-ms))
    wet = scenes.iv_trial.number(row["wet"])
    require(0 <= wet <= 1 and abs(row["ms"]-ms) <= 700, "missing transition reading")
    caption = f"{max(0,ms-cue.t)/1000:.1f} с    ·    Влажность в игре   {wet:.1%}"
    return caption.replace(".", ","), row["ms"], wet


def caption_strip(text):
    image = Image.new("RGB", (630, FOOT), "#10161D")
    ImageDraw.Draw(image).text((610, FOOT-42), text, anchor="ra", font=font(22, True), fill="#83E4D2")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def encode(out, a, b=None, control=None, match=None, aa_match=None, *, override=None):
    _, _, full, detail, speed, crop = SPECS[a.take.case]
    crop = override or crop
    single, transition = b is None, a.tag == "transition"
    preview = single and a.tag == "stepRun" and a.variant == "B"
    require(not single or (not control and (preview or (a.tag in scenes.STOCK and a.variant == "A"))),
            "unsupported single event")
    if transition:
        full = (0, a.detail[0]*1000)
        speed = 10 if a.detail[0] == 118 else 5
    if a.point:
        x, y = np.mean([contact_center(a), contact_center(b or a)], axis=0)
        crop = (float(x), float(y), *crop[2:])
    target = out/(a.tag+".mp4")
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "pipe:0", "-an", "-map_metadata", "-1",
           "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)]
    frames, ranges, diffs, repeated = 0, [], [], []
    with (out/(a.tag+".csv")).open("x", newline="") as sink, subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        writer = csv.writer(sink)
        columns = ["index", "view", "offset_ms", "a_frame", "a_ms"]
        if preview:
            columns[-2:] = ["b_frame", "b_ms"]
        if not single:
            columns += ["b_frame", "b_ms", "a2_frame", "a2_ms"]
        if transition:
            columns += ["sample_ms", "wet"]
        writer.writerow(columns)
        views = [(full, speed, crop)] if transition else [(full, 1, None), (detail, speed, crop)]
        for bounds, rate, rect in views:
            name = "wide" if not rect else "detail"
            if single:
                name = "accelerated" if transition else ("slow" if rect else "normal")
            count = round((bounds[1]-bounds[0])*FPS/1000/rate)
            times = [round(bounds[0]+i*rate*1000/FPS) for i in range(count)]
            box = crop_rect(a.take.shape, crop if single else rect)
            ranges.append(dict(view=name, start=frames/FPS, frames=count, rate=rate, rect=box))
            canvas = layout(a, b, rate)
            last_caption = None
            participants = [a] if single else [a, b]+([control] if control and rect else [])
            mappings = pair_indices(participants, times)
            feeds = [decode(cue.take, ids) for cue, ids in zip(participants, mappings)]
            for index, batch in enumerate(zip(*feeds)):
                info = []
                for cue, ids in zip(participants, mappings):
                    row = ids[index]
                    info.extend([cue.take.host[row], cue.take.ticks[row]])
                subtitle = None
                if transition:
                    subtitle, sample_ms, wet = transition_reading(a, info[1])
                    info.extend([sample_ms, wet])
                elif not single and len(info) == 4:
                    info.extend(["", ""])
                writer.writerow([frames, name, times[index], *info])
                if b and b.tag in scenes.WEATHER:
                    subtitle = weather_caption(a,b,info[1],info[3])
                if subtitle != last_caption:
                    canvas[-FOOT:, WIDTH-865:WIDTH-235] = caption_strip(subtitle)
                    last_caption = subtitle
                left = crop_rect(a.take.shape, None) if single else box
                canvas[TOP:TOP+PICTURE, :PANEL] = letterbox(batch[0], left)
                canvas[TOP:TOP+PICTURE, PANEL+4:] = letterbox(batch[0 if single else 1], box)
                if rect and not single:
                    x, y, w, h = box
                    sample = [image[y:y+h, x:x+w] for image in batch]
                    diffs.append(float(cv2.norm(sample[0], sample[1], cv2.NORM_L1)/sample[0].size))
                    if control:
                        repeated.append(float(cv2.norm(sample[0], sample[2], cv2.NORM_L1)/sample[0].size))
                encoder.stdin.write(canvas.data)
                frames += 1
        encoder.stdin.close()
        require(encoder.wait() == 0, "cannot encode video")
    meta, _ = probe(target)
    require(int(meta["nb_read_packets"]) == frames, "incomplete output")
    heading, caption = label(b or a, stock=single and not preview)
    diagnostic = preview or bool(b and b.diagnostic)
    return dict(name=a.tag, title=heading, caption=caption, frames=frames,
                cues=[dict(id=cue.id, time_ms=cue.t, marker_frame=cue.frame, detail=cue.detail, contact=cue.point)
                      for cue in (a, b, control) if cue],
                diagnostic=diagnostic, stock_only=single and not preview, preview_only=preview, event_confirmed=not diagnostic,
                sources=[cue.take.id for cue in [a, b, control] if cue], fingerprint=a.take.fingerprint,
                anchors=[cue.t for cue in [a, b, control] if cue],
                cue_ids=[cue.id for cue in [a, b, control] if cue],
                speed=rate, ranges=ranges, crop_override=override, match=match, repeat=aa_match,
                crop_above_aa=bool(np.median(diffs)>np.median(repeated)) if repeated else None,
                crop_mae_ab=round(float(np.median(diffs)), 3) if diffs else None,
                crop_mae_aa=round(float(np.median(repeated)), 3) if repeated else None,
                sha256=checksum(target), timeline_sha256=checksum(out/(a.tag+".csv")))


def overview(out, clips):
    stream = out/"overview.mp4"
    total, names, meta = 0, [], [";FFMETADATA1"]
    for clip in clips:
        names.append(f"file 'file:{clip['name']}.mp4'")
        meta.extend(["[CHAPTER]", f"TIMEBASE=1/{FPS}", f"START={total}",
                     f"END={total+clip['frames']}", "title="+clip["title"]])
        total += clip["frames"]
    with tempfile.TemporaryDirectory() as work:
        chapters = Path(work)/"titles.ffmeta"
        chapters.write_text("\n".join(meta)+"\n")
        # Pass the concat list over stdin to resolve trusted clip names in out.
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
                        "-f", "concat", "-safe", "0", "-i", "pipe:0", "-i", chapters, "-map", "0:v",
                        "-map_metadata", "1", "-map_chapters", "1", "-an", "-c:v", "copy", "-movflags",
                        "+faststart", stream.name], cwd=out, check=True,
                       input=("\n".join(names)+"\n").encode())
    video, chapters = probe(stream)
    require(int(video["nb_read_packets"]) == total and [ch["tags"]["title"] for ch in chapters] ==
            [c["title"] for c in clips], "overview chapters do not cover the clips")
    return dict(frames=total, sha256=checksum(stream))


def gallery(report):
    sections = []
    toc = []
    if report["clips"]:
        sections.append('<section><h2>Все сцены</h2><video controls playsinline preload="metadata" src="overview.mp4"></video></section>')
    for clip in report["clips"]:
        name = clip["name"]
        if clip.get("preview_only"):
            ids = "B "+clip["cue_ids"][0][:10]
            check = "Только запись с эффектом. Сопоставимой пары нет. Справа увеличена часть кадра слева."
            names = ["Обычная скорость", "Повтор замедленно"]
        elif clip["stock_only"]:
            ids = "A "+clip["cue_ids"][0][:10]
            check = "Штатная игра. Справа увеличена часть кадра слева."
            if name == "transition":
                check += " Влажность берётся из игры раз в секунду."
            names = [f"Переход {clip['speed']}×"] if name == "transition" else ["Обычная скорость", "Повтор замедленно"]
        else:
            ids = " · ".join(f"{letter} {uid[:10]}" for letter, uid in zip("AB", clip["cue_ids"]))
            check = "Сопоставимого контрольного повтора A нет" if not clip["repeat"] else (
                f"Медиана разницы в крупном плане из 255 уровней · A/A {clip['crop_mae_aa']:.2f} · A/B {clip['crop_mae_ab']:.2f}")
            names = ["Общий план", "Крупный план"]
        buttons = "".join(f'<button data-jump="{view["start"]:.6f}">{label}</button>'
                          for view, label in zip(clip["ranges"], names))
        if clip["crop_above_aa"] is False:
            check += " · Разброс между контрольными дублями не меньше изменения между A и B."
        toc.append(f'<a href="#{name}">{clip["title"]}</a>')
        sections.append(f'''<section id="{name}"><h2>{clip["title"]}</h2><p>{clip["caption"]}</p>
          <video controls playsinline loop preload="metadata" src="{name}.mp4"></video>
          <div class="tools" hidden>
            {buttons}
            <button data-step="-1" aria-label="На один кадр назад">−1 кадр</button>
            <button data-step="1" aria-label="На один кадр вперёд">+1 кадр</button>
            <output></output>
          </div>
          <p>{check}</p><small>{ids} · <a href="{name}.csv">Кадры и время</a></small></section>''')
    if report["rejected"]:
        lines = "".join(f"<li>{html.escape(r['item'])} — {html.escape(r['reason'])}</li>" for r in report["rejected"])
        sections.append(f"<section><h2>Исключённые прогоны и сцены</h2><ul>{lines}</ul></section>")
    intro = []
    if any(not c["stock_only"] for c in report["clips"]):
        intro.append("В сравнении A/B слева показана исходная игра, справа включён один эффект.")
    if any(c["stock_only"] for c in report["clips"]):
        intro.append("В сценах с пометкой «Штатная игра» справа увеличена часть исходного кадра.")
    if intro:
        intro.append("Скорость воспроизведения указана над видео.")
    template = Path(__file__).with_name("movie.html").read_text().replace("@INTRO@", " ".join(intro))
    return template.replace("@NAV@", "".join(toc)).replace("@FPS@", str(FPS)).replace("@SHOTS@", "".join(sections))


def rain_angles(take, items):
    """Fixed upper area in unretimed input. Report spread, not just mean tilt."""
    import film_metrics
    if take.shape != (960, 720):
        return None
    samples = {}
    for cue in items:
        rows = [i for i,t in enumerate(take.ticks) if 0 < t-cue.t < 6550]
        area = [cv2.cvtColor(im[40:235,25:935], cv2.COLOR_BGR2RGB) for im in decode(take, rows)]
        segments = []
        for start, end in film_metrics.RAIN_WINDOWS:
            frames = [im for i,im in zip(rows, area) if start*1000 <= take.ticks[i]-cue.t < end*1000]
            require(frames, "missing rain samples")
            segments.append(dict(start=start, end=end, frames=len(frames),
                                 wide=film_metrics.rain(frames),
                                 shop=film_metrics.rain([im[:,:260] for im in frames])))
        samples[cue.variant] = segments
    return samples


def render(out, paths, *, crops=None):
    out = Path(out).resolve()
    require(not out.is_relative_to(scenes.ROOT), "place visual captures outside the source tree")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = dict(scope="mac_visual", fps=FPS, clips=[], rejected=[], inputs={})
    grouped = defaultdict(list)
    orders = defaultdict(set)
    for path in paths:
        path = Path(path)
        try:
            take = Take(path)
            require(take.id not in report["inputs"], "duplicate capture")
            tags = ["step21", "step22"] if take.case == "step" else [take.case]
            if take.case == "step" and "running_contact" in take.audit["cuts"][0]:
                tags.append("stepRun")
            for tag in tags:
                grouped.setdefault(tag, [])
                orders[tag].add(take.audit["order"])
            candidates = list(cues(take, include_diagnostic=True))
            angles = rain_angles(take, candidates) if take.audit.get("checks", {}).get("rain_programs") else None
            for cue in candidates:
                grouped[cue.tag].append(cue)
            report["inputs"][take.id] = dict(case=take.case, files=take.files, clock=take.clock,
                                              rain_angles=angles, cuts=take.audit["cuts"],
                                              fingerprint=take.fingerprint, cues=len(candidates),
                                              water_program=take.audit.get("checks", {}).get("water_program"),
                                              triggered=take.audit["triggered"])
        except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error, subprocess.CalledProcessError) as exc:
            report["rejected"].append(dict(item=path.name, reason=str(exc)))
    for tag in ("step21", "step22", "stepRun", "wheel", "gusts", "transition", "drying", "getup"):
        if tag in grouped:
            try:
                single = tag in scenes.STOCK and orders[tag] == {"A"}
                try:
                    selected = (select_stock(grouped[tag]),) if single else select(grouped[tag])
                except ValueError as mismatch:
                    if tag != "stepRun":
                        raise
                    cue = next((c for c in grouped[tag] if c.variant == "B"), None)
                    if cue is None:
                        raise
                    # Keep an identified B preview, never approve a mismatched comparison.
                    report["rejected"].append(dict(item="stepRun A/B", reason=str(mismatch)))
                    selected = (cue,)
                report["clips"].append(encode(out, *selected, override=(crops or {}).get(tag)))
            except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
                report["rejected"].append(dict(item=tag, reason=str(exc)))
    report["confirmed_events"] = [c["name"] for c in report["clips"] if c["event_confirmed"] and not c["stock_only"]]
    report["stock_only"] = [c["name"] for c in report["clips"] if c["stock_only"]]
    report["diagnostic_only"] = [c["name"] for c in report["clips"] if c["diagnostic"]]
    if report["clips"]:
        report["overview"] = overview(out, report["clips"])
    (out/"report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+"\n")
    (out/"index.html").write_text(gallery(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--crop", nargs=5, metavar=("CASE","X","Y","W","H"), action="append", default=[],
                        help="shared detail area in fractions of the source frame, origin upper left")
    parser.add_argument("takes", nargs="+", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    try:
        result = render(args.out, args.takes, crops=crop_overrides(args.crop))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(args.out/"index.html")
    for reject in result["rejected"]:
        print(reject["item"], reject["reason"], file=sys.stderr)
    return 0 if result["clips"] and not result["rejected"] else 2


if __name__ == "__main__":
    sys.exit(main())
