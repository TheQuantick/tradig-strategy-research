"""Workflow steps 1-2 plus the principle-5 cost-feasibility gate.

Runs before any search grid exists.  Writes the data-quality report, the measured
cost model, and C/sigma(T) per instrument.
"""

from __future__ import annotations

import pandas as pd

from . import config as cfg, costs, dataio


def main() -> None:
    disc_end = pd.Timestamp(cfg.DISCOVERY_END, tz="UTC") + pd.Timedelta(days=1)
    conf_start = pd.Timestamp(cfg.CONFIRM_START, tz="UTC")

    qrows, crows, frows = [], [], []
    for inst in cfg.ALL_INSTRUMENTS:
        for tf in ("4H", "1H"):
            ask = dataio.load_bars(inst, tf, cfg.SIGNAL_SIDE)
            bid = dataio.load_bars(inst, tf, cfg.SPREAD_SIDE)
            qrows.append(dataio.quality_report(inst, tf, ask, bid))
            if tf == "4H":
                c = costs.cost_components_pips(inst, ask, bid, disc_end)
                crows.append(c)
                frows.append(costs.feasibility(
                    inst, ask, disc_end, c["c_one_way_pips"], cfg.MAX_HOLD_BARS_4H))

    q = pd.DataFrame(qrows)
    c = pd.DataFrame(crows)
    f = pd.DataFrame(frows)

    # Split accounting, Discovery instruments only.
    srows = []
    for inst in cfg.DISCOVERY_INSTRUMENTS:
        ask = dataio.load_bars(inst, "4H", cfg.SIGNAL_SIDE)
        ts = ask["timestamp"]
        srows.append({
            "instrument": inst,
            "total_bars": len(ask),
            "first_bar": ts.iloc[0],
            "last_bar": ts.iloc[-1],
            "discovery_bars": int((ts < disc_end).sum()),
            "purge_bars": int(((ts >= disc_end) & (ts < conf_start)).sum()),
            "confirmation_bars": int((ts >= conf_start).sum()),
            "discovery_years": round(float((ts[ts < disc_end].iloc[-1] - ts.iloc[0]).days) / 365.25, 2),
            "confirmation_years": round(float((ts.iloc[-1] - ts[ts >= conf_start].iloc[0]).days) / 365.25, 2),
        })
    s = pd.DataFrame(srows)

    out = cfg.OUT_DIR
    q.to_csv(out / "quality" / "stage0_data_quality.csv", index=False)
    c.to_csv(out / "metrics" / "stage0_cost_model.csv", index=False)
    f.to_csv(out / "metrics" / "stage0_cost_feasibility.csv", index=False)
    s.to_csv(out / "metrics" / "stage0_split.csv", index=False)

    pd.set_option("display.width", 200, "display.max_columns", 50)
    print("=== DATA QUALITY (4H) ===")
    print(q[q.timeframe == "4H"].to_string(index=False))
    print("\n=== DATA QUALITY (1H proxy) ===")
    print(q[q.timeframe == "1H"].to_string(index=False))
    print("\n=== SPLIT ===")
    print(s.to_string(index=False))
    print("\n=== COST MODEL (Discovery window, pips) ===")
    print(c.round(4).to_string(index=False))
    print("\n=== COST FEASIBILITY C/sigma(T), T=%d bars ===" % cfg.MAX_HOLD_BARS_4H)
    print(f.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
