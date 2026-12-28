from datetime import datetime, timedelta

import numpy as np
import pytest

from solar_kit.readings import load


def write(tmp_path, rows, header="time,kwh", name="m.csv", encoding="utf-8"):
    p = tmp_path / name
    p.write_text(header + "\n" + "\n".join(rows) + "\n", encoding=encoding)
    return p


def times(n, minutes=60, start=datetime(2026, 1, 1)):
    return [start + timedelta(minutes=minutes * i) for i in range(n)]


def test_steps_and_units_give_the_same_energy(tmp_path):
    a = load(write(tmp_path, [f"{t},4" for t in times(72)]), zone="UTC")
    b = load(write(tmp_path, [f"{t},1" for t in times(288, 15)]), zone="UTC")
    c = load(write(tmp_path, [f"{t},4000" for t in times(864, 5)]), "w", zone="UTC")
    assert all(np.allclose(x.hourly, 4) and len(x.hourly) == 72 for x in (a, b, c))


def test_time_zone_is_needed_and_used(tmp_path):
    p = write(tmp_path, [f"{t},1" for t in times(72)])
    with pytest.raises(ValueError, match="--timezone"):
        load(p)
    assert str(load(p, zone="Europe/Rome").start) == "2025-12-31T23"
    with pytest.raises(ValueError, match="Unknown time zone"):
        load(p, zone="Rome")
    p = write(tmp_path, [f"{t:%Y-%m-%dT%H:%M:%SZ},1" for t in times(72)])
    assert str(load(p).start) == "2026-01-01T00"


def test_counters(tmp_path):
    rows = [f"{t},{1000 + 3 * i}" for i, t in enumerate(times(97))]
    with pytest.raises(ValueError, match="--unit total"):
        load(write(tmp_path, rows), zone="UTC")
    r = load(write(tmp_path, rows), "total", zone="UTC")
    assert np.allclose(r.hourly, 3) and str(r.start) == "2026-01-01T00"
    rows = [f"{t},{max(t.hour - 6, 0) if t.hour < 18 else 11}" for t in times(24 * 100)]  # one kWh an hour, 7 to 17
    with pytest.raises(ValueError, match="--unit today"):
        load(write(tmp_path, rows), zone="UTC")
    day = load(write(tmp_path, rows), "today", zone="UTC").hourly[24:48]
    assert np.nansum(day) == 11 and day[2] == 0


def test_a_gap_in_a_counter_is_unknown_not_zero(tmp_path):
    rows = [f"{t},{1000 + 3 * i}" for i, t in enumerate(times(96)) if i not in (60, 61)]
    h = load(write(tmp_path, rows), "total", zone="UTC").hourly
    assert np.isnan(h[59:62]).all() and np.nanmax(h) == 3


def test_european_and_american_files(tmp_path):
    rows = [f"{t:%d/%m/%Y %H:%M};1.234,5" for t in times(24 * 20)]
    r = load(write(tmp_path, rows, "Data;Energia (kWh)", encoding="cp1252"), zone="Europe/Rome")
    assert np.allclose(r.hourly, 1234.5)
    rows = [f"{t.month}/{t.day}/{t.year} {t:%I:%M:%S %p},2" for t in times(24 * 20)]
    r = load(write(tmp_path, rows), zone="America/New_York")
    assert len(r.hourly) == 480 and np.allclose(r.hourly, 2) and str(r.start) == "2026-01-01T05"


def test_lines_before_the_table_and_several_files(tmp_path):
    a = write(tmp_path, [f"{t},1,x" for t in times(48)], "Plant,My house\nSize,4\nDate/Time,PV (kWh),State", "a.csv")
    more = times(48, start=datetime(2026, 1, 2, 12))
    b = write(tmp_path, [f"{t},1,x" for t in more], "Date/Time,PV (kWh),State", "b.csv")
    r = load([b, a], zone="UTC")
    assert r.column == "PV (kWh)" and len(r.hourly) == 84 and np.allclose(r.hourly, 1)  # the overlap counts once
    c = write(tmp_path, [f"{t},1" for t in more], "Date/Time,other", "c.csv")
    with pytest.raises(ValueError, match="other columns"):
        load([a, c], zone="UTC")


def test_negative_readings(tmp_path):
    rows = [f"{t},{-0.01 if t.hour < 6 else 2}" for t in times(72)]
    r = load(write(tmp_path, rows), zone="UTC")
    assert r.hourly.min() == 0 and not r.notes
    rows[10] = f"{times(72)[10]},-5"
    r = load(write(tmp_path, rows), zone="UTC")
    assert np.isnan(r.hourly[10]) and "1 negative" in r.notes[0]


@pytest.mark.parametrize("rows, header, text", [
    ([f"{t:%Y-%m-%d},5" for t in times(60, 1440)], "date,kwh", "hourly or more often"),
    ([f"{t},1,2" for t in times(48)], "time,a,b", "--column"),
    ([f"{t:%d/%m/%Y %H:%M},1" for t in times(48)], "time,kwh", "day/month"),
    (["x,1", "y,2", "z,3"], "time,kwh", "Cannot read the times")])
def test_clear_errors(tmp_path, rows, header, text):
    with pytest.raises(ValueError, match=text):
        load(write(tmp_path, rows, header), zone="UTC")
