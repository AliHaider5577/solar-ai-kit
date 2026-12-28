"""Learns the usual error of a window from the tuning homes only. Prints the numbers used in engine.py."""

import numpy as np
from homes import load

from solar_kit import engine as e


def ratios(homes, source, window):
    out = []
    for h in homes:
        r = e.Roof(h["made"], h["ideal"][source], h["direct"][source], h["el"], h["az"], source)
        skip = np.zeros(r.n, bool)
        for end in range(e.YEAR + window, r.n + 1, 14):
            share = r.learn(end - window, skip)
            if share is not None:
                out.append(r.ratio(end, window, share, skip))
    x = np.array(out)
    return x[~np.isnan(x[:, 0])]


if __name__ == "__main__":
    homes = [h for h in load("uk").values() if h["tune"]]
    for source in ("satellite", "nasa"):
        own = [h for h in homes if source in h["ideal"]]
        for w in e.WINDOWS:
            x = ratios(own, source, w)
            middle = np.median(x[:, 0])
            err = np.abs(x[:, 0] - middle)
            near = np.abs(np.log(x[:, 1][:, None] / np.array(e.SUN))).argmin(1)
            many = [near == k for k in range(len(e.SUN))]
            spread = [1.4826 * np.median(err[m]) if m.sum() > 30 else np.nan for m in many]
            print(source, w, len(own), "homes, middle", round(middle, 3), "spread", np.round(spread, 3),
                  "all", round(1.4826 * np.median(err), 4), "95%", round(np.quantile(err, 0.95), 3))
