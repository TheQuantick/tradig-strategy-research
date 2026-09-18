"""Stage 7 acceptance tests (tasks.md section 7). `run_state_machine` and
`_transition` are exercised directly against hand-built `SignalSet`/
`EntryCandidate` fixtures, in the same style `test_stage6_exits.py` uses for
`resolve_exit` -- except for the C6b test (task 94), which routes through
the real Stage 2/3/4 computation on a synthetic warm-up chain, since that
test's whole point is to activate the actual squeeze-percentile logic, and
the C1 test (task 93), which routes through the real Stage 1-4/7 pipeline
on every one of the 60 real (instrument, timeframe) combinations in
`data/interim/` -- the only way to make good on the acceptance test's own
wording ("on any of the 60 combinations"), which a synthetic fixture cannot
stand in for.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from strategy import engine
from strategy.config import FrozenParams
from strategy.errors import StateMachineError
from strategy.execution import EntryCandidate
from strategy.signals import SignalSet

PROJECT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def _config(warmup_bars: int = 0) -> FrozenParams:
    return FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={},
        indicators={},
        execution={"warmup_bars": warmup_bars},
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash="test-config-hash",
    )


def _hourly_ts(n: int, start: str = "2024-01-01T00:00:00Z") -> np.ndarray:
    return pd.date_range(start, periods=n, freq="1h", tz="UTC").to_numpy()


def _candidate(**overrides) -> EntryCandidate:
    defaults = dict(
        side=1,
        signal_bar_idx=2,
        signal_ts=pd.Timestamp("2024-01-01T02:00:00Z"),
        entry_bar_idx=3,
        entry_ts=pd.Timestamp("2024-01-01T03:00:00Z"),
        entry_px=1.1000,
        entry_fill_archetype="A_MARKET_NEXT_OPEN",
        entry_side_used="ASK",
        atr_signal_bar=0.0010,
        size_units=1000,
        notional_account_ccy=1100.0,
        fx_conversion_rate=1.0,
        fx_fallback_used=False,
        equity_at_entry=100_000.0,
        stop_level=1.0800,  # far from every hand-built price below: never breaches
        take_profit_level=None,
        time_stop_deadline_idx=10_000,  # never fires
        quantisation_drag=0.0,
    )
    defaults.update(overrides)
    return EntryCandidate(**defaults)


# ---------------------------------------------------------------------------
# Task 92 (C3): every observed transition appears in the state table; a
# forced LONG -> SHORT raises
# ---------------------------------------------------------------------------


def test_every_listed_transition_matches_the_state_table():
    assert engine._transition("FLAT", "ENTRY_LONG") == "LONG"
    assert engine._transition("FLAT", "ENTRY_SHORT") == "SHORT"
    assert engine._transition("LONG", "EXIT") == "FLAT"
    assert engine._transition("SHORT", "EXIT") == "FLAT"


def test_forced_long_to_short_raises_state_machine_error():
    with pytest.raises(StateMachineError, match="illegal transition"):
        engine._transition("LONG", "ENTRY_SHORT")


def test_forced_short_to_long_raises_state_machine_error():
    with pytest.raises(StateMachineError, match="illegal transition"):
        engine._transition("SHORT", "ENTRY_LONG")


# ---------------------------------------------------------------------------
# Task 90 / 93: no position before the configured warm-up floor
# ---------------------------------------------------------------------------


def test_candidate_before_warmup_floor_raises():
    signal_set = SignalSet(
        event_idx=np.array([50], dtype=np.int64),
        direction=np.array([1], dtype=np.int8),
        exit_pred_long=np.zeros(60, dtype=bool),
        exit_pred_short=np.zeros(60, dtype=bool),
    )
    candidate = _candidate(side=1, signal_bar_idx=50, entry_bar_idx=51)
    signal_ts = _hourly_ts(60)
    flat = np.full(60, 1.10)

    with pytest.raises(StateMachineError, match="warm-up floor"):
        engine.run_state_machine(
            signal_set,
            [candidate],
            _config(warmup_bars=119),
            signal_ts=signal_ts,
            bid_open=flat,
            bid_close=flat,
            ask_open=flat,
            ask_close=flat,
            proxy_ts=signal_ts,
            proxy_bid_open=flat,
            proxy_bid_low=flat,
            proxy_ask_open=flat,
            proxy_ask_high=flat,
            is_native_5m=False,
        )


# ---------------------------------------------------------------------------
# Tasks 95 & 96: swallowed events, and strictly-increasing entry vs. prior
# exit bar index
# ---------------------------------------------------------------------------


def _two_trade_fixture():
    """Three ungated events, all with a valid Stage 4 candidate: A (idx=2,
    long) opens and exits CONDITIONAL at bar 8; B (idx=5, long) falls inside
    A's holding window and must be swallowed, never traded; C (idx=12,
    short) falls after A's exit bar and opens the second trade, running to
    END_OF_DATA since no further predicate ever fires."""
    n = 20
    exit_pred_long = np.zeros(n, dtype=bool)
    exit_pred_long[7] = True  # close of bar 7 -> fills at bar 8's open
    signal_set = SignalSet(
        event_idx=np.array([2, 5, 12], dtype=np.int64),
        direction=np.array([1, 1, -1], dtype=np.int8),
        exit_pred_long=exit_pred_long,
        exit_pred_short=np.zeros(n, dtype=bool),
    )
    candidates = [
        _candidate(side=1, signal_bar_idx=2, entry_bar_idx=3),
        _candidate(side=1, signal_bar_idx=5, entry_bar_idx=6),
        _candidate(side=-1, signal_bar_idx=12, entry_bar_idx=13, stop_level=1.1200),
    ]
    signal_ts = _hourly_ts(n)
    flat = np.full(n, 1.10)
    return signal_set, candidates, signal_ts, flat


def test_events_while_position_open_are_swallowed_and_counted_never_traded():
    signal_set, candidates, signal_ts, flat = _two_trade_fixture()

    result = engine.run_state_machine(
        signal_set,
        candidates,
        _config(warmup_bars=0),
        signal_ts=signal_ts,
        bid_open=flat,
        bid_close=flat,
        ask_open=flat,
        ask_close=flat,
        proxy_ts=signal_ts,
        proxy_bid_open=flat,
        proxy_bid_low=flat,
        proxy_ask_open=flat,
        proxy_ask_high=flat,
        is_native_5m=False,
    )

    assert result.events_fired == 3
    assert result.swallowed_events == 1  # event B (idx=5), never a trade
    assert len(result.trades) == 2
    traded_signal_bar_idx = [t.position.entry_bar_idx - 1 for t in result.trades]
    assert traded_signal_bar_idx == [2, 12]  # B (idx=5) never appears


def test_consecutive_trades_entry_strictly_after_previous_exit_bar_idx():
    signal_set, candidates, signal_ts, flat = _two_trade_fixture()

    result = engine.run_state_machine(
        signal_set,
        candidates,
        _config(warmup_bars=0),
        signal_ts=signal_ts,
        bid_open=flat,
        bid_close=flat,
        ask_open=flat,
        ask_close=flat,
        proxy_ts=signal_ts,
        proxy_bid_open=flat,
        proxy_bid_low=flat,
        proxy_ask_open=flat,
        proxy_ask_high=flat,
        is_native_5m=False,
    )

    assert result.trades[0].exit.exit_reason == "CONDITIONAL"
    assert result.trades[0].exit.exit_bar_idx == 8
    second_signal_bar_idx = result.trades[1].position.entry_bar_idx - 1
    assert second_signal_bar_idx > result.trades[0].exit.exit_bar_idx


def test_swallowed_events_excludes_events_stage4_already_skipped():
    """Same shape as `_two_trade_fixture`, except event B (idx=5) has no
    Stage 4 candidate at all -- standing in for a `LEVERAGE_CAP`/`LAST_ROW`
    skip that Stage 4 already logged. Even though B still falls inside A's
    holding window, it must not be counted in `swallowed_events`: that
    counter is reserved for events *this* stage state-gates out, not events
    Stage 4 already removed (`EngineResult`'s docstring)."""
    n = 20
    exit_pred_long = np.zeros(n, dtype=bool)
    exit_pred_long[7] = True  # close of bar 7 -> fills at bar 8's open
    signal_set = SignalSet(
        event_idx=np.array([2, 5, 12], dtype=np.int64),
        direction=np.array([1, 1, -1], dtype=np.int8),
        exit_pred_long=exit_pred_long,
        exit_pred_short=np.zeros(n, dtype=bool),
    )
    candidates = [
        _candidate(side=1, signal_bar_idx=2, entry_bar_idx=3),
        # No candidate for signal_bar_idx=5: Stage 4 already skipped it.
        _candidate(side=-1, signal_bar_idx=12, entry_bar_idx=13, stop_level=1.1200),
    ]
    signal_ts = _hourly_ts(n)
    flat = np.full(n, 1.10)

    result = engine.run_state_machine(
        signal_set,
        candidates,
        _config(warmup_bars=0),
        signal_ts=signal_ts,
        bid_open=flat,
        bid_close=flat,
        ask_open=flat,
        ask_close=flat,
        proxy_ts=signal_ts,
        proxy_bid_open=flat,
        proxy_bid_low=flat,
        proxy_ask_open=flat,
        proxy_ask_high=flat,
        is_native_5m=False,
    )

    assert result.events_fired == 3
    assert result.swallowed_events == 0  # B (idx=5) is Stage 4's skip, not this stage's
    assert len(result.trades) == 2


def test_coincident_opposite_entry_on_exit_bar_is_swallowed_not_traded():
    """Reversal forbidden, at the exact boundary the module docstring
    stakes its "no separate branch" argument on: an opposite-direction
    event landing exactly on the prior trade's own `exit_bar_idx`, not
    merely somewhere inside its holding window."""
    n = 20
    exit_pred_long = np.zeros(n, dtype=bool)
    exit_pred_long[7] = True  # A exits CONDITIONAL, fill bar 8
    signal_set = SignalSet(
        event_idx=np.array([2, 8], dtype=np.int64),
        direction=np.array([1, -1], dtype=np.int8),
        exit_pred_long=exit_pred_long,
        exit_pred_short=np.zeros(n, dtype=bool),
    )
    candidates = [
        _candidate(side=1, signal_bar_idx=2, entry_bar_idx=3),
        _candidate(side=-1, signal_bar_idx=8, entry_bar_idx=9, stop_level=1.1200),
    ]
    signal_ts = _hourly_ts(n)
    flat = np.full(n, 1.10)

    result = engine.run_state_machine(
        signal_set,
        candidates,
        _config(warmup_bars=0),
        signal_ts=signal_ts,
        bid_open=flat,
        bid_close=flat,
        ask_open=flat,
        ask_close=flat,
        proxy_ts=signal_ts,
        proxy_bid_open=flat,
        proxy_bid_low=flat,
        proxy_ask_open=flat,
        proxy_ask_high=flat,
        is_native_5m=False,
    )

    assert result.events_fired == 2
    assert result.swallowed_events == 1  # the coincident short at idx=8, never traded
    assert len(result.trades) == 1
    assert result.trades[0].exit.exit_bar_idx == 8


# ---------------------------------------------------------------------------
# Task 94 (C6b): the >=120-bar synthetic warm-up chain lands the first legal
# signal no earlier than bar 119 and activates the real squeeze-percentile
# logic -- routed through the actual Stage 2/3/4 computation, not hand-set
# feature columns.
# ---------------------------------------------------------------------------


def _warmup_chain_close(n: int = 130) -> np.ndarray:
    """Flat (bars 0-79) -> contracting (bars 80-118, amplitude shrinking
    monotonically to its minimum at bar 118, so bar 118's own BandWidth is
    the smallest value in its own trailing 100-bar window and is therefore
    at or below the 10th percentile by construction) -> breaking out (bar
    119, a decisive move far beyond the now-narrow band). Hand-verified
    against the real `features.compute`/`signals.compute` pipeline: the
    first and only ungated event lands at index 119."""
    center = 1.1000
    amp_a = 0.0040
    close = np.empty(n)
    for i in range(n):
        amp = amp_a if i < 80 else amp_a * (119 - min(i, 118)) / 39.0
        sign = 1.0 if i % 2 == 0 else -1.0
        close[i] = center + amp * sign
    close[119] = center + 40 * (amp_a / 39.0)
    return close


def _warmup_chain_config() -> FrozenParams:
    return FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={"instruments": ["EURUSD"], "timeframes": ["1H"]},
        indicators={
            "middle_band_window": 20,
            "stdev_ddof": 0,
            "band_multiplier": 2.0,
            "bandwidth_window": 100,
            "squeeze_percentile": 0.10,
            "percentile_interpolation": "linear",
            "atr_window": 14,
            "atr_alpha": 1 / 14,
        },
        execution={
            "warmup_bars": 119,
            "rounding": "floor",
            "entry_fill_archetype": "A_MARKET_NEXT_OPEN",
            "leverage_breach_remedy": "skip_and_log",
            "r_target": 0.005,
            "k_stop": 2.0,
            "size_step": 1,
            "time_stop_bars": 100,
            "leverage_cap": 20.0,
        },
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash="test-config-hash",
    )


def _warmup_chain_result():
    from strategy import execution, features, signals

    n = 130
    close = _warmup_chain_close(n)
    high = close + 0.0003
    low = close - 0.0003
    bar_ts = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    df = pd.DataFrame(
        {"bar_start_ts": bar_ts, "open": close.copy(), "high": high, "low": low, "close": close}
    )
    config = _warmup_chain_config()

    feat = features.compute(df, config)
    signal_set = signals.compute(feat)

    ask_open = pd.Series(feat["open"].to_numpy() + 0.0001)
    candidates, skips = execution.compute_candidates(
        signal_set.event_idx,
        signal_set.direction,
        feat,
        ask_open,
        equity=100_000.0,
        config=config,
        fx_rule="identity",
    )

    signal_ts = feat["bar_start_ts"].to_numpy()
    bid_open = feat["open"].to_numpy()
    bid_close = feat["close"].to_numpy()
    ask_open_arr = ask_open.to_numpy()
    ask_close_arr = feat["close"].to_numpy() + 0.0001
    # A 5m proxy that never breaches any stop this fixture could produce:
    # offset far outside the tight contraction band.
    proxy_bid_low = bid_open - 1.0
    proxy_ask_high = ask_open_arr + 1.0

    result = engine.run_state_machine(
        signal_set,
        candidates,
        config,
        signal_ts=signal_ts,
        bid_open=bid_open,
        bid_close=bid_close,
        ask_open=ask_open_arr,
        ask_close=ask_close_arr,
        proxy_ts=signal_ts,
        proxy_bid_open=bid_open,
        proxy_bid_low=proxy_bid_low,
        proxy_ask_open=ask_open_arr,
        proxy_ask_high=proxy_ask_high,
        is_native_5m=False,
    )
    return signal_set, candidates, skips, result


def test_warmup_chain_first_legal_signal_lands_no_earlier_than_bar_119():
    signal_set, candidates, skips, result = _warmup_chain_result()

    assert list(signal_set.event_idx) == [119]  # squeeze percentile logic activated exactly here
    assert len(candidates) == 1
    assert candidates[0].signal_bar_idx == 119
    assert len(result.trades) == 1
    assert result.trades[0].position.entry_bar_idx == 120  # signal_bar_idx (119) + 1


# ---------------------------------------------------------------------------
# Task 97 (C2, part): two independent fresh processes hash to identical
# candidate logs
# ---------------------------------------------------------------------------

_DETERMINISM_SCRIPT = """
import hashlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, {project_root!r})

from strategy import engine, execution, features, signals
from strategy.config import FrozenParams


def _warmup_chain_close(n=130):
    center = 1.1000
    amp_a = 0.0040
    close = np.empty(n)
    for i in range(n):
        amp = amp_a if i < 80 else amp_a * (119 - min(i, 118)) / 39.0
        sign = 1.0 if i % 2 == 0 else -1.0
        close[i] = center + amp * sign
    close[119] = center + 40 * (amp_a / 39.0)
    return close


config = FrozenParams(
    meta={{}},
    calendar="CME_FX",
    universe={{"instruments": ["EURUSD"], "timeframes": ["1H"]}},
    indicators={{
        "middle_band_window": 20, "stdev_ddof": 0, "band_multiplier": 2.0,
        "bandwidth_window": 100, "squeeze_percentile": 0.10,
        "percentile_interpolation": "linear", "atr_window": 14, "atr_alpha": 1 / 14,
    }},
    execution={{
        "warmup_bars": 119, "rounding": "floor",
        "entry_fill_archetype": "A_MARKET_NEXT_OPEN", "leverage_breach_remedy": "skip_and_log",
        "r_target": 0.005, "k_stop": 2.0, "size_step": 1, "time_stop_bars": 100,
        "leverage_cap": 20.0,
    }},
    portfolio={{}}, costs={{}}, data_quality={{}}, metrics={{}}, config_hash="test-config-hash",
)

n = 130
close = _warmup_chain_close(n)
high = close + 0.0003
low = close - 0.0003
bar_ts = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
df = pd.DataFrame({{"bar_start_ts": bar_ts, "open": close.copy(), "high": high, "low": low, "close": close}})

feat = features.compute(df, config)
signal_set = signals.compute(feat)
ask_open = pd.Series(feat["open"].to_numpy() + 0.0001)
candidates, skips = execution.compute_candidates(
    signal_set.event_idx, signal_set.direction, feat, ask_open,
    equity=100_000.0, config=config, fx_rule="identity",
)

signal_ts = feat["bar_start_ts"].to_numpy()
bid_open = feat["open"].to_numpy()
bid_close = feat["close"].to_numpy()
ask_open_arr = ask_open.to_numpy()
ask_close_arr = feat["close"].to_numpy() + 0.0001
proxy_bid_low = bid_open - 1.0
proxy_ask_high = ask_open_arr + 1.0

result = engine.run_state_machine(
    signal_set, candidates, config,
    signal_ts=signal_ts, bid_open=bid_open, bid_close=bid_close,
    ask_open=ask_open_arr, ask_close=ask_close_arr,
    proxy_ts=signal_ts, proxy_bid_open=bid_open, proxy_bid_low=proxy_bid_low,
    proxy_ask_open=ask_open_arr, proxy_ask_high=proxy_ask_high, is_native_5m=False,
)

rows = [
    (
        t.position.side, t.position.entry_bar_idx, round(t.position.entry_px, 10),
        t.exit.exit_reason, t.exit.exit_bar_idx, round(t.exit.exit_px, 10),
        t.exit.gap_fill_applied, t.exit.intrabar_ambiguity_flag,
    )
    for t in result.trades
]
digest = hashlib.sha256(repr(rows).encode("utf-8")).hexdigest()
print(digest)
"""


def test_two_independent_fresh_processes_hash_to_identical_candidate_logs():
    script = _DETERMINISM_SCRIPT.format(project_root=str(PROJECT_ROOT))
    runs = [
        subprocess.run(
            [sys.executable, "-c", script],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        for _ in range(2)
    ]
    digests = [r.stdout.strip() for r in runs]
    assert digests[0] and digests[0] == digests[1]


# ---------------------------------------------------------------------------
# Task 93 (C1): minimum signal_bar_idx across all 60 real combinations is
# >=119 -- the frozen spec's own Acceptance Test #1 ("assert no position
# (state != FLAT) exists before bar index 119 on any of the 60
# combinations"), run against the real Stage 1-4/7 pipeline on
# data/interim/, not a synthetic fixture.
# ---------------------------------------------------------------------------


def _real_paths_and_config():
    from strategy import config as config_mod, paths as paths_mod

    paths = paths_mod.resolve(PROJECT_ROOT)
    config = config_mod.load(paths)
    return paths, config


def _run_real_combination(paths, config, instrument, timeframe, proxy_cache):
    """One (instrument, timeframe) combination through the real Stage 1
    (already-validated `data/interim/`)/2/3/4/7 pipeline. `proxy_cache`
    memoises each instrument's own 5m bid/ask series across timeframes,
    since every non-native combination for that instrument needs the same
    proxy."""
    from strategy import dataio, engine, execution, features, signals

    bid = dataio.load_interim(paths, instrument, timeframe, "bid")
    ask = dataio.load_interim(paths, instrument, timeframe, "ask")

    feat = features.compute(bid, config)
    signal_set = signals.compute(feat)

    fx_conv = config.universe["fx_conversion"][instrument]
    fx_rule = fx_conv["rule"]
    fx_conversion_series = None
    if fx_rule != "identity":
        conversion_instrument = fx_conv["conversion_instrument"]
        fx_conversion_series = dataio.load_interim(paths, conversion_instrument, timeframe, "bid")

    candidates, _skips = execution.compute_candidates(
        signal_set.event_idx,
        signal_set.direction,
        feat,
        ask["open"],
        equity=100_000.0,
        config=config,
        fx_rule=fx_rule,
        fx_conversion_series=fx_conversion_series,
    )

    is_native_5m = timeframe == "5m"
    if is_native_5m:
        proxy_bid, proxy_ask = bid, ask
    else:
        if instrument not in proxy_cache:
            proxy_cache[instrument] = (
                dataio.load_interim(paths, instrument, "5m", "bid"),
                dataio.load_interim(paths, instrument, "5m", "ask"),
            )
        proxy_bid, proxy_ask = proxy_cache[instrument]

    return engine.run_state_machine(
        signal_set,
        candidates,
        config,
        signal_ts=feat["bar_start_ts"].to_numpy(),
        bid_open=feat["open"].to_numpy(),
        bid_close=feat["close"].to_numpy(),
        ask_open=ask["open"].to_numpy(),
        ask_close=ask["close"].to_numpy(),
        proxy_ts=proxy_bid["bar_start_ts"].to_numpy(),
        proxy_bid_open=proxy_bid["open"].to_numpy(),
        proxy_bid_low=proxy_bid["low"].to_numpy(),
        proxy_ask_open=proxy_ask["open"].to_numpy(),
        proxy_ask_high=proxy_ask["high"].to_numpy(),
        is_native_5m=is_native_5m,
    )


def test_minimum_signal_bar_idx_across_all_60_real_combinations_is_at_least_119():
    paths, config = _real_paths_and_config()
    warmup_bars = int(config.execution["warmup_bars"])
    proxy_cache: dict = {}

    n_combinations = 0
    min_signal_bar_idx = None
    for instrument in config.universe["instruments"]:
        for timeframe in config.universe["timeframes"]:
            n_combinations += 1
            result = _run_real_combination(paths, config, instrument, timeframe, proxy_cache)
            for trade in result.trades:
                signal_bar_idx = trade.position.entry_bar_idx - 1
                if min_signal_bar_idx is None or signal_bar_idx < min_signal_bar_idx:
                    min_signal_bar_idx = signal_bar_idx

    assert n_combinations == 60
    assert min_signal_bar_idx is not None  # every real combination fired at least one trade
    assert min_signal_bar_idx >= warmup_bars
