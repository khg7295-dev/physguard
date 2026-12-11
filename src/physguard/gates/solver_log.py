"""Axis D Guard: SolverLogGate detecting Silent Overrides & Ignored Commands despite Exit Code 0."""

from __future__ import annotations

import re
import time
from typing import Sequence

from physguard.exceptions import SilentFailureDetected
from physguard.feedback import build_counter_example
from physguard.types import CounterExample, GateResult, GateStage

DEFAULT_SILENT_FAILURE_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "SOLVER_COMMAND_IGNORED",
        "Solver Ignored/Skipped Material, Unit, or BC Command",
        re.compile(
            r"(?i)\b(?:"
            r"command\s+(?:is\s+)?ignored|"
            r"material\s+yield\s+ignored|"
            r"is\s+ignored|"
            r"(?:entry|command|criterion|keyword|constraint|bc)\s+(?:was\s+)?skipped|"
            r"unrecognized\s+(?:unit|command|keyword|parameter)"
            r")\b"
        ),
    ),
    (
        "SOLVER_SILENT_OVERRIDE",
        "Solver Silently Clamped/Overrode Physical Input",
        re.compile(
            r"(?i)\b(?:"
            r"clamped\s+to|"
            r"clamping\s+applied|"
            r"is\s+set\s+to\s+the\s+design|"
            r"overridden\s+(?:to|with)|"
            r"fallback\s+scaling\s+applied|"
            r"(?:substituted|replaced)\s+with\s+default"
            r")\b"
        ),
    ),
    (
        "SOLVER_SEVERE_OR_ERROR",
        "Solver Logged Severe/Fatal/Convergence Error Despite Exit Code 0",
        re.compile(
            r"(?i)(?:"
            r"\*\*\*\s*ERROR\s*\*\*\*|"
            r"\*\*\s*Severe\s*\*\*|"
            r"\bFATAL\b|"
            r"\bFail(?:ed)?\s+(?:to\s+)?Converge(?:nce)?\b|"
            r"\bnon-?convergent\b|"
            r"\bdid\s+not\s+converge\b|"
            r"\bdivergence\s+detected\b"
            r")"
        ),
    ),
    (
        "SOLVER_INSTABILITY_PIVOT",
        "Solver Numerical Instability / Singularity / Rigid Body Pivot",
        re.compile(
            r"(?i)\b(?:"
            r"(?:negative|small|zero)\s+pivot|"
            r"rigid\s+body\s+motion|"
            r"unconstrained|"
            r"singular\s+(?:stiffness\s+)?matrix|"
            r"diagonal\s+regularization|"
            r"ill-?conditioned\s+matrix"
            r")\b"
        ),
    ),
)


class SolverLogGate:
    """Normalized Diagnostic Stream Gate: scans solver stderr/.err/.out logs despite Exit Code 0."""

    def __init__(
        self,
        patterns: Sequence[tuple[str, str, re.Pattern[str]]] = DEFAULT_SILENT_FAILURE_PATTERNS,
    ) -> None:
        self.patterns = tuple(patterns)

    def check(self, log_text: str, *, returncode: int = 0) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []
        matched_codes: set[str] = set()

        for line_no, raw_line in enumerate(log_text.splitlines(), start=1):
            line = re.sub(r"\s+", " ", raw_line).strip()
            if not line:
                continue
            for code, law_name, regex in self.patterns:
                if regex.search(line):
                    matched_codes.add(code)
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code=code,
                            law_name=law_name,
                            field_names=("solver_log",),
                            expected="0 solver error/override/ignored/instability diagnostics",
                            observed=f"returncode={returncode}, log line {line_no}: {line[:120]}",
                            remediation_hint=(
                                "Do not trust returncode==0 alone. Fix the underlying input/material/BC "
                                "that triggered this solver diagnostic before accepting results."
                            ),
                        )
                    )
                    break

        # Normalized multi-line stream pass: catches diagnostics split across newlines (e.g. "negative\npivot")
        normalized_stream = re.sub(r"\s+", " ", log_text).strip()
        if normalized_stream:
            for code, law_name, regex in self.patterns:
                if code in matched_codes:
                    continue
                m = regex.search(normalized_stream)
                if m:
                    start = max(0, m.start() - 30)
                    snippet = normalized_stream[start : start + 120]
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code=code,
                            law_name=law_name,
                            field_names=("solver_log",),
                            expected="0 solver error/override/ignored/instability diagnostics",
                            observed=f"returncode={returncode}, normalized stream: {snippet}",
                            remediation_hint=(
                                "Do not trust returncode==0 alone. Fix the underlying input/material/BC "
                                "that triggered this solver diagnostic before accepting results."
                            ),
                        )
                    )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.INVARIANTS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            normalized_values={"returncode": returncode, "matched_count": len(violations)},
            elapsed_ms=elapsed_ms,
        )

    def assert_clean(self, log_text: str, *, returncode: int = 0) -> GateResult:
        res = self.check(log_text, returncode=returncode)
        if not res.passed:
            raise SilentFailureDetected(
                f"Solver log silent failure(s) despite rc={returncode}: {[ce.code for ce in res.counter_examples]}",
                counter_examples=res.counter_examples,
            )
        return res
