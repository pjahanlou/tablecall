"""Original tabletop art for Studio. Ink, enamel and a pair of utensils timed to the score."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .typeset import ease

CLOTH = "#134f43"
SHADE = "#0a3832"
INK = "#052b28"
BUTTER = "#ffdd74"
CORAL = "#ff946e"
PAPER = "#fff9e7"


@lru_cache(maxsize=1)
def placemat():
    sheet = Image.new("RGB", (1080, 1920), CLOTH)
    d = ImageDraw.Draw(sheet)
    for side in (0, 1):

        def x(i):
            return (1079 - i) if side else i

        for a, b, col in [(0, 16, SHADE), (20, 22, "#91b696"), (30, 35, "#b7d5ae"), (43, 46, "#b7d5ae")]:
            d.line([(x(a), 0), (x(a), 1920)], fill=col, width=b - a + 1)
        for j in range(-1, 18):
            y = j * 114
            d.line([(x(58), y), (x(81), y + 56), (x(58), y + 114)], fill="#23705b", width=4)
            d.ellipse((x(63) - 4, y + 52, x(63) + 4, y + 60), fill="#549179")
    for i in range(0, 1080, 52):
        for j in (60, 1850):
            d.line((i, j, i + 35, j), fill="#8bb298", width=5)
    return sheet


@lru_cache(maxsize=1)
def plate():
    # Draw the decorative glaze at twice output resolution for a crisp printed rim.
    x0 = 352
    im = Image.new("RGBA", (x0 * 4, x0 * 4))
    d = ImageDraw.Draw(im)

    def xy(x, y):
        return round((x0 + x) * 2), round((x0 + y) * 2)

    def circle(r, fill, col=None, w=1, y=0):
        d.ellipse((*xy(-r, -r + y), *xy(r, r + y)), fill=fill, outline=col, width=2 * w)

    circle(344, INK, y=7)
    circle(337, "#c39869", INK, 4, y=3)
    circle(337, PAPER, INK, 5, y=-5)
    circle(320, None, "#be462a", 5, y=-5)
    circle(309, None, "#be462a", 2, y=-5)
    for i in range(24):
        a = math.tau * i / 24

        def pt(ra, da):
            return xy(ra * math.cos(a + da), ra * math.sin(a + da) - 5)

        d.polygon(
            [pt(292, 0), pt(281, 0.023), pt(271, 0), pt(281, -0.023)], fill="#c04124" if i % 3 == 0 else "#2b7356"
        )
        for sign in (1, -1):
            d.polygon(
                [pt(291, sign * 0.078), pt(288, sign * 0.045), pt(280, sign * 0.033), pt(280, sign * 0.064)],
                fill="#2b7356",
            )
        cx, cy = pt(286, 0.131)
        d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill="#cc8524")
    circle(261, "#e4c99f", INK, 3, y=-5)
    circle(248, "#ffefd0", "#e9d5ae", 2, y=0)
    d.arc((*xy(-254, -259), *xy(254, 249)), start=18, end=155, fill="white", width=9)
    return im.resize((704, 704), Image.Resampling.LANCZOS)


@lru_cache(maxsize=1)
def mask():
    tile = Image.new("L", (994, 994))
    ImageDraw.Draw(tile).ellipse((0, 0, 993, 993), fill=255)
    return tile.resize((497, 497), Image.Resampling.LANCZOS)


def setting(im, d, y, phase, photo=None):
    # Plate position is fixed while the fork and spoon settle. The illustration is a static cut.
    im.paste(placemat())
    cx = 510
    for fork, side in ((True, -1), (False, 1)):
        delay = 0 if fork else 0.12
        q = (phase - delay) / 0.36
        travel = 1 - ease(q)
        x = cx + side * round(401 + travel * 246)
        top = round(y - 206 + 57 * travel)
        for offset, fill, w in ((9, INK, 5), (0, "#efc367", 5)):
            yy = top + offset
            d.rounded_rectangle((x - 12, yy + 102, x + 12, yy + 446), 12, fill=fill, outline=INK, width=w)
            d.rounded_rectangle((x - 20, yy + 284, x + 20, yy + 453), 18, fill=fill, outline=INK, width=w)
            if fork:
                d.rounded_rectangle((x - 37, yy + 60, x + 37, yy + 139), 30, fill=fill, outline=INK, width=w)
                for i in (-27, -9, 9, 27):
                    d.rounded_rectangle(
                        (x + i - 8, yy - 3, x + i + 8, yy + 99), 7, fill=fill, outline=INK, width=4
                    )
                d.rectangle((x - 32, yy + 89, x + 32, yy + 112), fill=fill)
            else:
                d.ellipse((x - 48, yy - 19, x + 48, yy + 147), fill=fill, outline=INK, width=w)
                d.ellipse((x - 33, yy + 4, x + 33, yy + 122), fill="#e2a85b", outline=INK, width=3)
        d.line((x - 9, top + 310, x - 9, top + 415), fill=PAPER, width=4)
        if fork:
            d.arc((x - 24, top + 76, x + 24, top + 124), start=120, end=168, fill=PAPER, width=6)
        else:
            d.arc((x - 25, top + 12, x + 25, top + 113), start=159, end=246, fill=PAPER, width=7)
    im.paste(plate(), (cx - 352, y - 352), plate())
    if photo is not None:
        im.paste(photo, (cx - 248, y - 248), mask())


def lens(d, cy, u):
    # Sweep the inspection ring over the still without simulating extra image detail.
    x = round(430 + 175 * ease((u - 0.17) / 2.45))
    y = round(cy - 55 + 82 * math.sin(u * 1.4))
    d.line((x + 70, y + 70, x + 207, y + 207), fill=INK, width=60)
    d.line((x + 74, y + 74, x + 205, y + 205), fill=CORAL, width=40)
    d.line((x + 168, y + 154, x + 189, y + 175), fill=PAPER, width=7)
    d.ellipse((x - 132, y - 132, x + 132, y + 132), outline=INK, width=36)
    d.ellipse((x - 124, y - 124, x + 124, y + 124), outline=BUTTER, width=20)
    d.arc((x - 87, y - 87, x + 87, y + 87), start=197, end=245, fill=PAPER, width=9)


def clear():
    placemat.cache_clear()
    plate.cache_clear()
    mask.cache_clear()
