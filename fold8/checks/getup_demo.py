"""Measure the synthetic CE get-up test on macOS and plot its two candidate paths."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import ce


def probe(chunks):
    chunks = chunks.resolve(strict=True)
    if (chunks.parent / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("use a complete CE translation")
    # Private precise-pairs inputs require separate rounding of scalar
    # products. Older chunks don't use this directive. Keep it local to
    # the Clang fixture, never edit translated inputs or the game target.
    flags = ["clang", "-std=c11", "-O2", "-DGTA4_FOLD8_CE=1", "-Wno-parentheses-equality",
             '-DGTA4_SSE_SEPARATE_ROUNDING=_Pragma("clang fp contract(off)")',
             "-Iruntime/core", "-Iruntime/motion", "-I", chunks]
    with tempfile.TemporaryDirectory(prefix="fold-getup-") as work:
        ref, selector, exe = (Path(work) / name for name in ("reference.o", "selector.o", "probe"))
        subprocess.run([*flags, "-DL_01206EB0=__wrap_L_01206EB0", "-c", chunks / "gta4_chunk_230.c",
                        "-o", ref], cwd=ce.ROOT, check=True)
        subprocess.run([*flags, "-Dgta4_ce_sweep=demo_sweep", "-D__real_L_016013E0=L_016013E0",
                        "-c", "runtime/motion/ce_getup.c", "-o", selector], cwd=ce.ROOT, check=True)
        subprocess.run([*flags, "-Wl,-dead_strip", "-DFOLD8_GETUP_DEMO", "-D__real_L_01206EB0=L_01206EB0",
                        "-DL_01206D30=__wrap_L_01206D30", "fold8/checks/ce_getup.c",
                        "runtime/motion/iv_getup.c", "runtime/motion/ce_phases.c", "runtime/motion/ce_pose.c",
                        "runtime/motion/ce_sweep.c", ref, selector, chunks / "gta4_chunk_151.c",
                        chunks / "gta4_chunk_157.c", "-o", exe], cwd=ce.ROOT, check=True)
        return subprocess.check_output([exe], cwd=work, text=True, timeout=15)


def measure(log):
    outcomes, paths = {}, []
    for line in log.splitlines():
        if line.startswith("OUTCOME "):
            _, scenario, clip, casts, probes = line.split()
            if scenario in outcomes:
                raise ValueError("duplicate scenario")
            outcomes[scenario] = dict(clip=hex(int(clip, 16)), casts=int(casts), probes=int(probes))
        if line.startswith("PATH "):
            _, clip, clear, casts, *values = line.split()
            wall, edge, radius, *coords = map(float, values)
            points = list(zip(coords[::2], coords[1::2]))
            if (len(coords) != 14 or not all(map(math.isfinite, (wall, edge, radius, *coords))) or
                    radius <= 0 or int(casts) <= 0 or int(clear) != (edge >= wall) or
                    abs(min(x for x, z in points) - radius - edge) > 1e-5):
                raise ValueError("sweep does not match shoulder geometry")
            paths.append(dict(clip=hex(int(clip, 16)), clear=bool(int(clear)), casts=int(casts),
                              wall_x=wall, edge_x=edge, radius=radius, margin=round(edge-wall, 6),
                              shoulder_xz=points))
    if len(paths) != 2 or set(outcomes) != {"wall", "off", "open", "enclosed"}:
        raise ValueError("missing get-up control or candidate")
    blocked, clear = paths
    wall, off, free, closed = (outcomes[k] for k in ("wall", "off", "open", "enclosed"))
    if not (not blocked["clear"] and clear["clear"] and blocked["wall_x"] == clear["wall_x"]
            and blocked["shoulder_xz"][0] == clear["shoulder_xz"][0]
            and wall["clip"] == clear["clip"] != blocked["clip"] == off["clip"] == free["clip"] == closed["clip"]
            and wall["casts"] == sum(p["casts"] for p in paths) and wall["probes"] == len(paths)
            and off["casts"] == off["probes"] == closed["casts"] == 0
            and closed["probes"] > wall["probes"] and free["probes"] == 1 and free["casts"] > 0):
        raise ValueError("get-up outcomes disagree with the control runs")
    return dict(test="fold8/checks/ce_getup.c", platform="macOS", synthetic=True, units="m",
                ce_version=ce.CE_VERSION, outcomes=outcomes, wall_paths=paths)


def diagram(p):
    # X and Z share a scale. Centre the sketch on the obstacle in both panels.
    wall = p["wall_x"]
    pts = [(158 + (x-wall)*480, 200-(z-1)*480) for x, z in p["shoulder_xz"]]
    cx, cy = min(pts, key=lambda pt: pt[0])
    radius = p["radius"]*480
    edge = cx - radius
    delta = abs(p["margin"]*100)
    verdict = f'Проходит с запасом {delta:g} см' if p["clear"] else f'Заходит в стену на {delta:g} см'
    state = "ok" if p["clear"] else "hit"
    poly = " ".join(f"{x:g},{y:g}" for x, y in pts)
    dots = "".join(f'<circle cx="{x:g}" cy="{y:g}" r="4"/>' for x, y in pts)
    return f"""<section class="{state}"><b>{p['clip']}</b> · {verdict}
<svg viewBox="0 0 425 280" role="img" aria-label="{verdict}">
<rect width="158" height="280" fill="#394046"/>
<path d="M158 0V280" stroke="#bcc8cd" stroke-width="2"/>
<text x="12" y="24">СТЕНА</text><text x="12" y="45">X = {wall*100:g} см</text>
<circle cx="{cx:g}" cy="{cy:g}" r="{radius:g}" fill="currentColor" fill-opacity=".19" stroke="currentColor"/>
<polyline points="{poly}" fill="none" stroke="currentColor" stroke-width="3"/>
<g fill="currentColor">{dots}</g>
<text x="{pts[0][0]+radius+12:g}" y="{pts[0][1]+5:g}">Старт</text>
<text x="{pts[-1][0]+14:g}" y="{pts[-1][1]+5:g}">Конец</text>
<path d="M{edge:g} {cy:g}V262" stroke="currentColor" stroke-dasharray="3 4"/>
<path d="M158 252H{edge:g}m0 -5v10" stroke="currentColor" stroke-width="2"/>
<text x="{(158+edge)/2:g}" y="245" text-anchor="middle">{delta:g} см</text></svg>
Проверок движения · {p['casts']}</section>"""


def render(data):
    a, b = data["wall_paths"]
    labels = {"off": "У стены, проверка отключена", "wall": "У стены, проверка включена",
              "open": "Без стены", "enclosed": "Все места для подъёма заняты"}
    rows = ""
    for key, label in labels.items():
        v = data["outcomes"][key]
        rows += f"<tr><td>{label}</td><td>{v['clip']}</td><td>{v['probes']}</td><td>{v['casts']}</td></tr>"
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Подъём у стены · тест на Mac</title>
<style>
body{{max-width:900px;margin:4vh auto;padding:0 4vw;background:#101719;color:#edf2f2;font:16px/1.45 system-ui}}
header,.ok{{color:#84dcc0}}.hit{{color:#ffc579}}h1{{font-size:clamp(28px,4vw,42px);line-height:1.08;margin:.35em 0}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(345px,100%),1fr));gap:16px}}
section{{padding:14px;background:#1a2629;border-radius:12px}}b{{font-size:21px}}
svg{{display:block;background:#101719;border-radius:6px;margin:10px 0;width:100%}}text{{fill:white;font-size:15px}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{border-bottom:1px solid #344448;padding:9px 3px;text-align:right}}:first-child:is(th,td){{text-align:left}}
p,th,footer{{color:#b8c6cb}}footer{{margin-top:20px;font-size:14px}}
@media(max-width:540px){{table{{font-size:12px}}section{{font-size:14px}}}}
</style><header>Mac · CE {data['ce_version']} · Синтетический тест</header>
<h1>Почему у стены меняется подъём</h1>
<p>Для обеих конечных поз места хватает. В середине движения <b class="hit">{a['clip']}</b>
левое плечо задело бы стену. Проверка выбрала <b class="ok">{b['clip']}</b>.</p>
<main>{diagram(a)}{diagram(b)}</main>
<p>В плоскости X–Z отмечены начальное положение плеча и шесть поз клипа. Круг показывает размер проверочной сферы
в ближайшей к стене точке. На схеме виден весь предложенный путь. Проверка останавливается при столкновении.</p>
<table><tr><th>Условия</th><th>Выбор</th><th>Проверок места</th><th>Проверок движения</th></tr>{rows}</table>
<footer>Если все места заняты, сохраняется штатный выбор. Данные получены из {data['test']}.
Тест запускает подбор клипа CE и проверку движения на Mac. Позы, оценки совпадения и столкновения заданы тестом.
На схеме нет кадров с Fold.</footer></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True, help="trusted private lift.py chunks")
    parser.add_argument("--html", type=Path, required=True)
    args = parser.parse_args()
    if ce.ROOT in args.html.resolve().parents:
        parser.error("keep output outside the checkout")
    data = measure(probe(args.chunks))
    with open(args.html, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(render(data))
    print(json.dumps(data, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
