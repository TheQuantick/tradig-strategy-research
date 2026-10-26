"""Phase 0: the cost layers and the neighbour check on AUDUSD/USDCAD, and the A/B/C kill rules (spec phase0-gate,
directive 2 Phase 0, design D7).

This data has been seen, so the gate is a set of kill rules on the sign of each result, not a significance test.
The rules were fixed on 2026-10-22, before any neighbour was computed.

What it scores, on 15m, 1h and 4h, with the Kalman hedge (run F rules):

- the base setting (H = 21 trading days, M = 8H, entry 2 <= |z| < 3.5, T_max = 4H) in three cost layers: bid/ask
  only, plus commission, plus swaps; on its own full window (next to the discovery numbers) and on the common
  window;
- six neighbours, each changing one field of the base, with all costs, on the common window.

The common window keeps only trades whose signal bar is at or after bar 16 x 21 x bars per day, the warm-up of the
longest setting (M = 16H). Every setting still runs its own filter and indicators from bar 0.

The gate. A setting is positive if its net mean P&L per trade, after all costs, is above 0 on at least 2 of the 3
timeframes. The gate passes only if:
- A, base: the base setting is positive;
- B, plateau: at least 4 of the 6 neighbours are positive;
- C, no spike: on every axis, at least one of its two neighbours is positive.
No parameter changes after the gate, even if a neighbour beats the base.

Run: python -m engine.phase0      (writes outputs/phase0/)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import core, indicators, run
from engine.indicators import Params

PAIR = run.DEV_PAIR
TIMEFRAMES = ("15m", "1h", "4h")
OUT = run.STUDY_DIR / "outputs" / "phase0"

BASE = indicators.BASE
SETTINGS = {
    "base": BASE,
    "M=4H": Params(m_mult=4), "M=16H": Params(m_mult=16),
    "entry 1.5": Params(z_entry=1.5), "entry 2.5": Params(z_entry=2.5),
    "H=10d": Params(h_days=10), "H=30d": Params(h_days=30),
}
AXES = {"memory": ("M=4H", "M=16H"), "entry": ("entry 1.5", "entry 2.5"), "horizon": ("H=10d", "H=30d")}
NEIGHBOURS = tuple(n for pair in AXES.values() for n in pair)
LAYERS = {"bid/ask": (False, False), "+commission": (True, False), "+swaps": (True, True)}
MIN_POSITIVE_TF = 2
MIN_POSITIVE_NEIGHBOURS = 4


def common_start(tf: str) -> int:
    """The first scored signal bar: 16 x 21 x bars per day into the pair frame."""
    return 16 * 21 * indicators.BARS_PER_DAY[tf]


# --- Gate ---------------------------------------------------------------------------------------------

def positive(means: dict[str, float]) -> bool:
    """Above 0 on at least 2 of the 3 timeframes. A missing or non-finite mean does not count as above 0."""
    return sum(1 for tf in TIMEFRAMES if np.isfinite(means.get(tf, np.nan)) and means[tf] > 0) >= MIN_POSITIVE_TF


def gate(means: dict[str, dict[str, float]]) -> dict:
    """The A/B/C rules on {setting: {tf: net mean after all costs, common window}}."""
    pos = {s: positive(means[s]) for s in SETTINGS}
    a = pos["base"]
    n_pos = sum(pos[s] for s in NEIGHBOURS)
    b = n_pos >= MIN_POSITIVE_NEIGHBOURS
    axes = {ax: any(pos[s] for s in pair) for ax, pair in AXES.items()}
    c = all(axes.values())
    return {"positive": pos, "A_base": a, "B_plateau": b, "positive_neighbours": n_pos, "C_no_spike": c,
            "axes": axes, "passed": bool(a and b and c), "verdict": "GO" if a and b and c else "NO-GO"}


# --- Scoring ------------------------------------------------------------------------------------------

def _row(setting, tf, layer, window, tr):
    net = tr["net"].to_numpy()
    return {"setting": setting, "tf": tf, "layer": layer, "window": window, "trades": len(tr),
            "net_bp": 1e4 * net.mean() if len(tr) else np.nan,
            "gross_bp": 1e4 * tr["gross"].mean() if len(tr) else np.nan,
            "spread_bp": 1e4 * tr["spread"].mean() if len(tr) else np.nan,
            "commission_bp": 1e4 * tr["commission"].mean() if len(tr) else np.nan,
            "swap_bp": 1e4 * (tr["swap_a"] + tr["swap_b"]).mean() if len(tr) else np.nan,
            "win_rate": float((net > 0).mean()) if len(tr) else np.nan,
            "first_signal": int(tr["signal"].min()) if len(tr) else -1}


def score(tfs=TIMEFRAMES, raw_dir: Path = run.bars.RAW, git=run._git) -> tuple[pd.DataFrame, dict]:
    """The Phase 0 table (one row per setting, timeframe, cost layer and window) and the all-cost trade lists."""
    rows, trades = [], {}
    for tf in tfs:
        pf = run.pair_frame(*PAIR, tf, raw_dir, git)
        start = common_start(tf)
        for name, p in SETTINGS.items():
            _, inp = run.prepare(*PAIR, tf, p, "kalman", raw_dir, git, pf=pf)
            layers = LAYERS if name == "base" else {"+swaps": LAYERS["+swaps"]}
            for layer, (comm, sw) in layers.items():
                tr = core.simulate(inp, p.z_entry, core.RULE, comm, sw).trades
                common = tr[tr["signal"] >= start].reset_index(drop=True)
                if name == "base":
                    rows.append(_row(name, tf, layer, "full", tr))
                rows.append(_row(name, tf, layer, "common", common))
                if layer == "+swaps":
                    trades[(name, tf)] = common
    return pd.DataFrame(rows), trades


def all_cost_means(table: pd.DataFrame) -> dict[str, dict[str, float]]:
    t = table[(table["layer"] == "+swaps") & (table["window"] == "common")]
    return {s: {r.tf: r.net_bp for r in t[t["setting"] == s].itertuples()} for s in SETTINGS}


def write(table: pd.DataFrame, trades: dict, result: dict, out: Path = OUT, git=run._git) -> None:
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "phase0_table.csv", index=False, float_format="%.6f")
    for (name, tf), tr in trades.items():
        tr.to_parquet(out / f"trades_{name.replace(' ', '_').replace('=', '')}_{tf}.parquet", index=False)
    info = {"pair": "/".join(PAIR), "hedge": "kalman", "timeframes": list(TIMEFRAMES),
            "common_start_bar": {tf: common_start(tf) for tf in TIMEFRAMES},
            "settings": {k: {"h_days": p.h_days, "m_mult": p.m_mult, "z_entry": p.z_entry} for k, p in SETTINGS.items()},
            "git": run.git_state(git), "gate": result}
    (out / "gate.json").write_text(json.dumps(info, indent=2) + "\n")


def main() -> int:
    table, trades = score()
    result = gate(all_cost_means(table))
    write(table, trades, result)
    with pd.option_context("display.width", 160, "display.max_columns", 20):
        print(table.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
