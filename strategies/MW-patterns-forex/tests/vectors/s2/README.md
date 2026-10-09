# S2 shared test vectors

Hand-built bar sequences with their expected crossovers, filter decisions and trades for S2-0, S2-A and S2-B (spec `s2-reference-validation`, "Shared test vectors"; design D7). The Python tests and the Java self-check both read these files, and both implementations must reproduce every expected value.

The vectors are written by `make_vectors_s2.py`. It holds the bars and the hand-derived expectations side by side, with the reasoning in comments. It also re-checks the arithmetic each expectation relies on: the integer SMA comparison, the ATR formula and the claimed true ranges. After editing it, rerun:

```
uv run python tests/vectors/s2/make_vectors_s2.py
```

## File format

One JSON file per vector:

```json
{
  "name": "close_and_reverse",
  "covers": ["close_and_reverse"],
  "description": "...",
  "params": {
    "sma_fast": 2, "sma_slow": 4,      // frozen values 20 and 50; most vectors use 2/4
    "price_scale": 1000,               // integer points per price unit (JPY-style prices)
    "window": 20, "atr_period": 14, "stop_atr_mult": 3,
    "study_start_ny": "2014-01-01T00:00"
  },
  "bars": [ {"t": "2019-01-14T06:00:00Z", "bid": [o, h, l, c], "ask": [o, h, l, c]}, ... ],
  "breakouts": [ {"bar": 10, "dir": 1}, ... ],
  "swaps": [],
  "expected": {
    "crossovers": [ {"bar": 16, "dir": 1, "counted": true}, ... ],
    "decisions": [ {"bar": 16, "S2-0": true, "S2-A": true, "S2-B": true}, ... ],
    "atr": {"14": 0.275, ...},         // optional
    "trades": {
      "S2-0": [ {"dir": 1, "cross_bar": 16, "entry_bar": 17, "entry_fill": 100.07, "stop": 99.47,
                 "exit_bar": 21, "exit_fill": 100.0, "exit_reason": "crossover", "swap": 0.0, "ret": ...}, ... ],
      "S2-A": [ ... ],
      "S2-B": [ ... ]
    }
  }
}
```

What each part means:

- **Bars** are 4h bars, already filtered, with UTC open times. They run from Monday 2019-01-14 01:00 New York and skip the weekend, so bar 28 is Sunday 17:00. The ask is the bid plus 0.02.
- **Breakouts are given**, not derived from the bars. The detector is the frozen S1 engine, which task 3.2 checks against S1 on real data. One entry per bar, as in spec `s2-pattern-signals`.
- **`crossovers`** lists every crossover, counted or not. A crossover with `"counted": false` is a same-direction re-cross: it is logged and has no other effect.
- **`decisions`** lists the filter decision of each version for every counted crossover, including crossovers that open no trade (before the study start, or on the last bar).
- **`atr`** gives ATR at selected bars. `null` means not defined yet.
- **`trades`** are listed per version, in order. `exit_reason` is `stop`, `crossover` (exit at the open after the next counted crossover) or `end_of_data`.
- **Returns:** `ret = dir × ln(exit_fill / entry_fill) − 0.000036 + swap`. No vector has swaps; S1's vectors cover them.
- **Comparison:** bar indices, directions, flags and exit reasons must be equal. Prices and stops must agree within 1e-9, and returns within 1e-12.

## Parameter overrides

The frozen values are the defaults. Most vectors set `sma_fast` = 2 and `sma_slow` = 4, so a crossover shows up within a few bars instead of fifty. The comparison is then `sma_slow × sum of the last sma_fast closes` against `sma_fast × sum of the last sma_slow closes`, in integer points. `sma_default_20_50` uses the frozen 20/50. The window (20), the ATR period (14) and the stop multiple (3) are never overridden. `crossover_before_study` moves `study_start_ny` to bar 18's open, to show the 2014-01-01 rule within 25 bars.

## Coverage

| Spec case | Vector |
|---|---|
| Exact SMA tie, and a cross out of a tie | `sma_tie_and_cross` |
| Same-direction re-cross while a trade is open | `recross_while_open` |
| Same-direction re-cross after a stop-out | `recross_after_stop` |
| Breakout on the crossover bar | `breakout_on_crossover_bar` |
| Breakout 19 bars before (inside), 20 bars before (outside) | `window_lag19_lag20` |
| S2-B veto by the latest breakout despite an earlier same-direction one; S2-B accept with no breakout | `s2b_veto_and_accept` |
| Close and reverse at the same open | `close_and_reverse` |
| Rejected crossover still closes the open trade | `rejected_crossover_closes`, `recross_while_open` |
| Stop and a counted crossover on the same bar | `stop_and_crossover_same_bar`, `stop_gap_weekend` |
| Stop hit on a gap | `stop_gap_weekend` |
| Short's stop triggered by the spread | `short_stop_spread` |
| ATR seed (first ATR on bar 14) and later Wilder steps | `atr_seed` |
| Crossover before the study start: opens nothing, sets the alternation | `crossover_before_study` |
| Trade closed at end of data; crossover on the last bar opens nothing | `end_of_data` |
| Frozen SMA lengths 20/50 | `sma_default_20_50` |

## Event log format (shared by both implementations)

On real data, both engines write one JSON object per line. They are compared line by line after sorting by bar, then by kind in the order breakout, cross, trade.

| `ev` | Fields |
|---|---|
| `breakout` | `bar`, `t`, `dir` |
| `cross` | `bar`, `t`, `dir`, `counted`, and for counted crossovers `S2-0`, `S2-A`, `S2-B` (true/false) |
| `trade` | `version`, `id`, `dir`, `cross_bar`, `entry_bar`, `entry_t`, `entry_fill`, `stop`, `exit_bar`, `exit_t`, `exit_fill`, `exit_reason`, `gross`, `swap`, `ret` |

Bar indices count from 0 over the run's bars, and times are UTC milliseconds. A `trade` line is written at its exit, and trades of one version are numbered from 1 in exit order.
