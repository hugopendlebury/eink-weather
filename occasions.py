"""Festive headers for special days: drawn in white and greys on the black 600x56 header bar.

Birthdays come from config.toml; Christmas Day and New Year's Day are built in. render.py calls draw_header() on
those days instead of the usual header.
"""

from __future__ import annotations

import math
import random
from datetime import date
from typing import Iterable

from PIL import ImageDraw, ImageFont

WHITE, LIGHT, MID, BLACK = 255, 204, 136, 0

# (month, day) -> (kind, message)
HOLIDAYS: dict[tuple[int, int], tuple[str, str]] = {
    (12, 25): ("christmas", "Merry Christmas!"),
    (1, 1): ("newyear", "Happy New Year!"),
}


def occasion(day: date, birthdays: Iterable = ()) -> tuple[str, str] | None:
    """(kind, message) for the header on this day, or None. A birthday wins over a holiday on the same day.

    birthdays: config.Birthday items (anything with falls_on(day), name and hearts).
    """
    today = [b for b in birthdays if b.falls_on(day)]
    if today:
        names = [b.name for b in today]
        who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " & " + names[-1]
        kind = "birthday-hearts" if any(b.hearts for b in today) else "birthday"
        return kind, f"Happy Birthday {who}!"
    return HOLIDAYS.get((day.month, day.day))


def draw_header(d: ImageDraw.ImageDraw, kind: str, message: str, font: ImageFont.FreeTypeFont,
                width: int, height: int, seed: int) -> None:
    rng = random.Random(seed)
    d.rectangle([0, 0, width, height], fill=BLACK)
    if kind == "christmas":
        _christmas(d, message, font, width, height, rng)
    elif kind == "newyear":
        _new_year(d, message, font, width, height, rng)
    else:
        _birthday(d, message, font, width, height, rng, hearts=kind == "birthday-hearts")


# --- birthday ------------------------------------------------------------------------------------------

def _popper(d: ImageDraw.ImageDraw, tip: tuple[float, float], angle: float, length: float = 34,
            mouth: float = 11) -> tuple[float, float]:
    """A party popper cone from its tip, pointing at `angle` (radians, 0 = right, -pi/2 = up). Returns the mouth."""
    ux, uy = math.cos(angle), math.sin(angle)
    px, py = -uy, ux  # perpendicular
    mx, my = tip[0] + ux * length, tip[1] + uy * length
    d.polygon([tip, (mx + px * mouth, my + py * mouth), (mx - px * mouth, my - py * mouth)], fill=WHITE)
    for f in (0.45, 0.72):  # stripes
        cx, cy, w = tip[0] + ux * length * f, tip[1] + uy * length * f, mouth * f
        d.line([(cx + px * w, cy + py * w), (cx - px * w, cy - py * w)], fill=BLACK, width=3)
    d.ellipse([mx - 3, my - 3, mx + 3, my + 3], fill=LIGHT)
    return mx, my


def _heart(d: ImageDraw.ImageDraw, x: float, y: float, s: float, fill: int) -> None:
    r = s / 4
    d.ellipse([x - 2 * r, y - r, x, y + r], fill=fill)
    d.ellipse([x, y - r, x + 2 * r, y + r], fill=fill)
    d.polygon([(x - 2 * r + 0.5, y + r * 0.35), (x + 2 * r - 0.5, y + r * 0.35), (x, y + 2.3 * r)], fill=fill)


def _burst(d: ImageDraw.ImageDraw, origin: tuple[float, float], angle: float, rng: random.Random,
           avoid: tuple[float, float, float, float], width: int, height: int, hearts: bool) -> None:
    """Streamers and confetti flying out of a popper's mouth, in a cone around `angle`."""
    ox, oy = origin
    for _ in range(5):  # curly streamers
        a = angle + rng.uniform(-0.7, 0.7)
        length = rng.uniform(25, 60)
        pts = []
        for i in range(12):
            t = i / 11
            wob = math.sin(t * math.pi * 3 + rng.random()) * 4
            pts.append((ox + math.cos(a) * length * t - math.sin(a) * wob,
                        oy + math.sin(a) * length * t + math.cos(a) * wob))
        d.line(pts, fill=rng.choice([WHITE, LIGHT]), width=2)
    placed = 0
    for _ in range(400):
        if placed >= 26:
            break
        a = angle + rng.uniform(-1.0, 1.0)
        dist = rng.uniform(12, 120)
        x, y = ox + math.cos(a) * dist, oy + math.sin(a) * dist
        if not (4 < x < width - 4 and 4 < y < height - 4):
            continue
        if avoid[0] - 6 < x < avoid[2] + 6 and avoid[1] - 6 < y < avoid[3] + 6:
            continue
        fill = rng.choice([WHITE, LIGHT, MID])
        shape = rng.random()
        if hearts and shape < 0.35:
            _heart(d, x, y, rng.uniform(8, 12), fill)
        elif shape < 0.6:
            s = rng.uniform(2, 4)
            d.rectangle([x - s, y - s / 2, x + s, y + s / 2], fill=fill)
        elif shape < 0.85:
            r = rng.uniform(1.5, 2.5)
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)
        else:
            d.line([(x - 3, y + 2), (x + 3, y - 2)], fill=fill, width=2)
        placed += 1


def _birthday(d: ImageDraw.ImageDraw, message: str, font: ImageFont.FreeTypeFont, width: int, height: int,
              rng: random.Random, hearts: bool) -> None:
    box = d.textbbox((width / 2, height / 2), message, font=font, anchor="mm")
    left = _popper(d, (14, height - 6), -math.pi / 3.2)
    right = _popper(d, (width - 14, height - 6), -math.pi + math.pi / 3.2)
    _burst(d, left, -math.pi / 4.5, rng, box, width, height, hearts)
    _burst(d, right, -math.pi + math.pi / 4.5, rng, box, width, height, hearts)
    d.text((width / 2, height / 2), message, font=font, fill=WHITE, anchor="mm")


# --- christmas -----------------------------------------------------------------------------------------

def _reindeer(d: ImageDraw.ImageDraw, x: float, y: float, phase: int, nose: bool = False) -> None:
    """A small galloping reindeer facing right; (x, y) is the middle of its body."""
    d.ellipse([x - 15, y - 5, x + 13, y + 5], fill=WHITE)                 # body
    d.line([(x + 9, y - 2), (x + 15, y - 11)], fill=WHITE, width=5)       # neck
    d.ellipse([x + 12, y - 15, x + 22, y - 9], fill=WHITE)                # head
    d.line([(x + 14, y - 14), (x + 11, y - 22)], fill=WHITE, width=2)     # antlers
    d.line([(x + 12, y - 19), (x + 8, y - 22)], fill=WHITE, width=2)
    d.line([(x + 17, y - 14), (x + 19, y - 22)], fill=WHITE, width=2)
    d.line([(x + 18, y - 19), (x + 22, y - 22)], fill=WHITE, width=2)
    d.line([(x - 15, y - 2), (x - 19, y - 6)], fill=WHITE, width=2)       # tail
    spread = 6 if phase else 3
    for lx in (x + 8, x - 10):                                            # legs, galloping
        d.line([(lx, y + 3), (lx + spread, y + 12)], fill=WHITE, width=2)
        d.line([(lx - 3, y + 3), (lx - 3 - spread, y + 12)], fill=WHITE, width=2)
    if nose:
        d.ellipse([x + 20, y - 14, x + 25, y - 9], fill=LIGHT)


def _sleigh(d: ImageDraw.ImageDraw, x: float, y: float) -> tuple[float, float]:
    """Santa's sleigh facing right with Santa and his sack; (x, y) is the bottom-left of the runner. Returns the
    point the reins start from."""
    d.line([(x, y), (x + 62, y)], fill=WHITE, width=2)                    # runner
    d.arc([x + 56, y - 12, x + 70, y + 2], start=270, end=90, fill=WHITE, width=2)  # curled front
    for sx in (x + 14, x + 44):                                           # struts
        d.line([(sx, y), (sx, y - 6)], fill=WHITE, width=2)
    d.polygon([(x + 2, y - 6), (x + 58, y - 6), (x + 62, y - 20), (x + 44, y - 16), (x + 8, y - 16),
               (x + 2, y - 28)], fill=WHITE)                              # body with a high back
    d.line([(x + 8, y - 11), (x + 54, y - 11)], fill=MID, width=2)        # trim
    d.ellipse([x + 4, y - 36, x + 22, y - 16], fill=LIGHT)                # sack of presents
    d.rectangle([x + 26, y - 30, x + 40, y - 16], fill=WHITE)             # Santa's body
    d.ellipse([x + 28, y - 40, x + 38, y - 30], fill=WHITE)               # head
    d.polygon([(x + 27, y - 37), (x + 39, y - 37), (x + 44, y - 46)], fill=LIGHT)  # hat
    d.ellipse([x + 42, y - 49, x + 47, y - 44], fill=WHITE)               # pompom
    d.ellipse([x + 29, y - 34, x + 39, y - 27], fill=LIGHT)               # beard
    return x + 40, y - 24


def _snowflake(d: ImageDraw.ImageDraw, x: float, y: float, r: float, fill: int) -> None:
    for i in range(3):
        a = i * math.pi / 3
        d.line([(x - math.cos(a) * r, y - math.sin(a) * r), (x + math.cos(a) * r, y + math.sin(a) * r)],
               fill=fill, width=1)


def _christmas(d: ImageDraw.ImageDraw, message: str, font: ImageFont.FreeTypeFont, width: int, height: int,
               rng: random.Random) -> None:
    d.text((14, height / 2), message, font=font, fill=WHITE, anchor="lm")
    text = d.textbbox((14, height / 2), message, font=font, anchor="lm")
    scene = (330, 0, width, height)
    placed = 0
    for _ in range(300):  # snowflakes and stars in the gaps
        if placed >= 22:
            break
        x, y = rng.uniform(6, width - 6), rng.uniform(5, height - 5)
        if text[0] - 4 < x < text[2] + 6 and text[1] - 4 < y < text[3] + 4:
            continue
        if scene[0] < x and 8 < y:
            continue
        if rng.random() < 0.7:
            _snowflake(d, x, y, rng.uniform(2.5, 4.5), rng.choice([WHITE, LIGHT]))
        else:
            d.point((x, y), fill=WHITE)
        placed += 1
    # a flight path of sparkles behind the sleigh
    for i in range(10):
        x = 300 + i * 4
        y = height - 12 - math.sin(i / 3) * 3
        d.point((x, y + rng.uniform(-3, 3)), fill=rng.choice([WHITE, LIGHT]))
    reins = _sleigh(d, 340, height - 8)
    for i, rx in enumerate((470, 528)):
        ry = height - 22 - i * 4
        d.line([reins, (rx + 10, ry - 3)], fill=LIGHT, width=1)
        _reindeer(d, rx, ry, phase=i % 2, nose=(i == 1))


# --- new year ------------------------------------------------------------------------------------------

def _big_ben(d: ImageDraw.ImageDraw, cx: float, base: float) -> None:
    """The Elizabeth Tower with its clock at midnight, and a low run of the Houses of Parliament to its right."""
    # Parliament: a long low roofline with little pinnacles
    d.rectangle([cx + 8, base - 13, cx + 78, base], fill=MID)
    for px in range(int(cx) + 12, int(cx) + 78, 7):
        d.polygon([(px - 2, base - 13), (px + 2, base - 13), (px, base - 18)], fill=MID)
    for wx in range(int(cx) + 12, int(cx) + 76, 5):
        d.line([(wx, base - 10), (wx, base - 4)], fill=BLACK, width=1)
    # tower shaft
    d.rectangle([cx - 7, base - 22, cx + 7, base], fill=WHITE)
    for lx in (cx - 3, cx + 3):
        d.line([(lx, base - 20), (lx, base - 2)], fill=MID, width=1)
    # clock stage, a little wider
    top = base - 39
    d.rectangle([cx - 9, top, cx + 9, base - 22], fill=WHITE)
    fy = top + 8.5
    d.ellipse([cx - 7, fy - 7, cx + 7, fy + 7], fill=BLACK)
    d.ellipse([cx - 6, fy - 6, cx + 6, fy + 6], fill=LIGHT)
    for a in range(0, 360, 90):  # 12, 3, 6, 9 marks
        r = math.radians(a)
        d.line([(cx + math.sin(r) * 4.5, fy - math.cos(r) * 4.5), (cx + math.sin(r) * 6, fy - math.cos(r) * 6)],
               fill=BLACK, width=1)
    d.line([(cx, fy), (cx, fy - 5.5)], fill=BLACK, width=1)  # minute hand at 12
    d.line([(cx, fy), (cx, fy - 3.5)], fill=BLACK, width=2)  # hour hand at 12
    d.point((cx, fy), fill=WHITE)
    # belfry with arches, then the spire and corner pinnacles
    d.rectangle([cx - 8, top - 5, cx + 8, top], fill=WHITE)
    for ax in (cx - 4, cx, cx + 4):
        d.line([(ax, top - 4), (ax, top - 1)], fill=MID, width=1)
    d.polygon([(cx - 8, top - 5), (cx + 8, top - 5), (cx, top - 14)], fill=WHITE)
    for px in (cx - 8, cx + 8):
        d.line([(px, top - 5), (px, top - 8)], fill=WHITE, width=2)


def _firework(d: ImageDraw.ImageDraw, x: float, y: float, r: float, rng: random.Random) -> None:
    n = rng.choice([10, 12, 14])
    for i in range(n):
        a = 2 * math.pi * i / n + rng.uniform(-0.1, 0.1)
        inner, outer = r * 0.3, r * rng.uniform(0.8, 1.0)
        d.line([(x + math.cos(a) * inner, y + math.sin(a) * inner), (x + math.cos(a) * outer, y + math.sin(a) * outer)],
               fill=rng.choice([WHITE, LIGHT]), width=1)
        d.point((x + math.cos(a) * (outer + 2), y + math.sin(a) * (outer + 2)), fill=WHITE)


def _champagne(d: ImageDraw.ImageDraw, base: tuple[float, float], angle: float, rng: random.Random) -> None:
    """A champagne bottle from the middle of its base, its neck pointing at `angle`, mid-pop: the cork flying off
    and a spray of foam and bubbles."""
    ux, uy = math.cos(angle), math.sin(angle)
    px, py = -uy, ux

    def at(along: float, across: float) -> tuple[float, float]:
        return base[0] + ux * along + px * across, base[1] + uy * along + py * across

    outline = [(0, -7), (26, -7), (32, -3), (44, -3), (44, 3), (32, 3), (26, 7), (0, 7)]
    d.polygon([at(a, c) for a, c in outline], fill=WHITE)
    d.polygon([at(a, c) for a, c in [(7, -7), (18, -7), (18, 7), (7, 7)]], fill=MID)      # label
    d.polygon([at(a, c) for a, c in [(9, -4), (16, -4), (16, 4), (9, 4)]], fill=LIGHT)
    d.polygon([at(a, c) for a, c in [(35, -3.5), (44, -3.5), (44, 3.5), (35, 3.5)]], fill=LIGHT)  # foil
    # the cork, in flight, with motion lines behind it
    d.polygon([at(a, c) for a, c in [(74, -4), (84, -5), (84, 5), (74, 4)]], fill=WHITE)
    d.line([at(84, -5), at(84, 5)], fill=MID, width=1)
    for c in (-6, 0, 6):
        d.line([at(64, c), at(71, c)], fill=LIGHT, width=1)
    # foam spray and bubbles, in a cone out of the neck
    for _ in range(30):
        along = rng.uniform(46, 64)
        spread = (along - 40) * 0.6
        x, y = at(along, rng.uniform(-spread, spread))
        r = rng.uniform(0.8, 2.6)
        if rng.random() < 0.5:
            d.ellipse([x - r, y - r, x + r, y + r], outline=WHITE)
        else:
            d.ellipse([x - r, y - r, x + r, y + r], fill=rng.choice([WHITE, LIGHT]))


def _new_year(d: ImageDraw.ImageDraw, message: str, font: ImageFont.FreeTypeFont, width: int, height: int,
              rng: random.Random) -> None:
    d.text((width / 2 + 4, height / 2), message, font=font, fill=WHITE, anchor="mm")
    _big_ben(d, 26, height)
    _firework(d, 132, 15, 11, rng)
    _firework(d, 160, 34, 7, rng)
    _firework(d, 112, 36, 5, rng)
    _champagne(d, (width - 18, height - 9), math.radians(-148), rng)
