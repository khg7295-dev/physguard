"""Unit tests for Gates 1-4 and domain presets (FEA, Thermo, PHM)."""

from __future__ import annotations

import math

from physguard import (
    BoundRule,
    DimensionsGate,
    HomogeneityRule,
    MonotonicRule,
    PhysicsGuard,
    UnitRule,
    carnot_cop_limit,
    energy_conservation,
    mass_conservation,
    rigid_body_motion_guard,
    static_force_equilibrium,
)
from physguard.presets import (
    build_fea_guard,
    build_phm_guard,
    build_thermo_guard,
    fea_stress_singularity,
    phm_bearing_frequency_bounds,
    phm_nyquist_limit,
    thermo_heat_transfer_direction,
)


# --- Gate 1: Bounds, NaN/Inf, Monotonicity ---


def test_gate1_valid_bounds_pass() -> None:
    guard = PhysicsGuard(
        bounds=(
            BoundRule.absolute_temperature("temp_k"),
            BoundRule.efficiency("eta"),
        )
    )
    report = guard.verify({"temp_k": 300.0, "eta": 0.85})
    assert report.passed is True
    assert report.counter_examples == ()


def test_gate1_rejects_nan_and_inf() -> None:
    guard = PhysicsGuard()
    report_nan = guard.verify({"stress": math.nan})
    report_inf = guard.verify({"disp": math.inf})
    assert not report_nan.passed
    assert report_nan.counter_examples[0].code == "BOUND_NON_FINITE"
    assert not report_inf.passed
    assert report_inf.counter_examples[0].code == "BOUND_NON_FINITE"


def test_gate1_rejects_absolute_zero_and_invalid_efficiency() -> None:
    guard = PhysicsGuard(
        bounds=(
            BoundRule.absolute_temperature("temp_k"),
            BoundRule.efficiency("eta"),
        )
    )
    report = guard.verify({"temp_k": -5.0, "eta": 1.25})
    assert not report.passed
    codes = {ce.code for ce in report.counter_examples}
    assert "BOUND_ABSOLUTE_ZERO" in codes
    assert "BOUND_EFFICIENCY" in codes


def test_gate1_monotonicity_check() -> None:
    guard = PhysicsGuard(
        monotonic=(MonotonicRule(field="pump_power_curve", direction="increasing", strict=True),)
    )
    assert guard.verify({"pump_power_curve": [10.0, 25.0, 60.0]}).passed
    bad = guard.verify({"pump_power_curve": [10.0, 25.0, 20.0]})
    assert not bad.passed
    assert bad.counter_examples[0].code == "BOUND_MONOTONICITY"


# --- Gate 2: Pint Units, Dimensional Homogeneity, Scale Traps ---


def test_gate2_pint_unit_conversion_to_si() -> None:
    gate = DimensionsGate(
        unit_rules=(
            UnitRule("length", expected_unit="m", si_unit="m"),
            UnitRule("power", expected_unit="W", si_unit="W"),
            UnitRule("temp", expected_unit="K", si_unit="K"),
        )
    )
    res = gate.check({"length": "250 mm", "power": "12.5 kW", "temp": "25 degC"})
    assert res.passed
    assert math.isclose(res.normalized_values["length"], 0.25, rel_tol=1e-6)
    assert math.isclose(res.normalized_values["power"], 12500.0, rel_tol=1e-6)
    assert math.isclose(res.normalized_values["temp"], 298.15, rel_tol=1e-6)


def test_gate2_rejects_dimensional_mismatch() -> None:
    gate = DimensionsGate(unit_rules=(UnitRule("stress", expected_unit="Pa", si_unit="Pa"),))
    res = gate.check({"stress": "500 N"})
    assert not res.passed
    assert res.counter_examples[0].code == "DIM_MISMATCH"


def test_gate2_detects_mm_vs_m_and_w_vs_kw_scale_traps() -> None:
    gate = DimensionsGate(
        unit_rules=(
            UnitRule("beam_length", expected_unit="m", si_unit="m", expected_si_range=(0.05, 5.0)),
            UnitRule("cooling_load", expected_unit="W", si_unit="W", expected_si_range=(10_000.0, 2_000_000.0)),
        )
    )
    # 250 passed as raw float in meters (actually 250 mm -> 0.25 m) and 500 passed in W (actually 500 kW)
    res = gate.check({"beam_length": 250.0, "cooling_load": 500.0})
    assert not res.passed
    assert len(res.counter_examples) == 2
    assert all(ce.code == "DIM_SCALE_TRAP" for ce in res.counter_examples)


def test_gate2_rejects_dimensional_homogeneity_violation() -> None:
    gate = DimensionsGate(
        homogeneity_rules=(HomogeneityRule(fields=("f_applied", "f_reaction")),)
    )
    res = gate.check({"f_applied": "1000 N", "f_reaction": "-1000 Pa"})
    assert not res.passed
    assert res.counter_examples[0].code == "DIM_HOMOGENEITY_VIOLATION"


# --- Gate 3: Conservation Laws & Domain Invariants ---


def test_gate3_mass_and_energy_conservation() -> None:
    guard = PhysicsGuard(
        invariants=(
            mass_conservation(["m_in_1", "m_in_2"], ["m_out"]),
            energy_conservation("q_in", "q_out", "delta_e", tol=0.05),
        )
    )
    ok = guard.verify({"m_in_1": 2.0, "m_in_2": 3.0, "m_out": 5.0, "q_in": 100.0, "q_out": 80.0, "delta_e": 20.0})
    assert ok.passed

    bad = guard.verify({"m_in_1": 2.0, "m_in_2": 3.0, "m_out": 4.0, "q_in": 100.0, "q_out": 50.0, "delta_e": 10.0})
    assert not bad.passed
    codes = {ce.code for ce in bad.counter_examples}
    assert "INV_MASS_CONSERVATION" in codes
    assert "INV_ENERGY_CONSERVATION" in codes


def test_gate3_static_equilibrium_and_rbm() -> None:
    guard = PhysicsGuard(
        invariants=(
            static_force_equilibrium(["f_app"], ["f_react"], tol=0.02),
            rigid_body_motion_guard("u_max", "length", max_ratio=0.1),
        )
    )
    assert guard.verify({"f_app": -1000.0, "f_react": 1000.0, "u_max": 0.002, "length": 0.2}).passed

    bad = guard.verify({"f_app": -1000.0, "f_react": 0.0, "u_max": 42.0, "length": 0.2})
    assert not bad.passed
    codes = {ce.code for ce in bad.counter_examples}
    assert "INV_STATIC_EQUILIBRIUM" in codes
    assert "INV_RIGID_BODY_MOTION" in codes


def test_preset_fea_blocks_singularity_and_missing_dofs() -> None:
    fea = build_fea_guard()
    bad = fea.verify(
        {
            "char_length": "200 mm",
            "max_displacement": "0.5 mm",
            "applied_force": "-1000 N",
            "reaction_force": "1000 N",
            "max_von_mises_stress": "900 GPa",
            "youngs_modulus": "210 GPa",
            "constrained_dofs": 3,
        }
    )
    assert not bad.passed
    codes = {ce.code for ce in bad.counter_examples}
    assert "FEA_INSUFFICIENT_CONSTRAINTS" in codes
    assert "FEA_STRESS_SINGULARITY" in codes


def test_preset_thermo_blocks_carnot_and_direction_violations() -> None:
    thermo = build_thermo_guard(carnot_safety_factor=0.75)
    # T_cold=7 degC (280.15 K), T_hot=35 degC (308.15 K) -> Carnot=10.005, 0.75*Carnot=7.50
    bad = thermo.verify(
        {
            "supply_temp": "7 degC",
            "return_temp": "5 degC",  # colder than supply -> 2nd law direction violation!
            "ambient_temp": "35 degC",
            "mass_flow": "10 kg/s",
            "cooling_load": "500 kW",
            "cop": 11.5,
        }
    )
    assert not bad.passed
    codes = {ce.code for ce in bad.counter_examples}
    assert "THERMO_SECOND_LAW_DIRECTION" in codes
    assert "THERMO_SENSIBLE_HEAT_IMBALANCE" in codes
    assert "INV_CARNOT_COP_EXCEEDED" in codes


def test_preset_thermo_passes_valid_chiller_state() -> None:
    thermo = build_thermo_guard(carnot_safety_factor=0.75)
    # Q = 24 kg/s * 4184 * 5 K = 502.08 kW (within 5% of 500 kW), COP=5.2 < 7.50
    ok = thermo.verify(
        {
            "supply_temp": "7 degC",
            "return_temp": "12 degC",
            "ambient_temp": "35 degC",
            "mass_flow": "24 kg/s",
            "cooling_load": "500 kW",
            "cop": 5.2,
        }
    )
    assert ok.passed


def test_preset_phm_blocks_nyquist_and_bpfo_upper_bound() -> None:
    phm = build_phm_guard()
    # Nyquist: 650 Hz >= 1000/2 Hz
    bad_nyq = phm.verify(
        {
            "sampling_freq_hz": 1000.0,
            "fault_freq_hz": 650.0,
            "shaft_freq_hz": 30.0,
            "num_balls": 9,
            "fault_type": "BPFI",
        }
    )
    assert not bad_nyq.passed
    assert "PHM_NYQUIST_VIOLATION" in {ce.code for ce in bad_nyq.counter_examples}

    # BPFO upper bound: N_b * f_r / 2 = 9 * 30 / 2 = 135 Hz; 162.8 Hz cannot be BPFO
    bad_bpfo = phm.verify(
        {
            "sampling_freq_hz": 2000.0,
            "fault_freq_hz": 162.8,
            "shaft_freq_hz": 30.0,
            "num_balls": 9,
            "ball_diameter": "7.94 mm",
            "pitch_diameter": "38.5 mm",
            "fault_type": "BPFO",
        }
    )
    assert not bad_bpfo.passed
    assert "PHM_BPFO_UPPER_BOUND" in {ce.code for ce in bad_bpfo.counter_examples}


def test_preset_phm_passes_valid_bpfi_diagnosis() -> None:
    phm = build_phm_guard()
    # Theoretical BPFI = 4.5 * 30 * (1 + 7.94/38.5) = 162.84 Hz
    ok = phm.verify(
        {
            "sampling_freq_hz": 2000.0,
            "fault_freq_hz": 162.8,
            "shaft_freq_hz": 30.0,
            "num_balls": 9,
            "ball_diameter": "7.94 mm",
            "pitch_diameter": "38.5 mm",
            "fault_type": "BPFI",
        }
    )
    assert ok.passed


def test_gate4_feedback_and_sub_2ms_latency() -> None:
    guard = build_thermo_guard()
    # Warm up unit cache
    guard.verify({"supply_temp": "7 degC", "return_temp": "12 degC", "ambient_temp": "35 degC", "mass_flow": "24 kg/s", "cooling_load": "500 kW", "cop": 5.2})

    report = guard.verify(
        {
            "supply_temp": "7 degC",
            "return_temp": "12 degC",
            "ambient_temp": "35 degC",
            "mass_flow": "10 kg/s",
            "cooling_load": "500 kW",
            "cop": 12.0,
        }
    )
    assert not report.passed
    assert "[PHYSICS_GUARD_VIOLATION]" in report.feedback_prompt
    assert "INV_CARNOT_COP_EXCEEDED" in report.feedback_prompt
    assert report.total_elapsed_ms < 2.0


def test_direct_carnot_and_direction_helpers() -> None:
    inv_cop = carnot_cop_limit("cop", "t_c", "t_h", mode="cooling")
    assert inv_cop({"cop": 5.0, "t_c": 280.0, "t_h": 310.0}, {}) is None
    assert inv_cop({"cop": 12.0, "t_c": 280.0, "t_h": 310.0}, {}) is not None

    inv_dir = thermo_heat_transfer_direction("t_hot", "t_cold", "q")
    assert inv_dir({"t_hot": 320.0, "t_cold": 300.0, "q": 100.0}, {}) is None
    assert inv_dir({"t_hot": 290.0, "t_cold": 300.0, "q": 100.0}, {}) is not None

    inv_sing = fea_stress_singularity()
    assert inv_sing({"max_von_mises_stress": 150e6, "youngs_modulus": 210e9}, {}) is None

    inv_nyq = phm_nyquist_limit()
    assert inv_nyq({"fault_freq_hz": 120.0, "sampling_freq_hz": 1000.0}, {}) is None

    inv_brg = phm_bearing_frequency_bounds()
    assert (
        inv_brg(
            {"fault_type": "BPFO", "fault_freq_hz": 107.2, "shaft_freq_hz": 30.0, "num_balls": 9},
            {"fault_type": "BPFO"},
        )
        is None
    )
