"""A made-up roof under made-up weather, so that the tests need no internet."""

import numpy as np

from solar_kit import sun

PLACE = (45.46, 9.19)


def sky(hours, lat, lon, source, home, today=None):
    """Clear days and cloudy days, the same for everybody."""
    el, _ = sun.position(hours, lat, lon)
    day = (hours - np.datetime64("2020-01-01T00", "h")).astype(int) // 24
    cloud = np.random.default_rng(1).uniform(0.15, 1.0, 5000)[day]
    ghi = 950 * np.maximum(np.sin(np.radians(el)), 0) ** 1.15 * cloud
    return {"ghi": ghi, "temp": np.full(len(hours), 15.0)}


def production(start="2024-01-01", days=700, size=4.0, tilt=35, facing=180, noise=0.05, place=PLACE):
    """Hours (UTC) and kWh of a healthy roof that makes 80% of the ideal."""
    hours = np.datetime64(start, "h") + np.arange(days * 24)
    el, az = sun.position(hours, *place)
    ideal, _ = sun.on_panel(hours, el, az, tilt, facing, sky(hours, *place, "nasa", None))
    wobble = np.repeat(np.random.default_rng(2).normal(1, noise, days), 24)
    return hours, 0.8 * ideal * size / 1000 * wobble


def write(path, hours, kwh, header="time,kwh"):
    lines = [f"{str(h).replace('T', ' ')}:00,{v:.4f}" for h, v in zip(hours, kwh, strict=True)]
    path.write_text(header + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return path
