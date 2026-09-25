## 5. Findings

Numbers refer to the canonical run per (symbol, timeframe) — 23 runs, 22,659 closed trades
over 2020-09-01 → 2026-09-22. Rerun the build script when reports are added; this section
is static text and is not refreshed automatically.

**1. No timeframe has a positive edge once symbols are pooled.** The mean R per trade is
negative on every timeframe: 5m −0.17R, 15m −0.19R, 1h −0.05R, 4h −0.09R, 1d −0.11R. Only
5m and 15m are clearly below zero statistically. 1h, 4h and 1d have confidence intervals
that reach zero, so they are negative but not conclusively so.

**2. Positive cells are few and depend on a handful of trades.** Only USDJPY 1h / 4h / 1d
and USDCHF 1d end positive. USDJPY 1h (+20.3k USD, +74R over 619 trades) is the only
material one, and its 10 best trades add up to +85R. Without those 10 trades the run is
negative. Treat it as a tail event, not evidence of an edge.

**3. The loss structure is the same everywhere.** About 26–33 % of trades win. Middle-band
exits average only +0.2R to +0.5R, and stop-loss exits sit at about −1R (27–36 % of
trades). With a win rate this low, winners would need to average about 2–3R to break even,
and the middle-band exit cuts them off well before that.

**4. Intraday runs are also sunk by costs.** On 5m and 15m, the daily commission events
alone take 7–16k USD per run (for example, EURUSD 5m: −33.6k trading P&L and −16.4k
commissions, ending at 52 USD of equity). Because size compounds on live equity, a
persistent negative expectancy traded thousands of times takes the account toward zero.
That is why the 15m / 5m P&L curves end at −80 % to −100 %.

**5. The risk rule is implemented correctly, with gap slippage on fast timeframes.** On
average, stopped-out trades lose 0.49–0.55 % of equity at entry, which matches the 0.5 %
budget. 253 of 7,780 stops (3.3 %) lost more than 1.5R. The worst single stop cost 8.1 % of
equity (EURUSD 5m), from fills gapping through the stop. Every requested order amount was
filled in full.

**6. Run-hygiene issues to fix before these runs count as the benchmark.**
* Every run started from **50,000 USD**, but the directive fixes **100,000 USD**. R-based
  comparisons are unaffected; USD figures are half the specified scale.
* EURUSD 4h (`22092026_010701`) ends on 2026-09-21. Every other run ends on 2026-09-22.
* EURGBP 1d and AUDJPY 1d aborted: the strategy raised *"no conversion path from GBP/JPY
  to account currency USD"* (`quoteToAccountRate`). Cross pairs are outside the currency
  conversion the strategy implements.
* Several zero-trade runs tested a different instrument from the strategy's `instrument`
  parameter (for example, USATECH.IDX 5m, EURGBP 15m, USDCHF 5m / 1h), or stopped early
  (the four USDJPY 1d runs before `090847`). They are configuration misfires, not results.
* 11 executions are exact duplicates of an earlier run (see `duplicate_of`). They confirm
  the tester is deterministic, and they are excluded from the cross-run charts.
