"""Writes outputs/validation/report.md (task 7.4) from the three validation JSON files.

The JSON files come from `python -m engine.validate LOG PAIR '2019-01-01 00:00' '2021-12-31 23:59' --json
outputs/validation/PAIR.json`. The notes below are traces written by hand for what the report cannot trace on
its own (a divergence after the first one). Run from the project folder: python -m tools.write_validation_report
"""

import json
from pathlib import Path
from engine import validate

notes = {"EURGBP": [
    "**Second divergence, traced to add fills.** Position 62 (signal 2021-01-12 08:00, short, 4 Units, channel exit "
    "2021-01-22 08:00) ended almost exactly flat. Python fills its adds at the levels 0.89108, 0.88784 and 0.88460 "
    "with 66,000 units per Unit: gross +0.05 GBP, a winner. JForex fills them one tick past the levels, at 0.89107, "
    "0.88783 and 0.88459, with 65,000 units per Unit: gross -1.95 GBP, a loser. So lastWinner differs. JForex then "
    "takes the 20-bar short breakout at the close of 2021-02-14 20:00 (position 63). Python skips it as a shadow, "
    "because the last trade won, and enters on the 55-bar failsafe one bar later (signal 2021-02-15 00:00). This "
    "is unmatched position 63. The other unmatched JForex position, 25, is the ADX divergence above.",
    "**Bars.** 48 of the 50 mismatched bars are market re-open bars, where only JForex's open (and sometimes the "
    "high or low it sets) differs. EURGBP's first tick after a weekend is further from the first 5-minute open than "
    "on EURUSD or USDJPY. Without them, 4,834 of 4,836 bars match.",
]}
res = [json.loads(Path(f"outputs/validation/{p}.json").read_text()) for p in ("EURUSD", "USDJPY", "EURGBP")]
validate.write_report(res, Path("outputs/validation/report.md"), notes)
print("written")
