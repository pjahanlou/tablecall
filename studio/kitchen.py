"""Original two-dimensional kitchen illustrations for the questions. No venue or staff likenesses."""

from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .angles import ANGLES

INK = "#30221a"
MILK = "#fffbec"
GOLD = "#ffca48"
LEAF = "#427357"
MINT = "#a4dca9"
WATER = "#b3dff4"
RED = "#eb4525"
PINK = "#ffa286"
STEEL = "#7595af"
# The two drawings visualize the question subject, not an answer about ingredients or practices.
GUIDES = {
    "oil": ("fries", "fryers"),
    "pesto": ("sauce", "blender"),
    "salsa": ("jar", "blender"),
    "dough": ("milk", "board"),
    "tray": ("bowl", "tools"),
    "dip": ("jar", "sauce"),
    "egg": ("bowl", "pot"),
    "pan": ("bowl", "pan"),
    "base": ("blender", "jar"),
    "roll": ("board", "board"),
    "bun": ("bowl", "oven"),
    "bowl": ("jar", "bowl"),
    "broth": ("pot", "bowl"),
    "flour": ("bowl", "fries"),
    "wok": ("jar", "pan"),
    "butter": ("pan", "pan"),
    "bread": ("oven", "board"),
    "blend": ("sauce", "blender"),
    "ice": ("bowl", "tools"),
    "scoop": ("scoop", "tools"),
    "foam": ("milk", "pitcher"),
    "bake": ("jar", "oven"),
    "batter": ("bowl", "sauce"),
    "oats": ("bowl", "blender"),
    "loaf": ("bowl", "oven"),
    "wrap": ("bowl", "board"),
    "sugar": ("bowl", "tools"),
}


class Draw:
    # Supersample the linework. Integer geometry inside a 300 by 240 stage.
    def __init__(self, t):
        self.k = 2
        self.t = t
        self.img = Image.new("RGBA", (300 * self.k, 240 * self.k))
        self.d = ImageDraw.Draw(self.img)

    def points(self, pts):
        return [(round(x * self.k), round(y * self.k)) for x, y in pts]

    def line(self, *pts, ink=INK, w=6):
        path = self.points(pts)
        self.d.line(path, fill=ink, width=round(w * self.k), joint="curve")
        r = round(w * self.k * 0.5)
        for x, y in (path[0], path[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=ink)

    def blob(self, *pts, fill=MILK, w=6):
        self.d.polygon(self.points(pts), fill=fill)
        self.line(*pts, pts[0], w=w)

    def rect(self, x, y, a, b, r, fill=MILK, w=6):
        self.d.rounded_rectangle(
            self.points([(x, y), (a, b)]), radius=r * self.k, outline=INK, width=round(w * self.k), fill=fill
        )

    def oval(self, x, y, rx, ry, fill=MILK, w=6, ink=INK):
        self.d.ellipse(
            self.points([(x - rx, y - ry), (x + rx, y + ry)]), fill=fill, outline=ink, width=round(w * self.k)
        )

    def steam(self, base=87, ink=INK):
        for j, x in enumerate((116, 150, 184)):
            self.line(
                *[
                    (x + 5 * math.sin(i / 4 + self.t * 6 + j), base + i * 1.55 - 44 + (j % 2) * 9)
                    for i in range(23)
                ],
                ink=ink,
                w=5,
            )

    def spark(self, x, y, r=15, fill=GOLD):
        s = r * (0.86 + 0.16 * math.sin(self.t * 8 + x))
        self.blob(
            (x, y - s * 1.28),
            (x + 0.28 * s, y - 0.25 * s),
            (x + s, y),
            (x + 0.28 * s, y + 0.25 * s),
            (x, y + s * 1.28),
            (x - 0.28 * s, y + 0.25 * s),
            (x - s, y),
            (x - 0.28 * s, y - 0.25 * s),
            fill=fill,
            w=3,
        )

    def sauce(self, solid=False):
        self.rect(92, 181, 205, 206, 10, MILK)
        self.oval(150, 115, 116, 83, MILK)
        self.d.rectangle(self.points([(28, 23), (270, 108)]), fill=(0, 0, 0, 0))
        self.oval(150, 105, 116, 45, MILK)
        self.oval(150, 110, 101, 27, GOLD if solid else LEAF, 5)
        for j in range(3):
            offset = math.sin(self.t * 4 + j)
            self.line(
                *[
                    (88 + 34 * j + 19 * math.cos(i * 0.1) + 6 * offset, 110 + 5 * math.sin(i * 0.1))
                    for i in range(8, 24)
                ],
                ink=MILK,
                w=4,
            )
        if not solid:
            self.spark(240, 48, 15)
            self.leaves(136, 97, math.sin(self.t * 2.8) * 5)
        else:
            # Stir the bowl along a shallow arc.
            x = math.sin(self.t * 4.9)
            self.spark(68, 54, 15)
            self.line((154 + 27 * x, 108), (180 + 54 * x, 30), w=25)
            self.line((154 + 27 * x, 108), (180 + 54 * x, 30), ink=MILK, w=13)

    def leaves(self, x, y, shift):
        self.blob(
            (x, y),
            (x - 27, y - 4),
            (x - 46, y - 20),
            (x - 55 + shift, y - 43),
            (x - 26 + shift, y - 42),
            (x - 8, y - 29),
            fill=MINT,
            w=5,
        )
        self.blob(
            (x, y),
            (x + 3, y - 28),
            (x + 21, y - 50),
            (x + 59 + shift, y - 55),
            (x + 46, y - 25),
            (x + 26, y - 8),
            fill=LEAF,
            w=5,
        )
        self.line((x - 30, y - 25), (x, y), (x + 31, y - 30), w=4)

    def jar(self, generic=False):
        self.rect(68, 56, 228, 222, 31, RED)
        self.rect(62, 30, 234, 75, 11, MILK)
        for x in range(87, 225, 21):
            self.line((x, 44), (x, 60), w=4)
        self.rect(68, 100, 228, 195, 8, MILK)
        if generic:
            # No illustrated ingredient should settle an unanswered question.
            self.line(
                *[(148 + 20 * math.cos(t * 0.12), 135 + 16 * math.sin(t * 0.12)) for t in range(26, 62)],
                (148, 156),
                w=10,
            )
            self.oval(148, 174, 7, 7, INK)
        else:
            self.oval(148, 155, 39, 31, RED)
            self.line((129, 151), (128, 162), ink=PINK, w=8)
            self.line((130, 122), (150, 132), (168, 121), ink=LEAF, w=10)
        self.spark(247, 139, 17)
        self.spark(46, 99, 12, MINT)

    def blender(self):
        jitter = math.sin(40 * self.t) * 1.8
        self.rect(179, 55, 252, 148, 20, MILK)
        self.rect(197, 76, 231, 126, 8, WATER, 5)
        self.rect(91, 162, 207, 218, 16, RED)
        self.oval(149, 190, 18, 18, MILK, 4)
        a = math.sin(self.t * 3) * 1.2 - 0.6
        self.line((149, 190), (149 + 10 * math.sin(a), 190 - 10 * math.cos(a)), w=4)
        self.blob((55, 46), (225, 46), (198, 171), (99, 171), (77, 75), fill=WATER)
        self.blob(
            (83, 95 + 5 * math.cos(self.t * 6)),
            (115, 92 + jitter),
            (147, 116),
            (178, 100 - jitter),
            (214, 88 + 6 * math.sin(self.t * 6)),
            (198, 171),
            (99, 171),
            fill=MINT,
            w=5,
        )
        for i in range(10):
            theta = i * 1.72 + self.t * 7
            x = 148 + (32 + i % 4 * 3) * math.cos(theta)
            y = 127 + i * 2 + 11 * math.sin(theta)
            self.oval(x, y, 5, 4, LEAF, 1, LEAF)
        self.line((96, 67), (103, 97), ink=MILK, w=7)
        self.rect(70 + jitter, 29, 226 + jitter, 56, 9, MILK)
        self.rect(122 + jitter, 16, 171 + jitter, 36, 6, RED, 5)
        self.line((46, 77), (34, 70), w=6)
        self.line((47, 98), (28, 102), w=6)
        self.line((249, 33), (258, 24), w=6)
        self.line((258, 48), (275, 43), w=6)

    def fries(self):
        self.line((202, 111), (240, 59), (271, 59), w=21)
        self.line((202, 111), (240, 59), (271, 59), ink=RED, w=10)
        for j in range(7):
            x = 75 + j * 19
            u = math.sin(self.t * 6 + j * 2)
            y = 52 + 13 * math.cos(j * 4) + 5 * u
            tilt = 11 * (j - 3) + 3 * u
            self.blob(
                (x - 13 + tilt, y), (x + 10 + tilt, y - tilt * 0.14), (x + 10, 150), (x - 11, 150), fill=GOLD, w=5
            )
        self.blob((30, 117), (237, 117), (217, 208), (59, 208), fill=WATER)
        for i in range(7):
            self.line((46 + 29 * i, 121), (71 + 22 * i, 204), w=4)
        self.line((45, 148), (229, 148), w=4)
        self.line((52, 178), (222, 178), w=4)
        self.rect(23, 102, 245, 131, 8, MILK)
        for j in range(5):
            y = 159 - (self.t * 89 + 43 * j) % 122
            x = 260 - 42 * (j % 2) + 5 * math.sin(self.t * 4 + j)
            if x > 246 or y < 97:
                self.oval(x, y, 5 + j % 3, 5 + j % 3, GOLD, 3)

    def fryers(self):
        for x in (25, 159):
            self.rect(x + 50, 36, x + 65, 102, 5, RED, w=5)
            self.rect(x, 86, x + 116, 193, 16, WATER)
            self.rect(x + 16, 99, x + 100, 143, 9, GOLD, w=4)
            for j in range(3):
                cy = 123 + 8 * math.cos(8 * self.t + j + x)
                self.oval(x + 32 + 27 * j, cy, 6, 6, MILK, 3)
            self.oval(x + 29, 166, 10, 10, RED, 4)
            self.line((x + 58, 166), (x + 96, 166), w=5)
            self.rect(x + 8, 188, x + 33, 202, 4, INK, w=4)
            self.rect(x + 82, 188, x + 107, 202, 4, INK, w=4)
        self.spark(142, 52, 19)

    def pot(self, shallow=False):
        y = 146 if shallow else 92
        self.steam(base=y - (51 if shallow else 9))
        if shallow:
            self.line((187, y + 22), (260, y - 12), (279, y - 34), w=29)
            self.line((187, y + 22), (260, y - 12), (279, y - 34), w=16, ink=RED)
            self.oval(119, 151, 95, 52, STEEL)
            self.oval(119, 141, 96, 35, MILK)
            self.oval(119, 141, 80, 22, GOLD, 4)
            self.line((76, 139), (106, 132), ink=MILK, w=6)
        else:
            self.rect(21, 104, 279, 134, 12, GOLD)
            self.rect(52, 91, 248, 203, 28, RED)
            self.rect(45, 82, 255, 110, 12, MILK)
            self.line((79, 131), (79, 161), w=10, ink=MILK)
            self.line((194, 183), (212, 183), w=9, ink=PINK)

    def milk(self):
        self.blob((66, 76), (101, 24), (213, 24), (240, 76), (240, 211), (66, 211), fill=MILK)
        self.blob((66, 76), (187, 76), (187, 211), (66, 211), fill=WATER)
        self.blob((187, 76), (213, 24), (240, 76), fill=STEEL)
        self.rect(91, 18, 221, 41, 6, RED, 5)
        y = 150 + 5 * math.sin(self.t * 4)
        self.oval(127, y, 27, 30, MILK)
        self.blob((101, y - 10), (127, y - 54), (153, y - 10), fill=MILK)
        self.line((105, y - 10), (149, y - 10), w=9, ink=MILK)
        self.line((119, y + 11), (115, y + 4), w=6, ink=STEEL)
        self.spark(246, 101, 13)

    def board(self):
        self.rect(34, 51, 261, 200, 28, GOLD)
        self.rect(48, 66, 247, 185, 16, MILK, 4)
        self.oval(218, 93, 10, 10, GOLD, 5)
        self.line((70, 149), (103, 149), w=5, ink=PINK)
        self.line((146, 169), (206, 169), w=5, ink=PINK)
        self.line((171, 79), (189, 79), w=4, ink=PINK)
        self.leaves(142, 141, 3 * math.sin(self.t * 3.8))
        self.spark(255, 65, 19, MINT)
        self.spark(43, 201, 10, MILK)

    def pitcher(self):
        self.rect(178, 90, 255, 176, 16, MILK)
        self.rect(196, 110, 236, 155, 7, STEEL, 4)
        self.blob((43, 76), (212, 76), (226, 191), (217, 209), (70, 209), (61, 198), (80, 106), fill=WATER)
        self.oval(145, 76, 68, 21, MILK)
        self.line((150, 81), (159, 36), (212, 12), w=17)
        self.line((150, 81), (159, 36), (212, 12), w=6, ink=STEEL)
        self.line((86, 183), (94, 131), ink=MILK, w=11)
        self.line((200, 169), (194, 108), ink=STEEL, w=9)
        for j in range(4):
            self.oval(96 + 13 * j, 50 - (27 * self.t + 15 * j) % 31, 5, 5, MILK, 3)

    def oven(self):
        self.rect(38, 30, 262, 211, 21, WATER)
        self.rect(48, 207, 86, 220, 7, INK, w=5)
        self.rect(215, 207, 253, 220, 7, INK, w=5)
        self.rect(58, 94, 242, 190, 13, STEEL)
        for j in range(3):
            self.oval(101 + j * 49, 148, 22, 19, GOLD, 4)
            self.line((92 + j * 49, 142), (100 + j * 49, 136), w=4, ink=MILK)
        self.line((73, 167), (228, 167), w=7)
        self.rect(72, 77, 228, 105, 7, MILK)
        for x in (76, 218):
            self.oval(x, 54, 13, 13, RED, w=5)
        self.rect(120, 42, 180, 65, 7, MILK, 4)
        self.spark(217, 142, 12 + 3 * math.sin(self.t * 8))

    def tools(self):
        for j in range(2):
            x = 78 + 138 * j
            self.rect(x - 12, 79, x + 12, 210, 9, RED, 5)
        self.oval(78, 64, 34, 45, MILK)
        self.line((64, 65), (69, 48), ink=WATER, w=8)
        self.rect(180, 51, 252, 119, 21, MILK)
        self.d.rectangle(self.points([(181, 48), (250, 66)]), fill=(0, 0, 0, 0))
        for j in range(4):
            x = 183 + j * 22
            self.line((x, 26), (x, 76), w=7)
        self.spark(145, 116, 24, MINT)
        self.spark(140, 53, 13)

    def scoop(self):
        self.blob((77, 119), (220, 119), (185, 221), (113, 221), fill=RED)
        self.oval(111, 103, 46, 43, PINK)
        self.oval(186, 100, 45, 44, MINT)
        self.oval(149, 71, 44, 45, GOLD)
        self.rect(65, 115, 232, 144, 11, MILK)
        self.line((122, 68), (129, 56), (141, 51), w=7, ink=MILK)
        self.spark(244, 43, 16)
        self.spark(67, 42, 13, MINT)

    def packet(self):
        # A folded pouch. Follow the print as a reading glass passes over the label.
        self.blob(
            (53, 16), (212, 16), (201, 48), (214, 202), (204, 218), (58, 218), (47, 200), (60, 48), fill=MINT
        )
        self.line((60, 44), (201, 44))
        self.rect(74, 69, 187, 181, 10, MILK, 5)
        for j, end in enumerate((167, 151, 163, 145, 166)):
            self.line((93, 88 + 18 * j), (end, 88 + 18 * j), w=4)
        x = 155 + 22 * math.sin(3 * self.t)
        self.line((x + 30, 150), (x + 78, 195), w=26)
        self.line((x + 30, 150), (x + 78, 195), ink=RED, w=14)
        self.oval(x, 115, 52, 52, WATER)
        for j, dx in enumerate((20, 29, 24)):
            self.line((x - 26, 98 + 17 * j), (x + dx, 98 + 17 * j), w=6)
        self.spark(234, 57)

    def tongs(self):
        gap = 41 + 27 * math.cos(self.t * 5)
        for side in (-1, 1):
            x = 150 + side * gap
            self.line((150, 192), (x, 64), w=25)
            self.line((150, 192), (x, 64), ink=WATER, w=13)
            self.oval(x, 59, 31, 43, RED)
            for j in (-10, 0, 10):
                self.line((x + j, 42), (x + j, 71), ink=MILK, w=4)
        self.oval(150, 192, 26, 26, GOLD)
        self.oval(150, 192, 10, 10, MILK, w=4)
        self.spark(47, 115, 15)
        self.spark(225, 151, 11, MINT)

    def grill(self):
        for offset in (0, 151):
            self.rect(57 + offset, 169, 90 + offset, 207, 8, RED)
        self.rect(17, 127, 282, 183, 17, STEEL)
        self.blob((20, 127), (58, 67), (243, 67), (280, 127), fill=WATER)
        for i in range(9):
            self.line((47 + i * 26, 116), (75 + i * 19, 79), w=7)
        for x in (92, 150, 208):
            self.oval(x, 155, 13, 13, GOLD)
            self.line((x, 154), (x + 2, 147), w=4)
        self.steam(54)
        self.spark(250, 42)

    def brush(self):
        dx = 14 * math.sin(self.t * 4)
        self.rect(128 + dx, 16, 172 + dx, 129, 18, RED)
        self.oval(150 + dx, 40, 6, 6, GOLD, 4)
        self.blob((82 + dx, 121), (218 + dx, 121), (218 - dx, 207), (82 - dx, 207), fill=GOLD)
        for i in range(1, 7):
            self.line((82 + 19 * i - dx, 205), (82 + 19 * i + dx, 128), w=4)
        self.rect(75 + dx, 102, 225 + dx, 141, 10, WATER)
        self.spark(60, 84, 14)
        self.spark(230, 52, 18, MINT)

    def wheel(self):
        x = 111 + 26 * math.sin(self.t * 3.1)
        self.oval(x, 139, 80, 80, WATER)
        self.oval(x, 139, 66, 66, STEEL, w=4)
        for j in range(5):
            a = j * 2 * math.pi / 5 + x / 63
            self.oval(x + 45 * math.cos(a), 139 + 45 * math.sin(a), 7, 7, MILK, w=4)
        for w, ink in ((29, INK), (17, GOLD)):
            self.line((x, 139), (x + 98, 56), w=w, ink=ink)
        self.oval(x, 139, 15, 15, GOLD, w=5)
        self.line((x + 39, 47), (x + 93, 107), w=14)
        for w, ink in ((42, INK), (30, RED)):
            self.line((x + 80, 72), (x + 125, 33), w=w, ink=ink)
        self.spark(x - 30, 31)
        self.spark(x + 110, 164, 12, MINT)

    def whisk(self):
        dx = 25 * math.sin(self.t * 4)
        self.oval(146, 150, 113, 44, WATER)
        self.oval(146, 150, 101, 31, GOLD, w=4)
        for width in (39, 22, 7):
            self.line(
                *[(143 + dx + width * math.sin(k / 10), 118 + 44 * math.cos(k / 10)) for k in range(65)], w=5
            )
        for w, ink in ((31, INK), (19, RED)):
            self.line((143 + dx, 81), (171 + dx, 26), w=w, ink=ink)
        self.blob((33, 151), (94, 169), (194, 169), (259, 151), (210, 213), (83, 213), fill=MINT)
        self.spark(73, 72)
        self.spark(238, 87, 12)


# Per scene this small cache saves redrawing every turn of a repeated loop.
@lru_cache(maxsize=24)
def icon(subject, which, size, phase, edition=0):
    kind = ANGLES[subject][edition - 1].drawings[which] if edition else GUIDES[subject][which]
    d = Draw(phase / 24)
    if kind in ("sauce", "bowl"):
        d.sauce(kind == "bowl")
    elif kind in ("pot", "pan"):
        d.pot(kind == "pan")
    elif kind == "jar" and edition:
        d.jar(generic=True)
    else:
        getattr(d, kind)()
    return d.img.resize((size, round(size * 0.8)), Image.Resampling.LANCZOS)
