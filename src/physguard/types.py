"""Core Pydantic v2 data structures for physguard."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GateStage(StrEnum):
    """Deterministic verification gate stages."""

    BOUNDS = "gate_1_bounds"
    DIMENSIONS = "gate_2_dimensions"
    INVARIANTS = "gate_3_invariants"
    FEEDBACK = "gate_4_feedback"


class CounterExample(BaseModel):
    """Structured deterministic physical counter-example for LLM self-healing."""

    model_config = ConfigDict(frozen=True)

    gate: GateStage
    code: str = Field(..., description="Stable machine-readable violation code.")
    law_name: str = Field(..., description="Physical law, bound, or dimensional rule violated.")
    field_names: tuple[str, ...] = Field(default=(), description="Involved input/output fields.")
    expected: str = Field(..., description="Required physical constraint or expected value.")
    observed: str = Field(..., description="Observed value produced by the agent or solver.")
    residual: float | None = Field(default=None, description="Quantitative error/residual magnitude.")
    remediation_hint: str = Field(default="", description="Actionable instruction for the next LLM turn.")


class GateResult(BaseModel):
    """Result of executing a single deterministic gate."""

    model_config = ConfigDict(frozen=True)

    gate: GateStage
    passed: bool
    counter_examples: tuple[CounterExample, ...] = ()
    normalized_values: dict[str, Any] = Field(default_factory=dict)
    elapsed_ms: float = 0.0


class VerificationReport(BaseModel):
    """Aggregated report across all deterministic verification gates."""

    model_config = ConfigDict(frozen=True)

    passed: bool
    gate_results: tuple[GateResult, ...] = ()
    counter_examples: tuple[CounterExample, ...] = ()
    normalized_si: dict[str, Any] = Field(default_factory=dict)
    total_elapsed_ms: float = 0.0
    feedback_prompt: str = ""

    @property
    def violation_signature(self) -> tuple[str, ...]:
        """Sorted tuple of unique violation codes for circuit-breaker detection."""
        return tuple(sorted({ce.code for ce in self.counter_examples}))


class GuardConfig(BaseModel):
    """Runtime configuration for PhysicsGuard and @physics_guard."""

    model_config = ConfigDict(frozen=True)

    max_retries: int = Field(default=3, ge=0, description="Max self-healing retries after initial attempt.")
    circuit_breaker_threshold: int = Field(
        default=2,
        ge=1,
        description="Consecutive identical violation signatures before tripping the circuit breaker.",
    )
    strict_units: bool = Field(default=True, description="Reject unitless strings or mismatched dimensions.")
    feedback_kwarg: str = Field(
        default="physics_feedback",
        description="Keyword argument name used to inject Gate 4 feedback on retries.",
    )
    raise_on_fail: bool = Field(
        default=True,
        description="Raise SilentFailureDetected subclass when verification fails after retries.",
    )
