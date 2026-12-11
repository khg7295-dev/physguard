"""Custom exception hierarchy for physics-invariant-guard."""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from physguard.types import CounterExample, VerificationReport


class SilentFailureDetected(RuntimeError):
    """Raised when an AI agent output passes syntax/schema checks but violates physical laws."""

    def __init__(
        self,
        message: str,
        *,
        counter_examples: Sequence[CounterExample] = (),
        report: VerificationReport | None = None,
    ) -> None:
        super().__init__(message)
        self.counter_examples = tuple(counter_examples)
        self.report = report


class DimensionalMismatchError(SilentFailureDetected):
    """Raised when unit parsing, dimensional homogeneity, or scale consistency fails."""


class InvariantViolationError(SilentFailureDetected):
    """Raised when a physical conservation law, monotonicity, or domain invariant is violated."""


class RewardHackDetected(SilentFailureDetected):
    """Raised when control-flow short-circuiting (sys.exit(0)) or tautological assertions are detected."""


class CircuitBreakerTripped(SilentFailureDetected):
    """Raised when the same violation signature repeats consecutively, halting token burn."""

    def __init__(
        self,
        message: str,
        *,
        signature: tuple[str, ...],
        attempts: int,
        counter_examples: Sequence[CounterExample] = (),
        report: VerificationReport | None = None,
    ) -> None:
        super().__init__(message, counter_examples=counter_examples, report=report)
        self.signature = signature
        self.attempts = attempts
