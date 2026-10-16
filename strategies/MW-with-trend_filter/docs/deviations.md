# Deviations after the freeze (tag `mw-trend-filter-freeze`)

| Date | Change | Reason | Effect on results |
|---|---|---|---|
| 2026-10-15 | `java/jforex/MwBreakoutTrend.java`: the `minGap` parameter defaults to 0.0 instead of NaN, and gap mode requires `minGap > 0` | The JForex platform's parameter dialog could not be used with a NaN default, so the strategy's parameters could not be set in the GUI | None: the study's decision comes from the Python engine, and every validation run passed `minGap` explicitly |
