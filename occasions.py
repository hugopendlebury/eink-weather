"""Festive headers for special days: drawn in white and greys on the black 600x56 header bar.

Edit OCCASIONS to add days or names; render.py calls draw_header() on those days instead of the usual header.
"""

from __future__ import annotations

import math
import random
from datetime import date

from PIL import ImageDraw, ImageFont

WHITE, LIGHT, MID, BLACK = 255, 204, 136, 0

# (month, day) -> (kind, message)
OCCASIONS: dict[tuple[int, int], tuple[str, str]] = {
    (2, 14): ("birthday-hearts", "Happy Birthday!"),  # also Valentine's Day, hence the hearts
    (7, 1): ("birthday", "Happy Birthday!"),
    (9, 28): ("birthday", "Happy Birthday!"),
    (12, 25): ("christmas", "Merry Christmas!"),
}


def occasion(day: date) -> tuple[str, str] | None:
    return OCCASIONS.get((day.month, day.day))


def draw_header(d: ImageDraw.ImageDraw, kind: str, message: str, font: ImageFont.FreeTypeFont,
                width: int, height: int, seed: int) -> None:
    rng = random.Random(seed)
    d.rectangle([0, 0, width, height], fill=BLACK)
    if kind == "christmas":
        _christmas(d, message, font, width, height, rng)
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
