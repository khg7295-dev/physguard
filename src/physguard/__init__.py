"""physics-invariant-guard (physguard): Deterministic physics middleware for industrial AI agents."""

from physguard.decorator import PhysicsGuard, physics_guard
from physguard.exceptions import (
    CircuitBreakerTripped,
    DimensionalMismatchError,
    InvariantViolationError,
    RewardHackDetected,
    SilentFailureDetected,
)
from physguard.feedback import build_counter_example, format_feedback_prompt
from physguard.gates.ast_unit_guard import ASTUnitGuard
from physguard.gates.bounds import BoundRule, BoundsGate, MonotonicRule
from physguard.gates.dimensions import DimensionsGate, HomogeneityRule, UnitRule
from physguard.gates.invariants import (
    Invariant,
    InvariantsGate,
    carnot_cop_limit,
    energy_conservation,
    mass_conservation,
    rigid_body_motion_guard,
    static_force_equilibrium,
)
from physguard.gates.provenance import (
    ASTRewardHackGuard,
    ProvenanceGuard,
    SilentImputationScanner,
    scan_source_for_silent_fallbacks,
)
from physguard.gates.solver_log import SolverLogGate
from physguard.types import CounterExample, GateResult, GateStage, GuardConfig, VerificationReport

__all__ = [
    "PhysicsGuard",
    "physics_guard",
    "GuardConfig",
    "GateStage",
    "GateResult",
    "VerificationReport",
    "CounterExample",
    "SilentFailureDetected",
    "DimensionalMismatchError",
    "InvariantViolationError",
    "RewardHackDetected",
    "CircuitBreakerTripped",
    "ASTRewardHackGuard",
    "ASTUnitGuard",
    "BoundRule",
    "BoundsGate",
    "MonotonicRule",
    "UnitRule",
    "HomogeneityRule",
    "DimensionsGate",
    "Invariant",
    "InvariantsGate",
    "ProvenanceGuard",
    "SilentImputationScanner",
    "scan_source_for_silent_fallbacks",
    "SolverLogGate",
    "mass_conservation",
    "energy_conservation",
    "static_force_equilibrium",
    "carnot_cop_limit",
    "rigid_body_motion_guard",
    "build_counter_example",
    "format_feedback_prompt",
]
