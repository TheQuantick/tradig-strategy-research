"""Per-pair driver for runs F and U (and the forced-entry test): inputs, the core, logs, manifest.

prepare() builds the core's input arrays for one pair on the data/raw grid. run_pair() runs
the core, checks the run (lookahead, cost identity, legal states) and writes, under
outputs/runs/<RUN>/<PAIR>/:

- positions.csv   one row per position (signal, entry, exit, P&L, costs, R, sizing)
- units.csv       one row per Unit (fill, notional, commission, swap, gross)
- fills.csv       every fill in time order (entries, adds, exits)
- shadows.csv     every shadow trade and how it ended
- skips.csv       entries and adds skipped for size, leverage or warm-up
- events.csv      the state transitions and lastWinner changes, in order
- equity.csv      mark-to-market equity and state at every 4h close
- manifest.json   parameters, git commit, data files, swap table sha256, grid

Logs are written with fixed column order and float format, and no wall-clock time, so two
runs on the same inputs are byte-identical.

Before the freeze (tasks 5.x), runs are cut at the end of IS with --until 2022-08-01, so no
OOS result is seen before the verdict is frozen.

Run: python -m engine.run F EURUSD [--until 2022-08-01] [--out outputs/runs]
"""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from engine import bars, core, indicators, legality, swaps
from engine.bars import H4_MS, PAIRS, REPO

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "outputs" / "runs"
IS_START = bars.ms("2014-11-10 02:00")
OOS_START = bars.ms("2022-08-01 00:00")
RUNS = {"F": True, "U": False}               # run name -> filters on
FLOAT = "%.12g"

POS_COLS = ["sig", "dir", "kind", "entry_bar", "entry_t", "entry_px", "N", "U", "v_sig", "units", "reason",
            "exit_bar", "exit_t", "exit_px", "v_exit", "exit_spread", "gross_q", "gross", "comm", "swap", "net", "R",
            "risk", "equity", "es", "kdd", "qstar", "add_skips", "adx_pass", "mid_pass", "last_winner", "unit0",
            "fallback", "hold_bars", "exit_j"]
UNIT_COLS = ["pos", "idx", "bar", "t", "px", "spread", "v", "notional", "comm_in", "comm_out", "swap", "gross_q",
             "level", "stop", "j"]
SHADOW_COLS = ["sig", "dir", "fill_bar", "fill_t", "fill", "N", "stop", "end_bar", "end", "exit_px", "win", "R",
               "adx_pass", "mid_pass"]
SKIP_COLS = ["bar", "kind", "dir", "U", "qstar", "value"]
TR_COLS = ["bar", "event", "from", "from_dir", "from_units", "to", "to_dir", "to_units"]
LW_COLS = ["bar", "value", "source"]
SG_COLS = ["t", "chan_end", "adx_end", "close_idx", "daily_last", "fill_t", "kind"]
BAR_COLS = ["equity", "state", "units", "kdd", "fallback", "flat_close", "anchor"]

KIND = {core.K_BREAKOUT: "BREAKOUT", core.K_FAILSAFE_SAME_BAR: "FAILSAFE_SAME_BAR",
        core.K_FAILSAFE_SHADOW: "FAILSAFE_SHADOW", core.K_RANDOM: "RANDOM", core.K_FORCED: "FORCED"}
REASON = {core.E1: "STOP", core.E2: "CHANNEL", core.E3: "END_OF_DATA"}
SHADOW_END = {core.SH_STOP: "STOP", core.SH_E2: "CHANNEL", core.SH_DROP_FAILSAFE: "DROPPED_FAILSAFE",
              core.SH_DROP_EOD: "DROPPED_END_OF_DATA"}
SKIP = {core.SK_SIZE0: "SIZE_ZERO", core.SK_LEV_ENTRY: "LEVERAGE_ENTRY", core.SK_WARMUP_N: "WARMUP_DAILY",
        core.SK_LEV_ADD: "LEVERAGE_ADD"}
EVENT = {v: k[3:] for k, v in vars(core).items() if k.startswith("EV_")}
STATE = {core.ST_FLAT: "FLAT", core.ST_SHADOW: "SHADOW", core.ST_SHADOW_PENDING: "SHADOW_EXIT_PENDING",
         core.ST_OPEN: "OPEN"}
LW_SOURCE = {core.LW_REAL: "REAL", core.LW_SHADOW_STOP: "SHADOW_STOP", core.LW_SHADOW_E2: "SHADOW_CHANNEL"}


class CostIdentityError(AssertionError):
    pass


def git_commit() -> dict:
    def git(*args):
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    dirty = git("status", "--porcelain", "--untracked-files=no")
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(dirty)}


@dataclass
class Prepared:
    pair: str
    inputs: core.Inputs
    data: bars.PairData
    swaps: swaps.Swaps
    n_is: int                     # number of 4h bars whose signal opens before OOS


def prepare(pair: str, until: int | None = None, raw_dir: Path = bars.RAW) -> Prepared:
    """Core inputs for one pair on the data/raw grid; until (UTC ms) cuts the 4h bars before that open time."""
    d = bars.load_pair(pair, raw_dir)
    h4 = d.h4
    if until is not None:
        h4 = h4.head(int(np.searchsorted(h4.t, until, side="left")))
    x = indicators.compute(h4, d.daily)
    conv = bars.conversion(pair, h4, raw_dir)
    sw = swaps.load(pair, conv)
    n = len(h4)
    m5s, m5e = d.m5_start[:n], d.m5_end[:n]
    inputs = core.Inputs(
        t4=h4.t, o=h4.o, h=h4.h, l=h4.l, c=h4.c, oa=h4.oa, ha=h4.ha, la=h4.la, ca=h4.ca,
        hh10=x.hh10, ll10=x.ll10, hh20=x.hh20, ll20=x.ll20, hh55=x.hh55, ll55=x.ll55, mid55=x.mid55,
        adx1=x.adx1, didx=x.didx, n_daily=x.n_daily, chan_end=x.chan_end, adx_end=x.adx_end,
        m5s=m5s, m5e=m5e, t5=d.m5.t, o5=d.m5.o, h5=d.m5.h, l5=d.m5.l, oa5=d.m5.oa, ha5=d.m5.ha, la5=d.m5.la,
        v_close=conv.v_close, v_open=conv.v_open, sw_t=sw.t, cum_long=sw.cum_long, cum_short=sw.cum_short,
        year_first=core.year_first_flags(h4.t),
        meta={"pair": pair, "grid": "data/raw (New York close)", "bars_4h": n,
              "first_bar": _utc(h4.t[0]), "last_bar": _utc(h4.t[-1])})
    return Prepared(pair, inputs, d, sw, int(np.searchsorted(h4.t, OOS_START, side="left")))


def _utc(t) -> str:
    return pd.Timestamp(int(t), unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")


def frames(res: core.Result, t4: np.ndarray) -> dict[str, pd.DataFrame]:
    """The core's tables as labelled frames, with UTC times and names for the codes."""
    pos = pd.DataFrame(res.positions, columns=POS_COLS)
    un = pd.DataFrame(res.units, columns=UNIT_COLS)
    sh = pd.DataFrame(res.shadows, columns=SHADOW_COLS)
    sk = pd.DataFrame(res.skips, columns=SKIP_COLS)
    tr = pd.DataFrame(res.transitions, columns=TR_COLS)
    lw = pd.DataFrame(res.last_winner, columns=LW_COLS)
    sg = pd.DataFrame(res.signals, columns=SG_COLS)
    b = pd.DataFrame(res.bars, columns=BAR_COLS)
    b.insert(0, "time", pd.to_datetime(t4, unit="ms", utc=True).strftime("%Y-%m-%d %H:%M"))
    return {"positions": pos, "units": un, "shadows": sh, "skips": sk, "transitions": tr, "last_winner": lw,
            "signals": sg, "bars": b}


def windows(sig_t: np.ndarray) -> np.ndarray:
    return np.where(sig_t >= OOS_START, "OOS", "IS")


def check_cost_identity(pos: pd.DataFrame) -> None:
    gap = ((pos["gross"] - pos["net"]) - (pos["comm"] + pos["swap"])).abs()
    if len(gap) and gap.max() > 1e-9:
        raise CostIdentityError(f"gross - net != commission + swaps on {int((gap > 1e-9).sum())} positions")


def readable(f: dict[str, pd.DataFrame], t4: np.ndarray) -> dict[str, pd.DataFrame]:
    """Log tables for disk: codes as names, times as UTC strings."""
    utc = lambda s: pd.to_datetime(s.astype("int64"), unit="ms", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")  # noqa
    pos = f["positions"].copy()
    pos.insert(1, "signal_time", utc(pd.Series(t4[pos["sig"].astype(int)])) if len(pos) else [])
    pos.insert(2, "window", windows(t4[pos["sig"].astype(int)]) if len(pos) else [])
    pos["kind"] = pos["kind"].map(KIND)
    pos["reason"] = pos["reason"].map(REASON)
    for col in ("entry_t", "exit_t"):
        pos[col] = utc(pos[col]) if len(pos) else pos[col]
    un = f["units"].copy()
    un["t"] = utc(un["t"]) if len(un) else un["t"]
    sh = f["shadows"].copy()
    sh["end"] = sh["end"].map(SHADOW_END)
    sh["fill_t"] = utc(sh["fill_t"].fillna(-1)).where(sh["fill_t"].notna()) if len(sh) else sh["fill_t"]
    sk = f["skips"].copy()
    sk["kind"] = sk["kind"].map(SKIP)
    tr = f["transitions"].assign(kind="STATE", order=np.arange(len(f["transitions"])))
    tr["event"] = tr["event"].map(EVENT)
    tr["from"] = tr["from"].map(STATE)
    tr["to"] = tr["to"].map(STATE)
    lw = f["last_winner"].assign(kind="LAST_WINNER")
    lw["source"] = lw["source"].map(LW_SOURCE)
    # Fills in time order: each Unit's entry, then each position's exit (one row per Unit closed).
    fills = []
    for _, u in f["units"].iterrows():
        p = f["positions"].iloc[int(u["pos"])]
        side = "BUY" if p["dir"] == 1 else "SELL"
        fills.append((u["t"], int(u["pos"]), int(u["idx"]), "ENTRY" if u["idx"] == 1 else "ADD", side, u["px"],
                      u["spread"]))
        fills.append((p["exit_t"], int(u["pos"]), int(u["idx"]), REASON[int(p["reason"])],
                      "SELL" if side == "BUY" else "BUY", p["exit_px"], p["exit_spread"]))
    fl = pd.DataFrame(fills, columns=["t", "pos", "unit", "what", "side", "px", "spread"])
    if len(fl):
        fl = fl.sort_values(["t", "pos", "what", "unit"], kind="stable").reset_index(drop=True)
        fl["t"] = utc(fl["t"])
    b = f["bars"].copy()
    b["state"] = b["state"].map(STATE)
    return {"positions": pos, "units": un, "fills": fl, "shadows": sh, "skips": sk, "events": tr, "last_winner": lw,
            "equity": b}


def manifest(prep: Prepared, run: str, params: core.Params, extra: dict | None = None) -> dict:
    g = git_commit()
    files = {f"{tf}_{side}": str(bars.raw_path(prep.pair, tf, side).relative_to(REPO))
             for tf, sides in (("4h", ("Bid", "Ask")), ("1d", ("Bid",)), ("5m", ("Bid", "Ask"))) for side in sides}
    conv, _ = bars.CONVERSION[prep.pair]
    m = {"study": "donchian-turtle-study", "run": run, "pair": prep.pair, "filters_on": params.filters_on,
         "params": params.as_dict(), "commit": g["commit"], "dirty": g["dirty"],
         "grid": prep.inputs.meta["grid"], "bars": prep.inputs.meta,
         "windows": {"IS": "2014-11-10 02:00 -> 2022-07-31 23:59 UTC", "OOS": "2022-08-01 00:00 -> 2026-09-01 21:00 UTC"},
         "data": files, "conversion_pair": conv,
         "swap_table": {"path": prep.swaps.path, "sha256": prep.swaps.sha256}}
    m.update(extra or {})
    return m


def write(out_dir: Path, tables: dict[str, pd.DataFrame], man: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False, float_format=FLOAT, lineterminator="\n")
    (out_dir / "manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")


def run_pair(pair: str, run: str = "F", until: int | None = None, out: Path | None = OUT,
             prep: Prepared | None = None, params: core.Params | None = None) -> tuple[Prepared, dict]:
    """Run F or U for one pair; check it; write its logs unless out is None. Returns the labelled frames."""
    prep = prep or prepare(pair, until)
    params = params or core.Params(filters_on=RUNS[run])
    res = core.run(prep.inputs, params, core.RULE)
    f = frames(res, prep.inputs.t4)
    sg = f["signals"].rename(columns={"t": "t", "fill_t": "fill_t"}).astype({"t": "int64"})
    indicators.check_lookahead(sg.assign(fill_t=sg["fill_t"].fillna(-1)), prep.inputs.t4,
                               prep.data.daily.t_close)
    check_cost_identity(f["positions"])
    legality.check(f["transitions"])
    if out is not None:
        extra = {"until": _utc(until) if until is not None else None}
        write(Path(out) / run / pair, readable(f, prep.inputs.t4), manifest(prep, run, params, extra))
    return prep, f


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run F or U for one or more pairs.")
    ap.add_argument("run", choices=sorted(RUNS))
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    ap.add_argument("--until", default=None, help="cut the run before this UTC time, e.g. 2022-08-01 (IS only)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    until = bars.ms(a.until) if a.until else None
    for pair in a.pairs:
        _, f = run_pair(pair, a.run, until, Path(a.out))
        print(f"{a.run} {pair}: {len(f['positions'])} positions, {len(f['shadows'])} shadows, "
              f"{len(f['skips'])} skips -> {Path(a.out) / a.run / pair}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
