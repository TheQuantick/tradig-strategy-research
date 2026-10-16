"""Exploratory, after the study: do the losses come from the opposite-turning-point exit?

Post-freeze analysis on data already seen; nothing here is part of the study's decision. Every gap-off
trade from 2014 is re-simulated from the same entry bar, direction and stop, with the opposite-turning-
point exit switched off, so only the fixed stop and a time stop of 60 or 120 bars can close it.

Run: uv run python -m analysis.exits
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import report as r
from engine.bars import BAR_MS, PAIRS, TIMEFRAMES, load_bars, load_swaps
from engine.calibration import SPLIT_MS
from engine.execution import simulate_trade

HOLDS = (60, 120)


def run() -> pd.DataFrame:
    rows = []
    for tf in TIMEFRAMES:
        for p in PAIRS:
            b = load_bars(p, tf, r.ROOT / "data", log=lambda s: None)
            sw = load_swaps(p, r.ROOT / "data")
            no_tp = np.zeros(len(b), dtype=np.int8)  # no turning points: the opposite-TP exit never fires
            for _, t in r.window(r.trades(p, tf, "gap_off"), "full").iterrows():
                row = dict(tf=tf, pair=p, oos=t.entry_t >= SPLIT_MS, actual=t.ret)
                for h in HOLDS:
                    s = simulate_trade(b, no_tp, int(t.entry_bar), int(t.dir), float(t.stop), sw, BAR_MS[tf], time_stop_bars=h)
                    row[f"hold{h}"] = s["ret"]
                rows.append(row)
    d = pd.DataFrame(rows)
    for c in ("actual", *(f"hold{h}" for h in HOLDS)):
        d[c] *= 1e4  # net basis points per trade
    return d


if __name__ == "__main__":
    d = run()
    cols = ["actual", *(f"hold{h}" for h in HOLDS)]
    g = d.groupby(["tf", "oos"])[cols]
    print("mean net bp per trade\n", g.mean().round(2), "\ntrades\n", g.size())
    per_pair = d.groupby(["tf", "pair", "oos"])["hold60"].mean().unstack()
    print("pairs positive in both IS and OOS, hold60:", ((per_pair[False] > 0) & (per_pair[True] > 0)).groupby(level=0).sum().to_dict())
    out = r.OUT / "regimes"
    out.mkdir(exist_ok=True)
    d.to_parquet(out / "exit_alternatives.parquet", index=False)
