"""Kinetic tin labels. A springy pull tab lifts the lid, exposing the two kitchen questions."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .typeset import ease

INK = "#321539"
LEMON = "#ffe679"
LILAC = "#e1c8ff"
TOMATO = "#cb3824"
CREAM = "#fffbdf"
MINT = "#aaf0ca"
HONEY = "#efbb42"


@lru_cache(maxsize=3)
def backdrop(which):
    # Two-tone radial screen print with a halftone edge.
    base, dark = ((LEMON, "#ffcf55"), (LILAC, "#d6b4fb"), (MINT, "#96e3bd"))[which]
    im = Image.new("RGB", (1080, 1920), base)
    d = ImageDraw.Draw(im)
    for j in range(19):
        a = (j + 0.32) * math.tau / 19
        rays = [(510, 995)]
        for angle in (a, a + 0.12):
            rays.append((510 + 1360 * math.cos(angle), 995 + 1360 * math.sin(angle)))
        d.polygon(rays, fill=dark)
    for y in range(0, 1920, 26):
        for x in range((y // 26 % 2) * 13, 1080, 26):
            r = int(max(abs(y - 870) / 173 - 3.0, abs(x - 510) / 88 - 4.0))
            if r > 0:
                d.ellipse((x - r, y - r, x + r, y + r), fill=HONEY if not which else dark)
    return im


def spark(d, x, y, r, u):
    reach = r * (0.89 + 0.115 * math.cos(5 * u + x))
    shape = [
        (x + reach * a, y + reach * b)
        for a, b in (
            (0, -1.2),
            (0.18, -0.26),
            (1, 0),
            (0.18, 0.26),
            (0, 1.2),
            (-0.18, 0.26),
            (-1, 0),
            (-0.18, -0.26),
        )
    ]
    d.polygon(shape, fill=CREAM, outline=INK, width=5)


def settle(t):
    """Approach a stop, then dissipate the small rebound."""
    return 126 * (1 - ease(t / 0.34)) + 16 * math.exp(-4.3 * t) * math.cos(20 * t)


def lid(d, x, y, w, u, lift=0):
    # Parallel bands and fine concentric rings on the scored top.
    for inset, ink, line in (
        (0, INK, 0),
        (7, CREAM, 0),
        (14, INK, 0),
        (19, HONEY, 0),
        (31, CREAM, 4),
        (53, INK, 3),
        (78, LEMON, 4),
    ):
        h = (w - inset) * 0.25
        shape = (x - w + inset, y - h, x + w - inset, y + h)
        if line:
            d.ellipse(shape, outline=ink, width=line)
        else:
            d.ellipse(shape, fill=ink)
    pivot = x - 19
    d.ellipse((pivot - 19, y - 13, pivot + 19, y + 13), fill=LEMON, outline=INK, width=5)
    angle = 0.26 + 0.32 * math.sin(u * 7) + 0.16 * lift
    xx = pivot + 95 * math.cos(angle)
    yy = y - 35 * math.sin(angle) - 17 * lift
    for thickness, ink in [(33, INK), (21, CREAM)]:
        d.line((pivot, y, xx, yy), fill=ink, width=thickness)
    d.ellipse((xx - 50, yy - 27, xx + 50, yy + 27), fill=CREAM, outline=INK, width=6)
    d.ellipse((xx - 30, yy - 13, xx + 30, yy + 13), fill=HONEY, outline=INK, width=5)


@lru_cache(maxsize=2)
def portrait_mask():
    mask = Image.new("L", (736, 454))
    ImageDraw.Draw(mask).ellipse((0, 0, 735, 453), fill=255)
    return mask.resize((368, 227), Image.Resampling.LANCZOS)


def can(im, d, x, y, paper, u, content=None, inset=None):
    # y is the center of the top rim. Draw artwork and highlights in cylinder order.
    w = 239
    lower = y + 382
    d.ellipse((x - w - 38, lower + 28, x + w + 70, lower + 103), fill=INK)
    d.ellipse((x - w - 5, lower - 52, x + w + 5, lower + 71), fill=CREAM, outline=INK, width=8)
    d.ellipse((x - w, lower - 54, x + w, lower + 52), fill=paper, outline=INK, width=7)
    d.rectangle((x - w, y, x + w, lower), fill=paper)
    for sign in (-1, 1):
        edge = w * sign
        d.line((x + edge, y, x + edge, lower), fill=INK, width=8)
        for i, ink in ((20, CREAM), (31, INK), (40, CREAM)):
            side = x + edge - i * sign
            d.line((side, y + 19, side, lower + i // 2), fill=ink, width=4)
    for m in (y + 39, lower - 55):
        for offset, ink, thickness in ((0, INK, 7), (10, CREAM, 4)):
            d.arc((x - w, m - 62 + offset, x + w, m + 52 + offset), start=0, end=180, fill=ink, width=thickness)
    if inset:
        for j, color in [(16, INK), (10, CREAM)]:
            d.ellipse((x - 184 - j, y + 100 - j, x + 184 + j, y + 327 + j), fill=color)
        im.paste(inset, (x - 184, y + 100), portrait_mask())
    elif content is not None:
        d.ellipse((x - 178, y + 94, x + 178, y + 342), fill=CREAM, outline=INK, width=7)
        im.paste(content, (x - content.width // 2, y + 215 - content.height // 2), content)
    lid(d, x, y, w + 5, u)


def burst(d, x, y, u):
    """Small accent marks arrive at the two sides of the can."""
    for sign in (-1, 1):
        for j in (-1, 0, 1):
            r = 31 + 12 * math.sin(5 * u + j)
            ax = x + sign * 309
            ay = y + j * 82
            d.line((ax, ay, ax + sign * r * 1.6, ay + 36 * j), fill=INK, width=10)
        spark(d, x + sign * 343, y + sign * 205, 51, u)


def reveal(d, x, y, u):
    """A scored lid opens in perspective, with a tab outside the center of rotation."""
    openness = ease((u - 0.17) / 0.73)
    d.ellipse((x - 300, y - 236, x + 309, y + 258), fill=INK)
    for inset, color in ((0, INK), (7, CREAM), (15, HONEY), (24, INK), (31, LEMON), (48, INK)):
        d.ellipse((x - 298 + inset, y - 231 + inset, x + 298 - inset, y + 231 - inset), fill=color)
    # Foil rolls toward the back and rests beyond the opening.
    yy = y - round(241 * openness)
    high = round(219 - 150 * openness)
    d.ellipse((x - 288, yy - high, x + 288, yy + high), fill=HONEY, outline=INK, width=7)
    for inset, color in [(16, CREAM), (23, INK), (42, LEMON)]:
        d.ellipse(
            (x - 288 + inset, yy - high + inset // 3, x + 288 - inset, yy + high - inset // 3),
            outline=color,
            width=5,
        )
    ring = yy + round(39 * (1 - openness))
    d.ellipse((x - 59, ring - 31, x + 59, ring + 31), fill=CREAM, outline=INK, width=7)
    d.ellipse((x - 39, ring - 14, x + 39, ring + 14), fill=HONEY, outline=INK, width=5)
    if 0.8 < u < 1.3:
        for j in range(7):
            theta = math.pi * j / 6
            r = 334 + (u - 0.8) * 119
            a, b = x + r * math.cos(theta), y + 0.76 * r * math.sin(theta)
            d.line(
                (a, b, a + 42 * math.cos(theta), b + 37 * math.sin(theta)),
                fill=INK,
                width=max(1, int(20 * (1.3 - u))),
            )


def clear():
    backdrop.cache_clear()
    portrait_mask.cache_clear()
