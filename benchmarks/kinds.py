"""Do the facts point to the right check? Typical problems are added to real homes, then the kit is asked."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from homes import load

from solar_kit import engine as e
from solar_kit import facts


def problems(h, at, rng):
    """Name -> production with the problem from day `at` on."""
    n = len(h["made"])
    hour, day = np.arange(n) % 24, np.arange(n) // 24
    on = day >= at
    ramp = np.clip((day - at + 1) / 84, 0, 1)
    made = h["made"]
    direct = h["direct"]["satellite"]
    off = np.repeat(rng.random(n // 3 + 1) < 0.2, 3)[:n]
    top = np.nanquantile(made[made > 0], 0.98)
    yield "string", np.where(on, made * 0.67, made)  # one row of panels of three
    yield "shade", np.where(on & (hour < 11), made * (1 - 0.7 * direct), made)  # hides the direct sun of the morning
    yield "stops", np.where(on & off, 0, made)
    yield "limit", np.where(on, np.minimum(made, 0.5 * top), made)
    yield "dirt", made * (1 - 0.3 * ramp)


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    hits: dict[str, Counter] = {}
    where = sys.argv[1] if len(sys.argv) > 1 else "uk"  # the rules were written while looking at nl
    for h in load(where).values():
        if h["tune"] or "satellite" not in h["ideal"]:
            continue
        n = len(h["made"]) // 24
        at = int(rng.integers(e.YEAR + 28, max(n - 200, e.YEAR + 29)))
        if np.mean(np.nan_to_num(h["made"].reshape(-1, 24)[at - 28:at + 112]).sum(1) > 0) < 0.8:
            continue
        rest = (h["ideal"]["satellite"], h["direct"]["satellite"], h["el"], h["az"], "satellite")
        cut = (at + 112) * 24  # looked at 16 weeks after the problem began
        for name, made in problems(h, at, rng):
            r = e.check(made[:cut], *(x[:cut] for x in rest[:4]), rest[4])
            new = [f for f in r.findings if f.kind == "low" and at <= f.seen]
            if not new:
                continue
            f = max(new, key=lambda f: f.expected - f.made)
            d = facts.describe(f, r)
            got = facts.matching({"kind": f.kind, "percent_less": round(100 * (1 - f.made / f.expected))}, d)
            listed = ["in the list"] if name in got else []
            hits.setdefault(name, Counter()).update(["homes", "first: " + got[0], *listed])
    out = {k: dict(v) for k, v in hits.items()}
    for k, v in out.items():
        print(k, v)
    (Path(__file__).parent / "results" / "kinds.json").write_text(json.dumps(out, indent=1))
