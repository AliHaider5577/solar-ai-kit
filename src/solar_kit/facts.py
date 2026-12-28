"""Measured facts about each finding, and the checks that fit them. No AI: the same file always gives the same facts."""

from __future__ import annotations

import numpy as np

from .engine import Finding, Result

# title: what to check. General knowledge about solar systems, written once and shown word for word.
CHECKS = {
    "string": ("Part of the panels not working",
               "Look in the inverter's app or display at each string (a row of panels). If one shows zero or much less "
               "than before, ask an installer to look at its cables, plugs and fuses. Do not open anything yourself."),
    "shade": ("New shade",
              "On a sunny day, look at the panels at the time of day with the biggest loss. Trees grow, and an aerial, "
              "a new building or a parked crane can put a shadow on them."),
    "dirt": ("Dirt on the panels",
             "Look from the ground or from a window for dust, leaves, bird droppings or moss. If they are dirty, "
             "compare the days before and after cleaning. Do not climb on the roof yourself."),
    "stops": ("The inverter switches off and on again",
              "Look in the inverter's app for error messages and their times. Show them to an installer: too high grid "
              "voltage and overheating are usual reasons."),
    "limit": ("A limit on the output",
              "Look in the inverter's settings for a power limit, for example one asked by the grid company. Check "
              "that the inverter has free air around it and is not in the sun: some lower their output when hot."),
    "off": ("The inverter was off",
            "Look at the inverter's display and its messages. Check whether there was a power cut or work on the "
            "house. If a breaker is off and switches off again, leave it and call an electrician."),
    "snow": ("Snow on the panels", "Check whether there was snow on these days. Production comes back when it melts."),
    "work": ("Work on the roof or the system",
             "Ask what changed just before the first date: roof work, a new inverter, panels taken off or moved, a new "
             "battery that takes the power before it is counted."),
    "data": ("The readings, not the panels",
             "Compare the numbers with the inverter's own display or the electricity meter. A new app, meter or export "
             "setting can change them."),
}
PARTS = {"morning": (0, 11), "midday": (11, 14), "afternoon": (14, 24)}  # hours by the sun


def _less(made: np.ndarray, normal: np.ndarray, where: np.ndarray, at_least: float = 0.08) -> int | None:
    """Percent less in these hours, if they matter."""
    if normal[where].sum() < at_least * normal.sum() or normal[where].sum() <= 0:
        return None
    return round(float(100 * (1 - made[where].sum() / normal[where].sum())))


def describe(f: Finding, result: Result) -> dict:
    """What can be measured about one finding: at which time of day, in which weather, how it developed."""
    if f.kind == "none" or f.share is None:
        return {}
    r = result.roof
    hours = np.arange(f.first * 24, (f.last + 1) * 24)
    hours = hours[r.ok[hours] & r.usable[hours // 24]]
    made, normal = r.hour_made[hours], r.hour_ideal[hours] * f.share[r.piece[hours]]
    clock, day = hours % 24, hours // 24
    out: dict = {}
    if f.last - f.first + 1 >= 21:
        third = (f.last - f.first + 1) // 3
        a, b = (_less(made, normal, w, 0) for w in (day < f.first + third, day > f.last - third))
        if a is not None and b is not None:
            out["development"] = "growing" if b - a >= 8 and b > 1.5 * a else "sudden"
            if out["development"] == "growing":
                out |= {"percent_less_at_first": a, "percent_less_lately": b}
    by_time = {k: _less(made, normal, (clock >= a) & (clock < b)) for k, (a, b) in PARTS.items()}
    out["percent_less_by_time_of_day"] = {k: v for k, v in by_time.items() if v is not None}
    direct = r.direct[hours]
    out["percent_less_in_clear_sun"] = _less(made, normal, direct > 0.6)
    out["percent_less_under_clouds"] = _less(made, normal, direct < 0.25)
    top = np.quantile(normal, 0.98)
    out["percent_less_at_high_output"] = _less(made, normal, normal > 0.7 * top)
    out["percent_less_at_low_output"] = _less(made, normal, (normal > 0.15 * top) & (normal < 0.45 * top))
    strong = made[normal > 0.7 * top]
    if len(strong) >= 20:  # cut off at one level, like the top of a hill that was removed
        out["same_output_in_all_strong_sun"] = bool(np.quantile(strong, 0.9) < 1.1 * np.quantile(strong, 0.4)) or None
    day_time = normal > 0.15 * top
    # left out when it rounds to zero: "0" would be read as "it never stopped", and readings can be missing
    stops = round(float(100 * np.mean(made[day_time] < 0.05 * normal[day_time])))
    out["percent_of_hours_without_output"] = stops or None
    return {k: v for k, v in out.items() if v is not None and v != {}}


def matching(finding: dict, facts: dict, north: bool = True) -> list[str]:
    """Which checks fit the facts, best first. At most four."""
    if finding["kind"] == "none":
        winter = finding["from"][5:7] in (("12", "01", "02", "03") if north else ("06", "07", "08"))
        return ["off", "snow", "data"] if winter else ["off", "data", "work"]
    out = []
    parts = facts.get("percent_less_by_time_of_day", {}).values()
    uneven = len(parts) > 1 and max(parts) - min(parts) >= max(10, 0.5 * finding["percent_less"])
    clear, clouds = (facts.get(f"percent_less_{k}") for k in ("in_clear_sun", "under_clouds"))
    high, low = (facts.get(f"percent_less_at_{k}_output") for k in ("high", "low"))
    if facts.get("percent_of_hours_without_output", 0) >= 8:
        out.append("stops")
    if high is not None and low is not None and high - low >= max(10, 0.6 * high):
        out += ["limit"] if facts.get("same_output_in_all_strong_sun") else ["shade", "limit"]
    if uneven or (clear is not None and clouds is not None and clear - clouds >= max(10, 0.6 * clear)):
        out.append("shade")
    if facts.get("development") == "growing":
        out += ["dirt", "string", "shade"]
    else:
        out += ["string", "work"]
    return list(dict.fromkeys([*out, "dirt", "data"]))[:4]


def add(result: dict, details: Result, top: int = 3, north: bool = True) -> list[dict]:
    """The biggest findings with their facts and the checks that fit."""
    raw = {(f.first, f.kind): f for f in details.findings}
    out = []
    for i, f in enumerate(result["findings"][:top], 1):
        facts = describe(raw[f["index"], f["kind"]], details)
        out.append({"number": i, **{k: v for k, v in f.items() if k != "index"}, "facts": facts,
                    "check": matching(f, facts, north)})
    return out


def text_of(names: list[str]) -> list[dict]:
    return [{"title": CHECKS[n][0], "what": CHECKS[n][1]} for n in names]
