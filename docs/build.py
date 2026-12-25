#!/usr/bin/env python3
"""
Builds the README's view of the star chart from docs/nav.json:

  assets/nav-computer.svg   the animated chart, linked to the live page
  README.md                 the sector list between the nav:start / nav:end markers

    python3 chart/planets.py    # only after adding or moving a system
    python3 docs/build.py

Standard library only. The live chart is docs/index.html, which reads the same file
and the same sprites. Fonts and sprites are embedded in the SVG because GitHub serves
README images without letting them fetch anything.
"""

import base64
import html
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(HERE, "nav.json")
SVG_OUT = os.path.join(ROOT, "assets", "nav-computer.svg")
README = os.path.join(ROOT, "README.md")

FRAMES = 24        # frames in each sprite strip, matching chart/planets.py
PLANET = 78        # drawn size of a 48 px planet frame, in chart units
CORE = 192


def b64(*path):
    with open(os.path.join(HERE, *path), "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def wrap(name, limit=15):
    """Split a long name into the two most even lines."""
    words = name.split()
    if len(name) <= limit or len(words) < 2:
        return [name]
    cuts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(cuts, key=lambda c: max(map(len, c))))


def lane(a, b, bend=0.12):
    """A shallow curve between two points."""
    mx, my = (a[0] + b[0]) / 2 - (b[1] - a[1]) * bend, (a[1] + b[1]) / 2 + (b[0] - a[0]) * bend
    return f"M{a[0]:.0f} {a[1]:.0f}Q{mx:.0f} {my:.0f} {b[0]:.0f} {b[1]:.0f}"


def sprite(name, x, y, size, cls, delay=0.0):
    """One frame of a strip shows through a nested viewport; the strip steps past it."""
    return (f'<svg x="{x - size / 2:.0f}" y="{y - size / 2:.0f}" width="{size}" height="{size}" '
            f'viewBox="0 0 10 10"><image class="{cls}" style="animation-delay:{delay:.1f}s" '
            f'width="{FRAMES * 10}" height="10" preserveAspectRatio="none" '
            f'href="data:image/png;base64,{b64("sprites", name + ".png")}"/></svg>')


def build_svg(data):
    W, H = data["chart"]["width"], data["chart"]["height"]
    core, sectors = data["core"], data["sectors"]
    n_sys = sum(len(s["systems"]) for s in sectors)
    lines, bodies, text = [], [], []
    k = 0
    for sec in sectors:
        col, pts = sec["color"], [(s["x"], s["y"]) for s in sec["systems"]]
        near = min(pts, key=lambda p: (p[0] - core["x"]) ** 2 + (p[1] - core["y"]) ** 2)
        lines.append(f'<path class="route" stroke="{col}" d="{lane((core["x"], core["y"]), near)}"/>')
        for a, b in zip(pts, pts[1:]):
            lines.append(f'<path class="link" stroke="{col}" d="M{a[0]} {a[1]}L{b[0]} {b[1]}"/>')
        lx, ly = sec["label"]
        text.append(f'<text class="sector" fill="{col}" x="{lx}" y="{ly}">{html.escape(sec["name"])}</text>')
        for s in sec["systems"]:
            bodies.append(sprite(s["id"], s["x"], s["y"], PLANET, "spin", -(k * 1.7 % 12)))
            for i, row in enumerate(wrap(s["name"])):
                text.append(f'<text class="name" x="{s["x"]}" y="{s["y"] + 52 + i * 20}">{html.escape(row)}</text>')
            k += 1

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Star chart of Torin's work: {len(sectors)} sectors, {n_sys} projects">
<title>Torin's star chart</title>
<style>
  @font-face {{ font-family: "Jersey 10"; src: url(data:font/woff2;base64,{b64("fonts", "Jersey10.woff2")}) format("woff2"); }}
  @font-face {{ font-family: "Figtree"; font-weight: 300 900; src: url(data:font/woff2;base64,{b64("fonts", "Figtree.woff2")}) format("woff2"); }}
  image {{ image-rendering: pixelated; }}
  text {{ paint-order: stroke; stroke: #090a1c; stroke-linejoin: round; }}
  .sector {{ font: 40px "Jersey 10", monospace; stroke-width: 7px; }}
  .name {{ font: 600 17.5px Figtree, "Segoe UI", sans-serif; fill: #eceafb; text-anchor: middle; stroke-width: 5px; }}
  .me {{ font: 46px "Jersey 10", monospace; fill: #fff5c4; text-anchor: middle; stroke-width: 8px; }}
  .cta {{ font: 28px "Jersey 10", monospace; fill: #b9b7dc; stroke-width: 6px; }}
  .link {{ stroke-width: 2; stroke-opacity: .5; fill: none; }}
  .route {{ stroke-width: 3; stroke-opacity: .75; fill: none; stroke-dasharray: 3 11; stroke-linecap: square; animation: flow 1.8s linear infinite; }}
  .spin {{ animation: spin 12s steps({FRAMES}) infinite; }}
  .burn {{ animation: spin 4.8s steps({FRAMES}) infinite; }}
  @keyframes spin {{ to {{ transform: translateX(-{FRAMES * 10}px); }} }}
  @keyframes flow {{ to {{ stroke-dashoffset: -28; }} }}
  @media (prefers-reduced-motion: reduce) {{ .spin, .burn, .route {{ animation: none; }} }}
</style>
<clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>
<g clip-path="url(#card)">
<rect width="{W}" height="{H}" fill="#090a1c"/>
<image width="{W}" height="{H}" preserveAspectRatio="none" href="data:image/png;base64,{b64("sprites", "nebula.png")}"/>
{chr(10).join(lines)}
{sprite("core", core["x"], core["y"], CORE, "burn")}
{chr(10).join(bodies)}
{chr(10).join(text)}
<text class="me" x="{core["x"]}" y="{core["y"] + 92}">{html.escape(core["name"])}</text>
<text class="cta" x="{W - 36}" y="{H - 30}" text-anchor="end">Click to fly the chart</text>
</g>
</svg>
"""


def build_list(data):
    out = []
    for sec in data["sectors"]:
        out.append(f"### {sec['name']}\n")
        for sys in sec["systems"]:
            meta = ", ".join(x for x in (sys.get("kind"), sys.get("year")) if x)
            links = ", ".join(f"[{l['label']}]({l['url']})" for l in sys["links"])
            # entries with links stay to one line; the full readouts live in the nav computer
            detail = links if links else sys["text"]
            out.append(f"- **{sys['name']}** ({meta}): {detail}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main():
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    os.makedirs(os.path.dirname(SVG_OUT), exist_ok=True)
    with open(SVG_OUT, "w", encoding="utf-8") as f:
        f.write(build_svg(data))
    with open(README, encoding="utf-8") as f:
        readme = f.read()
    block = "<!-- nav:start -->\n" + build_list(data) + "<!-- nav:end -->"
    new, n = re.subn(r"<!-- nav:start -->.*?<!-- nav:end -->", lambda _: block, readme, flags=re.S)
    if n != 1:
        raise SystemExit("README.md needs exactly one <!-- nav:start --> ... <!-- nav:end --> block")
    with open(README, "w", encoding="utf-8") as f:
        f.write(new)
    print(f"wrote {os.path.relpath(SVG_OUT, ROOT)} and the README list")


if __name__ == "__main__":
    main()
