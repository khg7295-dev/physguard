"""Gate 2: Pint-based Dimensional Analysis, Unit Normalization, and Scale-Trap Detection."""

from __future__ import annotations

import functools
import re
import time
from dataclasses import dataclass
from typing import Any, Sequence

import pint

from physguard.feedback import build_counter_example
from physguard.types import CounterExample, GateResult, GateStage

# Module-level singleton UnitRegistry avoids ~200ms init overhead per verification call.
_UREG = pint.UnitRegistry()

_QTY_STRING_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(.+?)\s*$"
)


@functools.lru_cache(maxsize=512)
def _parse_unit(unit_str: str) -> pint.Unit:
    return _UREG.Unit(unit_str)


@functools.lru_cache(maxsize=512)
def _unit_dimensionality(unit_str: str) -> pint.util.UnitsContainer:
    return _parse_unit(unit_str).dimensionality


def _parse_quantity(raw: Any, default_unit: str) -> tuple[pint.Quantity, bool]:
    """Parse raw value into (Quantity, had_explicit_unit).

    Supports:
      - pint.Quantity
      - "250 mm", "12.5 kW", "25 degC"
      - (250.0, "mm")
      - {"value": 250.0, "unit": "mm"}
      - raw int/float (interpreted in default_unit)
    """
    if isinstance(raw, pint.Quantity):
        return raw, True
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return _UREG.Quantity(float(raw), _parse_unit(default_unit)), False
    if isinstance(raw, str):
        m = _QTY_STRING_RE.match(raw)
        if m:
            mag = float(m.group(1))
            unit_str = m.group(2)
            return _UREG.Quantity(mag, _parse_unit(unit_str)), True
        # Numeric-only string fallback
        mag = float(raw.strip())
        return _UREG.Quantity(mag, _parse_unit(default_unit)), False
    if isinstance(raw, tuple) and len(raw) == 2 and isinstance(raw[0], (int, float)) and isinstance(raw[1], str):
        return _UREG.Quantity(float(raw[0]), _parse_unit(raw[1])), True
    if isinstance(raw, dict) and "value" in raw and "unit" in raw:
        return _UREG.Quantity(float(raw["value"]), _parse_unit(str(raw["unit"]))), True
    raise ValueError(f"Unsupported quantity format: {raw!r}")


@dataclass(frozen=True, slots=True)
class UnitRule:
    """Declares expected physical unit, SI target unit, and optional scale-trap guard."""

    field: str
    expected_unit: str
    si_unit: str | None = None
    expected_si_range: tuple[float, float] | None = None
    scale_trap_factors: tuple[float, ...] = (1000.0, 0.001, 1e6, 1e-6)
    scale_trap_hint: str = ""

    @property
    def target_si_unit(self) -> str:
        return self.si_unit or self.expected_unit


@dataclass(frozen=True, slots=True)
class HomogeneityRule:
    """Enforces that a group of fields share identical physical dimensionality."""

    fields: tuple[str, ...]
    law_name: str = "Dimensional Homogeneity"
    code: str = "DIM_HOMOGENEITY_VIOLATION"


class DimensionsGate:
    """Gate 2: Parses units via Pint, checks dimensional consistency, and catches 1000x scale errors."""

    def __init__(
        self,
        unit_rules: Sequence[UnitRule] = (),
        homogeneity_rules: Sequence[HomogeneityRule] = (),
        *,
        strict_units: bool = True,
    ) -> None:
        self.unit_rules = tuple(unit_rules)
        self.homogeneity_rules = tuple(homogeneity_rules)
        self.strict_units = strict_units

    def check(self, payload: dict[str, Any]) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []
        normalized: dict[str, Any] = dict(payload)
        parsed_quantities: dict[str, pint.Quantity] = {}

        # 1. Per-field unit parsing, dimensionality check, SI conversion, and scale-trap check
        for rule in self.unit_rules:
            if rule.field not in payload:
                continue
            raw_val = payload[rule.field]
            try:
                qty, had_explicit_unit = _parse_quantity(raw_val, rule.expected_unit)
            except Exception as exc:
                violations.append(
                    build_counter_example(
                        gate=GateStage.DIMENSIONS,
                        code="DIM_PARSE_ERROR",
                        law_name="Unit Parsing & Syntax",
                        field_names=(rule.field,),
                        expected=f"valid numeric quantity compatible with '{rule.expected_unit}'",
                        observed=repr(raw_val),
                        remediation_hint=f"Provide '{rule.field}' as a number or '<value> <unit>' (error: {exc}).",
                    )
                )
                continue

            parsed_quantities[rule.field] = qty
            target_unit = _parse_unit(rule.target_si_unit)

            if qty.dimensionality != target_unit.dimensionality:
                violations.append(
                    build_counter_example(
                        gate=GateStage.DIMENSIONS,
                        code="DIM_MISMATCH",
                        law_name="Dimensional Consistency",
                        field_names=(rule.field,),
                        expected=f"dimension {target_unit.dimensionality} (unit '{rule.target_si_unit}')",
                        observed=f"dimension {qty.dimensionality} (input {raw_val!r})",
                        remediation_hint=(
                            f"Convert '{rule.field}' to a unit compatible with '{rule.target_si_unit}'."
                        ),
                    )
                )
                continue

            si_mag = float(qty.to(target_unit).magnitude)
            normalized[rule.field] = si_mag

            # Detect classic unitless scale-confusion traps (e.g., mm passed as m, W passed as kW)
            if rule.expected_si_range is not None:
                lo, hi = rule.expected_si_range
                if not (lo <= si_mag <= hi):
                    suspected_factor: float | None = None
                    for factor in rule.scale_trap_factors:
                        scaled = si_mag * factor
                        if lo <= scaled <= hi:
                            suspected_factor = factor
                            break
                    if suspected_factor is not None:
                        ratio_desc = (
                            f"off by ~{1.0 / suspected_factor:g}x"
                            if suspected_factor < 1.0
                            else f"off by ~{suspected_factor:g}x"
                        )
                        hint = rule.scale_trap_hint or (
                            f"Likely unit scale confusion (e.g., mm vs m or W vs kW): "
                            f"'{rule.field}'={si_mag:g} {rule.target_si_unit} is {ratio_desc}. "
                            f"Specify explicit unit or convert to '{rule.target_si_unit}' within [{lo:g}, {hi:g}]."
                        )
                        violations.append(
                            build_counter_example(
                                gate=GateStage.DIMENSIONS,
                                code="DIM_SCALE_TRAP",
                                law_name="Unit Scale Consistency (mm/m, W/kW Trap)",
                                field_names=(rule.field,),
                                expected=f"{lo:g} <= {rule.field} <= {hi:g} {rule.target_si_unit}",
                                observed=(
                                    f"{si_mag:g} {rule.target_si_unit} "
                                    f"({'explicit' if had_explicit_unit else 'implicit'} unit, {ratio_desc})"
                                ),
                                residual=abs(si_mag - (lo if si_mag < lo else hi)),
                                remediation_hint=hint,
                            )
                        )

        # 2. Cross-field dimensional homogeneity checks
        for hrule in self.homogeneity_rules:
            present = [f for f in hrule.fields if f in payload]
            if len(present) < 2:
                continue
            dims: dict[str, pint.util.UnitsContainer] = {}
            for fname in present:
                if fname in parsed_quantities:
                    dims[fname] = parsed_quantities[fname].dimensionality
                else:
                    try:
                        q, _ = _parse_quantity(payload[fname], "dimensionless")
                        dims[fname] = q.dimensionality
                    except Exception:
                        continue
            unique_dims = set(dims.values())
            if len(unique_dims) > 1:
                observed_str = ", ".join(f"{k}:{v}" for k, v in dims.items())
                violations.append(
                    build_counter_example(
                        gate=GateStage.DIMENSIONS,
                        code=hrule.code,
                        law_name=hrule.law_name,
                        field_names=tuple(dims.keys()),
                        expected="all fields must share identical physical dimensionality",
                        observed=observed_str,
                        remediation_hint=(
                            f"Unify physical units across {list(dims.keys())} before arithmetic or comparison."
                        ),
                    )
                )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.DIMENSIONS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            normalized_values=normalized,
            elapsed_ms=elapsed_ms,
        )
