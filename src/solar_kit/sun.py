"""How much a panel should make: sun position, sunlight on a tilted roof, and where the sunlight data comes from.

Only the rough area leaves the computer: the centre of a 1 degree square (NASA) or a place rounded to about 5 km
(satellite). Never the readings.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import numpy as np

NASA = "https://power.larc.nasa.gov/api/temporal/hourly/point"
SATELLITE = "https://satellite-api.open-meteo.com/v1/archive"
SOURCES = {"satellite": "EUMETSAT CM SAF SARAH3 satellite data through Open-Meteo.com (CC BY 4.0)",
           "nasa": "NASA POWER"}
HOUR = np.timedelta64(1, "h")


def covered(lat: float, lon: float) -> bool:
    """The European satellite sees Europe, Africa and the east of South America."""
    return abs(lat) <= 65 and abs(lon) <= 65


def position(hours: np.ndarray, lat: float, lon: float) -> tuple[np.ndarray, np.ndarray]:
    """Elevation and azimuth of the sun (degrees, azimuth from north) in the middle of each hour. hours: UTC."""
    n = (hours - np.datetime64("2000-01-01T12", "h")) / np.timedelta64(1, "D") + 0.5 / 24
    rad = np.radians
    mean, anomaly = 280.460 + 0.9856474 * n, rad(357.528 + 0.9856003 * n)
    long = rad(mean + 1.915 * np.sin(anomaly) + 0.020 * np.sin(2 * anomaly))
    tilt = rad(23.439 - 0.0000004 * n)
    right = np.arctan2(np.cos(tilt) * np.sin(long), np.cos(long))
    decl = np.arcsin(np.sin(tilt) * np.sin(long))
    sidereal = 15 * (6.697375 + 0.0657098242 * n + ((n + 0.5) % 1) * 24)
    angle = rad(sidereal + lon) - right
    la = rad(lat)
    el = np.arcsin(np.sin(la) * np.sin(decl) + np.cos(la) * np.cos(decl) * np.cos(angle))
    az = np.arctan2(-np.sin(angle), np.tan(decl) * np.cos(la) - np.sin(la) * np.cos(angle))
    return np.degrees(el), np.degrees(az) % 360


def _split(ghi: np.ndarray, el: np.ndarray, extra: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Direct and diffuse sunlight from the total (Erbs, Klein and Duffie, 1982)."""
    s = np.sin(np.radians(el))
    kt = np.clip(ghi / np.maximum(extra * np.maximum(s, 0.065), 1), 0, 1)
    f = np.where(kt <= 0.22, 1 - 0.09 * kt,
                 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4)
    f = np.where(kt > 0.8, 0.165, f)
    dhi = f * ghi
    dni = np.where(el > 3, (ghi - dhi) / np.maximum(s, 0.05), 0)
    return np.clip(dni, 0, 1100), dhi


def on_panel(hours, el, az, tilt: float, facing: float, light: dict[str, np.ndarray]):
    """What 1 kWp would make in each hour without any losses, in Wh, and the share of it that is direct sun.
    (Hay and Davies sky; warm panels make less.)"""
    ghi, temp = np.nan_to_num(light["ghi"]), light["temp"]
    day = (hours.astype("datetime64[D]") - hours.astype("datetime64[Y]")).astype(int)
    extra = 1366.1 * (1 + 0.033 * np.cos(2 * np.pi * day / 365))
    s = np.sin(np.radians(el))
    if "dhi" in light:
        dhi = np.nan_to_num(light["dhi"])
        dni = np.clip(np.nan_to_num(light["direct"]) / np.maximum(s, 0.05), 0, 1100) * (el > 0)
    else:
        dni, dhi = _split(ghi, el, extra)
    b, turn = np.radians(tilt), np.radians(az - facing)
    aoi = np.maximum(s * np.cos(b) + np.cos(np.radians(el)) * np.sin(b) * np.cos(turn), 0) * (el > 0)
    clear = np.clip(dni / extra, 0, 1)
    sky = dhi * (clear * aoi / np.maximum(s, 0.01745) + (1 - clear) * (1 + np.cos(b)) / 2)
    total = np.clip(dni * aoi + sky + ghi * 0.25 * (1 - np.cos(b)) / 2, 0, 1300)
    out = total * (1 - 0.004 * (temp + 0.03 * total - 25))
    direct = (dni + dhi * clear / np.maximum(s, 0.01745)) * aoi / np.maximum(total, 1)
    return np.where(np.isnan(light["ghi"]), np.nan, out), np.clip(direct, 0, 1)


def _get(url: str, params: dict, tries: int = 4) -> dict:
    import certifi  # the Python from python.org finds no certificates on a Mac without it

    context = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or certifi.where())
    host = url.split("/")[2]
    why = ""
    for k in range(tries):
        try:
            full = f"{url}?{urllib.parse.urlencode(params)}"
            q = urllib.request.Request(full, headers={"User-Agent": "solar-ai-kit"})
            with urllib.request.urlopen(q, timeout=90, context=context) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            why = f"code {e.code}: {e.read()[:200].decode(errors='replace')}"
            if e.code == 429:
                raise ValueError(f"The free daily limit of {host} is reached. Try again tomorrow.") from None
            if e.code in (400, 422):
                break
        except (OSError, ValueError) as e:
            why = str(getattr(e, "reason", e))[:200]
        if k < tries - 1:
            time.sleep(2 * 3**k)
    raise ValueError(f"No sunlight data: {host} does not answer ({why}).")


def _year(kind: str, lat: float, lon: float, year: int, today: date) -> dict[str, list]:
    first, last = date(year, 1, 1), min(date(year, 12, 31), today - timedelta(days=1))
    if kind == "satellite":
        j = _get(SATELLITE, {"latitude": lat, "longitude": lon, "start_date": first, "end_date": last,
                             "hourly": "shortwave_radiation,direct_radiation,diffuse_radiation",
                             "models": "eumetsat_sarah3"})["hourly"]
        # each value is the mean of the hour before its time
        hours = [str(np.datetime64(t, "h") - HOUR) for t in j["time"]]
        return {"time": hours, "ghi": j["shortwave_radiation"], "direct": j["direct_radiation"],
                "dhi": j["diffuse_radiation"]}
    names = {"nasa": "ALLSKY_SFC_SW_DWN", "temp": "T2M"}
    j = _get(NASA, {"parameters": names[kind], "community": "RE", "latitude": lat, "longitude": lon,
                    "start": f"{first:%Y%m%d}", "end": f"{last:%Y%m%d}", "format": "JSON", "time-standard": "UTC"})
    v = j["properties"]["parameter"][names[kind]]
    return {"time": [f"{t[:4]}-{t[4:6]}-{t[6:8]}T{t[8:]}" for t in v],
            {"nasa": "ghi", "temp": "temp"}[kind]: [None if x <= -900 else x for x in v.values()]}


def _load(kind: str, lat: float, lon: float, hours: np.ndarray, home: Path, today: date) -> dict[str, np.ndarray]:
    """From the folder on this computer if it is there, else from the internet."""
    out: dict[str, np.ndarray] = {}
    first, last = (int(str(h)[:4]) for h in (hours[0], hours[-1]))
    for year in range(first, min(last + 1, today.year) + 1):  # +1: the first hour of a year can be in the next file
        path = home / "sunlight" / f"{kind}_{lat:g}_{lon:g}_{year}.json"
        saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        if not saved or not (saved["complete"] or saved["fetched"] == str(today)):
            data = _year(kind, lat, lon, year, today)
            values = next(v for k, v in data.items() if k != "time")
            saved = {"fetched": str(today), "data": data,
                     "complete": year < today.year and bool(values) and values[-1] is not None}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(saved), encoding="utf-8")
        t = np.array(saved["data"]["time"], "datetime64[h]")
        place = (t - hours[0]).astype(int)
        ok = (place >= 0) & (place < len(hours))
        for k, v in saved["data"].items():
            if k != "time":
                out.setdefault(k, np.full(len(hours), np.nan))[place[ok]] = np.array(v, float)[ok]
    return out


def _fill(temp: np.ndarray) -> np.ndarray:
    """The last days have no temperature yet: use the same hour of the days before."""
    t = np.append(temp, np.full(-len(temp) % 24, np.nan)).reshape(-1, 24)
    for d in np.flatnonzero(np.isnan(t).any(axis=1)):
        before = t[max(d - 14, 0):d]
        gap = np.isnan(t[d])
        t[d, gap] = np.nan_to_num(np.nanmean(before, axis=0)[gap], nan=15.0) if len(before) else 15.0
    return t.ravel()[:len(temp)]


def sunlight(hours: np.ndarray, lat: float, lon: float, source: str, home: Path,
             today: date | None = None) -> dict[str, np.ndarray]:
    """Sunlight in W/m2 and air temperature for every hour (UTC)."""
    today = today or date.today()
    cell = (float(np.floor(lat)) + 0.5, float(np.floor(lon)) + 0.5)
    place = (round(round(lat * 20) / 20, 2), round(round(lon * 20) / 20, 2)) if source == "satellite" else cell
    light = _load(source, *place, hours, home, today)
    if np.isnan(light["ghi"]).all():
        raise ValueError(f"No sunlight data from {SOURCES[source]} for this place and time."
                         + (" Try --sunlight nasa" if source == "satellite" else ""))
    light["temp"] = _fill(_load("temp", *cell, hours, home, today)["temp"])
    return light
