"""Load the study 3 shared test vectors (tests/vectors/study3/*.json) for the Python tests."""

import json

from vectors_util import VECTOR_DIR, vector_bars  # noqa: F401  (re-exported for the study 3 tests)

STUDY3_VECTOR_DIR = VECTOR_DIR / "study3"


def study3_vectors(with_bars: bool | None = None):
    vs = [json.loads(p.read_text()) for p in sorted(STUDY3_VECTOR_DIR.glob("*.json"))]
    return vs if with_bars is None else [v for v in vs if bool(v["bars"]) == with_bars]


def study3_params(v):
    from engine.s2 import Params
    p = v["params"]
    return Params(sma_fast=p["sma_fast"], sma_slow=p["sma_slow"], price_scale=p["price_scale"],
                  atr_period=p["atr_period"], stop_atr_mult=p["stop_atr_mult"], study_start_ny=p["study_start_ny"])
