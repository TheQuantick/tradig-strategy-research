## Provenance

<!-- Spec path, version, hash. PROJECT_ROOT confirmed: yes/no. -->

## Frozen parameter set

<!-- Verbatim. Every value that goes into config/frozen_params.yaml. -->

## Pre-registration

<!-- IS window, OOS window, accept/reject criteria, minimum trade count, trial count and multiple-comparison rule, power statement. -->

## Timing and execution semantics

| Field | Specification says |
|---|---|
| Bar indexing | |
| Signal timestamp | |
| Entry fill archetype | <!-- A: market at next open / B: resting order at level / C: computed price --> |
| Fill timestamp and price | |
| Return accrual | |
| Partial bars | |
| Session gaps | |
| Warm-up | |

## State model

<!-- The state table, verbatim. Reversal permitted or forbidden. -->

## Barriers and exits

<!-- Each exit, its evaluation cadence, its fill rule, and the precedence rule between them. -->

## Sizing and risk

<!-- Formula, rounding direction and quantum, currency conversion, caps. -->

## Cost model

<!-- Spread source, commission, slippage. Which components are measured and which are assumed. -->

## Data requirements

<!-- Instruments, timeframes, price sides, minimum history including warm-up, intrabar proxy series. -->

## Acceptance tests named by the specification

<!-- Copy them; they become scenarios in specs/ and checklist items in tasks.md. -->

## Gaps found

<!-- Anything the spec does not settle. Each becomes an escalation item -- do not resolve here. -->
