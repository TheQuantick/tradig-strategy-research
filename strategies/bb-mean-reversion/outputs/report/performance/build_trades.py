"""Builds oos_<tf>.csv: run F's out-of-sample positions on all 12 pairs, one file per timeframe, in the column
layout the performance-report script reads. Run from the study folder: python outputs/report/performance/build_trades.py

gross_pnl is the price P&L with the spread paid, before commission and swaps. R is carried through entry_price=0,
stop=risk (USD) and units=1, so that |entry_price - stop| * units equals each position's initial risk in USD.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PAIRS = "EURUSD USDJPY GBPUSD EURGBP EURJPY GBPJPY AUDUSD AUDJPY NZDUSD NZDJPY USDCAD USDCHF".split()
CODE = {"E1_STOP": "SL", "E2_TARGET1": "T1", "E3_TARGET2": "T2", "E4_ADX": "ADX"}

for tf in ("5m", "15m", "1h", "4h"):
    out = []
    for p in PAIRS:
        d = ROOT / "outputs" / "runs" / tf / "F" / p
        pos = pd.read_csv(d / "positions.csv").reset_index().rename(columns={"index": "pos"})
        r = pd.read_csv(d / "halves.csv").pivot(index="pos", columns="half", values="reason").map(CODE.get)
        lab = "A:" + r.A.fillna("-") + " B:" + r.B.fillna("-")
        lab[(r.A == "SL") & (r.B == "SL")] = "stop (both halves)"
        pos["exit_reason"] = pos.pos.map(lab)
        pos = pos[pos.window == "OOS"]
        out.append(pd.DataFrame(dict(pair=p, entry_t=pos.entry_t, exit_t=pos.exit_t, net=pos.net, gross_pnl=pos.gross,
                                     commission=pos.comm, swap=pos.swap, side=pos.dir, exit_reason=pos.exit_reason,
                                     entry_price=0.0, stop=pos.risk, units=1.0)))
    o = pd.concat(out).sort_values("exit_t")
    o.to_csv(OUT / f"oos_{tf}.csv", index=False)
    print(tf, len(o), "positions")
