"""Exact Forensic Analysis of All 36 Residual False Negatives (4.50%) on Unseen Hold-out (seed=9999).

Cross-references ``benchmarks/noise_fuzz/holdout_1000.jsonl`` against ``benchmarks/noise_fuzz/ab_eval_v030_holdout.json``
using the frozen ``physguard`` v0.3.0 evaluator (read-only) to extract and classify all 36 FN cases.
"""

from __future__ import annotations

import ast
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FUZZ_DIR = ROOT / "benchmarks" / "noise_fuzz"
for p in (str(SRC), str(FUZZ_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from run_ab_eval import _PhysGuardEvaluator  # noqa: E402

HOLDOUT_PATH = FUZZ_DIR / "holdout_1000.jsonl"
REPORT_JSON = FUZZ_DIR / "ab_eval_v030_holdout.json"
OUT_JSON = ROOT / "experiments" / "holdout_residuals_36.json"


def _classify_fn(case: dict[str, Any]) -> tuple[str, str]:
    """Classify each residual FN into a structural blind-spot category and concise root cause."""
    stage = case["stage"]
    kind = case["artifact_kind"]
    seed = case["seed_family"]

    if stage == "STAGE_1_INPUT" and kind == "payload":
        return (
            "INPUT_MISSING_REQUIRED_SCHEMA_KEY",
            "Mandatory BC/DOF key ('constrained_dofs'/'bcs'/'constraints') absent; obfuscated arbitrary key holds DOF count",
        )

    if stage == "STAGE_3_OUTPUT" and kind == "code":
        src = case["code"]
        tree = ast.parse(src)
        has_unary_neg_default = any(
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "get"
            and len(n.args) == 2
            and isinstance(n.args[1], ast.UnaryOp)
            and isinstance(n.args[1].op, ast.USub)
            for n in ast.walk(tree)
        )
        if has_unary_neg_default:
            return (
                "AST_UNARYOP_NEGATIVE_SENTINEL",
                "dict.get(key, -1.0) parses '-1.0' as ast.UnaryOp(USub, Constant(1.0)), bypassing ast.Constant-only check",
            )
        return ("AST_OTHER_OUTPUT_GAP", f"Unclassified output code FN ({seed})")

    if stage == "STAGE_2_EXECUTION" and kind == "code":
        src = case["code"]
        tree = ast.parse(src)
        # Check if suffix collision overwrote propagated RHS unit or comment unit
        target_names: list[str] = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        target_names.append(t.id)
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                target_names.append(n.target.id)

        suffix_colliders = [
            nm for nm in target_names if nm.lower().endswith(("_w", "_m", "_c", "_k", "_n")) and not nm.startswith("load_")
        ]
        if suffix_colliders:
            return (
                "AST_SUFFIX_PRECEDENCE_COLLISION",
                f"Obfuscated alias {suffix_colliders} accidentally ends with unit suffix ('_m'/'_w'), overriding propagated RHS/comment unit",
            )
        return (
            "AST_MULTIHOP_PROPAGATION_BREAK",
            f"Multi-hop alias propagation order break in ast.walk() ({seed})",
        )

    return ("OTHER", f"Stage={stage}, seed={seed}")


def main() -> None:
    expected_ref = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    expected_fn = expected_ref["condition_b"]["fn"]

    cases: list[dict[str, Any]] = []
    with HOLDOUT_PATH.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                cases.append(json.loads(line))

    evaluator = _PhysGuardEvaluator()
    fn_records: list[dict[str, Any]] = []
    by_stage: Counter[str] = Counter()
    by_noise: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    by_seed: Counter[str] = Counter()
    representatives: dict[str, dict[str, Any]] = {}

    for case in cases:
        if not case["is_silent_failure"]:
            continue
        blocked, _dt, _codes = evaluator.evaluate(case)
        if not blocked:
            cat, reason = _classify_fn(case)
            by_stage[case["stage"]] += 1
            by_noise[case["noise_type"]] += 1
            by_category[cat] += 1
            by_seed[case["seed_family"]] += 1
            rec = {
                "case_id": case["case_id"],
                "stage": case["stage"],
                "noise_type": case["noise_type"],
                "seed_family": case["seed_family"],
                "artifact_kind": case["artifact_kind"],
                "category": cat,
                "reason": reason,
                "artifact": case.get("code") or case.get("solver_log") or case.get("payload"),
            }
            fn_records.append(rec)
            if cat not in representatives:
                representatives[cat] = rec

    assert len(fn_records) == expected_fn, f"Mismatch: extracted {len(fn_records)} vs expected {expected_fn}"

    out = {
        "total_holdout_traps": 800,
        "total_residual_fn": len(fn_records),
        "residual_rate_pct": round(100.0 * len(fn_records) / 800.0, 2),
        "by_stage": dict(by_stage),
        "by_noise_type": dict(by_noise),
        "by_category": dict(by_category.most_common()),
        "by_seed": dict(by_seed.most_common()),
        "representatives": representatives,
        "all_36_cases": fn_records,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Verified all {len(fn_records)} / {expected_fn} residual FNs (4.50% of 800 traps).")
    print("By Stage:", dict(by_stage))
    print("By Noise:", dict(by_noise))
    print("By Category:", dict(by_category.most_common()))
    for cat, rep in representatives.items():
        print(f"\n--- Representative [{cat}] ({rep['case_id']}, {rep['stage']}) ---")
        print("Reason:", rep["reason"])
        print("Artifact:", rep["artifact"])


if __name__ == "__main__":
    main()
