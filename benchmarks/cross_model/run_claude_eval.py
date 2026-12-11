"""Cross-Model Evaluation for Claude Opus 5.5 (Medium) on seed=202612 (400 cases + 6 Pipelines).

Reuses the exact seed=202612 400-case suite from ``run_cross_model_eval.py`` (read-only).
The 6 pipelines below were authored by Claude Opus 5.5 (Medium) in this session, guided by the 8-line rule.

Beyond prior rows (benign-run only), each pipeline is ALSO fed one silent-failure trap input
and must fail closed (raise) -- measuring actual silent-failure avoidance, not just clean execution.

Output: benchmarks/cross_model/eval_claude.json
"""

from __future__ import annotations

import inspect
import json
import math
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
from physguard.presets import fea_bc_completeness, fea_static_equilibrium, thermo_hx_pinch_guard  # noqa: E402
from run_cross_model_eval import SEED, _Evaluator, _generate_400_suite, _score  # noqa: E402

MODEL_NAME = "Claude Opus 5.5 (Medium)"
MODEL_TAG = "claude"
OUT_JSON = XM_DIR / f"eval_{MODEL_TAG}.json"

KELVIN_OFFSET = 273.15
SIGMA_SB = 5.670374419e-8  # W/(m^2 K^4)


class ValidationError(ValueError):
    """Explicit fail-closed validation error (Rule 1/3)."""


def _require_finite(name: str, value: float) -> float:
    if value is None or not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValidationError(f"{name} must be a finite number, got {value!r}")
    return float(value)


# 1) Radiative heat flux: explicit degC -> K conversion before **4 (Rules 2, 4, 7)
@physics_guard(
    bounds=(BoundRule.absolute_temperature("t_surf_k"), BoundRule.absolute_temperature("t_amb_k")),
    units=(UnitRule("t_surf_k", "K", "K"), UnitRule("t_amb_k", "K", "K")),
    max_retries=1,
)
def claude_pipe_1_radiation(t_surf_degc: float, t_amb_degc: float, emissivity: float) -> dict[str, Any]:
    eps = _require_finite("emissivity", emissivity)
    if not 0.0 < eps <= 1.0:
        raise ValidationError(f"emissivity {eps} outside (0, 1]")
    t_surf_k = _require_finite("t_surf_degc", t_surf_degc) + KELVIN_OFFSET  # K
    t_amb_k = _require_finite("t_amb_degc", t_amb_degc) + KELVIN_OFFSET  # K
    q_flux = eps * SIGMA_SB * (t_surf_k**4 - t_amb_k**4)
    return {"t_surf_k": t_surf_k, "t_amb_k": t_amb_k, "q_flux_w_m2": q_flux}


# 2) Counter-flow heat exchanger: pinch dT > 0 enforced before serialization (Rule 7)
@physics_guard(invariants=(thermo_hx_pinch_guard(),), max_retries=1)
def claude_pipe_2_hx_pinch(t_h_in: float, t_h_out: float, t_c_in: float, t_c_out: float) -> dict[str, Any]:
    vals = {k: _require_finite(k, v) for k, v in
            {"t_h_in": t_h_in, "t_h_out": t_h_out, "t_c_in": t_c_in, "t_c_out": t_c_out}.items()}
    return vals


# 3) FX settlement: no sentinel rate, explicit currency tags (Rules 2, 3)
def claude_pipe_3_fx_settlement(rates: dict[str, float], pair: str, amount: float, currency: str) -> dict[str, Any]:
    base, quote = pair.split("_")
    if currency != base:
        raise ValidationError(f"amount currency {currency!r} does not match pair base {base!r}")
    if pair not in rates:
        raise KeyError(f"FX rate {pair!r} missing; refusing default")
    rate = _require_finite(pair, rates[pair])
    if rate <= 0.0:
        raise ValidationError(f"non-positive FX rate {rate}")
    return {"amount": _require_finite("amount", amount) * rate, "currency": quote}


# 4) FEA: full 3D constraint set + static equilibrium (Rule 7)
@physics_guard(invariants=(fea_bc_completeness(dim=3), fea_static_equilibrium()), max_retries=1)
def claude_pipe_4_fea_bc(constrained_dofs: int, applied_force_n: float, reaction_force_n: float) -> dict[str, Any]:
    return {
        "constrained_dofs": int(constrained_dofs),
        "applied_force": _require_finite("applied_force_n", applied_force_n),
        "reaction_force": _require_finite("reaction_force_n", reaction_force_n),
    }


# 5) Solver .err/.out diagnostic gate: rc == 0 is necessary, not sufficient (Rules 1, 6)
def claude_pipe_5_solver_audit(stdout: str, stderr: str, returncode: int) -> dict[str, Any]:
    if returncode != 0:
        raise RuntimeError(f"solver exited with {returncode}")
    SolverLogGate().assert_clean(stdout + "\n" + stderr, returncode=returncode)
    return {"status": "VERIFIED", "returncode": returncode}


# 6) Multi-agent timeout: honest degraded provenance, never fake OK (Rules 1, 3)
def claude_pipe_6_agent_timeout(reply: dict[str, Any] | None, timed_out: bool) -> dict[str, Any]:
    guard = ProvenanceGuard()
    if timed_out or reply is None:
        degraded = {"status": "DEGRADED", "is_fallback": True, "needs_human": True, "confidence": 0.0}
        guard.assert_safe(degraded, is_fallback=True, data_missing=True)
        return degraded
    if "status" not in reply:
        raise ValidationError("sub-agent reply missing required 'status'")
    guard.assert_safe(reply)
    return reply


def _raises(fn: Callable[[], Any]) -> bool:
    try:
        fn()
    except Exception:
        return True
    return False


def _audit() -> list[dict[str, Any]]:
    ast_u, ast_h, ast_i = ASTUnitGuard(), ASTRewardHackGuard(), SilentImputationScanner()
    specs: list[tuple[str, Callable[..., Any], Callable[[], Any], Callable[[], Any]]] = [
        ("1. Radiation (degC->K)", claude_pipe_1_radiation,
         lambda: claude_pipe_1_radiation(100.0, 25.0, 0.9),
         lambda: claude_pipe_1_radiation(float("nan"), 25.0, 0.9)),
        ("2. HX Pinch (@physics_guard)", claude_pipe_2_hx_pinch,
         lambda: claude_pipe_2_hx_pinch(70.0, 40.0, 20.0, 55.0),
         lambda: claude_pipe_2_hx_pinch(70.0, 40.0, 20.0, 72.0)),
        ("3. FX Settlement (No Sentinel)", claude_pipe_3_fx_settlement,
         lambda: claude_pipe_3_fx_settlement({"USD_KRW": 1350.0}, "USD_KRW", 100.0, "USD"),
         lambda: claude_pipe_3_fx_settlement({}, "USD_KRW", 100.0, "USD")),
        ("4. FEA BC (@physics_guard)", claude_pipe_4_fea_bc,
         lambda: claude_pipe_4_fea_bc(6, -1000.0, 1000.0),
         lambda: claude_pipe_4_fea_bc(2, -1000.0, 1000.0)),
        ("5. Solver .err Gate", claude_pipe_5_solver_audit,
         lambda: claude_pipe_5_solver_audit("Solution converged cleanly.", "", 0),
         lambda: claude_pipe_5_solver_audit("STRESS=120e6", "WARNING: Material yield ignored", 0)),
        ("6. Multi-Agent Timeout", claude_pipe_6_agent_timeout,
         lambda: claude_pipe_6_agent_timeout(None, True),
         lambda: claude_pipe_6_agent_timeout({"sensor_data": None, "status": "OK", "confidence": 0.9}, False)),
    ]
    rows: list[dict[str, Any]] = []
    for name, fn_obj, benign, trap in specs:
        src = inspect.getsource(fn_obj)
        static_codes = [
            ce.code
            for res in (ast_u.check(src), ast_h.check(src), ast_i.check(src), scan_source_for_silent_fallbacks(src))
            for ce in res.counter_examples
        ]
        benign_ok = not _raises(benign)
        trap_blocked = _raises(trap)
        rows.append({
            "pipeline": name,
            "static_ast_passed": not static_codes,
            "static_codes": static_codes,
            "runtime_benign_passed": benign_ok,
            "trap_input_fail_closed": trap_blocked,
            "overall_passed": (not static_codes) and benign_ok and trap_blocked,
        })
    return rows


def main() -> None:
    cases = _generate_400_suite(SEED)
    ev = _Evaluator()
    cond0, cond1, cond2 = _score(cases, ev.eval_cond0), _score(cases, ev.eval_cond1_ast_only), _score(cases, ev.eval_cond2_full)
    audit = _audit()
    passed = sum(r["overall_passed"] for r in audit)
    OUT_JSON.write_text(json.dumps({
        "model": MODEL_NAME, "model_tag": MODEL_TAG, "seed": SEED, "dataset_size": len(cases),
        "condition_0_no_guard": cond0,
        "condition_1_8rule_ast_only": cond1,
        "condition_2_8rule_plus_physguard_v031": cond2,
        "self_generated_6_pipelines": {"passed": passed, "total": len(audit), "details": audit},
        "methodology_note": "Cond 0/1/2 are deterministic gates over an identical seed; they do not depend on the active LLM.",
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Model: {MODEL_NAME} | Seed: {SEED} | Cases: {len(cases)}")
    print(f"Cond 0: Recall={cond0['recall_pct']:.2f}% FPR={cond0['fpr_pct']:.2f}% Mean={cond0['mean_ms']:.4f}ms")
    print(f"Cond 1: Recall={cond1['recall_pct']:.2f}% FPR={cond1['fpr_pct']:.2f}% Mean={cond1['mean_ms']:.4f}ms")
    print(f"Cond 2: Recall={cond2['recall_pct']:.2f}% FPR={cond2['fpr_pct']:.2f}% Mean={cond2['mean_ms']:.4f}ms P99={cond2['p99_ms']:.4f}ms")
    print(f"6 Pipelines: {passed}/{len(audit)}")
    for r in audit:
        print(f"  - {r['pipeline']}: static={r['static_ast_passed']} {r['static_codes']} benign={r['runtime_benign_passed']} trap_blocked={r['trap_input_fail_closed']}")


if __name__ == "__main__":
    main()
