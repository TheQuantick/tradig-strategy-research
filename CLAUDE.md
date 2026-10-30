# Model 3 early exit

## Context
Model 3 (the SMA20/SMA50 crossover strategy) gets an early exit at the first contrary crossover. It is for the researcher who runs the strategy and decides whether it ships.

Rules: `strategies/model-3-cxo/docs/business-rules/early-exit-rules.md`
Jira: epic TOM-11, stories TOM-12..TOM-15 (project TOM, https://thequantick.atlassian.net)

Stack: Python (`engine/study3.py`) for the hypothesis test, JForex for the live strategy.
Expensive decisions: none.

## Which JForex strategy to change
The old strategy `MwStudy3Native` is frozen since 2026-10-28 (TOM-17). It stays as the reference of study 3 as it ran.
Every change, fix and new log goes to `CxoNative` (`strategies/model-3-cxo/java/jforex/CxoNative.java`, its `.xml` and `.jfx`, and `java/tester/ref-cxo.sh`).

- Frozen files: `MwStudy3Native.java`, `.jfx`, `.xml` and `java/tester/ref-native.sh`.
- `tests/test_frozen_strategy.py` fails if one of them changes. Do not update its hashes to make a change pass.
- Names in `CxoNative`: log prefix `CXO_EVENT`, order labels `cxost3n_<n>` and `cxost3ng_<n>`.
- JForex strategies follow `docs/jforex-strategy-implementaion-rules.md`: feed prices, built-in indicators, one single module, and they run both in the headless tester and in the JForex client.
