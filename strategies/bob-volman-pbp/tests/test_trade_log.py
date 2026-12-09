from engine.pipeline import run
from synthetic_ticks import toy_pb_ticks

REQUIRED_COLUMNS = {
    "signal_time",
    "trigger_level",
    "fill_time",
    "fill_price",
    "exit_time",
    "exit_price",
    "exit_reason",
    "result_pips",
    "result_r",
}


def test_trade_log_has_required_columns():
    log = run(toy_pb_ticks())

    assert not log.empty
    assert REQUIRED_COLUMNS <= set(log.columns)


def test_every_row_has_a_value_in_every_required_column():
    log = run(toy_pb_ticks())

    assert not log.empty
    assert not log[sorted(REQUIRED_COLUMNS)].isna().any().any()


def test_every_fill_time_is_after_its_signal_bar_close():
    log = run(toy_pb_ticks())

    assert not log.empty
    assert (log["fill_time"] > log["signal_time"]).all()
