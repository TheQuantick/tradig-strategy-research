## Layout

<!-- Tree under PROJECT_ROOT. paths.py is the only module that knows directory names. -->

## Module contracts

| Module | Input schema | Output schema | Pure? |
|---|---|---|---|

## Map / scan split

| Stage | Form | Implementation |
|---|---|---|

<!-- Justify every scan. A scan that could have been a map is wasted time;
     a map that should have been a scan is a correctness bug. -->

## Backtesting layer

<!-- Apply the decision rule. Show the checklist, not just the verdict. -->

| Condition | Applies? |
|---|---|
| Sizing depends on an indicator read at a specific bar | |
| Stop evaluated on a finer series than the signal series | |
| Level-triggered fills with a gap convention | |
| Portfolio constraint couples combinations | |
| Intrabar ordering convention must be flagged per trade | |

**Choice:** <vectorbt only / custom engine with vectorbt cross-check / backtrader>

## Trade-log schema

<!-- Full column list with dtypes. Everything downstream is a reduction of this. -->

## Metric conventions pinned

<!-- Equity sampling grid, year-count basis, compounding convention, annualisation, risk-free rate. -->

## Determinism

<!-- Seeds, config hashing, what makes two runs byte-identical. -->
