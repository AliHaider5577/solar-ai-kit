"""Decides when a system makes less than it should. Learns each roof from its own past year. No AI."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

YEAR = 365
WINDOWS = (28, 84)  # days
STEP = 7
LOW_SUN = 5  # degrees: below this nothing is judged
AZ, EL = 15, 8  # size of one piece of sky, in degrees
SKIES = (0.25, 0.6)  # share of direct sun: cloudy, mixed, clear. Shade hides direct sun, not cloudy light
PIECES = (360 // AZ) * (90 // EL + 1) * (len(SKIES) + 1)
SHRINK = 100.0  # Wh per kWp: a piece of sky with little history leans to the average of the roof
# usual error of a window (as a share of production) against the sunlight in it, in Wh per kWp and day;
# learned on the 128 homes in the tuning areas, see benchmarks/fit.py
SUN = (500.0, 1000.0, 2000.0, 3500.0, 5000.0)
SPREAD = {"satellite": {28: (0.150, 0.093, 0.066, 0.040, 0.029), 84: (0.08, 0.068, 0.032, 0.032, 0.023)},
          "nasa": {28: (0.157, 0.107, 0.107, 0.056, 0.049), 84: (0.11, 0.096, 0.063, 0.047, 0.034)}}
MIDDLE = {"satellite": {28: -0.006, 84: -0.008}, "nasa": {28: -0.006, 84: -0.004}}
LIMIT = {"satellite": {28: 3.75, 84: 3.75}, "nasa": {28: 3.0, 84: 3.0}}
SMALLEST = 0.05  # losses below 5% are never reported


@dataclass
class Finding:
    kind: str  # "low" or "none"
    first: int  # day index
    last: int
    seen: int  # the day the check could first notice it
    going: bool
    made: float  # Wh per kWp in the hours with readings
    expected: float
    share: np.ndarray | None = field(default=None, repr=False)  # what was normal, per piece of sky


@dataclass
class Result:
    expected: np.ndarray  # per day, Wh per kWp, for the hours that have readings
    made: np.ndarray
    full: np.ndarray  # the share of the sunny part of the day that has readings
    judged: np.ndarray  # days that were part of at least one check
    findings: list[Finding] = field(default_factory=list)
    level: float = float("nan")  # made / ideal over the last good year
    roof: Roof | None = field(default=None, repr=False)


class Roof:
    """One system. All arrays are hourly and start at midnight. made and ideal: Wh per kWp,
    direct: the share of direct sun in ideal, 0 to 1."""

    def __init__(self, made, ideal, direct, el, az, source: str):
        n = len(made) // 24
        up = el > LOW_SUN
        ok = up & ~np.isnan(made) & ~np.isnan(ideal)
        day = np.repeat(np.arange(n), 24)
        piece = (np.clip(az // AZ, 0, 360 // AZ - 1) * (90 // EL + 1) + np.clip(el // EL, 0, 90 // EL)).astype(int)
        piece = piece * (len(SKIES) + 1) + np.searchsorted(SKIES, direct)
        self.ok, self.piece, self.hour_made, self.hour_ideal, self.direct = ok, piece, made, ideal, direct
        at = day[ok] * PIECES + piece[ok]
        self.n, self.source = n, source
        self.num = np.bincount(at, made[ok], n * PIECES).reshape(n, PIECES)
        self.den = np.bincount(at, ideal[ok], n * PIECES).reshape(n, PIECES)
        self.made, self.ideal = self.num.sum(1), self.den.sum(1)
        light = np.bincount(day, up, n)
        self.full = np.bincount(day, ok, n) / np.maximum(light, 1)
        known = self.full > 0.7
        self.dead = known & (self.ideal > 300) & (self.made < 0.03 * self.ideal)
        self.usable = (self.full > 0) & ~self.dead

    def learn(self, before: int, skip: np.ndarray) -> np.ndarray | None:
        """The share of the ideal this roof makes for each piece of sky, from the last good year before a day."""
        days = np.flatnonzero(self.usable[:before] & ~skip[:before])
        days = days[days >= before - 2 * YEAR]
        # one round of seasons: for each day of the year the most recent good day
        new = days[days >= before - YEAR]
        days = new if len(new) >= 0.6 * YEAR else self._latest(days, before)
        if len(days) < 0.6 * YEAR:
            return None
        num, den = self.num[days].sum(0), self.den[days].sum(0)
        share = num.sum() / max(den.sum(), 1)
        return (num + share * SHRINK) / (den + SHRINK)

    @staticmethod
    def _latest(days: np.ndarray, before: int) -> np.ndarray:
        new = days[days >= before - YEAR]
        old = days[days < before - YEAR]
        return np.append(old[~np.isin(old + YEAR, new)], new)

    def ratio(self, end: int, window: int, share: np.ndarray, skip: np.ndarray) -> tuple[float, float]:
        """Log of made / expected in the last `window` days, and the sunlight per day in them."""
        d = np.arange(end - window, end)
        d = d[~self.dead[d] & ~skip[d]]
        if self.full[d].sum() < 0.7 * window:
            return np.nan, np.nan
        should = (self.den[d] @ share).sum()
        sun = self.ideal[d].sum() / self.full[d].sum()
        if should <= 0 or sun < SUN[0] / 2:
            return np.nan, np.nan
        return np.log(max(self.made[d].sum(), 1e-9) / should), sun

    def score(self, end: int, window: int, share: np.ndarray, skip: np.ndarray) -> float:
        """How far the last `window` days are below normal, in units of the usual error. Negative = less."""
        r, sun = self.ratio(end, window, share, skip)
        if np.isnan(r):
            return np.nan
        s = (r - MIDDLE[self.source][window]) / np.interp(sun, SUN, SPREAD[self.source][window])
        return s if r < np.log(1 - SMALLEST) else max(s, -1.0)

    def _start(self, end: int, window: int, share: np.ndarray, floor: int) -> int:
        """The most likely first day of the loss: the step that explains the days best."""
        a = max(end - window - 56, floor)
        d = np.arange(a, end)
        d = d[self.usable[d]]
        should, made = self.den[d] @ share, self.made[d]
        best, at = np.inf, a
        for k in range(len(d) - 7):
            part = made[k:].sum() / max(should[k:].sum(), 1e-9)
            err = np.abs(made[:k] - should[:k]).sum() + np.abs(made[k:] - part * should[k:]).sum()
            if part < 1 - SMALLEST and err < best:
                best, at = err, int(d[k])
        return at

    def _end(self, day: int, part: float, should: np.ndarray) -> int:
        """The most likely last day of a loss that went away in the four weeks from `day` on."""
        d = np.arange(day, min(day + 28, self.n))
        d = d[self.usable[d]]
        low, fine = np.abs(self.made[d] - part * should[d]), np.abs(self.made[d] - should[d])
        k = int(np.argmin([low[:i].sum() + fine[i:].sum() for i in range(len(d))]))
        return int(d[k]) - 1


def check(made, ideal, direct, el, az, source: str, scale: float = 1.0) -> Result:
    """scale > 1 asks for stronger evidence: fewer false alarms, more missed losses."""
    r = Roof(made, ideal, direct, el, az, source)
    n, skip = r.n, np.zeros(r.n, bool)
    out = Result(np.full(n, np.nan), r.made, r.full, np.zeros(n, bool), roof=r)

    run = 0  # days without any production
    for d in range(n + 1):
        if d < n and r.dead[d]:
            run += 1
            continue
        if run >= 3:
            out.findings.append(Finding("none", d - run, d - 1, d - run + 2, d == n, 0.0, 0.0))
        run = 0

    first = 0  # nothing before this day can belong to a new finding
    end = max(WINDOWS[0], n % STEP)
    while end <= n:
        hit = 0
        for w in WINDOWS:
            if end - w < first:
                continue
            share = r.learn(end - w, skip)
            if share is None:
                continue
            s = r.score(end, w, share, skip)
            if np.isnan(s):
                continue
            out.judged[end - w:end] = True
            if s < -LIMIT[source][w] * scale:
                hit = w
                break
        if not hit:
            end += STEP
            continue
        start = r._start(end, hit, share, first)
        own = r.learn(start, skip)
        share = share if own is None else own
        should, usable = r.den @ share, r.usable
        k = np.arange(start, end)
        k = k[usable[k]]
        part = min(r.made[k].sum() / max(should[k].sum(), 1e-9), 1)
        last, going = n - 1, True
        for d in range(end, n):  # over when four weeks are closer to normal than to the loss
            k = np.arange(d, min(d + 28, n))
            k = k[usable[k]]
            if len(k) >= 10 and r.made[k].sum() > (1 + part) / 2 * should[k].sum():
                last, going = r._end(d, part, should), False
                break
        k = np.arange(start, last + 1)
        k = k[usable[k]]
        out.expected[start:last + 1] = should[start:last + 1]
        skip[start:last + 1] = True
        if 1 - r.made[k].sum() / max(should[k].sum(), 1e-9) >= SMALLEST:
            out.findings.append(Finding("low", start, last, end - 1, going, r.made[k].sum(), should[k].sum(),
                                        share))
        first = last + 1
        end = max(end + STEP, first + WINDOWS[0])

    _normal(r, out, skip)
    good = np.flatnonzero(r.usable & ~skip)[-YEAR:]
    out.level = r.made[good].sum() / max(r.ideal[good].sum(), 1e-9) if len(good) else float("nan")
    return out


def _normal(r: Roof, out: Result, skip: np.ndarray) -> None:
    """Expected production for the days outside findings, for the chart and for days without production."""
    share = None
    for a in range(0, r.n, STEP):
        share_now = r.learn(a, skip)
        share = share_now if share_now is not None else share
        if share is None:
            continue
        d = slice(a, min(a + STEP, r.n))
        out.expected[d] = np.where(np.isnan(out.expected[d]), r.den[d] @ share, out.expected[d])
    for f in out.findings:
        if f.kind == "none":
            f.expected = float(np.nansum(out.expected[f.first:f.last + 1]))
            f.made = float(r.made[f.first:f.last + 1].sum())
