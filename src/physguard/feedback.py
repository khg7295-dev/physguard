"""Gate 4: Deterministic Counter-Example Feedback Synthesizer."""

from __future__ import annotations

from typing import Sequence

from physguard.types import CounterExample, GateStage


def build_counter_example(
    *,
    gate: GateStage,
    code: str,
    law_name: str,
    field_names: Sequence[str],
    expected: str,
    observed: str,
    residual: float | None = None,
    remediation_hint: str = "",
) -> CounterExample:
    """Create a canonical CounterExample payload."""
    return CounterExample(
        gate=gate,
        code=code,
        law_name=law_name,
        field_names=tuple(field_names),
        expected=expected,
        observed=observed,
        residual=residual,
        remediation_hint=remediation_hint,
    )


def format_feedback_prompt(counter_examples: Sequence[CounterExample]) -> str:
    """Render deterministic physical counter-examples into an LLM-ready correction prompt."""
    if not counter_examples:
        return ""

    lines = [
        "[PHYSICS_GUARD_VIOLATION] Output rejected by deterministic physics verifier (Exit Code 0 Silent Failure blocked):"
    ]
    for idx, ce in enumerate(counter_examples, start=1):
        fields_str = ", ".join(ce.field_names) if ce.field_names else "global"
        residual_str = f" | residual={ce.residual:.6g}" if ce.residual is not None else ""
        hint_str = f" | remediation={ce.remediation_hint}" if ce.remediation_hint else ""
        lines.append(
            f"{idx}. [{ce.code}] ({ce.gate.value}) {ce.law_name} "
            f"| fields=[{fields_str}] "
            f"| observed={ce.observed} "
            f"| expected={ce.expected}"
            f"{residual_str}"
            f"{hint_str}"
        )
    lines.append(
        "Action required: Recompute and return a physically consistent output that strictly satisfies every constraint above."
    )
    return "\n".join(lines)
