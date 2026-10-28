"""Tests for tools/compare_events.py (TOM-17): it reads the logs of both the old (MW) and the new (CXO) strategy."""

from tools.compare_events import events, main


def test_compare_events_reads_both_the_cxo_and_the_mw_log_prefix(tmp_path):
    log = tmp_path / "run.log"
    log.write_text(
        "WARMUP_DONE candles=2000 lastCounted=1\n"
        'MW_EVENT {"ev": "cross", "t": 1, "dir": 1}\n'
        "GAP t=1 gap=0.5 take=true\n"
        'CXO_EVENT {"ev": "trade", "t": 2, "dir": -1}\n'
        "RUN_SUMMARY strategy=x\n"
    )

    assert events(log) == [{"ev": "cross", "t": 1, "dir": 1}, {"ev": "trade", "t": 2, "dir": -1}]


def test_compare_events_ignores_the_order_label(tmp_path):
    old = tmp_path / "old.log"
    new = tmp_path / "new.log"
    other_fill = tmp_path / "other_fill.log"
    old.write_text('MW_EVENT {"ev": "trade", "label": "mwst3n_1", "dir": 1, "entry_fill": 107.18, "exit_fill": 105.054}\n')
    new.write_text('CXO_EVENT {"ev": "trade", "label": "cxost3n_1", "dir": 1, "entry_fill": 107.18, "exit_fill": 105.054}\n')
    other_fill.write_text('CXO_EVENT {"ev": "trade", "label": "cxost3n_1", "dir": 1, "entry_fill": 107.18, "exit_fill": 105.055}\n')

    assert main(old, new) == 0
    assert main(old, other_fill) == 1
