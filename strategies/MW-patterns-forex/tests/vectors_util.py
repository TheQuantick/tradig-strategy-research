"""Load the shared test vectors (tests/vectors/*.json) for the Python tests."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import Bars

VECTOR_DIR = Path(__file__).resolve().parent / "vectors"


def all_vectors():
    return [json.loads(p.read_text()) for p in sorted(VECTOR_DIR.glob("*.json"))]


def vector_bars(v) -> Bars:
    t = pd.to_datetime([b["t"] for b in v["bars"]], utc=True).as_unit("ms").asi8
    return Bars(t=np.asarray(t, dtype="int64"), bid=np.array([b["bid"] for b in v["bars"]], float),
                ask=np.array([b["ask"] for b in v["bars"]], float))


def vector_theta(v, close):
    from engine.swings import theta_series
    p = v["params"]
    return theta_series(close, theta=p["theta"], series=p["theta_series"], window=p["sigma_window"], mult=p["theta_mult"])


S2_VECTOR_DIR = VECTOR_DIR / "s2"


def s2_vectors():
    return [json.loads(p.read_text()) for p in sorted(S2_VECTOR_DIR.glob("*.json"))]


def s2_params(v):
    from engine.s2 import Params
    p = v["params"]
    return Params(sma_fast=p["sma_fast"], sma_slow=p["sma_slow"], price_scale=p["price_scale"], window=p["window"],
                  atr_period=p["atr_period"], stop_atr_mult=p["stop_atr_mult"], study_start_ny=p["study_start_ny"])


def s2_breakouts(v):
    brk = np.zeros(len(v["bars"]), dtype=np.int8)
    for b in v["breakouts"]:
        brk[b["bar"]] = b["dir"]
    return brk
