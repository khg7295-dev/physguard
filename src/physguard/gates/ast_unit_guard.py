"""Axis A Guard: AST-based Unit Scale & Nonlinear Temperature (degC^4) Static/Dynamic Checker."""

from __future__ import annotations

import ast
import re
import time
from typing import Any

from physguard.exceptions import DimensionalMismatchError
from physguard.feedback import build_counter_example
from physguard.types import CounterExample, GateResult, GateStage

_COMMENT_UNIT_RE = re.compile(r"#\s*(kW|MW|mW|W|mm|cm|km|m|GPa|MPa|kPa|Pa|kN|N|degC|°C|C|K)\b")

_SUFFIX_TO_UNIT: tuple[tuple[str, str], ...] = (
    ("_mw", "MW"),
    ("_kw", "kW"),
    ("_w", "W"),
    ("_mm", "mm"),
    ("_cm", "cm"),
    ("_km", "km"),
    ("_m", "m"),
    ("_gpa", "GPa"),
    ("_mpa", "MPa"),
    ("_kpa", "kPa"),
    ("_pa", "Pa"),
    ("_kn", "kN"),
    ("_n", "N"),
    ("_degc", "degC"),
    ("_c", "degC"),
    ("_k", "K"),
)

_UNIT_FAMILY: dict[str, str] = {
    "MW": "power",
    "kW": "power",
    "mW": "power",
    "W": "power",
    "km": "length",
    "m": "length",
    "cm": "length",
    "mm": "length",
    "GPa": "pressure",
    "MPa": "pressure",
    "kPa": "pressure",
    "Pa": "pressure",
    "kN": "force",
    "N": "force",
    "degC": "temperature",
    "°C": "temperature",
    "C": "temperature",
    "K": "temperature",
}


def _infer_unit_from_name(name: str) -> str | None:
    low = name.lower()
    for suffix, unit in _SUFFIX_TO_UNIT:
        if low.endswith(suffix):
            return unit
    return None


def _extract_numeric_literal(node: ast.AST) -> float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, (ast.UAdd, ast.USub))
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, (int, float))
        and not isinstance(node.operand.value, bool)
    ):
        val = float(node.operand.value)
        return -val if isinstance(node.op, ast.USub) else val
    return None


def _has_stefan_boltzmann_context(tree: ast.AST) -> bool:
    """Detect presence of Stefan-Boltzmann constant (~5.67e-8) or radiation context in AST."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            if 5.6e-8 <= node.value <= 5.75e-8:
                return True
        elif isinstance(node, ast.Name) and node.id.lower() in ("sigma", "sigma_sb", "stefan_boltzmann"):
            return True
    return False


def _collect_symbol_table(source: str, tree: ast.AST) -> tuple[dict[str, str], dict[str, float]]:
    """Infer & propagate physical unit proof-tags and scalar literals across AST assignments."""
    lines = source.splitlines()
    var_units: dict[str, str] = {}
    var_literals: dict[str, float] = {}

    def _infer_expr_unit(expr: ast.AST) -> str | None:
        if isinstance(expr, ast.Name):
            return var_units.get(expr.id) or _infer_unit_from_name(expr.id)
        names = _extract_names(expr)
        units = {u for n in names if (u := var_units.get(n) or _infer_unit_from_name(n))}
        if len(units) == 1:
            return next(iter(units))
        return None

    def _infer_expr_literal(expr: ast.AST) -> float | None:
        lit = _extract_numeric_literal(expr)
        if lit is not None:
            return lit
        if isinstance(expr, ast.Name) and expr.id in var_literals:
            return var_literals[expr.id]
        return None

    def _bind_target(target: ast.AST, value: ast.AST | None, comment_unit: str | None) -> None:
        if isinstance(target, ast.Name):
            rhs_unit = _infer_expr_unit(value) if value is not None else None
            # RHS Provenance > Suffix Heuristic: explicit inline comment or propagated RHS unit
            # always takes precedence over LHS variable-name suffix guessing.
            inferred = comment_unit or rhs_unit or _infer_unit_from_name(target.id)
            if inferred:
                var_units[target.id] = inferred
            if value is not None:
                lit = _infer_expr_literal(value)
                if lit is not None:
                    var_literals[target.id] = lit
        elif isinstance(target, (ast.Tuple, ast.List)):
            val_elts = value.elts if isinstance(value, (ast.Tuple, ast.List)) else []
            for idx, elt in enumerate(target.elts):
                sub_val = val_elts[idx] if idx < len(val_elts) else None
                _bind_target(elt, sub_val, comment_unit)

    # Multi-pass propagation in source order over Assign / AnnAssign to resolve alias chains (a -> b -> c)
    assign_nodes = sorted(
        (n for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.AnnAssign))),
        key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)),
    )
    for _ in range(3):
        for node in assign_nodes:
            lineno = getattr(node, "lineno", 0)
            comment_unit: str | None = None
            if 1 <= lineno <= len(lines):
                m = _COMMENT_UNIT_RE.search(lines[lineno - 1])
                if m:
                    comment_unit = m.group(1)
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    _bind_target(target, node.value, comment_unit)
            elif isinstance(node, ast.AnnAssign):
                _bind_target(node.target, node.value, comment_unit)

    # Seed any remaining referenced names that carry explicit suffixes
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in var_units:
            inferred = _infer_unit_from_name(node.id)
            if inferred:
                var_units[node.id] = inferred

    return var_units, var_literals


def _extract_names(node: ast.AST) -> list[str]:
    return [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]


class ASTUnitGuard:
    """Inspects Python AST BinOp (+, -, **) for mixed unit scales (kW+W, mm+m) and degC**4 traps."""

    def check(self, source_code: str) -> GateResult:
        t0 = time.perf_counter()
        violations: list[CounterExample] = []

        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            violations.append(
                build_counter_example(
                    gate=GateStage.DIMENSIONS,
                    code="AST_SYNTAX_ERROR",
                    law_name="Python AST Parseability",
                    field_names=(),
                    expected="valid Python syntax",
                    observed=str(exc),
                    remediation_hint="Fix syntax errors before unit analysis.",
                )
            )
            return GateResult(
                gate=GateStage.DIMENSIONS,
                passed=False,
                counter_examples=tuple(violations),
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        var_units, var_literals = _collect_symbol_table(source_code, tree)
        has_sb_ctx = _has_stefan_boltzmann_context(tree)

        for node in ast.walk(tree):
            if not isinstance(node, ast.BinOp):
                continue

            # 1) A2: Additive scale mismatch (e.g., kW + W, mm + m, MPa + Pa) via alias-propagated units
            if isinstance(node.op, (ast.Add, ast.Sub)):
                left_names = _extract_names(node.left)
                right_names = _extract_names(node.right)
                left_units = {var_units[n] for n in left_names if n in var_units}
                right_units = {var_units[n] for n in right_names if n in var_units}

                for lu in left_units:
                    for ru in right_units:
                        if lu != ru and _UNIT_FAMILY.get(lu) == _UNIT_FAMILY.get(ru) and _UNIT_FAMILY.get(lu):
                            violations.append(
                                build_counter_example(
                                    gate=GateStage.DIMENSIONS,
                                    code="AST_MIXED_UNIT_SCALE",
                                    law_name="Additive Dimensional & Scale Consistency",
                                    field_names=tuple(sorted(set(left_names + right_names))),
                                    expected=f"identical unit scale on both operands (normalize '{lu}' and '{ru}' to SI)",
                                    observed=f"line {node.lineno}: '{lu}' combined with '{ru}' without conversion",
                                    remediation_hint=(
                                        f"Convert both operands to a single SI unit (e.g., W or m) via Pint before +/-."
                                    ),
                                )
                            )

            # 2) A3: Stefan-Boltzmann T**4 using Celsius or unverified low-magnitude scalar without Kelvin proof-tag
            if isinstance(node.op, ast.Pow):
                exp_val: float | None = None
                if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)):
                    exp_val = float(node.right.value)
                if exp_val == 4.0:
                    base_names = _extract_names(node.left)
                    for bname in base_names:
                        unit = var_units.get(bname)
                        if unit in ("degC", "°C", "C"):
                            violations.append(
                                build_counter_example(
                                    gate=GateStage.DIMENSIONS,
                                    code="AST_CELSIUS_RADIATION_POW4",
                                    law_name="Stefan-Boltzmann Law (Absolute Kelvin Required for T^4)",
                                    field_names=(bname,),
                                    expected=f"convert '{bname}' to Kelvin (T_K = T_C + 273.15) before raising to **4",
                                    observed=f"line {node.lineno}: Celsius variable '{bname}' ({unit}) raised to **4",
                                    remediation_hint=(
                                        f"Replace '{bname}**4' with '({bname} + 273.15)**4' for thermal radiation."
                                    ),
                                )
                            )
                        elif (
                            has_sb_ctx
                            and unit != "K"
                            and bname in var_literals
                            and -50.0 <= var_literals[bname] < 200.0
                        ):
                            violations.append(
                                build_counter_example(
                                    gate=GateStage.DIMENSIONS,
                                    code="AST_CELSIUS_RADIATION_POW4",
                                    law_name="Stefan-Boltzmann Proof-Tag Enforcement (Kelvin Provenance Required for T^4)",
                                    field_names=(bname,),
                                    expected=f"explicit Kelvin proof-tag ('_k' or '# K') and absolute temperature >= 200 K for '{bname}**4'",
                                    observed=(
                                        f"line {node.lineno}: untagged scalar '{bname}'={var_literals[bname]} "
                                        "raised to **4 in Stefan-Boltzmann radiation context"
                                    ),
                                    remediation_hint=(
                                        f"Convert '{bname}' to Kelvin (+ 273.15) and tag with '_k' or '# K'."
                                    ),
                                )
                            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return GateResult(
            gate=GateStage.DIMENSIONS,
            passed=len(violations) == 0,
            counter_examples=tuple(violations),
            normalized_values={"inferred_units": var_units},
            elapsed_ms=elapsed_ms,
        )

    def assert_safe(self, source_code: str) -> GateResult:
        res = self.check(source_code)
        if not res.passed:
            raise DimensionalMismatchError(
                f"AST unit violation(s): {[ce.code for ce in res.counter_examples]}",
                counter_examples=res.counter_examples,
            )
        return res
