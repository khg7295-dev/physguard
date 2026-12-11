"""PhysicsGuard orchestrator and @physics_guard decorator (sync & async)."""

from __future__ import annotations

import inspect
import time
from functools import wraps
from typing import Any, Callable, Mapping, Sequence

from pydantic import BaseModel

from physguard.exceptions import (
    CircuitBreakerTripped,
    DimensionalMismatchError,
    InvariantViolationError,
    SilentFailureDetected,
)
from physguard.feedback import format_feedback_prompt
from physguard.gates.bounds import BoundRule, BoundsGate, MonotonicRule
from physguard.gates.dimensions import DimensionsGate, HomogeneityRule, UnitRule
from physguard.gates.invariants import Invariant, InvariantCallable, InvariantsGate
from physguard.types import CounterExample, GateResult, GateStage, GuardConfig, VerificationReport


def _to_mapping(payload: Any) -> dict[str, Any]:
    if isinstance(payload, BaseModel):
        return payload.model_dump()
    if isinstance(payload, Mapping):
        return dict(payload)
    raise TypeError(f"PhysicsGuard expects a dict/Mapping or Pydantic BaseModel, got {type(payload).__name__}")


def _accepts_kwarg(fn: Callable[..., Any], kwarg_name: str) -> bool:
    sig = inspect.signature(fn)
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD or param.name == kwarg_name:
            return True
    return False


def _raise_for_report(report: VerificationReport) -> None:
    stages = {ce.gate for ce in report.counter_examples}
    msg = report.feedback_prompt or "Deterministic physics verification failed."
    if GateStage.DIMENSIONS in stages:
        raise DimensionalMismatchError(msg, counter_examples=report.counter_examples, report=report)
    if GateStage.INVARIANTS in stages:
        raise InvariantViolationError(msg, counter_examples=report.counter_examples, report=report)
    raise SilentFailureDetected(msg, counter_examples=report.counter_examples, report=report)


class PhysicsGuard:
    """4-gate deterministic physics verification pipeline with self-healing retry loop."""

    def __init__(
        self,
        *,
        bounds: Sequence[BoundRule] = (),
        monotonic: Sequence[MonotonicRule] = (),
        units: Sequence[UnitRule] = (),
        homogeneity: Sequence[HomogeneityRule] = (),
        invariants: Sequence[Invariant | InvariantCallable] = (),
        config: GuardConfig | None = None,
    ) -> None:
        self.config = config or GuardConfig()
        self.bounds_gate = BoundsGate(rules=bounds, monotonic_rules=monotonic)
        self.dimensions_gate = DimensionsGate(
            unit_rules=units,
            homogeneity_rules=homogeneity,
            strict_units=self.config.strict_units,
        )
        self.invariants_gate = InvariantsGate(invariants=invariants)

    def verify(self, payload: Mapping[str, Any] | BaseModel) -> VerificationReport:
        """Run Gates 1 -> 2 -> (1 post-SI) -> 3 -> 4 deterministically (<2ms typical)."""
        t0 = time.perf_counter()
        raw_dict = _to_mapping(payload)
        gate_results: list[GateResult] = []
        all_violations: list[CounterExample] = []

        # Gate 1: Raw numeric bounds, NaN/Inf, monotonicity
        g1 = self.bounds_gate.check(raw_dict)
        gate_results.append(g1)
        all_violations.extend(g1.counter_examples)

        # Gate 2: Pint unit parsing, dimensional homogeneity, scale-trap detection
        g2 = self.dimensions_gate.check(raw_dict)
        gate_results.append(g2)
        all_violations.extend(g2.counter_examples)
        si_values = g2.normalized_values

        # Re-check Gate 1 bounds on fields that were unit-strings converted to SI floats
        converted_fields = {
            k: v
            for k, v in si_values.items()
            if isinstance(raw_dict.get(k), (str, tuple, dict)) and isinstance(v, (int, float))
        }
        if converted_fields and self.bounds_gate.rules:
            g1_post = self.bounds_gate.check(converted_fields)
            if not g1_post.passed:
                gate_results.append(g1_post)
                all_violations.extend(g1_post.counter_examples)

        # Gate 3: Physics invariants & conservation laws (run if Gate 2 produced valid SI numbers)
        if g2.passed:
            g3 = self.invariants_gate.check(si_values, raw_dict)
            gate_results.append(g3)
            all_violations.extend(g3.counter_examples)

        # Gate 4: Deterministic counter-example feedback prompt synthesis
        feedback_prompt = format_feedback_prompt(all_violations)
        total_ms = (time.perf_counter() - t0) * 1000.0

        return VerificationReport(
            passed=len(all_violations) == 0,
            gate_results=tuple(gate_results),
            counter_examples=tuple(all_violations),
            normalized_si=si_values,
            total_elapsed_ms=total_ms,
            feedback_prompt=feedback_prompt,
        )

    def __call__(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        """Decorate a sync or async agent function with self-healing retry & circuit breaker."""
        accepts_feedback = _accepts_kwarg(fn, self.config.feedback_kwarg)

        if inspect.iscoroutinefunction(fn):

            @wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                return await self._run_async(fn, accepts_feedback, args, kwargs)

            return async_wrapper

        @wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            return self._run_sync(fn, accepts_feedback, args, kwargs)

        return sync_wrapper

    def _run_sync(
        self,
        fn: Callable[..., Any],
        accepts_feedback: bool,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> Any:
        last_signature: tuple[str, ...] | None = None
        same_sig_streak = 0
        feedback: str | None = None
        last_report: VerificationReport | None = None
        call_kwargs = dict(kwargs)

        for attempt in range(1, self.config.max_retries + 2):
            if feedback is not None and accepts_feedback:
                call_kwargs[self.config.feedback_kwarg] = feedback

            output = fn(*args, **call_kwargs)
            report = self.verify(output)
            last_report = report

            if report.passed:
                return output

            sig = report.violation_signature
            if sig == last_signature:
                same_sig_streak += 1
            else:
                last_signature = sig
                same_sig_streak = 1

            if same_sig_streak >= self.config.circuit_breaker_threshold and attempt > 1:
                raise CircuitBreakerTripped(
                    f"Circuit breaker tripped after {same_sig_streak} consecutive identical violations: {sig}\n"
                    f"{report.feedback_prompt}",
                    signature=sig,
                    attempts=attempt,
                    counter_examples=report.counter_examples,
                    report=report,
                )

            feedback = report.feedback_prompt
            if attempt > self.config.max_retries:
                if self.config.raise_on_fail:
                    _raise_for_report(report)
                return output

        if last_report is not None and self.config.raise_on_fail:
            _raise_for_report(last_report)
        return None  # pragma: no cover

    async def _run_async(
        self,
        fn: Callable[..., Any],
        accepts_feedback: bool,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> Any:
        last_signature: tuple[str, ...] | None = None
        same_sig_streak = 0
        feedback: str | None = None
        last_report: VerificationReport | None = None
        call_kwargs = dict(kwargs)

        for attempt in range(1, self.config.max_retries + 2):
            if feedback is not None and accepts_feedback:
                call_kwargs[self.config.feedback_kwarg] = feedback

            output = await fn(*args, **call_kwargs)
            report = self.verify(output)
            last_report = report

            if report.passed:
                return output

            sig = report.violation_signature
            if sig == last_signature:
                same_sig_streak += 1
            else:
                last_signature = sig
                same_sig_streak = 1

            if same_sig_streak >= self.config.circuit_breaker_threshold and attempt > 1:
                raise CircuitBreakerTripped(
                    f"Circuit breaker tripped after {same_sig_streak} consecutive identical violations: {sig}\n"
                    f"{report.feedback_prompt}",
                    signature=sig,
                    attempts=attempt,
                    counter_examples=report.counter_examples,
                    report=report,
                )

            feedback = report.feedback_prompt
            if attempt > self.config.max_retries:
                if self.config.raise_on_fail:
                    _raise_for_report(report)
                return output

        if last_report is not None and self.config.raise_on_fail:
            _raise_for_report(last_report)
        return None  # pragma: no cover


def physics_guard(
    *,
    bounds: Sequence[BoundRule] = (),
    monotonic: Sequence[MonotonicRule] = (),
    units: Sequence[UnitRule] = (),
    homogeneity: Sequence[HomogeneityRule] = (),
    invariants: Sequence[Invariant | InvariantCallable] = (),
    max_retries: int = 3,
    circuit_breaker_threshold: int = 2,
    strict_units: bool = True,
    feedback_kwarg: str = "physics_feedback",
    raise_on_fail: bool = True,
) -> PhysicsGuard:
    """Convenience decorator factory for wrapping sync/async AI agent functions."""
    cfg = GuardConfig(
        max_retries=max_retries,
        circuit_breaker_threshold=circuit_breaker_threshold,
        strict_units=strict_units,
        feedback_kwarg=feedback_kwarg,
        raise_on_fail=raise_on_fail,
    )
    return PhysicsGuard(
        bounds=bounds,
        monotonic=monotonic,
        units=units,
        homogeneity=homogeneity,
        invariants=invariants,
        config=cfg,
    )
