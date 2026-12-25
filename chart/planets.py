#!/usr/bin/env python3
"""
Paints the star chart's sprites from docs/nav.json, all in code:

  docs/sprites/<system id>.png   a 48-frame strip of that project's planet turning
  docs/sprites/night-<n>.png     48 frames of night falling as a planet of radius n circles its star
  docs/sprites/sizes.json        planet radii, so the charts can place names and nights
  docs/sprites/glow-<id>.png     the light a sector star throws on its system
  docs/sprites/core.png          the star in the middle
  docs/sprites/star-<id>.png     the star each sector turns around
  docs/sprites/galaxy.png        the spiral behind the chart, one arm per sector

    python3 chart/planets.py      # the ship has its own model in chart/ship.py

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
SIZE, FRAMES = 80, 48          # one sprite pixel is 1.5 chart units for everything in front of the spiral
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
    "gpt4o": dict(kind="bands", base="ember", alt="rose", r=26, storm=True),
    "operator": dict(kind="city", base="night", alt="ember", r=20),
    "deepresearch": dict(kind="land", base="rose", alt="sand", r=23, clouds=0.5),
    "o3mini": dict(kind="lava", base="slate", alt="ember", r=15, moon="sand"),
    "redteaming": dict(kind="bands", base="sand", alt="ember", r=19, ring="sand"),
    "ethics": dict(kind="split", base="ember", alt="ice", r=19),
    "finosgov": dict(kind="bands", base="gold", alt="sand", r=20, ring="gold"),
    "training": dict(kind="land", base="violet", alt="gold", r=20, clouds=0.5),
    "runtime": dict(kind="city", base="teal", alt="gold", r=25, orbit="teal"),
    "dynastai": dict(kind="crystal", base="teal", alt="teal", r=20),
    "argotm": dict(kind="bands", base="violet", alt="ember", r=26, storm=True),
    "argorce": dict(kind="shatter", base="violet", alt="ember", r=20),
    "envoy": dict(kind="land", base="sky", alt="ice", r=20, ring="ice"),
    "eks": dict(kind="tiles", base="sky", alt="gold", r=20),
    "spiffe": dict(kind="land", base="sky", alt="moss", r=24, clouds=0.55, orbit="sky"),
    "nist": dict(kind="ice", base="night", alt="ice", r=18, moon="ice"),
}


def spec_for(pid):
    if pid in PLANETS:
        return PLANETS[pid]
    h = zlib.crc32(pid.encode())
    kinds, ramps = ("bands", "land", "crater", "lava", "ice", "tiles"), sorted(set(R) - {"night"})
    return dict(kind=kinds[h % 6], base=ramps[h // 7 % len(ramps)], alt=ramps[h // 97 % len(ramps)], r=15 + h % 6)


def surface(kind, lon, lat, seed, a):
    """Albedo on a turning sphere at spin angle a. Returns (tone offset, mask for the
    second ramp, mask for parts that give off light). Anything driven by a runs a whole
    number of cycles per turn, so every strip loops cleanly."""
    u = lon / (2 * np.pi)                       # 0..1, periodic
    none = np.zeros(lon.shape, bool)
    if kind == "bands":
        u = u + 0.035 * np.sin(a + lat * 5)     # the bands slide against each other
        w = fbm(u * 6, lat * 3, seed, 3, 6) - 0.5
        v = np.sin((lat + w * 0.5) * 7.5)
        fine = vnoise(u * 12, lat * 18, seed + 3, 12) - 0.5
        return v * 0.13 + fine * 0.17, v > 0.45, none
    if kind == "land":
        n = fbm(u * 5, lat * 1.7 + 9, seed, 4, 5)
        land = n > 0.54
        surf = np.abs(n - (0.505 + 0.012 * np.sin(a * 3))) < 0.012          # breakers on the coast
        return np.where(land, (n - 0.54) * 1.4 + 0.04, surf * 0.24 - 0.05), land, none
    if kind == "crater":
        t = (fbm(u * 6, lat * 2 + 4, seed, 3, 6) - 0.5) * 0.35
        for i in range(18):
            p, b = hash2(i, 1, seed) * 2 * np.pi, (hash2(i, 2, seed) - 0.5) * 2.2
            rad = 0.13 + hash2(i, 3, seed) * 0.22
            dl = np.angle(np.exp(1j * (lon - p))) * np.cos(lat)
            d = np.hypot(dl, lat - b) / rad
            t = np.where(d < 0.8, -0.2, np.where(d < 1.12, 0.14 * np.sign(-(dl + lat - b)) + 0.02, t))
        return t, none, none
    if kind == "lava":
        n = np.abs(fbm(u * 7, lat * 2.3 + 2, seed, 3, 7) - 0.5)
        beat = 0.026 + 0.016 * np.sin(a * 2 + fbm(u * 3, lat, seed + 7, 2, 3) * 9)      # cracks swell and cool
        return (n - 0.12) * 0.8, n < beat * 1.8, n < beat
    if kind == "ice":
        n = fbm(u * 6, lat * 2 + 5, seed, 4, 6)
        cap = np.abs(lat) + (n - 0.5) * 0.9 > 0.72
        wave = 0.62 + 0.1 * np.sin(lon * 5 + a * 3)
        return np.where(cap, 0.1, (n - 0.5) * 0.7), cap, np.abs(-lat - wave) < 0.05     # aurora
    if kind == "city":
        gx, gy = np.floor(u * 30) % 30, np.floor((lat + 1.6) * 8)
        n = fbm(u * 5, lat * 2 + 3, seed, 3, 5)
        blink = np.sin(a * (1 + np.floor(hash2(gx, gy, seed + 1) * 4)) + hash2(gx, gy, seed + 2) * 6.3) > -0.75
        return (n - 0.5) * 0.5, none, (hash2(gx, gy, seed) > 0.5) & (n > 0.46) & blink
    if kind == "tiles":
        gx, gy = np.floor(u * 16) % 16, np.floor((lat + 1.6) * 5)
        fx, fy = u * 16 - np.floor(u * 16), (lat + 1.6) * 5 - gy
        h = hash2(gx, gy, seed)
        seam = (fx < 0.12) | (fy < 0.16)
        work = np.sin(a * 2 + h * 40) > 0.72                                             # containers light up in turn
        return np.where(seam, -0.24, (h - 0.5) * 0.22), (h > 0.78) & ~seam, work & ~seam & (h < 0.4)
    if kind == "crystal":
        gy = np.floor((lat + 1.6) * 2.6)
        gx = np.floor(u * 10 + gy * 0.5) % 10
        h = hash2(gx, gy, seed)
        return (h - 0.5) * 0.55 + 0.5 * (np.sin(a * 2 + h * 30) > 0.9), none, none       # facets catch the light
    if kind == "split":
        side = np.sin(lon + np.sin(lat * 5 + a) * 0.3) > 0
        n = fbm(u * 6, lat * 2, seed, 3, 6) - 0.5
        return n * 0.3 + np.where(side, 0.12, -0.12), side, none
    n = fbm(u * 6, lat * 2.4, seed, 3, 6)        # shatter
    return (n - 0.5) * 0.6, none, np.abs(n - 0.5) < 0.018 + 0.012 * np.sin(a * 2)


def shade(tone, name, by):
    r = R[name]
    v = np.clip(tone, 0, 0.999) * len(r) + (by - 0.5) * 0.55
    return r[np.clip(v.astype(int), 0, len(r) - 1)]


def night(r, notch):
    """Shadow and rim light for a planet of radius r, one frame per step round its star.
    Kept apart from the planet strips so day and night can follow the orbit."""
    S = SIZE
    yy, xx = np.mgrid[0:S, 0:S]
    by = BAYER[yy % 4, xx % 4]
    nx, ny = (xx + 0.5 - S / 2) / r, (yy + 0.5 - S / 2) / r
    q = nx * nx + ny * ny
    m = q <= 1
    if notch:
        m &= ~blown(nx, ny, q)
    nz = np.sqrt(np.clip(1 - q, 0, 1))
    out = []
    for f in range(FRAMES):
        b = 2 * np.pi * f / FRAMES                       # the star lies back along the orbit radius
        L = np.array([-np.cos(b), -np.sin(b) * 0.88, 0.42])
        L /= np.linalg.norm(L)
        lam = nx * L[0] + ny * L[1] + nz * L[2]
        img = np.zeros((S, S, 4))
        lv = np.clip(np.floor((0.5 - lam) * 5.2 + by), 0, 4).astype(int)
        img[m] = np.concatenate([np.broadcast_to(INK * 0.8, (S, S, 3)), np.array([0, 60, 112, 158, 188.0])[lv][..., None]], 2)[m]
        rim = m & (q > (1 - 1.5 / r) ** 2) & (lam > 0.42)
        img[rim] = [255, 246, 214, 130]
        hot = m & (lam > 0.93 + by * 0.06)
        img[hot] = [255, 250, 230, 84]
        out.append(img)
    return out


def blown(nx, ny, q):
    """The wedge missing from a shattered planet."""
    return (np.abs(np.arctan2(ny + 0.1, nx + 0.1) + 0.7) < 0.55 + 0.12 * np.sign(np.sin(q * 26))) & (q > 0.12)


def planet_frame(sp, f, seed):
    S = SIZE
    img = np.zeros((S, S, 4))
    yy, xx = np.mgrid[0:S, 0:S]
    by = BAYER[yy % 4, xx % 4]
    x, y = xx + 0.5 - S / 2, yy + 0.5 - S / 2
    r, a = sp["r"], 2 * np.pi * f / FRAMES
    L = np.array([-0.35, -0.45, 0.82])                   # a soft, near-frontal light; night() adds the hard one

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
            grit = (np.arctan2(rv, ru) / (2 * np.pi) * 48 - f).astype(int) % 48     # the ring turns too
            t = 0.42 + 0.3 * hash2((rd * 18).astype(int), 0, seed) + 0.22 * hash2(grit, (rd * 18).astype(int), seed)
            shadow = (ru * -L[0] + rv * tilt * -L[1] > 0) & (np.abs(ru * L[1] - rv * tilt * L[0]) < r * 0.85)
            put(m, shade(np.where(shadow, t - 0.35, t), sp["ring"], by))
        if "orbit" in sp:
            m = side & (np.abs(rd - 1.42) < 0.05)
            put(m, R[sp["orbit"]][4])
            for k in range(2):
                b = a + np.pi * k
                px, py = 1.42 * r * np.cos(b), 1.42 * r * np.sin(b) * tilt
                if (np.sin(b) > 0) == front:
                    ball(px * co - py * si, px * si + py * co, 3.2, "gold")
        if "moon" in sp:
            px, py = 1.62 * r * np.cos(a), 1.62 * r * np.sin(a) * tilt
            if (np.sin(a) > 0) == front:
                ball(px * co - py * si, px * si + py * co, 4.2, sp["moon"])

    ring(False)
    nx, ny = x / r, y / r
    q = nx * nx + ny * ny
    m = q <= 1.0
    nz = np.sqrt(np.clip(1 - q, 0, 1))
    ct, st = np.cos(0.35), np.sin(0.35)
    px, py = nx * ct - ny * st, nx * st + ny * ct
    lat, lon = np.arcsin(np.clip(py, -1, 1)), (np.arctan2(px, nz) - a) % (2 * np.pi)
    off, mask, hot = surface(sp["kind"], lon, lat, seed, a)
    lam = nx * L[0] + ny * L[1] + nz * L[2]
    tone = 0.34 + 0.42 * np.clip(lam, 0, 1) + off * 1.05
    c = shade(tone, sp["base"], by)
    c[mask] = shade(tone + 0.05, sp["alt"], by)[mask]
    if hot.any():        # these glow, brighter on the dark side
        bright = R[sp["alt"]][np.full(lam.shape, 5)]
        c[hot] = bright[hot]
    if sp.get("storm"):
        sx, sy = np.angle(np.exp(1j * (lon - 2.2))), (lat - 0.35) * 1.8
        d = np.hypot(sx, sy)
        swirl = np.sin(np.arctan2(sy, sx) * 2 + d * 14 - a * 3)       # arms wind into the eye
        eye = d < 0.44
        c[eye] = shade(tone + 0.12 + 0.16 * swirl, sp["alt"], by)[eye]
    if "clouds" in sp:
        # weather drifts round twice for every turn of the ground, and throws a shadow
        cu = (lon - a) / (2 * np.pi) * 4
        n = fbm(cu, lat * 3 + 20, seed + 9, 4, 4)
        sh = fbm(cu + 0.09, lat * 3 + 19.9, seed + 9, 4, 4) > 1.06 - sp["clouds"]
        c[sh] = c[sh] * 0.68
        cl = n > 1.06 - sp["clouds"]
        c[cl] = shade(tone + 0.2, "ice", by)[cl]
    if sp["kind"] == "shatter":
        # a wedge has blown out; the core glows and the pieces drift
        ang = np.arctan2(ny + 0.1, nx + 0.1)
        jag = 0.55 + 0.12 * np.sign(np.sin(q * 26))
        gone = m & blown(nx, ny, q)
        inner = m & (np.abs(ang + 0.7) < jag + 0.16) & (q > 0.08) & ~gone
        c[inner] = R["ember"][np.where(q[inner] > 0.5, 3, 5)]
        put(m & ~gone, c)
        for i in range(9):
            b = -0.7 + (hash2(i, 1, 5) - 0.5) * 1.1 + 0.09 * np.sin(a + i * 2)
            d = r * (0.75 + hash2(i, 2, 5) * 0.72) + np.sin(a + i) * 1.8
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


def star_frames(size, r, name, reach, seed=3):
    """A burning star: churning surface, turning corona and the odd flare."""
    yy, xx = np.mgrid[0:size, 0:size]
    x, y = xx + 0.5 - size / 2, yy + 0.5 - size / 2
    d, by = np.hypot(x, y), BAYER[yy % 4, xx % 4]
    ang = np.arctan2(y, x) / (2 * np.pi)
    G = R[name]
    out = []
    for f in range(FRAMES):
        img = np.zeros((size, size, 4))
        ph, s = 2 * np.pi * f / FRAMES, f / FRAMES
        # two noise rings turn against each other, so the corona loops without a seam
        n = vnoise((ang + s / 3) * 12, d * 0, seed, 12) * 0.5 + vnoise((ang - s / 3) * 9, d * 0, seed + 5, 9) * 0.5
        flare = np.clip(np.cos((ang - 0.12) * 2 * np.pi) * 6 - 5, 0, 1) * np.clip(np.sin(ph), 0, 1) \
            + np.clip(np.cos((ang - 0.61) * 2 * np.pi) * 7 - 6, 0, 1) * np.clip(-np.sin(ph), 0, 1)
        edge = r + reach * (0.3 + n * 0.62 + flare * 0.22)
        v = np.clip((edge - d) / (reach * 0.55), 0, 1)
        for lim, idx in ((0.1, 2), (0.42, 3), (0.75, 4)):
            img[(d < edge) & (v + (by - 0.5) * 0.34 > lim)] = [*G[idx], 255]
        nx, ny = x / r, y / r
        q = nx * nx + ny * ny
        nz = np.sqrt(np.clip(1 - q, 0, 1))
        u = ((np.arctan2(nx, nz) - ph) % (2 * np.pi)) / (2 * np.pi)
        lat = np.arcsin(np.clip(ny, -1, 1))
        g = fbm(u * 7 + 0.35 * np.sin(ph + lat * 4), lat * 2.5, seed + 1, 3, 7)
        c = shade(0.62 + nz * 0.3 + (g - 0.5) * 0.6, name, by)
        spot = fbm(u * 5, lat * 2 + 3, seed + 2, 2, 5) > 0.72
        c[spot] = shade(0.5 + nz * 0.15, name, by)[spot]
        img[q <= 1] = np.concatenate([c, np.full(c.shape[:2] + (1,), 255)], 2)[q <= 1]
        out.append(img)
    return out


def glow(colour, n=160):
    """Dithered light around a sector star, brightest close in."""
    yy, xx = np.mgrid[0:n, 0:n]
    d = np.hypot(xx + 0.5 - n / 2, yy + 0.5 - n / 2) / (n / 2)
    lv = np.clip(np.floor(np.clip(1 - d, 0, 1) ** 1.7 * 6 + BAYER[yy % 4, xx % 4]), 0, 6)
    rgb = np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], float)
    img = np.dstack([np.broadcast_to(rgb, (n, n, 3)), np.where(d < 1, lv * 11, 0)])
    return Image.fromarray(img.astype(np.uint8), "RGBA")


def galaxy(data, n=704):
    """A spiral seen face on. Each arm winds out through one sector and takes its
    colour. The chart tilts and turns this image at the same rate as the sectors."""
    yy, xx = np.mgrid[0:n, 0:n]
    x, y = (xx + 0.5) / n * 2 - 1, (yy + 0.5) / n * 2 - 1
    d, th = np.hypot(x, y), np.arctan2(y, x)
    by = BAYER[yy % 4, xx % 4]
    k = len(data["sectors"])
    where = data["chart"]["radius"] / 704                                       # sector orbit as a share of the image
    wx, wy = fbm(xx / 70, yy / 70, 3, 4) - 0.5, fbm(xx / 70 + 30, yy / 70, 4, 4) - 0.5
    phase = th + np.pi / 2 - 1.5 * np.log(np.maximum(d, 0.03) / where) + wx * 1.3
    arm = np.cos(phase * k) * 0.5 + 0.5
    who = np.round(phase / (2 * np.pi / k)).astype(int) % k
    # gas pulled into threads: ridged noise, stretched along the arms and bent by the same warp
    u, v = xx / 34 + wx * 3.2, yy / 34 + wy * 3.2
    gas = 1 - np.abs(fbm(u, v, 5, 5) - 0.5) * 3.4
    veil = fbm(u * 0.5 + 9, v * 0.5, 8, 4)
    body = np.clip(np.exp(-((d - where * 0.9) / 0.36) ** 2), 0, 1)
    dens = arm ** 1.7 * body * (0.24 + 0.56 * np.clip(gas, 0, 1) ** 2 + 0.75 * np.clip(veil - 0.32, 0, 1))
    dens += body * 0.2 * veil + 0.62 * np.exp(-(d / 0.17) ** 2)
    lane = np.clip(np.cos(phase * k + 1.15), 0, 1) ** 6 * np.clip(gas, 0, 1)      # dust along the inside of each arm
    dens = np.clip(dens * (1 - 0.6 * lane * body), 0, 1) * np.clip((1 - d) * 4, 0, 1)
    lv = np.clip(np.floor(dens * 11 + by), 0, 9).astype(int)
    a = np.array([0, 0.07, 0.13, 0.2, 0.28, 0.37, 0.47, 0.57, 0.68, 0.8])[lv][..., None]
    cols = np.array([[int(s["color"][i:i + 2], 16) for i in (1, 3, 5)] for s in data["sectors"]], float)
    # thin gas is violet, thick gas takes the sector colour, the brightest threads pale out
    mix = np.clip(np.floor(dens * 6 + by) / 4, 0, 1)[..., None]
    pale = np.clip(np.floor((dens - 0.55) * 8 + by) / 4, 0, 0.6)[..., None]
    tint = np.array([74, 58, 158.0]) * (1 - mix) + cols[who] * 0.92 * mix
    tint = tint * (1 - pale) + np.array([255, 240, 226.0]) * pale
    heart = np.clip(np.floor(np.clip(1.2 - d / 0.22, 0, 1) * 5 + by) / 5, 0, 1)[..., None]
    tint = tint * (1 - heart) + np.array([255, 190, 104.0]) * 0.9 * heart
    img = INK * (1 - a) + tint * a
    # a belt of rock around the core
    belt = np.abs(d - 148 / 704 + wx * 0.012) / 0.011
    rock = (belt < 1) & (hash2(xx // 2, yy // 2, 31) > 0.62 + belt * 0.3)
    img[rock] = np.array([[92, 74, 92], [150, 116, 104], [214, 172, 128.0]])[(hash2(xx // 2, yy, 32) * 3).astype(int)][rock]
    star = hash2(xx, yy, 21) - 0.02 * arm ** 2 * body * np.clip(veil, 0, 1)
    twin = cols[who] * 0.35 + np.array([255, 250, 240.0]) * 0.65
    for lo, c in ((0.9945, np.array([92, 98, 150.0])), (0.9975, np.array([168, 176, 214.0])), (0.9991, None)):
        hit = (star < 1 - lo) & (d < 0.97)
        img[hit] = twin[hit] if c is None else c
    alpha = np.where((lv > 0) | (star < 0.0055) | rock, 255, 0)
    alpha[d >= 1] = 0
    im = Image.fromarray(np.dstack([img, alpha]).clip(0, 255).astype(np.uint8), "RGBA")
    return im.quantize(160, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)


def main():
    with open(os.path.join(DOCS, "nav.json"), encoding="utf-8") as f:
        data = json.load(f)
    os.makedirs(OUT, exist_ok=True)
    for old in os.listdir(OUT):
        if old != "ship.png":                                # chart/ship.py owns that one
            os.remove(os.path.join(OUT, old))
    sizes, nights = {}, {}
    for sec in data["sectors"]:
        glow(sec["color"]).save(os.path.join(OUT, f"glow-{sec['id']}.png"), optimize=True)
        save_strip(star_frames(88, 21, sec["star"], 21, zlib.crc32(sec["id"].encode()) % 97),
                   os.path.join(OUT, f"star-{sec['id']}.png"))
        for s in sec["systems"]:
            seed, spec = zlib.crc32(s["id"].encode()) % 9973, spec_for(s["id"])
            key = f"{spec['r']}{'b' if spec['kind'] == 'shatter' else ''}"
            sizes[s["id"]] = {"r": spec["r"], "night": key}
            nights[key] = (spec["r"], spec["kind"] == "shatter")
            save_strip([planet_frame(spec, f, seed) for f in range(FRAMES)],
                       os.path.join(OUT, s["id"] + ".png"))
    for key, args in nights.items():
        save_strip(night(*args), os.path.join(OUT, f"night-{key}.png"))
    with open(os.path.join(OUT, "sizes.json"), "w", encoding="utf-8") as f:
        json.dump(sizes, f, indent=1)
    save_strip(star_frames(152, 37, "gold", 30), os.path.join(OUT, "core.png"))
    galaxy(data).save(os.path.join(OUT, "galaxy.png"), optimize=True)
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print(f"wrote {len(os.listdir(OUT))} sprites, {total / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
