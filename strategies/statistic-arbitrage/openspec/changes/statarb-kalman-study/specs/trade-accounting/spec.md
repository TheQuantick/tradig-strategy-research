## Purpose

Measures what each trade earned: the test statistic in bp of leg A's notional, gross and net, with each cost shown separately. It also keeps a reporting-only USD account per pair and timeframe.

## ADDED Requirements

### Requirement: Net P&L per trade in bp
For trade i, with side s, frozen β̂, entry fill bar e and exit fill bar x, the net P&L in leg-A units SHALL be:

π_net = s·[ln(A_fill_x / A_fill_e) − β̂·ln(B_fill_x / B_fill_e)] + p_A·Σ_A / Ā°_e + |β̂|·p_B·Σ_B / B̄°_e − 0.00007·(1 + |β̂|)

where:
- buys fill at the ask open and sells at the bid open;
- Σ_A and Σ_B are the swap pips summed over the rollovers held, for each leg's own side (positive = credit);
- p_A and p_B are the pip sizes (0.0001, or 0.01 for JPY-quoted pairs);
- Ā°_e and B̄°_e are the mid opens at the entry fill bar.

The statistic SHALL use the exact β̂, never the floored USD units. It is reported in bp (× 10,000).

#### Scenario: Gross on mid opens
- **WHEN** the gross P&L of a trade is computed
- **THEN** it uses mid opens at e and x and includes no commission or swap

#### Scenario: Swap scaled by the entry price
- **WHEN** a leg earns 1.0 pip of swap on a 0.70000 mid entry price
- **THEN** that leg contributes 0.0001 / 0.70000 ≈ 1.43 bp of its notional

### Requirement: Cost split and identities
Each trade SHALL record its spread cost, commission and swap separately, with the swap split by leg and side. Over a run:
- total commission SHALL equal 0.000035 × the sum of fill notionals;
- the spread cost SHALL equal the sum of (fill − mid open) over every fill;
- the swap totals SHALL equal the per-rollover sums of each leg's table and side;

all to floating-point tolerance.

#### Scenario: Cost identity
- **WHEN** a full run completes
- **THEN** gross − spread − commission + swap equals net for every trade, to 1e−12

#### Scenario: Cost layers
- **WHEN** a run is evaluated with costs set to bid/ask only, then plus commission, then plus swaps
- **THEN** each layer's mean net P&L is reported, and the three differ only by the added component

### Requirement: Reporting-only USD account
Each pair and timeframe SHALL have its own account, starting at 100,000 USD, that does not compound. At the signal bar t, with N = 100,000 USD:
- u_A = 1000·⌊N / (1000·Ā_t·V^A_t)⌋;
- u_B = 1000·⌊|β̂|·N / (1000·B̄_t·V^B_t)⌋.

Gross notional (1 + |β̂|)·N SHALL be capped at 20× equity by scaling N down for that trade. The account SHALL report the equity curve, the maximum drawdown, turnover, the mean and maximum error of the realised hedge ratio against the planned one, and the counts of trades with u_B = 0 or a capped N. The USD account SHALL NOT feed the test statistic.

#### Scenario: Worked example
- **WHEN** EURJPY/GBPJPY on 4h goes short the spread with β̂ = 0.84 and mid closes EURJPY 160.00, GBPJPY 190.00 and USDJPY 150.00
- **THEN** u_A = 93,000 EUR sold and u_B = 66,000 GBP bought

#### Scenario: Leg B rounds to zero
- **WHEN** |β̂| is small enough that u_B = 0
- **THEN** the USD account trades leg A alone, the case is counted, and the bp statistic still uses the exact β̂
