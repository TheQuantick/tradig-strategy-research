# Model 3 early exit

## Context
Model 3 (the SMA20/SMA50 crossover strategy) gets an early exit at the first contrary crossover. It is for the researcher who runs the strategy and decides whether it ships.

Rules: `strategies/model-3-cxo/docs/business-rules/early-exit-rules.md`
Jira: epic TOM-11, stories TOM-12..TOM-15 (project TOM, https://thequantick.atlassian.net)

Stack: Python (`engine/study3.py`) for the hypothesis test, JForex for the live strategy.
Expensive decisions: none.
