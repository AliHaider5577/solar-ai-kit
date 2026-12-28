"""The published numbers: homes that were not used for tuning, in other areas and in another country."""

import json
from pathlib import Path

from homes import load
from simulate import run, show

if __name__ == "__main__":
    uk = [h for h in load("uk").values() if not h["tune"]]
    nl = list(load("nl").values())
    out = {}
    for place, homes in (("uk", uk), ("nl", nl)):
        for source in ("satellite", "nasa"):
            own = [h for h in homes if source in h["ideal"]]
            for shape in ("constant", "growing", "morning"):
                key = f"{place} {source} {shape}"
                out[key] = run(own, source, 1, shape=shape)
                show(key, out[key])
                if shape == "constant":
                    print("   start and size:", {k: v for k, v in out[key].items() if "off" in k}, flush=True)
        for limit in (0.3, 0.4, 0.5):
            key = f"{place} same weeks last year -{limit:.0%}"
            out[key] = run(homes, None, 1, rule_limit=limit)
            show(key, out[key])
    path = Path(__file__).parent / "results" / "homes.json"
    path.write_text(json.dumps(out, indent=1))
