"""Stage 3: the ungated entry-signal event series and the middle-band exit
predicates, as pure vectorised functions of a Stage 2 feature table. See
specs/signal-generation/spec.md.

Everything here is computed **before** any gating — the `state_t = FLAT`
conjunct of Eqs. (16)/(17) is never applied in this module. That is
deliberate: the "signals fired vs. signals traded" diagnostic and the
fixed-horizon signal test (Section 10 of the specification) both need the
full ungated event population, not just the subset Stage 7 later gates down
to. Gating happens exclusively in `engine.py`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from strategy import features
from strategy.config import FrozenParams
from strategy.errors import SignalIntegrityError
from strategy.paths import Paths


@dataclass(frozen=True)
class SignalSet:
    """Stage 3 deliverable for one (instrument, timeframe) combination.

    `event_idx`/`direction` are the sparse, ungated S(t)/D(t) pair Stage 7
    loops over instead of scanning every bar. `exit_pred_long`/
    `exit_pred_short` are full-length dense boolean arrays, since Stage 7
    checks them once per bar for as long as a position stays open.
    """

    event_idx: np.ndarray  # int64, ascending row indices where S(t) = 1
    direction: np.ndarray  # int8, one entry per event_idx: +1 long, -1 short
    exit_pred_long: np.ndarray  # bool, full length — Eq. (18)
    exit_pred_short: np.ndarray  # bool, full length — Eq. (19)


def squeeze_prev(df: pd.DataFrame) -> pd.Series:
    """`Sq_{t-1}` — the squeeze term read one bar *before* the breakout bar,
    never `Sq_t`. Requiring the squeeze on the breakout bar itself would be
    self-contaminating: the breakout move widens that bar's own BandWidth
    via Eq. (11)."""
    return df["squeeze"].shift(1)


def _check_aligned(series: pd.Series, df: pd.DataFrame, *, name: str) -> None:
    """A precomputed series threaded in by a caller (as `compute()` does
    with `squeeze_prev`) must align with `df` row-for-row. Without this
    check, pandas' `&` silently realigns by index label on a mismatch —
    producing False/NA for every non-matching row instead of raising — the
    same misuse `features._check_precomputed` guards against for every
    threaded indicator series in Stage 2."""
    if len(series) != len(df) or not series.index.equals(df.index):
        raise ValueError(
            f"{name} does not align with df "
            f"({len(series)} rows vs df's {len(df)}, or a mismatched index)"
        )


def long_entry_predicate(
    df: pd.DataFrame, *, squeeze_prev_series: pd.Series | None = None
) -> pd.Series:
    """Eq. (16) with the `state_t = FLAT` conjunct removed — the long leg of
    S(t). Strict `>` on the breakout bar, non-strict `<=` on the prior bar;
    the asymmetry is deliberate and is what Acceptance Test #4 pins down.

    Always concrete `True`/`False`, never `pd.NA`: unlike `features.squeeze`
    (which preserves NA through warm-up as an indicator-identity concern), a
    signal the pipeline cannot yet evaluate is correctly "not firing", not
    "unknown" — this is a gating decision, and warm-up rows must never fire
    (Section 4: no position before row index 119). The returned `Series`
    stays pandas' nullable `"boolean"` dtype (not numpy `bool`); only the
    values, never the dtype label, are guaranteed NA-free.
    """
    if squeeze_prev_series is None:
        sq_prev = squeeze_prev(df)
    else:
        _check_aligned(squeeze_prev_series, df, name="squeeze_prev_series")
        sq_prev = squeeze_prev_series
    close = df["close"].astype("float64")
    upper = df["upper"].astype("float64")
    cross_up = (close > upper) & (close.shift(1) <= upper.shift(1))
    return (sq_prev.astype("boolean") & cross_up).fillna(False)


def short_entry_predicate(
    df: pd.DataFrame, *, squeeze_prev_series: pd.Series | None = None
) -> pd.Series:
    """Eq. (17) with the `state_t = FLAT` conjunct removed — the short leg of
    S(t). Strict `<` on the breakout bar, non-strict `>=` on the prior bar."""
    if squeeze_prev_series is None:
        sq_prev = squeeze_prev(df)
    else:
        _check_aligned(squeeze_prev_series, df, name="squeeze_prev_series")
        sq_prev = squeeze_prev_series
    close = df["close"].astype("float64")
    lower = df["lower"].astype("float64")
    cross_down = (close < lower) & (close.shift(1) >= lower.shift(1))
    return (sq_prev.astype("boolean") & cross_down).fillna(False)


def _assert_direction_legs_mutually_exclusive(long_pred: pd.Series, short_pred: pd.Series) -> None:
    """The specification argues both legs firing is impossible (it would
    require `C_t > BB+_t` and `C_t < BB-_t` simultaneously, and `BB+_t >=
    BB-_t` always). That argument is a reason to expect this to hold, not a
    reason to skip checking it: if the band construction is ever broken,
    this is where it must be caught, not silently three stages downstream.
    """
    both = long_pred.to_numpy(dtype=bool) & short_pred.to_numpy(dtype=bool)
    if both.any():
        bad_rows = np.flatnonzero(both).tolist()
        raise SignalIntegrityError(
            f"long and short entry legs both fired at row(s) {bad_rows} — "
            "the band construction is broken (upper below lower)"
        )


def signal_event(
    df: pd.DataFrame,
    *,
    long_pred: pd.Series | None = None,
    short_pred: pd.Series | None = None,
) -> pd.Series:
    """Eq. (3): S(t), the ungated entry-event indicator — long leg or short
    leg, asserted mutually exclusive on every bar."""
    if long_pred is None:
        long_pred = long_entry_predicate(df)
    if short_pred is None:
        short_pred = short_entry_predicate(df)
    _assert_direction_legs_mutually_exclusive(long_pred, short_pred)
    return long_pred | short_pred


def signal_direction(
    df: pd.DataFrame,
    *,
    long_pred: pd.Series | None = None,
    short_pred: pd.Series | None = None,
) -> pd.Series:
    """Eq. (4): D(t), defined only where S(t) = 1. Nullable `Int8`: `+1`
    where the long leg fired, `-1` where the short leg fired, `<NA>` where
    no event fired at all."""
    if long_pred is None:
        long_pred = long_entry_predicate(df)
    if short_pred is None:
        short_pred = short_entry_predicate(df)
    _assert_direction_legs_mutually_exclusive(long_pred, short_pred)
    direction = pd.Series(pd.NA, index=df.index, dtype="Int8")
    direction[long_pred] = 1
    direction[short_pred] = -1
    return direction


def long_exit_predicate(df: pd.DataFrame) -> pd.Series:
    """Eq. (18): the long-side signal exit — first close back through the
    middle band, same crossing semantics as the entry (current-bar condition
    and prior-bar non-condition, so a sustained stay below the middle band
    exits only once)."""
    close = df["close"].astype("float64")
    middle = df["middle"].astype("float64")
    return (close < middle) & (close.shift(1) >= middle.shift(1))


def short_exit_predicate(df: pd.DataFrame) -> pd.Series:
    """Eq. (19): the short-side signal exit — first close back through the
    middle band."""
    close = df["close"].astype("float64")
    middle = df["middle"].astype("float64")
    return (close > middle) & (close.shift(1) <= middle.shift(1))


def event_index(signal: pd.Series) -> np.ndarray:
    """Sparse int64 event index via `flatnonzero` — what lets Stage 7 loop
    over hundreds of events instead of scanning every bar."""
    return np.flatnonzero(signal.to_numpy(dtype=bool)).astype(np.int64)


def compute(df: pd.DataFrame) -> SignalSet:
    """Stage 3 deliverable for one (instrument, timeframe) combination: the
    ungated event index, its per-event direction, and the two exit
    predicates. All of it is materialised here — before Stage 7's gated
    state machine ever runs — per the signal-generation spec's "persist
    before any gating" requirement.

    Takes only the feature `DataFrame`: nothing in Eqs. (3)/(4)/(16)-(19) is
    a configurable strategy parameter, so unlike `features.compute` this
    function has no `FrozenParams` argument.
    """
    sq_prev = squeeze_prev(df)
    long_pred = long_entry_predicate(df, squeeze_prev_series=sq_prev)
    short_pred = short_entry_predicate(df, squeeze_prev_series=sq_prev)
    signal = signal_event(df, long_pred=long_pred, short_pred=short_pred)
    direction = signal_direction(df, long_pred=long_pred, short_pred=short_pred)

    idx = event_index(signal)
    dir_at_events = direction.iloc[idx].to_numpy(dtype=np.int8)
    exit_pred_long = long_exit_predicate(df).to_numpy(dtype=bool)
    exit_pred_short = short_exit_predicate(df).to_numpy(dtype=bool)

    # `SignalSet` is a frozen dataclass, but `frozen=True` only blocks
    # attribute *reassignment* — it does nothing to the writability of the
    # arrays themselves. Stage 7 will read these across combinations
    # processed in parallel (design.md), so an accidental in-place write to
    # a shared array must raise immediately rather than silently corrupt a
    # result and break the "byte-identical trade logs" determinism
    # guarantee. Mirrors config.py's `_freeze()`, which closes the same gap
    # for `FrozenParams`.
    for array in (idx, dir_at_events, exit_pred_long, exit_pred_short):
        array.setflags(write=False)

    return SignalSet(
        event_idx=idx,
        direction=dir_at_events,
        exit_pred_long=exit_pred_long,
        exit_pred_short=exit_pred_short,
    )


def event_count_table(signal_sets: dict[tuple[str, str], SignalSet]) -> pd.DataFrame:
    """Per-combination fired-event count, reported before any gating. A
    combination firing zero events must surface here as a row reading zero,
    not as an empty trade log three stages later."""
    rows = [
        {
            "instrument": instrument,
            "timeframe": timeframe,
            "events_fired": len(signal_set.event_idx),
            "long_events": int(np.count_nonzero(signal_set.direction == 1)),
            "short_events": int(np.count_nonzero(signal_set.direction == -1)),
        }
        for (instrument, timeframe), signal_set in signal_sets.items()
    ]
    return pd.DataFrame(
        rows, columns=["instrument", "timeframe", "events_fired", "long_events", "short_events"]
    )


def run(paths: Paths, config: FrozenParams) -> dict[tuple[str, str], SignalSet]:
    """Compute Stage 3 signals for every (instrument, timeframe) in the
    universe, reading each combination's Stage 2 feature table."""
    instruments = list(config.universe["instruments"])
    timeframes = list(config.universe["timeframes"])

    signal_sets: dict[tuple[str, str], SignalSet] = {}
    for instrument in instruments:
        for timeframe in timeframes:
            feature_table = features.load_features(paths, instrument, timeframe)
            signal_sets[(instrument, timeframe)] = compute(feature_table)
    return signal_sets
