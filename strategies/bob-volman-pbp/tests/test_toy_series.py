import pandas as pd

from engine.pipeline import run
from synthetic_ticks import toy_pb_ticks


def test_toy_series_arms_exactly_one_trigger_on_bar_10_at_1_1021():
    log = run(toy_pb_ticks())

    assert len(log) == 1
    assert log.loc[0, "trigger_level"] == 1.1021
    # Bar 10 is the 35th bar after 08:00 (25 flat bars + toy bars 1 to 10); it closes at 10:55.
    assert log.loc[0, "signal_time"] == pd.Timestamp("2016-03-01 10:55:00")
