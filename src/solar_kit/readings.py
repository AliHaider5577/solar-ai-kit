"""Read inverter files as people really have them: any delimiter, decimal commas, 5-minute to hourly steps."""

from __future__ import annotations

import csv
import re
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np

UNITS = {"kwh": 1.0, "wh": 0.001, "kw": 1.0, "w": 0.001, "total": 1.0, "today": 1.0}
TIME_NAMES = ("timestamp", "datetime", "date_time", "date/time", "date and time", "time", "date", "data", "ora",
              "data e ora", "zeit", "zeitstempel", "fecha", "datetime_gmt", "updated time")
DATE = re.compile(r"\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}")


@dataclass
class Readings:
    start: np.datetime64  # first hour, UTC
    hourly: np.ndarray  # kWh made in each hour, NaN = no reading
    column: str
    notes: list[str]


def _rows(path: Path) -> tuple[list[str], list[list[str]]]:
    if not path.is_file():
        raise FileNotFoundError(f"No such file: {path}")
    if path.suffix.lower() in (".xlsx", ".xls"):
        raise ValueError("Excel files cannot be read. Save the sheet as CSV first.")
    raw = path.read_bytes()
    for enc in ("utf-16", "utf-8-sig", "cp1252"):
        if enc == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            continue
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"{path.name} is not a text file. Save it as CSV first.")
    lines = [x for x in text.splitlines() if x.strip()]
    if len(lines) < 3:
        raise ValueError(f"{path.name} has no readings.")
    end = lines[-min(20, len(lines) - 1):]
    delimiter = max(";\t,|", key=lambda c: (min(x.count(c) for x in end), c == ";"))
    rows = list(csv.reader(lines, delimiter=delimiter))
    head = next((i for i in range(min(40, len(rows) - 1))  # some exports start with lines about the system
                 if not any(DATE.match(c) for c in rows[i]) and any(DATE.match(c) for c in rows[i + 1])
                 and len(rows[i]) >= 2), 0)
    if len(rows[head]) < 2:
        raise ValueError(f"{path.name} needs a time column and a production column.")
    return [h.strip() for h in rows[head]], rows[head + 1:]


def _numbers(cells: list[str]) -> np.ndarray:
    comma = any(re.search(r",\d+$", c.strip()) and not re.search(r"^\d{1,3}(,\d{3})+$", c.strip()) for c in cells)
    out = np.full(len(cells), np.nan)
    for i, c in enumerate(cells):
        c = c.strip().replace("\u00a0", "").replace(" ", "")
        c = c.replace(".", "").replace(",", ".") if comma else c.replace(",", "")
        try:
            out[i] = float(c)
        except ValueError:
            pass
    return np.where(np.isfinite(out), out, np.nan)


def _times(cells: list[str], zone: str | None) -> list[datetime | None]:
    cells = [c.strip() for c in cells]
    parts = [re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(.*)", c) for c in cells]
    if sum(p is not None for p in parts) > len(cells) / 2:
        first = max(int(p[1]) for p in parts if p)
        second = max(int(p[2]) for p in parts if p)
        if first > 12 and second > 12:
            raise ValueError("The dates are mixed: some look like day/month, some like month/day.")
        if first <= 12 and second <= 12:
            raise ValueError("Cannot tell day/month from month/day. Write the dates as 2026-12-31.")
        d, m = (1, 2) if first > 12 else (2, 1)
        cells = [f"{p[3]}-{int(p[m]):02d}-{int(p[d]):02d}{p[4]}" if p else c for p, c in zip(parts, cells, strict=True)]
    else:
        cells = [re.sub(r"^(\d{4})[/.](\d{1,2})[/.](\d{1,2})", lambda p: f"{p[1]}-{int(p[2]):02d}-{int(p[3]):02d}", c)
                 for c in cells]

    def half(m) -> str:  # 1:30 PM
        return f"{m[1]}{int(m[2]) % 12 + (12 if m[4].lower() == 'p' else 0):02d}{m[3]}"

    out: list[datetime | None] = []
    for c in cells:
        c = re.sub(r"([ T])(\d{1,2})((?::\d\d){1,2}) ?([AaPp])\.?[Mm]\.?$", half, c)
        # Python 3.10 cannot read "Z", "+0100" or parts of a second with other than 3 or 6 digits
        c = re.sub(r"(?<=\d)( ?UTC| ?GMT|Z)$", "+00:00", re.sub(r"[ T](\d):", r" 0\1:", c))
        c = re.sub(r"(:\d\d(?:\.\d+)?) ?([+-]\d\d)(?::?(\d\d))?$", lambda m: f"{m[1]}{m[2]}:{m[3] or '00'}", c)
        c = re.sub(r"(?<=:\d\d)\.(\d+)", lambda m: f".{m[1][:6]:0<6}", c)
        try:
            out.append(datetime.fromisoformat(c))
        except ValueError:
            out.append(None)
    good = [t for t in out if t]
    if len(good) < len(out) * 0.9:
        bad = next((c for c, t in zip(cells, out, strict=True) if t is None), "")
        raise ValueError(f"Cannot read the times, for example '{bad}'. Write them as 2026-12-31 14:00.")
    if any(t.tzinfo is None for t in good):
        if not zone:
            raise ValueError("Add the time zone of the file, for example --timezone Europe/Rome (or UTC).")
        try:
            z = ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Unknown time zone '{zone}'. Example: Europe/Rome") from None
        out = [t and (t if t.tzinfo else t.replace(tzinfo=z)) for t in out]
    return [t and t.astimezone(timezone.utc).replace(tzinfo=None) for t in out]


def _pick(header: list[str], rows: list[list[str]], column: str | None) -> tuple[int, int]:
    time = next((i for i, h in enumerate(header) if h.lower() in TIME_NAMES), None)
    if time is None:
        time = next((i for i, c in enumerate(rows[0]) if DATE.match(c)), 0)
    if column:
        for i, h in enumerate(header):
            if h.lower() == column.lower():
                return time, i
        raise ValueError(f"No column '{column}'. The file has: {', '.join(header[:12])}")
    sample = rows[:: max(1, len(rows) // 200)]
    numeric = [i for i in range(len(header)) if i != time
               and np.mean(~np.isnan(_numbers([r[i] if i < len(r) else "" for r in sample]))) > 0.5]
    if len(numeric) != 1:
        names = ", ".join(header[i] for i in numeric[:12]) or "none"
        raise ValueError(f"Choose the production column with --column. Columns with numbers: {names}")
    return time, numeric[0]


def _starts_again(known: np.ndarray, rising: float) -> bool:
    """True for 'energy today': it climbs all day and falls to zero in one step."""
    drops = np.flatnonzero(np.diff(known) < 0)
    return len(drops) > 5 and rising > 0.9 and np.median(known[drops + 1]) < 0.05 * np.median(known[drops])


def load(paths: list[str | Path] | str | Path, unit: str = "kwh", column: str | None = None,
         zone: str | None = None) -> Readings:
    """unit: kwh or wh = energy per step, kw or w = power, total = a counter that only goes up (kWh),
    today = a counter that starts again every day (kWh)."""
    if unit not in UNITS:
        raise ValueError(f"Unknown unit '{unit}'. Choose from: {', '.join(UNITS)}")
    paths = [Path(p) for p in ([paths] if isinstance(paths, (str, Path)) else paths)]
    header: list[str] = []
    rows: list[list[str]] = []
    for p in paths:
        h, more = _rows(p)
        if header and h != header:
            raise ValueError(f"{p.name} has other columns than {paths[0].name}.")
        header, rows = h, rows + more
    i_time, i_made = _pick(header, rows, column)

    def cells(i: int) -> list[str]:
        return [r[i] if i < len(r) else "" for r in rows]

    times = _times(cells(i_time), zone)
    made = _numbers(cells(i_made)) * UNITS[unit]
    order, seen = [], set()
    for i in sorted((i for i, t in enumerate(times) if t), key=lambda i: times[i]):
        if times[i] not in seen:  # the same hour twice: files that overlap
            seen.add(times[i])
            order.append(i)
    times, made = [times[i] for i in order], made[order]
    steps = [(b - a).total_seconds() / 60 for a, b in zip(times, times[1:], strict=False)]
    step = statistics.median(steps) if steps else 0
    if not 0 < step <= 60:
        raise ValueError("No readings with a time." if not step else
                         f"Readings must be hourly or more often. Here the usual step is {step / 60:.0f} hours. "
                         "Choose a detailed export in the app of your inverter.")
    known = made[~np.isnan(made)]
    if len(known) < 24:
        raise ValueError(f"The column '{header[i_made]}' has almost no numbers.")
    notes = []
    rising = np.mean(np.diff(known) >= 0)
    if unit in ("total", "today"):
        d = np.diff(made)
        gap = np.array(steps)
        fresh = (d < 0) & (unit == "today")
        d = np.where(fresh, made[1:], d)  # a new day: the counter starts again at zero
        made = np.where((d >= 0) & ((gap <= step * 1.5) | fresh), d, np.nan)  # a gap is unknown, not zero
        times = [t - timedelta(minutes=step) for t in times[1:]]  # the first reading only starts the counter
    elif rising > 0.995 and known[-1] > known[0]:
        raise ValueError("These readings only go up, like the counter of an inverter. Add --unit total")
    elif _starts_again(known, rising):
        raise ValueError("These readings go up all day and start again, like 'energy today'. Add --unit today")
    small = -0.02 * np.nanmax(made)
    n = int((made < small).sum())
    if n:
        notes.append(f"{n} negative readings were left out.")
    made = np.where(made < small, np.nan, np.maximum(made, 0))  # an inverter uses a little power at night

    start = np.datetime64(times[0], "h")
    cell = ((np.array(times, "datetime64[m]") - start.astype("datetime64[m]")).astype(int)) // 60
    total_hours = int(cell[-1]) + 1
    per_hour = max(round(60 / step), 1)
    ok = ~np.isnan(made)
    total = np.bincount(cell[ok], made[ok], total_hours)
    count = np.bincount(cell[ok], minlength=total_hours)
    mean = np.where(count >= max(1, per_hour * 0.75), total / np.maximum(count, 1), np.nan)
    hourly = mean * per_hour if unit in ("kwh", "wh", "total", "today") else mean
    return Readings(start, hourly, header[i_made], notes)
