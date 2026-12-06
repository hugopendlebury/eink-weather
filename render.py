"""Render weather.json as a 16-grey PNG for a 6" E Ink Pearl screen (Sony PRS-T1): 600x800 portrait or 800x600 landscape.

    python render.py --json site/weather.json --out site/weather.png
    python render.py --orientation landscape --out site/weather-landscape.png
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

import config
from occasions import draw_header, occasion

W, H = 600, 800
TZ = ZoneInfo("Europe/London")
BLACK, DARK, MID, LIGHT, WHITE = 0, 68, 136, 204, 255
MPH = 2.236936

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def font(size: int) -> ImageFont.FreeTypeFont:
    # Liberation Sans (Linux, fonts-liberation) has the same metrics as Arial (macOS): identical layout on both
    for path in ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                 "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def bold(size: int) -> ImageFont.FreeTypeFont:
    for path in ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return font(size)


def local(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ)


def compass(deg: float | None) -> str:
    return "" if deg is None else COMPASS[int((deg + 11.25) % 360 // 22.5)]


def describe(cloud: float | None, rain: float | None, hours: int) -> str:
    rate = (rain or 0) / max(hours, 1)
    if rate >= 2:
        return "Heavy rain"
    if rate >= 0.5:
        return "Rain"
    if rate >= 0.1:
        return "Light rain"
    if cloud is None:
        return ""
    if cloud >= 85:
        return "Overcast"
    if cloud >= 55:
        return "Cloudy"
    if cloud >= 25:
        return "Partly cloudy"
    return "Clear"


# --- simple icons -----------------------------------------------------------------------------------

def sun(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int) -> None:
    for i in range(8):
        a = i * math.pi / 4
        d.line([(cx + math.cos(a) * r * 1.3, cy + math.sin(a) * r * 1.3),
                (cx + math.cos(a) * r * 1.8, cy + math.sin(a) * r * 1.8)], fill=BLACK, width=max(2, r // 6))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=BLACK, width=max(2, r // 6), fill=WHITE)


def cloud(d: ImageDraw.ImageDraw, cx: int, cy: int, s: int, fill: int = WHITE) -> None:
    w = max(2, s // 12)
    parts = [(-0.55, 0.05, 0.38), (0.0, -0.2, 0.5), (0.55, 0.05, 0.38)]
    for dx, dy, r in parts:
        d.ellipse([cx + (dx - r) * s, cy + (dy - r) * s, cx + (dx + r) * s, cy + (dy + r) * s], outline=BLACK, width=w)
    d.rounded_rectangle([cx - 0.93 * s, cy - 0.05 * s, cx + 0.93 * s, cy + 0.43 * s], radius=int(0.24 * s),
                        outline=BLACK, width=w)
    for dx, dy, r in parts:  # erase inner outlines
        rr = r - w / s
        d.ellipse([cx + (dx - rr) * s, cy + (dy - rr) * s, cx + (dx + rr) * s, cy + (dy + rr) * s], fill=fill)
    d.rectangle([cx - 0.93 * s + w, cy - 0.05 * s, cx + 0.93 * s - w, cy + 0.43 * s - w], fill=fill)


def icon(d: ImageDraw.ImageDraw, cx: int, cy: int, s: int, kind: str) -> None:
    if kind == "Clear":
        sun(d, cx, cy, int(s * 0.5))
        return
    if kind == "Partly cloudy":
        sun(d, cx - int(s * 0.35), cy - int(s * 0.3), int(s * 0.38))
    cloud(d, cx, cy, s, fill=LIGHT if kind in ("Overcast", "Heavy rain") else WHITE)
    if "rain" in kind.lower():
        n = 5 if kind == "Heavy rain" else 3
        for i in range(n):
            x = cx - 0.6 * s + i * (1.2 * s / max(n - 1, 1))
            d.line([(x, cy + 0.6 * s), (x - 0.15 * s, cy + 0.95 * s)], fill=BLACK, width=max(2, s // 12))


# --- drawing ----------------------------------------------------------------------------------------

def daily(series: list[dict]) -> "OrderedDict[str, dict]":
    days: OrderedDict[str, dict] = OrderedDict()
    for r in series:
        t = local(r["time"])
        key = t.strftime("%a %d")
        day = days.setdefault(key, {"temps": [], "rain": 0.0, "gust": 0.0, "cloud": [], "wind": [],
                                    "date": t.strftime("%Y-%m-%d")})
        if r["temp_c"] is not None:
            day["temps"].append(r["temp_c"])
        day["rain"] += r["precip_mm"] or 0
        day["gust"] = max(day["gust"], r["gust_ms"] or 0)
        if r["cloud_pct"] is not None and 7 <= t.hour <= 19:
            day["cloud"].append(r["cloud_pct"])
        if r["wind_ms"] is not None:
            day["wind"].append(r["wind_ms"])
    return days


def nice_max(v: float) -> float:
    for m in (1, 2, 5, 10, 20, 50, 100):
        if v <= m:
            return float(m)
    return math.ceil(v / 50) * 50.0


def chart(d: ImageDraw.ImageDraw, doc: dict, temp_box: tuple[int, int, int, int],
          rain_box: tuple[int, int, int, int], hours: int = 48) -> None:
    """Temperature line, and under it on the same time axis: the chance of rain (grey columns, 0-100 %, right axis)
    and the forecast amount (black bars, mm per 3 h, left axis)."""
    series = doc["series"]
    x0, y0, x1, y1 = temp_box
    _, r0, _, r1 = rain_box
    start = local(series[0]["time"])
    end = start + timedelta(hours=hours)
    rows = [r for r in series if local(r["time"]) <= end]
    temps = [r["temp_c"] for r in rows if r["temp_c"] is not None]
    if len(rows) < 2 or not temps:
        return
    lo, hi = math.floor(min(temps)) - 1, math.ceil(max(temps)) + 1
    span = (end - start).total_seconds()

    def tx(t: datetime) -> float:
        return x0 + min(max((t - start).total_seconds() / span, 0.0), 1.0) * (x1 - x0)

    fx = lambda r: tx(local(r["time"]))  # noqa: E731
    fy = lambda t: y1 - (t - lo) / (hi - lo) * (y1 - y0)  # noqa: E731
    small = font(15)

    # --- temperature panel
    step = 2 if hi - lo <= 12 else 5
    for t in range(int(math.ceil(lo / step) * step), int(hi) + 1, step):
        d.line([(x0, fy(t)), (x1, fy(t))], fill=LIGHT, width=1)
        d.text((x0 - 6, fy(t)), f"{t}°", font=small, fill=BLACK, anchor="rm")
    pts = [(fx(r), fy(r["temp_c"])) for r in rows if r["temp_c"] is not None]
    d.line(pts, fill=BLACK, width=4, joint="curve")

    # --- rain panel: chance (ensemble, per 6 h) behind amount (deterministic, per 3 h)
    ens = doc.get("ensemble")
    if ens:
        for iv in ens["intervals"]:
            a, b = local(iv["start"]), local(iv["end"])
            if a >= end or b <= start:
                continue
            top = r1 - iv["chance"] * (r1 - r0)
            if iv["chance"] > 0:
                d.rectangle([tx(a) + 1, top, tx(b) - 1, r1], fill=LIGHT)
    amounts = [(prev, r, r["precip_mm"] or 0) for prev, r in zip(rows, rows[1:])]
    max_mm = nice_max(max([2.0] + [a for _, _, a in amounts]))
    for prev, r, mm in amounts:
        if mm >= 0.05:
            left, right = fx(prev), fx(r)
            pad = (right - left) * 0.25
            d.rectangle([left + pad, r1 - mm / max_mm * (r1 - r0), right - pad, r1], fill=BLACK)
    for frac in (0.5,):
        y = r1 - frac * (r1 - r0)
        for xx in range(int(x0), int(x1), 6):
            d.point((xx, y), fill=MID)
    d.text((x0 - 6, r0), f"{max_mm:g}", font=small, fill=BLACK, anchor="rt")
    d.text((x0 - 6, r1), "0", font=small, fill=BLACK, anchor="rb")
    d.text((x0 - 6, (r0 + r1) / 2), "mm", font=small, fill=DARK, anchor="rm")
    if ens:
        for frac, label in ((1.0, "100%"), (0.5, "50%"), (0.0, "0%")):
            d.text((x1 + 4, r1 - frac * (r1 - r0)), label, font=small, fill=BLACK, anchor="lm")

    # --- shared: frames, midnight lines with day names, hour labels
    for box in (temp_box, rain_box):
        d.rectangle(box, outline=BLACK, width=2)
    t = start.replace(minute=0, second=0, microsecond=0)
    while t <= end:
        if t > start and t.hour == 0:
            for top, bottom in ((y0, y1), (r0, r1)):
                d.line([(tx(t), top), (tx(t), bottom)], fill=MID, width=1)
            d.text((tx(t) + 4, y0 + 2), t.strftime("%a"), font=small, fill=DARK)
        if t.hour % 6 == 0:
            d.text((tx(t), r1 + 4), t.strftime("%H"), font=small, fill=BLACK, anchor="mt")
        t += timedelta(hours=1)


def legend(d: ImageDraw.ImageDraw, doc: dict, x: int, y: int, right: int, compact: bool, hours: int = 48) -> None:
    small = font(15)
    series = doc["series"]
    start = local(series[0]["time"])
    total = sum(r["precip_mm"] or 0 for r in series if local(r["time"]) <= start + timedelta(hours=hours))
    d.rectangle([x, y - 5, x + 12, y + 7], fill=BLACK)
    d.text((x + 18, y + 1), "rain mm/3h", font=small, fill=BLACK, anchor="lm")
    x += 112
    if doc.get("ensemble"):
        ens = doc["ensemble"]
        d.rectangle([x, y - 5, x + 12, y + 7], fill=LIGHT, outline=MID)
        text = (f"chance ≥{ens['wet_6h_mm']:g} mm/6h" if compact
                else f"chance of rain (≥{ens['wet_6h_mm']:g} mm/6h, {ens['members']} runs)")
        d.text((x + 18, y + 1), text, font=small, fill=BLACK, anchor="lm")
    d.text((right, y + 1), f"48h total {total:.1f} mm", font=bold(15), fill=BLACK, anchor="rm")


# Bottom-right corner left blank (width, height in px) for the reader app to draw its battery level into;
# keep in step with BATTERY_W/BATTERY_H in android/src/eink/weather/BatteryBadge.java.
BATTERY_BOX = (88, 26)


@dataclass(frozen=True)
class Layout:
    """Where everything goes, for one screen orientation."""
    width: int
    height: int
    now_icon: tuple[int, int, int]          # centre x, centre y, size
    now_temp: tuple[int, int]               # left middle of the big temperature
    now_at: tuple[int, int]                 # "at 12:00"
    now_lines: tuple[int, int, int]         # x, first y, line spacing of the description lines
    chart_title: tuple[int, int]
    temp_box: tuple[int, int, int, int]
    rain_box: tuple[int, int, int, int]
    legend: tuple[int, int, int, bool]      # x, y, right edge, compact
    days_y: int
    days_cols: dict = field(default_factory=dict)  # column -> x; "bar" is the chance bar's width


PORTRAIT = Layout(
    width=600, height=800,
    now_icon=(110, 138, 70), now_temp=(215, 140), now_at=(215, 200), now_lines=(400, 92, 30),
    chart_title=(16, 222), temp_box=(56, 256, 552, 386), rain_box=(56, 396, 552, 470),
    legend=(20, 506, 584, False),
    days_y=528,
    days_cols={"day": 20, "icon": 140, "temps": 165, "rain": 285, "chance": 375, "bar": 70, "wind": 455},
)

LANDSCAPE = Layout(
    width=800, height=600,
    now_icon=(80, 122, 64), now_temp=(160, 124), now_at=(164, 184), now_lines=(24, 202, 29),
    chart_title=(380, 64), temp_box=(420, 98, 744, 210), rain_box=(420, 218, 744, 278),
    legend=(380, 312, 784, True),
    days_y=326,
    days_cols={"day": 24, "icon": 160, "temps": 190, "rain": 330, "chance": 455, "bar": 100, "wind": 610},
)


def render(doc: dict, today: date | None = None, layout: Layout = PORTRAIT, birthdays: list | None = None) -> Image.Image:
    L = layout
    W, H = L.width, L.height
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    series = doc["series"]
    run = local(doc["run"])
    now_utc = datetime.now(TZ)
    # current = the latest step that is not in the future (or the first step)
    current = series[0]
    for r in series:
        if local(r["time"]) <= now_utc:
            current = r
    nxt = next((r for r in series if r["step"] > current["step"]), current)

    # header
    today = today or now_utc.date()
    special = occasion(today, birthdays or [])
    if special:
        # shrink a long message (several names) so it stays clear of the poppers at each end
        size = 32
        while size > 18 and d.textlength(special[1], font=bold(size)) > W - 150:
            size -= 1
        draw_header(d, special[0], special[1], bold(size), W, 56, seed=today.toordinal())
    else:
        d.rectangle([0, 0, W, 56], fill=BLACK)
        d.text((16, 28), doc["location"]["name"], font=bold(32), fill=WHITE, anchor="lm")
        d.text((W - 16, 28), today.strftime("%a %d %b"), font=font(24), fill=WHITE, anchor="rm")

    # current conditions
    kind = describe(current["cloud_pct"], nxt["precip_mm"], nxt["hours"] or 3)
    icon(d, *L.now_icon, kind)
    d.text(L.now_temp, f"{current['temp_c']:.0f}°", font=bold(96), fill=BLACK, anchor="lm")
    x, y, dy = L.now_lines
    d.text((x, y), kind, font=bold(24), fill=BLACK)
    wind = current["wind_ms"] or 0
    d.text((x, y + dy), f"{compass(current['wind_dir'])} {wind * MPH:.0f} mph", font=font(22), fill=BLACK)
    if nxt["gust_ms"]:
        d.text((x, y + 2 * dy), f"gusts {nxt['gust_ms'] * MPH:.0f} mph", font=font(20), fill=DARK)
    ens = doc.get("ensemble")
    upcoming = [iv for iv in (ens["intervals"] if ens else []) if local(iv["end"]) > now_utc]
    if upcoming:
        d.text((x, y + 3 * dy), f"rain {upcoming[0]['chance'] * 100:.0f}% by {local(upcoming[0]['end']):%H:%M}",
               font=font(20), fill=DARK)
    elif current["pressure_hpa"]:
        d.text((x, y + 3 * dy), f"{current['pressure_hpa']:.0f} hPa", font=font(20), fill=DARK)
    d.text(L.now_at, f"at {local(current['time']):%H:%M}", font=font(18), fill=DARK)

    # 48 h chart
    d.text(L.chart_title, "Next 48 hours", font=bold(22), fill=BLACK)
    chart(d, doc, L.temp_box, L.rain_box)
    legend(d, doc, *L.legend)

    # daily summary
    c = L.days_cols
    ens_days = {x["date"]: x for x in (ens["days"] if ens else [])}
    y = L.days_y
    d.text((16, y), "Days ahead", font=bold(22), fill=BLACK)
    y += 34
    d.line([(16, y - 4), (W - 16, y - 4)], fill=BLACK, width=2)
    head = font(16)
    for label, key in (("day", "day"), ("low / high", "temps"), ("rain", "rain"), ("chance", "chance"),
                       ("wind / gust", "wind")):
        d.text((c[key], y), label, font=head, fill=DARK)
    y += 24
    days = daily(series)
    known = {day["date"] for day in days.values()}
    for date_, e in ens_days.items():  # days only the ensemble reaches
        if date_ not in known:
            t = datetime.strptime(date_, "%Y-%m-%d")
            days[t.strftime("%a %d")] = {"temps": [], "rain": 0.0, "gust": 0.0, "cloud": [], "wind": [], "date": date_}
    for name, day in list(days.items())[:5]:
        e = ens_days.get(day["date"])
        if len(day["temps"]) < 4 and not e:
            continue
        full = len(day["temps"]) >= 4  # the deterministic run covers enough of the day
        d.text((c["day"], y + 16), name, font=bold(21), fill=BLACK, anchor="lm")
        if full:
            kind = describe(sum(day["cloud"]) / len(day["cloud"]) if day["cloud"] else None,
                            e["median_mm"] if e else day["rain"], 24)
            icon(d, c["icon"], y + 14, 16, kind)
            d.text((c["temps"], y + 16), f"{min(day['temps']):.0f}°/{max(day['temps']):.0f}°", font=font(21),
                   fill=BLACK, anchor="lm")
        else:
            d.text((c["temps"], y + 16), "–", font=font(21), fill=DARK, anchor="lm")
        # ensemble median for the whole day where available (the deterministic run may stop part way through)
        mm = e["median_mm"] if e else day["rain"]
        d.text((c["rain"], y + 16), f"{mm:.1f} mm", font=font(21), fill=BLACK, anchor="lm")
        if e:
            chance = e["chance"] * 100
            bar_x, bar_w = c["chance"], c["bar"]
            d.rectangle([bar_x, y + 8, bar_x + bar_w, y + 24], outline=MID)
            d.rectangle([bar_x, y + 8, bar_x + bar_w * e["chance"], y + 24], fill=LIGHT if chance < 50 else MID)
            d.text((bar_x + bar_w / 2, y + 16), f"{chance:.0f}%", font=bold(15), fill=BLACK, anchor="mm")
        if full:
            mean_wind = sum(day["wind"]) / len(day["wind"]) if day["wind"] else 0
            d.text((c["wind"], y + 16), f"{mean_wind * MPH:.0f}/{day['gust'] * MPH:.0f} mph", font=font(21),
                   fill=BLACK, anchor="lm")
        y += 32
        d.line([(16, y - 2), (W - 16, y - 2)], fill=LIGHT, width=1)
    if ens:
        d.text((W // 2, y + 2), f"chance: share of {ens['members']} ensemble runs with ≥{ens['wet_day_mm']:g} mm in the"
               " day · rain: their median", font=font(13), fill=DARK, anchor="mt")

    # footer
    gen = local(doc["generated"])
    ext = ""
    if doc.get("extended_from"):
        first = next(r for r in series if r.get("run"))
        ext = f" · from {local(first['time']):%a}: {local(doc['extended_from']):%H}z run"
    # left-aligned, so the bottom-right corner stays blank for the reader's battery gauge
    text = f"{doc['model'].replace(' open data', '')} · run {run:%d %b %H:%M}{ext} · made {gen:%H:%M}"
    room = W - BATTERY_BOX[0] - 12 - 8
    size = 15
    while size > 11 and d.textlength(text, font=font(size)) > room:
        size -= 1
    d.text((12, H - 6), text, font=font(size), fill=DARK, anchor="lb")
    bw, bh = BATTERY_BOX
    d.rectangle([W - bw, H - bh, W - 1, H - 1], fill=WHITE)

    # quantise to the 16 grey levels the panel can show
    return img.point(lambda v: round(v / 17) * 17)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", default="site/weather.json", help="A path, or a URL such as the published "
                        "https://hugopendlebury.github.io/eink-weather/weather.json")
    parser.add_argument("--out", default="site/weather.png")
    parser.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait",
                        help="portrait: 600x800 (the reader upright); landscape: 800x600 (the reader on its side)")
    parser.add_argument("--config", default=str(config.DEFAULT_PATH), help="Settings file (default: config.toml)")
    parser.add_argument("--date", help="Pretend it is this day (YYYY-MM-DD), e.g. to preview a special day's header")
    args = parser.parse_args(argv)
    if args.json.startswith(("http://", "https://")):
        with urllib.request.urlopen(args.json, timeout=30) as r:
            doc = json.load(r)
    else:
        with open(args.json) as f:
            doc = json.load(f)
    age = datetime.now(TZ) - local(doc["generated"])
    if age > timedelta(hours=7):
        print(f"warning: {args.json} was made {age.total_seconds() / 3600:.0f} h ago; run fetch.py, or use "
              f"--json https://hugopendlebury.github.io/eink-weather/weather.json", file=sys.stderr)
    today = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else None
    layout = LANDSCAPE if args.orientation == "landscape" else PORTRAIT
    cfg = config.load(args.config)
    render(doc, today, layout, cfg.birthdays).save(args.out, optimize=True)
    print(f"wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
