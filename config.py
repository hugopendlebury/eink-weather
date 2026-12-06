"""Reads config.toml: the place to forecast for and the birthdays to celebrate."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

DEFAULT_PATH = Path(__file__).with_name("config.toml")


@dataclass(frozen=True)
class Birthday:
    month: int
    day: int
    name: str
    hearts: bool = False

    def falls_on(self, today: date) -> bool:
        if (today.month, today.day) == (self.month, self.day):
            return True
        # a 29 February birthday is celebrated on the 28th in other years
        leap = today.year % 4 == 0 and (today.year % 100 != 0 or today.year % 400 == 0)
        return (self.month, self.day) == (2, 29) and not leap and (today.month, today.day) == (2, 28)


@dataclass(frozen=True)
class Config:
    name: str
    lat: float
    lon: float
    birthdays: list[Birthday] = field(default_factory=list)

    @property
    def location(self) -> dict:
        return {"name": self.name, "lat": self.lat, "lon": self.lon}


def _day_month(text: str, where: str) -> tuple[int, int]:
    """ "dd-mm" -> (month, day), checked against a leap year so 29-02 is allowed."""
    try:
        day_s, month_s = text.strip().split("-")
        day, month = int(day_s), int(month_s)
        date(2000, month, day)
    except ValueError:
        raise ValueError(f'{where}: date must be "dd-mm", e.g. "28-09", not {text!r}') from None
    return month, day


def load(path: str | Path = DEFAULT_PATH) -> Config:
    path = Path(path)
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    loc = raw.get("location") or {}
    try:
        name, lat, lon = str(loc["name"]), float(loc["lat"]), float(loc["lon"])
    except KeyError as e:
        raise ValueError(f"{path}: [location] needs name, lat and lon (missing {e})") from None
    if not -90 <= lat <= 90 or not -180 <= lon <= 360:
        raise ValueError(f"{path}: lat must be -90..90 and lon -180..180, not {lat}, {lon}")
    birthdays = []
    if "birthday" in loc or "birthdays" in loc:
        raise ValueError(f"{path}: birthdays must come after [location] as [[birthday]] blocks, not inside it")
    for i, b in enumerate(raw.get("birthday") or []):
        where = f"{path}: birthday #{i + 1}"
        if "date" not in b or not str(b.get("name", "")).strip():
            raise ValueError(f'{where} needs date = "dd-mm" and a name')
        month, day = _day_month(str(b["date"]), where)
        birthdays.append(Birthday(month, day, str(b["name"]).strip(), b.get("style") == "hearts"))
    return Config(name, lat, lon, birthdays)
