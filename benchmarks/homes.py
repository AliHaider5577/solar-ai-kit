"""The homes used for tuning and testing, as hourly Wh per kWp. The data is not included; see the sources in README."""

import os
import pickle
from pathlib import Path

DATA = Path(os.environ.get("SOLAR_DATA", Path(__file__).parent / "data"))


def load(name):
    """name: uk or nl. -> {id: dict(area, tune, made, el, az, ideal={source: array}, direct={...})}"""
    with open(DATA / f"{name}.pkl", "rb") as f:
        return pickle.load(f)
