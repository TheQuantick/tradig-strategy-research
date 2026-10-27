"""Study 3, the tick-by-tick run (task 8.2; spec study3-validation, "TICKS-mode run").

Reads the JForex tester logs of java/jforex/MwStudy3Strategy in TICKS mode (MW_EVENT trade lines), re-prices every
trade with the study's costs: the commission of 18 USD per million on each side and the historical swap table
(data/swaps), not JForex's current-rate swaps. It then sets the number of trades, the net mean per trade and the
total net P&L next to the Python run's (outputs/study3/run/results.json), and flags a sign change of the net mean.

Written after the freeze (deviation D-4). It reads outputs only and changes no test.

Run: uv run python -m analysis.study3_ticks <S2-0 log> <S2-0G log>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.study3_run import read_java
from engine.costs import SwapTable, trade_return
from engine.swaps import pip_size

OUT = Path("outputs/study3/ticks")
STRATEGY = {"S2-0": "S2-0 1h", "S2-0G": "S2-0G 1h"}


def reprice(log: Path, swaps: SwapTable) -> pd.DataFrame:
    tr = pd.DataFrame(read_java(log).get("trade", []))
    tr = tr[tr["mode"] == "TICKS"].reset_index(drop=True)
    tr["swap_hist"] = [swaps.total(int(d), int(a), int(b)) for d, a, b in zip(tr["dir"], tr["entry_t"], tr["exit_t"])]
    tr["ret_hist"] = [trade_return(int(d), float(e), float(x), float(s))
                      for d, e, x, s in zip(tr["dir"], tr["entry_fill"], tr["exit_fill"], tr["swap_hist"])]
    return tr


def compare(logs: dict[str, Path], results: Path = Path("outputs/study3/run/results.json"),
            data: Path = Path("data"), out: Path = OUT) -> dict:
    swaps = SwapTable.from_frame(pd.read_parquet(data / "swaps" / "USDJPY_swaps.parquet"), pip_size("USDJPY"))
    res = json.loads(results.read_text())
    summary = {"commit": res["commit"], "logs": {v: str(p) for v, p in logs.items()}, "strategies": {}}
    for v, log in logs.items():
        tr = reprice(log, swaps)
        tr.to_csv(out / f"trades_{v}.csv", index=False)
        py = res["reported"][STRATEGY[v]]["window"]["all"]
        r = tr["ret_hist"].to_numpy(float)
        tk = {"n": len(r), "mean": float(r.mean()) if len(r) else None, "total": float(r.sum()),
              "exit_reasons": tr["exit_reason"].value_counts().to_dict(),
              "first_entry_t": int(tr["entry_t"].min()) if len(r) else None,
              "last_exit_t": int(tr["exit_t"].max()) if len(r) else None}
        sign_change = (py["mean"] is not None and tk["mean"] is not None and np.sign(py["mean"]) != np.sign(tk["mean"]))
        summary["strategies"][STRATEGY[v]] = {"python": {k: py[k] for k in ("n", "mean", "total")}, "ticks": tk,
                                              "sign_change": bool(sign_change)}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float) + "\n")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("s20_log", type=Path)
    ap.add_argument("s20g_log", type=Path)
    args = ap.parse_args(argv)
    s = compare({"S2-0": args.s20_log, "S2-0G": args.s20g_log})
    print(json.dumps(s["strategies"], indent=1, default=float))


if __name__ == "__main__":
    main()
