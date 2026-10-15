"""Data-quality checks per pair and timeframe (spec market-data, tasks 2.3-2.4).

Adapted from mw-s1-freeze engine/quality.py (see PROVENANCE.md): the same checks, run on
each pair's own per-timeframe export (15m, 1h, 4h) instead of the 15-minute bars only.

Checks, on the raw bars (before invalid bars are dropped):
- open times strictly increasing, no duplicates;
- high >= max(open, close) and low <= min(open, close), each side;
- ask close >= bid close on every bar;
- no gap longer than 4 hours outside weekends and the listed holidays: for each gap
  between consecutive bars, the missing time outside the weekend (Friday 17:00 to
  Sunday 17:00 New York) and the holiday windows must be at most 4 hours.

The reports state data properties only, never strategy results. A pair and timeframe with
a failed check is blocked until the failure is resolved and recorded. Reviewed bar-level
failures are listed in docs/data-quality-exceptions.csv; a series passes when every failing
bar is on that list with its check.

Run: uv run python -m engine.quality                      (all 33 series)
     uv run python -m engine.quality --write-exceptions   (list current bar-level failures,
        each matched to a diagnosed cause; refuses any it cannot match)
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import BAR_MS, NY, PAIRS, TIMEFRAMES, is_weekend, load_raw

EXCEPTIONS = Path("docs/data-quality-exceptions.csv")
GAP_EXCEPTIONS = Path("docs/data-quality-gap-exceptions.csv")
INCIDENT = (pd.Timestamp("2024-10-09 22:00", tz="UTC").value // 1_000_000, pd.Timestamp("2024-10-11 00:00", tz="UTC").value // 1_000_000)
MAX_GAP_MS = 4 * 3_600_000
DAY_MS = 86_400_000

# Market closures seen in the JForex export, New York time: (month, day, hour) start -> (month, day, hour) end,
# the end in the following year when the end month is earlier than the start month.
HOLIDAYS = (
    ("Christmas", (12, 24, 17), (12, 25, 17)),
    ("New Year", (12, 31, 17), (1, 1, 17)),
)


@dataclass
class Report:
    pair: str
    timeframe: str
    rows: int
    first_utc: str
    last_utc: str
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    accepted: list[dict] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def fmt(ms) -> str:
    return pd.Timestamp(int(ms), unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M UTC")


def holiday_windows(years) -> list[tuple[str, int, int]]:
    out = []
    for y in years:
        for name, (m0, d0, h0), (m1, d1, h1) in HOLIDAYS:
            y1 = y + 1 if m1 < m0 else y
            start = pd.Timestamp(year=y, month=m0, day=d0, hour=h0, tz=NY)
            end = pd.Timestamp(year=y1, month=m1, day=d1, hour=h1, tz=NY)
            out.append((f"{name} {y}", start.value // 1_000_000, end.value // 1_000_000))
    return out


def excused_ms(start: int, end: int, holidays, slot_ms: int) -> int:
    """Milliseconds of [start, end) inside a weekend or a holiday window, on the bar grid."""
    slots = np.arange(start, end, slot_ms, dtype="int64")
    if len(slots) == 0:
        return 0
    ok = is_weekend(slots)
    for _, h0, h1 in holidays:
        ok |= (slots >= h0) & (slots < h1)
    return int(ok.sum()) * slot_ms


def load_accepted_gaps(path: Path = GAP_EXCEPTIONS) -> list[tuple[str, int, int]]:
    """Reviewed data holes: (pair, from ms, to ms). A gap lying wholly inside one is accepted, on every timeframe."""
    if not path.exists():
        return []
    ms = lambda s: pd.Timestamp(s, tz="UTC").value // 1_000_000
    with open(path) as f:
        return [(r["pair"], ms(r["from_utc"]), ms(r["to_utc"])) for r in csv.DictReader(f)]


def check(df: pd.DataFrame, pair: str, timeframe: str, accepted: frozenset = frozenset(),
          accepted_gaps: list[tuple[str, int, int]] = ()) -> Report:
    slot = BAR_MS[timeframe]
    t = df["time_ms"].to_numpy(dtype="int64")
    rep = Report(pair, timeframe, len(df), fmt(t[0]), fmt(t[-1]))

    d = np.diff(t)
    if (d <= 0).any():
        bad = t[1:][d <= 0]
        rep.failures.append(f"open times not strictly increasing at {len(bad)} bars, first {fmt(bad[0])}")

    pip = 0.01 if pair.endswith("JPY") else 0.0001
    for s in ("bid", "ask"):
        o, h, l, c = (df[f"{s}_{k}"].to_numpy() for k in ("open", "high", "low", "close"))
        for name, size in ((f"{s} high below max(open, close)", np.maximum(o, c) - h),
                           (f"{s} low above min(open, close)", l - np.minimum(o, c))):
            for i in np.flatnonzero(size > 0):
                rep.issues.append({"check": name, "t": int(t[i]), "size_pips": round(float(size[i]) / pip, 2)})
    cross = df["bid_close"].to_numpy() - df["ask_close"].to_numpy()
    for i in np.flatnonzero(cross > 0):
        rep.issues.append({"check": "ask close below bid close", "t": int(t[i]), "size_pips": round(float(cross[i]) / pip, 2)})

    by_check: dict[str, list[dict]] = {}
    for issue in rep.issues:
        if (pair, timeframe, fmt(issue["t"]), issue["check"]) in accepted:
            rep.accepted.append(issue)
        else:
            by_check.setdefault(issue["check"], []).append(issue)
    for name, items in by_check.items():
        times = ", ".join(fmt(x["t"]) for x in items[:5])
        rep.failures.append(f"{name} at {len(items)} bars (max {max(x['size_pips'] for x in items)} pips): {times}")

    years = range(pd.Timestamp(int(t[0]), unit="ms").year - 1, pd.Timestamp(int(t[-1]), unit="ms").year + 1)
    holidays = holiday_windows(years)
    excused_gaps = 0
    for i in np.flatnonzero(d > slot):
        start, end = int(t[i]) + slot, int(t[i + 1])
        unexcused = (end - start) - excused_ms(start, end, holidays, slot)
        if unexcused > MAX_GAP_MS and any(p == pair and a <= start and end <= b for p, a, b in accepted_gaps):
            rep.notes.append(f"accepted data hole (listed in {GAP_EXCEPTIONS}): gap {fmt(start)} to {fmt(end)}, "
                             f"{unexcused / 3.6e6:.2f} h outside weekends and holidays")
        elif unexcused > MAX_GAP_MS:
            rep.failures.append(f"gap of {(end - start) / 3.6e6:.2f} h from {fmt(start)} to {fmt(end)}, "
                                f"{unexcused / 3.6e6:.2f} h outside weekends and holidays")
        elif unexcused > 0 or end - start > MAX_GAP_MS:
            if unexcused > 0:
                rep.notes.append(f"gap {fmt(start)} to {fmt(end)}: {unexcused / 3.6e6:.2f} h outside weekends and holidays")
            excused_gaps += 1
    zero = (df["bid_volume"] == 0) | (df["ask_volume"] == 0)
    weekday_zero = int((zero.to_numpy() & ~is_weekend(t)).sum())
    rep.notes.insert(0, f"{excused_gaps} gaps longer than one bar, within the weekend and holiday windows or under 4 h outside them")
    rep.notes.insert(1, f"{int(zero.sum())} bars with zero volume on a side (dropped as invalid), {weekday_zero} of them on weekdays")
    return rep


def write(rep: Report, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Data quality: {rep.pair} {rep.timeframe}",
        "",
        f"- **Bars:** {rep.rows} {rep.timeframe} bars, {rep.first_utc} to {rep.last_utc}",
        f"- **Result:** {'pass' if rep.passed else 'FAIL'}",
        "- **Holiday windows (New York):** " + "; ".join(f"{n} {a[0]:02d}-{a[1]:02d} {a[2]:02d}:00 to {b[0]:02d}-{b[1]:02d} {b[2]:02d}:00" for n, a, b in HOLIDAYS),
        "",
        "## Failures",
        "",
        *([f"- {f}" for f in rep.failures] or ["None."]),
        "",
        "## Accepted exceptions",
        "",
        f"{len(rep.accepted)} bar-level failures listed in `{EXCEPTIONS}` and accepted (bars kept as exported)"
        + (f", largest {max(x['size_pips'] for x in rep.accepted)} pips." if rep.accepted else "."),
        "",
        "## Notes",
        "",
        *[f"- {n}" for n in rep.notes],
        "",
    ]
    path = out_dir / f"{rep.pair}_{rep.timeframe}.md"
    path.write_text("\n".join(lines))
    return path


def cause(issue: dict, timeframe: str) -> str | None:
    """The diagnosed cause of a bar-level failure, or None if it matches neither."""
    if INCIDENT[0] <= issue["t"] < INCIDENT[1]:
        return "2024-10-10 incident: JForex candles with open or close outside their high-low range, all pairs"
    if issue["check"] == "ask close below bid close" and (issue["t"] + BAR_MS[timeframe]) % DAY_MS == 0:
        return "close of the last bar of the UTC day stale on one side (no ticks in its last minute) while the other side moved"
    return None


def load_accepted(path: Path = EXCEPTIONS) -> frozenset:
    if not path.exists():
        return frozenset()
    with open(path) as f:
        return frozenset((r["pair"], r["timeframe"], r["time_utc"], r["check"]) for r in csv.DictReader(f))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Data-quality checks per pair and timeframe")
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    ap.add_argument("--timeframes", nargs="*", default=list(TIMEFRAMES))
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("outputs/data-quality"))
    ap.add_argument("--write-exceptions", action="store_true")
    args = ap.parse_args(argv)
    accepted = frozenset() if args.write_exceptions else load_accepted()
    accepted_gaps = load_accepted_gaps()
    rows, unmatched = [], []
    for pair in args.pairs:
        for tf in args.timeframes:
            rep = check(load_raw(pair, tf, args.data), pair, tf, accepted, accepted_gaps)
            if args.write_exceptions:
                for issue in rep.issues:
                    c = cause(issue, tf)
                    (rows if c else unmatched).append({"pair": pair, "timeframe": tf, "time_utc": fmt(issue["t"]),
                                                       "check": issue["check"], "size_pips": issue["size_pips"], "cause": c})
                continue
            path = write(rep, args.out)
            print(f"{pair} {tf}: {'pass' if rep.passed else 'FAIL'} ({len(rep.failures)} failures, {len(rep.accepted)} accepted) -> {path}")
            for f in rep.failures[:5]:
                print(f"   {f}")
    if args.write_exceptions:
        if unmatched:
            raise SystemExit(f"{len(unmatched)} failures match no diagnosed cause, first: {unmatched[:3]}")
        EXCEPTIONS.parent.mkdir(parents=True, exist_ok=True)
        with open(EXCEPTIONS, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["pair", "timeframe", "time_utc", "check", "size_pips", "cause"])
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {len(rows)} accepted exceptions to {EXCEPTIONS}")


if __name__ == "__main__":
    main()
