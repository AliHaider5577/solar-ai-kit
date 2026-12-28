import json

import numpy as np
import pytest
from helpers import PLACE, production, sky, write

from solar_kit import facts, kit, sun
from solar_kit.cli import main
from solar_kit.skills import available, install_skills

START = np.datetime64("2025-05-10")


def first(tmp_path, change, days=620):
    """change(kwh, hour of the day, day since the start) -> kwh"""
    hours, kwh = production(days=days)
    since = (hours - START.astype("datetime64[h]")).astype(int) // 24
    p = write(tmp_path / "a.csv", hours, np.where(since >= 0, change(kwh, (hours.astype(int) + 1) % 24, since), kwh))
    return facts.add(*kit.analyse(p, "45.46,9.19", "4,35,S", timezone="UTC", light=sky), 1)[0]


def test_one_string(tmp_path):
    f = first(tmp_path, lambda k, h, d: k * 0.67)
    assert f["check"][0] == "string" and f["facts"]["development"] == "sudden" and "index" not in f
    assert "percent_of_hours_without_output" not in f["facts"]  # nobody should read 0 as "never stopped"


def test_morning_shade(tmp_path):
    f = first(tmp_path, lambda k, h, d: np.where(h < 11, k * 0.3, k))
    parts = f["facts"]["percent_less_by_time_of_day"]
    assert f["check"][0] == "shade" and parts["morning"] > 60 and abs(parts["afternoon"]) < 6


def test_growing_dirt(tmp_path):
    f = first(tmp_path, lambda k, h, d: k * (1 - 0.35 * np.clip(d / 120, 0, 1)), 640)
    assert f["check"][0] == "dirt" and f["facts"]["percent_less_lately"] > f["facts"]["percent_less_at_first"] + 8


def test_a_limit(tmp_path):
    f = first(tmp_path, lambda k, h, d: np.minimum(k, 1.2))
    assert f["check"][0] == "limit" and f["facts"]["same_output_in_all_strong_sun"]


def test_inverter_that_stops(tmp_path):
    f = first(tmp_path, lambda k, h, d: np.where((d * 24 + h) // 3 % 5 == 0, 0, k))
    assert f["check"][0] == "stops" and f["facts"]["percent_of_hours_without_output"] >= 10


def test_no_production():
    f = {"kind": "none", "from": "2026-01-10"}
    assert facts.matching(f, {}) == ["off", "snow", "data"]
    assert "snow" not in facts.matching(f, {}, north=False)
    assert "snow" not in facts.matching(f | {"from": "2026-06-01"}, {})


def test_facts_command(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sun, "sunlight", sky)
    hours, kwh = production()
    p = write(tmp_path / "a.csv", hours, kwh * np.where(hours >= START, 0.67, 1))
    (tmp_path / "n.md").write_text("# Tree\nThe neighbour's tree is tall.\n# Inverter\nNew in 2024.")
    args = ["facts", str(p), "--place", f"{PLACE[0]},{PLACE[1]}", "--panels", "4,35,S", "--timezone", "UTC"]
    assert main([*args, "--notes", str(tmp_path / "n.md"), "--out", str(tmp_path / "r"), "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    f = r["biggest_findings"][0]
    assert f["check"][0]["what"] and "index" not in f and [n["title"] for n in r["your_notes"]] == ["Tree", "Inverter"]
    page = (tmp_path / "r" / "report.html").read_text(encoding="utf-8")
    assert "What to check first" in page and "written by AI" not in page
    assert main(args) == 0 and "Check: Part of the panels not working" in capsys.readouterr().out
    assert main([*args, "--top", "9"]) == 2


def test_skills(tmp_path):
    assert available() == ["solar-check", "solar-explain"]
    assert len(install_skills(root=tmp_path)) == 4
    for name in available():
        text = (tmp_path / ".claude/skills" / name / "SKILL.md").read_text(encoding="utf-8")
        _, head, body = text.split("---\n", 2)
        meta = dict(x.split(": ", 1) for x in head.strip().splitlines())
        assert meta["name"] == name and len(meta["description"]) < 1024 and len(body) < 6000
        assert "solar-kit facts FILE" in body
    with pytest.raises(ValueError, match="Unknown skill"):
        install_skills(only=["nope"], root=tmp_path)
