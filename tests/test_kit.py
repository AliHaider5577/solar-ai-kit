import csv
import json

import numpy as np
import pytest
from helpers import production, sky, write

from solar_kit import cli, kit, report

OPTIONS = {"where": "45.46,9.19", "roof": "4,35,S", "timezone": "UTC", "light": sky}


def run(tmp_path, hours, kwh, **more):
    return kit.check(write(tmp_path / "roof.csv", hours, kwh), **{**OPTIONS, **more})


def test_healthy_roof_is_normal(tmp_path):
    r = run(tmp_path, *production())
    assert r["status"] == "normal" and r["findings"] == [] and r["days_judged"] > 300
    assert r["level"]["percent_of_ideal"] == 80 and r["notes"] == []


@pytest.mark.parametrize("loss", [0.2, 0.5])
def test_a_loss_is_found_with_date_size_and_money(tmp_path, loss):
    hours, kwh = production()
    bad = hours >= np.datetime64("2025-06-10")
    r = run(tmp_path, hours, kwh * np.where(bad, 1 - loss, 1), price=0.25)
    f, = r["findings"]
    assert abs((np.datetime64(f["from"]) - np.datetime64("2025-06-10")).astype(int)) <= 4 and f["still_going"]
    assert abs(f["percent_less"] - 100 * loss) <= 2
    assert f["lost_kwh"] == pytest.approx(loss * kwh[bad].sum(), rel=0.1)
    assert f["lost_money"] == pytest.approx(f["lost_kwh"] * 0.25, abs=0.02) and r["status"] == "look at this"


def test_a_repaired_loss_ends(tmp_path):
    hours, kwh = production()
    bad = (hours >= np.datetime64("2025-04-01")) & (hours < np.datetime64("2025-07-01"))
    f, = run(tmp_path, hours, kwh * np.where(bad, 0.6, 1))["findings"]
    assert not f["still_going"] and abs((np.datetime64(f["to"]) - np.datetime64("2025-06-30")).astype(int)) <= 6


def test_days_without_production(tmp_path):
    hours, kwh = production()
    bad = (hours >= np.datetime64("2025-05-05")) & (hours < np.datetime64("2025-05-15"))
    f, = run(tmp_path, hours, np.where(bad, 0, kwh))["findings"]
    assert (f["kind"], f["from"], f["to"], f["percent_less"]) == ("none", "2025-05-05", "2025-05-14", 100)
    assert f["lost_kwh"] == pytest.approx(kwh[bad].sum(), rel=0.15)


def test_missing_days_are_not_a_loss(tmp_path):
    hours, kwh = production()
    keep = (hours < np.datetime64("2025-05-05")) | (hours >= np.datetime64("2025-05-25"))
    r = run(tmp_path, hours[keep], kwh[keep])
    assert r["findings"] == [] and any(n.startswith("20 days have no") for n in r["notes"])


def test_an_east_west_roof(tmp_path):
    hours, east = production(size=2, facing=90)
    _, west = production(size=2, facing=270)
    r = run(tmp_path, hours, east + west, roof=["2,35,E", "2,35,W"])
    assert r["findings"] == [] and r["notes"] == [] and r["size_kwp"] == 4


def test_far_from_greenwich_days_are_not_cut(tmp_path):
    place = (37.8, -122.4)
    hours, kwh = production(place=place)
    bad = (hours >= np.datetime64("2025-05-05T08")) & (hours < np.datetime64("2025-05-15T08"))
    r = run(tmp_path, hours, np.where(bad, 0, kwh), where="37.8,-122.4", sunlight="nasa")
    assert [(f["from"], f["to"]) for f in r["findings"]] == [("2025-05-05", "2025-05-14")]


def test_wrong_clock_and_wrong_size_are_noticed(tmp_path):
    hours, kwh = production()
    r = run(tmp_path, hours + np.timedelta64(3, "h"), kwh)
    assert any("3 hours later" in n for n in r["notes"])
    assert any("more than its size" in n for n in run(tmp_path, hours, kwh, roof="2.9,35,S")["notes"])
    with pytest.raises(ValueError, match="more than 4 kWp of panels can make"):
        run(tmp_path, hours, kwh * 1000)


def test_sunlight_that_ends_early(tmp_path):
    def late(hours, *a):
        s = sky(hours, *a)
        s["ghi"] = np.where(hours >= np.datetime64("2025-10-01"), np.nan, s["ghi"])
        return s
    r = run(tmp_path, *production(), light=late, sunlight="nasa")
    assert r["to"] == "2025-09-30" and any("3 months behind" in n for n in r["notes"])


@pytest.mark.parametrize("more, text", [
    ({"where": "Milan"}, "latitude,longitude"), ({"roof": "4,35"}, "size in kWp"),
    ({"roof": "4,120,S"}, "not possible"),
    ({"since": "soon"}, "2026-12-01"), ({"strictness": "x"}, "strictness"), ({"price": -1}, "negative")])
def test_clear_errors(tmp_path, more, text):
    with pytest.raises(ValueError, match=text):
        run(tmp_path, *production(days=10), **more)


def test_too_short(tmp_path):
    with pytest.raises(ValueError, match="At least 8 months"):
        run(tmp_path, *production(days=100))


def test_since_hides_old_findings(tmp_path):
    hours, kwh = production()
    bad = (hours >= np.datetime64("2025-04-01")) & (hours < np.datetime64("2025-07-01"))
    kwh = kwh * np.where(bad, 0.6, 1)
    assert run(tmp_path, hours, kwh, since="2025-09-01")["findings"] == []
    assert len(run(tmp_path, hours, kwh, since="2025-05-01")["findings"]) == 1


def test_command_and_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("solar_kit.sun.sunlight", sky)
    monkeypatch.chdir(tmp_path)
    hours, kwh = production()
    p = write(tmp_path / "a<b.csv", hours, kwh * np.where(hours >= np.datetime64("2025-06-10"), 0.7, 1))
    args = ["check", str(p), "--place", "45.46,9.19", "--panels", "4,35,S", "--timezone", "UTC", "--price", "0.3"]
    assert cli.main([*args, "--currency", "EUR", "--out", "report"]) == 0
    text = capsys.readouterr().out
    assert "Since 2025-06-" in text and "EUR" in text and "Still going" in text
    page = (tmp_path / "report" / "report.html").read_text()
    assert "a&lt;b.csv" in page and "a<b" not in page and "<svg" in page
    assert len(list(csv.DictReader(open(tmp_path / "report" / "findings.csv", encoding="utf-8-sig")))) == 1
    assert cli.main([*args, "--json", "--strict"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["findings_total"] == 1 and "series" not in r
    assert cli.main(["check", "nothing.csv", *args[2:]]) == 2
    assert "No such file" in capsys.readouterr().err


def test_level_is_explained():
    low = report.level({"level": {"percent_of_ideal": 60, "homes_below_percent": 5}})
    assert "Fewer than 1 in 10" in low and "82%" in low
