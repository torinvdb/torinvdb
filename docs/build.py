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
PX = 1.5           # chart units to one sprite pixel
PLANET, STAR, CORE, SHIP = 80 * PX, 88 * PX, 152 * PX, 40 * PX
GALAXY, BELT = 1408, 148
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
        n, rs = len(sec["systems"]), rings(data, sec)
        for j, s in enumerate(sec["systems"]):
            b, r = angle(i, j, n) + 2 * math.pi * t * c["turns"], rs[j % len(rs)]
            out[s["id"]] = (sx + r * math.cos(b), sy + r * c["ringTilt"] * math.sin(b))
    return out


def rings(data, sec):
    """Small sectors have one orbit. Bigger ones have two, and projects alternate between them."""
    return data["chart"]["rings"]["few" if len(sec["systems"]) < 5 else "many"]


def angle(i, j, n):
    return i * 0.9 + 2 * math.pi * j / n


def bow(a, b, pivot, clear):
    """Control point for a link that bends round pivot and passes at least clear away from it."""
    mx, my = (a[0] + b[0]) / 2 - pivot[0], (a[1] + b[1]) / 2 - pivot[1]
    m = math.hypot(mx, my)
    if m < 30:                                    # the two ends face each other, so go round one side
        ux, uy = a[1] - b[1], b[0] - a[0]
        m = 0
    else:
        ux, uy = mx, my
    u = math.hypot(ux, uy) or 1
    k = 2 * max(m * 1.08, clear) - m
    return pivot[0] + ux / u * k, pivot[1] + uy / u * k


def strip(ref, size, secs, at=0.0):
    """One frame of a strip shows through a nested viewport; the strip steps past it.
    at is where in the loop to start, from 0 to 1."""
    at %= 1
    return (f'<svg x="{-size / 2:g}" y="{-size / 2:g}" width="{size:g}" height="{size:g}" viewBox="0 0 10 10">'
            f'<use href="#{ref}" class="spin" style="transform:translateX({-math.floor(at * FRAMES) * 10}px);'
            f'animation-duration:{secs:g}s;animation-delay:{-at * secs:.2f}s"/></svg>')


def image(name, w, h=10):
    return (f'<image id="{name}" width="{w}" height="{h}" preserveAspectRatio="none" '
            f'href="data:image/png;base64,{b64("sprites", name + ".png")}"/>')


def icon_path(rows):
    return "".join(f"M{m.start()} {y}h{len(m.group())}v1h-{len(m.group())}z"
                   for y, row in enumerate(rows) for m in re.finditer("#+", row))


def build_svg(data, icons, moving=True):
    c = data["chart"]
    W, H = c["width"], c["height"]
    core, sectors = (c["cx"], c["cy"]), data["sectors"]
    with open(os.path.join(HERE, "sprites", "sizes.json"), encoding="utf-8") as f:
        sizes = json.load(f)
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

    def path(cls, stroke, shape):
        """A line whose shape(positions) is redrawn as its ends move."""
        move = ""
        if moving:
            move = f'<animate attributeName="d" {clock} values="{";".join(map(shape, track))}"/>'
        return f'<path class="{cls}" stroke="{stroke}" d="{shape(track[0])}">{move}</path>'

    def tie(r):
        a, b = r["a"], r["b"]
        near = home[a] == home[b]

        def shape(p):
            q = bow(p[a], p[b], p[home[a]] if near else core, 104 if near else 190)
            return f"M{p[a][0]:.0f} {p[a][1]:.0f}Q{q[0]:.0f} {q[1]:.0f} {p[b][0]:.0f} {p[b][1]:.0f}"
        return path("tie" if near else "tie far", colour[a], shape)

    lines = [path("route", sec["color"], lambda p, k=sec["id"]: f"M{core[0]} {core[1]}L{p[k][0]:.0f} {p[k][1]:.0f}")
             for sec in sectors]
    lines += [tie(r) for r in data["relations"]]

    systems, suns, bodies, k = [], [], [], 0
    for i, sec in enumerate(sectors):
        rs = rings(data, sec)
        g = rs[0] * 2.5
        systems.append(group(sec["id"], f'<image x="{-g / 2:g}" y="{-g / 2:g}" width="{g:g}" height="{g:g}" href="data:image/png;base64,{b64("sprites", "glow-" + sec["id"] + ".png")}"/>'
                             + "".join(f'<ellipse class="orbit" stroke="{sec["color"]}" rx="{r}" ry="{r * c["ringTilt"]:.0f}"/>' for r in rs)))
        name = "".join(f'<text class="sector" fill="{sec["color"]}" y="{44 + n * 26}">{html.escape(row)}</text>'
                       for n, row in enumerate(wrap(sec["name"], 12)))
        suns.append(group(sec["id"],
                          '<g transform="translate(0 -16)">' + strip("star-" + sec["id"], STAR, 7, i * 0.17)
                          + f'<path fill="#090a1c" transform="translate(-18.75 -18.75) scale(2.5)" d="{icon_path(icons[sec["icon"]])}"/></g>'
                          + name))
        for j, s in enumerate(sec["systems"]):
            dim = sizes[s["id"]]
            label = "".join(f'<text class="name" y="{dim["r"] * PX + 22 + n * 18.5:g}">{html.escape(row)}</text>'
                            for n, row in enumerate(wrap(s["name"])))
            dark = angle(i, j, len(sec["systems"])) / (2 * math.pi)
            bodies.append(group(s["id"], strip(s["id"], PLANET, 16, k * 0.106)
                                + strip("night-" + dim["night"], PLANET, c["year"] / c["turns"], dark) + label))
            k += 1
    names = ["core"] + ["star-" + s["id"] for s in sectors] + [s for s in home] + sorted({"night-" + v["night"] for v in sizes.values()})
    defs = "".join(image(n, FRAMES * 10) for n in names) + image("ship", 320, 120)

    # the ship patrols the belt; its sheet has 32 headings across and engine frames down
    ry, lap = BELT * c["tilt"], 48
    fly = (f'<animateMotion dur="{lap}s" repeatCount="indefinite" path="M{BELT} 0A{BELT} {ry:.0f} 0 1 1 {-BELT} 0A{BELT} {ry:.0f} 0 1 1 {BELT} 0"/>'
           if moving else "")
    at = "" if moving else f' transform="translate({BELT} 0)"'
    ship = (f'<g{at}>{fly}<svg x="{-SHIP / 2:g}" y="{-SHIP / 2:g}" width="{SHIP:g}" height="{SHIP:g}" viewBox="0 0 10 10">'
            f'<g class="burnrow"><use href="#ship" y="-100" class="turn" style="animation-delay:-{lap * 0.25 + lap / 64:.2f}s;animation-duration:{lap}s"/></g></svg></g>')

    turn = f'<animateTransform attributeName="transform" type="rotate" {clock} from="0" to="360"/>' if moving else ""
    still = "" if moving else ".spin, .turn, .burnrow, .route, .far { animation: none !important; }"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Galaxy of Torin's work: {len(sectors)} sectors, {n_sys} projects">
<title>Torin's star chart</title>
<style>
  @font-face {{ font-family: "Jersey 10"; src: url(data:font/woff2;base64,{b64("fonts", "Jersey10.woff2")}) format("woff2"); }}
  @font-face {{ font-family: "Figtree"; font-weight: 300 900; src: url(data:font/woff2;base64,{b64("fonts", "Figtree.woff2")}) format("woff2"); }}
  image {{ image-rendering: pixelated; }}
  text {{ paint-order: stroke; stroke: #090a1c; stroke-linejoin: round; text-anchor: middle; }}
  .sector {{ font: 32px "Jersey 10", monospace; stroke-width: 7px; }}
  .name {{ font: 600 18px Figtree, "Segoe UI", sans-serif; fill: #eceafb; stroke-width: 5px; }}
  .me {{ font: 48px "Jersey 10", monospace; fill: #fff5c4; stroke-width: 8px; }}
  .cta {{ font: 28px "Jersey 10", monospace; fill: #fff5c4; stroke-width: 0; }}
  .orbit {{ fill: none; stroke-width: 1.5; stroke-opacity: .42; }}
  .tie {{ fill: none; stroke-width: 2.5; stroke-opacity: .55; }}
  .far {{ stroke-dasharray: 7 7; animation: flow 1.8s linear infinite; }}
  .route {{ stroke-width: 3; stroke-opacity: .6; stroke-dasharray: 3 11; animation: flow 1.8s linear infinite; }}
  .spin {{ animation: spin 16s steps({FRAMES}) infinite; }}
  .turn {{ transform: translateX(-80px); animation: turn 48s steps(32) infinite; }}
  .burnrow {{ animation: burn .2s steps(2) infinite; }}
  @keyframes spin {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-{FRAMES * 10}px); }} }}
  @keyframes turn {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-320px); }} }}
  @keyframes burn {{ to {{ transform: translateY(-20px); }} }}
  @keyframes flow {{ to {{ stroke-dashoffset: -28; }} }}
  {still}
</style>
<defs>{defs}</defs>
<clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>
<g clip-path="url(#card)">
<rect width="{W}" height="{H}" fill="#090a1c"/>
<g transform="translate({core[0]} {core[1]}) scale(1 {c["tilt"]})"><g>{turn}<image x="{-GALAXY / 2:g}" y="{-GALAXY / 2:g}" width="{GALAXY}" height="{GALAXY}" href="data:image/png;base64,{b64("sprites", "galaxy.png")}"/></g></g>
{chr(10).join(systems)}
{chr(10).join(lines)}
<g transform="translate({core[0]} {core[1]})">{strip("core", CORE, 7)}{ship}<text class="me" y="94">{html.escape(data["core"]["name"])}</text></g>
{chr(10).join(suns)}
{chr(10).join(bodies)}
<g transform="translate({W - 236} {H - 76})"><path fill="#12142d" stroke="#34386b" stroke-width="3" d="M4 0H204V4H208V44H204V48H4V44H0V4H4Z"/><text class="cta" x="104" y="33">Click to explore</text></g>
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
