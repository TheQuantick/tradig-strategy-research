"""Tests for java/jforex/CxoNative.java (TOM-17): the CXO copy of the strategy, next to the old MwStudy3Native.

The strategy needs the JForex platform to run, so these tests read the source. The tester runs are in the ticket's test plan.
"""

import re
from pathlib import Path

import pytest

JAVA = Path(__file__).resolve().parents[1] / "java" / "jforex"
MW_NATIVE = JAVA / "MwStudy3Native.java"
CXO_NATIVE = JAVA / "CxoNative.java"
CXO_SETTINGS = JAVA / "CxoNative.xml"
CXO_SCRIPT = JAVA.parent / "tester" / "ref-cxo.sh"


def test_cxo_native_source_declares_its_class_log_prefix_and_order_labels():
    source = CXO_NATIVE.read_text()

    assert "public class CxoNative implements IStrategy" in source
    assert 'println("CXO_EVENT " + ' in source
    assert 'String label = "cxost3n" + (version == Version.S2_0G ? "g" : "")' in source


@pytest.mark.parametrize("file", [CXO_NATIVE, CXO_SETTINGS, CXO_SCRIPT], ids=lambda f: f.name)
def test_cxo_native_files_carry_no_mw_name(file):
    assert re.findall(r"\w*mw\w*", file.read_text(), flags=re.IGNORECASE) == []


# The only differences allowed between the old source and the new one: (old text, new text).
ALLOWED_NAME_CHANGES = [
    ("public class MwStudy3Native implements IStrategy", "public class CxoNative implements IStrategy"),
    ('String label = "mwst3n"', 'String label = "cxost3n"'),
    ('println("MW_EVENT "', 'println("CXO_EVENT "'),
    ("RUN_HEADER strategy=MwStudy3Native", "RUN_HEADER strategy=CxoNative"),
    ("RUN_SUMMARY strategy=MwStudy3Native", "RUN_SUMMARY strategy=CxoNative"),
    ("A follow-up to MwStudy3Strategy,", "A follow-up to the earlier study 3 strategy,"),
    ('"MW_EVENT ", in the format of MwStudy3Strategy,', '"CXO_EVENT ", in the format of the earlier study 3 strategy,'),
]


def test_cxo_native_differs_from_the_old_source_only_in_names():
    source = MW_NATIVE.read_text()
    for old, new in ALLOWED_NAME_CHANGES:
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    assert source == CXO_NATIVE.read_text()
