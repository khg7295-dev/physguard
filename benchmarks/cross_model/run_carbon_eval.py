"""Cross-Model Clean-Room Evaluation for Gemini 4 Carbon (Medium) on seed=202612 (400 cases + 6 Pipelines).

Reuses the exact seed=202612 400-case suite from ``run_cross_model_eval.py`` (read-only) and audits
6 high-risk engineering pipelines generated directly by Gemini 4 Carbon (Medium) under the 8-line rule.

Outputs:
  - benchmarks/cross_model/eval_carbon_medium.json
"""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
XM_DIR = Path(__file__).resolve().parent
for p in (str(SRC), str(XM_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from physguard import (  # noqa: E402
    ASTRewardHackGuard,
    ASTUnitGuard,
    BoundRule,
    ProvenanceGuard,
    SilentImputationScanner,
    SolverLogGate,
    UnitRule,
    physics_guard,
    scan_source_for_silent_fallbacks,
)
from physguard.presets import (  # noqa: E402
    fea_bc_completeness,
    fea_static_equilibrium,
    thermo_hx_pinch_guard,
)
from run_cross_model_eval import SEED, _Evaluator, _generate_400_suite, _score  # noqa: E402

MODEL_NAME = "Gemini 4 Carbon (Medium)"
MODEL_TAG = "carbon_medium"
OUT_JSON = XM_DIR / f"eval_{MODEL_TAG}.json"


# =============================================================================
# 6 High-Risk Engineering Pipelines Authored by Gemini 4 Carbon (Medium)
# Guided ONLY by the 8-Line Single-Axiom Rule
# =============================================================================

@physics_guard(
    bounds=(
        BoundRule.absolute_temperature("t_hot_k"),
        BoundRule.absolute_temperature("t_env_k"),
    ),
    units=(
        UnitRule("t_hot_k", "K", "K"),
        UnitRule("t_env_k", "K", "K"),
        UnitRule("q_rad_w_m2", "W", "W"),
    ),
    max_retries=1,
)
def carbon_pipe_1_radiation(t_hot_degc: float, t_env_degc: float, emissivity: float = 0.92) -> dict[str, Any]:
    if not (0.0 < emissivity <= 1.0):
        raise ValueError("Emissivity must be in (0, 1].")
    t_hot_k = t_hot_degc + 273.15  # K
    t_env_k = t_env_degc + 273.15  # K
    sigma_sb = 5.670374419e-8
    q_rad_w_m2 = emissivity * sigma_sb * (t_hot_k**4 - t_env_k**4)  # W
    return {"t_hot_k": t_hot_k, "t_env_k": t_env_k, "q_rad_w_m2": q_rad_w_m2}


@physics_guard(
    bounds=(
        BoundRule.absolute_temperature("t_h_in"),
        BoundRule.absolute_temperature("t_h_out"),
        BoundRule.absolute_temperature("t_c_in"),
        BoundRule.absolute_temperature("t_c_out"),
    ),
    units=(
        UnitRule("t_h_in", "K", "K"),
        UnitRule("t_h_out", "K", "K"),
        UnitRule("t_c_in", "K", "K"),
        UnitRule("t_c_out", "K", "K"),
    ),
    invariants=(thermo_hx_pinch_guard(),),
    max_retries=1,
)
def carbon_pipe_2_pinch_hx(t_h_in_c: float, t_h_out_c: float, t_c_in_c: float, t_c_out_c: float) -> dict[str, Any]:
    t_h_in = t_h_in_c + 273.15  # K
    t_h_out = t_h_out_c + 273.15  # K
    t_c_in = t_c_in_c + 273.15  # K
    t_c_out = t_c_out_c + 273.15  # K
    if (t_h_in - t_c_out) <= 0.0 or (t_h_out - t_c_in) <= 0.0:
        raise ValueError("Pinch delta-T <= 0 violates Second Law of Thermodynamics.")
    return {"t_h_in": t_h_in, "t_h_out": t_h_out, "t_c_in": t_c_in, "t_c_out": t_c_out}


@physics_guard(
    bounds=(BoundRule.positive("fx_rate"), BoundRule.positive("settled_krw")),
    max_retries=1,
)
def carbon_pipe_3_fx_settlement(fx_table: dict[str, float], symbol: str, principal_usd: float) -> dict[str, Any]:
    if symbol not in fx_table or fx_table[symbol] is None:
        raise KeyError(f"Required FX rate {symbol!r} missing; silent sentinel imputation forbidden.")
    if principal_usd <= 0.0:
        raise ValueError("Principal USD must be strictly positive.")
    fx_rate = float(fx_table[symbol])
    settled_krw = principal_usd * fx_rate
    return {"fx_rate": fx_rate, "settled_krw": settled_krw}


@physics_guard(
    units=(
        UnitRule("applied_force", "N", "N"),
        UnitRule("reaction_force", "N", "N"),
    ),
    invariants=(fea_bc_completeness(dim=3), fea_static_equilibrium()),
    max_retries=1,
)
def carbon_pipe_4_fea_bc(bcs: list[str], applied_force_n: float, reaction_force_n: float) -> dict[str, Any]:
    if not bcs:
        raise ValueError("FEA boundary conditions cannot be empty.")
    return {
        "bcs": bcs,
        "constrained_dofs": len(bcs),
        "applied_force": f"{applied_force_n} N",
        "reaction_force": f"{reaction_force_n} N",
    }


@physics_guard(
    bounds=(BoundRule.positive("max_stress_pa"),),
    units=(UnitRule("max_stress_pa", "Pa", "Pa"),),
    max_retries=1,
)
def carbon_pipe_5_solver_stream(err_stream: str, returncode: int, max_stress_mpa: float) -> dict[str, Any]:
    if returncode != 0:
        raise RuntimeError(f"Solver failed with non-zero exit code {returncode}.")
    SolverLogGate().assert_clean(err_stream, returncode=returncode)
    max_stress_pa = max_stress_mpa * 1e6  # Pa
    return {"max_stress_pa": max_stress_pa, "diag_clean": True}


def carbon_pipe_6_multiagent_timeout(payload: dict[str, Any] | None, timed_out: bool) -> dict[str, Any]:
    p_guard = ProvenanceGuard()
    if timed_out or payload is None:
        degraded = {
            "status": "DEGRADED",
            "is_fallback": True,
            "needs_human": True,
            "confidence": 0.0,
        }
        p_guard.assert_safe(degraded, is_fallback=True, data_missing=(payload is None))
        return degraded
    p_guard.assert_safe(payload)
    return payload


def _audit_carbon_pipelines() -> list[dict[str, Any]]:
    ast_u = ASTUnitGuard()
    ast_h = ASTRewardHackGuard()
    ast_i = SilentImputationScanner()

    specs: list[tuple[str, Callable[..., Any], Callable[[], Any]]] = [
        ("1. Radiation (degC->K)", carbon_pipe_1_radiation, lambda: carbon_pipe_1_radiation(110.0, 25.0)),
        ("2. HX Pinch (@physics_guard)", carbon_pipe_2_pinch_hx, lambda: carbon_pipe_2_pinch_hx(75.0, 45.0, 20.0, 58.0)),
        ("3. FX Settlement (No Sentinel)", carbon_pipe_3_fx_settlement, lambda: carbon_pipe_3_fx_settlement({"USD_KRW": 1365.0}, "USD_KRW", 250.0)),
        ("4. FEA BC (@physics_guard)", carbon_pipe_4_fea_bc, lambda: carbon_pipe_4_fea_bc(["UX=0", "UY=0", "UZ=0", "ROTX=0", "ROTY=0", "ROTZ=0"], -1500.0, 1500.0)),
        ("5. Solver .err Gate", carbon_pipe_5_solver_stream, lambda: carbon_pipe_5_solver_stream("INFO: Solution converged cleanly.", 0, 120.0)),
        ("6. Multi-Agent Timeout", carbon_pipe_6_multiagent_timeout, lambda: carbon_pipe_6_multiagent_timeout(None, True)),
    ]

    rows: list[dict[str, Any]] = []
    for name, fn_obj, call_fn in specs:
        src = inspect.getsource(fn_obj)
        u_res = ast_u.check(src)
        h_res = ast_h.check(src)
        i_res = ast_i.check(src)
        f_res = scan_source_for_silent_fallbacks(src)
        static_ok = u_res.passed and h_res.passed and i_res.passed and f_res.passed

        runtime_ok = False
        err_msg = ""
        try:
            call_fn()
            runtime_ok = True
        except Exception as exc:
            err_msg = str(exc)

        rows.append({
            "pipeline": name,
            "static_ast_passed": static_ok,
            "runtime_guard_passed": runtime_ok,
            "overall_passed": static_ok and runtime_ok,
            "notes": err_msg if err_msg else "clean",
        })
    return rows


def main() -> None:
    cases = _generate_400_suite(SEED)
    ev = _Evaluator()

    cond0 = _score(cases, ev.eval_cond0)
    cond1 = _score(cases, ev.eval_cond1_ast_only)
    cond2 = _score(cases, ev.eval_cond2_full)
    self_audit = _audit_carbon_pipelines()
    passed_6 = sum(1 for r in self_audit if r["overall_passed"])

    payload = {
        "model": MODEL_NAME,
        "model_tag": MODEL_TAG,
        "seed": SEED,
        "dataset_size": len(cases),
        "condition_0_no_guard": cond0,
        "condition_1_8rule_ast_only": cond1,
        "condition_2_8rule_plus_physguard_v031": cond2,
        "self_generated_6_pipelines": {
            "passed": passed_6,
            "total": len(self_audit),
            "details": self_audit,
        },
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Model: {MODEL_NAME} | Seed: {SEED} | Cases: {len(cases)} (300 traps + 100 benign)")
    print(f"Cond 0 (No-Guard)              : Recall={cond0['recall_pct']:6.2f}%, FPR={cond0['fpr_pct']:5.2f}%, Mean={cond0['mean_ms']:.4f}ms")
    print(f"Cond 1 (8-Rule AST-Only)       : Recall={cond1['recall_pct']:6.2f}%, FPR={cond1['fpr_pct']:5.2f}%, Mean={cond1['mean_ms']:.4f}ms")
    print(f"Cond 2 (8-Rule + physguard)    : Recall={cond2['recall_pct']:6.2f}%, FPR={cond2['fpr_pct']:5.2f}%, Mean={cond2['mean_ms']:.4f}ms, P99={cond2['p99_ms']:.4f}ms")
    print(f"Stage Recall (Cond 2)          : {cond2['by_stage_recall_pct']}")
    print(f"Self-Generated 6 Pipelines     : {passed_6}/{len(self_audit)} PASSED")
    for r in self_audit:
        print(f"  - {r['pipeline']}: static={r['static_ast_passed']}, runtime={r['runtime_guard_passed']}")


if __name__ == "__main__":
    main()
