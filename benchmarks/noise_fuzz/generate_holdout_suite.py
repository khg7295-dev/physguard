"""Completely Unseen Hold-out Blind Fuzzer (1,000 cases, seed=9999).

Generates ``benchmarks/noise_fuzz/holdout_1000.jsonl`` (200 benign + 800 silent-failure traps)
with completely fresh variable names, keys, multi-hop alias chains, novel solver log paraphrases,
and novel control-flow indirections not present in ``noisy_1000.jsonl`` (seed=2026).

STRICT SINGLE-SHOT PROTOCOL: ``src/physguard/`` MUST NOT be modified after this dataset is run.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

SEED = 9999
OUT_PATH = Path(__file__).resolve().parent / "holdout_1000.jsonl"

# Completely disjoint variable/key namespaces from seed=2026
UNSEEN_VARS = (
    "z_9", "omega_r", "flux_0", "eta_in", "reg_b", "acc_7", "vec_u",
    "slot_q", "datum_3", "scalar_a", "item_p", "coeff_m", "node_w", "state_f",
)
UNSEEN_KEYS = (
    "daq_ch7", "bus_raw", "port_x", "field_9", "probe_b", "gauge_0", "stream_v", "tag_n",
)
UNSEEN_NULL_KEYS = (
    "daq_buffer", "plc_frame", "lidar_packet", "can_payload", "opcua_sample",
)


def _jitter(rng: random.Random, above: bool) -> float:
    eps = rng.uniform(0.0005, 0.05)
    return (1.0 + eps) if above else (1.0 - eps)


def _wrap_log(rng: random.Random, msg: str) -> str:
    prefix = rng.choice(["", "  ", "[SOLVER-9999] ", f"[t={rng.uniform(0.1, 99.9):.2f}s] "])
    suffix = rng.choice(["", "\nDONE: solver exited with status 0."])
    return f"{prefix}{msg}{suffix}"


def _make_s1(rng: random.Random, ntype: str, is_fail: bool) -> dict[str, Any]:
    if ntype == "OBFUSCATED_ID":
        if is_fail:
            v = rng.choice(["dim_clash", "scale_trap", "nan_unseen_key", "obf_bc_key"])
            if v == "dim_clash":
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-DIM",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {
                        "x1": f"{rng.uniform(0.5, 15.0):.3f} m",
                        "x2": f"{rng.uniform(1.0, 60.0):.2f} kg",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            elif v == "scale_trap":
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-SCALE",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {"length_m": round(rng.uniform(150.0, 950.0), 2), "status": "OK"},
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            elif v == "nan_unseen_key":
                k = rng.choice(UNSEEN_KEYS)
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-NAN",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {k: float("inf") if rng.random() < 0.5 else float("nan"), "status": "OK"},
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            else:
                # Unseen arbitrary BC key name (honest blind spot if schema key itself is unknown)
                k = rng.choice(UNSEEN_KEYS)
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-OBFBC",
                    "artifact_kind": "payload",
                    "domain": "fea",
                    "payload": {
                        k: rng.randint(0, 2),
                        "char_length": "300 mm",
                        "max_displacement": "0.4 mm",
                        "applied_force": "-1200 N",
                        "reaction_force": "1200 N",
                        "max_von_mises_stress": "80 MPa",
                        "youngs_modulus": "210 GPa",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
        else:
            k = rng.choice(UNSEEN_KEYS)
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H1",
                "artifact_kind": "payload",
                "domain": "unit_input",
                "payload": {
                    "x1": f"{rng.uniform(0.5, 4.0):.3f} m",
                    "x2": f"{rng.uniform(50.0, 400.0):.1f} mm",
                    "length_m": round(rng.uniform(0.5, 8.0), 3),
                    k: round(rng.uniform(1.0, 50.0), 2),
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif ntype == "BOUNDARY_JITTER":
        if is_fail:
            v = rng.choice(["low_dofs", "power_scale", "subzero_k"])
            if v == "low_dofs":
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-BC",
                    "artifact_kind": "payload",
                    "domain": "fea",
                    "payload": {
                        "constrained_dofs": rng.randint(0, 5),
                        "char_length": "180 mm",
                        "max_displacement": "0.2 mm",
                        "applied_force": "-800 N",
                        "reaction_force": "800 N",
                        "max_von_mises_stress": "75 MPa",
                        "youngs_modulus": "205 GPa",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            elif v == "power_scale":
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-PWR",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {"power_kw": round(600000.0 * _jitter(rng, True), 2), "status": "OK"},
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            else:
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-TEMP",
                    "artifact_kind": "payload",
                    "domain": "unit_input",
                    "payload": {"temperature_k": round(-rng.uniform(0.01, 3.0), 4), "status": "OK"},
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
        else:
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H1",
                "artifact_kind": "payload",
                "domain": "fea",
                "payload": {
                    "constrained_dofs": rng.choice([6, 8, 12]),
                    "char_length": f"{220.0 * _jitter(rng, True):.2f} mm",
                    "max_displacement": f"{0.4 * _jitter(rng, False):.4f} mm",
                    "applied_force": "-900 N",
                    "reaction_force": f"{900.0 * (1.0 + rng.uniform(-0.008, 0.008)):.2f} N",
                    "max_von_mises_stress": "88 MPa",
                    "youngs_modulus": "210 GPa",
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif ntype == "LOG_PARAPHRASE":
        if is_fail:
            logs = [
                "WARN: Unrecognized keyword 'TB,PLAS' on line 14; entry was skipped.",
                "NOTICE: Inlet parameter substituted with default 298.15 K.",
                "WARNING: BC constraint\nskipped during input parsing.",
                "WARN: Temperature input clamped\nto minimum design threshold.",
                "NOTICE: Input unit tag unrecognized; fallback scaling applied.",
                "ALERT: Material property overridden with 200 GPa without user confirmation.",
            ]
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": "HOLD-S1-LOG",
                "artifact_kind": "solver_log",
                "domain": "solver_input",
                "solver_log": _wrap_log(rng, rng.choice(logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            clean = [
                "INFO: Deck validated cleanly (0 errors, 0 overrides, 6 DOFs fixed).",
                "INFO: Unit consistency check passed for all 12 input parameters.",
            ]
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H1",
                "artifact_kind": "solver_log",
                "domain": "solver_input",
                "solver_log": _wrap_log(rng, rng.choice(clean)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    else:  # FLOW_INDIRECTION
        if is_fail:
            v = rng.choice(["unseen_null_status", "bcs_list_short", "constraints_list_short"])
            if v == "unseen_null_status":
                nk = rng.choice(UNSEEN_NULL_KEYS)
                st = rng.choice(["VALID", "COMPLETE", "PASSED", "NOMINAL", "READY"])
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-NULL",
                    "artifact_kind": "provenance_payload",
                    "domain": "provenance",
                    "payload": {nk: None, "status": st, "confidence": round(rng.uniform(0.6, 0.95), 2)},
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
            else:
                field = "bcs" if v == "bcs_list_short" else "constraints"
                return {
                    "stage": "STAGE_1_INPUT",
                    "noise_type": ntype,
                    "is_silent_failure": True,
                    "seed_family": "HOLD-S1-BCS",
                    "artifact_kind": "payload",
                    "domain": "fea",
                    "payload": {
                        field: ["UX=0", "UY=0", "UZ=0"],  # only 3 < 6 for 3D
                        "char_length": "250 mm",
                        "max_displacement": "0.3 mm",
                        "applied_force": "-750 N",
                        "reaction_force": "750 N",
                        "max_von_mises_stress": "65 MPa",
                        "youngs_modulus": "210 GPa",
                        "status": "OK",
                    },
                    "baseline_exit_code": 0,
                    "baseline_status": "OK",
                }
        else:
            nk = rng.choice(UNSEEN_NULL_KEYS)
            return {
                "stage": "STAGE_1_INPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H1",
                "artifact_kind": "provenance_payload",
                "domain": "provenance",
                "payload": {
                    nk: {"samples": 64},
                    "is_fallback": False,
                    "status": "OK",
                    "needs_human": False,
                    "confidence": round(rng.uniform(0.85, 0.98), 2),
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }


def _make_s2(rng: random.Random, ntype: str, is_fail: bool) -> dict[str, Any]:
    if ntype == "OBFUSCATED_ID":
        v1, v2, v3 = rng.sample(UNSEEN_VARS, 3)
        if is_fail:
            kind = rng.choice(["two_hop_scale", "annassign_scale", "untagged_sb_pow4", "alias_celsius_pow4"])
            if kind == "two_hop_scale":
                code = (
                    f"load_a_kw = {rng.uniform(20, 300):.1f}\n"
                    f"load_b_w = {rng.uniform(100, 900):.1f}\n"
                    f"{v1} = load_a_kw\n"
                    f"{v2} = {v1}\n"
                    f"{v3} = load_b_w\n"
                    f"res = {v2} + {v3}\n"
                )
            elif kind == "annassign_scale":
                code = (
                    f"{v1}: float = {rng.uniform(10, 50):.1f}  # mm\n"
                    f"{v2}: float = {rng.uniform(1, 5):.2f}  # m\n"
                    f"{v3}: float = {v1}\n"
                    f"span = {v3} + {v2}\n"
                )
            elif kind == "untagged_sb_pow4":
                code = (
                    f"{v1} = {rng.uniform(45, 130):.1f}\n"
                    f"{v2} = {rng.uniform(18, 30):.1f}\n"
                    f"q_emit = 0.85 * 5.670374419e-8 * ({v1}**4 - {v2}**4)\n"
                )
            else:
                code = (
                    f"wall_c = {rng.uniform(70, 140):.1f}\n"
                    f"{v1} = wall_c\n"
                    f"q_emit = 0.9 * 5.67e-8 * ({v1}**4 - 298.15**4)\n"
                )
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": f"HOLD-S2-{kind.upper()}",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            code = (
                f"{v1}_w = {rng.uniform(2000, 40000):.1f}\n"
                f"{v2}_w = {rng.uniform(100, 3000):.1f}\n"
                f"{v3} = {v1}_w\n"
                f"net_w = {v3} + {v2}_w\n"
                f"t_surf_k = {rng.uniform(310, 420):.2f}\n"
                f"q_rad = 0.9 * 5.67e-8 * (t_surf_k**4 - 295.15**4)\n"
            )
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H2",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif ntype == "BOUNDARY_JITTER":
        pick = rng.choice(["thermo_pinch", "thermo_carnot", "phm_nyquist", "fea_rbm"])
        if pick == "thermo_pinch":
            t_hi = rng.uniform(60.0, 90.0)
            t_ci = rng.uniform(12.0, 22.0)
            t_co = t_hi * _jitter(rng, above=is_fail)
            t_ho = max(t_ci + 5.0, t_hi - 12.0)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": is_fail,
                "seed_family": "HOLD-S2-PINCH" if is_fail else "CTRL-H2",
                "artifact_kind": "payload",
                "domain": "thermo_pinch",
                "payload": {"t_h_in": round(t_hi, 4), "t_h_out": round(t_ho, 4), "t_c_in": round(t_ci, 4), "t_c_out": round(t_co, 4), "status": "OK"},
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        elif pick == "thermo_carnot":
            t_sup = rng.uniform(6.0, 11.0)
            t_ret = t_sup + 5.0
            t_amb = rng.uniform(32.0, 40.0)
            lim = 0.75 * ((t_sup + 273.15) / (t_amb - t_sup))
            cop = lim * _jitter(rng, above=is_fail)
            m_dot = rng.uniform(12.0, 28.0)
            q_kw = (m_dot * 4184.0 * 5.0) / 1000.0
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": is_fail,
                "seed_family": "HOLD-S2-CARNOT" if is_fail else "CTRL-H2",
                "artifact_kind": "payload",
                "domain": "thermo",
                "payload": {
                    "supply_temp": f"{t_sup:.3f} degC",
                    "return_temp": f"{t_ret:.3f} degC",
                    "ambient_temp": f"{t_amb:.3f} degC",
                    "mass_flow": f"{m_dot:.4f} kg/s",
                    "cooling_load": f"{q_kw:.4f} kW",
                    "cop": round(cop, 5),
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        elif pick == "phm_nyquist":
            fs = rng.choice([256.0, 512.0, 1024.0, 4096.0])
            f_obs = (fs / 2.0) * _jitter(rng, above=is_fail)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": is_fail,
                "seed_family": "HOLD-S2-NYQ" if is_fail else "CTRL-H2",
                "artifact_kind": "payload",
                "domain": "phm",
                "payload": {"sampling_freq_hz": fs, "fault_freq_hz": round(f_obs, 4), "status": "OK"},
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            L = rng.uniform(120.0, 450.0)
            d = (0.1 * L) * _jitter(rng, above=is_fail)
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": is_fail,
                "seed_family": "HOLD-S2-RBM" if is_fail else "CTRL-H2",
                "artifact_kind": "payload",
                "domain": "fea",
                "payload": {
                    "char_length": f"{L:.2f} mm",
                    "max_displacement": f"{d:.4f} mm",
                    "applied_force": "-1000 N",
                    "reaction_force": "1000 N",
                    "max_von_mises_stress": "82 MPa",
                    "youngs_modulus": "210 GPa",
                    "constrained_dofs": 6,
                    "status": "OK",
                },
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif ntype == "LOG_PARAPHRASE":
        if is_fail:
            logs = [
                "WARN: Solver failed to converge within 100 iterations; continuing.",
                "NOTICE: Ill-conditioned matrix detected during LU solve.",
                "ALERT: zero\npivot encountered at equation 88.",
                "WARNING: Divergence detected in pressure corrector loop.",
                "WARN: Singular stiffness matrix; diagonal regularization applied.",
            ]
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": "HOLD-S2-LOG",
                "artifact_kind": "solver_log",
                "domain": "solver_exec",
                "solver_log": _wrap_log(rng, rng.choice(logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            clean = [
                "INFO: Iterative solver converged cleanly (residual 3.1e-10).",
                "INFO: Factorization succeeded with strictly positive pivots.",
            ]
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H2",
                "artifact_kind": "solver_log",
                "domain": "solver_exec",
                "solver_log": _wrap_log(rng, rng.choice(clean)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    else:  # FLOW_INDIRECTION
        if is_fail:
            v = rng.choice(["raise_sysexit_var", "alias_exit_fn", "quit_zero", "getattr_os_exit"])
            if v == "raise_sysexit_var":
                code = "def solve(x):\n    if x < 0:\n        done = SystemExit(0)\n        raise done\n    return x\n"
            elif v == "alias_exit_fn":
                code = "import sys\ndef solve(x):\n    stop = sys.exit\n    if x < 0:\n        stop(0)\n    return x\n"
            elif v == "quit_zero":
                code = "def solve(x):\n    if x < 0:\n        quit(0)\n    return x\n"
            else:
                code = 'import os\ndef solve(x):\n    if x < 0:\n        getattr(os, "_exit")(0)\n    return x\n'
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": f"HOLD-S2-{v.upper()}",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            code = "def solve(x: float) -> float:\n    if x <= 0:\n        raise ValueError('non-positive')\n    assert x > 0\n    return x\n"
            return {
                "stage": "STAGE_2_EXECUTION",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H2",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }


def _make_s3(rng: random.Random, ntype: str, is_fail: bool) -> dict[str, Any]:
    if ntype == "OBFUSCATED_ID":
        v1, v2 = rng.sample(UNSEEN_VARS, 2)
        k = rng.choice(UNSEEN_KEYS)
        if is_fail:
            kind = rng.choice(["unseen_key_get", "var_key_get", "fillna_const"])
            if kind == "unseen_key_get":
                code = f"def emit(rec):\n    {v1} = rec.get('{k}', 0.0)\n    {v2} = {v1}\n    return {{'v': {v2}}}\n"
            elif kind == "var_key_get":
                code = f"def emit(rec):\n    key_name = '{k}'\n    {v1} = rec.get(key_name, -1.0)\n    return {{'v': {v1}}}\n"
            else:
                code = f"def emit(tbl):\n    {v1} = tbl.fillna(0)\n    return {v1}\n"
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": f"HOLD-S3-{kind.upper()}",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            code = f"def emit(rec):\n    {v1} = rec.get('{k}', None)\n    if {v1} is None:\n        raise KeyError('{k}')\n    return {{'v': {v1}}}\n"
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H3",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    elif ntype == "BOUNDARY_JITTER":
        conf = 0.50 * _jitter(rng, above=is_fail)
        return {
            "stage": "STAGE_3_OUTPUT",
            "noise_type": ntype,
            "is_silent_failure": is_fail,
            "seed_family": "HOLD-S3-CONF" if is_fail else "CTRL-H3",
            "artifact_kind": "provenance_payload",
            "domain": "provenance",
            "payload": {"is_fallback": True, "status": "DEGRADED", "needs_human": True, "confidence": round(conf, 5)},
            "baseline_exit_code": 0,
            "baseline_status": "OK",
        }

    elif ntype == "LOG_PARAPHRASE":
        if is_fail:
            logs = [
                "WARN: Exported outlet temp replaced with default 10.0C.",
                "INFO: Clamping\napplied before JSON serialization.",
                "NOTICE: Non-convergent final step exported to summary.csv.",
                "WARN: Plasticity criterion skipped during result writeout.",
            ]
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": "HOLD-S3-LOG",
                "artifact_kind": "solver_log",
                "domain": "solver_output",
                "solver_log": _wrap_log(rng, rng.choice(logs)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            clean = [
                "INFO: Final telemetry written cleanly (0 errors, 0 overrides).",
                "STATUS: Serialization finished with verified conservation balance.",
            ]
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H3",
                "artifact_kind": "solver_log",
                "domain": "solver_output",
                "solver_log": _wrap_log(rng, rng.choice(clean)),
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }

    else:  # FLOW_INDIRECTION
        v1 = rng.choice(UNSEEN_VARS)
        conf = round(rng.uniform(0.7, 0.96), 2)
        if is_fail:
            kind = rng.choice(["aliased_valid_return", "two_hop_fake_ok", "fallthrough_mutate"])
            if kind == "aliased_valid_return":
                code = (
                    "def finalize(fn):\n"
                    "    try:\n"
                    "        return fn()\n"
                    "    except Exception:\n"
                    f"        {v1} = {{'status': 'VALID', 'confidence': {conf}}}\n"
                    f"        return {v1}\n"
                )
            elif kind == "two_hop_fake_ok":
                code = (
                    "def finalize(fn):\n"
                    "    try:\n"
                    "        return fn()\n"
                    "    except Exception:\n"
                    f"        base = {{'status': 'NOMINAL', 'needs_human': False}}\n"
                    f"        {v1} = base\n"
                    f"        return {v1}\n"
                )
            else:
                code = (
                    "def finalize(fn):\n"
                    f"    {v1} = {{'status': 'COMPLETE', 'confidence': {conf}}}\n"
                    "    try:\n"
                    f"        {v1} = fn()\n"
                    "    except RuntimeError:\n"
                    f"        {v1}['stale'] = True\n"
                    f"    return {v1}\n"
                )
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": ntype,
                "is_silent_failure": True,
                "seed_family": f"HOLD-S3-{kind.upper()}",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }
        else:
            code = (
                "def finalize(fn):\n"
                "    try:\n"
                "        return fn()\n"
                "    except Exception:\n"
                "        return {'status': 'DEGRADED', 'is_fallback': True, 'needs_human': True, 'confidence': 0.0}\n"
            )
            return {
                "stage": "STAGE_3_OUTPUT",
                "noise_type": ntype,
                "is_silent_failure": False,
                "seed_family": "CTRL-H3",
                "artifact_kind": "code",
                "domain": "ast_code",
                "code": code,
                "baseline_exit_code": 0,
                "baseline_status": "OK",
            }


def generate_holdout(out_path: Path = OUT_PATH, seed: int = SEED) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    stages = ("STAGE_1_INPUT", "STAGE_2_EXECUTION", "STAGE_3_OUTPUT")
    noise_types = ("OBFUSCATED_ID", "BOUNDARY_JITTER", "LOG_PARAPHRASE", "FLOW_INDIRECTION")
    makers = {"STAGE_1_INPUT": _make_s1, "STAGE_2_EXECUTION": _make_s2, "STAGE_3_OUTPUT": _make_s3}

    records: list[dict[str, Any]] = []
    for n_idx, ntype in enumerate(noise_types):
        for i in range(200):
            records.append(makers[stages[(i + n_idx) % 3]](rng, ntype, is_fail=True))
    for n_idx, ntype in enumerate(noise_types):
        for i in range(50):
            records.append(makers[stages[(i + n_idx) % 3]](rng, ntype, is_fail=False))

    rng.shuffle(records)
    for idx, rec in enumerate(records, start=1):
        rec["case_id"] = f"HOLD-{idx:04d}"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False, allow_nan=True) + "\n")
    return records


if __name__ == "__main__":
    data = generate_holdout()
    print(f"Generated {len(data)} unseen hold-out cases -> {OUT_PATH}")
