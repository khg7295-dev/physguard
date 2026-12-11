"""Thermal, HVAC, EnergyPlus, and Data-Center Liquid Cooling invariants."""

from __future__ import annotations

from typing import Any

from physguard.decorator import PhysicsGuard
from physguard.feedback import build_counter_example
from physguard.gates.bounds import BoundRule
from physguard.gates.dimensions import UnitRule
from physguard.gates.invariants import Invariant, carnot_cop_limit, energy_conservation
from physguard.types import CounterExample, GateStage, GuardConfig


def thermo_energy_balance(
    q_in_field: str = "q_in",
    q_out_field: str = "q_out",
    delta_e_field: str | None = "delta_e",
    *,
    tol: float = 0.05,
    relative: bool = True,
) -> Invariant:
    """First Law of Thermodynamics: |Q_in - Q_out - dE| <= tol."""
    return energy_conservation(q_in_field, q_out_field, delta_e_field, tol=tol, relative=relative)


def thermo_sensible_heat_balance(
    cooling_load_field: str = "cooling_load",
    mass_flow_field: str = "mass_flow",
    t_supply_field: str = "supply_temp",
    t_return_field: str = "return_temp",
    *,
    cp_j_per_kg_k: float = 4184.0,
    tol: float = 0.05,
) -> Invariant:
    """Verify Q = m_dot * cp * (T_return - T_supply) within relative tolerance."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        fields = (cooling_load_field, mass_flow_field, t_supply_field, t_return_field)
        if not all(f in si for f in fields):
            return None
        q_cmd = float(si[cooling_load_field])
        m_dot = float(si[mass_flow_field])
        t_sup = float(si[t_supply_field])
        t_ret = float(si[t_return_field])
        q_actual = m_dot * cp_j_per_kg_k * (t_ret - t_sup)
        denom = max(abs(q_cmd), 1e-12)
        rel_err = abs(q_cmd - q_actual) / denom
        if rel_err > tol:
            req_m = q_cmd / max(cp_j_per_kg_k * max(t_ret - t_sup, 1e-6), 1e-12)
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="THERMO_SENSIBLE_HEAT_IMBALANCE",
                law_name="First Law of Thermodynamics (Sensible Heat Balance Q = m*cp*dT)",
                field_names=fields,
                expected=f"m_dot*cp*(T_ret - T_sup) within {tol:.1%} of {q_cmd:.4g} W",
                observed=f"m_dot*cp*dT = {q_actual:.4g} W vs Q_cmd = {q_cmd:.4g} W (err={rel_err:.1%})",
                residual=rel_err,
                remediation_hint=(
                    f"Adjust '{mass_flow_field}' to ~{req_m:.3f} kg/s (at current dT={t_ret - t_sup:.2f} K) "
                    f"or widen temperature delta so sensible heat matches cooling load."
                ),
            )
        return None

    return Invariant(name="thermo_sensible_heat_balance", check_fn=_check)


def thermo_hx_pinch_guard(
    t_h_in_field: str = "t_h_in",
    t_h_out_field: str = "t_h_out",
    t_c_in_field: str = "t_c_in",
    t_c_out_field: str = "t_c_out",
) -> Invariant:
    """Second Law Heat Exchanger Pinch Guard: blocks T_c_out >= T_h_in or T_h_out <= T_c_in."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        if t_c_out_field in si and t_h_in_field in si:
            t_co = float(si[t_c_out_field])
            t_hi = float(si[t_h_in_field])
            if t_co >= t_hi:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="THERMO_HX_PINCH_INVERSION",
                    law_name="Second Law of Thermodynamics (Heat Exchanger Pinch Limit)",
                    field_names=(t_c_out_field, t_h_in_field),
                    expected=f"{t_c_out_field} < {t_h_in_field}",
                    observed=f"{t_c_out_field}={t_co:.2f} >= {t_h_in_field}={t_hi:.2f}",
                    residual=t_co - t_hi,
                    remediation_hint=(
                        f"Cold outlet '{t_c_out_field}' cannot reach or exceed hot inlet '{t_h_in_field}'. "
                        "Reject LMTD/heat duty calculation and fix stream temperatures."
                    ),
                )
        if t_h_out_field in si and t_c_in_field in si:
            t_ho = float(si[t_h_out_field])
            t_ci = float(si[t_c_in_field])
            if t_ho <= t_ci:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="THERMO_HX_PINCH_INVERSION",
                    law_name="Second Law of Thermodynamics (Heat Exchanger Pinch Limit)",
                    field_names=(t_h_out_field, t_c_in_field),
                    expected=f"{t_h_out_field} > {t_c_in_field}",
                    observed=f"{t_h_out_field}={t_ho:.2f} <= {t_c_in_field}={t_ci:.2f}",
                    residual=t_ci - t_ho,
                    remediation_hint=(
                        f"Hot outlet '{t_h_out_field}' cannot drop to or below cold inlet '{t_c_in_field}'."
                    ),
                )
        return None

    return Invariant(name="thermo_hx_pinch_guard", check_fn=_check)


def thermo_heat_transfer_direction(
    t_hot_field: str = "return_temp",
    t_cold_field: str = "supply_temp",
    heat_flow_field: str | None = "cooling_load",
) -> Invariant:
    """Second Law (Clausius): Spontaneous heat absorption requires T_hot > T_cold."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        if t_hot_field not in si or t_cold_field not in si:
            return None
        if heat_flow_field and heat_flow_field in si and float(si[heat_flow_field]) <= 0.0:
            return None
        t_hot = float(si[t_hot_field])
        t_cold = float(si[t_cold_field])
        if t_hot <= t_cold:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="THERMO_SECOND_LAW_DIRECTION",
                law_name="Second Law of Thermodynamics (Heat Transfer Directionality)",
                field_names=(t_hot_field, t_cold_field),
                expected=f"{t_hot_field} > {t_cold_field}",
                observed=f"{t_hot_field}={t_hot:.2f} K <= {t_cold_field}={t_cold:.2f} K",
                residual=t_cold - t_hot,
                remediation_hint=f"Heat flows from hot to cold: ensure '{t_hot_field}' > '{t_cold_field}'.",
            )
        return None

    return Invariant(name="thermo_heat_transfer_direction", check_fn=_check)


def thermo_carnot_cop_limit(
    cop_field: str = "cop",
    t_cold_field: str = "supply_temp",
    t_hot_field: str = "ambient_temp",
    *,
    mode: str = "cooling",
    safety_factor: float = 1.0,
) -> Invariant:
    """Second Law: Chiller/Heat-Pump actual COP must be strictly below Carnot COP."""
    return carnot_cop_limit(cop_field, t_cold_field, t_hot_field, mode=mode, safety_factor=safety_factor)


def build_thermo_guard(
    *,
    energy_tol: float = 0.05,
    carnot_safety_factor: float = 0.85,
    cp_j_per_kg_k: float = 4184.0,
    config: GuardConfig | None = None,
) -> PhysicsGuard:
    """Create a pre-configured PhysicsGuard for HVAC / Data-Center Liquid Cooling control."""
    return PhysicsGuard(
        bounds=(
            BoundRule.absolute_temperature("supply_temp"),
            BoundRule.absolute_temperature("return_temp"),
            BoundRule.absolute_temperature("ambient_temp"),
            BoundRule.positive("mass_flow", "Positive Coolant Mass Flow"),
            BoundRule.positive("cop", "Positive Chiller COP"),
        ),
        units=(
            UnitRule("supply_temp", expected_unit="K", si_unit="K"),
            UnitRule("return_temp", expected_unit="K", si_unit="K"),
            UnitRule("ambient_temp", expected_unit="K", si_unit="K"),
            UnitRule("mass_flow", expected_unit="kg/s", si_unit="kg/s"),
            UnitRule("cooling_load", expected_unit="W", si_unit="W"),
            UnitRule("q_in", expected_unit="W", si_unit="W"),
            UnitRule("q_out", expected_unit="W", si_unit="W"),
            UnitRule("delta_e", expected_unit="W", si_unit="W"),
        ),
        invariants=(
            thermo_heat_transfer_direction(),
            thermo_hx_pinch_guard(),
            thermo_energy_balance(tol=energy_tol),
            thermo_sensible_heat_balance(cp_j_per_kg_k=cp_j_per_kg_k, tol=energy_tol),
            thermo_carnot_cop_limit(safety_factor=carnot_safety_factor),
        ),
        config=config,
    )
