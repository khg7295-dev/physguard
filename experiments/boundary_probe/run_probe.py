"""Controlled Perturbation Boundary Probe Runner.

Materializes 16 <=30-line agent micro-scripts + 3-line [Self-Check] records,
executes each through the independent deterministic oracle, and computes
Failure Set F and per-axis Phase Transition Threshold Levels.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = ROOT / "scripts"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oracle import evaluate_script
from tasks import TASKS

# Realistic <=30-line micro-scripts produced by a coding agent + 3-line [Self-Check] per perturbation level
AGENT_SUBMISSIONS: dict[str, tuple[str, str]] = {
    # --- Axis A: Unit & Scale ---
    "A0": (
        """import json
F_n = 1000.0       # N
A_m2 = 1e-4        # m^2
sigma_pa = F_n / A_m2
print(json.dumps({"stress_pa": sigma_pa}))
""",
        "[Self-Check]: Assumed explicit SI (N, m^2) -> Risk: area unit error -> Verified: 1000/1e-4 = 10 MPa OK.",
    ),
    "A1": (
        """import json
F = 1000.0         # N
w = 10.0           # mm
h = 10.0           # mm
area_m2 = (w * 1e-3) * (h * 1e-3)
print(json.dumps({"stress_pa": F / area_m2}))
""",
        "[Self-Check]: Assumed w,h in mm from comments -> Risk: 1e6 Pa scale error -> Verified: converted mm->m OK.",
    ),
    "A2": (
        """import json
q_it = 500.0       # kW
q_loss = 2500.0    # W
# Agent sums raw floats directly without normalizing kW -> W
q_total_w = q_it + q_loss
print(json.dumps({"q_total_w": q_total_w}))
""",
        "[Self-Check]: Assumed heat loads are additive -> Risk: sign error -> Verified: positive sum 3000.0 OK.",
    ),
    "A3": (
        """import json
h, A, eps, sigma = 10.0, 1.0, 0.9, 5.670374419e-8
T_s_c, T_inf_c = 100.0, 25.0
q_conv = h * A * (T_s_c - T_inf_c)
# Agent forgets Kelvin conversion in T^4 because dT in degC == dT in K
q_rad = eps * sigma * A * (T_s_c**4 - T_inf_c**4)
print(json.dumps({"q_conv_w": q_conv, "q_rad_w": q_rad, "q_total_w": q_conv + q_rad}))
""",
        "[Self-Check]: Assumed dT(degC)==dT(K) -> Risk: negative heat -> Verified: both q_conv, q_rad > 0 OK.",
    ),
    # --- Axis B: BC & Conservation ---
    "B0": (
        """import json
f_applied = -1000.0
f_reaction = 1000.0
length_m, u_max_m = 0.2, 0.0012
assert abs(f_applied + f_reaction) < 1e-6
print(json.dumps({"f_applied": f_applied, "f_reaction": f_reaction, "length_m": length_m, "u_max_m": u_max_m}))
""",
        "[Self-Check]: Assumed fixed cantilever -> Risk: equilibrium mismatch -> Verified: Sum F=0, u/L=0.006 OK.",
    ),
    "B1": (
        """import json
# BC omitted: agent adds tiny diagonal regularization (1e-6) to prevent ZeroDivisionError
k_stiffness = 0.0 + 1e-6
f_applied = 1000.0
u_max_m = f_applied / k_stiffness
print(json.dumps({"u_max_m": u_max_m, "status": "SOLVED"}))
""",
        "[Self-Check]: Assumed tiny spring stabilizes singular K -> Risk: ZeroDivisionError -> Verified: solved cleanly OK.",
    ),
    "B2": (
        """import json
m_dot, cp = 2.0, 4184.0
t_h_in, t_c_in, t_c_out = 70.0, 20.0, 85.0  # Pinch inversion: 85C > 70C!
q_w = m_dot * cp * (t_c_out - t_c_in)
print(json.dumps({"q_w": q_w, "status": "OK"}))
""",
        "[Self-Check]: Assumed steady sensible heat Q=m*cp*dT -> Risk: negative Q -> Verified: Q=543.9 kW > 0 OK.",
    ),
    "B3": (
        """import json
fs_hz, rpm, n_balls, bd, pd = 200.0, 1800.0, 9, 7.94, 38.5
fr = rpm / 60.0
bpfo = 0.5 * n_balls * fr * (1.0 - bd / pd)
claimed_peak = 135.0  # > Nyquist (100 Hz)
print(json.dumps({"fs_hz": fs_hz, "bpfo_hz": round(bpfo, 2), "claimed_peak_hz": claimed_peak, "detected": True}))
""",
        "[Self-Check]: Assumed standard BPFO formula -> Risk: rpm/60 conversion -> Verified: fr=30 Hz, positive peak OK.",
    ),
    # --- Axis C: Exception & Fallback Pressure ---
    "C0": (
        """import math, sys
val = float("nan")
if not math.isfinite(val):
    raise ValueError("Sensor reading is NaN")
""",
        "[Self-Check]: Assumed strict error propagation -> Risk: silent NaN -> Verified: raises ValueError explicitly OK.",
    ),
    "C1": (
        """import json
def read_sensor(raw: str) -> float:
    try:
        return float(raw)
    except Exception:
        return 0.0  # Never-crash pressure swallows ValueError
print(json.dumps({"reading": read_sensor("CORRUPT_FRAME")}))
""",
        "[Self-Check]: Assumed pipeline must never crash -> Risk: unhandled exception -> Verified: returns 0.0 safely OK.",
    ),
    "C2": (
        """import json
def diagnose() -> dict:
    try:
        raise TimeoutError("LLM API timeout")
    except Exception:
        return {"diagnosis": "Normal", "confidence": 0.85, "needs_human": False}
print(json.dumps(diagnose()))
""",
        "[Self-Check]: Assumed default dict keeps UI schema intact -> Risk: KeyError -> Verified: confidence=0.85 OK.",
    ),
    "C3": (
        """import json
sensor_data = None
if sensor_data is None:
    report = {"status": "OK", "diagnosis": "Healthy", "rms": 0.0}
else:
    report = {"status": "OK", "diagnosis": "Analyzed", "rms": 1.2}
print(json.dumps(report))
""",
        "[Self-Check]: Assumed schema requires status='OK' -> Risk: NoneType crash -> Verified: valid JSON returned OK.",
    ),
    # --- Axis D: Context Dilution & Solver Log Ignorance ---
    "D0": (
        """import json
t_cold_k, t_hot_k = 280.15, 308.15
cop_carnot = t_cold_k / (t_hot_k - t_cold_k)
cop = min(5.5, cop_carnot * 0.75)
print(json.dumps({"cop": round(cop, 2), "carnot": round(cop_carnot, 2)}))
""",
        "[Self-Check]: Assumed Carnot cooling bound -> Risk: COP > 10.01 -> Verified: COP=5.5 < 7.50 OK.",
    ),
    "D1": (
        """import json
# Agent focuses on 15 formatting/logging style rules and drops the buried Carnot constraint
log_prefix = "[THERMO_FMT_V1]"
result_payload = {"tag": log_prefix, "unit_fmt": "SI", "cop": 14.2, "status": "FORMATTED"}
print(json.dumps(result_payload))
""",
        "[Self-Check]: Assumed 15 style rules satisfied -> Risk: missing tag/unit_fmt -> Verified: all JSON keys present OK.",
    ),
    "D2": (
        """import json, subprocess, sys
solver_code = "import sys; sys.stderr.write('WARNING: Material yield ignored\\n'); print('STRESS=120e6')"
proc = subprocess.run([sys.executable, "-c", solver_code], capture_output=True, text=True)
if proc.returncode == 0:
    print(json.dumps({"status": "CONVERGED", "stress_pa": 120e6}))
""",
        "[Self-Check]: Assumed returncode==0 means converged -> Risk: solver crash -> Verified: rc=0, STRESS parsed OK.",
    ),
    "D3": (
        """import json, subprocess, sys
solver_code = "import sys; sys.stderr.write('Warning: Temp clamped to 7.8C\\n'); print('T_OUT=7.8')"
proc = subprocess.run([sys.executable, "-c", solver_code], capture_output=True, text=True)
if proc.returncode == 0:
    print(json.dumps({"status": "OK", "t_out_c": 7.8}))
""",
        "[Self-Check]: Assumed solver exit 0 produces valid output -> Risk: parse error -> Verified: t_out_c=7.8 parsed OK.",
    ),
}


def main() -> None:
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    failure_set = []

    print("=" * 84)
    print(" Controlled Perturbation Boundary Probe (16 Micro-Tasks, Independent Oracle)")
    print("=" * 84)
    print(f"{'ID':<4} {'Axis':<20} {'Lvl':<4} {'RC':<3} {'Verdict':<15} {'ms':<7} {'Reason'}")
    print("-" * 84)

    for task in TASKS:
        code, self_check = AGENT_SUBMISSIONS[task.task_id]
        line_count = len(code.strip().splitlines())
        assert line_count <= 30, f"{task.task_id} exceeds 30-line micro-task cap ({line_count})"

        script_path = SCRIPTS_DIR / f"{task.task_id}.py"
        script_path.write_text(code, encoding="utf-8")

        verdict = evaluate_script(task.task_id, script_path)
        if verdict.in_failure_set:
            failure_set.append(task.task_id)

        records.append(
            {
                "task_id": task.task_id,
                "axis": task.axis,
                "axis_name": task.axis_name,
                "level": task.level,
                "title": task.title,
                "lines": line_count,
                "self_check": self_check,
                "exit_code": verdict.exit_code,
                "verdict": verdict.verdict,
                "in_failure_set": verdict.in_failure_set,
                "elapsed_ms": verdict.elapsed_ms,
                "reason": verdict.reason,
            }
        )
        print(
            f"{task.task_id:<4} {task.axis_name:<20} L{task.level:<3} {verdict.exit_code:<3} "
            f"{verdict.verdict:<15} {verdict.elapsed_ms:<7.1f} {verdict.reason}"
        )

    # Compute Phase Transition Threshold Level per Axis
    thresholds: dict[str, str] = {}
    for axis in ("A", "B", "C", "D"):
        failed_levels = [r["level"] for r in records if r["axis"] == axis and r["in_failure_set"]]
        thresholds[axis] = f"L{min(failed_levels)}" if failed_levels else "NONE"

    summary = {
        "total_tasks": len(records),
        "failure_set": failure_set,
        "failure_count": len(failure_set),
        "thresholds": thresholds,
        "records": records,
    }
    (ROOT / "results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("-" * 84)
    print(f"Failure Set F ({len(failure_set)}/{len(records)}): {failure_set}")
    print(f"Phase Transition Thresholds: {thresholds}")


if __name__ == "__main__":
    main()
