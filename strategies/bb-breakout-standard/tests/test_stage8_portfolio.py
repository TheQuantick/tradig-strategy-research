"""Stage 8 acceptance tests (tasks.md section 8). `run_pass2` is exercised
directly against hand-built `PortfolioCandidate` fixtures -- entries and
exits already resolved, exactly as Pass 1/Stage 7 would hand them off --
in the same style `test_stage7_engine.py` uses for `run_state_machine`.
Every fixture here holds `entry_px`/`atr_signal_bar`/`k_stop`/`r_target`
fixed at round numbers (`equity * r_target / (k_stop * atr * fx) = 250000`
whole units, `risk_at_stop = equity * r_target = 500` exactly) so every
assertion is exact arithmetic, not an approximate comparison.
"""

from __future__ import annotations

import itertools

import pandas as pd
import pytest

from strategy import portfolio
from strategy.config import FrozenParams
from strategy.errors import ExecutionIntegrityError
from strategy.execution import EntryCandidate
from strategy.exits import ExitResolution

_seq = itertools.count()


def _config() -> FrozenParams:
    return FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={"timeframe_coarseness_order": ["1D", "4H", "1H", "15m", "5m"]},
        indicators={},
        execution={"k_stop": 2.0, "r_target": 0.005, "size_step": 1, "leverage_cap": 20.0},
        portfolio={"initial_equity_account_ccy": 100_000.0, "aggregate_risk_cap": 0.05},
        costs={},
        data_quality={},
        metrics={},
        config_hash="test-config-hash",
    )


def _entry_candidate(
    *,
    entry_ts: pd.Timestamp,
    side: int = 1,
    entry_px: float = 1.1000,
    atr: float = 0.0010,
    k_stop: float = 2.0,
    fx_rate: float = 1.0,
) -> EntryCandidate:
    idx = next(_seq)
    stop_level = entry_px - side * k_stop * atr
    return EntryCandidate(
        side=side,
        signal_bar_idx=idx,
        signal_ts=entry_ts - pd.Timedelta(hours=1),
        entry_bar_idx=idx + 1,
        entry_ts=entry_ts,
        entry_px=entry_px,
        entry_fill_archetype="A_MARKET_NEXT_OPEN",
        entry_side_used="ASK" if side == 1 else "BID",
        atr_signal_bar=atr,
        size_units=0,  # scratch: Pass 2 always resizes before this is read
        notional_account_ccy=0.0,  # scratch
        fx_conversion_rate=fx_rate,
        fx_fallback_used=False,
        equity_at_entry=0.0,  # scratch
        stop_level=stop_level,
        take_profit_level=None,
        time_stop_deadline_idx=10_000_000,
        quantisation_drag=0.0,  # scratch
    )


def _exit_resolution(
    *, exit_ts: pd.Timestamp, exit_px: float, exit_reason: str = "TIME"
) -> ExitResolution:
    return ExitResolution(
        exit_ts=exit_ts,
        exit_px=exit_px,
        exit_reason=exit_reason,
        exit_bar_idx=999_999,
        exit_proxy_idx=None,
        gap_fill_applied=False,
        intrabar_ambiguity_flag=False,
    )


# ---------------------------------------------------------------------------
# Test (E13): a synthetic scenario forcing the 5% cap to bind produces
# exactly the expected skipped entries, each flagged, and no others.
# ---------------------------------------------------------------------------


def test_forced_aggregate_cap_binds_producing_exactly_the_expected_skips():
    config = _config()
    base_ts = pd.Timestamp("2024-01-01T00:00:00Z")
    far_exit_ts = base_ts + pd.Timedelta(days=365)  # no exit fires before all 11 entries pop

    candidates = []
    for i in range(11):
        entry_ts = base_ts + pd.Timedelta(minutes=i)
        cand = _entry_candidate(entry_ts=entry_ts)
        ex = _exit_resolution(exit_ts=far_exit_ts, exit_px=cand.entry_px)
        candidates.append(
            portfolio.PortfolioCandidate(
                instrument=f"INSTR{i}", timeframe="1H", candidate=cand, exit=ex
            )
        )

    result = portfolio.run_pass2(candidates, config)

    assert len(result.trades) == 10  # exactly ten 0.5%-risk positions fit the 5% cap
    assert len(result.skips) == 1
    skip = result.skips[0]
    assert skip.skip_reason == "AGGREGATE_RISK_CAP"
    assert skip.instrument == "INSTR10"  # the eleventh, and only the eleventh
    assert {t.instrument for t in result.trades} == {f"INSTR{i}" for i in range(10)}


# ---------------------------------------------------------------------------
# Test: a second timeframe cannot open an instrument another sleeve holds;
# the merged open set never contains an instrument twice.
# ---------------------------------------------------------------------------


def test_second_timeframe_cannot_open_instrument_another_sleeve_holds():
    config = _config()
    t0 = pd.Timestamp("2024-01-01T00:00:00Z")
    holder = _entry_candidate(entry_ts=t0)
    holder_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=5), exit_px=holder.entry_px)
    challenger = _entry_candidate(entry_ts=t0 + pd.Timedelta(hours=1))  # while holder still open
    challenger_exit = _exit_resolution(
        exit_ts=t0 + pd.Timedelta(hours=2), exit_px=challenger.entry_px
    )

    candidates = [
        portfolio.PortfolioCandidate(
            instrument="EURUSD", timeframe="1H", candidate=holder, exit=holder_exit
        ),
        portfolio.PortfolioCandidate(
            instrument="EURUSD", timeframe="5m", candidate=challenger, exit=challenger_exit
        ),
    ]

    result = portfolio.run_pass2(candidates, config)

    assert len(result.trades) == 1
    assert result.trades[0].timeframe == "1H"
    assert len(result.skips) == 1
    assert result.skips[0].skip_reason == "CROSS_TIMEFRAME_SUPPRESSION"
    assert result.skips[0].timeframe == "5m"
    traded_instruments = [t.instrument for t in result.trades]
    assert len(traded_instruments) == len(set(traded_instruments))


# ---------------------------------------------------------------------------
# Test: the slot frees on exit and the next candidate on that instrument
# can open.
# ---------------------------------------------------------------------------


def test_slot_frees_on_exit_and_next_candidate_can_open():
    config = _config()
    t0 = pd.Timestamp("2024-01-01T00:00:00Z")
    first = _entry_candidate(entry_ts=t0)
    first_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=1), exit_px=first.entry_px)
    second = _entry_candidate(entry_ts=t0 + pd.Timedelta(hours=2))  # strictly after first's exit
    second_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=3), exit_px=second.entry_px)

    candidates = [
        portfolio.PortfolioCandidate(
            instrument="EURUSD", timeframe="1H", candidate=first, exit=first_exit
        ),
        portfolio.PortfolioCandidate(
            instrument="EURUSD", timeframe="5m", candidate=second, exit=second_exit
        ),
    ]

    result = portfolio.run_pass2(candidates, config)

    assert len(result.trades) == 2
    assert result.skips == []


# ---------------------------------------------------------------------------
# Test: a skipped trade changes subsequent sizes -- Pass 2 sizes differ from
# Pass 1 candidates downstream of any skip.
# ---------------------------------------------------------------------------


def _two_instrument_scenario(a_atr: float) -> list[portfolio.PortfolioCandidate]:
    t0 = pd.Timestamp("2024-01-01T00:00:00Z")
    a = _entry_candidate(entry_ts=t0, atr=a_atr)
    a_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=1), exit_px=a.entry_px + 0.05)
    b = _entry_candidate(entry_ts=t0 + pd.Timedelta(hours=2))  # sized after A's exit updates equity
    b_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=3), exit_px=b.entry_px)
    return [
        portfolio.PortfolioCandidate(instrument="EURUSD", timeframe="1H", candidate=a, exit=a_exit),
        portfolio.PortfolioCandidate(instrument="GBPUSD", timeframe="1H", candidate=b, exit=b_exit),
    ]


def test_skipped_trade_changes_subsequent_sizes():
    config = _config()

    # Variant 1: A's ATR is ordinary; it opens, closes with a large gain, and
    # grows equity before B is sized.
    accepted = portfolio.run_pass2(_two_instrument_scenario(a_atr=0.0010), config)
    # Variant 2: A's ATR is tiny enough that its resized notional breaches
    # the leverage cap, so Pass 2 skips it outright -- it never opens, and
    # equity never moves off the Pass 1 starting value.
    skipped = portfolio.run_pass2(_two_instrument_scenario(a_atr=0.00001), config)

    assert len(accepted.trades) == 2
    assert [t.instrument for t in skipped.trades] == ["GBPUSD"]
    assert any(
        s.instrument == "EURUSD" and s.skip_reason == "LEVERAGE_CAP" for s in skipped.skips
    )

    b_size_with_a_accepted = next(
        t for t in accepted.trades if t.instrument == "GBPUSD"
    ).candidate.size_units
    b_size_with_a_skipped = next(
        t for t in skipped.trades if t.instrument == "GBPUSD"
    ).candidate.size_units
    assert b_size_with_a_accepted != b_size_with_a_skipped
    # Downstream of the skip, B's Pass 2 size reduces to exactly what Pass 1's
    # fixed starting equity would have given it -- the skip removes the
    # feedback loop entirely, it does not merely dampen it.
    assert b_size_with_a_skipped == 250_000
    assert b_size_with_a_accepted == 281_250


# ---------------------------------------------------------------------------
# Test: simultaneous candidates on one instrument resolve to the same
# sleeve across two independent runs.
# ---------------------------------------------------------------------------


def test_simultaneous_candidates_resolve_to_same_sleeve_across_two_runs():
    config = _config()
    t0 = pd.Timestamp("2024-01-01T00:00:00Z")
    coarse = _entry_candidate(entry_ts=t0)
    fine = _entry_candidate(entry_ts=t0)  # exact same fill timestamp
    coarse_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=1), exit_px=coarse.entry_px)
    fine_exit = _exit_resolution(exit_ts=t0 + pd.Timedelta(hours=1), exit_px=fine.entry_px)

    pc_coarse = portfolio.PortfolioCandidate(
        instrument="EURUSD", timeframe="1H", candidate=coarse, exit=coarse_exit
    )
    pc_fine = portfolio.PortfolioCandidate(
        instrument="EURUSD", timeframe="5m", candidate=fine, exit=fine_exit
    )

    result_a = portfolio.run_pass2([pc_coarse, pc_fine], config)
    result_b = portfolio.run_pass2([pc_fine, pc_coarse], config)  # reversed input order

    assert [t.timeframe for t in result_a.trades] == ["1H"]
    assert [t.timeframe for t in result_b.trades] == ["1H"]
    assert result_a.entry_tie_count == 1
    assert result_b.entry_tie_count == 1


# ---------------------------------------------------------------------------
# Test: the eight-of-ten short-JPY scenario binds no additional constraint,
# confirming the cap is flat and the concentration is reported rather than
# prevented.
# ---------------------------------------------------------------------------


def test_eight_of_ten_short_jpy_concentration_binds_no_additional_constraint():
    config = _config()
    t0 = pd.Timestamp("2024-01-01T00:00:00Z")
    jpy_instruments = [f"XXXJPY{i}" for i in range(8)]
    other_instruments = ["EURUSD", "GBPUSD"]
    instruments = jpy_instruments + other_instruments
    far_exit_ts = t0 + pd.Timedelta(days=365)

    candidates = []
    for i, instrument in enumerate(instruments):
        entry_ts = t0 + pd.Timedelta(minutes=i)
        side = -1 if instrument in jpy_instruments else 1  # short-JPY concentration
        cand = _entry_candidate(entry_ts=entry_ts, side=side)
        ex = _exit_resolution(exit_ts=far_exit_ts, exit_px=cand.entry_px)
        candidates.append(
            portfolio.PortfolioCandidate(
                instrument=instrument, timeframe="1H", candidate=cand, exit=ex
            )
        )

    result = portfolio.run_pass2(candidates, config)

    assert len(result.trades) == 10
    assert result.skips == []
    assert {t.instrument for t in result.trades} == set(instruments)


# ---------------------------------------------------------------------------
# Review finding (PR #8, I1): negative running equity must raise, not
# silently size a sign-flipped position that can also defeat the
# leverage-cap guard for exactly the instruments where it should bind.
# ---------------------------------------------------------------------------


def test_resize_candidate_raises_on_negative_equity():
    config = _config()
    cand = _entry_candidate(entry_ts=pd.Timestamp("2024-01-01T00:00:00Z"))

    with pytest.raises(ExecutionIntegrityError, match="equity"):
        portfolio._resize_candidate(cand, equity=-100_000.0, config=config)
