"""Rebuild private Fold reports or index reviewed reports without a phone."""
import argparse
import json
from pathlib import Path

from bench_run import write
from pass953_inspect import regular, require


def render(root, key, report):
    write(root/(key+".json"), report)


def suite(takes, root):
    import weather_pair
    import ripple_pixels
    import wall_gallery
    import weather_audit
    from bench_run import run, SUITE
    from scene_script import from_survey

    run(takes, SUITE[:5], adopt=True)
    run(takes, SUITE[5:], scene=from_survey(takes/"dry1"), adopt=True)
    for name, mode in (("dry1", "drying"), ("rain1", "gusts")):
        controls = weather_audit.audit(takes/name, mode)
        result = weather_pair.analyze(takes/name, mode)
        result.update(scope="audited_weather_sequence", audit=controls)
        weather_pair.gallery(takes/name, result, root/(mode+".html"))
        render(root, mode, result)
    for key in ["wheels", "foot"]:
        result = ripple_pixels.audit(takes/"water1", foot=key == "foot")
        ripple_pixels.gallery(takes/"water1", None, result, root/(key+".html"))
        render(root, key, result)
    render(root, "wall", wall_gallery.gallery([takes/"actor1", takes/"actor2"], root/"wall.html"))


def assemble(root):
    pages = []
    for key, title in (("gusts", "Дождь"), ("drying", "Асфальт"), ("wheels", "Колёса"),
                       ("foot", "Шаг"), ("wall", "Подъём"), ("getup-mac", "Стенд Mac")):
        if not (root/(key+".html")).exists():
            continue
        d = json.loads(regular(root/(key+".json")).read_text())
        if key in ("gusts", "drying"):
            require(d["scope"] == "audited_weather_sequence", "missing phase controls")
            rain = key == "gusts"
            values = [b for i, b in enumerate(d["delta_b_minus_a"]) if b is not None
                      and not any(p.get("unstable") for p in d["phases"][2*i:2*i+2])]
            tag = "Экран игры"
            line = "Наклон полос при одном ветре" if rain else "Изменение яркости дороги из 255"
            unit = "°" if rain else ""
            metric = " / ".join(f"{n:+.1f}{unit}".replace(".", ",") for n in values)
            note = f"Разброс A {d['control_range']:.2f}{unit}".replace(".", ",")
            if len(values) < 3:
                note += f" · исключено пар {3-len(values)}"
        elif key in ("wheels", "foot"):
            tag = "Буфер RT0"
            line = "Изменены пиксели одного вызова"
            metric = " / ".join(str(f["rgb"]) for f in d["frames"])
            note = "Видимость на выходе не измерена"
            if d.get("scene_failure"):
                note += " · только проезд"
        elif key == "wall":
            tag = "Игровое решение"
            line = "Заменено клипов у стены"
            metric = f'{d["changed"]} из {len(d["poses"])-d["control"]}'
            note = f'Препятствий {d["blocked"]} · контрольных падений {d["control"]}'
        else:
            tag, line, metric, note = "Модель", "Тест плеча у стены", "Схема", "Синтетический пример"
        pages.append(dict(key=key, title=title, tag=tag, line=line, metric=metric, note=note,
                          movie=(root/(key+".mp4")).is_file()))
    require(pages, "no reports found")
    html = Path(__file__).with_suffix(".html").read_text()
    with (root/"index.html").open("x", encoding="utf-8") as f:
        f.write(html.replace("__DATA__", json.dumps(pages, ensure_ascii=False).replace("<", "\\u003c")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--suite", type=Path, help="directory with verified default job names")
    args = cli.parse_args()
    require(not args.out.resolve().is_relative_to(Path(__file__).resolve().parents[2]), "private gallery only")
    if args.suite:
        args.out.mkdir(mode=0o700)
        suite(args.suite, args.out)
    assemble(args.out)
