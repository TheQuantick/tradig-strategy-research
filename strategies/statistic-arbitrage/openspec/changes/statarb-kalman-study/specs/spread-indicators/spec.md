## Purpose

Computes, from closed bars only, the hedge ratio and the spread z-score that drive every signal. It covers the Kalman hedge of run F, the rolling-regression hedge of run S, and the diagnostic correlation.

## ADDED Requirements

### Requirement: Window lengths
For timeframe TF, H SHALL be 21 × bars per day (96 on 15m, 24 on 1h, 6 on 4h), M = 8H and T_max = 4H, counted in bars of the pair frame, not in calendar time. This gives H = 2,016 / 504 / 126, M = 16,128 / 4,032 / 1,008 and T_max = 8,064 / 2,016 / 504 on 15m / 1h / 4h. Phase 0 neighbours MAY override H (in trading days) or M (as a multiple of H) as stated in `phase0-gate`. Everything else SHALL use these values.

#### Scenario: 4h windows
- **WHEN** a 4h run is set up with the frozen parameters
- **THEN** H = 126, M = 1,008 and T_max = 504

### Requirement: Kalman hedge ratio
β_t SHALL be computed from log mid closes y = ln Ā, x = ln B̄ exactly as `research/statarb.py: kalman_beta`:
1. x̃ = x − mean(x_0..M−1).
2. The initial (a, b) is the least-squares fit of y on (1, x̃) over bars 0..M−1.
3. q_a = 1/M², q_b = q_a / max(var(x̃_0..M−1), 1e−12), with the population variance.
4. P00 = q_a·M, P11 = q_b·M, P01 = 0, and the observation noise is 1.
5. For t = M, M+1, …: predict (P00 += q_a, P11 += q_b), output β_t = b, then update with bar t.

β_t SHALL be NaN for t < M. It uses bars up to t−1 only.

#### Scenario: Hand-computed filter
- **WHEN** the filter runs on a toy series with M = 3 for five steps
- **THEN** every β_t matches a hand computation to 1e−12

#### Scenario: Warm-up
- **WHEN** β is computed on any pair frame
- **THEN** β_t is NaN for every t < M and finite from t = M

### Requirement: Rolling-regression hedge
For run S, β^O_t SHALL be cov(y, x) / var(x) over bars t−M..t−1, both population. It is defined from t = M, the same bar as β_t.

#### Scenario: Same first bar
- **WHEN** β^O and β are computed on the same pair frame
- **THEN** both are NaN before bar M and finite from bar M

### Requirement: Spread statistics and z-score
With b = β_t (run F) or β^O_t (run S), and the means m_y, m_x, the population variances v_y, v_x and the population covariance c_xy over bars t−H..t−1:
- α_t = m_y − b·m_x;
- σ_t = sqrt(max(v_y + b²·v_x − 2·b·c_xy, 0));
- z_t = (y_t − b·x_t − α_t) / σ_t.

z_t SHALL use the close of bar t and nothing later. A non-finite z_t (σ_t = 0 or a NaN input) SHALL produce no entry.

#### Scenario: Zero sigma
- **WHEN** σ_t = 0 at a bar
- **THEN** z_t is not finite and no entry is taken at that bar

### Requirement: Diagnostic correlation
The system SHALL compute the rolling correlation of capped log returns over H bars, as in `research/statarb.py: indicators`: each return is capped at 4 rolling standard deviations of the H returns before it. The correlation SHALL NOT gate any entry or exit.

#### Scenario: Correlation never filters
- **WHEN** run F is replayed with the correlation series replaced by NaN
- **THEN** its trade list is unchanged

### Requirement: No lookahead
Every signal SHALL log the last bar index used by β_t (t−1), by α_t and σ_t (t−1), and by z_t (t). The run SHALL assert these, and that every fill is at bar t+1 or later.

#### Scenario: Changing the signal bar's close
- **WHEN** the close of bar t is changed
- **THEN** β_t, α_t and σ_t are unchanged

#### Scenario: Changing a later bar
- **WHEN** any bar after t is changed
- **THEN** z_t is unchanged

#### Scenario: Changing the fill bar's open
- **WHEN** the open of bar t+1 is changed
- **THEN** only fill prices change, never a signal

#### Scenario: Lookahead fixture
- **WHEN** a fixture run fills an entry on its own signal bar
- **THEN** the lookahead assertion stops the run
