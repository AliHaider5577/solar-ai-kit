"""The whole kit on real homes with losses of a known size added. Usage: simulate.py [scale ...]

Every home is checked once untouched, to count alerts, and once for each loss. A loss starts on a random day after the
first year, stays, and is found if a new finding is first noticed within the given number of weeks.
"""

import sys

import numpy as np
from homes import load

from solar_kit import engine as e

WEEKS = (4, 8, 12)
LOSSES = {"10%": 0.10, "15%": 0.15, "20%": 0.20, "30%": 0.30, "50%": 0.50}


def whole(made, h, source, scale):
    return e.check(made, h["ideal"][source], h["direct"][source], h["el"], h["az"], source, scale)


def last_year(made, limit):
    """The rule people use: the last 28 days against the same days a year before. Days a finding is noticed."""
    day = made.reshape(-1, 24)
    known = (~np.isnan(day)).sum(1) > 12
    total, seen, quiet = np.nansum(day, 1), [], 0
    for end in range(e.YEAR + 28, len(day) + 1, 7):
        a, b = np.arange(end - 28, end), np.arange(end - 28 - e.YEAR, end - e.YEAR)
        if end < quiet or known[a].sum() < 20 or known[b].sum() < 20 or total[b].sum() <= 0:
            continue
        if total[a][known[a]].mean() < (1 - limit) * total[b][known[b]].mean():
            seen.append(end - 1)
            quiet = end + 28
    return seen


def run(homes, source, scale, seed=0, kinds=LOSSES, rule_limit=None, shape="constant"):
    rng = np.random.default_rng(seed)
    alerts = judged = 0
    found = {k: [] for k in kinds}
    start_error, size_error = [], []
    for h in homes:
        made, n = h["made"], len(h["made"]) // 24

        def findings(y, h=h):
            if rule_limit is not None:
                return [(s, None) for s in last_year(y, rule_limit)]
            r = whole(y, h, source, scale)
            return [(f.seen, f) for f in r.findings if f.kind == "low"]

        base = findings(made)
        if rule_limit is None:
            days = int(whole(made, h, source, scale).judged.sum())
        else:
            days = n - e.YEAR
        alerts, judged = alerts + len(base), judged + days
        if n - 12 * 7 <= e.YEAR + 28:
            continue
        at = int(rng.integers(e.YEAR + 28, n - 12 * 7))
        near = np.nan_to_num(made.reshape(-1, 24)[at - 28:at + 84]).sum(1) > 0
        if near.mean() < 0.8 or any(at - 84 < s < at + 84 for s, _ in base):
            continue  # too few readings, or something was already going on
        ramp = np.repeat(np.clip((np.arange(n) - at + 1) / (84 if shape == "growing" else 1), 0, 1), 24)
        if shape == "morning":
            ramp = ramp * (h["az"] < 180)
        for k, x in kinds.items():
            new = [(s, f) for s, f in findings(made * (1 - x * ramp)) if s >= at]
            s, f = min(new, key=lambda q: q[0]) if new else (10**9, None)
            found[k].append([s < at + 7 * w for w in WEEKS])
            if f is not None and s < at + 84 and shape == "constant" and x == 0.20:
                start_error.append(abs(f.first - at))
                size_error.append(1 - f.made / f.expected - x)
    out = {"homes": len(homes), "tested": len(next(iter(found.values()))), "home_years": round(judged / 365, 1),
           "alerts_per_home_year": round(alerts / (judged / 365), 3),
           "found": {k: dict(zip(map(str, WEEKS), np.mean(v, 0).round(3).tolist(), strict=True))
                     for k, v in found.items()}}
    if start_error:
        out["start_off_by_days_median"] = float(np.median(start_error))
        out["loss_off_by_points"] = [round(100 * float(q), 1) for q in np.quantile(size_error, [0.1, 0.5, 0.9])]
    return out


def show(name, r):
    f = r["found"]
    print(f"{name:34s} homes {r['tested']:3d} alerts/home/year {r['alerts_per_home_year']:.2f} | found in 4/8/12 weeks "
          + "  ".join(f"{k}: " + "/".join(f"{100 * v[str(w)]:.0f}" for w in WEEKS) for k, v in f.items()), flush=True)


if __name__ == "__main__":
    homes = [h for h in load("uk").values() if h["tune"]]
    for scale in map(float, sys.argv[1:] or ["1"]):
        for source in ("satellite", "nasa"):
            show(f"tuning {source} x{scale:g}", run([h for h in homes if source in h["ideal"]], source, scale))
    for lim in (0.2, 0.3, 0.4, 0.5):
        show(f"tuning same weeks last year -{lim:.0%}", run(homes, None, 1, rule_limit=lim))
