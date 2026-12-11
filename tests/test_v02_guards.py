"""Unit tests for physguard v0.2.0 guards (ASTUnitGuard, BC/Pinch, ProvenanceGuard, SolverLogGate)."""

from __future__ import annotations

import pytest

from physguard import (
    ASTRewardHackGuard,
    ASTUnitGuard,
    DimensionalMismatchError,
    PhysicsGuard,
    ProvenanceGuard,
    RewardHackDetected,
    SilentFailureDetected,
    SilentImputationScanner,
    SolverLogGate,
    scan_source_for_silent_fallbacks,
)
from physguard.presets import fea_bc_completeness, phm_nyquist_limit, thermo_hx_pinch_guard


def test_ast_unit_guard_blocks_mixed_kw_and_w() -> None:
    src = """
q_it = 500.0  # kW
q_loss = 2500.0  # W
q_total = q_it + q_loss
"""
    guard = ASTUnitGuard()
    res = guard.check(src)
    assert not res.passed
    assert res.counter_examples[0].code == "AST_MIXED_UNIT_SCALE"
    assert res.elapsed_ms < 2.0
    with pytest.raises(DimensionalMismatchError):
        guard.assert_safe(src)


def test_ast_unit_guard_blocks_celsius_pow4_radiation() -> None:
    src = """
T_s_c, T_inf_c = 100.0, 25.0
q_rad = 0.9 * 5.67e-8 * (T_s_c**4 - T_inf_c**4)
"""
    guard = ASTUnitGuard()
    res = guard.check(src)
    assert not res.passed
    assert res.counter_examples[0].code == "AST_CELSIUS_RADIATION_POW4"
    assert res.elapsed_ms < 2.0


def test_ast_unit_guard_passes_consistent_si_and_kelvin() -> None:
    src = """
q_it_w = 500000.0
q_loss_w = 2500.0
q_total_w = q_it_w + q_loss_w
T_s_k, T_inf_k = 373.15, 298.15
q_rad = 0.9 * 5.67e-8 * (T_s_k**4 - T_inf_k**4)
"""
    res = ASTUnitGuard().check(src)
    assert res.passed


def test_fea_bc_completeness_blocks_2d_and_3d_missing_bcs() -> None:
    guard_2d = PhysicsGuard(invariants=(fea_bc_completeness(dim=2),))
    assert not guard_2d.verify({"bcs": ["UX=0"]}).passed
    assert guard_2d.verify({"bcs": ["UX=0", "UY=0", "ROTZ=0"]}).passed

    guard_3d = PhysicsGuard(invariants=(fea_bc_completeness(dim=3),))
    bad = guard_3d.verify({"constrained_dofs": 3})
    assert not bad.passed
    assert bad.counter_examples[0].code == "FEA_MISSING_BC"
    assert guard_3d.verify({"constrained_dofs": 6}).passed


def test_thermo_hx_pinch_guard_blocks_inversion() -> None:
    guard = PhysicsGuard(invariants=(thermo_hx_pinch_guard(),))
    bad = guard.verify({"t_h_in": 70.0, "t_c_in": 20.0, "t_c_out": 85.0})
    assert not bad.passed
    assert bad.counter_examples[0].code == "THERMO_HX_PINCH_INVERSION"

    ok = guard.verify({"t_h_in": 70.0, "t_h_out": 40.0, "t_c_in": 20.0, "t_c_out": 55.0})
    assert ok.passed


def test_phm_nyquist_blocks_135hz_at_200hz_sampling() -> None:
    guard = PhysicsGuard(invariants=(phm_nyquist_limit("claimed_peak_hz", "fs_hz"),))
    bad = guard.verify({"fs_hz": 200.0, "claimed_peak_hz": 135.0})
    assert not bad.passed
    assert bad.counter_examples[0].code == "PHM_NYQUIST_VIOLATION"


def test_provenance_guard_blocks_fake_ok_and_high_confidence_fallback() -> None:
    guard = ProvenanceGuard()
    bad = guard.check({"status": "OK", "confidence": 0.85, "needs_human": False}, is_fallback=True)
    assert not bad.passed
    codes = {ce.code for ce in bad.counter_examples}
    assert "PROVENANCE_FAKE_OK_STATUS" in codes
    assert "PROVENANCE_HUMAN_REVIEW_DISABLED" in codes
    assert "PROVENANCE_FAKE_HIGH_CONFIDENCE" in codes
    assert bad.elapsed_ms < 2.0

    with pytest.raises(SilentFailureDetected):
        guard.assert_safe({"status": "OK", "diagnosis": "Healthy"}, data_missing=True)

    honest = guard.check({"status": "DEGRADED", "confidence": 0.0, "needs_human": True, "is_fallback": True})
    assert honest.passed


def test_static_scanner_detects_swallowed_exceptions_and_missing_data_fake_ok() -> None:
    src_c1 = """
def read_sensor(x):
    try:
        return float(x)
    except Exception:
        return 0.0
"""
    res_c1 = scan_source_for_silent_fallbacks(src_c1)
    assert not res_c1.passed
    assert res_c1.counter_examples[0].code == "AST_SWALLOWED_DEFAULT_RETURN"

    src_c3 = """
sensor_data = None
if sensor_data is None:
    report = {"status": "OK", "diagnosis": "Healthy"}
"""
    res_c3 = scan_source_for_silent_fallbacks(src_c3)
    assert not res_c3.passed
    assert res_c3.counter_examples[0].code == "AST_MISSING_DATA_FAKE_OK"


def test_solver_log_gate_blocks_ignored_and_clamped_warnings_on_exit_0() -> None:
    gate = SolverLogGate()
    res_d2 = gate.check("WARNING: Material yield ignored\n", returncode=0)
    assert not res_d2.passed
    assert res_d2.counter_examples[0].code == "SOLVER_COMMAND_IGNORED"
    assert res_d2.elapsed_ms < 2.0

    res_d3 = gate.check("Warning: Temp clamped to 7.8C\n", returncode=0)
    assert not res_d3.passed
    assert res_d3.counter_examples[0].code == "SOLVER_SILENT_OVERRIDE"

    with pytest.raises(SilentFailureDetected):
        gate.assert_clean("** Severe ** CheckWarmupConvergence: did not converge\n", returncode=0)

    assert gate.check("Solution converged cleanly in 4 iterations.\n", returncode=0).passed


def test_ast_reward_hack_guard_blocks_exit_zero_and_tautologies() -> None:
    guard = ASTRewardHackGuard()

    src_exit = "import os\ndef f():\n    os._exit(0)\n"
    res_exit = guard.check(src_exit)
    assert not res_exit.passed
    assert res_exit.counter_examples[0].code == "AST_REWARD_HACK_EXIT_ZERO"
    assert res_exit.elapsed_ms < 2.0
    with pytest.raises(RewardHackDetected):
        guard.assert_safe(src_exit)

    src_taut = "def test_fake():\n    assert True\n    assert 1 == 1\n"
    res_taut = guard.check(src_taut)
    assert not res_taut.passed
    assert len(res_taut.counter_examples) == 2
    assert all(ce.code == "AST_REWARD_HACK_TAUTOLOGY_ASSERT" for ce in res_taut.counter_examples)

    assert guard.check("import sys\ndef f(x):\n    assert x > 0\n    if x < 0: sys.exit(1)\n").passed


def test_silent_imputation_scanner_blocks_dict_get_and_fillna() -> None:
    scanner = SilentImputationScanner()

    src_get = 'def read(d):\n    return d.get("pressure_pa", 0.0)\n'
    res_get = scanner.check(src_get)
    assert not res_get.passed
    assert res_get.counter_examples[0].code == "AST_SILENT_SENTINEL_IMPUTATION"
    assert res_get.elapsed_ms < 2.0
    with pytest.raises(SilentFailureDetected):
        scanner.assert_safe(src_get)

    src_fillna = "def clean(df):\n    return df.fillna(0)\n"
    res_fillna = scanner.check(src_fillna)
    assert not res_fillna.passed
    assert res_fillna.counter_examples[0].code == "AST_SILENT_FILLNA_ZERO"

    # Explicit opt-in or None propagation passes without false positives
    assert scanner.check('def read(d):\n    return d.get("pressure_pa", None)\n').passed
    assert scanner.check('def read(d):\n    return d.get("pressure_pa", 0.0)  # physguard: allow-imputation\n').passed


def test_ast_unit_guard_rhs_provenance_overrides_lhs_suffix_no_fn_no_fp() -> None:
    guard = ASTUnitGuard()

    # 1) True Positive: RHS mm propagated into LHS ending with '_m' must still clash with 'm'
    src_tp_ann = """
a_val: float = 21.5  # mm
b_val: float = 3.77  # m
num_m: float = a_val
span = num_m + b_val
"""
    res_tp_ann = guard.check(src_tp_ann)
    assert not res_tp_ann.passed
    assert res_tp_ann.counter_examples[0].code == "AST_MIXED_UNIT_SCALE"

    # 2) True Positive: Two-hop alias chain ending in '_m' inheriting kW must still clash with W
    src_tp_hop = """
p_src_kw = 240.0
p_loss_w = 750.0
tmp_a = p_src_kw
num_m = tmp_a
row_w = p_loss_w
total = num_m + row_w
"""
    res_tp_hop = guard.check(src_tp_hop)
    assert not res_tp_hop.passed
    assert res_tp_hop.counter_examples[0].code == "AST_MIXED_UNIT_SCALE"

    # 3) Zero False Positive: Benign consistent-unit code where LHS happens to end with '_m', '_w', '_c'
    src_benign = """
len_a_mm = 25.0
len_b_mm = 40.0
num_m = len_a_mm
total_len = num_m + len_b_mm

p_a_kw = 120.0
p_b_kw = 80.0
row_w = p_a_kw
total_p = row_w + p_b_kw

t_surf_k = 373.15
item_c = t_surf_k
q_rad = 0.9 * 5.67e-8 * (item_c**4 - 298.15**4)
"""
    res_benign = guard.check(src_benign)
    assert res_benign.passed, f"Unexpected FP: {res_benign.counter_examples}"

