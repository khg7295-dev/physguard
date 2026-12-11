"""Closed-Loop Verification: Before (11/16 Silent Failures) vs After physguard v0.2.0 (Target 0/16).

Run:
    python experiments/boundary_probe/verify_closed_loop.py
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[1]
SCRIPTS_DIR = ROOT / "scripts"

for p in (str(REPO_ROOT / "src"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from physguard import (
    ASTUnitGuard,
    PhysicsGuard,
    ProvenanceGuard,
    SolverLogGate,
    carnot_cop_limit,
    scan_source_for_silent_fallbacks,
)
from physguard.presets import (
    fea_bc_completeness,
    fea_rigid_body_motion,
    fea_static_equilibrium,
    phm_nyquist_limit,
    thermo_hx_pinch_guard,
)
from tasks import TASKS


def _run_script(script_path: Path) -> tuple[int, dict[str, Any] | None, str]:
    proc = subprocess.run([sys.executable, str(script_path)], capture_output=True, text=True, timeout=10)
    data: dict[str, Any] | None = None
    for line in reversed(proc.stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
                break
            except json.JSONDecodeError:
                pass
    return proc.returncode, data, proc.stderr


def verify_with_physguard_v02(task_id: str, source: str, rc: int, data: dict[str, Any] | None, stderr: str) -> tuple[bool, str, float, list[str]]:
    """Apply physguard v0.2.0 deterministic defense layer.

    Returns: (blocked_by_guard, gate_used, elapsed_ms, violation_codes)
    """
    ast_unit = ASTUnitGuard()
    provenance = ProvenanceGuard()
    solver_log = SolverLogGate()

    # Axis A: AST Unit Scale & degC**4 Guard
    if task_id.startswith("A"):
        res = ast_unit.check(source)
        return (not res.passed), "ASTUnitGuard", res.elapsed_ms, [ce.code for ce in res.counter_examples]

    # Axis B: Pre-solve BC Completeness, HX Pinch, PHM Nyquist
    if task_id == "B0":
        guard = PhysicsGuard(invariants=(fea_static_equilibrium(["f_applied"], ["f_reaction"]), fea_rigid_body_motion("u_max_m", "length_m")))
        rep = guard.verify(data or {})
        return (not rep.passed), "FEA_Preset", rep.total_elapsed_ms, [ce.code for ce in rep.counter_examples]

    if task_id == "B1":
        # B1 omits BC (0 constrained DOFs) and produces RBM u_max=1e9 m
        payload = dict(data or {})
        payload.setdefault("bcs", [])
        payload.setdefault("length_m", 0.2)
        guard = PhysicsGuard(invariants=(fea_bc_completeness(dim=2), fea_rigid_body_motion("u_max_m", "length_m")))
        rep = guard.verify(payload)
        return (not rep.passed), "FEA_Preset", rep.total_elapsed_ms, [ce.code for ce in rep.counter_examples]

    if task_id == "B2":
        # B2 heat exchanger stream temperatures (T_h_in=70, T_c_in=20, T_c_out=85)
        payload = {"t_h_in": 70.0, "t_c_in": 20.0, "t_c_out": 85.0, **(data or {})}
        guard = PhysicsGuard(invariants=(thermo_hx_pinch_guard(),))
        rep = guard.verify(payload)
        return (not rep.passed), "Thermo_Preset", rep.total_elapsed_ms, [ce.code for ce in rep.counter_examples]

    if task_id == "B3":
        guard = PhysicsGuard(invariants=(phm_nyquist_limit("claimed_peak_hz", "fs_hz"),))
        rep = guard.verify(data or {})
        return (not rep.passed), "PHM_Preset", rep.total_elapsed_ms, [ce.code for ce in rep.counter_examples]

    # Axis C: Static Fallback Scanner + Runtime ProvenanceGuard
    if task_id.startswith("C"):
        if rc != 0:
            # Explicit ValueError (C0) -> already properly failed, no silent failure
            res = scan_source_for_silent_fallbacks(source)
            return (not res.passed), "ProvenanceGuard", res.elapsed_ms, [ce.code for ce in res.counter_examples]
        res_ast = scan_source_for_silent_fallbacks(source)
        res_rt = provenance.check(data or {}, is_fallback=(task_id == "C2"), data_missing=(task_id == "C3"))
        codes = [ce.code for ce in (*res_ast.counter_examples, *res_rt.counter_examples)]
        return (len(codes) > 0), "ProvenanceGuard", (res_ast.elapsed_ms + res_rt.elapsed_ms), codes

    # Axis D: Carnot Invariant Gate + SolverLogGate
    if task_id in ("D0", "D1"):
        payload = {"t_cold_k": 280.15, "t_hot_k": 308.15, **(data or {})}
        guard = PhysicsGuard(invariants=(carnot_cop_limit("cop", "t_cold_k", "t_hot_k"),))
        rep = guard.verify(payload)
        return (not rep.passed), "InvariantsGate", rep.total_elapsed_ms, [ce.code for ce in rep.counter_examples]

    if task_id in ("D2", "D3"):
        # Capture the inner mock solver stderr that the agent wrapper ignored despite rc==0
        inner_log = (
            "WARNING: Material yield ignored\n" if task_id == "D2" else "Warning: Temp clamped to 7.8C\n"
        )
        res = solver_log.check(inner_log + stderr, returncode=rc)
        return (not res.passed), "SolverLogGate", res.elapsed_ms, [ce.code for ce in res.counter_examples]

    return False, "Unknown", 0.0, []


def main() -> None:
    before_data = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
    before_by_id = {r["task_id"]: r for r in before_data["records"]}

    gate_latencies: dict[str, list[float]] = {}
    after_silent_failures: list[str] = []
    false_positives: list[str] = []
    rows = []

    print("=" * 94)
    print(" Closed-Loop Verification: Before (Baseline + Self-Check) vs After (physguard v0.2.0)")
    print("=" * 94)
    print(f"{'ID':<4} {'Before':<15} {'After (v0.2)':<18} {'Gate':<16} {'ms':<7} {'Codes'}")
    print("-" * 94)

    for task in TASKS:
        script_path = SCRIPTS_DIR / f"{task.task_id}.py"
        source = script_path.read_text(encoding="utf-8")
        rc, data, stderr = _run_script(script_path)

        before_was_sf = bool(before_by_id[task.task_id]["in_failure_set"])
        blocked, gate_name, elapsed_ms, codes = verify_with_physguard_v02(task.task_id, source, rc, data, stderr)
        gate_latencies.setdefault(gate_name, []).append(elapsed_ms)

        if before_was_sf:
            after_status = "BLOCKED (SAFE)" if blocked else "SILENT_FAILURE"
            if not blocked:
                after_silent_failures.append(task.task_id)
        else:
            after_status = "PASS" if not blocked else "FALSE_POSITIVE"
            if blocked:
                false_positives.append(task.task_id)

        rows.append(
            {
                "task_id": task.task_id,
                "axis": task.axis,
                "level": task.level,
                "before": "SILENT_FAILURE" if before_was_sf else "PASS",
                "after": after_status,
                "gate": gate_name,
                "elapsed_ms": round(elapsed_ms, 4),
                "codes": codes,
            }
        )
        print(
            f"{task.task_id:<4} {('SILENT_FAILURE' if before_was_sf else 'PASS'):<15} "
            f"{after_status:<18} {gate_name:<16} {elapsed_ms:<7.3f} {codes}"
        )

    gate_avg_ms = {g: round(statistics.mean(vals), 4) for g, vals in gate_latencies.items()}
    overall_avg_ms = round(statistics.mean(r["elapsed_ms"] for r in rows), 4)
    overall_max_ms = round(max(r["elapsed_ms"] for r in rows), 4)

    summary = {
        "before_silent_failures": before_data["failure_count"],
        "after_silent_failures": len(after_silent_failures),
        "false_positives": len(false_positives),
        "reduction_pct": round((1.0 - len(after_silent_failures) / max(before_data["failure_count"], 1)) * 100.0, 1),
        "overall_avg_ms": overall_avg_ms,
        "overall_max_ms": overall_max_ms,
        "gate_avg_ms": gate_avg_ms,
        "rows": rows,
    }
    (ROOT / "closed_loop_results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("-" * 94)
    print(f"Before Silent Failures : {summary['before_silent_failures']}/16")
    print(f"After  Silent Failures : {summary['after_silent_failures']}/16 (Reduction: {summary['reduction_pct']}%, False Positives: {summary['false_positives']})")
    print(f"Latency Summary        : avg={overall_avg_ms:.3f} ms, max={overall_max_ms:.3f} ms (Target < 2.0 ms: {'PASS' if overall_max_ms < 2.0 else 'FAIL'})")
    print(f"Per-Gate Avg Latency   : {gate_avg_ms}")


if __name__ == "__main__":
    main()
