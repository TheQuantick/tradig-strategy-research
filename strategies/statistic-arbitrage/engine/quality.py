"""Data-quality gate (spec market-data).

Before any indicator, each of the 60 files (10 instruments x 3 timeframes x bid/ask) must pass four checks:

- no duplicate timestamps;
- bid and ask timestamps identical;
- low <= min(open, close) and max(open, close) <= high on every bar;
- ask close >= bid close on every bar.

Known defects are excused by exact-value match against the two CSVs in
strategies/bb-breakout-standard/docs/. The excused bars stay in the backtest and are listed
as accepted exceptions. Any other failure stops the run, naming pair, file, timestamp and
check. Bars with high = low or zero volume are kept and counted.

The gate reads files but computes no indicator, so it may read the confirmation pairs before the
freeze and does not go through the guard in engine.run (design D8).

Run: python -m engine.quality       (all 10 instruments x 3 timeframes; one report per pair and timeframe
                                     in outputs/data-quality/<PAIR>_<tf>.md)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import PAIRS, RAW, REPO, TIMEFRAMES, raw_path, read_raw

DEFECTS_DIR = REPO / "strategies" / "bb-breakout-standard" / "docs"
OHLC_DEFECTS = DEFECTS_DIR / "raw-data-ohlc-defects.csv"
SPREAD_DEFECTS = DEFECTS_DIR / "raw-data-negative-spread-exceptions.csv"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "data-quality"

TF_LABEL = {"5m": "5m", "15m": "15m", "1h": "1H", "4h": "4H"}   # timeframe names used in the defect CSVs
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
    tf: str
    files: list[dict] = field(default_factory=list)       # one row per file: name, rows, first, last
    accepted: list[dict] = field(default_factory=list)    # excused defects
    flat: int = 0                                          # bars with high = low or zero volume, either side
    failures: list[str] = field(default_factory=list)     # unexcused failures

    @property
    def ok(self) -> bool:
        return not self.failures

    def markdown(self) -> str:
        utc = lambda t: pd.Timestamp(t, unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")  # noqa: E731
        lines = [f"# Data quality: {self.pair} {self.tf}", "",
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
        lines += ["", "## Bars with high = low or zero volume", "",
                  f"{self.flat} bars (either side). Kept in the backtest.", ""]
        return "\n".join(lines) + "\n"


def flat_count(bid: pd.DataFrame, ask: pd.DataFrame) -> int:
    """Bars where either side has high = low or zero volume."""
    flags = [((df["high"] == df["low"]) | (df["volume"] == 0)).to_numpy() for df in (bid, ask)]
    return int((flags[0] | flags[1]).sum())


def check(pair: str, tf: str, raw_dir: Path = RAW, exceptions: tuple[set, set] | None = None) -> Report:
    """Run the four checks on one pair and timeframe (its bid and ask files)."""
    ohlc_ex, spread_ex = exceptions if exceptions is not None else load_exceptions()
    rep = Report(pair, tf)
    label = TF_LABEL[tf]
    frames = {}
    for side in ("Bid", "Ask"):
        df = read_raw(pair, tf, side, raw_dir)
        frames[side] = df
        name = raw_path(pair, tf, side, raw_dir).name
        t = df["t"].to_numpy()
        rep.files.append({"file": name, "rows": len(df), "first": int(t[0]), "last": int(t[-1])})
        for i in np.where(pd.Series(t).duplicated().to_numpy())[0]:
            rep.failures.append(f"{pair} {tf} {name} {pd.Timestamp(t[i], unit='ms', tz='UTC')}: duplicate timestamp")
        o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        for rule, bad in ((HIGH_RULE, np.maximum(o, c) > h), (LOW_RULE, l > np.minimum(o, c))):
            for i in np.where(bad)[0]:
                key = (pair, label, side.lower(), int(t[i]), o[i], h[i], l[i], c[i])
                if key in ohlc_ex:
                    rep.accepted.append({"tf": tf, "side": side.lower(), "t": int(t[i]), "check": rule})
                else:
                    rep.failures.append(f"{pair} {tf} {name} {pd.Timestamp(t[i], unit='ms', tz='UTC')}: {rule}")
    bid, ask = frames["Bid"], frames["Ask"]
    rep.flat = flat_count(bid, ask) if len(bid) == len(ask) else 0
    if len(bid) != len(ask) or not np.array_equal(bid["t"].to_numpy(), ask["t"].to_numpy()):
        rep.failures.append(f"{pair} {tf}: bid and ask timestamps differ")
    else:
        t = bid["t"].to_numpy()
        cb, ca = bid["close"].to_numpy(float), ask["close"].to_numpy(float)
        for i in np.where(ca < cb)[0]:
            key = (pair, label, int(t[i]), cb[i], ca[i])
            if key in spread_ex:
                rep.accepted.append({"tf": tf, "side": "bid/ask", "t": int(t[i]), "check": "ask close < bid close"})
            else:
                rep.failures.append(f"{pair} {tf} {pd.Timestamp(t[i], unit='ms', tz='UTC')}: ask close < bid close")
    rep.accepted.sort(key=lambda a: (a["side"], a["t"], a["check"]))
    return rep


def gate(pair: str, tf: str, raw_dir: Path = RAW) -> Report:
    """Check one pair and timeframe and stop on any unexcused failure."""
    rep = check(pair, tf, raw_dir)
    if not rep.ok:
        raise QualityError(f"{pair} {tf}: {len(rep.failures)} unexcused data failures, first: {rep.failures[0]}")
    return rep


CONFIRMATION_SET = ("NZDUSD", "USDCAD", "EURUSD", "GBPUSD", "AUDJPY", "NZDJPY", "EURJPY", "GBPJPY", "USDJPY")


def coverage_gaps(out_dir: Path = OUT, pairs=CONFIRMATION_SET, tfs=TIMEFRAMES) -> list[str]:
    """The pair and timeframe reports that are missing or not passing. Empty means full coverage."""
    gaps = []
    for tf in tfs:
        for pair in pairs:
            p = Path(out_dir) / f"{pair}_{tf}.md"
            if not p.exists():
                gaps.append(f"{pair} {tf}: no report")
            elif "Result: **PASS**" not in p.read_text():
                gaps.append(f"{pair} {tf}: report does not pass")
    return gaps


def require_coverage(out_dir: Path = OUT) -> None:
    """Stop the frozen run unless every file of the confirmation set has a passing report."""
    gaps = coverage_gaps(out_dir)
    if gaps:
        raise QualityError(f"{len(gaps)} gate reports missing or failing, first: {gaps[0]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    ap.add_argument("--tf", nargs="*", default=list(TIMEFRAMES))
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    ex = load_exceptions()
    failed = []
    for tf in args.tf:
        for pair in args.pairs:
            rep = check(pair, tf, exceptions=ex)
            (OUT / f"{pair}_{tf}.md").write_text(rep.markdown())
            if not rep.ok:
                failed.append(rep)
            print(f"{pair} {tf}: {'PASS' if rep.ok else 'FAIL'}  accepted={len(rep.accepted)} "
                  f"flat={rep.flat} failures={len(rep.failures)}")
    for rep in failed:
        for x in rep.failures:
            print("UNEXCUSED", x)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
