# Holding-Period Cap at 3 Bars — Sensitivity Study

**Question:** what changes if trades are held for at most 3 bars (12 hours)?
**Scope:** every strategy from the two prior studies, re-run at caps of 3, 6, 12 and 24 bars.
**Date:** 2026-09-20. Companion to `4h-large-move-pattern-research.md` and
`4h-price-action-indicator-research.md`.

`max_bars = N` means the position is monitored across N bars and, if no barrier is
hit, exits at the open of bar N+1. Execution conventions unchanged (`sim.py`, 14
passing acceptance tests). All figures are **per trade in ATR units**, so brackets
with different stop distances are comparable and sit on the same scale as the
measured round-trip cost.

---

## 1. Answer

**The 3-bar cap is variance reduction, not edge creation.** It shrinks whatever is
already there — it makes the in-sample results *worse* and the out-of-sample results
*less bad*, and turns nothing positive.

| Strategy | Window | cap 12 (baseline) | **cap 3** | Change |
|---|---|---|---|---|
| S1 unconditional breakout | IS | +0.0212 | **+0.0054** | worse |
| | OOS | −0.1252 | **−0.0973** | less bad |
| S3 low-ATR breakout | IS | +0.0546 | **+0.0302** | worse |
| | OOS | −0.1606 | **−0.1248** | less bad |
| S4 fade the band | IS | −0.0998 | **−0.0986** | ~unchanged |
| | OOS | −0.0705 | **−0.0688** | ~unchanged |
| S6 compression straddle | IS | −0.5008 | **−0.4950** | ~unchanged |
| | OOS | −0.5833 | **−0.5658** | ~unchanged |
| Frozen spec config | IS | +0.0405 (cap 100) | **−0.0250** | worse |
| | OOS | −0.1510 (cap 100) | **−0.0855** | less bad |

No configuration at any cap is positive out-of-sample.

---

## 2. Why — the gross/net decomposition

The same trades were run twice: once on the real bid/ask book, once on a synthetic
book with `bid = ask = mid` (zero spread). The difference is the cost drag.

Averaged across S1, S3 and S4:

| Cap | Window | Avg per-trade move (ATR) | Cost (ATR) | **Cost as % of move** |
|---|---|---|---|---|
| 3 | IS | 0.823 | 0.052 | **6.3%** |
| 6 | IS | 1.090 | 0.050 | 4.6% |
| 12 | IS | 1.258 | 0.048 | 3.8% |
| 24 | IS | 1.327 | 0.045 | 3.4% |
| **3** | **OOS** | **0.828** | **0.092** | **11.1%** |
| 6 | OOS | 1.084 | 0.082 | 7.5% |
| 12 | OOS | 1.229 | 0.087 | 7.1% |
| 24 | OOS | 1.294 | 0.095 | 7.4% |

Two things are going on, and they pull in opposite directions:

1. **Cost per trade is essentially fixed** (~0.05 ATR IS, ~0.09 ATR OOS) — you pay the
   spread twice whether you hold 3 bars or 24. But the **average move shrinks by 38%**
   (1.33 → 0.82 ATR) when the cap goes from 24 to 3. So the spread's share of the
   opportunity roughly **doubles**, from 3.4% to 6.3% in-sample and 7.4% to 11.1%
   out-of-sample. The cap makes the cost problem worse, not better.

2. **It also truncates exposure to a signal that is wrong out-of-sample.** Because the
   OOS gross edge is *negative*, cutting the holding period cuts the losses too.

Effect (2) is larger than effect (1) out-of-sample, which is why the OOS numbers
improve. That improvement is not evidence of anything working.

**The clearest single result:** at a 3-bar cap, the OOS *gross* edge is essentially
zero — S1 −0.013, S3 −0.005, S4 +0.005 ATR per trade — while net is −0.097, −0.125
and −0.069. At a 3-bar hold, **the entire out-of-sample loss is the spread.** The
signal contributes nothing in either direction; you are paying to trade noise.

---

## 3. What the cap does to the trade population

| Strategy | Cap | Trades (IS) | Win rate | Stop | Target | Time |
|---|---|---|---|---|---|---|
| S1 breakout | 3 | 8,022 | 45.7% | 32.7% | 9.0% | **58.3%** |
| S1 breakout | 6 | 7,565 | 41.4% | 50.6% | 20.4% | 29.0% |
| S1 breakout | 12 | 7,464 | 36.7% | 60.9% | 29.2% | 9.9% |

The cap converts the strategy into a **time-exit system**: at 3 bars, 58% of trades
end on the clock and only 9% reach the 2 ATR target. Win rate rises (45.7% vs 36.7%)
purely because the time exit closes trades near breakeven rather than at the stop —
the average win shrinks correspondingly. It also produces **more** trades (8,022 vs
7,464), because positions free up sooner and swallow fewer signals, so total cost paid
goes up.

If you intend to hold 3 bars, the 2 ATR target is close to dead weight — 91% of trades
never touch it. A bracket matched to a 12-hour hold would need a target near the
0.8 ATR that trades actually travel.

---

## 4. One number that will look tempting

The frozen spec config at a **6-bar** cap posts OOS −0.0032 ATR (t = −0.06) —
essentially breakeven, against −0.151 at its pre-registered 100-bar stop:

| Cap | IS | OOS |
|---|---|---|
| 3 | −0.0250 (t −1.01) | −0.0855 (t −2.48) |
| **6** | **+0.0060 (t 0.17)** | **−0.0032 (t −0.06)** |
| 12 | +0.0613 (t 1.33) | −0.0869 (t −1.36) |
| 100 (frozen) | +0.0405 (t 0.69) | −0.1510 (t −1.98) |

Do not read this as a finding. The IS value at that cap is +0.006 (t = 0.17) — also
zero — so it is not an edge that the cap unlocked; it is a strategy with no edge whose
variance has been squeezed toward zero. The result is non-monotone across a four-point
sweep, which is the signature of noise, and selecting cap = 6 because it looked best
out-of-sample would be fitting to the test window. It also departs from the frozen
pre-registration, which fixes the time stop at 100 bars.

---

## 5. Implication

The holding cap does not address the constraint identified in the previous study.
That constraint is that **cost is fixed per trade while the opportunity scales with
holding time**, so shortening the hold moves in the wrong direction — you pay the same
0.05–0.09 ATR against a 38% smaller move.

This strengthens rather than weakens the earlier recommendation: if the spread is the
binding constraint, the fix is a **larger move per trade**, not a smaller one. That
means holding longer or moving to the 1D timeframe (same spread, much larger ATR), not
trading faster. Shorter holds only make sense if paired with a signal whose edge is
concentrated in the first few bars — and nothing found across the two studies has that
property.

---

## 6. Reproduction

| File | Purpose |
|---|---|
| `holding_cap.py` | §1, §3, §4 — all strategies at caps 3/6/12 (+100 for the spec config) |
| `holding_cap_gross.py` | §2 — gross vs net decomposition via a zero-spread book |

Outputs: `holding_cap_bb.csv`, `holding_cap_spec.csv`, `holding_cap_gross.csv`.
