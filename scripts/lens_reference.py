"""Draw a synthetic pinhole calibration court from the independent NREL SPA model.

The SVG is a metric diagram. There is no EXIF metadata, camera image or solver
output hidden in it. The native fixture is the same document rendered at 1x.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
from pvlib.solarposition import spa_python

ROOT = Path(__file__).resolve().parents[1]
F = 905
DISTANCE = 6.55
ANGLE = math.radians(44)
HEIGHT = 1.2


def pixel(x: float, y: float, z: float = 0) -> list[float]:
    depth = DISTANCE + y * math.cos(ANGLE) - z * math.sin(ANGLE)
    return [
        round(500 + F * x / depth, 3),
        round(337 - F * (y * math.sin(ANGLE) + z * math.cos(ANGLE)) / depth, 3),
    ]


def polygon(points: list[tuple[float, float]], fill: str, extra: str = "") -> str:
    shape = " ".join(f"{u},{v}" for u, v in (pixel(*p) for p in points))
    return f'<polygon points="{shape}" fill="{fill}" {extra}/>'


def mark(point: list[float], r: float) -> str:
    x, y = point
    return (
        f'<g transform="translate({x},{y})"><circle r="{r}" fill="#f5f2e7" stroke="#263540" stroke-width="3"/>'
        f'<path d="M0 0 V-{r} A{r} {r} 0 0 1 {r} 0 Z M0 0 V{r} A{r} {r} 0 0 1 -{r} 0 Z" fill="#223242"/></g>'
    )


def design() -> tuple[str, dict[str, object]]:
    location = json.loads((ROOT / "data/demo.json").read_bytes())["inspection"]
    stamp = pd.Timestamp("2026-12-17T09:40:00+05:30")
    truth = spa_python(stamp, latitude=location[1], longitude=location[0]).iloc[0]
    az = math.radians(float(truth["azimuth"]))
    length = HEIGHT / math.tan(math.radians(float(truth["elevation"])))
    base = (0.98, -1.15)
    tip = (base[0] - length * math.sin(az), base[1] - length * math.cos(az))
    corners = [(-2.65, 1.9), (2.65, 1.9), (2.65, -1.9), (-2.65, -1.9)]
    controls = [{"pixel": pixel(x, y), "ground": [x, y]} for x, y in corners]
    check = (0.42, 0.5)
    document = [
        """<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="720" viewBox="0 0 1000 720">
<title>Rendered ground calibration with a vertical 1.2 metre rod</title>
<defs>
  <linearGradient id="stone" x1="0" y1="0" x2="0.75" y2="1">
    <stop stop-color="#c6c2b6"/><stop offset="1" stop-color="#ede3ce"/>
  </linearGradient>
  <linearGradient id="rod"><stop stop-color="#693605"/><stop offset="0.45" stop-color="#e68e14"/><stop offset="1" stop-color="#ffdf7d"/></linearGradient>
  <linearGradient id="court" x1="0" y1="0" x2="1" y2="1">
    <stop stop-color="#72848b"/><stop offset="1" stop-color="#a9b5b0"/>
  </linearGradient>
</defs>
<rect width="1000" height="720" fill="url(#court)"/>"""
    ]
    # Perspective-correct paving joints extend across the level court.
    for i in range(-7, 8):
        x = i * 0.75
        document.append(polygon([(x, -3.5), (x + 0.012, -3.5), (x + 0.012, 7), (x, 7)], "#6a7c82"))
    for i in range(-4, 10):
        y = i * 0.75
        document.append(polygon([(-8, y), (8, y), (8, y + 0.012), (-8, y + 0.012)], "#6a7c82"))
    document.append(polygon(corners, "url(#stone)", 'stroke="#273f4d" stroke-width="4"'))
    for x in range(-5, 6):
        document.append(
            polygon(
                [(x / 2, -1.9), (x / 2 + 0.006, -1.9), (x / 2 + 0.006, 1.9), (x / 2, 1.9)],
                "#b8b6ac",
            )
        )
    for y in range(-3, 4):
        document.append(
            polygon(
                [(-2.65, y / 2), (2.65, y / 2), (2.65, y / 2 + 0.006), (-2.65, y / 2 + 0.006)],
                "#b8b6ac",
            )
        )
    for x, y in corners:
        document.append(mark(pixel(x, y), 13))
    document.append(mark(pixel(*check), 9))
    document.append(
        polygon(
            [
                (-2.26, 0.38),
                (-2.26, 1.18),
                (-2.34, 1.12),
                (-2.24, 1.5),
                (-2.14, 1.12),
                (-2.22, 1.18),
                (-2.22, 0.38),
            ],
            "#263946",
        )
    )
    nx, ny = pixel(-2.24, 0.17)
    document.append(
        f'<text x="{nx}" y="{ny}" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="bold" fill="#263946">N</text>'
    )
    scale0 = pixel(-2.18, -1.3)
    scale1 = pixel(-1.18, -1.3)
    sx, sy = scale0
    for i in range(4):
        q = -2.18 + i / 4
        document.append(
            polygon(
                [(q, -1.3), (q + 0.25, -1.3), (q + 0.25, -1.4), (q, -1.4)],
                "#30424b" if i % 2 == 0 else "#fcf9ea",
            )
        )
    document.append(
        f'<text x="{(sx + scale1[0]) / 2}" y="{sy - 9}" text-anchor="middle" font-size="17" font-family="sans-serif" fill="#263946">1 m</text>'
    )
    # Shadow and rod meet exactly at the ground base. Highlight the cylinder tip.
    bx, by = pixel(*base)
    tx, ty = pixel(*tip)
    ux, uy = pixel(*base, HEIGHT)
    document.append(f'''<line x1="{bx}" y1="{by}" x2="{tx}" y2="{ty}" stroke="#354459" opacity=".83" stroke-width="12" stroke-linecap="round"/>
<ellipse cx="{bx}" cy="{by}" rx="17" ry="8.5" fill="#303e49"/>
<path d="M {bx - 7},{by} L {ux - 8},{uy} H {ux + 8} L {bx + 7},{by} Z" fill="url(#rod)" stroke="#87460a" stroke-width="1"/>
<ellipse cx="{ux}" cy="{uy}" rx="8" ry="4.7" fill="#ffe184" stroke="#a3691c"/>
</svg>''')
    fixture = {
        "location": location,
        "date": stamp.date().isoformat(),
        "zone": "Asia/Kolkata",
        "heightM": HEIGHT,
        "uncertaintyM": 0.025,
        "bearingToleranceDeg": 2.0,
        "calibration": {
            "base": [bx, by],
            "top": [ux, uy],
            "tip": [tx, ty],
            "controls": controls,
            "northDeg": 0,
            "check": {"pixel": pixel(*check), "ground": list(check)},
        },
    }
    return "\n".join(document) + "\n", fixture


if __name__ == "__main__":
    svg, body = design()
    (ROOT / "contracts/lens-reference.svg").write_text(svg, encoding="utf8", newline="\n")
    (ROOT / "contracts/lens-reference.json").write_text(
        json.dumps(body, indent=2) + "\n", encoding="utf8", newline="\n"
    )
