"""Spec jforex-validation: the log parser and the completeness rule."""

import pytest

from engine import validate

LOG = """RUN_HEADER,strategy=DonchianTurtle,instrument=EUR/USD

BAR,t=1546372800000,o=1.1,h=1.2,l=1.0,c=1.15,adx1=26.5
BAR,t=1546372800000,o=1.1,h=1.2,l=1.0,c=1.15,adx1=26.5
SIGNAL,t=1546372800000,bo=1,fs=0,decision=ENTER,dir=1,lastWinner=false
Some tester noise, with commas = and words
RUN_SUMMARY,strategy=DonchianTurtle,bars=1
BAR,t=1546387200000,o=1,h=1,l=1,c=1
"""


def test_parse_log(tmp_path):
    p = tmp_path / "run.log"
    p.write_text(LOG)
    jf = validate.parse_log(p)
    assert len(jf["BAR"]) == 1                                   # duplicate line and lines after RUN_SUMMARY dropped
    assert jf["BAR"]["t"].iloc[0] == 1546372800000 and jf["BAR"]["adx1"].iloc[0] == 26.5
    assert jf["SIGNAL"]["decision"].iloc[0] == "ENTER" and not jf["SIGNAL"]["lastWinner"].iloc[0]


def test_missing_summary(tmp_path):
    p = tmp_path / "run.log"
    p.write_text(LOG.split("RUN_SUMMARY")[0])
    with pytest.raises(validate.IncompleteRun, match="no RUN_SUMMARY"):
        validate.parse_log(p)


def test_gross_gap_by_fill():
    """A long of two Units, closed on its stop: an add 2 pips worse and a stop 1 pip better than Python's."""
    import numpy as np
    import pandas as pd
    from engine import core
    t4 = np.array([1546372800000, 1546387200000])
    jf = {"EXIT": pd.DataFrame([{"pos": 1, "sig": t4[0], "dir": 1, "reason": "STOP", "units": 2, "price": 1.0981,
                                 "gross_quote": 0.0}]),
          "FILL": pd.DataFrame([{"pos": 1, "unit": 1, "price": 1.1000, "amount": 1000.0},
                                {"pos": 1, "unit": 2, "price": 1.1022, "amount": 1000.0}]),
          "UNIT_CLOSED": pd.DataFrame([{"pos": 1, "unit": 1, "price": 1.0981}, {"pos": 1, "unit": 2, "price": 1.0981}])}
    jf["EXIT"].loc[0, "gross_quote"] = 1000 * (1.0981 - 1.1000) + 1000 * (1.0981 - 1.1022)
    f = {"positions": pd.DataFrame([{"sig": 0, "dir": 1, "units": 2, "reason": core.E1, "exit_px": 1.0980, "U": 1000.0,
                                     "gross_q": 1000 * (1.0980 - 1.1000) + 1000 * (1.0980 - 1.1020)}]),
         "units": pd.DataFrame([{"pos": 0, "idx": 1, "px": 1.1000, "gross_q": 1000 * (1.0980 - 1.1000)},
                                {"pos": 0, "idx": 2, "px": 1.1020, "gross_q": 1000 * (1.0980 - 1.1020)}])}
    ck = validate.check_trades(jf, f, t4, "EURUSD")
    g = ck.summary["gross_gap_by_fill"]
    assert g["entry"] == pytest.approx(0.0, abs=1e-9) and g["size"] == pytest.approx(0.0, abs=1e-9)
    assert g["add"] == pytest.approx(-0.2)                       # 2 pips worse on 1,000
    assert g["exit_STOP"] == pytest.approx(0.2)                  # 1 pip better on each of 2 Units
    assert sum(g.values()) == pytest.approx(ck.summary["gross_quote_jforex"] - ck.summary["gross_quote_python"])
    assert ck.summary["worst_stop_add_pips"] == pytest.approx(2.0)


def test_gross_gap_size_part():
    """Same prices, but JForex's Unit is 2,000 units larger: the whole gap is the size part."""
    import numpy as np
    import pandas as pd
    from engine import core
    t4 = np.array([1546372800000])
    jf = {"EXIT": pd.DataFrame([{"pos": 1, "sig": t4[0], "dir": -1, "reason": "CHANNEL", "units": 1, "price": 1.0950,
                                 "gross_quote": -12000 * (1.0950 - 1.1000)}]),
          "FILL": pd.DataFrame([{"pos": 1, "unit": 1, "price": 1.1000, "amount": 12000.0}]),
          "UNIT_CLOSED": pd.DataFrame([{"pos": 1, "unit": 1, "price": 1.0950}])}
    f = {"positions": pd.DataFrame([{"sig": 0, "dir": -1, "units": 1, "reason": core.E2, "exit_px": 1.0950, "U": 10000.0,
                                     "gross_q": -10000 * (1.0950 - 1.1000)}]),
         "units": pd.DataFrame([{"pos": 0, "idx": 1, "px": 1.1000, "gross_q": -10000 * (1.0950 - 1.1000)}])}
    ck = validate.check_trades(jf, f, t4, "EURUSD")
    g = ck.summary["gross_gap_by_fill"]
    assert g["size"] == pytest.approx(10.0)                      # 2,000 more units on a 50-pip short winner
    assert sum(g.values()) == pytest.approx(10.0) and ck.summary["worst_market_pips"] == pytest.approx(0.0)
