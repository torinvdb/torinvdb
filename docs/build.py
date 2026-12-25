#!/usr/bin/env python3
"""
Builds the README's view of the star chart from docs/nav.json:

  assets/nav-computer.svg         the orbiting chart, linked to the live page
  assets/nav-computer-still.svg   the same chart at rest, for readers who prefer less motion
  README.md                 the sector list between the nav:start / nav:end markers

    python3 chart/planets.py    # only after adding a system or a sector
    python3 docs/build.py

Standard library only. The live chart is docs/index.html, which reads the same file
and the same sprites. Fonts and sprites are embedded in the SVG because GitHub serves
README images without letting them fetch anything.
"""

import base64
import html
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(HERE, "nav.json")
SVG_OUT = os.path.join(ROOT, "assets", "nav-computer.svg")
STILL_OUT = os.path.join(ROOT, "assets", "nav-computer-still.svg")
README = os.path.join(ROOT, "README.md")

FRAMES = 48        # frames in each sprite strip, matching chart/planets.py
PLANET, STAR, CORE = 90, 96, 216      # drawn sizes, in chart units
GALAXY = 1408
STEPS = 96         # keyframes per galactic year; browsers move in straight lines between them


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


def positions(data, t):
    """Where every sector star and planet is at time t, a share of one galactic year.
    docs/index.html moves the live chart with the same formula."""
    c, k = data["chart"], len(data["sectors"])
    out = {}
    for i, sec in enumerate(data["sectors"]):
        a = -math.pi / 2 + 2 * math.pi * (i / k + t)
        sx, sy = c["cx"] + c["radius"] * math.cos(a), c["cy"] + c["radius"] * c["tilt"] * math.sin(a)
        out[sec["id"]] = (sx, sy)
        n, r = len(sec["systems"]), ring(data, sec)
        for j, s in enumerate(sec["systems"]):
            b = i * 0.9 + 2 * math.pi * (j / n + t * c["turns"])
            out[s["id"]] = (sx + r * math.cos(b), sy + r * c["ringTilt"] * math.sin(b))
    return out


def ring(data, sec):
    return data["chart"]["rings"].get(str(len(sec["systems"])), 142)


def sprite(name, size, cls, delay=0.0):
    """One frame of a strip shows through a nested viewport; the strip steps past it."""
    return (f'<svg x="{-size / 2:g}" y="{-size / 2:g}" width="{size}" height="{size}" '
            f'viewBox="0 0 10 10"><image class="{cls}" style="animation-delay:{delay:.1f}s" '
            f'width="{FRAMES * 10}" height="10" preserveAspectRatio="none" '
            f'href="data:image/png;base64,{b64("sprites", name + ".png")}"/></svg>')


def icon_path(rows):
    return "".join(f"M{m.start()} {y}h{len(m.group())}v1h-{len(m.group())}z"
                   for y, row in enumerate(rows) for m in re.finditer("#+", row))


def build_svg(data, icons, moving=True):
    c = data["chart"]
    W, H = c["width"], c["height"]
    core, sectors = (c["cx"], c["cy"]), data["sectors"]
    n_sys = sum(len(s["systems"]) for s in sectors)
    track = [positions(data, k / STEPS) for k in range(STEPS + 1)]
    track = [dict(p, core=core) for p in track]
    colour = {s["id"]: sec["color"] for sec in sectors for s in sec["systems"]}
    home = {s["id"]: sec["id"] for sec in sectors for s in sec["systems"]}
    clock = f'dur="{c["year"]}s" repeatCount="indefinite"'

    def group(key, inner):
        x, y = track[0][key]
        move = ""
        if moving:
            vals = ";".join(f"{p[key][0]:.1f} {p[key][1]:.1f}" for p in track)
            move = f'<animateTransform attributeName="transform" type="translate" {clock} values="{vals}"/>'
        return f'<g transform="translate({x:.1f} {y:.1f})">{move}{inner}</g>'

    def link(a, b, cls, stroke):
        ends = (("x1", a, 0), ("y1", a, 1), ("x2", b, 0), ("y2", b, 1))
        attrs = " ".join(f'{n}="{track[0][k][ax]:.1f}"' for n, k, ax in ends)
        move = "".join(f'<animate attributeName="{n}" {clock} values="{";".join(f"{p[k][ax]:.0f}" for p in track)}"/>'
                       for n, k, ax in ends if k != "core") if moving else ""
        return f'<line class="{cls}" stroke="{stroke}" {attrs}>{move}</line>'

    lines = [link("core", sec["id"], "route", sec["color"]) for sec in sectors]
    for r in data["relations"]:
        far = home[r["a"]] != home[r["b"]]
        lines.append(link(r["a"], r["b"], "tie far" if far else "tie", colour[r["a"]]))

    suns, bodies, k = [], [], 0
    for sec in sectors:
        r = ring(data, sec)
        name = "".join(f'<text class="sector" fill="{sec["color"]}" y="{36 + i * 25}">{html.escape(row)}</text>'
                       for i, row in enumerate(wrap(sec["name"], 12)))
        suns.append(group(sec["id"],
                          f'<ellipse class="orbit" stroke="{sec["color"]}" rx="{r}" ry="{r * c["ringTilt"]:.0f}"/>'
                          + '<g transform="translate(0 -16)">' + sprite("star-" + sec["id"], STAR, "burn", -k)
                          + f'<path fill="#090a1c" transform="translate(-15 -15) scale(2)" d="{icon_path(icons[sec["icon"]])}"/></g>'
                          + name))
        for s in sec["systems"]:
            label = "".join(f'<text class="name" y="{47 + i * 18}">{html.escape(row)}</text>'
                            for i, row in enumerate(wrap(s["name"])))
            bodies.append(group(s["id"], sprite(s["id"], PLANET, "spin", -(k * 1.7 % 16)) + label))
            k += 1

    turn = f'<animateTransform attributeName="transform" type="rotate" {clock} from="0" to="360"/>' if moving else ""
    still = "" if moving else ".spin, .burn, .route { animation: none !important; }"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Galaxy of Torin's work: {len(sectors)} sectors, {n_sys} projects">
<title>Torin's star chart</title>
<style>
  @font-face {{ font-family: "Jersey 10"; src: url(data:font/woff2;base64,{b64("fonts", "Jersey10.woff2")}) format("woff2"); }}
  @font-face {{ font-family: "Figtree"; font-weight: 300 900; src: url(data:font/woff2;base64,{b64("fonts", "Figtree.woff2")}) format("woff2"); }}
  image {{ image-rendering: pixelated; }}
  text {{ paint-order: stroke; stroke: #090a1c; stroke-linejoin: round; text-anchor: middle; }}
  .sector {{ font: 30px "Jersey 10", monospace; stroke-width: 7px; }}
  .name {{ font: 600 17.5px Figtree, "Segoe UI", sans-serif; fill: #eceafb; stroke-width: 5px; }}
  .me {{ font: 48px "Jersey 10", monospace; fill: #fff5c4; stroke-width: 8px; }}
  .cta {{ font: 28px "Jersey 10", monospace; fill: #b9b7dc; stroke-width: 6px; }}
  .orbit {{ fill: none; stroke-width: 2; stroke-opacity: .34; }}
  .tie {{ stroke-width: 2; stroke-opacity: .5; }}
  .far {{ stroke-width: 2.5; stroke-opacity: .5; stroke-dasharray: 7 7; }}
  .route {{ stroke-width: 3; stroke-opacity: .6; stroke-dasharray: 3 11; animation: flow 1.8s linear infinite; }}
  .spin {{ animation: spin 16s steps({FRAMES}) infinite; }}
  .burn {{ animation: spin 7s steps({FRAMES}) infinite; }}
  @keyframes spin {{ to {{ transform: translateX(-{FRAMES * 10}px); }} }}
  @keyframes flow {{ to {{ stroke-dashoffset: -28; }} }}
  {still}
</style>
<clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>
<g clip-path="url(#card)">
<rect width="{W}" height="{H}" fill="#090a1c"/>
<g transform="translate({core[0]} {core[1]}) scale(1 {c["tilt"]})"><g>{turn}<image x="{-GALAXY / 2:g}" y="{-GALAXY / 2:g}" width="{GALAXY}" height="{GALAXY}" href="data:image/png;base64,{b64("sprites", "galaxy.png")}"/></g></g>
{chr(10).join(lines)}
<g transform="translate({core[0]} {core[1]})">{sprite("core", CORE, "burn")}<text class="me" y="88">{html.escape(data["core"]["name"])}</text></g>
{chr(10).join(suns)}
{chr(10).join(bodies)}
<text class="cta" x="{W - 32}" y="{H - 28}" style="text-anchor:end">Click to explore</text>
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
    with open(os.path.join(HERE, "icons.json"), encoding="utf-8") as f:
        icons = json.load(f)
    for path, moving in ((SVG_OUT, True), (STILL_OUT, False)):
        with open(path, "w", encoding="utf-8") as f:
            f.write(build_svg(data, icons, moving))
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
