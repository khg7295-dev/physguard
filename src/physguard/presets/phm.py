"""Rotating Machinery PHM / Bearing Vibration Diagnostics invariants."""

from __future__ import annotations

import math
from typing import Any

from physguard.decorator import PhysicsGuard
from physguard.feedback import build_counter_example
from physguard.gates.bounds import BoundRule
from physguard.gates.dimensions import UnitRule
from physguard.gates.invariants import Invariant
from physguard.types import CounterExample, GateStage, GuardConfig


def phm_nyquist_limit(
    fault_freq_field: str = "fault_freq_hz",
    sampling_freq_field: str = "sampling_freq_hz",
) -> Invariant:
    """Nyquist-Shannon Sampling Theorem: Observed defect frequency must be strictly < fs / 2."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        if fault_freq_field not in si or sampling_freq_field not in si:
            return None
        f_fault = float(si[fault_freq_field])
        f_s = float(si[sampling_freq_field])
        nyquist = f_s / 2.0
        if f_fault >= nyquist:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="PHM_NYQUIST_VIOLATION",
                law_name="Nyquist-Shannon Sampling Limit (f_fault < f_s / 2)",
                field_names=(fault_freq_field, sampling_freq_field),
                expected=f"{fault_freq_field} < {nyquist:.4g} Hz (f_s/2)",
                observed=f"{fault_freq_field} = {f_fault:.4g} Hz at f_s = {f_s:.4g} Hz",
                residual=f_fault - nyquist,
                remediation_hint=(
                    f"Cannot detect {f_fault:.4g} Hz above Nyquist limit {nyquist:.4g} Hz. "
                    "Check aliasing, harmonic mislabeling, or increase sensor sampling rate."
                ),
            )
        return None

    return Invariant(name="phm_nyquist_limit", check_fn=_check)


def phm_bearing_frequency_bounds(
    fault_type_field: str = "fault_type",
    fault_freq_field: str = "fault_freq_hz",
    shaft_freq_field: str = "shaft_freq_hz",
    num_balls_field: str = "num_balls",
    *,
    ball_diameter_field: str = "ball_diameter",
    pitch_diameter_field: str = "pitch_diameter",
    contact_angle_deg_field: str = "contact_angle_deg",
    slip_tol: float = 0.05,
) -> Invariant:
    """Validate bearing defect frequencies (BPFO, BPFI, BSF, FTF) against kinematic upper bounds & geometry."""

    def _check(si: dict[str, Any], raw: dict[str, Any]) -> CounterExample | None:
        required = (fault_type_field, fault_freq_field, shaft_freq_field, num_balls_field)
        if not all(f in si for f in required):
            return None

        fault_type = str(raw[fault_type_field]).strip().upper()
        f_obs = float(si[fault_freq_field])
        f_r = float(si[shaft_freq_field])
        n_b = float(si[num_balls_field])

        if f_r <= 0.0 or n_b < 3.0:
            return None

        half_nb_fr = 0.5 * n_b * f_r

        # 1. Universal geometric upper/lower bounds (independent of Bd/Pd)
        if fault_type == "BPFO" and f_obs >= half_nb_fr:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="PHM_BPFO_UPPER_BOUND",
                law_name="Bearing Kinematic Bound (BPFO < N_b * f_r / 2)",
                field_names=(fault_type_field, fault_freq_field, num_balls_field, shaft_freq_field),
                expected=f"BPFO < {half_nb_fr:.3f} Hz (N_b*f_r/2)",
                observed=f"BPFO = {f_obs:.3f} Hz (N_b={n_b:g}, f_r={f_r:.3f} Hz)",
                residual=f_obs - half_nb_fr,
                remediation_hint=(
                    f"BPFO is strictly less than N_b*f_r/2 = {half_nb_fr:.3f} Hz. "
                    "A peak above this bound is likely BPFI (inner race) or a 2x harmonic, not 1x BPFO."
                ),
            )

        if fault_type == "BPFI" and (f_obs <= half_nb_fr or f_obs >= n_b * f_r):
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="PHM_BPFI_BOUND",
                law_name="Bearing Kinematic Bound (N_b*f_r/2 < BPFI < N_b*f_r)",
                field_names=(fault_type_field, fault_freq_field, num_balls_field, shaft_freq_field),
                expected=f"{half_nb_fr:.3f} Hz < BPFI < {n_b * f_r:.3f} Hz",
                observed=f"BPFI = {f_obs:.3f} Hz",
                residual=abs(f_obs - half_nb_fr),
                remediation_hint=(
                    f"1x BPFI must lie strictly between {half_nb_fr:.3f} Hz and {n_b * f_r:.3f} Hz."
                ),
            )

        if fault_type == "FTF" and f_obs >= 0.5 * f_r:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="PHM_FTF_UPPER_BOUND",
                law_name="Bearing Cage Frequency Bound (FTF < 0.5 * f_r)",
                field_names=(fault_type_field, fault_freq_field, shaft_freq_field),
                expected=f"FTF < {0.5 * f_r:.3f} Hz",
                observed=f"FTF = {f_obs:.3f} Hz",
                residual=f_obs - 0.5 * f_r,
                remediation_hint=f"Cage fundamental train frequency (FTF) is always < 0.5 * f_r ({0.5 * f_r:.3f} Hz).",
            )

        # 2. Exact kinematic formula check when bearing geometry (Bd, Pd) is supplied
        if ball_diameter_field in si and pitch_diameter_field in si:
            b_d = float(si[ball_diameter_field])
            p_d = float(si[pitch_diameter_field])
            if b_d <= 0.0 or p_d <= 0.0 or b_d >= p_d:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="PHM_BEARING_GEOMETRY_INVALID",
                    law_name="Bearing Geometric Validity (0 < B_d < P_d)",
                    field_names=(ball_diameter_field, pitch_diameter_field),
                    expected="0 < ball_diameter < pitch_diameter",
                    observed=f"B_d={b_d:.4g}, P_d={p_d:.4g}",
                    remediation_hint="Ball diameter must be strictly positive and smaller than pitch diameter.",
                )

            phi = math.radians(float(si.get(contact_angle_deg_field, 0.0)))
            ratio = (b_d / p_d) * math.cos(phi)
            expected_map = {
                "BPFO": half_nb_fr * (1.0 - ratio),
                "BPFI": half_nb_fr * (1.0 + ratio),
                "FTF": 0.5 * f_r * (1.0 - ratio),
                "BSF": (p_d / (2.0 * b_d)) * f_r * (1.0 - ratio * ratio),
            }
            if fault_type in expected_map:
                f_theory = expected_map[fault_type]
                rel_err = abs(f_obs - f_theory) / max(f_theory, 1e-12)
                if rel_err > slip_tol:
                    closest_label = min(expected_map, key=lambda k: abs(f_obs - expected_map[k]))
                    closest_freq = expected_map[closest_label]
                    return build_counter_example(
                        gate=GateStage.INVARIANTS,
                        code="PHM_BEARING_FREQ_MISMATCH",
                        law_name="Bearing Kinematic Frequency Consistency",
                        field_names=(fault_type_field, fault_freq_field),
                        expected=f"{fault_type} = {f_theory:.2f} Hz (+/-{slip_tol:.0%})",
                        observed=f"{f_obs:.2f} Hz labeled as {fault_type} (err={rel_err:.1%})",
                        residual=rel_err,
                        remediation_hint=(
                            f"Observed {f_obs:.2f} Hz does not match {fault_type} ({f_theory:.2f} Hz); "
                            f"closest kinematic match is {closest_label} ({closest_freq:.2f} Hz)."
                        ),
                    )
        return None

    return Invariant(name="phm_bearing_frequency_bounds", check_fn=_check)


def build_phm_guard(
    *,
    slip_tol: float = 0.05,
    config: GuardConfig | None = None,
) -> PhysicsGuard:
    """Create a pre-configured PhysicsGuard for rotating-machinery PHM diagnostics."""
    return PhysicsGuard(
        bounds=(
            BoundRule.positive("sampling_freq_hz", "Positive Sampling Frequency"),
            BoundRule.positive("fault_freq_hz", "Positive Fault Frequency"),
            BoundRule.positive("shaft_freq_hz", "Positive Shaft Rotation Frequency"),
            BoundRule(
                field="num_balls",
                min_value=3.0,
                law_name="Minimum Bearing Rolling Elements (N_b >= 3)",
                code="PHM_MIN_BALLS",
            ),
        ),
        units=(
            UnitRule("sampling_freq_hz", expected_unit="Hz", si_unit="Hz"),
            UnitRule("fault_freq_hz", expected_unit="Hz", si_unit="Hz"),
            UnitRule("shaft_freq_hz", expected_unit="Hz", si_unit="Hz"),
            UnitRule("ball_diameter", expected_unit="m", si_unit="m"),
            UnitRule("pitch_diameter", expected_unit="m", si_unit="m"),
        ),
        invariants=(
            phm_nyquist_limit(),
            phm_bearing_frequency_bounds(slip_tol=slip_tol),
        ),
        config=config,
    )
