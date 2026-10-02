### Decision

**H0 is not rejected.** Over the 2,508 matched entries, exiting at the first close back inside the band changed cumulative net P&L by **Δ = −4.45 N** against the middle-band exit. The one-sided paired bootstrap gives **p = 0.5692** (α = 0.05; 10,000 resamples, seed 20261001). The 9-cell sign test agrees (p = 0.7461). There is no evidence that the new exit raises P&L; the point estimate is slightly negative.

### Per cell (descriptive)

- Δ is positive in 4 of the 9 cells and negative in 5. Every 95% CI contains zero except **EUR/USD 4h**: Δ = +19.48 N, CI [2.56, 34.97], p = 0.0069. After the Holm correction across the 9 cells, its p is 0.0621, so it is not significant. It is the cell to watch, not a finding.
- The largest negative cell is **USD/JPY 1h** (Δ = −21.54 N, p_holm = 1.0). There the middle-band exit had made money on the matched entries, and the inside exit gave it back.

### The variance part of the hypothesis holds

The new exit does what the hypothesis says it should do to the distribution:
- **SD of per-trade P&L falls in every cell:** 1d from 1.54–1.71 N to 0.74–0.93 N; 4h from 0.82–1.16 N to 0.36–0.45 N; 1h from 0.50–0.52 N to 0.25–0.27 N.
- **Both tails are cut**, the right one at least as much as the left. For example, EUR/USD 4h: P5 −1.00 → −0.48 N, P95 1.45 → 0.67 N. GBP/USD 1d: P5 −2.04 → −1.22 N, P95 2.50 → 0.99 N.
- **Maximum drawdown in N falls in 8 of 9 cells**, for example EUR/USD 4h 28.27 → 7.28 N and GBP/USD 1d 21.00 → 10.79 N. The exception is GBP/USD 1h (18.18 → 22.39 N).
- **Mean hold shrinks** to about 15–17 hours on 4h (from 71–82) and about 3 hours on 1h (from about 20).

So the losses that are cut roughly pay for the winners that are cut. Risk falls, but expectancy doesn't rise. That fits the base signal having no edge to protect: the mean per-trade P&L is near zero or negative under both exits in most cells.

### Matching

Every middle-band entry has a partner (`only_middle = 0` in all cells), as the nesting of the two exits implies. Exiting earlier let the new exit take 3–72 extra entries per cell that the middle-band run skipped while it was still in a position. Those are excluded from the test. Their net P&L is negative in 6 of 9 cells (for example EUR/USD 1h −1,064.37 USD), so including them would not help the new exit.

### What this cannot say

- One six-year sample (2020-09-01 → 2026-09-22), R1 `UNITS_ONLY` only. With adds (R2 `FULL`), an earlier exit would also remove most pyramiding; that was deliberately not tested.
- P&L is in N, net of commission. Spread is inside both sides' fills, and its larger share on 2–3 bar trades is part of the measured effect, not removed from it.
- Lower variance with unchanged expectancy could still matter for sizing: at equal risk, a smaller SD per trade allows a larger Unit. That is a sizing question for another change, not a result of this one.
