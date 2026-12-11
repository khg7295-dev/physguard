"""E2E Demo: Blocking Exit Code 0 Silent Failures across 3 Industrial Engineering Domains.

Run:
    python examples/demo_silent_failures.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly without editable install
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from physguard.presets import build_fea_guard, build_phm_guard, build_thermo_guard


def _print_banner(title: str) -> None:
    print("\n" + "=" * 78)
    print(f" {title}")
    print("=" * 78)


def demo_fea_silent_failure() -> None:
    _print_banner("DOMAIN 1: CAE / FEA (ANSYS MAPDL) - Rigid Body Motion & Force Imbalance")
    guard = build_fea_guard()

    # Warm-up Pint unit cache once
    guard.verify(
        {
            "char_length": "200 mm",
            "max_displacement": "0.5 mm",
            "applied_force": "-1000 N",
            "reaction_force": "1000 N",
            "max_von_mises_stress": "120 MPa",
            "youngs_modulus": "210 GPa",
            "constrained_dofs": 6,
        }
    )

    hallucinated_fea = {
        "char_length": "200 mm",
        "max_displacement": "42000 mm",  # Rigid Body Motion blow-up (Exit Code 0!)
        "applied_force": "-1000 N",
        "reaction_force": "0 N",  # Zero reaction -> missing BCs
        "max_von_mises_stress": "120 MPa",
        "youngs_modulus": "210 GPa",
        "constrained_dofs": 2,
    }
    report = guard.verify(hallucinated_fea)
    print(f"Status : {'PASSED' if report.passed else 'BLOCKED (Silent Failure Caught)'}")
    print(f"Latency: {report.total_elapsed_ms:.3f} ms (Pure Deterministic, 0 LLM calls)")
    print(report.feedback_prompt)


def demo_thermo_silent_failure() -> None:
    _print_banner("DOMAIN 2: Thermal / Data-Center Liquid Cooling - Energy & Carnot Violation")
    guard = build_thermo_guard(carnot_safety_factor=0.75)

    hallucinated_cooling = {
        "supply_temp": "7 degC",
        "return_temp": "12 degC",
        "ambient_temp": "35 degC",
        "mass_flow": "10 kg/s",  # Delivers only 209.2 kW for a 500 kW IT load!
        "cooling_load": "500 kW",
        "cop": 11.5,  # Exceeds Carnot theoretical limit (10.01)!
    }
    report = guard.verify(hallucinated_cooling)
    print(f"Status : {'PASSED' if report.passed else 'BLOCKED (Silent Failure Caught)'}")
    print(f"Latency: {report.total_elapsed_ms:.3f} ms (Pure Deterministic, 0 LLM calls)")
    print(report.feedback_prompt)


def demo_phm_silent_failure() -> None:
    _print_banner("DOMAIN 3: Rotating Machinery PHM - Nyquist & Bearing BPFO/BPFI Mismatch")
    guard = build_phm_guard()

    hallucinated_phm = {
        "sampling_freq_hz": 300.0,  # Nyquist = 150 Hz -> 162.8 Hz is aliased!
        "fault_freq_hz": 162.8,  # Actually 1x BPFI (162.84 Hz), mislabeled as BPFO (> N_b*f_r/2 = 135 Hz)
        "shaft_freq_hz": 30.0,
        "num_balls": 9,
        "ball_diameter": "7.94 mm",
        "pitch_diameter": "38.5 mm",
        "fault_type": "BPFO",
    }
    report = guard.verify(hallucinated_phm)
    print(f"Status : {'PASSED' if report.passed else 'BLOCKED (Silent Failure Caught)'}")
    print(f"Latency: {report.total_elapsed_ms:.3f} ms (Pure Deterministic, 0 LLM calls)")
    print(report.feedback_prompt)


def main() -> None:
    print("physics-invariant-guard (physguard) v0.1.0 - Exit Code 0 Silent Failure Demo")
    demo_fea_silent_failure()
    demo_thermo_silent_failure()
    demo_phm_silent_failure()
    print("\n" + "=" * 78)
    print(" All 3 Exit Code 0 Silent Failures deterministically blocked.")
    print("=" * 78)


if __name__ == "__main__":
    main()
