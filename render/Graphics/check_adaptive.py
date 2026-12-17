"""Validate the paired 77% / 100 m, 120 FPS stand runs and produce a local report."""
import csv
import json
from html import escape
import math
import sys
from itertools import groupby
from pathlib import Path
from statistics import median

root = Path(sys.argv[1])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    with (root / (name + ".csv")).open(encoding="utf-8-sig") as file:
        frames = [tuple(map(float, row.values())) for row in csv.DictReader(file)]
    require(frames[0][0] == 0 and frames[-1][0] >= 19.9, "Incomplete trace")
    require(all(b[0] > a[0] for a, b in zip(frames, frames[1:])), "Non-monotonic clock")
    for t, passes, scale, shadow, depth in frames:
        expected = 0 if t < 2 or t >= 9 else 2 ** min(5, int((t-2)*4))
        require(passes == expected, f"Unexpected workload at {t}")
        require(59 <= scale <= 77 and 40 <= shadow <= 100, "Outside limits")
    log = (root / (name + ".log")).read_text(encoding="utf-8-sig", errors="replace")
    require("graphics.restored|" in log and "graphics.fsr-fallback" not in log, "Check restoration")
    return frames


def measure(frames, start, end):
    times = [r[0] for r in frames if start <= r[0] < end]
    intervals = sorted(1000*(b-a) for a, b in zip(times, times[1:]))
    return dict(fps=round(len(intervals)/(times[-1]-times[0]), 2),
                p95_ms=round(intervals[math.ceil(.95*len(intervals))-1], 2))


fixed, adaptive = read("fixed"), read("adaptive")
scenes = []
for name in ("fixed", "adaptive"):
    lines = (root / (name + ".scene")).read_text(encoding="utf-8-sig").splitlines()
    shots = [line.split("\t")[2:] for line in lines if line.startswith("active\t")]
    require(len(shots) == 2 and shots[0] == shots[1], "Moving camera")
    scenes.append(shots[0])
require(scenes[0] == scenes[1] and scenes[0][-1] == "True", "Different scenes or lost focus")
scene = scenes[0]
require(all(r[2:4] == (77, 100) and r[4] == 1971 for r in fixed), "Unstable control")
steps = []
for (scale, shadow), group in groupby(adaptive, key=lambda x: x[2:4]):
    rows = list(group)
    depth = median(r[4] for r in rows)
    require(abs(depth-25.6*scale) <= 1, "Unexpected depth texture width")
    steps.append([round(rows[0][0], 3), int(scale), int(shadow), int(depth)])
pivot = next(i for i, s in enumerate(steps) if s[0] >= 9)
require(pivot > 1 and steps[0][1:] == steps[-1][1:] == [77, 100, 1971], "Did not recover")
require(steps[1][0] > 2 and steps[-1][0] < 19, "Response outside test window")
for i in range(1, len(steps)):
    sign = -1 if i < pivot else 1
    for axis, limit in ((1, 5), (2, 20)):
        require(0 < sign*(steps[i][axis]-steps[i-1][axis]) <= limit, "Unexpected quality step")

windows = [("До нагрузки", 0, 2), ("32 прохода", 3.5, 9),
           ("Последняя секунда нагрузки", 8, 9), ("После восстановления", 19, 20)]
results = [[title, a, b, measure(fixed, a, b), measure(adaptive, a, b)] for title, a, b in windows]
data = dict(scene=scene, steps=steps, restore_seconds=round(steps[-1][0]-9, 3), windows=results)
(root / "results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print("Verified", len(steps)-1, "quality changes")


def fmt(n):
    return str(n).replace(".", ",")


def plot(frames, color):
    values = [measure(frames, n/2, (n+1)/2)["fps"] for n in range(40)]
    points = " ".join(f"{65+n*22},{323-2*v:.1f}" for n, v in enumerate(values))
    return f'<polyline points="{points}" stroke="{color}" stroke-width="3" fill="none"/>'


grid = "".join(f'<path d="M54 {323-2*y}h880" stroke="#d7dded"/><text x="16" y="{328-2*y}">{y}</text>'
               for y in range(0, 141, 20))
axis = "".join(f'<text x="{54+44*x}" y="346" text-anchor="middle">{x}</text>' for x in range(0, 21, 2))
table = "".join(f"<tr><td>{label} · {fmt(a)}–{b} с</td>" +
                "".join(f'<td>{fmt(row["fps"])}</td><td>{fmt(row["p95_ms"])}</td>' for row in pair) + "</tr>"
                for label, a, b, *pair in results)
history = "".join(f"<tr><td>{fmt(t)}</td><td>{s} %</td><td>{h} м</td><td>{w} px</td></tr>"
                  for t, s, h, w in steps)
html = f"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Динамическое качество · Planeptune Studio</title>
<style>body{{margin:3vw auto;padding:0 3vw;max-width:970px;font:16px/1.5 'Segoe UI',sans-serif;color:#202848}}
h1,h2{{line-height:1.2}}header{{letter-spacing:1px;color:#6645bc;font-weight:600}}svg{{width:100%;fill:#364367}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{text-align:right;padding:8px;border-bottom:1px solid #dfe4f2}}
td:first-child,th:first-child{{text-align:left}}th{{background:#eff2fc}}summary{{cursor:pointer;font-weight:bold;margin:22px 0 8px}}p{{max-width:90ch}}</style>
<header>PLANEPTUNE STUDIO　/　GRAPHICS 1.5.0</header>
<h1>Динамическое качество при цели 120 FPS</h1>
<p>Общий стенд · Руж и Шинку · Карта #{escape(scene[0])} · {escape(scene[-2])}<br>2560 × 1440 · FSR 1 · RCAS 50 % · SMAA</p>
<p><b style="color:#6041ce">━ Динамическое качество</b>　<b style="color:#02796f">━ Постоянное качество</b>　Частота кадров за 0,5 с</p>
<svg viewBox="0 0 960 360" role="img" aria-label="FPS в течение 20 секунд. Сводные значения в таблице ниже">
<rect x="142" y="23" width="308" height="300" fill="#fff1d9"/><text x="167" y="45">Дополнительная нагрузка GPU</text>
{grid}{axis}<text x="941" y="346">с</text>{plot(fixed,'#02796f')}{plot(adaptive,'#6041ce')}</svg>
<table><tr><th>Отрезок</th><th colspan="2">Постоянное качество</th><th colspan="2">Динамическое качество</th></tr>
<tr><th></th><th>FPS</th><th>P95, мс</th><th>FPS</th><th>P95, мс</th></tr>{table}</table>
<p>За {fmt(data['restore_seconds'])} с после снятия нагрузки восстановились масштаб 77 % и тени 100 м.
P95 показывает время, за которое успели отрисоваться 95 % кадров. Меньше — лучше.</p>
<details open><summary>Изменения в Unity</summary><table><tr><th>Время, с</th><th>Масштаб</th><th>Тени</th><th>Ширина текстуры глубины</th></tr>{history}</table></details>
<p>По одному прогону на режим. Со 2-й секунды тест добавляет внеэкранные проходы шейдера, с 3,25 до 9 с выполняет 32 прохода за кадр при текущем внутреннем разрешении.
Это контролируемая нагрузка в локации. Результат зависит от сцены и оборудования.</p>
<a href="fixed.csv">Контроль · CSV</a>　<a href="adaptive.csv">Динамическое качество · CSV</a></html>"""
(root / "comparison.html").write_text(html, encoding="utf-8")

