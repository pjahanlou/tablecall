"""Text is fitted before encoding. Local OFL fonts only."""

import io
from functools import lru_cache

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from tablecall.store import ROOT


@lru_cache(maxsize=4)
def ttf(face):
    family = "fraunces" if face in ("serif", "italic") else "dm-sans"
    suffix = "full" if family == "fraunces" else "wght"
    style = "italic" if face == "italic" else "normal"
    path = (
        ROOT
        / "web"
        / "node_modules"
        / "@fontsource-variable"
        / family
        / "files"
        / f"{family}-latin-{suffix}-{style}.woff2"
    )
    f = TTFont(path)
    f.flavor = None
    b = io.BytesIO()
    f.save(b)
    return b.getvalue()


@lru_cache(maxsize=90)
def font(face, size):
    if face == "mono":
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", size)
    f = ImageFont.truetype(io.BytesIO(ttf(face)), size)
    weights = {"serif": 668, "italic": 622, "bold": 830, "sans": 610}
    axes = {b"Weight": weights[face], b"Optical Size": 52, b"Softness": 45}
    f.set_variation_by_axes([axes.get(a["name"], a["default"]) for a in f.get_variation_axes()])
    return f


@lru_cache(maxsize=170)
def layout(text, face, maxsize, width, height):
    for size in range(maxsize, 22, -3):
        f = font(face, size)
        lines = []
        for par in text.splitlines():
            line = ""
            for word in par.split():
                test = (line + " " + word).strip()
                if f.getlength(test) > width and line:
                    lines.append(line)
                    line = word
                else:
                    line = test
            if line:
                lines.append(line)
        gap = int(size * (1.06 if face in ("bold", "sans") else 1.01))
        if gap * len(lines) <= height and all(f.getlength(line) <= width for line in lines):
            return size, gap, tuple(lines)
    raise ValueError(f"Cannot fit {text}")


@lru_cache(maxsize=230)
def lettering(text, face, size, color):
    f = font(face, size)
    a, b, c, d = f.getbbox(text)
    tile = Image.new("RGBA", (c - a + 8, d - b + 8))
    ImageDraw.Draw(tile).text((4 - a, 4 - b), text, font=f, fill=color)
    return tile


def label(im, txt, x, y, size, color, face="bold", align="center"):
    tile = lettering(txt, face, size, color)
    x = int(x - (tile.width / 2 if align == "center" else 0))
    im.paste(tile, (x, int(y - tile.height / 2)), tile)


def ease(t):
    t = min(1, max(0, t))
    return 1 - (1 - t) ** 4


def block(im, text, x, y, w, h, maximum, color, face="bold", time=1, accent=None, align="center", slow=0.08):
    size, gap, lines = layout(text, face, maximum, w, h)
    for i, line in enumerate(lines):
        dy = 1 - ease((time - i * slow) / 0.32)
        if dy == 1 and i:
            continue
        ink = accent if accent and i == len(lines) - 1 else color
        label(im, line, x, y + gap * (i - (len(lines) - 1) * 0.5) + dy * 45, size, ink, face, align)
    return size
