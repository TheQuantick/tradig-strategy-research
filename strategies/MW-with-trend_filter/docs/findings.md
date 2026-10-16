# Findings: neckline breakout with a trend filter

Study of OpenSpec change `breakout-trend-filter` (Jira TMR-13), run on 2026-10-15 from the frozen commit `1d42d6e` (tag `mw-trend-filter-freeze`). Full tables: `notebooks/report.ipynb`; raw results: `outputs/decision.json`.

## The answer

**No.** Taking only the M/W neckline breakouts that agree with the SMA20/SMA50 trend does not produce an edge, on any of the eleven pairs or three timeframes. Adding the minimum-gap filter does not help either.

- Of the 66 members (11 pairs × 15m/1h/4h × gap filter off/on), **0 are leads, 56 fail and 10 are insufficient** (the 4h gap-on members with fewer than 30 out-of-sample trades).
- No member comes near the Holm cut-offs. The smallest p-value is 0.070 (AUDJPY 15m, gap off), against a strictest cut-off of 0.0083 for each pair's best member.
- The trades lose money on average. Only 11 of the 66 members have a positive net mean per trade, and none of those beats the controls.

The study is exploratory: study 1 had already seen this window through the unfiltered rule. A pass would only have been a lead to confirm elsewhere; with no pass, there is no lead.

## What was tested

- **Entry:** a double top, double bottom, head-and-shoulders or inverse head-and-shoulders closes strictly beyond its neckline (the breakout), and SMA20 vs SMA50 of the bid close points the same way on that bar. The trade opens at the next bar's open.
- **Gap filter (gap-on version):** the breakout is also skipped when the MA gap, |SMA20 − SMA50| ÷ ATR(14), is below `min_gap`. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar. `min_gap` is the 40th percentile of the gap on each pair's and timeframe's in-sample trades (0.43 to 0.73).
- **Exits:** a fixed stop at the pattern's P4 or P5, the first opposite confirmed turning point, or 60 bars, whichever comes first.
- **Data:** eleven FX pairs, 2014-2026, with spread, commission (18 USD per million per side) and reconstructed swaps. In-sample (IS) is entries before 2021-08-25, used only to set `min_gap`; out-of-sample (OOS) is entries from then to 2026-09-30, used for every decision.
- **Controls, per member:** a random-direction test (p_rd) and a random-filter test (p_rf), 10,000 replications each. A member's p-value is the larger of the two, and Holm runs within each pair over its six members.

## Results in numbers (OOS, averages over the eleven pairs)

| TF | Version | Trades per pair | Net mean per trade | Trend rejects | Gap rejects |
|---|---|---|---|---|---|
| 15m | gap off | 555 | −0.026% | 31% | — |
| 15m | gap on | 337 | −0.032% | 31% | 27% |
| 1h | gap off | 147 | −0.051% | 29% | — |
| 1h | gap on | 89 | −0.051% | 29% | 28% |
| 4h | gap off | 40 | −0.034% | 29% | — |
| 4h | gap on | 23 | −0.040% | 29% | 30% |

- **The trend filter changes little.** It rejects about 30% of breakouts, but the trades it keeps do no better than the unfiltered rule: the filtered version beats the unfiltered one on 17 of 33 pair-timeframes, about what chance gives. Average OOS net mean per trade of the unfiltered rule: −0.027% (15m), −0.042% (1h), −0.029% (4h).
- **The gap filter changes little too.** It removes another 27-30% of breakouts, and gap-on beats gap-off on 13 of 33 pair-timeframes.
- **The few positive members are small samples.** The largest means are on 4h (EURJPY +0.28% gap off and +0.38% gap on, EURUSD +0.17%), on 28 to 44 trades. None beats the controls: EURUSD 4h gap off has p = 0.113, EURJPY 4h gap off p = 0.161.
- **Exits:** about 82-84% of trades end at the opposite turning point, 10-15% at the 60-bar time stop and 1.4-3.6% at the fixed stop. The median hold is 21-24 bars.
- **Costs** are not the reason for the losses on 1h and 4h. Commission is about 0.10% of notional per year on 1h and 0.03% on 4h; swaps are below 0.04% per year everywhere.
- **Full window, extra result:** on all trades from 2014 (in and out of sample), the gap-off version loses on average too: −0.021% (15m), −0.030% (1h), −0.078% (4h) per trade, with a win rate near 36%. Only 5 of 33 pair-timeframes are positive.

## Caveats

- **Power on 4h is low.** With about 40 OOS trades (gap off) and 23 (gap on) per pair, only large edges could have been detected. On 4h every `min_gap` was set from fewer than the 93 in-sample trades the sample-size rule asks for (45 to 68), so those cut-offs are noisy.
- **Eleven pairs, each corrected on its own.** If no edge existed anywhere, at least one pair would pass by luck about 43% of the time. None did.
- **Aggregation check on six pairs only.** JForex's own 1h and 4h candles matched the aggregated bars exactly on EURUSD, USDJPY, GBPUSD, AUDUSD, NZDUSD and USDCAD. USDCHF, EURGBP, EURJPY, AUDJPY and NZDJPY were not checked, because the data server throttled the downloads.
- **EURUSD data hole.** The export has no EURUSD ticks from 2024-12-02 to 2024-12-06 (inside the OOS window). Accepted: EURUSD runs without those days.
- **Validation on USDJPY.** The native JForex strategy matched the Python engine trade by trade on USDJPY 15m, 1h and 4h, gap off and on (`docs/validation.md`). A stop gapped through never occurs on USDJPY 1h or 4h, so that case was validated on 15m only. The tester's swaps use current rates; their days charged (triple nights included) and markup match the swap table (task 6.4).

## Deviations from the frozen plan

None after the freeze. Decisions taken before it, all recorded in the specs: 1h and 4h built from the 15m export on UTC boundaries; the aggregation check reduced to six pairs; the EURUSD hole accepted; the JForex candle filter `WEEKENDS` (equal to the deprecated `ALL_FLATS`).
