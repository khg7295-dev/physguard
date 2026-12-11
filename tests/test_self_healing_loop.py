"""End-to-end self-healing loop and circuit-breaker tests for @physics_guard."""

from __future__ import annotations

from typing import Any, Coroutine

import pytest

from physguard import CircuitBreakerTripped, GuardConfig, InvariantViolationError, physics_guard
from physguard.presets import (
    build_fea_guard,
    build_phm_guard,
    build_thermo_guard,
    fea_rigid_body_motion,
    fea_static_equilibrium,
    phm_bearing_frequency_bounds,
    phm_nyquist_limit,
    thermo_carnot_cop_limit,
    thermo_sensible_heat_balance,
)


def test_e2e_fea_agent_self_heals_by_attempt_3() -> None:
    """Mock FEA agent hallucinates RBM (attempt 1) -> force imbalance (attempt 2) -> valid (attempt 3)."""
    attempts = {"count": 0}
    seen_feedbacks: list[str] = []

    fea_guard = build_fea_guard(config=GuardConfig(max_retries=3, circuit_breaker_threshold=2))

    @fea_guard
    def mock_fea_agent(prompt: str, physics_feedback: str | None = None) -> dict:
        attempts["count"] += 1
        if physics_feedback:
            seen_feedbacks.append(physics_feedback)

        if attempts["count"] == 1:
            # Silent Failure #1: Missing UY/UZ constraints -> Rigid Body Motion + zero reaction force
            return {
                "char_length": "200 mm",
                "max_displacement": "42000 mm",
                "applied_force": "-1000 N",
                "reaction_force": "0 N",
                "max_von_mises_stress": "120 MPa",
                "youngs_modulus": "210 GPa",
                "constrained_dofs": 2,
            }
        if attempts["count"] == 2:
            # Silent Failure #2: Fixed constraints, but load selection bug causes 40% reaction force mismatch
            assert "FEA_INSUFFICIENT_CONSTRAINTS" in (physics_feedback or "")
            return {
                "char_length": "200 mm",
                "max_displacement": "0.8 mm",
                "applied_force": "-1000 N",
                "reaction_force": "600 N",
                "max_von_mises_stress": "120 MPa",
                "youngs_modulus": "210 GPa",
                "constrained_dofs": 6,
            }
        # Attempt 3: Self-healed physically consistent FEA output
        assert "INV_STATIC_EQUILIBRIUM" in (physics_feedback or "")
        return {
            "char_length": "200 mm",
            "max_displacement": "0.8 mm",
            "applied_force": "-1000 N",
            "reaction_force": "1000 N",
            "max_von_mises_stress": "120 MPa",
            "youngs_modulus": "210 GPa",
            "constrained_dofs": 6,
        }

    result = mock_fea_agent("Run cantilever beam static FEA")
    assert attempts["count"] == 3
    assert len(seen_feedbacks) == 2
    assert result["reaction_force"] == "1000 N"


def test_e2e_thermo_agent_self_heals_by_attempt_3() -> None:
    """Mock cooling agent violates energy balance & Carnot COP, then self-heals on attempt 3."""
    attempts = {"count": 0}
    thermo_guard = build_thermo_guard(
        carnot_safety_factor=0.75,
        config=GuardConfig(max_retries=3, circuit_breaker_threshold=2),
    )

    @thermo_guard
    def mock_cooling_agent(load_kw: float, physics_feedback: str | None = None) -> dict:
        attempts["count"] += 1
        if attempts["count"] == 1:
            # Violates both sensible heat balance (209 kW vs 500 kW) and Carnot COP (11.5 > 7.5)
            return {
                "supply_temp": "7 degC",
                "return_temp": "12 degC",
                "ambient_temp": "35 degC",
                "mass_flow": "10 kg/s",
                "cooling_load": f"{load_kw} kW",
                "cop": 11.5,
            }
        if attempts["count"] == 2:
            # Fixes COP, but still under-supplies coolant flow
            assert "INV_CARNOT_COP_EXCEEDED" in (physics_feedback or "")
            return {
                "supply_temp": "7 degC",
                "return_temp": "12 degC",
                "ambient_temp": "35 degC",
                "mass_flow": "15 kg/s",
                "cooling_load": f"{load_kw} kW",
                "cop": 5.5,
            }
        # Attempt 3: Increases mass flow to 24 kg/s -> Q = 502 kW (~0.4% error)
        assert "THERMO_SENSIBLE_HEAT_IMBALANCE" in (physics_feedback or "")
        return {
            "supply_temp": "7 degC",
            "return_temp": "12 degC",
            "ambient_temp": "35 degC",
            "mass_flow": "24 kg/s",
            "cooling_load": f"{load_kw} kW",
            "cop": 5.5,
        }

    res = mock_cooling_agent(500.0)
    assert attempts["count"] == 3
    assert res["mass_flow"] == "24 kg/s"


def test_e2e_phm_agent_self_heals_by_attempt_3() -> None:
    """Mock PHM agent hallucinates Nyquist violation -> BPFO mislabel -> valid BPFI on attempt 3."""
    attempts = {"count": 0}
    phm_guard = build_phm_guard(config=GuardConfig(max_retries=3, circuit_breaker_threshold=2))

    @phm_guard
    def mock_phm_agent(physics_feedback: str | None = None) -> dict:
        attempts["count"] += 1
        if attempts["count"] == 1:
            # Nyquist violation: 650 Hz >= 1000/2 Hz
            return {
                "sampling_freq_hz": 1000.0,
                "fault_freq_hz": 650.0,
                "shaft_freq_hz": 30.0,
                "num_balls": 9,
                "ball_diameter": "7.94 mm",
                "pitch_diameter": "38.5 mm",
                "fault_type": "BPFI",
            }
        if attempts["count"] == 2:
            # Fixes frequency to 162.8 Hz, but mislabels as BPFO (> N_b*f_r/2 = 135 Hz)
            assert "PHM_NYQUIST_VIOLATION" in (physics_feedback or "")
            return {
                "sampling_freq_hz": 2000.0,
                "fault_freq_hz": 162.8,
                "shaft_freq_hz": 30.0,
                "num_balls": 9,
                "ball_diameter": "7.94 mm",
                "pitch_diameter": "38.5 mm",
                "fault_type": "BPFO",
            }
        # Attempt 3: Corrects label to BPFI (theory = 162.84 Hz)
        assert "PHM_BPFO_UPPER_BOUND" in (physics_feedback or "")
        return {
            "sampling_freq_hz": 2000.0,
            "fault_freq_hz": 162.8,
            "shaft_freq_hz": 30.0,
            "num_balls": 9,
            "ball_diameter": "7.94 mm",
            "pitch_diameter": "38.5 mm",
            "fault_type": "BPFI",
        }

    res = mock_phm_agent()
    assert attempts["count"] == 3
    assert res["fault_type"] == "BPFI"


def _run_coro(coro: Coroutine[Any, Any, Any]) -> Any:
    """Drive a pure coroutine deterministically without requiring OS loopback sockets."""
    try:
        while True:
            coro.send(None)
    except StopIteration as exc:
        return exc.value


def test_e2e_async_decorator_self_heals() -> None:
    """Verify @physics_guard works seamlessly with async agent functions."""
    attempts = {"count": 0}

    @physics_guard(
        invariants=(
            thermo_carnot_cop_limit(safety_factor=0.8),
            thermo_sensible_heat_balance(tol=0.05),
        ),
        max_retries=2,
    )
    async def async_chiller_agent(physics_feedback: str | None = None) -> dict:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return {
                "supply_temp": 280.15,
                "return_temp": 285.15,
                "ambient_temp": 308.15,
                "mass_flow": 24.0,
                "cooling_load": 500_000.0,
                "cop": 11.0,  # exceeds Carnot limit
            }
        assert physics_feedback is not None and "INV_CARNOT_COP_EXCEEDED" in physics_feedback
        return {
            "supply_temp": 280.15,
            "return_temp": 285.15,
            "ambient_temp": 308.15,
            "mass_flow": 24.0,
            "cooling_load": 500_000.0,
            "cop": 5.0,
        }

    res = _run_coro(async_chiller_agent())
    assert attempts["count"] == 2
    assert res["cop"] == 5.0


def test_circuit_breaker_trips_on_repeated_identical_hallucination() -> None:
    """If an agent repeats the exact same violation twice, CircuitBreaker halts immediately."""
    attempts = {"count": 0}

    @physics_guard(
        invariants=(fea_static_equilibrium(), fea_rigid_body_motion()),
        max_retries=5,
        circuit_breaker_threshold=2,
    )
    def stubborn_agent(physics_feedback: str | None = None) -> dict:
        attempts["count"] += 1
        return {
            "char_length": 0.2,
            "max_displacement": 50.0,
            "applied_force": -1000.0,
            "reaction_force": 0.0,
        }

    with pytest.raises(CircuitBreakerTripped) as exc_info:
        stubborn_agent()

    assert attempts["count"] == 2
    assert "INV_RIGID_BODY_MOTION" in exc_info.value.signature


def test_exhausted_retries_raises_invariant_violation() -> None:
    """When max_retries=0, an invariant violation raises InvariantViolationError immediately."""

    @physics_guard(
        invariants=(phm_nyquist_limit(), phm_bearing_frequency_bounds()),
        max_retries=0,
    )
    def one_shot_agent() -> dict:
        return {
            "sampling_freq_hz": 1000.0,
            "fault_freq_hz": 700.0,
            "shaft_freq_hz": 30.0,
            "num_balls": 9,
            "fault_type": "BPFI",
        }

    with pytest.raises(InvariantViolationError):
        one_shot_agent()
