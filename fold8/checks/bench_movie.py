"""Synchronise real Fold recordings with IvTrial events. No generated game frames."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import bench_run
import iv_trial
from pass953_inspect import require, regular


def start_time(data):
    # AOSP screenrecord.cpp writeWinscopeMetadata, V2, nanoseconds.
    require(len(data) >= 40 and data[:16] == b"#VV1NSC0PET1ME2#", "missing Winscope v2")
    version, offset, n = struct.unpack_from("<IqI", data, 16)
    require(version == 2 and n and len(data) == 32 + 8*n, "invalid frame count")
    ticks = [a for a, in struct.iter_unpack("<Q", data[32:])]
    require(all(x < y for x, y in zip(ticks, ticks[1:])), "clock discontinuity")
    return (offset + ticks[0])*1e-9, (ticks[-1] - ticks[0])*1e-9


def stamp(epoch, instant, zone):
    dt = datetime.fromtimestamp(epoch, zone)
    # Use the year nearest to the clip, including a midnight on Dec 31.
    year = (dt + timedelta(hours=12)).year if instant.startswith("01-01") else dt.year
    t = datetime.strptime(str(year)+"-"+instant, "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=zone)
    return t.timestamp()-epoch


class Clip:
    def __init__(self, path, zone):
        self.path = path
        book = json.loads(regular(path.parent/"receipts"/(path.name+".json")).read_text())
        plan = book["plan"]
        self.scene = plan.get("scene")
        require(book["state"] == "verified" and plan["id"] == path.name, "unverified take")
        check = bench_run.inspect(path.parent, path.name, plan["job"], plan.get("scene"))
        require(book["result"]["files"] == check["files"], "recording changed")
        self.apk, self.audit, self.job = check["apk"], check["audit"], plan["job"]
        self.movie = path/"take.mp4"
        stream, = json.loads(subprocess.check_output([
            "ffprobe", "-v","error","-select_streams","v","-show_streams","-of","json",self.movie]))["streams"]
        require((stream["width"],stream["height"]) == (1632,1232), "unexpected video dimensions")
        cmd = ["ffmpeg", "-v", "error", "-i", self.movie, "-map", "0:2", "-c", "copy", "-f", "data", "-"]
        meta = subprocess.check_output(cmd)
        epoch, self.duration = start_time(meta)
        require(int(stream["nb_frames"]) == (len(meta)-32)//8 and
                abs(float(stream["duration"])-self.duration)<.25, "video and clock differ")
        self.events = {}
        for line in (path/"run.log").read_text(errors="replace").splitlines():
            if "IvTrial" not in line:
                continue
            for key, rows in iv_trial.parse([line]).items():
                at = stamp(epoch, line[:18], zone)
                self.events.setdefault(key, []).append((at, rows[0]))

    def point(self, key, index=0, **filters):
        hits = [(t, r) for t, r in self.events[key] if all(r.get(k) == v for k, v in filters.items())]
        return hits[index][0]


def fontfile():
    from PIL import ImageFont
    for name in ("Arial Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, 28)
        except OSError:
            pass
    raise ValueError("Install a Cyrillic font (Arial, DejaVu Sans or Liberation Sans)")


def pair(out, name, title, left, right, duration, crop, speed=1, width=840):
    """Side by side at a constant scale, padding and labels only outside the game."""
    from PIL import Image, ImageDraw
    x, y, w, h = crop
    require(all(isinstance(n,int) and n >= 0 and not n%2 for n in crop) and
            w*h > 0 and x+w <= 1632 and y+h <= 1232, "bad viewport")
    require(left[0].apk == right[0].apk and duration > 0 and 0 < speed <= 1, "different builds or bad cut")
    height = 2*round(width*h/w/2)
    cmd = ["ffmpeg","-v","error","-nostdin","-y"]
    filters = []
    data = []
    for i, (clip, start) in enumerate((left, right)):
        require(0 <= start < start+duration <= clip.duration, "cut outside recording")
        data.append(dict(take=clip.path.name, source_s=round(start, 5)))
        cmd.extend(["-ss",f"{start:.6f}","-t",str(duration),"-i",clip.movie])
        filters.append(f"[{i}:v]crop={w}:{h}:{x}:{y},scale={width}:{height}:flags=lanczos,"
                       f"setsar=1,setpts=(PTS-STARTPTS)/{speed},fps=30,format=yuv420p[v{i}]")
    with tempfile.TemporaryDirectory() as work:
        head = Image.new("RGB",(width*2,76),"#11171f")
        draw = ImageDraw.Draw(head)
        font = fontfile()
        small = font.font_variant(size=23)
        for i, (label, color) in enumerate([("A   Штатно", "#e0e5ec"),("B   Включено", "#80e3ce")]):
            draw.text((i*width+24,36), label, font=font, anchor="lm", fill=color)
        draw.text((width-25,37), title, font=small, anchor="rm", fill="#b5c2d2")
        draw.text((2*width-25,37), f"Fold8    /    ×{speed:g}".replace(".",","), font=small, anchor="rm", fill="#b5c2d2")
        head.save(Path(work)/"title.png")
        filters.extend(["[2:v]setsar=1,format=yuv420p[bar]", "[v0][v1]hstack=shortest=1[ab]",
                        "[bar][ab]vstack=shortest=1[video]"])
        output = out/(name+".mp4")
        subprocess.run(cmd+["-loop","1","-framerate","30","-i",Path(work)/"title.png",
            "-filter_complex",";".join(filters),"-map","[video]","-an","-map_metadata","-1",
            "-c:v","libx264","-preset","veryfast","-crf","14","-pix_fmt","yuv420p","-movflags","+faststart",
            "-t",f"{duration/speed:.5f}",output], check=True)
        meta = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",output]))
        stream, = meta["streams"]
        require(stream["codec_name"]=="h264" and abs(float(stream["duration"])-duration/speed)<.2 and
                stream["width"]==width*2 and stream["height"]==height+76, "short render")
    return dict(name=name, title=title, inputs=data, apk=left[0].apk, crop=crop, seconds=duration, speed=speed,
                sha256=bench_run.checksum(output))


def weather(out, road, rain):
    # The two actions share a single camera and process in each file.
    result = []
    for clip, name, title, lead, duration, crop, speed in [
            (road, "road", "Отражение на разметке", 1.1, 13.9, (1090, 900, 478, 326), 1),
            (rain, "rain", "Порыв над витриной", 0, 6.5, (32, 244, 370, 190), .65),
            (road, "road-wide", "Перекрёсток", 1.1, 13.9, (0, 0, 1632, 1232), 1),
            (rain, "rain-wide", "Дождь", 0, 6.5, (0, 0, 1632, 1232), 1)]:
        require(clip.job == ("road-film" if name.startswith("road") else "rain-film"), "wrong weather")
        halves = [(clip, clip.point("film_cut", stage=str(i))+.10-lead) for i in [6, 7]]
        result.append(pair(out, name, title, *halves, duration, crop, speed))
    return result


def wall(out, base, test):
    require(base.job == "wall-off" and test.job == "wall" and base.scene == test.scene, "different poses")
    a, b = [v.audit["poses"] for v in (base, test)]
    matches = [i for i in range(len(b)) if a[i]["stock"] == b[i]["stock"]
               and len(b[i]["stock"]) == len(b[i]["final"]) == 1]
    require(matches, "no same initial get-up")
    changed = [i for i in matches if b[i]["stock"] != b[i]["final"]]
    blocked = [i for i in matches if any(r.get("sweep") == "0" or r.get("standing") == "0"
                                        for r in b[i]["decisions"])]
    i = (changed or blocked or matches)[0]
    start, end = b[i]["stock"][0].upper(), b[i]["final"][0].upper()
    label = f"У стены · {start} → {end}" if changed else f"Без замены · {end}"
    shots = [(v, (v.events["fall"] + v.events.get("repeat", []))[i][0]-.2) for v in (base,test)]
    result = pair(out, "wall", label, *shots, 5.32, (316, 142, 980, 890), .75)
    result.update(pose=i, stock=start, final=end, gap=b[i]["gap"], heading=b[i]["heading"])
    return [result]


def show(out, movies):
    """Emit a local review without scripts, paths or media from outside the report."""
    by_name = {m["name"]:m for m in movies}
    entries = []
    def add(key, tab, title, guide, detail, cue):
        if key in by_name:
            entries.append(dict(tab=tab,title=title,guide=guide,detail=detail,cue=cue,
                                video=by_name[key],wide=by_name.get(key+"-wide")))

    for site, place in ((21,"Первая лужа"),(22,"Вторая лужа")):
        key = "step"+str(site)
        if key not in by_name:
            continue
        step = by_name[key]
        add("step"+str(site),place,"Подошва и кромка воды",
            "Смотрите на носок опорной ноги. В правой половине кадра от подошвы расходится светлое кольцо. Лучше всего оно видно в середине ролика.",
            f'В первом проходе справа движок создал волну для {step["created"]} из {step["wet"]} зарегистрированных шагов по воде. '
            'Это число событий за весь проход. В кадре его центральная часть. Положение стоп может немного отличаться.', .7)
    add("wheel","Колёса","Сразу за задней шиной",
        "Камера смотрит на мокрую разметку у внутреннего колеса. Ищите расходящийся след сразу за шиной.",
        "В обоих заездах используется одна запись машины. Фоновые брызги есть и в штатной игре.", .5)
    add("road","Асфальт","Красный блик после дождя",
        "Дождь обрывается на первой секунде. Смотрите на неровный красный след поперёк светлой полосы. Слева он почти сразу теряет детали, справа они исчезают постепенно.",
        "Принудительная смена погоды. Первый дубль снят с эффектом, затем дорогу снова намочили. В общем плане блик занимает лишь часть разметки. Локальное высыхание отдельных пятен не моделируется.", .64)
    add("rain","Дождь","Наклон капель на фоне тёмной витрины",
        "Обе стороны начинают с одного ветра. Справа дождь отклоняется сильнее, затем возвращается к прежней траектории. Пик на четвёртой секунде замедленного ролика.",
        "Меняется горизонтальная скорость капель. Сила дождя, вертикальная скорость и окружающие предметы не меняются. В этом опыте исходный ветер зафиксирован.", 1.36)
    if "wall" in by_name:
        w=by_name["wall"]
        title = "Выбор подъёма у стены" if w["stock"] != w["final"] else "Та же анимация в обоих дублях"
        add("wall","Стена",title,
            f'В штатной игре выбран клип {w["stock"]}. С проверкой препятствий получен {w["final"]}.',
            f'Зазор до падения {round(w["gap"]*100)} см, направление {w["heading"]}°. Совмещено начало падения. Физика тела в двух запусках может отличаться.', 1.18)
    require(entries, "empty review")
    for item in entries:
        for clip in [item["video"],item["wide"]]:
            if not clip:
                continue
            key = clip["name"]
            require(re.fullmatch(r"[a-z0-9-]+",key) and bench_run.checksum(out/(key+".mp4")) == clip["sha256"],
                    "wrong clip")
            subprocess.run(["ffmpeg","-v","error","-y","-ss",str((item["cue"]+.5)/clip["speed"]),
                            "-i",out/(key+".mp4"),"-frames:v","1","-q:v","2",out/(key+".jpg")],check=True)
    data = json.dumps(entries,ensure_ascii=False,indent=2)
    (out/"cuts.json").write_text(data+"\n")
    template = Path(__file__).with_suffix(".html").read_text()
    (out/"index.html").write_text(template.replace("/*MANIFEST*/",data.replace("<",r"\u003c")))


def overview(out, movies):
    """Keep A/B in one stream even when the reviewer opens only the MP4."""
    order = ["step21", "step22", "wheel", "road", "rain", "wall"]
    selected = [m for name in order for m in movies if m["name"] == name]
    require(len(selected)>0,"no chapters")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    filters, labels, chapters = [], [], [";FFMETADATA1"]
    ms = 0
    for i, m in enumerate(selected):
        require(re.fullmatch(r"[a-z0-9-]+",m["name"]), "unexpected name")
        src = out/(m["name"]+".mp4")
        require(bench_run.checksum(src)==m["sha256"], "modified chapter")
        cmd += ["-i",src]
        # Preserve the header and the full comparison. Only add empty space.
        filters.append(f"[{i}:v]scale=1680:1000:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                       f"pad=1680:1000:(ow-iw)/2:(oh-ih)/2:color=0x0b0f14,setsar=1[v{i}]")
        labels.append(f"[v{i}]")
        length = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration",
                                               "-of","csv=p=0",src]))
        end = ms+round(length*1000)
        chapters.extend(["[CHAPTER]","TIMEBASE=1/1000",f"START={ms}",f"END={end}","title="+m["title"]])
        ms = end
    filters.append("".join(labels)+f"concat=n={len(selected)}:v=1:a=0[video]")
    with tempfile.TemporaryDirectory() as work:
        meta = Path(work)/"titles.txt"
        meta.write_text("\n".join(chapters)+"\n")
        subprocess.run(cmd+["-i",meta,"-filter_complex",";".join(filters),"-map","[video]",
                            "-map_metadata","-1","-map_chapters",str(len(selected)),
                            "-an","-c:v","libx264","-preset","veryfast","-crf","14","-pix_fmt","yuv420p",
                            "-movflags","+faststart",out/"motion.mp4"],check=True)


def crossing(clip, site, leg):
    starts = [clip.point("docks_walk", site=str(site))]
    stop = clip.point("docks_end", site=str(site))
    starts.extend(t for t, _ in clip.events["docks_leg"] if starts[0] < t < stop)
    starts.append(stop)
    require(len(starts)==4 and leg in range(3), "missing leg")
    values = [(t, float(r["along"])) for t, r in clip.events["docks_actor"]
              if starts[leg] < t < starts[leg+1] and r["site"] == str(site)]
    for (t,a), (u,b) in zip(values, values[1:]):
        if a*b <= 0 and a != b and u-t <= .35:
            return t + (u-t)*a/(a-b)
    raise ValueError("no crossing on take")


def water(out, base, test):
    require(base.job == "walk-base" and test.job == "walk-film", "wrong water arms")
    result = []
    for site, title in [(21, "Первая лужа"), (22, "Вторая лужа")]:
        i = site-21
        lanes = [v.audit["docks"]["sites"][i] for v in (base, test)]
        require(all(r["site"] == site for r in lanes) and lanes[0]["offset"] == lanes[1]["offset"]
                and lanes[0]["material"] == lanes[1]["material"], "different lanes")
        times = [(v,crossing(v,site,0)-1.18+.10) for v in (base,test)]
        take = pair(out,"step"+str(site),title,*times,2.50,(376,350,884,528),.4)
        first = lanes[1]["breakdown"][0]
        require(first["wet_moving"] and first["outcomes"].get("created",0) and first["submissions"]
                and not lanes[0]["submits"], "no water A/B in the filmed leg")
        take.update(wet=first["wet_moving"],created=first["outcomes"]["created"])
        result.append(take)
        result.append(pair(out,"step"+str(site)+"-wide",title,*times,2.50,(0,0,1632,1232)))
    return result


def wheels(out, base, test):
    require(base.job == "wheel-base" and test.job == "wheel-film", "wrong tyre arms")
    times = []
    for v in (base,test):
        r = v.audit["curve"]
        require(r["wheels"] > 0 and (v is base or r["submits"] > 0), "no recorded wet tyre contact")
        anchors = [t-int(f["play"])*.001 for t,f in v.events["track_frame"]]
        require(abs(anchors[0]-anchors[1]) < .12, "tracking clock drift")
        times.append((v, sum(anchors)/2+3.46))
    return [pair(out,"wheel","След колеса",*times,1.58,(286,318,1060,730),.25),
            pair(out,"wheel-wide","След колеса",*times,1.58,(0,0,1632,1232))]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    cli.add_argument("--weather",nargs=2,type=Path,metavar=("ROAD","RAIN"))
    cli.add_argument("--water",nargs=2,type=Path,metavar=("BASE","TEST"))
    cli.add_argument("--wheels",nargs=2,type=Path,metavar=("BASE","TEST"))
    cli.add_argument("--wall",nargs=2,type=Path,metavar=("BASE","TEST"))
    cli.add_argument("--utc-offset",type=int,default=3,help="logcat time zone in hours")
    args = cli.parse_args()
    require(not args.out.resolve().is_relative_to(Path(__file__).resolve().parents[2]), "private output in clone")
    require(args.weather or args.water or args.wheels or args.wall, "need a pair of takes")
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    zone = timezone(timedelta(hours=args.utc_offset))
    movies = []
    for render, sources in [(weather,args.weather),(water,args.water),(wheels,args.wheels),(wall,args.wall)]:
        if sources:
            movies += render(args.out,*(Clip(source.resolve(),zone) for source in sources))
    show(args.out,movies)
    overview(args.out,movies)
    print(args.out/"index.html")
