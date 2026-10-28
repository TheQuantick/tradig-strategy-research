"""Tests for java/jforex/CxoNative.java (TOM-17): the CXO copy of the strategy, next to the old MwStudy3Native.

The strategy needs the JForex platform to run, so these tests read the source. The tester runs are in the ticket's test plan.
"""

from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "java" / "jforex"
CXO_NATIVE = JAVA / "CxoNative.java"


def test_cxo_native_source_declares_its_class_log_prefix_and_order_labels():
    source = CXO_NATIVE.read_text()

    assert "public class CxoNative implements IStrategy" in source
    assert 'println("CXO_EVENT " + ' in source
    assert 'String label = "cxost3n" + (version == Version.S2_0G ? "g" : "")' in source
