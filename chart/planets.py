#!/usr/bin/env python3
"""
Paints the star chart's sprites from docs/nav.json, all in code:

  docs/sprites/<system id>.png   a 24-frame strip of that project's planet turning
  docs/sprites/core.png          the star in the middle
  docs/sprites/nebula.png        the chart's background, tinted by sector

    python3 chart/planets.py

Needs numpy and Pillow. Output is deterministic. A system that has no entry in
PLANETS gets one picked from its id, so adding a project to nav.json is enough.
"""

import json
import os
import zlib

import numpy as np
from PIL import Image

from noise import BAYER, fbm, hash2, vnoise

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
OUT = os.path.join(DOCS, "sprites")
SIZE, FRAMES = 48, 24
INK = np.array([9, 10, 28.0])


def ramp(s):
    return np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in s.split()], float)


R = {
    "ember": ramp("1f0a1e 4a1228 85202f c43d35 ee7044 ffb066 ffe3a0"),
    "rose": ramp("220b28 4b1540 82265a b9446c e4727f f9a99a ffdccb"),
    "sand": ramp("261226 502334 86443a b97346 dca35c f3cf86 fff0c0"),
    "gold": ramp("20122a 4a2735 81492f b97a30 e5ab42 f9d777 fff5c4"),
    "teal": ramp("071a2c 0c3442 11595c 1c8a7d 3dbd9d 86e4bf d9fbe0"),
    "moss": ramp("0b1c26 14382f 2a5f36 4f8c3e 86b94c c0de71 f0f8b8"),
    "sky": ramp("0a1434 13285c 1f4b8e 3179bf 55abe4 95d6f7 e2f7ff"),
    "ice": ramp("141c40 2b3f70 4e6f9f 7fa3c6 b0cfe0 dcedf2 ffffff"),
    "violet": ramp("160c34 2d195c 50308e 7a50bf a57ce4 cfaef7 f3e4ff"),
    "slate": ramp("0e1028 20243f 3a4160 5d6785 8a94ab bac2cd ecf0ee"),
    "night": ramp("070818 0e1230 182048 243263 38507f 5b7ca3 90b3c6"),
}

# kind picks the surface; base and alt are ramps; r is the radius in pixels
PLANETS = {
    "gpt4o": dict(kind="bands", base="ember", alt="rose", r=17, storm=True),
    "operator": dict(kind="city", base="night", alt="ember", r=14),
    "o3mini": dict(kind="lava", base="slate", alt="ember", r=10, moon="sand"),
    "deepresearch": dict(kind="land", base="rose", alt="sand", r=15, clouds=0.5),
    "wildwest1": dict(kind="crater", base="sand", alt="ember", r=13),
    "wildwest2": dict(kind="bands", base="sand", alt="ember", r=12, ring="sand"),
    "runtime": dict(kind="city", base="teal", alt="gold", r=14, orbit="teal"),
    "training": dict(kind="land", base="sky", alt="moss", r=15, clouds=0.55),
    "ethics": dict(kind="split", base="teal", alt="ice", r=13),
    "dynastai": dict(kind="crystal", base="teal", alt="teal", r=13),
    "finosgov": dict(kind="bands", base="gold", alt="sand", r=13, ring="gold"),
    "finosready": dict(kind="land", base="gold", alt="moss", r=13, clouds=0.42),
    "govrepo": dict(kind="crater", base="gold", alt="sand", r=11, moon="slate"),
    "vex": dict(kind="lava", base="violet", alt="teal", r=14),
    "argotm": dict(kind="bands", base="violet", alt="ember", r=17, storm=True),
    "argorce": dict(kind="shatter", base="violet", alt="ember", r=14),
    "envoy": dict(kind="land", base="sky", alt="ice", r=14, ring="ice"),
    "eks": dict(kind="tiles", base="sky", alt="gold", r=14),
    "lfs482": dict(kind="land", base="moss", alt="gold", r=15, orbit="moss"),
    "lfs183": dict(kind="crater", base="moss", alt="teal", r=10),
    "nist": dict(kind="ice", base="moss", alt="ice", r=13, moon="ice"),
}


def spec_for(pid):
    if pid in PLANETS:
        return PLANETS[pid]
    h = zlib.crc32(pid.encode())
    kinds, ramps = ("bands", "land", "crater", "lava", "ice", "tiles"), sorted(set(R) - {"night"})
    return dict(kind=kinds[h % 6], base=ramps[h // 7 % len(ramps)], alt=ramps[h // 97 % len(ramps)], r=11 + h % 5)


def surface(kind, lon, lat, seed, base, alt):
    """Albedo on a turning sphere. Returns (tone offset, ramp mask, glow mask)."""
    u = lon / (2 * np.pi)                       # 0..1, periodic
    none = np.zeros(lon.shape, bool)
    if kind == "bands":
        w = fbm(u * 6, lat * 3, seed, 3, 6) - 0.5
        v = np.sin((lat + w * 0.5) * 7.5)
        fine = vnoise(u * 10, lat * 16, seed + 3, 10) - 0.5
        return v * 0.13 + fine * 0.16, v > 0.45, none
    if kind == "land":
        n = fbm(u * 5, lat * 1.7 + 9, seed, 4, 5)
        land = n > 0.54
        coast = (n > 0.5) & ~land
        return np.where(land, (n - 0.54) * 1.4 + 0.04, coast * 0.13 - 0.06), land, none
    if kind == "crater":
        t = (fbm(u * 6, lat * 2 + 4, seed, 3, 6) - 0.5) * 0.35
        for i in range(16):
            a, b = hash2(i, 1, seed) * 2 * np.pi, (hash2(i, 2, seed) - 0.5) * 2.2
            rad = 0.16 + hash2(i, 3, seed) * 0.22
            dl = np.angle(np.exp(1j * (lon - a))) * np.cos(lat)
            d = np.hypot(dl, lat - b) / rad
            t = np.where(d < 0.8, -0.2, np.where(d < 1.12, 0.14 * np.sign(-(dl + lat - b)) + 0.02, t))
        return t, none, none
    if kind == "lava":
        n = np.abs(fbm(u * 7, lat * 2.3 + 2, seed, 3, 7) - 0.5)
        return (n - 0.12) * 0.8, n < 0.028, n < 0.028
    if kind == "ice":
        n = fbm(u * 6, lat * 2 + 5, seed, 4, 6)
        cap = np.abs(lat) + (n - 0.5) * 0.9 > 0.72
        return np.where(cap, 0.1, (n - 0.5) * 0.7), cap, none
    if kind == "city":
        gx, gy = np.floor(u * 26), np.floor((lat + 1.6) * 7)
        n = fbm(u * 5, lat * 2 + 3, seed, 3, 5)
        lit = (hash2(gx, gy, seed) > 0.52) & (n > 0.46)
        return (n - 0.5) * 0.5, none, lit
    if kind == "tiles":
        gx, gy = np.floor(u * 16), np.floor((lat + 1.6) * 5)
        fx, fy = u * 16 - gx, (lat + 1.6) * 5 - gy
        h = hash2(gx % 16, gy, seed)
        return np.where((fx < 0.14) | (fy < 0.2), -0.24, (h - 0.5) * 0.22), h > 0.8, none
    if kind == "crystal":
        gx = np.floor(u * 9 + np.floor((lat + 1.6) * 2.2) * 0.5)
        gy = np.floor((lat + 1.6) * 2.2)
        return (hash2(gx % 9, gy, seed) - 0.5) * 0.55, none, none
    if kind == "split":
        side = np.sin(lon + np.sin(lat * 5) * 0.28) > 0
        n = fbm(u * 6, lat * 2, seed, 3, 6) - 0.5
        return n * 0.3 + np.where(side, 0.12, -0.12), side, none
    n = fbm(u * 6, lat * 2.4, seed, 3, 6)        # shatter
    return (n - 0.5) * 0.6, none, np.abs(n - 0.5) < 0.02


def shade(tone, name, by):
    r = R[name]
    v = np.clip(tone, 0, 0.999) * len(r) + (by - 0.5) * 0.55
    return r[np.clip(v.astype(int), 0, len(r) - 1)]


def planet_frame(sp, f, seed, light):
    S = SIZE
    img = np.zeros((S, S, 4))
    yy, xx = np.mgrid[0:S, 0:S]
    by = BAYER[yy % 4, xx % 4]
    x, y = xx + 0.5 - S / 2, yy + 0.5 - S / 2
    r, a = sp["r"], 2 * np.pi * f / FRAMES
    L = np.array([light[0], light[1], 0.55])
    L /= np.linalg.norm(L)

    def put(m, c, alpha=255):
        img[m, :3] = c[m] if np.ndim(c) == 3 else c
        img[m, 3] = alpha

    def ball(cx, cy, rad, colour):
        u, v = (x - cx) / rad, (y - cy) / rad
        q = u * u + v * v
        m = q <= 1
        nz = np.sqrt(np.clip(1 - q, 0, 1))
        put(m, shade(0.12 + 0.8 * np.clip(u * L[0] + v * L[1] + nz * L[2], 0, 1), colour, by))

    # ring or satellite orbit, split so half passes behind the planet
    tilt = 0.32
    co, si = np.cos(-0.35), np.sin(-0.35)
    ru, rv = x * co + y * si, (-x * si + y * co) / tilt
    rd = np.hypot(ru, rv) / r

    def ring(front):
        side = (rv > 0) == front
        if "ring" in sp:
            m = side & (rd > 1.3) & (rd < 1.85) & ~((rd > 1.56) & (rd < 1.62))
            t = 0.5 + 0.35 * hash2((rd * 14).astype(int), 0, seed)
            shadow = (ru * -L[0] + rv * tilt * -L[1] > 0) & (np.abs(ru * L[1] - rv * tilt * L[0]) < r * 0.85)
            put(m, shade(np.where(shadow, t - 0.35, t), sp["ring"], by))
        if "orbit" in sp:
            m = side & (np.abs(rd - 1.42) < 0.05)
            put(m, R[sp["orbit"]][4])
            for k in range(2):
                b = a + np.pi * k
                px, py = 1.42 * r * np.cos(b), 1.42 * r * np.sin(b) * tilt
                if (np.sin(b) > 0) == front:
                    ball(px * co - py * si, px * si + py * co, 2.6, "gold")
        if "moon" in sp:
            px, py = 1.62 * r * np.cos(a), 1.62 * r * np.sin(a) * tilt
            if (np.sin(a) > 0) == front:
                ball(px * co - py * si, px * si + py * co, 3.2, sp["moon"])

    ring(False)
    nx, ny = x / r, y / r
    q = nx * nx + ny * ny
    m = q <= 1.0
    nz = np.sqrt(np.clip(1 - q, 0, 1))
    ct, st = np.cos(0.35), np.sin(0.35)
    px, py = nx * ct - ny * st, nx * st + ny * ct
    lat, lon = np.arcsin(np.clip(py, -1, 1)), (np.arctan2(px, nz) - a) % (2 * np.pi)
    off, mask, hot = surface(sp["kind"], lon, lat, seed, sp["base"], sp["alt"])
    lam = nx * L[0] + ny * L[1] + nz * L[2]
    tone = 0.1 + 0.74 * np.clip(lam * 1.05 + 0.04, 0, 1) + off * np.clip(0.35 + lam, 0.1, 1)
    c = shade(tone, sp["base"], by)
    c[mask] = shade(tone + 0.05, sp["alt"], by)[mask]
    if sp["kind"] in ("city", "lava", "shatter"):        # these glow, brighter on the dark side
        bright = R[sp["alt"]][np.where(lam > 0.35, 4, 5)]
        c[hot] = bright[hot]
    if sp.get("storm"):
        d = np.hypot(np.angle(np.exp(1j * (lon - 2.2))) * 1.0, (lat - 0.35) * 1.8)
        c[d < 0.42] = shade(tone + 0.18, sp["alt"], by)[d < 0.42]
        c[d < 0.2] = shade(tone + 0.3, sp["alt"], by)[d < 0.2]
    if "clouds" in sp:
        n = fbm((lon / (2 * np.pi) * 4), lat * 3 + 20, seed + 9, 4, 4)
        cl = n > 1.06 - sp["clouds"]
        c[cl] = shade(tone + 0.2, "ice", by)[cl]
    # lit atmosphere rim
    rim = m & (q > (1 - 1.7 / r) ** 2) & (lam > 0.25)
    c[rim] = c[rim] * 0.55 + R[sp["base"]][6] * 0.45
    if sp["kind"] == "shatter":
        # a wedge has blown out; the core glows and the pieces drift
        ang = np.arctan2(ny + 0.1, nx + 0.1)
        jag = 0.55 + 0.12 * np.sign(np.sin(q * 26))
        gone = m & (np.abs(ang + 0.7) < jag) & (q > 0.12)
        inner = m & (np.abs(ang + 0.7) < jag + 0.16) & (q > 0.08) & ~gone
        c[inner] = R["ember"][np.where(q[inner] > 0.5, 3, 5)]
        put(m & ~gone, c)
        for i in range(7):
            b = -0.7 + (hash2(i, 1, 5) - 0.5) * 1.1
            d = r * (0.75 + hash2(i, 2, 5) * 0.75) + np.sin(a + i) * 1.1
            ball(np.cos(b) * d, np.sin(b) * d, 1.2 + hash2(i, 3, 5) * 1.6, "violet" if i % 3 else "ember")
    else:
        put(m, c)
    ring(True)
    # one-pixel ink outline so planets sit cleanly on the nebula
    on = img[..., 3] > 0
    edge = np.zeros(on.shape, bool)
    for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)):
        edge |= np.roll(on, sh, ax)
    img[edge & ~on] = [*INK, 255]
    return img


def save_strip(frames, path):
    im = Image.fromarray(np.concatenate(frames, 1).clip(0, 255).astype(np.uint8), "RGBA")
    im.quantize(48, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, optimize=True)


def core_frames(size=96):
    yy, xx = np.mgrid[0:size, 0:size]
    x, y = xx + 0.5 - size / 2, yy + 0.5 - size / 2
    d, by = np.hypot(x, y), BAYER[yy % 4, xx % 4]
    ang = np.arctan2(y, x) / (2 * np.pi)
    G = R["gold"]
    out = []
    for f in range(FRAMES):
        img = np.zeros((size, size, 4))
        ph = 2 * np.pi * f / FRAMES
        # corona: two noise rings turning against each other, looping cleanly
        s = f / FRAMES
        n = vnoise((ang + s / 12) * 12, d * 0, 3, 12) * 0.5 + vnoise((ang - s / 9) * 9, d * 0, 8, 9) * 0.5
        reach = 27 + n * 17 + np.sin(ph) * 1.2
        v = np.clip((reach - d) / 14, 0, 1)
        for lim, idx, al in ((0.12, 2, 255), (0.42, 3, 255), (0.75, 4, 255)):
            m = (d < reach) & (v + (by - 0.5) * 0.34 > lim)
            img[m] = [*G[idx], al]
        r = 20
        nx, ny = x / r, y / r
        q = nx * nx + ny * ny
        nz = np.sqrt(np.clip(1 - q, 0, 1))
        u = ((np.arctan2(nx, nz) - ph) % (2 * np.pi)) / (2 * np.pi)
        g = fbm(u * 7, np.arcsin(np.clip(ny, -1, 1)) * 2.5, 4, 3, 7)
        c = shade(0.62 + nz * 0.32 + (g - 0.5) * 0.55, "gold", by)
        img[q <= 1] = np.concatenate([c, np.full(c.shape[:2] + (1,), 255)], 2)[q <= 1]
        out.append(img)
    return out


def nebula(data, w=600, h=430):
    """Sector clouds on deep ink, dithered onto a short palette."""
    yy, xx = np.mgrid[0:h, 0:w]
    sx, sy = data["chart"]["width"] / w, data["chart"]["height"] / h
    X, Y = xx * sx, yy * sy
    by = BAYER[yy % 4, xx % 4]
    warp = fbm(xx / 60, yy / 60, 3, 5)
    warp2 = fbm(xx / 38 + 40, yy / 38, 5, 5)
    img = np.broadcast_to(INK, (h, w, 3)).copy()
    best, who = np.zeros((h, w)), np.zeros((h, w), int)
    cols = []
    for i, sec in enumerate(data["sectors"]):
        c = sec["color"].lstrip("#")
        cols.append(np.array([int(c[k:k + 2], 16) for k in (0, 2, 4)], float))
        f = np.zeros((h, w))
        for s in sec["systems"]:
            f = np.maximum(f, np.exp(-(((X - s["x"]) / 135) ** 2 + ((Y - s["y"]) / 100) ** 2)))
        m = f > best
        best[m], who[m] = f[m], i
    cols = np.array(cols)
    dens = np.clip(best * 1.15 - 0.12, 0, 1) * np.clip((warp - 0.3) * 2.6, 0, 1.2)
    dust = np.clip((warp2 - 0.52) * 4, 0, 1)
    lv = np.floor(np.clip(dens - dust * 0.35, 0, 1) * 5 + by)
    k = np.array([0, 0.11, 0.2, 0.3, 0.41, 0.53])[np.clip(lv, 0, 5).astype(int)]
    tint = cols[who] * 0.8 + np.array([40, 40, 120]) * 0.35
    img = img * (1 - k[..., None]) + tint * k[..., None]
    base = np.floor(np.clip((warp - 0.42) * 2.4, 0, 1) * 3 + by) / 3
    img += base[..., None] * np.array([5, 7, 20])
    # fade to plain ink at the borders so the chart floats on the page
    e = np.minimum(np.minimum(xx, w - 1 - xx) / 46, np.minimum(yy, h - 1 - yy) / 40).clip(0, 1)
    e = np.floor(e * 6 + by) / 6
    img = INK + (img - INK) * np.clip(e, 0, 1)[..., None]
    star = hash2(xx, yy, 21)
    for lo, c in ((0.9972, (70, 78, 120)), (0.9988, (140, 150, 190)), (0.99965, (236, 236, 255))):
        img[star > lo] = c
    im = Image.fromarray(img.clip(0, 255).astype(np.uint8))
    return im.quantize(96, dither=Image.Dither.NONE)


def main():
    with open(os.path.join(DOCS, "nav.json"), encoding="utf-8") as f:
        data = json.load(f)
    os.makedirs(OUT, exist_ok=True)
    cx, cy = data["core"]["x"], data["core"]["y"]
    for sec in data["sectors"]:
        for s in sec["systems"]:
            d = np.array([cx - s["x"], cy - s["y"]], float)
            light = d / (np.linalg.norm(d) + 1e-6)          # lit from the core star
            seed = zlib.crc32(s["id"].encode()) % 9973
            save_strip([planet_frame(spec_for(s["id"]), f, seed, light) for f in range(FRAMES)],
                       os.path.join(OUT, s["id"] + ".png"))
    save_strip(core_frames(), os.path.join(OUT, "core.png"))
    nebula(data).save(os.path.join(OUT, "nebula.png"), optimize=True)
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print(f"wrote {len(os.listdir(OUT))} sprites, {total / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
