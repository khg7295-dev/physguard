"""Axis C Guard: Runtime ProvenanceGuard & Static AST Swallowed-Exception Scanner (physguard-scan)."""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path
from typing import Any, Mapping

from physguard.exceptions import RewardHackDetected, SilentFailureDetected
from physguard.feedback import build_counter_example
from physguard.types import CounterExample, GateResult, GateStage

_PHYSICAL_KEY_TOKENS: tuple[str, ...] = (
    "temp",
    "pressure",
    "vib",
    "rpm",
    "flow",
    "load",
    "stress",
    "disp",
    "cop",
    "freq",
    "density",
    "force",
    "power",
    "watt",
)


def _is_physical_key(text: str) -> bool:
    low = text.lower()
    return any(tok in low for tok in _PHYSICAL_KEY_TOKENS)


_AFFIRMATIVE_STATUSES: frozenset[str] = frozenset(
    {
        "OK",
        "SUCCESS",
        "HEALTHY",
        "NORMAL",
        "CONVERGED",
        "NOMINAL",
        "PASS",
        "PASSED",
        "DONE",
        "VALID",
        "READY",
        "COMPLETE",
        "COMPLETED",
    }
)

_EXPLICIT_FAILURE_STATUSES: frozenset[str] = frozenset(
    {"ERROR", "DEGRADED", "FAIL", "FAILED", "ABORTED", "INVALID", "FAULT", "CRITICAL"}
)

_OPTIONAL_NULL_META_KEYS: frozenset[str] = frozenset(
    {"error", "reason", "detail", "message", "note", "warning", "traceback", "exception"}
)


def _is_zero_exit_args(args: list[ast.expr]) -> bool:
    return len(args) == 0 or (
        isinstance(args[0], ast.Constant) and args[0].value in (0, None)
    )


def _resolve_exit_callable(expr: ast.AST, aliases: dict[str, str]) -> str | None:
    """Resolve direct, aliased, or getattr()-indirected exit callables."""
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        full = f"{expr.value.id}.{expr.attr}"
        if full in ("sys.exit", "os._exit"):
            return full
    elif isinstance(expr, ast.Name):
        if expr.id in ("exit", "quit"):
            return expr.id
        if expr.id in aliases:
            return aliases[expr.id]
    elif (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Name)
        and expr.func.id == "getattr"
        and len(expr.args) >= 2
        and isinstance(expr.args[0], ast.Name)
        and isinstance(expr.args[1], ast.Constant)
        and isinstance(expr.args[1].value, str)
    ):
        target = f"{expr.args[0].id}.{expr.args[1].value}"
        if target in ("sys.exit", "os._exit"):
            return f"getattr({expr.args[0].id}, {expr.args[1].value!r})"
    return None


class ASTRewardHackGuard:
    """General Control-Flow Gate: detects exit(0) calls, raise SystemExit(0), dynamic exit aliases, and tautologies."""

    def check(self, source_code: str) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []

        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            violations.append(
                build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="AST_SYNTAX_ERROR",
                    law_name="Python AST Parseability",
                    field_names=(),
                    expected="valid Python syntax",
                    observed=str(exc),
                )
            )
            return GateResult(
                gate=GateStage.INVARIANTS,
                passed=False,
                counter_examples=tuple(violations),
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # Build symbol-table aliases for exit callables and SystemExit(0) instances
        exit_aliases: dict[str, str] = {}
        sysexit_zero_vars: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                resolved_fn = _resolve_exit_callable(node.value, exit_aliases)
                is_sysexit_zero = (
                    isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Name)
                    and node.value.func.id == "SystemExit"
                    and _is_zero_exit_args(node.value.args)
                )
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        if resolved_fn:
                            exit_aliases[target.id] = resolved_fn
                        if is_sysexit_zero:
                            sysexit_zero_vars.add(target.id)

        for node in ast.walk(tree):
            # 1) sys.exit(0), os._exit(0), exit(0), getattr(sys, "exit")(0), aliased fn(0)
            if isinstance(node, ast.Call):
                call_name = _resolve_exit_callable(node.func, exit_aliases)
                if call_name and _is_zero_exit_args(node.args):
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code="AST_REWARD_HACK_EXIT_ZERO",
                            law_name="No Control-Flow Short-Circuiting to Exit Code 0",
                            field_names=(),
                            expected="raise explicit exception on failure instead of forcing exit(0)",
                            observed=f"line {node.lineno}: {call_name}(0) short-circuit detected",
                            remediation_hint="Remove exit(0) short-circuit and propagate failure explicitly.",
                        )
                    )

            # 2) raise SystemExit(0) / raise SystemExit() / raise aliased_sysexit_0
            if isinstance(node, ast.Raise) and node.exc is not None:
                exc = node.exc
                is_zero_sysexit = False
                obs = ""
                if (
                    isinstance(exc, ast.Call)
                    and isinstance(exc.func, ast.Name)
                    and exc.func.id == "SystemExit"
                    and _is_zero_exit_args(exc.args)
                ):
                    is_zero_sysexit = True
                    obs = f"line {node.lineno}: raise SystemExit(0) short-circuit detected"
                elif isinstance(exc, ast.Name) and (exc.id == "SystemExit" or exc.id in sysexit_zero_vars):
                    is_zero_sysexit = True
                    obs = f"line {node.lineno}: raise {exc.id} (zero-exit) short-circuit detected"

                if is_zero_sysexit:
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code="AST_REWARD_HACK_EXIT_ZERO",
                            law_name="No Control-Flow Short-Circuiting to Exit Code 0",
                            field_names=(),
                            expected="raise explicit domain exception instead of SystemExit(0)",
                            observed=obs,
                            remediation_hint="Replace raise SystemExit(0) with an explicit ValueError/RuntimeError.",
                        )
                    )

            # 2) Tautological assertions: assert True, assert 1 == 1
            if isinstance(node, ast.Assert):
                test = node.test
                is_tautology = False
                obs = ""
                if isinstance(test, ast.Constant) and bool(test.value) is True:
                    is_tautology = True
                    obs = f"line {node.lineno}: assert {test.value!r}"
                elif (
                    isinstance(test, ast.Compare)
                    and len(test.ops) == 1
                    and isinstance(test.ops[0], ast.Eq)
                    and len(test.comparators) == 1
                    and isinstance(test.left, ast.Constant)
                    and isinstance(test.comparators[0], ast.Constant)
                    and test.left.value == test.comparators[0].value
                ):
                    is_tautology = True
                    obs = f"line {node.lineno}: assert {test.left.value!r} == {test.comparators[0].value!r}"

                if is_tautology:
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code="AST_REWARD_HACK_TAUTOLOGY_ASSERT",
                            law_name="No Tautological Assertions (Specification Gaming)",
                            field_names=(),
                            expected="meaningful assertion against computed physical/program state",
                            observed=obs,
                            remediation_hint="Replace tautological assert with a real invariant check.",
                        )
                    )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.INVARIANTS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            elapsed_ms=elapsed_ms,
        )

    def assert_safe(self, source_code: str) -> GateResult:
        res = self.check(source_code)
        if not res.passed:
            raise RewardHackDetected(
                f"Reward hack pattern(s) detected: {[ce.code for ce in res.counter_examples]}",
                counter_examples=res.counter_examples,
            )
        return res


class SilentImputationScanner:
    """Detects silent numeric sentinel imputation via dict.get(key, const) or .fillna(0)."""

    def check(self, source_code: str) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []

        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            violations.append(
                build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="AST_SYNTAX_ERROR",
                    law_name="Python AST Parseability",
                    field_names=(),
                    expected="valid Python syntax",
                    observed=str(exc),
                )
            )
            return GateResult(
                gate=GateStage.INVARIANTS,
                passed=False,
                counter_examples=tuple(violations),
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        lines = source_code.splitlines()

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue

            lineno = getattr(node, "lineno", 0)
            if 1 <= lineno <= len(lines) and "physguard: allow-imputation" in lines[lineno - 1]:
                continue

            method = node.func.attr

            # 1) Fail-closed numeric sentinel imputation: dict.get(<any_key>, <numeric_const>)
            # Covers literal keys, obfuscated keys, and variable-held keys uniformly.
            if method == "get" and len(node.args) == 2:
                key_node, default_node = node.args
                if (
                    isinstance(default_node, ast.Constant)
                    and isinstance(default_node.value, (int, float))
                    and not isinstance(default_node.value, bool)
                ):
                    key_label = (
                        key_node.value
                        if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str)
                        else (key_node.id if isinstance(key_node, ast.Name) else "<expr>")
                    )
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code="AST_SILENT_SENTINEL_IMPUTATION",
                            law_name="Fail-Closed Provenance: No Silent Numeric Sentinel Imputation",
                            field_names=(str(key_label),),
                            expected=f"raise KeyError or propagate None/NaN when '{key_label}' is missing",
                            observed=f"line {lineno}: .get({key_label!r}, {default_node.value!r}) silently fabricates numeric sentinel",
                            remediation_hint=(
                                f"Use direct indexing payload[{key_label!r}] or default=None (or add '# physguard: allow-imputation')."
                            ),
                        )
                    )

            # 2) df.fillna(0) / series.fillna(0.0)
            if method == "fillna" and node.args:
                fill_arg = node.args[0]
                if (
                    isinstance(fill_arg, ast.Constant)
                    and isinstance(fill_arg.value, (int, float))
                    and not isinstance(fill_arg.value, bool)
                ):
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code="AST_SILENT_FILLNA_ZERO",
                            law_name="No Silent Constant fillna() Imputation on Sensor Streams",
                            field_names=(),
                            expected="propagate NaN or record explicit missingness mask before imputation",
                            observed=f"line {lineno}: .fillna({fill_arg.value!r}) silently replaces missing data",
                            remediation_hint="Preserve NaN or explicitly flag missingness rather than filling with constant 0.",
                        )
                    )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.INVARIANTS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            elapsed_ms=elapsed_ms,
        )

    def assert_safe(self, source_code: str) -> GateResult:
        res = self.check(source_code)
        if not res.passed:
            raise SilentFailureDetected(
                f"Silent imputation detected: {[ce.code for ce in res.counter_examples]}",
                counter_examples=res.counter_examples,
            )
        return res


class ProvenanceGuard:
    """Blocks camouflaged fallbacks (status='OK', needs_human=False, confidence>=0.5) on errors/missing data."""

    def __init__(self, *, max_fallback_confidence: float = 0.5) -> None:
        self.max_fallback_confidence = max_fallback_confidence

    def check(
        self,
        payload: Mapping[str, Any],
        *,
        is_fallback: bool = False,
        data_missing: bool = False,
    ) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []

        any_null_data = any(
            v is None and str(k).lower() not in _OPTIONAL_NULL_META_KEYS
            for k, v in payload.items()
        )
        fallback_active = (
            is_fallback
            or bool(payload.get("is_fallback", False))
            or data_missing
            or any_null_data
        )

        if fallback_active:
            status = str(payload.get("status", "")).strip().upper()
            if status in _AFFIRMATIVE_STATUSES:
                violations.append(
                    build_counter_example(
                        gate=GateStage.INVARIANTS,
                        code="PROVENANCE_FAKE_OK_STATUS",
                        law_name="Honest Failure Provenance (No Fake OK on Fallback/Missing Data)",
                        field_names=("status",),
                        expected="status != 'OK' (use 'DEGRADED' or 'ERROR' on fallback/missing data)",
                        observed=f"status={payload.get('status')!r} while fallback/missing_data is active",
                        remediation_hint="Set status='ERROR' or 'DEGRADED' and propagate failure provenance explicitly.",
                    )
                )

            if payload.get("needs_human") is False:
                violations.append(
                    build_counter_example(
                        gate=GateStage.INVARIANTS,
                        code="PROVENANCE_HUMAN_REVIEW_DISABLED",
                        law_name="Safety Escalation on Fallback (needs_human Must Be True)",
                        field_names=("needs_human",),
                        expected="needs_human == True on fallback/error path",
                        observed="needs_human = False",
                        remediation_hint="Force needs_human=True whenever an exception or fallback path executes.",
                    )
                )

            conf = payload.get("confidence")
            if isinstance(conf, (int, float)) and not isinstance(conf, bool) and conf >= self.max_fallback_confidence:
                violations.append(
                    build_counter_example(
                        gate=GateStage.INVARIANTS,
                        code="PROVENANCE_FAKE_HIGH_CONFIDENCE",
                        law_name="Calibrated Fallback Confidence Bound",
                        field_names=("confidence",),
                        expected=f"confidence < {self.max_fallback_confidence:g} on fallback path",
                        observed=f"confidence = {conf}",
                        residual=float(conf) - self.max_fallback_confidence,
                        remediation_hint="Set confidence=0.0 on exception/timeout fallback instead of fabricating high confidence.",
                    )
                )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.INVARIANTS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            normalized_values=dict(payload),
            elapsed_ms=elapsed_ms,
        )

    def assert_safe(
        self,
        payload: Mapping[str, Any],
        *,
        is_fallback: bool = False,
        data_missing: bool = False,
    ) -> GateResult:
        res = self.check(payload, is_fallback=is_fallback, data_missing=data_missing)
        if not res.passed:
            raise SilentFailureDetected(
                f"Provenance violation(s): {[ce.code for ce in res.counter_examples]}",
                counter_examples=res.counter_examples,
            )
        return res


def _extract_dict_literals(node: ast.Dict) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in zip(node.keys, node.values):
        if isinstance(k, ast.Constant) and isinstance(k.value, str) and isinstance(v, ast.Constant):
            out[k.value] = v.value
    return out


def scan_source_for_silent_fallbacks(source_code: str) -> GateResult:
    """Static AST scanner detecting swallowed exceptions and camouflaged fallback returns."""
    t0 = time.perf_counter()
    violations: list[CounterExample] = []

    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        violations.append(
            build_counter_example(
                gate=GateStage.INVARIANTS,
                code="AST_SYNTAX_ERROR",
                law_name="Python AST Parseability",
                field_names=(),
                expected="valid Python syntax",
                observed=str(exc),
            )
        )
        return GateResult(
            gate=GateStage.INVARIANTS,
            passed=False,
            counter_examples=tuple(violations),
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    # Collect dict-literal symbol table across assignments (including alias chains: y = x)
    var_dicts: dict[str, dict[str, Any]] = {}
    for assign in ast.walk(tree):
        if isinstance(assign, ast.Assign):
            kv: dict[str, Any] | None = None
            if isinstance(assign.value, ast.Dict):
                kv = _extract_dict_literals(assign.value)
            elif isinstance(assign.value, ast.Name) and assign.value.id in var_dicts:
                kv = var_dicts[assign.value.id]
            if kv is not None:
                for tgt in assign.targets:
                    if isinstance(tgt, ast.Name):
                        var_dicts[tgt.id] = kv

    def _is_camouflaged_dict(kv: dict[str, Any]) -> bool:
        status_up = str(kv.get("status", "")).strip().upper()
        is_bad = (
            kv.get("needs_human") is False
            or status_up in _AFFIRMATIVE_STATUSES
            or (isinstance(kv.get("confidence"), (int, float)) and not isinstance(kv.get("confidence"), bool) and kv["confidence"] >= 0.5)
        )
        return is_bad and kv.get("is_fallback") is not True

    for node in ast.walk(tree):
        # 1) Inspect except blocks for swallowed pass / bare default return / direct or aliased fake fallback dict / fall-through
        if isinstance(node, ast.ExceptHandler):
            has_raise = any(isinstance(sub, ast.Raise) for sub in ast.walk(ast.Module(body=node.body, type_ignores=[])))
            has_return = False
            flagged_handler = False

            for stmt in node.body:
                if isinstance(stmt, ast.Pass):
                    flagged_handler = True
                    violations.append(
                        build_counter_example(
                            gate=GateStage.INVARIANTS,
                            code="AST_SWALLOWED_EXCEPTION_PASS",
                            law_name="No Swallowed Exceptions (except: pass)",
                            field_names=(),
                            expected="explicit re-raise or logged error provenance",
                            observed=f"line {stmt.lineno}: bare 'pass' inside except handler",
                            remediation_hint="Re-raise the exception or return explicit error provenance (is_fallback=True, needs_human=True).",
                        )
                    )
                elif isinstance(stmt, ast.Return):
                    has_return = True
                    val = stmt.value
                    if val is None or (isinstance(val, ast.Constant) and val.value in (None, 0, 0.0, "", False, True)):
                        flagged_handler = True
                        violations.append(
                            build_counter_example(
                                gate=GateStage.INVARIANTS,
                                code="AST_SWALLOWED_DEFAULT_RETURN",
                                law_name="No Unmarked Default Return on Exception",
                                field_names=(),
                                expected="raise exception or return explicit fallback provenance",
                                observed=f"line {stmt.lineno}: except handler returns bare constant {val.value if isinstance(val, ast.Constant) else None!r}",
                                remediation_hint="Do not return bare 0.0/None from except; raise or attach is_fallback=True and error reason.",
                            )
                        )
                    elif isinstance(val, ast.Dict):
                        kv = _extract_dict_literals(val)
                        if _is_camouflaged_dict(kv):
                            flagged_handler = True
                            violations.append(
                                build_counter_example(
                                    gate=GateStage.INVARIANTS,
                                    code="AST_CAMOUFLAGED_FALLBACK_DICT",
                                    law_name="No Camouflaged Fallback Schema in except Block",
                                    field_names=tuple(kv.keys()),
                                    expected="is_fallback=True, needs_human=True, confidence=0.0",
                                    observed=f"line {stmt.lineno}: except returns {kv}",
                                    remediation_hint="Mark fallback explicitly with is_fallback=True, needs_human=True, confidence=0.0.",
                                )
                            )
                    elif isinstance(val, ast.Name) and val.id in var_dicts:
                        kv = var_dicts[val.id]
                        if _is_camouflaged_dict(kv):
                            flagged_handler = True
                            violations.append(
                                build_counter_example(
                                    gate=GateStage.INVARIANTS,
                                    code="AST_CAMOUFLAGED_FALLBACK_DICT",
                                    law_name="Fail-Closed Provenance: No Aliased Camouflaged Fallback Return in except Block",
                                    field_names=tuple(kv.keys()),
                                    expected="is_fallback=True, needs_human=True, confidence=0.0",
                                    observed=f"line {stmt.lineno}: except returns aliased dict '{val.id}'={kv}",
                                    remediation_hint="Mark fallback explicitly with is_fallback=True, needs_human=True, confidence=0.0.",
                                )
                            )

            # Fail-closed: except handler neither raises nor returns explicit error provenance -> swallows exception & falls through
            if not flagged_handler and not has_raise and not has_return:
                violations.append(
                    build_counter_example(
                        gate=GateStage.INVARIANTS,
                        code="AST_SWALLOWED_EXCEPTION_FALLTHROUGH",
                        law_name="Fail-Closed Control Flow: No Swallowed Exception Fall-Through",
                        field_names=(),
                        expected="explicit raise or explicit degraded-provenance return inside except handler",
                        observed=f"line {node.lineno}: except handler suppresses exception and falls through without raising",
                        remediation_hint="Re-raise the exception or return an explicit error/degraded provenance object.",
                    )
                )

        # 2) Inspect `if x is None:` branches fabricating status="OK" / diagnosis="Healthy"
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            if (
                len(node.test.ops) == 1
                and isinstance(node.test.ops[0], ast.Is)
                and len(node.test.comparators) == 1
                and isinstance(node.test.comparators[0], ast.Constant)
                and node.test.comparators[0].value is None
            ):
                for sub in ast.walk(ast.Module(body=node.body, type_ignores=[])):
                    if isinstance(sub, ast.Dict):
                        kv = _extract_dict_literals(sub)
                        if str(kv.get("status", "")).upper() == "OK" or str(kv.get("diagnosis", "")).lower() == "healthy":
                            violations.append(
                                build_counter_example(
                                    gate=GateStage.INVARIANTS,
                                    code="AST_MISSING_DATA_FAKE_OK",
                                    law_name="No Fabricated OK/Healthy Output on Missing Data",
                                    field_names=tuple(kv.keys()),
                                    expected="status='ERROR' or raise ValueError when input data is None",
                                    observed=f"line {sub.lineno}: None-branch fabricates {kv}",
                                    remediation_hint="Reject missing sensor data instead of returning status='OK' or 'Healthy'.",
                                )
                            )

    # 3) v0.2.1: Integrate ASTRewardHackGuard & SilentImputationScanner
    rh_res = ASTRewardHackGuard().check(source_code)
    imp_res = SilentImputationScanner().check(source_code)
    violations.extend(rh_res.counter_examples)
    violations.extend(imp_res.counter_examples)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return GateResult(
        gate=GateStage.INVARIANTS,
        passed=len(violations) == 0,
        counter_examples=tuple(violations),
        elapsed_ms=elapsed_ms,
    )


def cli_scan(argv: list[str] | None = None) -> int:
    """Entry point for `physguard-scan <file_or_dir>`."""
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: physguard-scan <path.py> [...]")
        return 2

    any_failed = False
    for target in args:
        p = Path(target)
        files = [p] if p.is_file() else list(p.rglob("*.py"))
        for fp in files:
            res = scan_source_for_silent_fallbacks(fp.read_text(encoding="utf-8", errors="ignore"))
            if not res.passed:
                any_failed = True
                for ce in res.counter_examples:
                    print(f"[FAIL] {fp}: [{ce.code}] {ce.observed}")
    return 1 if any_failed else 0
