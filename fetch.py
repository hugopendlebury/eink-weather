"""Fetch a point forecast for one location from ECMWF IFS open data with gribtoarrow.

Only the messages that are needed are downloaded: gribtoarrow reads each step's ECMWF ``.index`` file and
fetches the byte ranges of the selected parameters (about 3 MB per step instead of about 120 MB).

    python fetch.py --out site/weather.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pyarrow as pa
from gribtoarrow import GribReader

import config

try:  # use the OS trust store when available (e.g. behind a TLS-inspecting proxy); optional
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass


BASE = "https://data.ecmwf.int/forecasts"
# 2 m temperature, 10 m wind, 10 m gust (max since the previous step), total precipitation (accumulated
# since the start, m), total cloud cover, mean sea level pressure.
PARAMS = ["2t", "10u", "10v", "10fg", "tp", "tcc", "msl"]

# Ensemble (ENS, 50 perturbed members + control): only total precipitation, every 6 h, for the chance of rain.
ENS_STEPS = list(range(6, 145, 6))
WET_6H_MM = 0.2   # a 6 h period counts as wet from this amount
WET_DAY_MM = 1.0  # a day counts as wet from this amount


def steps_for(run_hour: int) -> list[int]:
    """Steps (hours) to read: 3-hourly for the first 3 days, then 6-hourly. 06/18z runs stop at 90 h."""
    if run_hour in (0, 12):
        return list(range(0, 73, 3)) + list(range(78, 145, 6))
    return list(range(0, 91, 3))


def step_url(run: datetime, step: int) -> str:
    return f"{BASE}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/oper/{run:%Y%m%d%H}0000-{step}h-oper-fc.grib2"


def ens_url(run: datetime, step: int) -> str:
    return f"{BASE}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/enfo/{run:%Y%m%d%H}0000-{step}h-enfo-ef.grib2"


def exists(url: str, timeout: float = 20) -> bool:
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except (urllib.error.URLError, TimeoutError):
        return False


def latest_run(now: datetime) -> datetime:
    """The newest run whose last step's index is published (runs appear 6-8 h after their start)."""
    run = now.replace(minute=0, second=0, microsecond=0, hour=now.hour - now.hour % 6)
    for _ in range(8):
        last = steps_for(run.hour)[-1]
        if exists(step_url(run, last).rsplit(".", 1)[0] + ".index"):
            return run
        run -= timedelta(hours=6)
    raise RuntimeError("No complete ECMWF open data run found in the last 48 h")


def read_step(run: datetime, step: int, locations: pa.Table) -> dict[str, float]:
    """The value of every parameter at the location, for one step."""
    reader = GribReader.from_url(step_url(run, step), where={"param": PARAMS}, max_workers=4).with_locations(locations)
    values: dict[str, float] = {}
    for message in reader:
        table = message.get_data_with_locations()
        if table.num_rows:
            values[message.get_short_name()] = table.column("value")[0].as_py()
    return values


def latest_ens_run(now: datetime) -> datetime | None:
    run = now.replace(minute=0, second=0, microsecond=0, hour=now.hour - now.hour % 6)
    for _ in range(8):
        if exists(ens_url(run, ENS_STEPS[-1]).rsplit(".", 1)[0] + ".index"):
            return run
        run -= timedelta(hours=6)
    return None


def read_ens_step(run: datetime, step: int, locations: pa.Table) -> dict[int, float]:
    """Accumulated precipitation (m) at the location for every ensemble member (0 = control), for one step."""
    reader = GribReader.from_url(ens_url(run, step), where={"param": "tp", "type": ["cf", "pf"]},
                                 max_workers=4).with_locations(locations)
    members: dict[int, float] = {}
    for message in reader:
        table = message.get_data_with_locations()
        if table.num_rows:
            members[int(message.try_get_key("number") or 0)] = table.column("value")[0].as_py()
    return members


def percentile(values: list[float], q: float) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


def build_ensemble(run: datetime, tp: dict[int, dict[int, float]]) -> dict:
    """Chance of rain per 6 h and per (UTC) day: the share of ensemble members above a threshold."""
    tp = {0: {m: 0.0 for m in tp[ENS_STEPS[0]]}, **tp}
    members = sorted(set.intersection(*(set(v) for v in tp.values())))

    def amounts(a: int, b: int) -> list[float]:
        return [max(0.0, (tp[b][m] - tp[a][m]) * 1000.0) for m in members]

    def iso(step: int) -> str:
        return (run + timedelta(hours=step)).isoformat().replace("+00:00", "Z")

    steps = sorted(tp)
    intervals = []
    for a, b in zip(steps, steps[1:]):
        mm = amounts(a, b)
        intervals.append({
            "start": iso(a), "end": iso(b),
            "chance": round(sum(x >= WET_6H_MM for x in mm) / len(mm), 3),
            "median_mm": round(percentile(mm, 0.5), 2),
            "p90_mm": round(percentile(mm, 0.9), 2),
        })
    days = []
    first_midnight = (run + timedelta(days=1)).replace(hour=0)
    day_starts = [run] + [first_midnight + timedelta(days=i) for i in range(7)]
    for start in day_starts:
        a = int((start - run).total_seconds() // 3600)
        b = int((start.replace(hour=0) + timedelta(days=1) - run).total_seconds() // 3600)
        if a not in tp or b not in tp or b - a < 12:
            continue
        mm = amounts(a, b)
        days.append({
            "date": f"{start:%Y-%m-%d}", "from": iso(a), "to": iso(b),
            "chance": round(sum(x >= WET_DAY_MM for x in mm) / len(mm), 3),
            "median_mm": round(percentile(mm, 0.5), 2),
            "p90_mm": round(percentile(mm, 0.9), 2),
        })
    return {
        "model": "ECMWF ENS 0.25° open data",
        "run": iso(0),
        "members": len(members),
        "wet_6h_mm": WET_6H_MM,
        "wet_day_mm": WET_DAY_MM,
        "intervals": intervals,
        "days": days,
    }


def build_series(run: datetime, raw: dict[int, dict[str, float]]) -> list[dict]:
    """Converts units and turns accumulated precipitation into per-interval amounts."""
    series = []
    prev_step, prev_tp = 0, 0.0
    for step in sorted(raw):
        v = raw[step]
        u, w = v.get("10u"), v.get("10v")
        speed = math.hypot(u, w) if u is not None and w is not None else None
        # Meteorological direction: where the wind blows *from*, degrees clockwise from north.
        direction = (math.degrees(math.atan2(-u, -w)) + 360) % 360 if speed else None
        tp = v.get("tp")
        precip = None
        if tp is not None:
            precip = max(0.0, (tp - prev_tp) * 1000.0) if step else 0.0
            prev_tp = tp
        tcc = v.get("tcc")
        if tcc is not None and tcc <= 1.0:
            tcc *= 100.0  # fraction -> %
        series.append({
            "time": (run + timedelta(hours=step)).isoformat().replace("+00:00", "Z"),
            "step": step,
            "hours": step - prev_step,  # length of the interval the precipitation / gust covers
            "temp_c": round(v["2t"] - 273.15, 2) if "2t" in v else None,
            "wind_ms": round(speed, 2) if speed is not None else None,
            "wind_dir": round(direction) if direction is not None else None,
            "gust_ms": round(v["10fg"], 2) if "10fg" in v else None,
            "precip_mm": round(precip, 2) if precip is not None else None,
            "cloud_pct": round(tcc) if tcc is not None else None,
            "pressure_hpa": round(v["msl"] / 100.0, 1) if "msl" in v else None,
        })
        prev_step = step
    return series


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="site/weather.json")
    parser.add_argument("--no-ensemble", action="store_true", help="Skip the chance of rain (about 450 MB less)")
    parser.add_argument("--config", default=str(config.DEFAULT_PATH), help="Settings file (default: config.toml)")
    parser.add_argument("--run", help="Run to read, e.g. 2026120600 (default: the latest complete run)")
    args = parser.parse_args(argv)

    now = datetime.now(timezone.utc)
    run = (datetime.strptime(args.run, "%Y%m%d%H").replace(tzinfo=timezone.utc) if args.run else latest_run(now))
    print(f"ECMWF IFS {run:%Y-%m-%d %H}z", file=sys.stderr)

    cfg = config.load(args.config)
    print(f"{cfg.name}: {cfg.lat:.3f}, {cfg.lon:.3f}", file=sys.stderr)
    locations = pa.table({"name": [cfg.name], "lat": [cfg.lat], "lon": [cfg.lon]})
    steps = steps_for(run.hour)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = dict(zip(steps, pool.map(lambda s: read_step(run, s, locations), steps)))

    series = build_series(run, results)
    extended_from = None
    if run.hour in (6, 18):
        # 06/18z runs stop at 90 h: continue the days ahead with the 00/12z run before it, which reaches 144 h
        prev = run - timedelta(hours=6)
        last = run + timedelta(hours=steps[-1])
        # from the step at the end of this run (the base for precipitation differences) onwards
        ext_steps = [s for s in steps_for(prev.hour) if prev + timedelta(hours=s) >= last]
        try:
            with ThreadPoolExecutor(max_workers=6) as pool:
                ext = dict(zip(ext_steps, pool.map(lambda s: read_step(prev, s, locations), ext_steps)))
            ext_series = build_series(prev, ext)[1:]  # the first row only provides the precipitation base
            for row in ext_series:
                row["run"] = prev.isoformat().replace("+00:00", "Z")
            series += ext_series
            extended_from = prev.isoformat().replace("+00:00", "Z")
            print(f"extended to {ext_series[-1]['time']} with the {prev:%H}z run", file=sys.stderr)
        except Exception as e:
            print(f"could not extend with the {prev:%H}z run: {e!r}", file=sys.stderr)

    ensemble = None
    if not args.no_ensemble:
        ens_run = latest_ens_run(now)
        if ens_run is None:
            print("no complete ENS run, skipping the chance of rain", file=sys.stderr)
        else:
            print(f"ECMWF ENS {ens_run:%Y-%m-%d %H}z", file=sys.stderr)
            try:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    tp = dict(zip(ENS_STEPS, pool.map(lambda s: read_ens_step(ens_run, s, locations), ENS_STEPS)))
                ensemble = build_ensemble(ens_run, tp)
            except Exception as e:  # the deterministic forecast is still worth publishing
                print(f"ensemble failed, skipping the chance of rain: {e!r}", file=sys.stderr)

    doc = {
        "location": cfg.location,
        "model": "ECMWF IFS 0.25° open data",
        "run": run.isoformat().replace("+00:00", "Z"),
        "generated": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "extended_from": extended_from,
        "series": series,
        "ensemble": ensemble,
    }
    with open(args.out, "w") as f:
        json.dump(doc, f, indent=1)
    print(f"wrote {args.out}: {len(doc['series'])} steps", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
