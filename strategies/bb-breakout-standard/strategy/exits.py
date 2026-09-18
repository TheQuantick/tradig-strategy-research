"""Stage 6: first touch across three exit barriers of two evaluation cadences,
Eq. (21)'s gap-fill convention, the 5m intrabar-ambiguity convention, and the
trade-log/skip-log writers. See specs/exit-resolution/spec.md.

Two close-based barriers (the middle-band conditional exit, Eqs. (18)/(19),
and the 100-bar time stop, Eq. (22)) evaluate on the signal timeframe and
fill at the next bar's open. The protective stop, Eq. (20), evaluates
**intrabar** against the 5-minute series of the same instrument and fills
per Eq. (21) -- the worse of the stop level and the triggering bar's open.
`resolve_exit` compares all three by real timestamp and takes the earliest;
nothing here loops bar-by-bar -- each trade's window is independent of every
other trade's, so this stage is a map over trades even though first-touch
search is sequential within one trade (design.md's map/scan split).

**Stop timestamp convention, load-bearing for precedence.** A stop's
timestamp is the *triggering proxy bar's own start*, not its close: the
breach could have occurred anywhere in that bar's range, and its start is
the earliest defensible instant. Close-based exits use the *next* bar's
open (the fill instant), one full bar later. This is what makes "the
protective stop can trigger ahead of either close-based condition" true by
construction, and on the 5m sleeves -- where the proxy *is* the signal
series -- it is also what makes a same-bar stop breach always compare
strictly earlier than a same-bar conditional exit, so the specification's
"assumed to have triggered first" convention falls out of the timestamp
comparison itself rather than needing a separate branch. `resolve_exit`
still computes `intrabar_ambiguity_flag` explicitly, because the convention
must be visible in the trade log, not merely implied by how the comparison
happens to resolve.

**Tie-break, stated because the specification only states one of the two
axes.** On an exact timestamp tie between the two close-based exits, the
specification is explicit: `CONDITIONAL` beats `TIME` (Eqs. (18)/(19) are
"checked first each bar"). The specification does not address an exact tie
between `STOP` and a close-based exit. On the 5m sleeves this is exactly
the ambiguity convention above. Off them it is rarer but not impossible:
every coarser timeframe's bar boundary is also a 5m boundary by
construction, so a breach in the very first 5m sub-bar of a fill bar ties
exactly. This module extends the same conservative reading Eq. (21) already
embodies: `STOP` wins any exact tie. `_TIE_BREAK_RANK` encodes both in one
sort key.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from strategy.config import FrozenParams
from strategy.paths import Paths
from strategy.positions import Position

EXIT_REASONS = frozenset({"CONDITIONAL", "STOP", "TIME", "END_OF_DATA"})

# Lower rank wins an exact timestamp tie. CONDITIONAL-beats-TIME is stated by
# the specification; STOP-beats-both is this module's conservative extension
# (see module docstring).
_TIE_BREAK_RANK = {"STOP": 0, "CONDITIONAL": 1, "TIME": 2}

SKIP_REASONS = frozenset(
    {"AGGREGATE_RISK_CAP", "LEVERAGE_CAP", "CROSS_TIMEFRAME_SUPPRESSION", "LAST_ROW"}
)

# Trade-log schema, verbatim from design.md's "Trade-log schema" table.
# `category` columns use pyarrow's dictionary encoding, the on-disk
# equivalent of pandas' `category` dtype. Nullable columns are exactly the
# two the specification itself describes as conditionally absent:
# `take_profit_level` (always null, by design -- Stage 5 asserts this) and
# `exit_proxy_idx` (null on every exit that is not `STOP`).
TRADE_LOG_SCHEMA = pa.schema(
    [
        pa.field("instrument", pa.dictionary(pa.int32(), pa.string()), nullable=False),
        pa.field("timeframe", pa.dictionary(pa.int32(), pa.string()), nullable=False),
        pa.field("side", pa.int8(), nullable=False),
        pa.field("signal_ts", pa.timestamp("ns", tz="UTC"), nullable=False),
        pa.field("signal_bar_idx", pa.int64(), nullable=False),
        pa.field("entry_ts", pa.timestamp("ns", tz="UTC"), nullable=False),
        pa.field("entry_px", pa.float64(), nullable=False),
        pa.field("entry_fill_archetype", pa.dictionary(pa.int32(), pa.string()), nullable=False),
        pa.field("entry_side_used", pa.dictionary(pa.int32(), pa.string()), nullable=False),
        pa.field("gap_fill_applied", pa.bool_(), nullable=False),
        pa.field("atr_signal_bar", pa.float64(), nullable=False),
        pa.field("size_units", pa.int64(), nullable=False),
        pa.field("notional_account_ccy", pa.float64(), nullable=False),
        pa.field("fx_conversion_rate", pa.float64(), nullable=False),
        pa.field("fx_fallback_used", pa.bool_(), nullable=False),
        pa.field("equity_at_entry", pa.float64(), nullable=False),
        pa.field("stop_level", pa.float64(), nullable=False),
        pa.field("take_profit_level", pa.float64(), nullable=True),
        pa.field("time_stop_deadline_idx", pa.int64(), nullable=False),
        pa.field("exit_ts", pa.timestamp("ns", tz="UTC"), nullable=False),
        pa.field("exit_px", pa.float64(), nullable=False),
        pa.field("exit_reason", pa.dictionary(pa.int32(), pa.string()), nullable=False),
        pa.field("exit_bar_idx", pa.int64(), nullable=False),
        pa.field("exit_proxy_idx", pa.int64(), nullable=True),
        pa.field("bars_held", pa.int64(), nullable=False),
        pa.field("gross_return", pa.float64(), nullable=False),
        pa.field("gross_pnl_account_ccy", pa.float64(), nullable=False),
        pa.field("spread_cost", pa.float64(), nullable=False),
        pa.field("commission_cost", pa.float64(), nullable=False),
        pa.field("slippage_cost", pa.float64(), nullable=False),
        pa.field("net_pnl_account_ccy", pa.float64(), nullable=False),
        pa.field("quantisation_drag", pa.float64(), nullable=False),
        pa.field("intrabar_ambiguity_flag", pa.bool_(), nullable=False),
        pa.field("portfolio_constraint_binding_flag", pa.bool_(), nullable=False),
        pa.field("config_hash", pa.string(), nullable=False),
    ]
)

TRADE_LOG_COLUMNS = TRADE_LOG_SCHEMA.names

# Every trade-log column is required to be non-null except the two the
# specification itself makes conditionally null (see TRADE_LOG_SCHEMA above).
TRADE_LOG_NULLABLE_COLUMNS = frozenset({"take_profit_level", "exit_proxy_idx"})

SKIP_LOG_SCHEMA = pa.schema(
    [
        pa.field("instrument", pa.dictionary(pa.int32(), pa.string())),
        pa.field("timeframe", pa.dictionary(pa.int32(), pa.string())),
        pa.field("side", pa.int8()),
        pa.field("signal_ts", pa.timestamp("ns", tz="UTC")),
        pa.field("signal_bar_idx", pa.int64()),
        pa.field("skip_reason", pa.dictionary(pa.int32(), pa.string())),
        pa.field("config_hash", pa.string()),
    ]
)

SKIP_LOG_COLUMNS = SKIP_LOG_SCHEMA.names


@dataclass(frozen=True)
class ExitResolution:
    """Stage 6's deliverable for one trade: which barrier fired first, on
    which bar, at what price, plus the two flags the specification requires
    be visible in the trade log rather than silently assumed."""

    exit_ts: pd.Timestamp
    exit_px: float
    exit_reason: str  # one of EXIT_REASONS
    exit_bar_idx: int  # signal-timeframe row index of the fill
    exit_proxy_idx: int | None  # 5m proxy row index; only set for STOP
    gap_fill_applied: bool
    intrabar_ambiguity_flag: bool


def select_exit_side(position: Position, bid: np.ndarray, ask: np.ndarray) -> np.ndarray:
    """Longs exit by selling (bid), shorts exit by buying (ask) -- the
    mirror of the entry convention, applied uniformly to every exit reason
    including `STOP` (exit-resolution spec: "close longs at the bid and
    shorts at the ask ... for any reason"). The caller applies this once per
    field it needs on the exit side -- open, close, low, high -- so the same
    function selects `exit_open`, `exit_close`, and the 5m proxy's own open
    and breach-extreme (bid low for a long, ask high for a short) alike.
    """
    return bid if position.side == 1 else ask


def _stop_breach_mask(extreme: np.ndarray, stop_level: float, side: int) -> np.ndarray:
    """Eq. (20)'s trigger condition: `L_u <= Stop` for a long, `H_u >= Stop`
    for a short. `extreme` must already be the exit side's own low (long) or
    high (short) -- this function does not choose bid vs ask."""
    return extreme <= stop_level if side == 1 else extreme >= stop_level


def _stop_fill(stop_level: float, open_at_trigger: float, side: int) -> tuple[float, bool]:
    """Eq. (21): the worse of the stop level and the triggering bar's open.
    Returns `(exit_px, gap_fill_applied)`."""
    if side == 1:
        return min(stop_level, open_at_trigger), open_at_trigger < stop_level
    return max(stop_level, open_at_trigger), open_at_trigger > stop_level


def _first_touch_stop(
    position: Position,
    signal_ts: np.ndarray,
    proxy_ts: np.ndarray,
    proxy_open: np.ndarray,
    proxy_extreme: np.ndarray,
    proxy_index: pd.DatetimeIndex,
) -> tuple[int, pd.Timestamp, float, bool] | None:
    """First 5m proxy bar **strictly after** the entry fill whose range
    breaches the stop. `searchsorted(..., side="right")` locates the window
    start in `O(log n)`; the breach scan over that window is the one
    `flatnonzero` pass per trade design.md budgets for this stage.

    `proxy_index` is `pandas.DatetimeIndex(proxy_ts)`, built once by the
    caller and reused across every trade in a combination rather than
    reconstructed here per call: on a native-5m proxy of ~900k rows,
    rebuilding it per trade costs on the order of a hundred milliseconds by
    itself, which dominates over every other cost in this function once
    multiplied by a combination's trade count.

    The scan's upper bound is the time stop's own fill timestamp
    (`signal_ts[time_stop_deadline_idx + 1]`), inclusive: no position ever
    survives past that instant, since `resolve_exit` would close it via
    `TIME` there regardless of what a later stop breach might have shown --
    and `STOP` still wins an exact tie against it (module docstring's
    tie-break), so the bound must include, not stop short of, that
    timestamp. Without this bound the scan runs to the end of the proxy
    series -- hundreds of thousands of rows -- for every trade whose stop
    is never breached, which is what made a full 60-combination run take
    hours instead of design.md's budgeted minutes.

    Returns `(proxy_idx, exit_ts, exit_px, gap_fill_applied)` or `None` if
    the stop is never breached within the available proxy data.
    """
    window_start = int(proxy_index.searchsorted(pd.Timestamp(position.entry_ts), side="right"))
    if window_start >= len(proxy_ts):
        return None

    deadline_fill_idx = position.time_stop_deadline_idx + 1
    if deadline_fill_idx < len(signal_ts):
        deadline_ts = pd.Timestamp(signal_ts[deadline_fill_idx])
        window_end = int(proxy_index.searchsorted(deadline_ts, side="right"))
    else:
        window_end = len(proxy_ts)

    breach = _stop_breach_mask(
        proxy_extreme[window_start:window_end], position.stop_level, position.side
    )
    hits = np.flatnonzero(breach)
    if hits.size == 0:
        return None
    p_idx = window_start + int(hits[0])
    exit_px, gap_fill = _stop_fill(position.stop_level, float(proxy_open[p_idx]), position.side)
    return p_idx, pd.Timestamp(proxy_ts[p_idx]), exit_px, gap_fill


def _first_touch_conditional(
    position: Position,
    signal_ts: np.ndarray,
    exit_pred: np.ndarray,
) -> tuple[int, int, pd.Timestamp] | None:
    """First signal-timeframe bar at or after `entry_bar_idx` whose close
    satisfies the middle-band exit predicate. The entry bar itself is
    eligible: the position is open for the whole of it, and Eqs. (18)/(19)
    are evaluated at bar close regardless of when within the holding period
    that close falls.

    The scan's upper bound is `time_stop_deadline_idx`, inclusive: a hit
    there fills at the same bar as the time stop and the tie-break gives
    `CONDITIONAL` the win (module docstring), so the bound must include it;
    a hit any later fills later than the time stop already would have, so
    `TIME` wins regardless and the predicate need not be read that far.
    Without this bound the scan runs to the end of the signal series for
    every trade whose predicate never fires before its time stop -- see
    `_first_touch_stop`'s docstring for what that cost the 60-combination
    run.

    Returns `(trigger_bar_idx, fill_bar_idx, exit_ts)` or `None` if the
    predicate never fires with a next bar left to fill it.
    """
    last_searchable = min(len(signal_ts) - 2, position.time_stop_deadline_idx)
    if last_searchable < position.entry_bar_idx:
        return None
    window = exit_pred[position.entry_bar_idx : last_searchable + 1]
    hits = np.flatnonzero(window)
    if hits.size == 0:
        return None
    j = position.entry_bar_idx + int(hits[0])
    return j, j + 1, pd.Timestamp(signal_ts[j + 1])


def _time_stop_touch(
    position: Position, signal_ts: np.ndarray
) -> tuple[int, pd.Timestamp] | None:
    """Eq. (22): deterministic given `position.time_stop_deadline_idx`
    (already `signal_bar_idx + time_stop_bars`, fixed at Stage 4) -- no
    search needed, just a bounds check against the available data.

    Returns `(fill_bar_idx, exit_ts)` or `None` if the deadline bar's fill
    bar falls outside the available data.
    """
    fill_idx = position.time_stop_deadline_idx + 1
    if fill_idx >= len(signal_ts):
        return None
    return fill_idx, pd.Timestamp(signal_ts[fill_idx])


def resolve_exit(
    position: Position,
    signal_ts: np.ndarray,
    exit_pred: np.ndarray,
    exit_open: np.ndarray,
    exit_close: np.ndarray,
    proxy_ts: np.ndarray,
    proxy_open: np.ndarray,
    proxy_extreme: np.ndarray,
    *,
    is_native_5m: bool,
    signal_ts_index: pd.DatetimeIndex | None = None,
    proxy_ts_index: pd.DatetimeIndex | None = None,
) -> ExitResolution:
    """Stage 6's entry point: resolve one open `Position` to the barrier that
    fires first.

    `signal_ts`/`exit_pred`/`exit_open`/`exit_close` are the signal
    timeframe's own arrays; `exit_pred` is whichever of
    `SignalSet.exit_pred_long`/`exit_pred_short` matches `position.side`.
    `exit_open`/`exit_close`/`proxy_open`/`proxy_extreme` are already the
    exit side's own series -- built by calling `select_exit_side` once per
    field, since every exit, including `STOP`, prices on the mirror of the
    entry convention. `proxy_ts`/`proxy_open`/`proxy_extreme` are the
    5-minute series of the same instrument, on that same exit side; for the
    5m sleeves these are the signal timeframe's own arrays
    (`is_native_5m=True`), per design.md's "for the 5m sleeves the proxy is
    the signal series itself".

    `signal_ts_index`/`proxy_ts_index` are the `pandas.DatetimeIndex` built
    from `signal_ts`/`proxy_ts`, respectively. Both arrays are fixed for an
    entire (instrument, timeframe) combination, so a caller resolving many
    trades in that combination (Stage 7's state machine) should build each
    index once and pass it through every call; left `None`, this function
    builds them itself, which is correct but -- on a native-5m combination's
    ~900k-row series -- costs on the order of a hundred milliseconds per
    call, and that cost is what made a full 60-combination run take hours
    instead of design.md's budgeted minutes.
    """
    if proxy_ts_index is None:
        proxy_ts_index = pd.DatetimeIndex(proxy_ts)
    if signal_ts_index is None:
        signal_ts_index = proxy_ts_index if is_native_5m else pd.DatetimeIndex(signal_ts)

    stop_hit = _first_touch_stop(
        position, signal_ts, proxy_ts, proxy_open, proxy_extreme, proxy_ts_index
    )
    cond_hit = _first_touch_conditional(position, signal_ts, exit_pred)
    time_hit = _time_stop_touch(position, signal_ts)

    candidates: list[tuple[pd.Timestamp, str]] = []
    if stop_hit is not None:
        candidates.append((stop_hit[1], "STOP"))
    if cond_hit is not None:
        candidates.append((cond_hit[2], "CONDITIONAL"))
    if time_hit is not None:
        candidates.append((time_hit[1], "TIME"))

    intrabar_ambiguity_flag = (
        is_native_5m
        and stop_hit is not None
        and cond_hit is not None
        and stop_hit[0] == cond_hit[0]
    )

    if not candidates:
        last = len(signal_ts) - 1
        return ExitResolution(
            exit_ts=pd.Timestamp(signal_ts[last]),
            exit_px=float(exit_close[last]),
            exit_reason="END_OF_DATA",
            exit_bar_idx=last,
            exit_proxy_idx=None,
            gap_fill_applied=False,
            intrabar_ambiguity_flag=False,
        )

    _, winner = min(candidates, key=lambda c: (c[0], _TIE_BREAK_RANK[c[1]]))

    if winner == "STOP":
        p_idx, exit_ts, exit_px, gap_fill = stop_hit
        # The signal-timeframe bar whose window contains the stop's proxy
        # timestamp -- the last signal bar starting at or before it. On the
        # native-5m sleeves this reduces to `p_idx` itself, since
        # `signal_ts is proxy_ts`.
        signal_bar_idx = int(signal_ts_index.searchsorted(exit_ts, side="right")) - 1
        return ExitResolution(
            exit_ts=exit_ts,
            exit_px=exit_px,
            exit_reason="STOP",
            exit_bar_idx=signal_bar_idx,
            exit_proxy_idx=p_idx,
            gap_fill_applied=gap_fill,
            intrabar_ambiguity_flag=intrabar_ambiguity_flag,
        )

    if winner == "CONDITIONAL":
        _, fill_idx, exit_ts = cond_hit
        return ExitResolution(
            exit_ts=exit_ts,
            exit_px=float(exit_open[fill_idx]),
            exit_reason="CONDITIONAL",
            exit_bar_idx=fill_idx,
            exit_proxy_idx=None,
            gap_fill_applied=False,
            intrabar_ambiguity_flag=intrabar_ambiguity_flag,
        )

    fill_idx, exit_ts = time_hit
    return ExitResolution(
        exit_ts=exit_ts,
        exit_px=float(exit_open[fill_idx]),
        exit_reason="TIME",
        exit_bar_idx=fill_idx,
        exit_proxy_idx=None,
        gap_fill_applied=False,
        intrabar_ambiguity_flag=False,
    )


def _validate_trade_log(df: pd.DataFrame) -> None:
    missing = set(TRADE_LOG_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"trade log is missing required columns: {sorted(missing)}")
    bad_reason = ~df["exit_reason"].isin(EXIT_REASONS)
    if bad_reason.any():
        raise ValueError(
            f"exit_reason outside the closed enum {sorted(EXIT_REASONS)}: "
            f"{sorted(df.loc[bad_reason, 'exit_reason'].unique().tolist())}"
        )
    required = [c for c in TRADE_LOG_COLUMNS if c not in TRADE_LOG_NULLABLE_COLUMNS]
    nulls = df[required].isna().any()
    if nulls.any():
        raise ValueError(
            f"required trade-log columns contain nulls: {nulls[nulls].index.tolist()}"
        )
    stop_rows = df["exit_reason"] == "STOP"
    if (df.loc[~stop_rows, "exit_proxy_idx"].notna()).any():
        raise ValueError("exit_proxy_idx must be null for every non-STOP exit")
    if df.loc[stop_rows, "exit_proxy_idx"].isna().any():
        raise ValueError("exit_proxy_idx must be non-null for every STOP exit")
    if df["take_profit_level"].notna().any():
        raise ValueError("take_profit_level must be null on every trade-log row")


def write_trade_log(
    paths: Paths, df: pd.DataFrame, instrument: str, timeframe: str, config: FrozenParams
) -> Path:
    """Persist one (instrument, timeframe) combination's trade log, validated
    against `TRADE_LOG_SCHEMA` first. Column order is enforced so every
    written file is byte-comparable across runs with the same input.
    """
    _validate_trade_log(df)
    out_dir = paths.outputs_trades / instrument / timeframe
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "trades.parquet"

    table = pa.Table.from_pandas(df[TRADE_LOG_COLUMNS], schema=TRADE_LOG_SCHEMA, preserve_index=False)
    table = table.replace_schema_metadata({b"config_hash": config.config_hash.encode("utf-8")})
    pq.write_table(table, out_path)
    return out_path


def write_skip_log(
    paths: Paths, df: pd.DataFrame, instrument: str, timeframe: str, config: FrozenParams
) -> Path:
    """Persist the parallel skip log: every candidate that did not become a
    trade, with `skip_reason` confined to `SKIP_REASONS`."""
    missing = set(SKIP_LOG_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"skip log is missing required columns: {sorted(missing)}")
    bad_reason = ~df["skip_reason"].isin(SKIP_REASONS)
    if bad_reason.any():
        raise ValueError(
            f"skip_reason outside {sorted(SKIP_REASONS)}: "
            f"{sorted(df.loc[bad_reason, 'skip_reason'].unique().tolist())}"
        )

    out_dir = paths.outputs_trades / instrument / timeframe
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "skips.parquet"

    table = pa.Table.from_pandas(df[SKIP_LOG_COLUMNS], schema=SKIP_LOG_SCHEMA, preserve_index=False)
    table = table.replace_schema_metadata({b"config_hash": config.config_hash.encode("utf-8")})
    pq.write_table(table, out_path)
    return out_path
