"""Vertical motion graphics. Static editorial stills and actual product UI, animated type and vector staging."""

import gc
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from tablecall.store import ROOT

from . import pantry, tableware
from .kitchen import icon
from .library import IDS, allergy_screen, story
from .sound import make_score
from .typeset import block, ease, font, label, lettering

W, H, FPS = 1080, 1920, 30
PAPER = "#fffaf0"
NAVY = "#142b58"
BLUE = "#1c44ac"
RED = "#cf351b"
BROWN = "#2b1812"
BLACK = "#171610"
LEMON = "#ffea79"
PINK = "#ffddd3"
ART = ROOT / "studio" / "art"


@lru_cache(maxsize=4)
def art(key, w, h=0):
    path = ART / (key + ".webp")
    if not path.exists():
        path = ROOT / "web" / "public" / "art" / (key + ".webp")
    if key.startswith("screens/"):
        path = ART / (key + ".png")
    im = Image.open(path).convert("RGBA" if key == "phone" else "RGB")
    if h:
        return ImageOps.fit(im, (w, h), method=Image.Resampling.LANCZOS)
    return im.resize((w, round(w * im.height / im.width)), Image.Resampling.LANCZOS)


def center(im, tile, x, y):
    im.paste(tile, (round(x - tile.width / 2), round(y - tile.height / 2)), tile if tile.mode == "RGBA" else None)


def box(d, x, y, w, h, r, color):
    d.rounded_rectangle((round(x - w * 0.5), round(y - h * 0.5), round(x + w * 0.5), round(y + h * 0.5)), r, color)


def tag(im, text, x, y, fg, bg, size=35):
    width = font("bold", size).getlength(text) + 74
    box(ImageDraw.Draw(im), x, y, width, size + 50, 56, bg)
    label(im, text, x, y - 2, size, fg)


def burst(d, x, y, r, t, color, points=18):
    pts = []
    for k in range(2 * points):
        a = math.pi * k / points + 0.18 * t
        dist = r * (0.88 if k % 2 == 0 else 1)
        pts.append((x + math.cos(a) * dist, y + math.sin(a) * dist))
    d.polygon(pts, color)


def mark(d, x, y, w, t, color):
    u = ease((t - 0.42) / 0.6)
    if u <= 0:
        return
    d.line(
        [(x + (j / 100) * w, y - 18 * math.sin(j / 41) + 3 * math.cos(j * 0.24)) for j in range(int(u * 100) + 1)],
        fill=color,
        width=12,
        joint="curve",
    )


def brand(im, fg):
    label(im, "Tablecall", 510, 270, 58, fg, "serif")


def gingham(d, left, top, right, bottom, cell, colors):
    for x in range(left, right, cell):
        for y in range(top, bottom, cell):
            d.rectangle(
                (x, y, min(x + cell, right), min(y + cell, bottom)),
                fill=colors[((x - left) // cell) % 2 + ((y - top) // cell) % 2],
            )


def progress(d, t, fg):
    for k in range(6):
        x = 110 + k * 136
        d.line((x, 171, x + 118, 171), fill=fg, width=3)
        if k * 3 < t:
            d.line((x, 171, x + 118 * min(1, t / 3 - k), 171), fill=fg, width=10)


@lru_cache(maxsize=1)
def positions():
    return json.loads((ART / "screens" / "geometry.json").read_text())


def tap(d, asset, cx, cy, pos, t):
    if not 0 <= t <= 0.5:
        return
    x = cx + (pos[0] - 0.5) * asset.width
    y = cy + (pos[1] - 0.5) * asset.height
    r = 14 + ease(t * 2) * 41
    d.ellipse((x - r, y - r, x + r, y + r), outline=RED, width=max(1, int(10 - 18 * t)))
    if t < 0.20:
        d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=RED, outline=PAPER, width=2)


def typing(d, tile, cy, geometry, u):
    txt = geometry["text"]
    edges = txt["edges"]
    progress = max(0, min(1, (u - 0.8) / 0.95))
    current = round(progress * (len(edges) - 1))

    def y(key):
        return cy + tile.height * (txt[key] - 0.5)

    x = round(510 + tile.width * (edges[current] - 0.5))
    top, bottom = y("top") + 10, y("bottom") - 10
    if current + 1 < len(edges):
        d.rectangle((x, top, 510 + tile.width * 0.48, bottom), fill="#fffefa")
    if progress < 1 or int(u * 3) % 2 == 0:
        d.line((x + 1, top + 20, x + 1, bottom - 20), fill=BLUE, width=4)


@lru_cache(maxsize=2)
def backdrop(food, rev):
    photo = art(food, 1080, 1920)
    mask = Image.new("L", (1, 1920))
    mask.putdata([int(218 * min(1, max(0.03, (i - 680) / 700 if rev else (1160 - i) / 800))) for i in range(1920)])
    return Image.composite(Image.new("RGB", (1080, 1920), "#100c09"), photo, mask.resize(photo.size))


def end(im, d, p, u):
    bg, ink, shade = {
        "field": (RED, PAPER, LEMON),
        "ticket": (PAPER, RED, NAVY),
        "screen": (NAVY, PAPER, LEMON),
        "counter": (tableware.CLOTH, tableware.PAPER, tableware.BUTTER),
        "pantry": (pantry.INK, pantry.CREAM, pantry.MINT),
    }[p["format"]]
    d.rectangle((0, 0, W, H), fill=bg)
    brand(im, ink)
    heading = {
        "card": "Show staff\nyour card.",
        "carry": "Reuse your\nquestions.",
        "next": "Plan your\nnext dinner.",
    }.get(p.get("action"), "Build your\nquestion list.")
    block(im, heading, 510, 568, 870, 366, 114, ink, "serif", u + 0.2, shade)
    center(im, art("phone", 570), 508, 975 + 180 * (1 - ease(u / 0.44)))
    for side in [-1, 1]:
        for j in range(3):
            x = 504 + side * 310
            d.line(
                (x, 911 + 38 * j, x + side * (22 + 16 * math.sin(u * 10 + j)), 911 + 54 * j - 18),
                fill=shade,
                width=10,
            )
    tag(im, "Try Tablecall  /  link in bio", 510, 1290, bg, ink, 47)
    label(im, "OPTIONAL CODE  " + p["code"].upper(), 510, 1400, 36, ink, "mono")
    if p["format"] == "screen":
        label(im, "Confirm with staff when ordering.", 510, 1485, 39, ink, "sans")
    return ink


def field(im, d, s, p, n, u):
    if n in (0, 1):
        if s.image == "fries":
            im.paste(backdrop("fries" if n == 0 else "fryer", n == 1))
        else:
            d.rectangle((0, 0, W, H), fill=BROWN)
            center(im, art(s.image, 1080, 950), 540, 510 if n else 1450)
        if not n:
            tag(im, "FOOD ALLERGIES   /   " + s.food.upper(), 507, 298, BROWN, LEMON, 34)
            block(im, p["hook"], 507, 648, 840, 510, 130, PAPER, "serif", u + 0.32, LEMON)
            mark(d, 305, 937, 408, u, LEMON)
        else:
            tag(im, "LOOK CLOSER", 506, 946, BLACK, LEMON, 35)
            block(im, s.reveal, 505, 1270, 836, 436, 104, PAPER, "bold", u + 0.18, LEMON)
        return PAPER
    if n in (2, 3):
        ink, bg, accent = (PAPER, RED, LEMON) if n == 2 else (BROWN, LEMON, RED)
        d.rectangle((0, 0, W, H), fill=bg)
        if p.get("version", 1) >= 3:
            label(im, "0" + str(n - 1) + "   /   ASK THE KITCHEN", 510, 288, 42, ink, "mono")
            burst(d, 508, 570, 217 + 7 * math.sin(4 * u), u, accent)
            center(
                im,
                icon(IDS[p["subject"]], n - 2, 368, int(u * 13), p.get("edition", 0)),
                508,
                570 + 56 * (1 - ease(u / 0.45)),
            )
        else:
            label(im, "ASK THE KITCHEN", 510, 302, 42, ink, "mono")
            burst(d, 508, 587, 198 + 9 * math.sin(4 * u), u, accent)
            label(im, "0" + str(n - 1), 507, 571, 147, bg, "serif")
        block(im, s.first if n == 2 else s.second, 504, 1080, 845, 532, 116, ink, "bold", u + 0.13, accent)
        mark(d, 232, 1408, 550, u, accent)
        return ink
    d.rectangle((0, 0, W, H), fill=PAPER)
    brand(im, BROWN)
    block(im, "One more thing.", 505, 507, 842, 201, 90, RED, "italic", u + 0.32)
    fryer = s.image in ("fries", "chicken")
    sheet = art("screens/fryer-topics" if fryer and u >= 0.85 else "screens/topics", 770)
    center(im, sheet, 513, 888)
    if fryer:
        tap(d, sheet, 513, 888, positions()["fryer"], u - 0.69)
    block(im, "Confirm with staff\nwhen you order.", 506, 1320, 840, 298, 85, BROWN, "bold", u - 0.1)
    return BROWN


@lru_cache(maxsize=2)
def ticket_bg():
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    gingham(d, 0, 0, W, H, 85, ("#ffefe1", "#ffa38a", "#e9513b"))
    return im


def ticket(im, d, s, p, n, u):
    im.paste(ticket_bg())
    # The receipt prints into frame. Type arrives with percussive key sounds.
    y = round(115 * (1 - ease((u + 0.09) / 0.37)))
    d.rectangle((80, 149 + y, 1002, 1638 + y), fill="#81341e")
    d.rectangle((64, 129 + y, 986, 1618 + y), fill=PAPER)
    for i in range(64, 986, 32):
        d.polygon(((i, 1617 + y), (i + 16, 1638 + y), (i + 32, 1617 + y)), PAPER)
        d.polygon(((i, 131 + y), (i + 16, 109 + y), (i + 32, 131 + y)), PAPER)
    label(im, "Tablecall", 508, 274 + y, 88, BROWN, "italic")
    label(im, "KITCHEN NOTES    /    SF", 510, 376 + y, 34, RED, "mono")
    for x in range(112, 945, 33):
        d.line((x, 458 + y, x + 16, 458 + y), fill=BROWN, width=4)
        d.line((x, 1330 + y, x + 16, 1330 + y), fill=BROWN, width=4)
    if n == 0:
        block(im, p["hook"], 511, 710 + y, 787, 413, 106, BROWN, "serif", u + 0.32, RED)
        if p.get("version", 1) >= 3:
            # An editorial photo, pinned flat against the printed ticket.
            py = 1119 + y + round(35 * (1 - ease(u / 0.36)))
            box(d, 517, py + 8, 655, 326, 22, BROWN)
            box(d, 509, py, 655, 326, 22, PAPER)
            center(im, art(s.image, 624, 294), 509, py)
            d.polygon(((390, py - 179), (612, py - 202), (621, py - 144), (397, py - 122)), fill="#ffe179")
            for j in range(3):
                tip = ease((u - 0.69 - j * 0.08) / 0.26)
                if tip > 0:
                    y0 = py - 47 + j * 50
                    d.line((854, y0, 854 + 55 * tip, y0 + (j - 1) * 32 * tip), width=10, fill=RED)
        else:
            center(im, art("phone", 504), 515, 1122 + y)
    elif n == 1:
        tag(im, "ON THE MENU", 510, 602 + y, PAPER, BROWN, 35)
        block(im, s.food, 505, 787 + y, 770, 229, 142, RED, "italic", u + 0.15)
        block(im, s.reveal, 508, 1111 + y, 768, 333, 79, BROWN, "sans", u - 0.1)
    elif n in (2, 3):
        if p.get("version", 1) >= 3:
            center(im, icon(IDS[p["subject"]], n - 2, 275, int(u * 13), p.get("edition", 0)), 313, 620 + y)
            label(im, "0" + str(n - 1) + " / 02", 649, 620 + y, 80, RED, "mono")
        else:
            label(im, "0" + str(n - 1) + " / 02", 510, 633 + y, 104, RED, "mono")
        block(im, [s.first, s.second][n - 2], 509, 1001 + y, 768, 498, 96, BROWN, "serif", u + 0.18)
        mark(d, 275, 1288 + y, 464, u, RED)
    else:
        center(im, art("phone", 500), 517, 708 + y)
        block(
            im,
            "Ask again at the table. Recipes can change.",
            508,
            1095 + y,
            752,
            375,
            78,
            BROWN,
            "bold",
            u + 0.25,
            RED,
        )
    labels = [
        "ALLERGY QUESTIONS",
        "READ PAST THE NAME",
        "ASK ABOUT INGREDIENTS",
        "CHECK THE PREP",
        "ALWAYS CONFIRM",
    ]
    label(im, labels[n], 508, 1417 + y, 36, BROWN, "mono")
    for j in range(72):
        w = 2 + ((j * 19 + 33) % 7)
        if j < ease((u + 0.05) / 0.41) * 72:
            d.rectangle((284 + 6 * j, 1491 + y, 284 + 6 * j + w, 1533 + y), fill=BROWN)
    return BROWN


def screen(im, d, s, p, n, u):
    d.rectangle((0, 0, W, H), fill=NAVY)
    if n == 0:
        center(im, art(s.image, W, 952), 540, 1452)
        d.rectangle((0, 958, W, 986), fill=LEMON)
        label(im, "DINNER IN SF", 510, 306, 44, LEMON, "mono")
        block(im, p["hook"], 506, 641, 834, 495, 114, PAPER, "bold", u + 0.32, LEMON)
        tag(im, "TABLECALL   /   HOW TO", 510, 978, NAVY, LEMON)
    elif n in (1, 2):
        brand(im, PAPER)
        block(
            im,
            "Pick the allergy." if n == 1 else "Name the dish.",
            510,
            496,
            842,
            224,
            94,
            LEMON,
            "serif",
            u + 0.15,
        )
        sid = allergy_screen(p["subject"], p.get("edition", 0)) if n == 1 else IDS[p["subject"]]
        target = positions()[sid]
        asset = art("screens/" + sid + ("-allergy" if n == 1 else "-dish"), 773)
        before = art("screens/choose" if n == 1 else "screens/choose-dish", 773)
        visible = before if u < 0.67 else asset
        cy = int(915 + 130 * (1 - ease((u + 0.02) / 0.42)))
        box(d, 510, cy + 14, 860, asset.height + 110, 55, BLACK)
        box(d, 510, cy, 860, asset.height + 110, 55, "#fffbf3")
        center(im, visible, 510, cy)
        if n == 2 and u >= 0.67:
            typing(d, asset, cy, target, u)
        tap(d, before, 510, cy, target["chip"] if n == 1 else positions()["dish"], u - 0.51)
        tag(im, s.avoid if n == 1 else s.food, 507, 1341, NAVY, LEMON, 55)
        for side in [-1, 1]:
            x = 510 + side * (290 + 12 * math.cos(7 * u))
            d.line((x, 1340, x - side * 41, 1340), fill=PAPER, width=9)
    else:
        d.rectangle((0, 0, W, H), fill=LEMON if n == 3 else PINK)
        label(im, "EXAMPLE QUESTION   /   0" + str(n - 2), 508, 317, 37, NAVY, "mono")
        block(im, s.first if n == 3 else s.second, 504, 744, 834, 625, 113, NAVY, "bold", u + 0.16, RED)
        if p.get("version", 1) >= 3:
            center(
                im,
                icon(IDS[p["subject"]], n - 3, 477, int(u * 13), p.get("edition", 0)),
                505,
                1292 + 45 * (1 - ease(u / 0.5)),
            )
        else:
            center(im, art("phone", 467), 505, 1281)
        mark(d, 300, 1062, 404, u, NAVY)
        return NAVY
    return PAPER


def counter(im, d, s, p, n, u):
    """Two questions at a place setting. Move from the whole plate to a detail and the tools."""
    cream, accent, ink = tableware.PAPER, tableware.BUTTER, tableware.INK
    lower = n in (0, 3)
    y = 1190 if lower else 594
    photo = art(s.image, 497, 497) if n < 2 else None
    tableware.setting(im, d, y, u, photo)
    if n == 0:
        tag(im, "ALLERGY   /   " + s.avoid.upper(), 510, 302, ink, accent, 39)
        block(im, p["hook"], 510, 608, 832, 415, 118, cream, "serif", u + 0.32, accent)
    elif n == 1:
        tableware.lens(d, y, u)
        tag(im, s.food, 510, 1002, ink, accent, 52)
        block(im, s.reveal, 510, 1282, 820, 388, 93, cream, "bold", u + 0.18)
    elif n in (2, 3):
        center(
            im,
            icon(IDS[p["subject"]], n - 2, 458, int(u * 13), p.get("edition", 0)),
            510,
            y + 24 * (1 - ease(u / 0.29)),
        )
        tag(im, "ASK   /   0" + str(n - 1), 510, 298 if lower else 994, ink, tableware.CORAL, 41)
        block(
            im,
            s.first if n == 2 else s.second,
            510,
            605 if lower else 1283,
            832,
            419,
            99,
            cream,
            "bold",
            u + 0.14,
            accent,
        )
    else:
        label(im, "ONE MORE", 510, 478, 43, ink, "mono")
        label(im, "thing.", 510, 605, 142, RED, "italic")
        mark(d, 387, 705, 242, u, tableware.CORAL)
        block(
            im, "Confirm with staff\nwhen you order.", 510, 1201, 833, 457, 105, cream, "serif", u + 0.17, accent
        )
    return cream


def pantry_scene(im, d, s, p, n, u):
    """Tin-label story. Uncover the allergy, then inspect two kitchen details."""
    colors = [pantry.TOMATO, pantry.LILAC, pantry.MINT, pantry.HONEY, pantry.CREAM]
    ink = pantry.INK
    im.paste(pantry.backdrop([0, 1, 2, 1, 0][n]))
    if n == 0:
        tag(im, "ALLERGY QUESTIONS   /   SF", 510, 295, pantry.CREAM, ink, 36)
        block(im, p["hook"], 510, 614, 840, 400, 116, ink, "serif", u + 0.34)
        cy = int(953 + pantry.settle(u))
        pantry.can(im, d, 510, cy, colors[n], u, inset=art(s.image, 368, 227))
        pantry.burst(d, 510, 1130, u)
        tag(im, s.food.upper(), 510, min(cy + 473, 1488), pantry.CREAM, ink, 37)
    elif n == 1:
        pantry.reveal(d, 510, 592, u)
        if u > 0.55:
            label(im, "ASK ABOUT", 510, 538, 36, pantry.LEMON, "mono")
            block(im, s.avoid, 510, 635, 422, 123, 83, pantry.CREAM, "serif", u - 0.55)
        for sign in (-1, 1):
            pantry.spark(d, 510 + sign * 359, 536 + sign * 150, 52, u)
        tag(im, "LOOK CLOSER", 510, 978, pantry.CREAM, ink, 41)
        block(im, s.reveal, 510, 1285, 831, 400, 96, ink, "bold", u + 0.1)
    elif n in (2, 3):
        top = n == 2
        cy = int((345 if top else 937) + pantry.settle(u))
        drawing = icon(IDS[p["subject"]], n - 2, 277, int(u * 13), p.get("edition", 0))
        pantry.can(im, d, 510, cy, colors[n], u, content=drawing)
        pantry.burst(d, 510, cy + 188, u)
        tag(im, f"ASK THE KITCHEN   /   0{n - 1}", 510, 951 if top else 298, pantry.CREAM, ink, 35)
        block(im, s.first if top else s.second, 510, 1268 if top else 612, 848, 422, 97, ink, "bold", u + 0.2)
    else:
        label(im, "Tablecall", 510, 301, 73, ink, "italic")
        block(im, "Confirm with staff\nwhen you order.", 510, 617, 834, 250, 94, ink, "serif", u + 0.28)
        pantry.reveal(d, 510, 1205, u)
        if u > 0.54:
            center(im, art("phone", 396), 510, 1226 + math.floor(88 * (1 - ease((u - 0.54) / 0.3))))
        for sign in (-1, 1):
            pantry.spark(d, 510 + sign * 359, 1177 + sign * 111, 50, u)
    return ink


def frame(p, t):
    n = int(t // 3)
    u = t - n * 3
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    if n == 5:
        ink = end(im, d, p, u)
    else:
        ink = {"field": field, "ticket": ticket, "screen": screen, "counter": counter, "pantry": pantry_scene}[
            p["format"]
        ](im, d, story(p["subject"], p.get("edition", 0)), p, n, u)
    progress(d, t, ink)
    # Brief off-axis panel wipe on beat. Stills are never warped.
    if u > 2.81 and n != 5:
        x = int(-500 + 1900 * ((u - 2.81) / 0.19) ** 2)
        d.polygon(((x, 0), (x + 270, 0), (x + 675, H), (x + 405, H)), fill=[LEMON, RED, BLUE][n % 3])
    return im


def levels(path):
    check = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-vn",
            "-af",
            "ebur128=peak=true:framelog=verbose",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    peak = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", check.stderr)[-1])
    volume = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", check.stderr)[-1])
    return volume, peak


def probe(path):
    data = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format", str(path)]
        )
    )
    v, a = data["streams"]
    if not (
        v["codec_name"] == "h264"
        and v["pix_fmt"] == "yuv420p"
        and (v["width"], v["height"]) == (1080, 1920)
        and v["avg_frame_rate"] == "30/1"
        and int(v["nb_frames"]) == 540
        and a["codec_name"] == "aac"
        and int(a["sample_rate"]) == 48000
        and int(a["channels"]) == 2
        and abs(float(data["format"]["duration"]) - 18) < 0.1
    ):
        raise ValueError("Media QA failed")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-threads", "2", "-i", str(path), "-f", "null", "-"], check=True
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(p, path):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Avoid retaining the previous Reel's full-size photography on small hosts.
    ticket_bg.cache_clear()
    tableware.clear()
    pantry.clear()
    backdrop.cache_clear()
    art.cache_clear()
    lettering.cache_clear()
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        audio = Path(tmp) / "score.wav"
        make_score(p, audio)
        output = Path(tmp) / "reel.mp4"
        # Encode frames directly. A raw RGB pipe caused large FFmpeg queues on small hosts.
        import av

        silent = Path(tmp) / "silent.mp4"
        with av.open(str(silent), mode="w") as container:
            stream = container.add_stream("libx264", rate=FPS)
            stream.width, stream.height = W, H
            stream.pix_fmt = "yuv420p"
            stream.thread_count = 1
            stream.gop_size = 60
            stream.options = {
                "preset": "veryfast",
                "crf": "17",
                "profile": "high",
                "maxrate": "12M",
                "bufsize": "16M",
                "x264-params": "rc-lookahead=2:bframes=2:sync-lookahead=0:ref=1",
            }
            for j in range(FPS * p["seconds"]):
                picture = av.VideoFrame.from_image(frame(p, j / FPS)).reformat(format="yuv420p")
                picture.pts = j
                container.mux(stream.encode(picture))
            container.mux(stream.encode(None))
        del stream, picture, container
        ticket_bg.cache_clear()
        tableware.clear()
        pantry.clear()
        backdrop.cache_clear()
        art.cache_clear()
        icon.cache_clear()
        lettering.cache_clear()
        gc.collect()
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(silent),
                "-i",
                str(audio),
                "-c:v",
                "copy",
                "-movflags",
                "+faststart",
                "-af",
                "lowpass=f=15000,volume=-1.5dB" if p.get("version", 1) >= 2 else "lowpass=f=15000,volume=-3dB",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(output),
            ],
            check=True,
        )
        # Measure AAC after encoding. Re-encode only the score if transient overshoot needs attention.
        volume, peak = levels(output)
        if peak > -0.9:
            fixed = Path(tmp) / "levelled.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    str(output),
                    "-i",
                    str(audio),
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-movflags",
                    "+faststart",
                    "-af",
                    f"lowpass=f=15000,volume={-5 - peak:.2f}dB",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    str(fixed),
                ],
                check=True,
            )
            output = fixed
            volume, peak = levels(output)
        if not -22 < volume < -11 or peak > -0.7:
            raise ValueError("Audio QA failed")
        digest = probe(output)
        os.replace(output, path)
        return digest
