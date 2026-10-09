# Shared test vectors

Hand-built bar sequences with their expected turning points, setup events and trades (design D2). The Python tests and the Java self-check both read these files; both implementations must reproduce every expected value exactly. The vectors are written by `make_vectors.py`, which holds the bars and the hand-derived expectations side by side with the reasoning, and asserts the threshold arithmetic each expectation relies on. Rerun it after editing: `uv run python tests/vectors/make_vectors.py`.

## File format

One JSON file per vector:

```json
{
  "name": "double_bottom_basic",
  "covers": ["double_bottom", "opposite_tp_exit"],
  "description": "...",
  "pip": 0.01,
  "params": {
    "theta": 0.01,                      // constant θ; null = computed from σ
    "theta_series": null,               // per-bar θ; overrides "theta"
    "sigma_window": 100, "theta_mult": 5,
    "setup_expiry_bars": 60, "time_stop_bars": 60,
    "study_start_ny": "2014-01-01T00:00"
  },
  "bars": [ {"t": "2019-01-14T06:00:00Z", "bid": [o, h, l, c], "ask": [o, h, l, c]}, ... ],
  "swaps": [ {"t": "2019-01-16T22:00:00Z", "long_pips": 1.5, "short_pips": -3.0, "ref_bid": 101.10}, ... ],
  "expected": {
    "theta": {"100": 0.0164, ...},      // optional: θ at given bars
    "turning_points": [ {"type": "H", "price": 101.0, "extreme_bar": 1, "confirm_bar": 3}, ... ],
    "setup_events": [ {"bar": 12, "kind": "activate", "setup": "DB", "id": 1, "neckline": 100.7, "stop": 99.45}, ... ],
    "trades": [ {"setup": "DB", "dir": 1, "signal_bar": 13, "entry_bar": 14, "entry_fill": 100.78, "stop": 99.45,
                 "exit_bar": 18, "exit_fill": 100.74, "exit_reason": "opposite_tp", "swap": 0.0, "ret": -0.000432...}, ... ],
    "s3_trades": [ ... ]                // optional: S3 trades, same fields without setup/signal_bar/stop
  }
}
```

- Bars are at the vector's own timeframe, already filtered and aggregated; aggregation is tested separately (task 5.1). Bar times are UTC open times.
- **Parameter overrides.** The frozen values (θ = 5σ over 100 returns, 60-bar expiry and time stop) are the defaults. Most vectors override θ with a constant or a per-bar series, so a rule can be shown in 20 bars instead of 120; `sigma_theta_warmup`, `expiry_default_60` and `time_stop_default_60` use the frozen values. With an overridden θ there is no warm-up: θ exists from bar 0.
- **Swaps.** A vector's swap table lists each rollover with the long and short adjustment in pips and `ref_bid`, the bid close of the last 15-minute bar before the rollover. On real data the engine builds `ref_bid` from the 15-minute bars; in a vector it is given. A swap adds `pips × pip ÷ ref_bid` to the trade's return (positive is a credit).
- **Returns.** `ret = dir × ln(exit_fill / entry_fill) − 0.000036 + swap`, with `swap` the sum over the rollovers R with entry time < R ≤ exit time.

## Event log format (shared by both implementations)

Both engines write one JSON object per line, in this order within a bar: exit fills at the open, entry fills at the open, stop exits, turning points, cancellations, activations, discards, signals. Comparison is line by line.

| `ev` | Fields |
|---|---|
| `tp` | `type` (H/L), `price`, `extreme_bar`, `confirm_bar`, `extreme_t`, `confirm_t` |
| `setup` | `kind` (activate/signal/cancel/discard), `setup` (DB/DT/HS/IHS), `id`, `bar`, `t`, `neckline`, `stop`, `cause` (cancel: stop_close/new_tp/expiry; discard: position_open/not_taken; signal: before_study when no trade follows) |
| `trade` | `id`, `setup`, `dir`, `signal_bar`, `entry_bar`, `entry_t`, `entry_fill`, `stop`, `exit_bar`, `exit_t`, `exit_fill`, `exit_reason` (stop/opposite_tp/time/end_of_data; S3: reversal/end_of_data), `gross`, `swap`, `ret` |

Bar indices count from 0 over the run's bars; times are UTC. In the vectors the `_t` fields are omitted and compared through the bar indices.

## Interpretations the specs leave open

These are the readings the vectors encode. They were accepted on 2026-10-08 and added to specs `swing-pattern-detection` and `trade-execution`.

1. **Search start under warm-up.** θ_b must exist at the extreme bar, so the detector's running high and low start at the first bar with 100 returns (bar 100 of the data). Earlier bars are never extremes.
2. **One turning point per bar.** When a swing is confirmed at the close of bar t (extreme bar b), the opposite running extreme is initialised over bars b+1..t, but its confirmation is tested only from bar t+1. In the initial two-sided search, if both would confirm on the same bar, the one whose extreme bar is earlier is taken (the high if both are on the same bar); the other search restarts after it as above.
3. **Same-bar setups.** Setups activated on the same bar are ordered double top/bottom before head-and-shoulders, and get ids in that order. A double bottom and an inverse head-and-shoulders on the same five points share neckline and stop, so they always signal together: the first is taken and the other is discarded (`not_taken`). Likewise a double top and a head-and-shoulders top.
4. **Cancellation before signal.** On a bar where a new turning point is confirmed after activation, an earlier setup is cancelled even if the same close is beyond its neckline. On the 60th bar, a signal comes first and expiry only applies without one. When several cancellation causes hold, `cause` is the first in the order stop_close, new_tp, expiry.
5. **Stop fill time.** A stop fill is timestamped at the open of the bar in which it triggers, for the rollover rule and the daily series. With 17:00 New York rollovers on bar boundaries this charges exactly the rollovers the position was held across; for an NZD rollover inside a 4h or 1d bar, a stop in that bar does not pay it.
6. **Entries before the study start.** A signal whose fill would be before 2014-01-01 00:00 New York is logged with `cause: before_study`, opens no trade, and consumes the setup. An S3 position starts at the first turning point whose confirmation bar opens on or after the study start.
7. **Exit reasons on one bar.** When a time stop and an opposite turning point fall due at the same open, the fill is the same and the reason logged is `opposite_tp`; a stop in the bar takes precedence over both (spec `trade-execution`).
8. **Exit on the last bar.** A position whose exit would fill at the open after the last bar is closed at the last bar's close and flagged `end_of_data`.

## Cases the rules make unreachable

Working the vectors by hand showed two scenarios in the specs that cannot occur under the alternation of turning points:

- **A setup discarded because a position is open** (spec `trade-execution`, "Setup during a trade"). A long is entered after a swing low (P4 or P5), and any later turning point cancels its setup before entry, so the first turning point after entry is a swing high, which triggers the long's exit on that bar. A setup activated then is kept. Shorts mirror this. The rule stays in both implementations; the "discarded setup" vector covers the reachable discard, `not_taken`.
- **A reversal with the exit at the next open** (spec `trade-execution`, "Reversal on the same bar"). The short setup completed by the next swing high has its neckline at the long's last swing low, which is the long's stop. A close below that neckline means the bid low is below the stop, so the long always exits by its stop inside the bar, and the short enters at the next open. The `same_bar_reversal` vector covers that case. S3's reversals do fill exit and entry at the same open.

A close beyond a setup's stop level also always confirms a new turning point when θ is constant: the confirming close of P4 is at least θ above P4, so the running high is too. The `cancel_stop_close` vector therefore uses a per-bar θ to isolate that cause.

## Coverage

| Case (spec `reference-validation`) | Vector |
|---|---|
| Confirmation on the extreme bar | `confirm_on_extreme_bar` |
| Equal highs | `equal_highs` |
| Double bottom / double top | `double_bottom_basic` / `cancel_new_tp` |
| Head-and-shoulders top / inverse | `head_and_shoulders_top` / `inverse_head_and_shoulders` |
| Strict head | `hs_head_equal_shoulder`, `hs_head_just_above` |
| Signal on the activation bar | `signal_on_activation_bar` |
| Cancellation: stop close / new turning point / expiry | `cancel_stop_close` / `cancel_new_tp` / `cancel_expiry`, `expiry_default_60` |
| Discarded setup | `discarded_twin_setup` |
| Same-bar reversal | `same_bar_reversal` |
| Stop hit on a gap (stop wins over an opposite turning point) | `stop_gap_weekend` |
| Short's stop triggered by the spread | `short_stop_spread` |
| Time stop | `time_stop_default_60` |
| Trade held over a multiple-day rollover | `multi_day_rollover` |
| σ, θ and warm-up | `sigma_theta_warmup` |
| Study start (no warm-up trades, S3 start) | `study_start` |
| S3 reversals | `double_bottom_basic` (`s3_trades`), `study_start` |
| End of data | `signal_on_activation_bar`, `cancel_new_tp`, others |
