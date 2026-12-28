"""Prints the tables of docs/RESULTS.md from results/homes.json."""

import json
from pathlib import Path

r = json.loads((Path(__file__).parent / "results" / "homes.json").read_text())
LOSSES = ("10%", "15%", "20%", "30%", "50%")
PLACES = {"uk": "UK", "nl": "Netherlands"}


def row(name, x, weeks):
    found = " | ".join(f"{100 * x['found'][k][weeks]:.0f}%" for k in LOSSES)
    return f"| {name} | {x['tested']} | {x['alerts_per_home_year']:.2f} | {found} |"


HEAD = "| | Homes | Alerts per home and year | " + " | ".join(f"{k} loss" for k in LOSSES) + " |\n|" + " --- |" * 8
for weeks in ("4", "8", "12"):
    print(f"\n**Found within {weeks} weeks**\n\n{HEAD}")
    for p, name in PLACES.items():
        for s in ("satellite", "nasa"):
            print(row(f"{name}, {s}", r[f"{p} {s} constant"], weeks))
        for limit in ("30%", "40%", "50%"):
            print(row(f"{name}, 'same weeks last year' -{limit}", r[f"{p} same weeks last year -{limit}"], weeks))
for shape in ("growing", "morning"):
    print(f"\n**{shape}, found within 12 weeks**\n\n{HEAD}")
    for p, name in PLACES.items():
        for s in ("satellite", "nasa"):
            print(row(f"{name}, {s}", r[f"{p} {s} {shape}"], "12"))
print()
for p in PLACES:
    for s in ("satellite", "nasa"):
        x = r[f"{p} {s} constant"]
        print(p, s, x["home_years"], "home years; start off by", x["start_off_by_days_median"], "days; size off by",
              x["loss_off_by_points"], "points")
