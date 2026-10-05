"""In-sample check of the regime filter on 2020–2026 (TSR-9 design D7; descriptive only).

Each cell pairs a `regimeFilter=true` headless run on TSR-7's window with the TSR-7 R1
run of the same instrument and timeframe (the filter-off counterpart, reproduced
headless by the D3 regression).

* `cell_table`: per run, positions, mean / total P&L in N (net of commission), net USD,
  win rate, realised max drawdown, and the filter's signal counts.
* `split_table`: the TSR-7 R1 positions split by the filter's decision on the same
  signal bar, read from the filter-on run's REGIME lines. Signals TSR-7 took but the
  filter-on run never evaluated (it was in a different position) are `not evaluated`.

No p-values: the filter was found on this window (benchmark trades), so nothing here
is a test.

    uv run --no-project --with pandas --with numpy python -m analysis.insample_compare \
        <filter-on log> <TSR-7 R1 log> [<filter-on log> <TSR-7 R1 log> ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.tester_logs import PERIOD_OF_TF, REDUCED, ROOT, STARTING_EQUITY, _positions, load_pass_runs, parse_log

INSAMPLE = ROOT / "outputs" / "messages-insample"
TF_OF_PERIOD = {v: k for k, v in PERIOD_OF_TF.items()}


def _load(path: Path) -> tuple[dict, pd.DataFrame]:
    p = parse_log(path)
    pos = _positions(p["closes"], p["fills"], p["dv"], p["regime"])
    # Signal bar of each position, from its Unit 1 FILL (`signalBar=`), to match REGIME lines.
    signal_bar = {}
    for line in path.read_text(errors="replace").splitlines():
        msg = line.split(",", 1)[1] if line[:4].isdigit() and "," in line[:25] else line
        if msg.startswith("FILL ") and " unit=1 " in msg:
            kv = dict(x.split("=", 1) for x in msg.split() if "=" in x)
            signal_bar[int(kv["pos"])] = msg.split("signalBar=")[1][:19]
    pos["signal_bar"] = pos["pos"].map(signal_bar)
    return p, pos


def _metrics(label: str, p: dict, pos: pd.DataFrame) -> dict:
    eq = STARTING_EQUITY + pos.sort_values("exit_time")["net"].cumsum()
    peak = np.maximum.accumulate(np.concatenate([[STARTING_EQUITY], eq.to_numpy()]))[1:]
    s = p["summary"]
    return dict(run=label, regimeFilter=p["header"].get("regimeFilter", "false"),
                positions=len(pos), mean_pnl_n=pos.pnl_n.mean(), sum_pnl_n=pos.pnl_n.sum(),
                net_usd=pos.net.sum(), win_rate=(pos.net > 0).mean(),
                max_dd_usd=(peak - eq.to_numpy()).max() if len(pos) else 0.0,
                signals=int(s.get("longSignals", 0)) + int(s.get("shortSignals", 0)),
                regime_evaluated=s.get("regimeEvaluated", "n/a"),
                regime_rejected=s.get("regimeRejected", "n/a"))


def cell_table(on: Path, off: Path, label: str) -> pd.DataFrame:
    p_on, pos_on = _load(on)
    p_off, pos_off = _load(off)
    return pd.DataFrame([_metrics(f"{label} TSR-7 R1 (off)", p_off, pos_off),
                         _metrics(f"{label} filter on", p_on, pos_on)]).set_index("run")


def split_table(on: Path, off: Path, label: str) -> pd.DataFrame:
    p_on, _ = _load(on)
    _, pos_off = _load(off)
    decision = {r["t"]: r["pass"] == "true" for r in p_on["regimes"]}
    pos_off["filter"] = pos_off["signal_bar"].map(
        lambda t: "not evaluated" if t not in decision else ("accepted" if decision[t] else "rejected"))
    g = pos_off.groupby("filter")
    out = pd.DataFrame({"positions": g.size(), "mean_pnl_n": g.pnl_n.mean(), "sum_pnl_n": g.pnl_n.sum(),
                        "net_usd": g.net.sum(), "win_rate": g.net.apply(lambda x: (x > 0).mean())})
    out.index = [f"{label} TSR-7 positions, filter {i}" for i in out.index]
    return out


# --------------------------------------------------------------------------- notebook helpers


def find_cells() -> dict[tuple[str, str], tuple[Path, Path]]:
    """(instrument, tf) -> (filter-on log, TSR-7 R1 log) for every complete log in `INSAMPLE`.

    Only `*.log` files are read (a run stopped before its end is kept as `*.partial-*`),
    and a log counts only if it has a RUN_SUMMARY and `regimeFilter=true`.
    """
    tsr7 = {(r.instrument, r.tf): r.log for r in load_pass_runs(REDUCED) if r.run == "R1"}
    cells = {}
    for log in sorted(INSAMPLE.glob("*.log")):
        p = parse_log(log)
        if not p["summary"] or p["header"].get("regimeFilter") != "true":
            continue
        key = (p["header"]["instrument"], TF_OF_PERIOD[p["header"]["period"]])
        cells[key] = (log, tsr7[key])
    return cells


def split_positions(on: Path, off: Path) -> pd.DataFrame:
    """TSR-7 R1 positions of one cell, each labelled with the filter's decision on its signal bar."""
    p_on, _ = _load(on)
    _, pos = _load(off)
    decision = {r["t"]: r["pass"] == "true" for r in p_on["regimes"]}
    pos["filter"] = pos["signal_bar"].map(
        lambda t: "not evaluated" if t not in decision else ("accepted" if decision[t] else "rejected"))
    return pos


def robustness_table(split: dict[tuple[str, str], pd.DataFrame]) -> pd.DataFrame:
    """Mean P&L in N with its standard error, t, and the mean without the 5 best positions,
    for accepted and rejected TSR-7 positions, per cell and pooled. Descriptive only."""
    rows = []
    frames = [df.assign(cell=f"{k[0]} {k[1]}") for k, df in split.items()]
    pooled = pd.concat(frames).assign(cell="pooled") if frames else pd.DataFrame()
    for df in frames + ([pooled] if len(frames) > 1 else []):
        for side in ("accepted", "rejected"):
            x = df.loc[df["filter"] == side, "pnl_n"]
            se = x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan
            rows.append(dict(cell=df["cell"].iloc[0], filter=side, n=len(x), mean_pnl_n=x.mean(),
                             sd=x.std(ddof=1), se=se, t=x.mean() / se if se else np.nan,
                             mean_without_top5=x.sort_values().iloc[:-5].mean() if len(x) > 5 else np.nan))
    return pd.DataFrame(rows).set_index(["cell", "filter"])


if __name__ == "__main__":
    args = [Path(a) for a in sys.argv[1:]]
    pd.set_option("display.width", 220)
    pd.set_option("display.float_format", "{:.3f}".format)
    for on, off in zip(args[::2], args[1::2]):
        h = parse_log(on)["header"]
        label = f"{h.get('instrument')} {h.get('period')}"
        print(cell_table(on, off, label).to_string(), "\n")
        print(split_table(on, off, label).to_string(), "\n")
