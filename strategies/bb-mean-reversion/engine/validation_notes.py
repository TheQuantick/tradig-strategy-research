"""Hand-traced notes for the validation report's deviations note (task 7.4), one list per timeframe.

Each note was traced from the logs of the final 12 validation runs (2026-10-20/21); engine.validate adds the
automatic part (patched bars, divergences with both ADX values, fill counts).
"""

COMMON = (
    "**Why criteria 3 and 4 are not met as written, and why that does not block the research results.** "
    "Every signal divergence happens at a bar whose ADX is within 0.01 of 25 on both sides, so JForex's seeded ADX "
    "(criterion 2, which passes) and Python's full-history ADX fall on opposite sides of the strict 25 threshold; "
    "after it, both sides keep trading the same rules on slightly shifted entries, and 99.0-100% of JForex positions "
    "still match a Python position on signal bar, direction and exit reason per half. The fills outside tolerance "
    "are the platform's fill mechanics, not rule differences: (a) at news times JForex fills a stop or target at the "
    "first tick beyond the level, so a target fills at a better price and a stop at a worse one than Python's fill "
    "at the level ('beyond the level' in the counts above); (b) at the weekend re-open and in the 21:00-23:59 UTC "
    "rollover window, a market order or a gapped stop fills at JForex's first tick, while Python uses the open of "
    "the 5-minute bar, and the spread is widest then. The gross P&L gaps above 2% are relative to a net sum close "
    "to zero; against the absolute P&L of all matched halves they are at most 0.93%.")

NOTES = {
    "1h": [COMMON,
           "- EURGBP 1h: the 5.6-pip market fill is position 614's E4 exit on 2020-12-30 at the bar open in a fast "
           "move; the two stops off the level (position 760, 2021-07-04 Sun 21:10) filled at the re-open tick."],
    "4h": [COMMON,
           "- EURGBP 4h bars: 98.97% (50 of 4,836 differ), below the 99% bar. The differing bars are re-open candles "
           "(Sunday 20:00/21:00 UTC) whose JForex open is the first tick, and candles the tester logs as flat for "
           "lack of ticks; Python is patched with JForex's prices for them before criteria 2-4. The Donchian study "
           "measured the same 98.97% on EURGBP 4h.",
           "- USDJPY 4h gross: +10.1% relative to a net of about -125,000 JPY; all 235 positions match with the same "
           "exit reasons, and the gap is 0.11% of the absolute P&L, from 9 gapped fills."],
    "15m": [COMMON,
            "- USDJPY 15m: three stops or targets off the level (positions 403 on 2020-05-03 Sun 21:05 and 1661 on "
            "2021-05-03 21:30) are re-open or rollover fills."],
    "5m": [COMMON,
           "- USDJPY 5m: the only signal difference is the last bar of the window (2021-12-31 21:55), whose entry "
           "could not fill before the run ended.",
           "- EURGBP 5m: the 10.4-pip and 5.1-pip market fills are entries signalled at 21:55 or 20:55 on a Friday or "
           "before the rollover and filled at JForex's re-open or rollover tick (positions 736, 2507, 4119)."],
}
