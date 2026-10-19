"""Tick-fill report: real tester fills against the bar model, and tester swaps against the table (task 6.4).

Spec reference-validation, "Tick-fill report". Report only; nothing here enters the decision.

    uv run python -m engine.tick_report      (reads outputs/validation/logs/*.log, writes tick_fill_report.json)

Each tester trade is logged twice: the real order ("ledger": "real", tick fills, the tester's USD P&L) and the
bar model ("ledger": "bar_model"), matched by label.

- Fills: g difference = real gross − bar-model gross; entry and exit fill differences in pips.
- Swaps: the tester logs only total USD P&L, with swaps folded in and commission kept apart. The tester's swap
  is backed out as pnl_usd − dir × (exit − entry) × units ÷ exit fill, the price move converted from JPY to
  USD at the exit fill. On trades held through no rollover this residual measures the conversion noise. The
  table's swap is the same rollovers (entry < R <= exit, 17:00 New York) read from the swap table. Both are
  expressed per day of swap (triple nights count 3, from the table's `days`) as an annual % of the price, the
  table's own unit: pips × pip ÷ price × 365 × 100.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import pip_size

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "outputs" / "validation" / "logs"
OUT = ROOT / "outputs" / "validation" / "tick_fill_report.json"
PAIR = "USDJPY"


def events(path: Path) -> tuple[dict, dict]:
    real, bar = {}, {}
    for line in path.read_text(errors="replace").splitlines():
        if "MW_EVENT " not in line:
            continue
        e = json.loads(line.split("MW_EVENT ", 1)[1])
        if e["ev"] == "trade" and not e.get("replay"):
            (real if e["ledger"] == "real" else bar)[e["label"]] = e
    return real, bar


def swap_rows(real: dict, table: pd.DataFrame, pip: float) -> pd.DataFrame:
    t = table["time_ms"].to_numpy()
    rows = []
    for label, e in real.items():
        held = table.iloc[np.searchsorted(t, e["entry_t"], side="right"):np.searchsorted(t, e["exit_t"], side="right")]
        price_usd = e["dir"] * (e["exit_fill"] - e["entry_fill"]) * e["units"] / e["exit_fill"]
        tester_usd = e["pnl_usd"] - price_usd
        table_pips = float(held["long_pips" if e["dir"] == 1 else "short_pips"].sum())
        days = int(held["days"].sum())
        rows.append({"label": label, "dir": e["dir"], "entry_t": e["entry_t"], "rollovers": len(held), "swap_days": days,
                     "triple_nights": int((held["days"] == 3).sum()),
                     "tester_usd": tester_usd, "tester_pips": tester_usd / e["units"] * e["exit_fill"] / pip,
                     "table_pips": table_pips,
                     "tester_pct_per_day": tester_usd / e["units"] * 36500 / days if days else None,
                     "table_pct_per_day": table_pips * pip / e["exit_fill"] * 36500 / days if days else None})
    return pd.DataFrame(rows)


def run_report(path: Path, table: pd.DataFrame, pip: float) -> tuple[dict, pd.DataFrame]:
    real, bar = events(path)
    both = [k for k in real if k in bar]
    g = np.array([real[k]["gross"] - bar[k]["gross"] for k in both])
    entry = np.array([abs(real[k]["entry_fill"] - bar[k]["entry_fill"]) / pip for k in both])
    exit_ = np.array([abs(real[k]["exit_fill"] - bar[k]["exit_fill"]) / pip for k in both])
    sw = swap_rows(real, table, pip)
    held, flat = sw[sw["rollovers"] > 0], sw[sw["rollovers"] == 0]
    out = {"trades": len(bar), "matched_real": len(both),
           "g_diff_mean": float(g.mean()), "g_diff_sd": float(g.std(ddof=1)), "g_diff_max_abs": float(np.abs(g).max()),
           "entry_fill_diff_pips_max": float(entry.max()), "exit_fill_diff_pips_max": float(exit_.max()),
           "exits_differing_over_0.1pip": int((exit_ > 0.1 + 1e-9).sum()),
           "log": str(path.relative_to(ROOT))}
    out["swaps"] = {
        "trades_with_rollover": len(held), "rollovers": int(held["rollovers"].sum()), "swap_days": int(held["swap_days"].sum()),
        "triple_nights": int(held["triple_nights"].sum()),
        "no_rollover_residual_usd_mean": float(flat["tester_usd"].mean()) if len(flat) else None,
        "no_rollover_residual_usd_max_abs": float(flat["tester_usd"].abs().max()) if len(flat) else None,
        "tester_total_pips": float(held["tester_pips"].sum()), "table_total_pips": float(held["table_pips"].sum()),
    }
    for d, name in ((1, "long"), (-1, "short")):
        h = held[held["dir"] == d]
        for src in ("tester", "table"):
            out["swaps"][f"{name}_{src}_pct_per_day_median"] = float(h[f"{src}_pct_per_day"].median()) if len(h) else None
    return out, sw.assign(run=path.name)


def main():
    table = pd.read_parquet(ROOT / "data" / "swaps" / f"{PAIR}_swaps.parquet").sort_values("time_ms")
    pip = pip_size(PAIR)
    report, per_trade = {}, []
    for path in sorted(LOGS.glob(f"MwBreakoutTrend_{PAIR}_*.log")):
        key = path.stem.split(f"{PAIR}_", 1)[1].rsplit("_", 2)[0]
        report[key], sw = run_report(path, table, pip)
        per_trade.append(sw.assign(run=key))
    OUT.write_text(json.dumps(report, indent=1) + "\n")
    pd.concat(per_trade).to_csv(OUT.with_name("tick_fill_swaps.csv"), index=False)
    print(f"wrote {OUT} and {OUT.with_name('tick_fill_swaps.csv')}")


if __name__ == "__main__":
    main()
