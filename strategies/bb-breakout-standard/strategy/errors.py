"""Exceptions raised instead of silently filling a gap or a defect.

Per the quant-developer doctrine: if the specification does not state it, the
pipeline does not decide it. It raises and stops.
"""


class SpecificationGapError(Exception):
    """The model specification is silent on a decision the pipeline needs."""


class DataQualityError(Exception):
    """A Stage 1 data-quality gate failed; the run halts before any feature is computed."""


class StateMachineError(Exception):
    """An observed state transition is not listed in the specification's state table."""


class FeatureIntegrityError(Exception):
    """A Stage 2 computed indicator fails its own internal consistency check;
    the run halts before the defect can reach Stage 3."""


class SignalIntegrityError(Exception):
    """A Stage 3 computed signal fails its own internal consistency check
    (e.g. the long and short entry legs both fire on one bar); the run halts
    before the defect can reach Stage 7."""


class ExecutionIntegrityError(Exception):
    """A Stage 4 computed entry candidate fails its own internal consistency
    check (e.g. the sizing round trip does not close to within one
    quantisation step); the run halts before the defect can reach Stage 7."""


class PositionIntegrityError(Exception):
    """A Stage 5 position record or mark-to-market call fails its own
    internal consistency check (e.g. a non-null take-profit at construction,
    or a non-finite mark-to-market input); the run halts before the defect
    can reach the equity curve."""


class PortfolioIntegrityError(Exception):
    """A Stage 8 invariant the specification requires fails at runtime (e.g.
    the running portfolio equity turns non-finite, or the merged walk would
    let one instrument appear open under two sleeves at once); the run
    halts rather than silently producing a corrupted equity path."""
