"""From a file of production readings to findings: what is lost, since when, how much energy and how much money."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np

from . import engine, sun
from .readings import load

HOME = Path(".solar-kit")
STRICTNESS = {"sensitive": 0.8, "normal": 1.0, "careful": 1.25}
FACING = dict(zip("N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split(), np.arange(16) * 22.5, strict=True))
# made / ideal for the homes in the test (UK and Netherlands): 5, 10, 25, 50, 75, 90 and 95% of homes are below
LEVEL = {"satellite": (0.64, 0.71, 0.78, 0.82, 0.85, 0.87, 0.89), "nasa": (0.63, 0.70, 0.77, 0.83, 0.87, 0.90, 0.92)}
SHARES = (5, 10, 25, 50, 75, 90, 95)


def panels(text: str) -> tuple[float, float, float]:
    """'4.2,35,S' -> size in kWp, tilt and direction in degrees from north."""
    p = [x.strip() for x in text.split(",")]
    try:
        size, tilt = float(p[0]), float(p[1])
        facing = FACING[p[2].upper()] if p[2].upper() in FACING else float(p[2])
        if len(p) != 3:
            raise ValueError
    except (ValueError, IndexError):
        raise ValueError(f"Cannot read the panels '{text}'. Write size in kWp, tilt and direction: 4.2,35,S") from None
    if not (0 < size < 100_000 and 0 <= tilt <= 90 and 0 <= facing <= 360):
        raise ValueError(f"The panels '{text}' are not possible. Example: 4.2,35,S = 4.2 kWp, 35 degrees tilt, south.")
    return size, tilt, float(facing)


def place(text: str) -> tuple[float, float]:
    try:
        lat, lon = (float(x) for x in text.split(","))
        if abs(lat) > 90 or abs(lon) > 180:
            raise ValueError
    except ValueError:
        raise ValueError(f"Cannot read the place '{text}'. Write latitude,longitude, for example 45.46,9.19") from None
    return lat, lon


def _clock(made: np.ndarray, ideal: np.ndarray) -> int:
    """By how many hours production is later than the sun on this roof. 0 = fits."""
    a, b = np.nan_to_num(made), np.nan_to_num(ideal)
    if a.std() == 0:
        return 0
    fit = {k: np.corrcoef(np.roll(a, -k), b)[0, 1] for k in range(-12, 12)}
    best = max(fit, key=fit.get)
    return best if fit[best] > fit[0] + 0.02 else 0


def _notes(made, ideal, size, r: engine.Result, dates, to, source) -> list[str]:
    notes = []
    off = _clock(made, ideal)
    if off:
        notes.append(f"Production comes about {abs(off)} hour{'s' if abs(off) > 1 else ''} "
                     f"{'later' if off > 0 else 'earlier'} than expected. Check --timezone and the panels' direction.")
    if r.level > 1.05:
        notes.append("The system makes more than its size allows. Check the size in --panels and --unit.")
    empty = int((r.full[1:-1] < 0.3).sum())  # the first and last day are often cut
    if empty:
        notes.append(f"{empty} days have no or few readings. Some inverters write nothing when they are off, so look "
                     "at these days if they were not planned.")
    if to < len(dates):
        notes.append(f"Sunlight data ends on {dates[to - 1]}. Later days were not judged."
                     + (" The hourly NASA data is about 3 months behind." if source == "nasa" else ""))
    return notes


def analyse(files, where: str, roof: list[str], unit: str = "kwh", price: float | None = None,
            column: str | None = None, timezone: str | None = None, sunlight: str = "auto",
            strictness: str = "normal", since: str | None = None, home: Path = HOME,
            light=None) -> tuple[dict, engine.Result]:
    """The whole check, and what the facts need. light: a function like sun.sunlight, for your own sunlight data."""
    lat, lon = place(where)
    parts = [panels(p) for p in ([roof] if isinstance(roof, str) else roof)]
    size = sum(p[0] for p in parts)
    if price is not None and price < 0:
        raise ValueError("--price cannot be negative.")
    if strictness not in STRICTNESS:
        raise ValueError(f"Unknown strictness '{strictness}'. Choose from: {', '.join(STRICTNESS)}")
    try:
        from_day = np.datetime64(date.fromisoformat(since)) if since else None
    except ValueError:
        raise ValueError("--since needs a date like 2026-12-01") from None
    source = sunlight if sunlight != "auto" else ("satellite" if sun.covered(lat, lon) else "nasa")
    if source not in sun.SOURCES:
        raise ValueError(f"Unknown sunlight source '{source}'. Choose from: auto, {', '.join(sun.SOURCES)}")
    r = load(files, unit, column, timezone)
    if np.nanmax(r.hourly) > 1.6 * size:
        raise ValueError(f"One hour has {np.nanmax(r.hourly):,.1f} kWh, more than {size:g} kWp of panels can make. "
                         "Check --unit and the size in --panels.")

    # days run from midnight to midnight by the sun, so that a day is never cut in the middle of production
    shift = np.timedelta64(round(lon / 15), "h")
    first_day = (r.start + shift).astype("datetime64[D]")
    last_day = (r.start + np.timedelta64(len(r.hourly) - 1, "h") + shift).astype("datetime64[D]")
    n = int((last_day - first_day).astype(int)) + 1
    hours = first_day.astype("datetime64[h]") - shift + np.arange(n * 24)
    made = np.full(n * 24, np.nan)
    at = int((r.start - hours[0]).astype(int))
    made[at:at + len(r.hourly)] = r.hourly / size * 1000
    if n < 0.6 * engine.YEAR + engine.WINDOWS[0]:
        raise ValueError(f"Only {n} days of readings. At least 8 months are needed to learn this roof, better a year.")

    sky = (light or sun.sunlight)(hours, lat, lon, source, home)
    el, az = sun.position(hours, lat, lon)
    sides = [(p[0], *sun.on_panel(hours, el, az, p[1], p[2], sky)) for p in parts]
    ideal = sum(s * whole for s, whole, _ in sides) / size
    direct = sum(s * whole * share for s, whole, share in sides) / size / np.maximum(ideal, 1e-9)
    lit = np.flatnonzero(~np.isnan(ideal))
    to = (int(lit[-1]) + 1) // 24  # the last days have no sunlight data yet
    cut = slice(0, to * 24)
    direct = np.nan_to_num(direct)
    res = engine.check(made[cut], ideal[cut], direct[cut], el[cut], az[cut], source, STRICTNESS[strictness])
    dates = first_day + np.arange(n)
    kwh = size / 1000

    findings = []
    for f in res.findings:
        if from_day is not None and dates[f.last] < from_day:
            continue
        lost = float(max(f.expected - f.made, 0)) * kwh
        if f.kind == "none" and lost < 0.1 * size:
            continue  # a few dark days, for example under snow in deep winter
        percent = 100 if f.kind == "none" else round(float(100 * (1 - f.made / f.expected)))
        findings.append({
            "index": f.first, "kind": f.kind, "what": "No production" if f.kind == "none" else "Less than normal",
            "from": str(dates[f.first]), "to": str(dates[f.last]), "still_going": f.going,
            "days": f.last - f.first + 1, "percent_less": percent, "made_kwh": round(float(f.made) * kwh, 1),
            "normal_kwh": round(float(f.expected) * kwh, 1), "lost_kwh": round(lost, 1),
            **({"lost_money": round(lost * price, 2)} if price is not None else {})})
    findings.sort(key=lambda f: (not f["still_going"], -f["lost_kwh"]))

    a = 0 if from_day is None else int(np.clip((from_day - first_day).astype(int), 0, to))
    for f in res.findings:
        res.judged[f.first:f.last + 1] |= res.full[f.first:f.last + 1] > 0.3
    judged = int(res.judged[a:].sum())
    names = [files] if isinstance(files, (str, Path)) else list(files)
    out = {
        "file": Path(names[0]).name + (f" and {len(names) - 1} more" if len(names) > 1 else ""), "column": r.column,
        "from": str(dates[a]), "to": str(dates[to - 1]), "size_kwp": round(size, 2),
        "status": "look at this" if findings else ("normal" if judged else "not judged"),
        "days_judged": judged, "findings": findings, "lost_kwh": round(sum(f["lost_kwh"] for f in findings), 1),
        "sunlight": sun.SOURCES[source], "strictness": strictness,
        "notes": r.notes + _notes(made[cut], ideal[cut], size, res, dates, to, source),
    }
    if price is not None:
        out["lost_money"] = round(sum(f["lost_money"] for f in findings), 2)
    if np.isfinite(res.level):
        below = float(np.interp(res.level, LEVEL[source], SHARES, left=5, right=95))
        out["level"] = {"percent_of_ideal": round(100 * res.level), "homes_below_percent": round(below)}
    weeks = to // 7
    tail = slice(to - weeks * 7, to)

    def weekly(v):
        w = v[tail].reshape(weeks, 7)
        return [round(float(np.nansum(x)) * kwh, 2) if (~np.isnan(x)).sum() >= 4 else None for x in w]

    enough = np.where(res.full > 0.3, 1.0, np.nan)
    out["series"] = {"weeks": [str(d) for d in dates[tail][::7]], "made": weekly(res.made * enough),
                     "normal": weekly(res.expected * enough)}
    return out, res


def check(*args, **options) -> dict:
    """The whole check."""
    return analyse(*args, **options)[0]


def short(r: dict, top: int = 5) -> dict:
    """What a person or an AI assistant needs first. The full list is in the report."""
    out = {k: v for k, v in r.items() if k not in ("series", "findings")}
    out["findings_total"] = len(r["findings"])
    out["biggest_findings"] = [{k: v for k, v in f.items() if k != "index"} for f in r["findings"][:top]]
    return out
