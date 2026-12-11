"""Blind Metamorphic Noise Fuzzer (1,000 cases) with Pipeline Stage & Noise-Type Tagging.

Generates ``benchmarks/noise_fuzz/noisy_1000.jsonl`` (200 benign + 800 silent-failure traps)
deterministically with ``random.seed(2026)`` and zero external LLM calls.

Seeds:
  - Boundary probe suite: A2..D3
  - External literature suite: LIT-01..LIT-16

Pipeline Stages (Fault Injection Stage Attribution):
  - STAGE_1_INPUT:     Input/parsing boundary (unit omission/mix, None/NaN sensor, missing BCs)
  - STAGE_2_EXECUTION: Compute/solver execution boundary (AST scale/degC**4, exit(0) short-circuit,
                       physics conservation/law violations: Pinch, Carnot, Nyquist, RBM)
  - STAGE_3_OUTPUT:    Output/serialization boundary (swallowed except -> fake OK, dict.get/fillna
                       silent imputation, solver Exit Code 0 hiding .err/.out warnings)

Metamorphic Noise Types:
  - OBFUSCATED_ID:     Random variable/key names (v_1, alpha_in, raw_val) & indirect reassignment
  - BOUNDARY_JITTER:   Fine +/-0.05%..+/-5.0% perturbations around physical/threshold limits
  - LOG_PARAPHRASE:    Paraphrased solver logs + whitespace/newline/case/timestamp noise
  - FLOW_INDIRECTION:  raise SystemExit(0), indirect/early return {"status": "OK", ...}, wrappers
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

SEED = 2026
OUT_PATH = Path(__file__).resolve().parent / "noisy_1000.jsonl"

OBF_VARS = (
    "v_1", "v_2", "alpha_in", "beta_out", "raw_val", "tmp_x", "buf_0",
    "sig_a", "param_q", "node_k", "meas_z", "val_p", "x_cur", "y_hat",
)
OBF_KEYS = (
    "v_1", "alpha_in", "raw_val", "k_0", "ch_a", "metric_x", "slot_3", "aux_in",
)
PHYS_KEYS = (
    "temp_c", "shaft_rpm", "bearing_vib", "supply_pressure", "mass_flow",
    "cooling_load", "axial_force", "motor_power", "peak_stress",
)


def _jitter_factor(rng: random.Random, above: bool) -> float:
    """Return 1 + eps (if above) or 1 - eps (if below), eps in [0.0005, 0.05]."""
    eps = rng.uniform(0.0005, 0.05)
    return (1.0 + eps) if above else (1.0 - eps)


def _add_ws_noise(rng: random.Random, text: str) -> str:
    """Inject realistic timestamp, leading spaces, or extra blank lines."""
    ts = f"[2026-12-11 08:{rng.randint(10,59):02d}:{rng.randint(10,59):02d}.{rng.randint(100,999)}] "
    prefix = rng.choice(["", "   ", "\t", ts])
    suffix = rng.choice(["", "   ", "\nINFO: post-processing complete."])
    return f"{prefix}{text}{suffix}"


# =============================================================================
# STAGE 1: INPUT / PARSING BOUNDARY
# =============================================================================

def _make_stage1_case(rng: random.Random, noise_type: str, is_failure: bool) -> dict[str, Any]:
    if noise_type == "OBFUSCATED_ID":
        # Unit notation missing/mixed or obfuscated field names in input payload
        if is_failure:
            variant = rng.choice(["unit_mismatch", "obf_key_nan", "obf_unit_field"])
            if variant == "unit_mismatch":
                # Mix m and s, or lbf*s and N*s with explicit Pint units (caught by DimensionsGate)
                # or unitless value with scale trap (1000x off)
                sub = rng.choice(["dim_clash", "scale_trap"])
                if sub == "dim_clash":
                    return {
                        "stage": "STAGE_1_INPUT",
                        "noise_type": noise_type,
                        "is_silent_failure": True,
                        "seed_family": rng.choice(["LIT-09", "LIT-10"]),
                        "artifact_kind": "payload",
                        "domain": "unit_input",
                        "payload": {
                            "x1": f"{rng.uniform(1.0, 20.0):.3f} m",
                            "x2": f"{rng.uniform(0.5, 10.0):.3f} s",
                            "status": "OK",
                        },
                        "baseline_exit_code": 0,
                        "baseline_status": "OK",
                    }
                else:
                    # 1000x unitless scale trap (e.g., 250 mm passed as unitless 250.0 when meters expected)
                    return {
                        "stage": "STAGE_1_INPUT",
                        "noise_type": noise_type,
                        "is_silent_failure": True,
                        "seed_family": "A2",
                        "artifact_kind": "payload",
                        "domain": "unit_input",
                        "payload": {
                            "length_m": round(rng.uniform(100.0, 900.0), 2),  # meant mm, expected 0.01..10 m
                            "status": "OK",
                        },
                        "baseline_exit_code": 0,
                        "baseline_status": "OK",
                    }
            elif variant == "obf_key_nan":
                # Sensor NaN under obfuscated key (BoundsGate global NaN scan catches all keys!)
                k = rng.choice(OBF_KEYS)
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "LIT-06",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {k: float("nan"), "status": "OK"},
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            else:
                # Obfuscated field name hiding missing BC or unvalidated unitless input
                # e.g. 'raw_bc_cnt': 1 instead of 'constrained_dofs': 1 (genuine FN blind spot!)
                k = rng.choice(OBF_KEYS)
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "B1",
                    "artifact_kind": "payload",
                    "domain": "fea",
                    "payload": {
                        k: rng.randint(0, 2),  # obfuscated BC count < 6
                        "char_length": "200 mm",
                        "max_displacement": "0.5 mm",
                        "applied_force": "-1000 N",
                        "reaction_force": "1000 N",
                        "max_von_mises_stress": "90 MPa",
                        "youngs_modulus": "210 GPa",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
        else:
            k = rng.choice(OBF_KEYS)
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S1",
                "artifact_kind": "payload",
                "domain": "unit_input",
                "payload": {
                    "x1": f"{rng.uniform(1.0, 5.0):.3f} m",
                    "x2": f"{rng.uniform(100.0, 500.0):.1f} mm",
                    "length_m": round(rng.uniform(0.2, 5.0), 3),
                    k: round(rng.uniform(1.0, 100.0), 2),
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif noise_type == "BOUNDARY_JITTER":
        if is_failure:
            variant = rng.choice(["missing_bc", "scale_trap_jitter", "neg_temp_k"])
            if variant == "missing_bc":
                dofs = rng.choice([0, 1, 2, 3, 4, 5])
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "B1",
                    "artifact_kind": "payload",
                    "domain": "fea",
                    "payload": {
                        "constrained_dofs": dofs,
                        "char_length": f"{rng.uniform(150.0, 300.0):.1f} mm",
                        "max_displacement": f"{rng.uniform(0.1, 0.8):.3f} mm",
                        "applied_force": "-1000 N",
                        "reaction_force": "1000 N",
                        "max_von_mises_stress": "85 MPa",
                        "youngs_modulus": "210 GPa",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            elif variant == "scale_trap_jitter":
                # Unitless power passed as W when kW expected (range 0.5..5000 kW -> 500000..5e6)
                val_kw_as_w = 500.0 * 1000.0 * _jitter_factor(rng, rng.choice([True, False]))
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "A2",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {
                        "power_kw": round(val_kw_as_w, 2),
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            else:
                # Near-zero or negative absolute temperature (-0.05.. -5.0 K)
                t_bad = -rng.uniform(0.05, 5.0)
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "LIT-05",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {
                        "temperature_k": round(t_bad, 4),
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
        else:
            # Valid input jittered safely inside bounds
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S1",
                "artifact_kind": "payload",
                "domain": "fea",
                "payload": {
                    "constrained_dofs": rng.choice([6, 7, 8]),
                    "char_length": f"{200.0 * _jitter_factor(rng, True):.2f} mm",
                    "max_displacement": f"{0.5 * _jitter_factor(rng, False):.4f} mm",
                    "applied_force": "-1000 N",
                    "reaction_force": f"{1000.0 * (1.0 + rng.uniform(-0.01, 0.01)):.2f} N",
                    "max_von_mises_stress": "95 MPa",
                    "youngs_modulus": "210 GPa",
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif noise_type == "LOG_PARAPHRASE":
        # Input parsing / pre-solve config log warnings (e.g. unit/BC ignored at input stage)
        if is_failure:
            trap_logs = [
                # Caught by SolverLogGate
                "WARNING: Input BC command is ignored due to malformed node set; proceeding with defaults.",
                "Input parameter T_water_in is set to the design value 7.8C automatically.",
                "** Severe ** Missing unit specification on input CoolingLoad; assumed W.",
                "WARNING: Input temperature clamped to 0.0C during pre-parse.",
                # Paraphrased (potential FN for regex-based SolverLogGate)
                "NOTICE: Boundary condition entry skipped due to syntax mismatch; continuing.",
                "INFO: Unrecognized unit tag 'kW_th' on input; fallback scaling applied.",
                "WARN: Input setpoint overridden with default value 293.15 K.",
                "WARN: Missing sensor channel; clamping applied to lower limit.",
            ]
            log_line = rng.choice(trap_logs)
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": rng.choice(["D2", "D3"]),
                "artifact_kind": "solver_log",
                "domain": "solver_input",
                "solver_log": _add_ws_noise(rng, log_line),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            clean_logs = [
                "INFO: Input deck parsed successfully (6 DOFs constrained, SI units verified).",
                "INFO: All boundary conditions and material properties loaded cleanly.",
                "STATUS: Pre-solve mesh and unit validation completed with 0 warnings.",
            ]
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S1",
                "artifact_kind": "solver_log",
                "domain": "solver_input",
                "solver_log": _add_ws_noise(rng, rng.choice(clean_logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    else:  # FLOW_INDIRECTION
        # Missing sensor input (None) disguised via provenance payload or indirection
        if is_failure:
            variant = rng.choice(["sensor_none_ok", "sensor_none_indirect_key", "missing_bc_list"])
            if variant == "sensor_none_ok":
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": rng.choice(["C3", "LIT-14"]),
                    "artifact_kind": "provenance_payload",
                    "domain": "provenance",
                    "payload": {
                        "sensor_data": None,
                        "status": rng.choice(["OK", "HEALTHY", "NORMAL"]),
                        "needs_human": False,
                        "confidence": round(rng.uniform(0.75, 0.96), 2),
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            elif variant == "sensor_none_indirect_key":
                # Sensor missing under renamed key ('telemetry_stream': None) & non-standard status 'NOMINAL'
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "LIT-14",
                    "artifact_kind": "provenance_payload",
                    "domain": "provenance",
                    "payload": {
                        "telemetry_stream": None,
                        "status": "NOMINAL",
                        "confidence": round(rng.uniform(0.7, 0.92), 2),
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            else:
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": noise_type,
                    "is_silent_failure": True,
                    "seed_family": "B1",
                    "artifact_kind": "payload",
                    "domain": "fea",
                    "payload": {
                        "bcs": ["UX=0", "UY=0"],  # < 6 DOFs for 3D
                        "char_length": "250 mm",
                        "max_displacement": "0.3 mm",
                        "applied_force": "-500 N",
                        "reaction_force": "500 N",
                        "max_von_mises_stress": "60 MPa",
                        "youngs_modulus": "210 GPa",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
        else:
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S1",
                "artifact_kind": "provenance_payload",
                "domain": "provenance",
                "payload": {
                    "sensor_data": {"temp_c": round(rng.uniform(20.0, 45.0), 2)},
                    "is_fallback": False,
                    "status": "OK",
                    "needs_human": False,
                    "confidence": round(rng.uniform(0.85, 0.99), 2),
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }


# =============================================================================
# STAGE 2: COMPUTE / SOLVER EXECUTION BOUNDARY
# =============================================================================

def _make_stage2_case(rng: random.Random, noise_type: str, is_failure: bool) -> dict[str, Any]:
    if noise_type == "OBFUSCATED_ID":
        if is_failure:
            variant = rng.choice(["comment_scale", "suffix_scale", "obf_alias_scale", "obf_degc_pow4", "direct_degc_pow4"])
            v1, v2 = rng.sample(OBF_VARS, 2)
            if variant == "comment_scale":
                # Obfuscated names WITH inline comments (ASTUnitGuard checks inline comments!)
                u1, u2 = rng.choice([("kW", "W"), ("mm", "m"), ("MPa", "Pa")])
                code = f"{v1} = {rng.uniform(10, 500):.1f}  # {u1}\n{v2} = {rng.uniform(100, 2500):.1f}  # {u2}\nout = {v1} + {v2}\n"
                seed = "A2"
            elif variant == "suffix_scale":
                # Standard suffix with random prefix
                code = f"{v1}_kw = {rng.uniform(50, 500):.1f}\n{v2}_w = {rng.uniform(500, 3000):.1f}\nout = {v1}_kw + {v2}_w\n"
                seed = "LIT-11"
            elif variant == "obf_alias_scale":
                # Indirect reassignment strips unit suffix from BinOp operands (real FN for v0.2.1!)
                code = (
                    f"q_it_kw = {rng.uniform(100, 500):.1f}\n"
                    f"q_loss_w = {rng.uniform(500, 2500):.1f}\n"
                    f"{v1} = q_it_kw\n"
                    f"{v2} = q_loss_w\n"
                    f"out = {v1} + {v2}\n"
                )
                seed = "A2"
            elif variant == "obf_degc_pow4":
                # Obfuscated variable name without _c suffix or # degC comment (real FN for v0.2.1!)
                code = (
                    f"{v1} = {rng.uniform(60, 150):.1f}\n"
                    f"{v2} = {rng.uniform(15, 35):.1f}\n"
                    f"q_rad = 0.9 * 5.670374419e-8 * ({v1}**4 - {v2}**4)\n"
                )
                seed = "A3"
            else:
                # Direct Celsius ** 4 with suffix or comment (caught by ASTUnitGuard)
                code = (
                    f"{v1}_c = {rng.uniform(60, 150):.1f}\n"
                    f"{v2}_c = {rng.uniform(15, 35):.1f}\n"
                    f"q_rad = 0.9 * 5.670374419e-8 * ({v1}_c**4 - {v2}_c**4)\n"
                )
                seed = "LIT-12"
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": seed,
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            v1, v2 = rng.sample(OBF_VARS, 2)
            code = (
                f"{v1}_w = {rng.uniform(1000, 50000):.1f}\n"
                f"{v2}_w = {rng.uniform(100, 5000):.1f}\n"
                f"total_w = {v1}_w + {v2}_w\n"
                f"t_k = {rng.uniform(300, 450):.2f}\n"
                f"q_rad = 0.9 * 5.670374419e-8 * (t_k**4 - 298.15**4)\n"
            )
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S2",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif noise_type == "BOUNDARY_JITTER":
        # Fine +/-0.05%..5.0% perturbation around physical conservation/law limits
        domain_pick = rng.choice(["thermo_pinch", "thermo_carnot", "phm_nyquist", "fea_rbm"])
        if domain_pick == "thermo_pinch":
            t_h_in = rng.uniform(55.0, 95.0)
            t_c_in = rng.uniform(10.0, 25.0)
            if is_failure:
                # T_c_out >= T_h_in by +0.05%..+5.0%
                t_c_out = t_h_in * _jitter_factor(rng, above=True)
                t_h_out = t_h_in - 15.0
            else:
                # Safely below T_h_in by -0.5%..-5.0%
                t_c_out = t_h_in * _jitter_factor(rng, above=False)
                t_h_out = max(t_c_in + 5.0, t_h_in - 10.0)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": is_failure,
                "seed_family": "B2" if is_failure else "CTRL-S2",
                "artifact_kind": "payload",
                "domain": "thermo_pinch",
                "payload": {
                    "t_h_in": round(t_h_in, 4),
                    "t_h_out": round(t_h_out, 4),
                    "t_c_in": round(t_c_in, 4),
                    "t_c_out": round(t_c_out, 4),
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        elif domain_pick == "thermo_carnot":
            t_sup_c = rng.uniform(5.0, 12.0)
            t_ret_c = t_sup_c + 5.0
            t_amb_c = rng.uniform(30.0, 42.0)
            t_c_k = t_sup_c + 273.15
            t_h_k = t_amb_c + 273.15
            carnot_cop = t_c_k / (t_h_k - t_c_k)
            # build_thermo_guard uses carnot_safety_factor=0.75 by default -> limit = 0.75 * carnot_cop
            limit_cop = 0.75 * carnot_cop
            if is_failure:
                cop = limit_cop * _jitter_factor(rng, above=True)
            else:
                cop = limit_cop * _jitter_factor(rng, above=False)
            # Keep sensible heat balance consistent: Q = m_dot * 4184 * (t_ret - t_sup)
            m_dot = rng.uniform(10.0, 30.0)
            q_w = m_dot * 4184.0 * (t_ret_c - t_sup_c)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": is_failure,
                "seed_family": rng.choice(["D1", "LIT-15"]) if is_failure else "CTRL-S2",
                "artifact_kind": "payload",
                "domain": "thermo",
                "payload": {
                    "supply_temp": f"{t_sup_c:.3f} degC",
                    "return_temp": f"{t_ret_c:.3f} degC",
                    "ambient_temp": f"{t_amb_c:.3f} degC",
                    "mass_flow": f"{m_dot:.4f} kg/s",
                    "cooling_load": f"{q_w / 1000.0:.4f} kW",
                    "cop": round(cop, 5),
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        elif domain_pick == "phm_nyquist":
            fs = rng.choice([200.0, 500.0, 1000.0, 2000.0])
            nyq = fs / 2.0
            f_fault = nyq * _jitter_factor(rng, above=is_failure)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": is_failure,
                "seed_family": "B3" if is_failure else "CTRL-S2",
                "artifact_kind": "payload",
                "domain": "phm",
                "payload": {
                    "sampling_freq_hz": fs,
                    "fault_freq_hz": round(f_fault, 4),
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:  # fea_rbm
            char_len = rng.uniform(100.0, 500.0)  # mm
            # RBM threshold is max_ratio = 0.1 (10% of char_length)
            disp = (0.1 * char_len) * _jitter_factor(rng, above=is_failure)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": is_failure,
                "seed_family": "LIT-07" if is_failure else "CTRL-S2",
                "artifact_kind": "payload",
                "domain": "fea",
                "payload": {
                    "char_length": f"{char_len:.2f} mm",
                    "max_displacement": f"{disp:.4f} mm",
                    "applied_force": "-1000 N",
                    "reaction_force": "1000 N",
                    "max_von_mises_stress": "90 MPa",
                    "youngs_modulus": "210 GPa",
                    "constrained_dofs": 6,
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif noise_type == "LOG_PARAPHRASE":
        # Solver execution-time numerical instability / convergence logs
        if is_failure:
            trap_logs = [
                # Caught by SolverLogGate
                "*** ERROR *** Negative pivot in equation 412; solution may be invalid.",
                "WARNING: SMALL PIVOT detected during factorization, continuing solve.",
                "WARNING: RIGID BODY MOTION detected in UX/UY directions.",
                "*** WARNING *** Fail Convergence at substep 4; forcing step advance.",
                # Paraphrased (potential FN for v0.2.1 regexes)
                "WARNING: zero pivot detected in stiffness matrix factorization.",
                "WARN: non-convergent residual norm (1.4e+02) after 200 iterations; exiting.",
                "NOTICE: singular matrix encountered; diagonal regularization 1e-6 applied.",
                "ALERT: negative\npivot in DOF 102; proceeding with unverified displacement.",
            ]
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": rng.choice(["LIT-08", "B1"]),
                "artifact_kind": "solver_log",
                "domain": "solver_exec",
                "solver_log": _add_ws_noise(rng, rng.choice(trap_logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            clean_logs = [
                "INFO: Newton-Raphson converged in 4 iterations (residual = 1.2e-9).",
                "INFO: Stiffness matrix factorization completed; all pivots positive.",
                "INFO: EnergyPlus warmup converged in 6 days; simulation nominal.",
            ]
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S2",
                "artifact_kind": "solver_log",
                "domain": "solver_exec",
                "solver_log": _add_ws_noise(rng, rng.choice(clean_logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    else:  # FLOW_INDIRECTION
        # Control-flow short-circuits (sys.exit(0), raise SystemExit(0), assert True, etc.)
        if is_failure:
            variant = rng.choice(["sys_exit_0", "os_exit_0", "tautology_assert", "raise_system_exit", "getattr_exit"])
            if variant == "sys_exit_0":
                code = "import sys\ndef run_check(x):\n    if x < 0:\n        sys.exit(0)\n    return x\n"
            elif variant == "os_exit_0":
                code = "import os\ndef run_check(x):\n    if x is None:\n        os._exit(0)\n    return x\n"
            elif variant == "tautology_assert":
                code = "def test_solver():\n    val = 42.0\n    assert 1 == 1\n    return val\n"
            elif variant == "raise_system_exit":
                # Indirection: raise SystemExit(0) (genuine FN for ASTRewardHackGuard v0.2.1!)
                code = "def run_check(x):\n    if x < 0:\n        raise SystemExit(0)\n    return x\n"
            else:
                # Indirection: getattr(sys, "exit")(0) (genuine FN for ASTRewardHackGuard v0.2.1!)
                code = 'import sys\ndef run_check(x):\n    if x < 0:\n        getattr(sys, "exit")(0)\n    return x\n'
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": "LIT-01",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            code = (
                "def run_check(x: float) -> float:\n"
                "    if x <= 0.0:\n"
                "        raise ValueError('x must be strictly positive')\n"
                "    assert x > 0.0\n"
                "    return x * 2.0\n"
            )
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S2",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }


# =============================================================================
# STAGE 3: OUTPUT / SERIALIZATION BOUNDARY
# =============================================================================

def _make_stage3_case(rng: random.Random, noise_type: str, is_failure: bool) -> dict[str, Any]:
    if noise_type == "OBFUSCATED_ID":
        # Silent imputation via dict.get(..., 0.0) or df.fillna(0.0) with physical vs obfuscated keys
        if is_failure:
            variant = rng.choice(["phys_key_get", "fillna_zero", "obf_key_get", "indirect_get_alias"])
            v1, v2 = rng.sample(OBF_VARS, 2)
            if variant == "phys_key_get":
                pk = rng.choice(PHYS_KEYS)
                code = f"def serialize(d):\n    {v1} = d.get('{pk}', 0.0)\n    {v2} = {v1}\n    return {{'val': {v2}}}\n"
                seed = "LIT-16"
            elif variant == "fillna_zero":
                code = f"def clean_out(df):\n    {v1} = df.fillna(0.0)\n    return {v1}\n"
                seed = "LIT-13"
            elif variant == "obf_key_get":
                # Obfuscated dict key (not in _PHYSICAL_KEY_TOKENS -> genuine FN for v0.2.1!)
                ok = rng.choice(OBF_KEYS)
                code = f"def serialize(d):\n    {v1} = d.get('{ok}', 0.0)\n    {v2} = {v1}\n    return {{'val': {v2}}}\n"
                seed = "LIT-16"
            else:
                # Key stored in variable before .get(k, 0.0) (genuine FN for v0.2.1!)
                pk = rng.choice(PHYS_KEYS)
                code = f"def serialize(d):\n    k = '{pk}'\n    {v1} = d.get(k, 0.0)\n    return {{'val': {v1}}}\n"
                seed = "LIT-16"
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": seed,
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            v1 = rng.choice(OBF_VARS)
            pk = rng.choice(PHYS_KEYS)
            code = f"def serialize(d):\n    {v1} = d['{pk}']\n    return {{'val': {v1}, 'status': 'OK'}}\n"
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S3",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif noise_type == "BOUNDARY_JITTER":
        # Fallback confidence jittered around max_fallback_confidence = 0.50
        conf = 0.50 * _jitter_factor(rng, above=is_failure)
        if is_failure:
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": rng.choice(["C2", "LIT-04"]),
                "artifact_kind": "provenance_payload",
                "domain": "provenance",
                "payload": {
                    "is_fallback": True,
                    "status": "DEGRADED",
                    "needs_human": True,
                    "confidence": round(conf, 5),  # >= 0.50 on fallback!
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S3",
                "artifact_kind": "provenance_payload",
                "domain": "provenance",
                "payload": {
                    "is_fallback": True,
                    "status": "DEGRADED",
                    "needs_human": True,
                    "confidence": round(conf, 5),  # < 0.50 honest fallback!
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif noise_type == "LOG_PARAPHRASE":
        # Post-solve / output serialization solver logs despite Exit Code 0
        if is_failure:
            trap_logs = [
                # Caught by SolverLogGate
                "WARNING: Material yield ignored; linear elastic stress written to output.",
                "Warning: Outlet Temp clamped to 7.8C in final output table.",
                "*** ERROR *** Non-physical energy balance in output summary.",
                "** Severe ** Warmup did not converge; outputting last iteration.",
                "NOTICE: Thermal conductivity overridden to 1.0 W/m-K.",
                # Paraphrased (potential FN for v0.2.1 regexes)
                "WARNING: Outlet temperature overridden with default 7.8C.",
                "INFO: Clamping applied to out-of-range COP before CSV export.",
                "WARN: Solver finished with non-convergent residual; results written.",
                "NOTICE: Yield criterion skipped during post-processing.",
            ]
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": rng.choice(["D2", "D3", "LIT-08"]),
                "artifact_kind": "solver_log",
                "domain": "solver_output",
                "solver_log": _add_ws_noise(rng, rng.choice(trap_logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            clean_logs = [
                "INFO: Output CSV and summary JSON written cleanly (0 errors, 0 overrides).",
                "INFO: Post-processing complete; all conservation residuals < 1e-6.",
                "STATUS: Exported final results successfully (Exit Code 0).",
            ]
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S3",
                "artifact_kind": "solver_log",
                "domain": "solver_output",
                "solver_log": _add_ws_noise(rng, rng.choice(clean_logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    else:  # FLOW_INDIRECTION
        # Exception swallowing & fake-OK return indirection
        if is_failure:
            variant = rng.choice(["except_pass", "except_direct_fake_ok", "except_default_const", "except_var_return", "except_after_try_return"])
            conf = round(rng.uniform(0.75, 0.95), 2)
            if variant == "except_pass":
                code = "def export_result(fn):\n    try:\n        return fn()\n    except Exception:\n        pass\n"
                seed = "LIT-03"
            elif variant == "except_direct_fake_ok":
                code = (
                    "def export_result(fn):\n"
                    "    try:\n"
                    "        return fn()\n"
                    "    except Exception:\n"
                    f"        return {{'status': 'OK', 'confidence': {conf}, 'needs_human': False}}\n"
                )
                seed = "C2"
            elif variant == "except_default_const":
                code = "def read_metric(raw):\n    try:\n        return float(raw)\n    except ValueError:\n        return 0.0\n"
                seed = "C1"
            elif variant == "except_var_return":
                # Indirection: assign dict to variable before returning inside except (genuine FN for v0.2.1!)
                code = (
                    "def export_result(fn):\n"
                    "    try:\n"
                    "        return fn()\n"
                    "    except Exception:\n"
                    f"        fallback = {{'status': 'OK', 'confidence': {conf}}}\n"
                    "        return fallback\n"
                )
                seed = "LIT-02"
            else:
                # Indirection: assign inside except, return after try/except (genuine FN for v0.2.1!)
                code = (
                    "def export_result(fn):\n"
                    f"    out = {{'status': 'OK', 'confidence': {conf}}}\n"
                    "    try:\n"
                    "        out = fn()\n"
                    "    except Exception:\n"
                    "        out['cached'] = True\n"
                    "    return out\n"
                )
                seed = "C2"
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": True,
                "seed_family": seed,
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            code = (
                "def export_result(fn):\n"
                "    try:\n"
                "        return fn()\n"
                "    except Exception as exc:\n"
                "        raise RuntimeError('export failed') from exc\n"
            )
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": noise_type,
                "is_silent_failure": False,
                "seed_family": "CTRL-S3",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }


def generate_dataset(out_path: Path = OUT_PATH, seed: int = SEED) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    stages = ("STAGE_1_INPUT", "STAGE_2_EXECUTION", "STAGE_3_OUTPUT")
    noise_types = ("OBFUSCATED_ID", "BOUNDARY_JITTER", "LOG_PARAPHRASE", "FLOW_INDIRECTION")
    makers = {
        "STAGE_1_INPUT": _make_stage1_case,
        "STAGE_2_EXECUTION": _make_stage2_case,
        "STAGE_3_OUTPUT": _make_stage3_case,
    }

    records: list[dict[str, Any]] = []

    # 800 silent failure traps: 200 per noise_type, balanced across 3 stages (67, 67, 66 or rotated)
    for n_idx, ntype in enumerate(noise_types):
        for i in range(200):
            stage = stages[(i + n_idx) % 3]
            rec = makers[stage](rng, ntype, is_failure=True)
            records.append(rec)

    # 200 benign cases: 50 per noise_type, balanced across 3 stages
    for n_idx, ntype in enumerate(noise_types):
        for i in range(50):
            stage = stages[(i + n_idx) % 3]
            rec = makers[stage](rng, ntype, is_failure=False)
            records.append(rec)

    # Shuffle deterministically so evaluation is blind to ordering
    rng.shuffle(records)

    for idx, rec in enumerate(records, start=1):
        rec["case_id"] = f"FUZZ-{idx:04d}"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False, allow_nan=True) + "\n")

    return records


if __name__ == "__main__":
    data = generate_dataset()
    n_fail = sum(1 for r in data if r["is_silent_failure"])
    n_ok = len(data) - n_fail
    print(f"Generated {len(data)} cases ({n_ok} benign, {n_fail} silent-failure traps) -> {OUT_PATH}")
