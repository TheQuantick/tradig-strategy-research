"""Tests against the real, frozen `config/frozen_params.yaml` -- as opposed
to the small synthetic `FrozenParams` fixtures every stage's own test module
builds. These guard the frozen config data itself, the way Task 0's
preconditions do, independent of any stage's runtime code.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from strategy.config import load as load_frozen_params
from strategy.paths import resolve as resolve_paths

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# tasks.md Section 4, line 83: JPY-quoted pairs use pip size 0.01 wherever a
# pips figure is converted (model-spec-intake.md, "Sizing and risk"). No
# stage built so far performs that conversion -- it is Stage 9's cost model
# (`slippage_assumed_pips`, spread-in-pips, etc.), not yet implemented. What
# exists today, and what every future conversion site will read from, is the
# frozen `pip_sizes` table this module guards directly.
# ---------------------------------------------------------------------------


def test_frozen_pip_sizes_match_jpy_quote_convention():
    config = load_frozen_params(resolve_paths(_PROJECT_ROOT))
    instruments = config.universe["instruments"]
    pip_sizes = config.universe["pip_sizes"]

    assert set(pip_sizes) == set(instruments)

    jpy_quoted = {i for i in instruments if i.endswith("JPY")}
    assert jpy_quoted == {"USDJPY", "EURJPY", "GBPJPY", "AUDJPY", "NZDJPY"}

    for instrument in instruments:
        expected = 0.01 if instrument in jpy_quoted else 0.0001
        assert pip_sizes[instrument] == pytest.approx(expected), instrument


def test_wrong_pip_size_misconverts_a_pips_figure_by_100x():
    # Demonstrates the failure the convention guards against: applying the
    # non-JPY constant to a JPY-quoted pair's pips figure understates it by
    # exactly 100x (model-spec-intake.md's stated rationale for this row).
    config = load_frozen_params(resolve_paths(_PROJECT_ROOT))
    pip_sizes = config.universe["pip_sizes"]
    assumed_slippage_pips = float(config.costs["slippage_assumed_pips"])

    correct_price_units = assumed_slippage_pips * pip_sizes["USDJPY"]
    wrong_price_units = assumed_slippage_pips * pip_sizes["EURUSD"]

    assert correct_price_units == pytest.approx(wrong_price_units * 100.0)
