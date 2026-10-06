"""Which instruments have an edge? Exploratory, per instrument and per cell (TSR-10, after the D5 tests).

Covers every instrument tested in TSR-9 and TSR-10, filter off and on, R1 and FULL:
* FX (2014-09-01 -> 2020-08-31): EUR/USD, USD/JPY, GBP/USD (studies HOLDOUT and HOLDOUT_FULL) and
  AUD/USD, NZD/USD, USD/CAD (study HOLDOUT_NEW_PAIRS), read with the FX strategy's own, unmodified
  `tester_logs` (loaded read-only from its folder). TSR-9 never ran FULL with the filter off on the
  first three pairs; those rows are reported as not run.
* Crypto (2019-07-01 -> 2026-09-22): BTC/USD and ETH/USD (study HOLDOUT_CRYPTO, this strategy).

For each (instrument, mode, filter), pooling 4h and 1h, and for each cell: positions, mean net P&L
in N, a 95% bootstrap interval, the mean without the 5 best positions, and two one-sided bootstrap
p-values, for H1: mean > 0 (an edge) and for H1: mean < 0 (a loss), resampling within timeframe as
the D5 tests resample within cell. Each is Holm-adjusted across every instrument-level row together
(and separately across cells), so "edge" and "loses" face the same bar.

**Not pre-registered.** This answers a question asked after the results were known, over many
instruments at once; it is descriptive and does not change the D5 decisions.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import tester_logs as tl

N_BOOT = 10_000
SEED = 20261006
ALPHA = 0.05
FX_ROOT = tl.ROOT.parent / "bb-breakout-turtles-jforex"


def _fx_tester_logs():
    """The FX strategy's own tester_logs module, loaded from its folder without modifying it."""
    name = "fx_tester_logs"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, FX_ROOT / "analysis" / "tester_logs.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def _mode(r) -> str:
    return r.sheet_mode or r.header.get("mode", "")


def load_positions() -> pd.DataFrame:
    """One row per closed position: asset class, instrument, timeframe, mode (R1/FULL), filter (off/on), pnl_n."""
    fx = _fx_tester_logs()
    sources = [("FX", fx, fx.HOLDOUT), ("FX", fx, fx.HOLDOUT_FULL), ("FX", fx, fx.HOLDOUT_NEW_PAIRS),
               ("crypto", tl, tl.HOLDOUT_CRYPTO)]
    frames = []
    for asset, module, study in sources:
        for r in module.load_pass_runs(study):
            p = r.positions[["pnl_n"]].copy()
            p["asset"] = asset
            p["window"] = study.window
            p["instrument"], p["tf"] = r.instrument, r.tf
            p["mode"] = {"UNITS_ONLY": "R1", "FULL": "FULL"}[_mode(r)]
            p["filter"] = r.run.lower()
            frames.append(p)
    return pd.concat(frames, ignore_index=True)


def _boot(groups: list[np.ndarray], rng: np.random.Generator) -> np.ndarray:
    """Resampled pooled means, resampling each group at its own size."""
    total = sum(len(g) for g in groups)
    s = np.zeros(N_BOOT)
    for g in groups:
        s += g[rng.integers(0, len(g), size=(N_BOOT, len(g)))].sum(axis=1)
    return s / total


def holm(p: pd.Series) -> pd.Series:
    order = p.sort_values().index
    m = len(p)
    adjusted, running = pd.Series(index=p.index, dtype=float), 0.0
    for k, idx in enumerate(order):
        running = max(running, min(1.0, (m - k) * p[idx]))
        adjusted[idx] = running
    return adjusted


def _summarise(df: pd.DataFrame, keys: list[str], strata: str | None, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for key, g in df.groupby(keys, sort=True):
        x = g["pnl_n"].to_numpy(dtype=float)
        groups = [s["pnl_n"].to_numpy(dtype=float) for _, s in g.groupby(strata)] if strata else [x]
        boot = _boot(groups, rng)
        lo, hi = np.percentile(boot, [2.5, 97.5])
        srt = np.sort(x)
        rows.append(dict(zip(keys, key if isinstance(key, tuple) else (key,)),
                         asset=g["asset"].iloc[0], window=g["window"].iloc[0], positions=len(x),
                         mean_pnl_n=x.mean(), ci95_low=lo, ci95_high=hi,
                         mean_without_top5=srt[:-5].mean() if len(x) > 5 else np.nan,
                         p_edge=float((boot <= 0).mean()), p_loss=float((boot >= 0).mean())))
    t = pd.DataFrame(rows)
    t["p_edge_holm"] = holm(t["p_edge"])
    t["p_loss_holm"] = holm(t["p_loss"])
    t["verdict"] = np.where(t["p_edge_holm"] < ALPHA, "edge",
                            np.where(t["p_loss_holm"] < ALPHA, "loses", "no detectable edge"))
    return t.set_index(keys)


def by_instrument(pos: pd.DataFrame) -> pd.DataFrame:
    """Per (instrument, mode, filter), 4h and 1h pooled, resampled within timeframe. Holm over all rows."""
    t = _summarise(pos, ["instrument", "mode", "filter"], "tf", SEED)
    # Make the gap explicit: TSR-9 ran no FULL filter-off runs on its three original pairs.
    missing = [(i, "FULL", "off") for i in ("EUR/USD", "USD/JPY", "GBP/USD") if (i, "FULL", "off") not in t.index]
    if missing:
        t = pd.concat([t, pd.DataFrame(index=pd.MultiIndex.from_tuples(missing, names=t.index.names),
                                       data={"asset": "FX", "verdict": "not run"})])
    return t.sort_index()


def by_cell(pos: pd.DataFrame) -> pd.DataFrame:
    """Per (instrument, tf, mode, filter). Holm over all cells."""
    return _summarise(pos, ["instrument", "tf", "mode", "filter"], None, SEED + 1)


def verdict_grid(t: pd.DataFrame) -> pd.DataFrame:
    """Instrument x (mode, filter) grid of verdicts with the mean, for a one-glance answer."""
    cell = t.apply(lambda r: r["verdict"] if r["verdict"] == "not run"
                   else f"{r['verdict']} ({r['mean_pnl_n']:+.3f})", axis=1)
    grid = cell.unstack(["mode", "filter"])
    cols = [c for c in [("R1", "off"), ("R1", "on"), ("FULL", "off"), ("FULL", "on")] if c in grid.columns]
    order = ["EUR/USD", "USD/JPY", "GBP/USD", "AUD/USD", "NZD/USD", "USD/CAD", "BTC/USD", "ETH/USD"]
    return grid.reindex(index=[i for i in order if i in grid.index], columns=cols)
