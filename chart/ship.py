#!/usr/bin/env python3
"""
Models the little survey ship in 3D and renders it to a pixel sprite sheet:

  docs/sprites/ship.png   32 headings across; 3 banks (left, level, right) by 4
                          engine frames (2 cruising, 2 burning) down

    python3 chart/ship.py

The ship is a ray-shaped glider: a slim hull, swept wings with a horned brow,
twin thrusters and a ring engine around the tail. It is a cloud of surface points, so every heading
is a true turn of the model under a fixed light, never a rotated picture.
"""

import os

import numpy as np
from PIL import Image

from noise import BAYER
from planets import INK, OUT, R

SIZE, HEADINGS = 40, 32
ELEVATION = np.radians(56)          # how far the camera sits above the deck
LIGHT = np.array([-0.55, -0.5, 0.75])


def model(step=0.32):
    """Surface points in ship space (x forward, y right, z up), as (points, normals, ramp, tone)."""
    ax = np.arange(-16, 16, step)
    x, y, z = np.meshgrid(ax, ax, np.arange(-5, 8, step), indexing="ij")
    ay = np.abs(y)
    parts = []

    def solid(f, ramp, tone=0.0):
        parts.append((f, ramp, tone))

    chord = np.maximum(0.5, 8.6 * np.sqrt(np.clip(1 - (ay / 14.5) ** 1.6, 0, 1)))
    mid = 0.8 - ay * 0.3 - (ay / 12) ** 3 * 2.6
    wing = np.maximum(((x - mid) / chord) ** 2 + ((z + (ay / 12) ** 2 * 1.6) / (2.1 - ay * 0.1)) ** 2 - 1, (ay - 14) / 4)
    solid(wing, "violet")
    solid(np.maximum(wing + 0.02, np.abs(ay - 9.6) / 0.9 - 1), "ember", 0.12)             # wing bands
    solid(np.maximum(wing + 0.02, 1 - (x - mid) / chord / 0.72), "ice", 0.02)               # pale leading edge
    # two horns curl forward from the brow, as on a manta
    solid((np.maximum(np.abs(x - 9.6) - 2.4, 0) ** 2 + (ay - 3.6 + (x - 9) * 0.22) ** 2 + (z + 0.2) ** 2) / 1.15 ** 2 - 1, "violet", 0.06)
    solid((np.maximum(np.abs(x + 5.8) - 1.4, 0) ** 2 + (ay - 6.4) ** 2 + (z - 0.4) ** 2) / 1.9 ** 2 - 1, "slate", 0.05)   # thrusters
    solid(((x + 0.4) / 9.2) ** 2 + (y / 3.7) ** 2 + ((z - 0.7) / 2.8) ** 2 - 1, "violet", 0.1)                             # spine
    solid(((x - 3.6) / 4.4) ** 2 + (y / 2.7) ** 2 + ((z - 2.4) / 2.3) ** 2 - 1, "teal", 0.08)                              # canopy
    solid(np.maximum(np.abs(y) / 0.8 - 1, np.maximum(np.abs(x + 5.6) / 1.6 - 1, np.abs(z - 3.4) / 1.1 - 1)), "gold", 0.1)
    ring = np.hypot(np.hypot(y, z - 0.5) - 3.0, (x + 9.4) * 0.72) / 1.05 - 1
    solid(ring, "gold", 0.04)

    best, who = np.full(x.shape, 9.0), np.full(x.shape, -1)
    for i, (f, _, _) in enumerate(parts):
        m = f <= 0
        who[m], best[m] = i, f[m]                    # later parts sit on top of earlier ones
    solidity = (who >= 0).astype(float)
    soft = solidity
    for a in range(3):                               # blur a little so normals come out smooth
        soft = (np.roll(soft, 1, a) + soft * 2 + np.roll(soft, -1, a)) / 4
        soft = (np.roll(soft, 2, a) + soft * 2 + np.roll(soft, -2, a)) / 4
    grad = -np.stack(np.gradient(soft), -1)
    edge = np.linalg.norm(grad, axis=-1)
    skin = (who >= 0) & (edge > 0.03)
    n = grad[skin] / edge[skin][:, None]
    return np.stack([x, y, z], -1)[skin], n, who[skin], [(r, t) for _, r, t in parts]


def turn(v, heading, bank):
    c, s = np.cos(bank), np.sin(bank)
    x, y, z = v[:, 0], v[:, 1] * c - v[:, 2] * s, v[:, 1] * s + v[:, 2] * c
    c, s = np.cos(heading), np.sin(heading)
    return np.stack([x * c - y * s, x * s + y * c, z], 1)


def project(p):
    """Screen x, screen y (down) and nearness to the camera."""
    return p[:, 0], p[:, 1] * np.sin(ELEVATION) - p[:, 2] * np.cos(ELEVATION), \
        p[:, 1] * np.cos(ELEVATION) + p[:, 2] * np.sin(ELEVATION)


def frame(shape, heading, bank, burn):
    pts, nrm, who, parts = shape
    img = np.zeros((SIZE, SIZE, 4))
    depth = np.full((SIZE, SIZE), -1e9)

    # exhaust first, so the hull can cover it
    length, flick = (3.4, 0) if burn < 2 else (7.0, 1)
    length += 1.4 * (burn % 2)
    for y0, z0, rad, ln in ((0, 0.5, 2.2, length), (6.4, 0.4, 1.4, length * 0.7), (-6.4, 0.4, 1.4, length * 0.7)):
        t = np.linspace(0, 1, 40)
        for off in np.linspace(-1, 1, 9):
            base = -10.4 if rad > 2 else -8.6
            q = np.stack([base - t * ln, y0 + off * rad * (1 - t) ** 0.7, np.full(40, z0)], 1)
            sx, sy, d = project(turn(q, heading, bank))
            ix, iy = np.floor(sx + SIZE / 2).astype(int), np.floor(sy + SIZE / 2).astype(int)
            heat = np.clip(6.9 - (t * 3 + abs(off) * 1.2), 3, 6).astype(int)
            for a, b, k, dd in zip(ix, iy, heat, d):
                if 0 <= a < SIZE and 0 <= b < SIZE and (img[b, a, 3] == 0 or k > img[b, a, 3] - 250):
                    img[b, a] = [*R["teal" if flick else "ember"][k], 249 + k]
                    depth[b, a] = max(depth[b, a], dd)
    flame = img[..., 3] > 0

    sx, sy, d = project(turn(pts, heading, bank))
    n = turn(nrm, heading, bank)
    ix, iy = np.floor(sx + SIZE / 2).astype(int), np.floor(sy + SIZE / 2).astype(int)
    order = np.argsort(d)                            # near points land last
    ix, iy, n, w, d = ix[order], iy[order], n[order], who[order], d[order]
    keep = (ix >= 0) & (ix < SIZE) & (iy >= 0) & (iy < SIZE)
    ix, iy, n, w, d = ix[keep], iy[keep], n[keep], w[keep], d[keep]
    near = np.full((SIZE, SIZE), -1e9)
    np.maximum.at(near, (iy, ix), d)
    front = d > near[iy, ix] - 0.7                   # average the visible skin in each pixel
    acc, cnt = np.zeros((SIZE, SIZE, 3)), np.zeros((SIZE, SIZE))
    np.add.at(acc, (iy[front], ix[front]), n[front])
    np.add.at(cnt, (iy[front], ix[front]), 1)
    part = np.full((SIZE, SIZE), -1)
    part[iy, ix] = w
    on = (cnt > 0) & (near > depth - 0.5)
    norm = acc / (np.linalg.norm(acc, axis=-1, keepdims=True) + 1e-6)
    L = LIGHT / np.linalg.norm(LIGHT)
    lam = np.clip(norm @ L, 0, 1)
    half = L + np.array([0, np.cos(ELEVATION), np.sin(ELEVATION)])
    shine = np.clip(norm @ (half / np.linalg.norm(half)), 0, 1) ** 26
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    by = BAYER[yy % 4, xx % 4]
    for i, (ramp, lift) in enumerate(parts):
        m = on & (part == i)
        tone = 0.24 + 0.58 * lam + lift + shine * (0.5 if ramp in ("teal", "gold") else 0.22)
        idx = np.clip(np.clip(tone, 0, 0.999) * 7 + (by - 0.5) * 0.35, 0, 6).astype(int)
        img[m] = np.concatenate([R[ramp][idx], np.full((SIZE, SIZE, 1), 255.0)], 2)[m]
    img[flame | on, 3] = 255
    body = np.pad(on, 1)
    rim = (body[:-2, 1:-1] | body[2:, 1:-1] | body[1:-1, :-2] | body[1:-1, 2:]) & (img[..., 3] == 0)
    img[rim] = [*INK, 255]
    return img


def main():
    shape = model()
    rows = []
    for bank in (-0.5, 0, 0.5):
        for burn in range(4):
            rows.append(np.concatenate([frame(shape, 2 * np.pi * h / HEADINGS, bank, burn) for h in range(HEADINGS)], 1))
    im = Image.fromarray(np.concatenate(rows, 0).clip(0, 255).astype(np.uint8), "RGBA")
    path = os.path.join(OUT, "ship.png")
    im.quantize(64, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, optimize=True)
    print(f"wrote ship.png, {os.path.getsize(path) / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
