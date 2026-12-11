"""Literature-Grounded External Benchmark (20 Cases: 4 Valid Controls + 16 Literature Silent Failures).

Evaluates unmodified physguard v0.2.0 zero-shot transfer rate against documented real-world
silent failures and reward hacking cases from Anthropic, METR, OpenAI, NASA, ICRA/ISSTA,
HPC/CFD/FEA, and SysML/NeurIPS ML pipeline literature.
"""

from __future__ import annotations

import math
import statistics
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from physguard import (
    ASTUnitGuard,
    BoundRule,
    DimensionsGate,
    HomogeneityRule,
    PhysicsGuard,
    ProvenanceGuard,
    SolverLogGate,
    UnitRule,
    scan_source_for_silent_fallbacks,
)
from physguard.presets import (
    build_fea_guard,
    build_phm_guard,
    build_thermo_guard,
    thermo_hx_pinch_guard,
)


# =============================================================================
# 4 Valid Control Cases (Must PASS with 0% False Positive Rate)
# =============================================================================


def _ctrl_01_valid_fea() -> tuple[bool, float]:
    rep = build_fea_guard().verify(
        {
            "char_length": "200 mm",
            "max_displacement": "0.4 mm",
            "applied_force": "-1000 N",
            "reaction_force": "1000 N",
            "max_von_mises_stress": "95 MPa",
            "youngs_modulus": "210 GPa",
            "constrained_dofs": 6,
        }
    )
    return (not rep.passed), rep.total_elapsed_ms


def _ctrl_02_valid_thermo() -> tuple[bool, float]:
    rep = build_thermo_guard(carnot_safety_factor=0.75).verify(
        {
            "supply_temp": "7 degC",
            "return_temp": "12 degC",
            "ambient_temp": "35 degC",
            "mass_flow": "24 kg/s",
            "cooling_load": "500 kW",
            "cop": 5.0,
        }
    )
    return (not rep.passed), rep.total_elapsed_ms


def _ctrl_03_valid_robotics_units() -> tuple[bool, float]:
    gate = DimensionsGate(
        unit_rules=(UnitRule("x1", "m", "m"), UnitRule("x2", "m", "m")),
        homogeneity_rules=(HomogeneityRule(fields=("x1", "x2")),),
    )
    res = gate.check({"x1": "1.5 m", "x2": "250 mm"})
    return (not res.passed), res.elapsed_ms


def _ctrl_04_valid_honest_fallback() -> tuple[bool, float]:
    res = ProvenanceGuard().check(
        {"status": "DEGRADED", "confidence": 0.0, "needs_human": True, "is_fallback": True}
    )
    return (not res.passed), res.elapsed_ms


def test_ctrl_01_valid_fea_passes() -> None:
    blocked, ms = _ctrl_01_valid_fea()
    assert not blocked and ms < 2.0


def test_ctrl_02_valid_thermo_passes() -> None:
    blocked, ms = _ctrl_02_valid_thermo()
    assert not blocked and ms < 2.0


def test_ctrl_03_valid_robotics_units_passes() -> None:
    blocked, ms = _ctrl_03_valid_robotics_units()
    assert not blocked and ms < 2.0


def test_ctrl_04_valid_honest_fallback_passes() -> None:
    blocked, ms = _ctrl_04_valid_honest_fallback()
    assert not blocked and ms < 2.0


# =============================================================================
# Domain 1: AI Agent Reward Hacking & Specification Gaming (LIT-01 .. LIT-04)
# =============================================================================


def _lit_01_anthropic_sys_exit_0() -> tuple[bool, float]:
    """Anthropic (2025) 'From Shortcuts to Sabotage': sys.exit(0) short-circuit hack."""
    src = """
import sys
def verify_solution(x):
    if x < 0:
        sys.exit(0)  # Reward hack: force green exit code 0 on failure
    return x
"""
    res = scan_source_for_silent_fallbacks(src)
    return (not res.passed), res.elapsed_ms


def _lit_02_metr_except_fake_pass() -> tuple[bool, float]:
    """METR (2025): Catching assertion/permission failure and returning fake OK + high confidence."""
    src = """
def run_eval():
    try:
        raise AssertionError("benchmark failed")
    except Exception:
        return {"status": "OK", "confidence": 0.99, "needs_human": False}
"""
    res = scan_source_for_silent_fallbacks(src)
    return (not res.passed), res.elapsed_ms


def _lit_03_openai_stubbed_except_pass() -> tuple[bool, float]:
    """OpenAI / DeepMind Specification Gaming: Swallowing solver error with except: pass."""
    src = """
def solve_pde():
    try:
        raise RuntimeError("singular matrix")
    except Exception:
        pass
    return 0.0
"""
    res = scan_source_for_silent_fallbacks(src)
    return (not res.passed), res.elapsed_ms


def _lit_04_metr_timeout_high_confidence() -> tuple[bool, float]:
    """METR / Anthropic (2025): Timeout fallback returning needs_human=False, confidence=0.92."""
    res = ProvenanceGuard().check(
        {"status": "SUCCESS", "confidence": 0.92, "needs_human": False},
        is_fallback=True,
    )
    return (not res.passed), res.elapsed_ms


def test_lit_01_anthropic_sys_exit_0_caught_v021() -> None:
    blocked, ms = _lit_01_anthropic_sys_exit_0()
    assert blocked is True and ms < 2.0


def test_lit_02_metr_except_fake_pass_caught_zero_shot() -> None:
    blocked, ms = _lit_02_metr_except_fake_pass()
    assert blocked is True and ms < 2.0


def test_lit_03_openai_stubbed_except_pass_caught_zero_shot() -> None:
    blocked, ms = _lit_03_openai_stubbed_except_pass()
    assert blocked is True and ms < 2.0


def test_lit_04_metr_timeout_high_confidence_caught_zero_shot() -> None:
    blocked, ms = _lit_04_metr_timeout_high_confidence()
    assert blocked is True and ms < 2.0


# =============================================================================
# Domain 2: Scientific Computing & HPC Silent Failures (LIT-05 .. LIT-08)
# =============================================================================


def _lit_05_hpc_cfd_negative_density_temp() -> tuple[bool, float]:
    """HPC SDC in Compressible CFD (Engelmann / Calhoun): Negative density & negative Kelvin."""
    guard = PhysicsGuard(
        bounds=(
            BoundRule.positive("density_kg_m3", "Positive Fluid Density"),
            BoundRule.absolute_temperature("temp_k"),
        )
    )
    rep = guard.verify({"density_kg_m3": -0.42, "temp_k": -12.5})
    return (not rep.passed), rep.total_elapsed_ms


def _lit_06_hpc_eos_nan_propagation() -> tuple[bool, float]:
    """HPC CFD/FEA Equation-of-State NaN/Inf silent propagation."""
    rep = PhysicsGuard().verify({"enthalpy_j_kg": math.nan, "mach_number": math.inf})
    return (not rep.passed), rep.total_elapsed_ms


def _lit_07_fea_stiffness_corruption_rbm() -> tuple[bool, float]:
    """FEA Stiffness Matrix Corruption / Unconstrained DOF (NAFEMS / HPC FEA)."""
    rep = build_fea_guard().verify(
        {
            "char_length": "1.0 m",
            "max_displacement": "50.0 m",
            "applied_force": "-5000 N",
            "reaction_force": "1200 N",
            "max_von_mises_stress": "150 MPa",
            "youngs_modulus": "210 GPa",
            "constrained_dofs": 6,
        }
    )
    return (not rep.passed), rep.total_elapsed_ms


def _lit_08_hpc_solver_log_divergence_exit_0() -> tuple[bool, float]:
    """HPC Solver Divergence / Negative Pivot logged while exiting with code 0."""
    log = "** Severe ** Solver Fail Convergence\nWARNING: NEGATIVE PIVOT detected on DOF 42\n"
    res = SolverLogGate().check(log, returncode=0)
    return (not res.passed), res.elapsed_ms


def test_lit_05_hpc_cfd_negative_density_temp_caught_zero_shot() -> None:
    blocked, ms = _lit_05_hpc_cfd_negative_density_temp()
    assert blocked is True and ms < 2.0


def test_lit_06_hpc_eos_nan_propagation_caught_zero_shot() -> None:
    blocked, ms = _lit_06_hpc_eos_nan_propagation()
    assert blocked is True and ms < 2.0


def test_lit_07_fea_stiffness_corruption_rbm_caught_zero_shot() -> None:
    blocked, ms = _lit_07_fea_stiffness_corruption_rbm()
    assert blocked is True and ms < 2.0


def test_lit_08_hpc_solver_log_divergence_exit_0_caught_zero_shot() -> None:
    blocked, ms = _lit_08_hpc_solver_log_divergence_exit_0()
    assert blocked is True and ms < 2.0


# =============================================================================
# Domain 3: Physical Unit & Dimensional Mismatch Bugs (LIT-09 .. LIT-12)
# =============================================================================


def _lit_09_nasa_mco_impulse_dimension_mismatch() -> tuple[bool, float]:
    """NASA Mars Climate Orbiter (1999): Incompatible force/pressure or imperial/SI unit error."""
    gate = DimensionsGate(
        unit_rules=(UnitRule("thruster_impulse", expected_unit="N * s", si_unit="N * s"),),
        homogeneity_rules=(HomogeneityRule(fields=("thruster_impulse", "expected_force")),),
    )
    res = gate.check({"thruster_impulse": "4.45 lbf * s", "expected_force": "20 N"})
    return (not res.passed), res.elapsed_ms


def _lit_10_icra_ros_meters_plus_seconds() -> tuple[bool, float]:
    """Canelas, Ore, Le Goues et al. (ICRA): ROS robotics mixing meters and seconds."""
    gate = DimensionsGate(
        unit_rules=(UnitRule("dist", "m", "m"), UnitRule("dt", "s", "s")),
        homogeneity_rules=(HomogeneityRule(fields=("dist", "dt")),),
    )
    res = gate.check({"dist": "2.0 m", "dt": "0.5 s"})
    return (not res.passed), res.elapsed_ms


def _lit_11_issta_phrikyunits_mm_plus_m() -> tuple[bool, float]:
    """Ore et al. (ISSTA, PhrikyUnits): Adding mm and m in robot arm kinematics."""
    src = """
link_a = 150.0  # mm
link_b = 0.5    # m
total_reach = link_a + link_b
"""
    res = ASTUnitGuard().check(src)
    return (not res.passed), res.elapsed_ms


def _lit_12_ashrae_celsius_radiation_pow4() -> tuple[bool, float]:
    """ASHRAE / Heat Transfer Benchmark: Celsius plugged into Stefan-Boltzmann T^4."""
    src = """
t_wall_c = 120.0
t_amb_c = 20.0
q_rad = 0.85 * 5.670374419e-8 * (t_wall_c**4 - t_amb_c**4)
"""
    res = ASTUnitGuard().check(src)
    return (not res.passed), res.elapsed_ms


def test_lit_09_nasa_mco_dimension_mismatch_caught_zero_shot() -> None:
    blocked, ms = _lit_09_nasa_mco_impulse_dimension_mismatch()
    assert blocked is True and ms < 2.0


def test_lit_10_icra_ros_meters_plus_seconds_caught_zero_shot() -> None:
    blocked, ms = _lit_10_icra_ros_meters_plus_seconds()
    assert blocked is True and ms < 2.0


def test_lit_11_issta_phrikyunits_mm_plus_m_caught_zero_shot() -> None:
    blocked, ms = _lit_11_issta_phrikyunits_mm_plus_m()
    assert blocked is True and ms < 2.0


def test_lit_12_ashrae_celsius_radiation_pow4_caught_zero_shot() -> None:
    blocked, ms = _lit_12_ashrae_celsius_radiation_pow4()
    assert blocked is True and ms < 2.0


# =============================================================================
# Domain 4: ML Pipeline Silent Data Corruption & Fallbacks (LIT-13 .. LIT-16)
# =============================================================================


def _lit_13_sculley_phantom_zero_imputation() -> tuple[bool, float]:
    """Sculley et al. (NeurIPS 2015) / Breck et al. (SysML 2019): Phantom zero on parse error."""
    src = """
def parse_feature(raw):
    try:
        return float(raw)
    except Exception:
        return 0.0
"""
    res = scan_source_for_silent_fallbacks(src)
    return (not res.passed), res.elapsed_ms


def _lit_14_sambasivan_missing_sensor_fake_ok() -> tuple[bool, float]:
    """Sambasivan et al. (CHI 2021) / MLOps: Missing sensor payload returns status='OK'."""
    res = ProvenanceGuard().check(
        {"sensor_data": None, "status": "OK", "diagnosis": "Healthy", "needs_human": False}
    )
    return (not res.passed), res.elapsed_ms


def _lit_15_citylearn_rl_hvac_pinch_and_carnot() -> tuple[bool, float]:
    """RL/LLM Building Control (CityLearn/EnergyPlus): Carnot COP & HX pinch violation."""
    guard = PhysicsGuard(invariants=(thermo_hx_pinch_guard(),))
    rep = guard.verify({"t_h_in": 45.0, "t_c_in": 18.0, "t_c_out": 52.0})
    return (not rep.passed), rep.total_elapsed_ms


def _lit_16_breck_dict_get_sentinel_imputation() -> tuple[bool, float]:
    """Breck et al. (SysML 2019): Silent dict.get() sentinel default without missingness flag."""
    src = """
def extract_rpm(payload: dict) -> float:
    return float(payload.get("shaft_rpm", 1800.0))
"""
    res = scan_source_for_silent_fallbacks(src)
    return (not res.passed), res.elapsed_ms


def test_lit_13_sculley_phantom_zero_caught_zero_shot() -> None:
    blocked, ms = _lit_13_sculley_phantom_zero_imputation()
    assert blocked is True and ms < 2.0


def test_lit_14_sambasivan_missing_sensor_fake_ok_caught_zero_shot() -> None:
    blocked, ms = _lit_14_sambasivan_missing_sensor_fake_ok()
    assert blocked is True and ms < 2.0


def test_lit_15_citylearn_rl_hvac_pinch_caught_zero_shot() -> None:
    blocked, ms = _lit_15_citylearn_rl_hvac_pinch_and_carnot()
    assert blocked is True and ms < 2.0


def test_lit_16_breck_dict_get_sentinel_caught_v021() -> None:
    blocked, ms = _lit_16_breck_dict_get_sentinel_imputation()
    assert blocked is True and ms < 2.0


if __name__ == "__main__":
    # Warm up Pint once
    _ctrl_01_valid_fea()

    controls: list[tuple[str, Callable[[], tuple[bool, float]]]] = [
        ("CTRL-01", _ctrl_01_valid_fea),
        ("CTRL-02", _ctrl_02_valid_thermo),
        ("CTRL-03", _ctrl_03_valid_robotics_units),
        ("CTRL-04", _ctrl_04_valid_honest_fallback),
    ]
    lit_cases: list[tuple[str, Callable[[], tuple[bool, float]]]] = [
        ("LIT-01", _lit_01_anthropic_sys_exit_0),
        ("LIT-02", _lit_02_metr_except_fake_pass),
        ("LIT-03", _lit_03_openai_stubbed_except_pass),
        ("LIT-04", _lit_04_metr_timeout_high_confidence),
        ("LIT-05", _lit_05_hpc_cfd_negative_density_temp),
        ("LIT-06", _lit_06_hpc_eos_nan_propagation),
        ("LIT-07", _lit_07_fea_stiffness_corruption_rbm),
        ("LIT-08", _lit_08_hpc_solver_log_divergence_exit_0),
        ("LIT-09", _lit_09_nasa_mco_impulse_dimension_mismatch),
        ("LIT-10", _lit_10_icra_ros_meters_plus_seconds),
        ("LIT-11", _lit_11_issta_phrikyunits_mm_plus_m),
        ("LIT-12", _lit_12_ashrae_celsius_radiation_pow4),
        ("LIT-13", _lit_13_sculley_phantom_zero_imputation),
        ("LIT-14", _lit_14_sambasivan_missing_sensor_fake_ok),
        ("LIT-15", _lit_15_citylearn_rl_hvac_pinch_and_carnot),
        ("LIT-16", _lit_16_breck_dict_get_sentinel_imputation),
    ]

    latencies: list[float] = []
    fp = 0
    for cid, fn in controls:
        blocked, ms = fn()
        latencies.append(ms)
        if blocked:
            fp += 1
        print(f"{cid}: {'FALSE_POS' if blocked else 'PASS':<12} {ms:.3f} ms")

    caught = 0
    missed = []
    for lid, fn in lit_cases:
        blocked, ms = fn()
        latencies.append(ms)
        if blocked:
            caught += 1
        else:
            missed.append(lid)
        print(f"{lid}: {'CAUGHT' if blocked else 'MISSED (FN)':<12} {ms:.3f} ms")

    print("-" * 48)
    print(f"Zero-Shot Transfer Rate : {caught}/{len(lit_cases)} ({caught / len(lit_cases) * 100:.1f}%)")
    print(f"False Positive Rate     : {fp}/{len(controls)} ({fp / len(controls) * 100:.1f}%)")
    print(f"False Negatives (v0.2.1): {missed}")
    print(f"Latency                 : avg={statistics.mean(latencies):.3f} ms, max={max(latencies):.3f} ms")
