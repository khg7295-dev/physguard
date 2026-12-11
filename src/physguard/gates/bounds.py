"""Gate 1: Physical Bounds, NaN/Inf, and Monotonicity Verification."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Literal, Sequence

from physguard.feedback import build_counter_example
from physguard.types import CounterExample, GateResult, GateStage


@dataclass(frozen=True, slots=True)
class BoundRule:
    """Deterministic lower/upper physical bound for a single numeric field."""

    field: str
    min_value: float | None = None
    max_value: float | None = None
    strict_min: bool = False
    strict_max: bool = False
    law_name: str = "Physical Parameter Bound"
    code: str = "BOUND_VIOLATION"
    remediation_hint: str = ""

    @classmethod
    def absolute_temperature(cls, field: str) -> BoundRule:
        """Third Law of Thermodynamics: Absolute temperature must be strictly > 0 K."""
        return cls(
            field=field,
            min_value=0.0,
            strict_min=True,
            law_name="Third Law of Thermodynamics (Absolute Zero)",
            code="BOUND_ABSOLUTE_ZERO",
            remediation_hint=f"Ensure '{field}' is strictly greater than 0 K.",
        )

    @classmethod
    def efficiency(cls, field: str) -> BoundRule:
        """Thermodynamic/mechanical efficiency must lie within [0, 1]."""
        return cls(
            field=field,
            min_value=0.0,
            max_value=1.0,
            law_name="Efficiency Physical Bound (0 <= eta <= 1)",
            code="BOUND_EFFICIENCY",
            remediation_hint=f"Set '{field}' within [0.0, 1.0].",
        )

    @classmethod
    def positive(cls, field: str, law_name: str = "Strictly Positive Quantity") -> BoundRule:
        return cls(
            field=field,
            min_value=0.0,
            strict_min=True,
            law_name=law_name,
            code="BOUND_POSITIVE",
            remediation_hint=f"Ensure '{field}' > 0.",
        )

    @classmethod
    def non_negative(cls, field: str, law_name: str = "Non-Negative Quantity") -> BoundRule:
        return cls(
            field=field,
            min_value=0.0,
            strict_min=False,
            law_name=law_name,
            code="BOUND_NON_NEGATIVE",
            remediation_hint=f"Ensure '{field}' >= 0.",
        )


@dataclass(frozen=True, slots=True)
class MonotonicRule:
    """Checks that a sequence field is monotonically increasing or decreasing."""

    field: str
    direction: Literal["increasing", "decreasing"] = "increasing"
    strict: bool = False
    law_name: str = "Physical Monotonicity"
    code: str = "BOUND_MONOTONICITY"
    remediation_hint: str = ""


class BoundsGate:
    """Gate 1: Validates finiteness (no NaN/Inf), physical bounds, and monotonicity."""

    def __init__(
        self,
        rules: Sequence[BoundRule] = (),
        monotonic_rules: Sequence[MonotonicRule] = (),
    ) -> None:
        self.rules = tuple(rules)
        self.monotonic_rules = tuple(monotonic_rules)

    def check(self, payload: dict[str, Any]) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []

        # 1. Global NaN / Inf scan on all numeric fields and numeric sequences
        for key, value in payload.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if not math.isfinite(value):
                    violations.append(
                        build_counter_example(
                            gate=GateStage.BOUNDS,
                            code="BOUND_NON_FINITE",
                            law_name="Numerical Finiteness (No NaN/Inf)",
                            field_names=(key,),
                            expected="finite real number",
                            observed=str(value),
                            remediation_hint=f"Replace non-finite value in '{key}' with a valid finite number.",
                        )
                    )
            elif isinstance(value, (list, tuple)):
                for idx, elem in enumerate(value):
                    if isinstance(elem, (int, float)) and not isinstance(elem, bool) and not math.isfinite(elem):
                        violations.append(
                            build_counter_example(
                                gate=GateStage.BOUNDS,
                                code="BOUND_NON_FINITE",
                                law_name="Numerical Finiteness (No NaN/Inf)",
                                field_names=(f"{key}[{idx}]",),
                                expected="finite real number",
                                observed=str(elem),
                                remediation_hint=f"Replace non-finite element at '{key}[{idx}]'.",
                            )
                        )

        # 2. Explicit physical bound rules
        for rule in self.rules:
            if rule.field not in payload:
                continue
            val = payload[rule.field]
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                # String-with-unit values are validated after Gate 2 SI normalization.
                continue
            if not math.isfinite(val):
                continue

            violated = False
            residual: float | None = None
            if rule.min_value is not None:
                if (rule.strict_min and val <= rule.min_value) or (not rule.strict_min and val < rule.min_value):
                    violated = True
                    residual = abs(rule.min_value - val)
            if not violated and rule.max_value is not None:
                if (rule.strict_max and val >= rule.max_value) or (not rule.strict_max and val > rule.max_value):
                    violated = True
                    residual = abs(val - rule.max_value)

            if violated:
                lo_op = ">" if rule.strict_min else ">="
                hi_op = "<" if rule.strict_max else "<="
                parts: list[str] = []
                if rule.min_value is not None:
                    parts.append(f"{rule.field} {lo_op} {rule.min_value}")
                if rule.max_value is not None:
                    parts.append(f"{rule.field} {hi_op} {rule.max_value}")
                expected_str = " and ".join(parts)
                hint = rule.remediation_hint or f"Adjust '{rule.field}' so that {expected_str}."
                violations.append(
                    build_counter_example(
                        gate=GateStage.BOUNDS,
                        code=rule.code,
                        law_name=rule.law_name,
                        field_names=(rule.field,),
                        expected=expected_str,
                        observed=f"{rule.field} = {val}",
                        residual=residual,
                        remediation_hint=hint,
                    )
                )

        # 3. Monotonicity rules
        for mrule in self.monotonic_rules:
            if mrule.field not in payload:
                continue
            seq = payload[mrule.field]
            if not isinstance(seq, (list, tuple)) or len(seq) < 2:
                continue
            if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in seq):
                continue

            for i in range(len(seq) - 1):
                a, b = float(seq[i]), float(seq[i + 1])
                ok = (
                    (b > a if mrule.strict else b >= a)
                    if mrule.direction == "increasing"
                    else (b < a if mrule.strict else b <= a)
                )
                if not ok:
                    hint = mrule.remediation_hint or (
                        f"Ensure '{mrule.field}' is {'strictly ' if mrule.strict else ''}{mrule.direction}."
                    )
                    violations.append(
                        build_counter_example(
                            gate=GateStage.BOUNDS,
                            code=mrule.code,
                            law_name=mrule.law_name,
                            field_names=(mrule.field,),
                            expected=f"{'strictly ' if mrule.strict else ''}{mrule.direction} sequence",
                            observed=f"violation at index {i}->{i + 1}: {a} -> {b}",
                            residual=abs(b - a),
                            remediation_hint=hint,
                        )
                    )
                    break

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.BOUNDS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            normalized_values=dict(payload),
            elapsed_ms=elapsed_ms,
        )
