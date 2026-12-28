import json
from datetime import date

import numpy as np
import pytest

from solar_kit import sun


def test_position_matches_known_values():
    """Noon in Greenwich on the longest day; and Sydney, where the midday sun is in the north."""
    h = np.arange("2026-06-21T00", "2026-06-22T00", dtype="datetime64[h]")
    el, az = sun.position(h, 51.48, 0.0)
    assert el.max() == pytest.approx(61.8, abs=0.5) and abs(az[el.argmax()] - 180) < 16
    el, az = sun.position(h, -33.87, 151.2)
    assert min(az[el.argmax()], 360 - az[el.argmax()]) < 12 and el.max() == pytest.approx(32.7, abs=0.5)


def test_panel_direction_and_shares():
    h = np.arange("2026-03-01T00", "2026-04-01T00", dtype="datetime64[h]")
    el, az = sun.position(h, 45.46, 9.19)
    light = {"ghi": 700 * np.maximum(np.sin(np.radians(el)), 0), "temp": np.full(len(h), 10.0)}
    south, direct = sun.on_panel(h, el, az, 35, 180, light)
    north, _ = sun.on_panel(h, el, az, 35, 0, light)
    east, _ = sun.on_panel(h, el, az, 35, 90, light)
    assert south.sum() > east.sum() > north.sum() > 0
    assert (east * (az < 180)).sum() > (east * (az >= 180)).sum()
    assert direct.min() >= 0 and direct.max() <= 1 and south[el < -5].max() == 0


def answers(url, params, tries=4):
    first, last = (np.datetime64(str(params[k])) if "-" in str(params[k]) else np.datetime64(date(
        int(params[k][:4]), int(params[k][4:6]), int(params[k][6:]))) for k in
        (("start_date", "end_date") if "open-meteo" in url else ("start", "end")))
    h = np.arange(first.astype("datetime64[h]"), (last + np.timedelta64(1, "D")).astype("datetime64[h]"))
    calls.append((url.split("/")[2], params["latitude"], params["longitude"], h[0]))
    if "open-meteo" in url:
        v = [float(str(x)[11:13]) for x in h]
        return {"hourly": {"time": [f"{x}:00" for x in h], "shortwave_radiation": v, "direct_radiation": v,
                           "diffuse_radiation": v}}
    return {"properties": {"parameter": {params["parameters"]: {
        str(x).replace("-", "").replace("T", ""): -999.0 if x >= np.datetime64("2026-03-01") else 7.0 for x in h}}}}


calls: list = []


def test_download_is_kept_and_rough(tmp_path, monkeypatch):
    monkeypatch.setattr(sun, "_get", answers)
    calls.clear()
    h = np.arange("2025-06-01T00", "2026-03-05T00", dtype="datetime64[h]")
    a = sun.sunlight(h, 45.4642, 9.1903, "satellite", tmp_path, date(2026, 3, 5))
    assert a["ghi"][0] == 1.0  # the value at 01:00 is the mean of the hour before
    assert (a["temp"] == 7).all()  # the missing last days are filled
    places = {c[1:3] for c in calls}
    assert places == {(45.45, 9.2), (45.5, 9.5)}  # never the exact address
    n = len(calls)
    sun.sunlight(h, 45.4642, 9.1903, "satellite", tmp_path, date(2026, 3, 5))
    assert len(calls) == n
    sun.sunlight(h, 45.4642, 9.1903, "satellite", tmp_path, date(2026, 3, 6))
    assert len(calls) == n + 2  # the next day only the unfinished year is asked again
    b = sun.sunlight(h, 45.4642, 9.1903, "nasa", tmp_path, date(2026, 3, 6))
    assert np.isnan(b["ghi"][-1]) and b["ghi"][0] == 7


def test_no_answer_is_explained(monkeypatch):
    def broken(*a, **k):
        raise OSError("no internet")
    monkeypatch.setattr(sun.urllib.request, "urlopen", broken)
    monkeypatch.setattr(sun.time, "sleep", lambda s: None)
    with pytest.raises(ValueError, match="power.larc.nasa.gov does not answer .*no internet"):
        sun._get(sun.NASA, {})


def test_saved_file_is_readable(tmp_path, monkeypatch):
    monkeypatch.setattr(sun, "_get", answers)
    h = np.arange("2024-06-01T00", "2024-06-05T00", dtype="datetime64[h]")
    sun.sunlight(h, 45.0, 9.0, "nasa", tmp_path, date(2026, 3, 5))
    files = list((tmp_path / "sunlight").iterdir())
    assert all(json.loads(f.read_text())["complete"] for f in files if "2024" in f.name)
