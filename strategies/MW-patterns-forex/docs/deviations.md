# Deviations: S1-modified (directive v1)

Every departure from `docs/directive.md`, with its reason and effect. The report lists all of them (spec reference-validation, "Freeze before the confirmatory run").

## Before the freeze (decided with the user, written into the frozen specs)

| # | Directive | What the study does | Reason | Effect | Decided |
|---|---|---|---|---|---|
| 1 | Historical swaps from the JForex tester's swap probe | Swaps rebuilt from BIS central-bank policy rates (WS_CBPOL) plus a per-pair markup measured by the probe | The USDJPY spike showed the tester applies current rates to every year (run sheet 2.3); the directive's own fallback | Swaps follow the historical rate differential; a residual error of about 0.2%/yr between policy and broker rates | 2026-10-08 |
| 2 | (no rule) | JPY rate 0.05% to 2016-02-15 and −0.10% to 2016-09-20 | BIS reports no BoJ policy rate from 2013-04-04 to 2016-09-20 | At most about 0.1%/yr on JPY swaps in that period | 2026-10-08 |
| 3 | NZD rollover at 19:00/18:00 GMT | NZD pairs roll at 17:00 New York | The tester rolls NZDUSD and NZDJPY at 17:00 New York (run sheet 3.3); costs are taken from Dukascopy | A trade open only between about 13:00-15:00 and 17:00 New York pays or misses one NZD swap | 2026-10-08 |
| 4 | One swap probe per pair from the warm-up start to the end date | One cached month per pair (three days for EURJPY, NZDJPY) | Old ticks are not cached and Dukascopy's datafeed rate-limited this machine; with deviation 1 only the markup and triple weekday are needed | None on the swap rule; the markups shift by up to 0.02%/yr between probe months | 2026-10-08 |
| 5 | Bars exported from JForex (via the history API, design D3) | JForex's own 15-minute candles exported by the user to CSV | The history API could not deliver 2013-2014 (datafeed rate limit) | None: the same JForex candles (run sheet 2.1, 3.1) | 2026-10-08 |
| 6 | Validation sample chosen in the design (USDJPY 2019-2020) | 2015-01-01 to 2020-12-31 | The D8 rule: 2019-2020 lacked a stop filled on a gap, extended a year earlier at a time | More validation trades; none on the decision | 2026-10-08 |
| 7 | Data-quality failure stops the pair until resolved | 132 failing bars kept as exported and listed as accepted exceptions | User decision: at most 0.3 pips (2024-10-10 incident) and 1.4 pips (stale 23:45 UTC closes) | Negligible against θ = 5σ | 2026-10-08 |
| 8 | Rules as written | Eight readings the specs left open, written into the frozen specs (`tests/vectors/README.md`) | Needed for two implementations to agree exactly | Defines behaviour in rare cases | 2026-10-08 |

## After the freeze

None so far. Any change after the tag `mw-s1-freeze` is logged here, with its reason and effect, before anything is re-run.
