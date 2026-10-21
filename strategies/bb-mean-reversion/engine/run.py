"""Per pair and timeframe driver for runs F and U (and the forced-entry test): inputs, the core, logs, manifest.

prepare() builds the core's input arrays for one pair and timeframe on the data/raw grid. run_pair()
runs the core, checks the run (lookahead, cost identity, legal states) and writes, under
outputs/runs/<TF>/<RUN>/<PAIR>/:

- positions.csv    one row per position (signal, entry, sizing, stop, totals, R)
- halves.csv       one row per half (exit reason, fill, P&L, commission, swap, R share)
- fills.csv        every fill in time order (both halves' entries, each half's exit)
- skips.csv        entries skipped for size zero
- events.csv       the state transitions, in order
- signals.csv      every entry decision with the last bar each input read (lookahead log)
- levels.parquet   the target levels used inside every bar with a position open, and their source bar
- equity.parquet   mark-to-market equity and state at every close from the start bar on
- manifest.json    parameters, timeframe, git commit, data files, swap table sha256, grid

Logs are written with fixed column order and float format, and no wall-clock time, so two runs on
the same inputs are byte-identical. The per-bar tables are parquet because the 5-minute run has
about 9 x 10^5 bars.

Before the freeze (tasks 5.x), runs are cut at the end of IS with --until 2022-08-01, so no OOS
result is seen before the verdict is frozen.

Run: python -m engine.run F 1h EURUSD [--until 2022-08-01] [--out outputs/runs]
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
from engine.bars import PAIRS, REPO, TIMEFRAMES

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "outputs" / "runs"
OOS_START = bars.ms("2022-08-01 00:00")
RUNS = {"F": True, "U": False}               # run name -> ADX filter on
FLOAT = "%.12g"

POS_COLS = ["sig", "dir", "kind", "entry_bar", "entry_t", "entry_px", "atr", "D", "stop", "U", "v_sig", "equity",
            "q_risk", "q_lev", "capped", "risk", "adx", "entry_spread", "v_in", "gross", "comm", "swap", "net", "R",
            "exit_bar", "exit_t", "samebar", "fallback", "a_target_first", "sizing_equity"]
HALF_COLS = ["pos", "half", "reason", "exit_bar", "exit_t", "exit_px", "v_exit", "exit_spread", "gross_q", "gross",
             "comm_in", "comm_out", "swap", "net", "R", "exit_j", "hold_bars", "level"]
SKIP_COLS = ["bar", "dir", "q", "equity"]
TR_COLS = ["bar", "event", "from", "from_dir", "to", "to_dir", "pos", "half", "stop"]
LV_COLS = ["k", "src", "pos", "target1", "target2"]
SG_COLS = ["t", "band_end", "adx_end", "atr_end", "trig_lo", "trig_hi", "fill_t", "dir", "pos"]
BAR_COLS = ["equity", "state", "flat_close", "adx_ok", "raw_signal", "samebar", "fallback"]

KIND = {core.K_RULE: "RULE", core.K_RANDOM: "RANDOM", core.K_FORCED: "FORCED"}
REASON = core.EXIT_NAMES
HALF = {core.HALF_A: "A", core.HALF_B: "B"}
EVENT = {v: k[3:] for k, v in vars(core).items() if k.startswith("EV_")}
STATE = {core.ST_FLAT: "FLAT", core.ST_OPEN_AB: "OPEN_AB", core.ST_OPEN_B: "OPEN_B", core.ST_OPEN_A: "OPEN_A"}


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
    tf: str
    inputs: core.Inputs
    data: bars.PairData
    swaps: swaps.Swaps
    n_is: int                     # number of bars that open before OOS


def _utc(t) -> str:
    return pd.Timestamp(int(t), unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")


def inputs_from(pair: str, tf: str, b: bars.Bars, m5: bars.Bars, m5s: np.ndarray, m5e: np.ndarray,
                conv: bars.Conversion, sw: swaps.Swaps, grid: str) -> core.Inputs:
    x = indicators.compute(b)
    return core.Inputs(
        t0=b.t, o=b.o, h=b.h, l=b.l, c=b.c, oa=b.oa, ha=b.ha, la=b.la, ca=b.ca,
        mid=x.mid, ub=x.ub, lb=x.lb, adx=x.adx, atr=x.atr,
        m5s=m5s, m5e=m5e, t5=m5.t, o5=m5.o, h5=m5.h, l5=m5.l, oa5=m5.oa, ha5=m5.ha, la5=m5.la,
        v_close=conv.v_close, v_open=conv.v_open, sw_t=sw.t, cum_long=sw.cum_long, cum_short=sw.cum_short,
        bar_ms=bars.bar_ms(tf),
        meta={"pair": pair, "timeframe": tf, "grid": grid, "bars": len(b),
              "first_bar": _utc(b.t[0]), "last_bar": _utc(b.t[-1])})


def prepare(pair: str, tf: str, until: int | None = None, raw_dir: Path = bars.RAW) -> Prepared:
    """Core inputs for one pair and timeframe on the data/raw grid; until (UTC ms) cuts the bars
    before that open time."""
    d = bars.load_pair(pair, tf, raw_dir)
    b = d.bars
    if until is not None:
        b = b.head(int(np.searchsorted(b.t, until, side="left")))
    n = len(b)
    conv = bars.conversion(pair, tf, b, raw_dir)
    sw = swaps.load(pair, conv)
    inputs = inputs_from(pair, tf, b, d.m5, d.m5_start[:n], d.m5_end[:n], conv, sw, "data/raw")
    return Prepared(pair, tf, inputs, d, sw, int(np.searchsorted(b.t, OOS_START, side="left")))


def frames(res: core.Result, t0: np.ndarray, start: int) -> dict[str, pd.DataFrame]:
    """The core's tables as labelled frames (codes still numeric)."""
    b = pd.DataFrame(res.bars[start:], columns=BAR_COLS)
    b.insert(0, "bar", np.arange(start, start + len(b)))
    b.insert(1, "t", t0[start:start + len(b)])
    return {"positions": pd.DataFrame(res.positions, columns=POS_COLS),
            "halves": pd.DataFrame(res.halves, columns=HALF_COLS),
            "skips": pd.DataFrame(res.skips, columns=SKIP_COLS),
            "transitions": pd.DataFrame(res.transitions, columns=TR_COLS),
            "levels": pd.DataFrame(res.levels, columns=LV_COLS),
            "signals": pd.DataFrame(res.signals, columns=SG_COLS),
            "bars": b}


def windows(sig_t: np.ndarray) -> np.ndarray:
    return np.where(np.asarray(sig_t) >= OOS_START, "OOS", "IS")


def check_cost_identity(pos: pd.DataFrame) -> None:
    gap = ((pos["gross"] - pos["net"]) - (pos["comm"] + pos["swap"])).abs()
    if len(gap) and gap.max() > 1e-9:
        raise CostIdentityError(f"gross - net != commission + swaps on {int((gap > 1e-9).sum())} positions")


def check(f: dict[str, pd.DataFrame], inputs: core.Inputs) -> None:
    """Lookahead, cost identity and state legality; each raises on failure."""
    sg = f["signals"].astype({c: "int64" for c in ("t", "band_end", "adx_end", "atr_end", "trig_lo", "trig_hi",
                                                    "fill_t")})
    indicators.check_lookahead(sg, f["levels"], inputs.t0, inputs.bar_ms)
    check_cost_identity(f["positions"])
    legality.check(f["transitions"])


def _utc_s(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.astype("int64"), unit="ms", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")


def readable(f: dict[str, pd.DataFrame], t0: np.ndarray) -> dict[str, pd.DataFrame]:
    """Log tables for disk: codes as names, times as UTC strings."""
    pos = f["positions"].copy()
    sig = pos["sig"].astype(int).to_numpy()
    pos.insert(1, "signal_time", _utc_s(pd.Series(t0[sig], dtype="int64")) if len(pos) else [])
    pos.insert(2, "window", windows(t0[sig]) if len(pos) else [])
    pos["kind"] = pos["kind"].map(KIND)
    for col in ("entry_t", "exit_t"):
        pos[col] = _utc_s(pos[col]) if len(pos) else pos[col]
    hf = f["halves"].copy()
    hf.insert(1, "window", windows(t0[sig[hf["pos"].astype(int)]]) if len(hf) else [])
    hf["half"] = hf["half"].map(HALF)
    hf["reason"] = hf["reason"].map(REASON)
    hf["exit_t"] = _utc_s(hf["exit_t"]) if len(hf) else hf["exit_t"]

    # Fills in time order: both halves' entries, then each half's exit.
    p, h = f["positions"], f["halves"]
    side_in = np.where(p["dir"].to_numpy() == 1, "BUY", "SELL")
    side_out = np.where(p["dir"].to_numpy() == 1, "SELL", "BUY")
    hp = h["pos"].astype(int).to_numpy()
    ent = pd.DataFrame({"t": p["entry_t"].to_numpy()[hp], "pos": hp, "half": h["half"].map(HALF), "what": "ENTRY",
                        "side": side_in[hp], "px": p["entry_px"].to_numpy()[hp],
                        "spread": p["entry_spread"].to_numpy()[hp]})
    ext = pd.DataFrame({"t": h["exit_t"].to_numpy(), "pos": hp, "half": h["half"].map(HALF),
                        "what": h["reason"].map(REASON), "side": side_out[hp], "px": h["exit_px"].to_numpy(),
                        "spread": h["exit_spread"].to_numpy()})
    fl = pd.concat([ent, ext], ignore_index=True)
    if len(fl):
        fl["entry_first"] = (fl["what"] != "ENTRY").astype(int)
        fl = fl.sort_values(["t", "pos", "entry_first", "half"], kind="stable").drop(columns="entry_first")
        fl = fl.reset_index(drop=True)
        fl["t"] = _utc_s(fl["t"])

    tr = f["transitions"].copy()
    tr.insert(1, "time", _utc_s(pd.Series(t0[tr["bar"].astype(int)], dtype="int64")) if len(tr) else [])
    tr["event"] = tr["event"].map(EVENT)
    tr["from"] = tr["from"].map(STATE)
    tr["to"] = tr["to"].map(STATE)
    sk = f["skips"].copy()
    sk.insert(1, "time", _utc_s(pd.Series(t0[sk["bar"].astype(int)], dtype="int64")) if len(sk) else [])
    b = f["bars"].copy()
    b["state"] = b["state"].map(STATE)
    return {"positions": pos, "halves": hf, "fills": fl, "skips": sk, "events": tr, "signals": f["signals"],
            "levels": f["levels"], "equity": b}


PARQUET = ("levels", "equity")


def manifest(prep: Prepared, run: str, params: core.Params, extra: dict | None = None) -> dict:
    g = git_commit()
    files = {f"{tf}_{side}": str(bars.raw_path(prep.pair, tf, side).relative_to(REPO))
             for tf in sorted({prep.tf, "5m"}) for side in ("Bid", "Ask")}
    conv, _ = bars.CONVERSION[prep.pair]
    if conv is not None and conv != prep.pair:
        files.update({f"conversion_{side}": str(bars.raw_path(conv, prep.tf, side).relative_to(REPO))
                      for side in ("Bid", "Ask")})
    first_is = _utc(prep.inputs.t0[params.start_bar])
    m = {"study": "bb-mean-reversion-study", "run": run, "pair": prep.pair, "timeframe": prep.tf,
         "adx_filter_on": params.adx_filter_on, "params": params.as_dict(),
         "commit": g["commit"], "dirty": g["dirty"], "grid": prep.inputs.meta["grid"], "bars": prep.inputs.meta,
         "windows": {"IS": f"{first_is} -> 2022-07-31 23:59 UTC", "OOS": "2022-08-01 00:00 UTC -> last bar used"},
         "data": files, "conversion_pair": conv,
         "swap_table": {"path": prep.swaps.path, "sha256": prep.swaps.sha256}}
    m.update(extra or {})
    return m


def write(out_dir: Path, tables: dict[str, pd.DataFrame], man: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        if name in PARQUET:
            df.to_parquet(out_dir / f"{name}.parquet", index=False, compression="zstd")
        else:
            df.to_csv(out_dir / f"{name}.csv", index=False, float_format=FLOAT, lineterminator="\n")
    (out_dir / "manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")


def run_dir(out: Path, tf: str, run: str, pair: str) -> Path:
    return Path(out) / tf / run / pair


def run_pair(pair: str, tf: str, run: str = "F", until: int | None = None, out: Path | None = OUT,
             prep: Prepared | None = None, params: core.Params | None = None) -> tuple[Prepared, dict]:
    """Run F or U for one pair and timeframe; check it; write its logs unless out is None.
    Returns the prepared inputs and the labelled frames."""
    prep = prep or prepare(pair, tf, until)
    params = params or core.Params(adx_filter_on=RUNS[run])
    res = core.run(prep.inputs, params, core.RULE)
    f = frames(res, prep.inputs.t0, params.start_bar)
    check(f, prep.inputs)
    if out is not None:
        extra = {"until": _utc(until) if until is not None else None}
        write(run_dir(out, tf, run, pair), readable(f, prep.inputs.t0), manifest(prep, run, params, extra))
    return prep, f


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run F or U for one or more pairs on one timeframe.")
    ap.add_argument("run", choices=sorted(RUNS))
    ap.add_argument("tf", choices=TIMEFRAMES)
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    ap.add_argument("--until", default=None, help="cut the run before this UTC time, e.g. 2022-08-01 (IS only)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    until = bars.ms(a.until) if a.until else None
    for pair in a.pairs:
        _, f = run_pair(pair, a.tf, a.run, until, Path(a.out))
        print(f"{a.run} {a.tf} {pair}: {len(f['positions'])} positions, {len(f['skips'])} skips "
              f"-> {run_dir(Path(a.out), a.tf, a.run, pair)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
