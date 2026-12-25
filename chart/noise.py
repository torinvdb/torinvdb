"""Deterministic noise and ordered dithering for the pixel planets and nebula."""

import numpy as np


BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0 + 1 / 32


def hash2(x, y, s=0):
    """Deterministic noise in [0, 1) for integer arrays."""
    n = (np.asarray(x, np.int64) * 374761393 + np.asarray(y, np.int64) * 668265263 + s * 974634777) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65536.0


def vnoise(x, y, s=0, wrap=0):
    """Smooth value noise. wrap makes x periodic."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    w = (lambda v: v % wrap) if wrap else (lambda v: v)
    a, b = hash2(w(xi), yi, s), hash2(w(xi + 1), yi, s)
    c, d = hash2(w(xi), yi + 1, s), hash2(w(xi + 1), yi + 1, s)
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy


def fbm(x, y, s=0, octaves=4, wrap=0):
    out, amp, tot = 0, 1.0, 0
    for o in range(octaves):
        out = out + vnoise(np.asarray(x) * 2 ** o, np.asarray(y) * 2 ** o, s + o * 17, wrap * 2 ** o) * amp
        tot += amp
        amp *= 0.5
    return out / tot
