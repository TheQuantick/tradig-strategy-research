# Study 3 shared test vectors

Hand-built bar sequences with their expected crossovers, MA gaps, S2-0G decisions, trades and opposite-direction outcomes (spec `study3-validation`, "Shared test vectors"; design D8). The Python tests read all of them. The Java strategy's self-check reads the vectors that have bars, and checks the parts it implements: crossovers, gaps, decisions and the S2-0 and S2-0G trades.

The vectors are written by `make_vectors_study3.py`. It holds the bars and the hand-derived expectations side by side, with the reasoning in comments. It also re-checks the arithmetic: the integer SMA comparison of the frozen S2-0, the MA gap in exact fractions, Wilder's ATR, and whether each stop triggers. After editing it, rerun:

```
uv run python tests/vectors/study3/make_vectors_study3.py
```

## File format

```json
{
  "name": "gap_cutoff_and_skip_closes",
  "covers": ["gap_at_cutoff_take", ...],
  "description": "...",
  "params": {"sma_fast": 2, "sma_slow": 4, "price_scale": 1000, "atr_period": 14, "stop_atr_mult": 3,
             "gap_cutoff": 0.042, "study_start_ny": "2014-01-01T00:00", "bar_minutes": 60},
  "bars": [ {"t": "2019-01-14T06:00:00Z", "bid": [o, h, l, c], "ask": [o, h, l, c]}, ... ],
  "swaps": [],
  "expected": {
    "crossovers": [ {"bar": 16, "dir": 1, "counted": true}, ... ],
    "gaps": [ {"bar": 16, "dir": 1, "sma_fast": 99.929, "sma_slow": 99.9185, "atr": 0.25, "gap": 0.042, "take": true}, ... ],
    "trades": {"S2-0": [ {trade}, ... ], "S2-0G": [ ... ]},
    "outcomes": [ {"cross_bar": 16, "long": {trade}, "short": {trade}}, ... ]
  }
}
```

- **Bars** are 1h bars with UTC open times, from Monday 2019-01-14 01:00 New York, skipping the weekend. The ask is the bid plus 0.02. The bid high and low sit on a fixed band (100.125 / 99.875, or a band around a later level), so every true range is exactly 0.25 and ATR(14) is exactly 0.25, except in `atr_wilder_from_first_bar`.
- **SMA lengths are 2 and 4**, so a crossover takes a few bars. The gap is then |SMA2 − SMA4| ÷ ATR(14). After a tie at level L, one close at L + δ gives a crossover with a gap of exactly |δ|.
- **`gaps`** has one row per counted crossover, with SMA2, SMA4 and ATR at its bar, the gap and the S2-0G decision (`take` = gap ≥ 0.042).
- **`trades`** are S2-0's and S2-0G's, in order. A trade has `dir`, `cross_bar`, `entry_bar`, `entry_fill`, `stop`, `exit_bar`, `exit_fill`, `exit_reason` (`stop`, `crossover` or `end_of_data`), `swap` and `ret`.
- **`outcomes`** has, for every S2-0 trade, its long and its short outcome on the same crossover (spec `study3-tests`, "Random-direction test"). One of them is the real trade.
- **`entries`** (only in `period_boundaries`, which has no bars) maps entry times to the stability period and to the extra H2 test from 2021-03-01.
- **Returns:** `ret = dir × ln(exit_fill / entry_fill) − 0.000036 + swap`. No vector has swaps; S1's vectors cover them.
- **Comparison:** bar indices, directions, decisions and exit reasons must be equal. Prices, stops, SMAs and gaps must agree within 1e-9 (Python checks 1e-12), and returns within 1e-12.

## The gap at exactly 0.042

The gap is a small difference between two averages near 100, so in double precision it carries a rounding error of about 1e-13. At most price levels an exact 0.042 computes as 0.04199999999997 and would be skipped. The cut-off vector sits at 99.908, where it computes as 0.04200000000003 whether the averages are numpy means, plain sums or TA-Lib running sums (JForex's SMA). On real data a gap that close to 0.042 is not expected; any crossover within 1e-6 of it is listed in the validation output.

## Coverage

| Spec case | Vector |
|---|---|
| MA gap below 0.042 (skip), and exactly 0.042 (take) | `gap_cutoff_and_skip_closes` |
| A skipped crossover still closes the previous trade at the next open | `gap_cutoff_and_skip_closes` |
| Opposite outcome of a long entry: a short at the bid, stop 3 × ATR above its own fill | `gap_cutoff_and_skip_closes` |
| Opposite outcome of a short entry, stopped on a gap at the bar's open | `opposite_of_short_gap_stop` |
| Opposite outcome that runs to the end of data | `gap_cutoff_and_skip_closes` |
| Entry on the last bar before a period boundary, and on the first bar after it | `period_boundaries` |
| Entry on either side of 2021-03-01 00:00 New York | `period_boundaries` |
| ATR is Wilder's recursion from the first bar, not a mean of the last 14 true ranges (added after the first Java run, which used the latter) | `atr_wilder_from_first_bar` |
