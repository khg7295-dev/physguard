"""Gate 3: Physics Invariants & Conservation Laws Verification Engine."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from physguard.feedback import build_counter_example
from physguard.types import CounterExample, GateResult, GateStage

InvariantCallable = Callable[[dict[str, Any], dict[str, Any]], CounterExample | None]


@dataclass(frozen=True, slots=True)
class Invariant:
    """Wrapper for a deterministic physics invariant check."""

    name: str
    check_fn: InvariantCallable

    def __call__(self, si_values: dict[str, Any], raw_values: dict[str, Any]) -> CounterExample | None:
        return self.check_fn(si_values, raw_values)


class InvariantsGate:
    """Gate 3: Evaluates registered physical laws and conservation invariants."""

    def __init__(self, invariants: Sequence[Invariant | InvariantCallable] = ()) -> None:
        self.invariants = tuple(invariants)

    def check(self, si_values: dict[str, Any], raw_values: dict[str, Any] | None = None) -> GateResult:
        t0 = time.perf_counter()
        raw = raw_values if raw_values is not None else si_values
        violations: list[CounterExample] = []

        for inv in self.invariants:
            result = inv(si_values, raw)
            if result is not None:
                violations.append(result)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.INVARIANTS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            normalized_values=dict(si_values),
            elapsed_ms=elapsed_ms,
        )


def mass_conservation(
    in_fields: Sequence[str],
    out_fields: Sequence[str],
    *,
    tol: float = 1e-3,
    relative: bool = True,
) -> Invariant:
    """Steady-state mass conservation: |sum(m_in) - sum(m_out)| <= tol."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        all_fields = tuple(in_fields) + tuple(out_fields)
        if not all(f in si for f in all_fields):
            return None
        m_in = sum(float(si[f]) for f in in_fields)
        m_out = sum(float(si[f]) for f in out_fields)
        diff = abs(m_in - m_out)
        denom = max(abs(m_in), abs(m_out), 1e-12)
        err = diff / denom if relative else diff
        if err > tol:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="INV_MASS_CONSERVATION",
                law_name="Conservation of Mass (Continuity Equation)",
                field_names=all_fields,
                expected=f"|sum(m_in) - sum(m_out)| {'/ max(|m|) ' if relative else ''}<= {tol:g}",
                observed=f"m_in={m_in:.6g}, m_out={m_out:.6g} (err={err:.4%})" if relative else f"diff={diff:.6g}",
                residual=err,
                remediation_hint=f"Balance mass flow rates so sum({list(in_fields)}) == sum({list(out_fields)}).",
            )
        return None

    return Invariant(name="mass_conservation", check_fn=_check)


def energy_conservation(
    q_in_field: str,
    q_out_field: str,
    delta_e_field: str | None = None,
    *,
    tol: float = 0.05,
    relative: bool = True,
) -> Invariant:
    """First Law of Thermodynamics: |Q_in - Q_out - dE| <= tol."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        required = [q_in_field, q_out_field] + ([delta_e_field] if delta_e_field else [])
        if not all(f in si for f in required):
            return None
        q_in = float(si[q_in_field])
        q_out = float(si[q_out_field])
        delta_e = float(si[delta_e_field]) if delta_e_field else 0.0
        residual = abs(q_in - q_out - delta_e)
        denom = max(abs(q_in), abs(q_out), 1e-12)
        err = residual / denom if relative else residual
        if err > tol:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="INV_ENERGY_CONSERVATION",
                law_name="First Law of Thermodynamics (Energy Balance)",
                field_names=tuple(required),
                expected=f"|Q_in - Q_out - dE| {'/ scale ' if relative else ''}<= {tol:g}",
                observed=f"Q_in={q_in:.6g}, Q_out={q_out:.6g}, dE={delta_e:.6g} (residual={residual:.6g})",
                residual=err,
                remediation_hint="Reconcile heat input, heat removal, and stored energy rate to satisfy Q_in - Q_out = dE.",
            )
        return None

    return Invariant(name="energy_conservation", check_fn=_check)


def static_force_equilibrium(
    applied_fields: Sequence[str],
    reaction_fields: Sequence[str],
    *,
    tol: float = 0.02,
    relative: bool = True,
) -> Invariant:
    """Newton's First Law (Static Equilibrium): |sum(F_applied) + sum(F_reaction)| <= tol."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        all_fields = tuple(applied_fields) + tuple(reaction_fields)
        if not all(f in si for f in all_fields):
            return None
        f_app = sum(float(si[f]) for f in applied_fields)
        f_react = sum(float(si[f]) for f in reaction_fields)
        net_force = abs(f_app + f_react)
        denom = max(abs(f_app), 1e-12)
        err = net_force / denom if relative else net_force
        if err > tol:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="INV_STATIC_EQUILIBRIUM",
                law_name="Static Force Equilibrium (Sum F = 0)",
                field_names=all_fields,
                expected=f"|sum(F_applied) + sum(F_reaction)| {'/ |F_applied| ' if relative else ''}<= {tol:g}",
                observed=f"F_applied={f_app:.6g}, F_reaction={f_react:.6g}, net={net_force:.6g}",
                residual=err,
                remediation_hint="Verify boundary condition constraints and load selection; reaction forces must balance applied loads.",
            )
        return None

    return Invariant(name="static_force_equilibrium", check_fn=_check)


def carnot_cop_limit(
    cop_field: str,
    t_cold_field: str,
    t_hot_field: str,
    *,
    mode: str = "cooling",
    safety_factor: float = 1.0,
) -> Invariant:
    """Second Law of Thermodynamics: Actual COP must be strictly below Carnot theoretical limit."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        fields = (cop_field, t_cold_field, t_hot_field)
        if not all(f in si for f in fields):
            return None
        cop = float(si[cop_field])
        t_cold = float(si[t_cold_field])
        t_hot = float(si[t_hot_field])
        if t_hot <= t_cold:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="INV_CARNOT_TEMP_INVERSION",
                law_name="Second Law of Thermodynamics (Thermal Reservoir Ordering)",
                field_names=(t_cold_field, t_hot_field),
                expected=f"{t_hot_field} > {t_cold_field} (in Kelvin)",
                observed=f"T_cold={t_cold:.2f} K, T_hot={t_hot:.2f} K",
                residual=abs(t_cold - t_hot),
                remediation_hint=f"Ensure hot reservoir '{t_hot_field}' is strictly hotter than '{t_cold_field}'.",
            )
        cop_carnot = (t_cold / (t_hot - t_cold)) if mode == "cooling" else (t_hot / (t_hot - t_cold))
        cop_limit = cop_carnot * safety_factor
        if cop >= cop_limit:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="INV_CARNOT_COP_EXCEEDED",
                law_name="Second Law of Thermodynamics (Carnot COP Limit)",
                field_names=fields,
                expected=f"{cop_field} < {cop_limit:.3f} (Carnot={cop_carnot:.3f}, factor={safety_factor:g})",
                observed=f"{cop_field}={cop:.3f} at T_cold={t_cold:.2f} K, T_hot={t_hot:.2f} K",
                residual=cop - cop_limit,
                remediation_hint=f"Reduce '{cop_field}' strictly below {cop_limit:.3f} to respect the Carnot bound.",
            )
        return None

    return Invariant(name="carnot_cop_limit", check_fn=_check)


def rigid_body_motion_guard(
    max_disp_field: str,
    char_length_field: str,
    *,
    max_ratio: float = 0.1,
) -> Invariant:
    """Detects unconstrained Rigid Body Motion (RBM) or mesh blow-up despite Exit Code 0."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        fields = (max_disp_field, char_length_field)
        if not all(f in si for f in fields):
            return None
        u_max = abs(float(si[max_disp_field]))
        length = abs(float(si[char_length_field]))
        if length <= 0.0:
            return None
        ratio = u_max / length
        if ratio > max_ratio:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="INV_RIGID_BODY_MOTION",
                law_name="Small-Strain Geometric Bound (Rigid Body Motion Guard)",
                field_names=fields,
                expected=f"|{max_disp_field}| / {char_length_field} <= {max_ratio:g}",
                observed=f"u_max/L = {ratio:.4g} ({u_max:.4g} / {length:.4g})",
                residual=ratio - max_ratio,
                remediation_hint=(
                    "Displacement exceeds small-strain limit. Check missing DOF boundary constraints "
                    "(UX/UY/UZ) causing Rigid Body Motion or mesh divergence despite Exit Code 0."
                ),
            )
        return None

    return Invariant(name="rigid_body_motion_guard", check_fn=_check)
