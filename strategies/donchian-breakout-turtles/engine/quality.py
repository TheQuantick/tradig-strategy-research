"""Data-quality gate (spec market-data).

Before any metric, each of a pair's five files (4h bid and ask, daily bid, 5-minute bid and
ask) must pass four checks:

- no duplicate timestamps;
- bid and ask timestamps identical (for the 4h and 5-minute pairs of files);
- low <= min(open, close) and max(open, close) <= high on every bar;
- ask close >= bid close on every bar.

Known defects are excused by exact-value match against the two CSVs in
strategies/bb-breakout-standard/docs/. The excused bars stay in the backtest and are listed
as accepted exceptions. Any other failure stops the run, naming pair, file, timestamp and
check. Bars with high = low or zero volume are kept and listed.

Run: python -m engine.quality       (all 12 pairs; one report per pair in outputs/data-quality/)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import PAIRS, RAW, REPO, raw_path, read_raw

DEFECTS_DIR = REPO / "strategies" / "bb-breakout-standard" / "docs"
OHLC_DEFECTS = DEFECTS_DIR / "raw-data-ohlc-defects.csv"
SPREAD_DEFECTS = DEFECTS_DIR / "raw-data-negative-spread-exceptions.csv"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "data-quality"

TF_LABEL = {"4h": "4H", "1d": "1D", "5m": "5m"}   # timeframe names used in the defect CSVs
CHECKED = (("4h", ("Bid", "Ask")), ("1d", ("Bid",)), ("5m", ("Bid", "Ask")))
HIGH_RULE = "max(open,close)>high"
LOW_RULE = "low>min(open,close)"


class QualityError(RuntimeError):
    """A failure that matches no listed exception."""


def _ts_ms(s: pd.Series) -> np.ndarray:
    return pd.DatetimeIndex(pd.to_datetime(s, utc=True)).as_unit("ms").asi8


def load_exceptions(ohlc_csv: Path = OHLC_DEFECTS, spread_csv: Path = SPREAD_DEFECTS) -> tuple[set, set]:
    """Exact-value keys of the accepted defects.

    OHLC key: (pair, timeframe, side, t_ms, open, high, low, close). The CSV lists each defective
    bar once, under one violation label, even when the bar breaks both OHLC rules, so the match
    is on the bar's values and not on the label.
    Spread key: (pair, timeframe, t_ms, close_bid, close_ask).
    """
    o = pd.read_csv(ohlc_csv)
    ohlc = set(zip(o["instrument"], o["timeframe"], o["side"], _ts_ms(o["bar_start_ts"]).tolist(),
                   o["open"], o["high"], o["low"], o["close"]))
    n = pd.read_csv(spread_csv)
    spread = set(zip(n["instrument"], n["timeframe"], _ts_ms(n["bar_start_ts"]).tolist(),
                     n["close_bid"], n["close_ask"]))
    return ohlc, spread


@dataclass
class Report:
    pair: str
    files: list[dict] = field(default_factory=list)       # one row per file: name, rows, first, last
    accepted: list[dict] = field(default_factory=list)    # excused defects
    flat: list[dict] = field(default_factory=list)        # 4h bars with high = low or zero volume
    failures: list[str] = field(default_factory=list)     # unexcused failures

    @property
    def ok(self) -> bool:
        return not self.failures

    def markdown(self) -> str:
        utc = lambda t: pd.Timestamp(t, unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")  # noqa: E731
        lines = [f"# Data quality: {self.pair}", "",
                 f"Result: **{'PASS' if self.ok else 'FAIL'}**. Checks: no duplicate timestamps; identical bid "
                 "and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.",
                 "", "## Files", "", "| File | Rows | First bar (UTC) | Last bar (UTC) |", "| --- | --- | --- | --- |"]
        lines += [f"| {f['file']} | {f['rows']} | {utc(f['first'])} | {utc(f['last'])} |" for f in self.files]
        lines += ["", f"## Unexcused failures ({len(self.failures)})", ""]
        lines += [f"- {x}" for x in self.failures] or ["None."]
        lines += ["", f"## Accepted exceptions ({len(self.accepted)})", "",
                  "Known defects matched exactly against the bb-breakout-standard defect CSVs. "
                  "These bars stay in the backtest.", ""]
        if self.accepted:
            lines += ["| Timeframe | Side | Bar open (UTC) | Check |", "| --- | --- | --- | --- |"]
            lines += [f"| {a['tf']} | {a['side']} | {utc(a['t'])} | {a['check']} |" for a in self.accepted]
        else:
            lines.append("None.")
        lines += ["", f"## 4h bars with high = low or zero volume ({len({f['t'] for f in self.flat})})", "",
                  "Kept in the backtest.", ""]
        if self.flat:
            lines += ["| Side | Bar open (UTC) | O | H | L | C | Volume |", "| --- | --- | --- | --- | --- | --- | --- |"]
            lines += [f"| {f['side']} | {utc(f['t'])} | {f['o']} | {f['h']} | {f['l']} | {f['c']} | {f['v']} |"
                      for f in self.flat]
        else:
            lines.append("None.")
        return "\n".join(lines) + "\n"


def flat_bars(bid: pd.DataFrame, ask: pd.DataFrame) -> list[dict]:
    """4h bars where either side has high = low or zero volume, one row per side of each such bar."""
    flags = [(df["high"] == df["low"]) | (df["volume"] == 0) for df in (bid, ask)]
    rows = []
    for t in sorted(set(bid["t"][flags[0]]) | set(ask["t"][flags[1]])):
        for side, df in (("bid", bid), ("ask", ask)):
            r = df[df["t"] == t].iloc[0]
            rows.append({"side": side, "t": int(t), "o": r["open"], "h": r["high"], "l": r["low"],
                         "c": r["close"], "v": r["volume"]})
    return rows


def check_pair(pair: str, raw_dir: Path = RAW, exceptions: tuple[set, set] | None = None) -> Report:
    ohlc_ex, spread_ex = exceptions if exceptions is not None else load_exceptions()
    rep = Report(pair)
    for tf, sides in CHECKED:
        label = TF_LABEL[tf]
        frames = {}
        for side in sides:
            df = read_raw(pair, tf, side, raw_dir)
            frames[side] = df
            name = raw_path(pair, tf, side, raw_dir).name
            t = df["t"].to_numpy()
            rep.files.append({"file": name, "rows": len(df), "first": int(t[0]), "last": int(t[-1])})
            for i in np.where(pd.Series(t).duplicated().to_numpy())[0]:
                rep.failures.append(f"{pair} {name} {pd.Timestamp(t[i], unit='ms', tz='UTC')}: duplicate timestamp")
            o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
            for rule, bad in ((HIGH_RULE, np.maximum(o, c) > h), (LOW_RULE, l > np.minimum(o, c))):
                for i in np.where(bad)[0]:
                    key = (pair, label, side.lower(), int(t[i]), o[i], h[i], l[i], c[i])
                    if key in ohlc_ex:
                        rep.accepted.append({"tf": tf, "side": side.lower(), "t": int(t[i]), "check": rule})
                    else:
                        rep.failures.append(f"{pair} {name} {pd.Timestamp(t[i], unit='ms', tz='UTC')}: {rule}")
        if tf == "4h":
            rep.flat = flat_bars(frames["Bid"], frames["Ask"])
        if len(sides) == 2:
            bid, ask = frames["Bid"], frames["Ask"]
            if len(bid) != len(ask) or not np.array_equal(bid["t"].to_numpy(), ask["t"].to_numpy()):
                rep.failures.append(f"{pair} {tf}: bid and ask timestamps differ")
                continue
            t = bid["t"].to_numpy()
            cb, ca = bid["close"].to_numpy(float), ask["close"].to_numpy(float)
            for i in np.where(ca < cb)[0]:
                key = (pair, label, int(t[i]), cb[i], ca[i])
                if key in spread_ex:
                    rep.accepted.append({"tf": tf, "side": "bid/ask", "t": int(t[i]), "check": "ask close < bid close"})
                else:
                    rep.failures.append(f"{pair} {tf} {pd.Timestamp(t[i], unit='ms', tz='UTC')}: "
                                        "ask close < bid close")
    rep.accepted.sort(key=lambda a: (a["tf"], a["side"], a["t"], a["check"]))
    return rep


def gate(pair: str, raw_dir: Path = RAW) -> Report:
    """Check one pair and stop on any unexcused failure."""
    rep = check_pair(pair, raw_dir)
    if not rep.ok:
        raise QualityError(f"{pair}: {len(rep.failures)} unexcused data failures, first: {rep.failures[0]}")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    ex = load_exceptions()
    failed = 0
    for pair in args.pairs:
        rep = check_pair(pair, exceptions=ex)
        (OUT / f"{pair}.md").write_text(rep.markdown())
        failed += not rep.ok
        print(f"{pair}: {'PASS' if rep.ok else 'FAIL'}  files={len(rep.files)} accepted={len(rep.accepted)} "
              f"flat4h={len({f['t'] for f in rep.flat})} failures={len(rep.failures)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
