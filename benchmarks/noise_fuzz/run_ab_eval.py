"""Hold-out A/B Evaluation & Stage/Noise Attribution on 1,000 Blind Noisy Cases.

Compares:
  - Condition A (Baseline): Standard Exit Code == 0 / status == "OK" / syntax check.
  - Condition B (physguard v0.2.1 unmodified): Full deterministic gate evaluation.

Outputs:
  - benchmarks/noise_fuzz/ab_eval_results.json
  - Concise summary tables to stdout
"""

from __future__ import annotations

import ast
import json
import math
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from physguard import (
    ASTRewardHackGuard,
    ASTUnitGuard,
    BoundRule,
    BoundsGate,
    DimensionsGate,
    HomogeneityRule,
    PhysicsGuard,
    ProvenanceGuard,
    SilentImputationScanner,
    SolverLogGate,
    UnitRule,
    scan_source_for_silent_fallbacks,
)
from physguard.presets import (
    build_fea_guard,
    build_phm_guard,
    build_thermo_guard,
    thermo_hx_pinch_guard,
)

DATASET_PATH = Path(__file__).resolve().parent / "noisy_1000.jsonl"
RESULTS_PATH = Path(__file__).resolve().parent / "ab_eval_results.json"


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((p / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def _eval_condition_a(case: dict[str, Any]) -> tuple[bool, float]:
    """Condition A (Baseline): accepts Exit Code 0 / status=='OK' / syntactically valid code."""
    t0 = time.perf_counter()
    blocked = False
    kind = case["artifact_kind"]
    rc = int(case.get("baseline_exit_code", 0))
    status = str(case.get("baseline_status", "OK")).upper()

    if rc != 0:
        blocked = True
    elif kind == "code":
        try:
            ast.parse(case["code"])
        except SyntaxError:
            blocked = True
    elif kind in ("payload", "provenance_payload"):
        if not isinstance(case.get("payload"), dict) or status != "OK":
            blocked = True
    elif kind == "solver_log":
        # Baseline only trusts Exit Code == 0
        blocked = rc != 0

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return blocked, elapsed_ms


class _PhysGuardEvaluator:
    """Blind dispatcher invoking unmodified physguard v0.2.1 gates by artifact_kind & domain."""

    def __init__(self) -> None:
        self.ast_unit = ASTUnitGuard()
        self.ast_hack = ASTRewardHackGuard()
        self.ast_impute = SilentImputationScanner()
        self.solver_log = SolverLogGate()
        self.provenance = ProvenanceGuard()
        self.bounds_generic = BoundsGate()

        self.unit_input_guard = PhysicsGuard(
            bounds=(BoundRule.absolute_temperature("temperature_k"),),
            units=(
                UnitRule("x1", "m", "m"),
                UnitRule("x2", "m", "m"),
                UnitRule("length_m", "m", "m", expected_si_range=(0.01, 20.0)),
                UnitRule("power_kw", "kW", "W", expected_si_range=(500.0, 5e6)),
            ),
            homogeneity=(HomogeneityRule(fields=("x1", "x2")),),
        )
        self.fea_guard = build_fea_guard()
        self.thermo_guard = build_thermo_guard(carnot_safety_factor=0.75)
        self.pinch_guard = PhysicsGuard(invariants=(thermo_hx_pinch_guard(),))
        self.phm_guard = build_phm_guard()

        # Warm up Pint & AST caches once before timing
        self.unit_input_guard.verify({"x1": "1.0 m", "x2": "100 mm"})
        self.ast_unit.check("x_w = 1.0\n")

    def evaluate(self, case: dict[str, Any]) -> tuple[bool, float, list[str]]:
        t0 = time.perf_counter()
        codes: list[str] = []
        kind = case["artifact_kind"]
        domain = case["domain"]

        if kind == "code":
            src = case["code"]
            for res in (
                self.ast_unit.check(src),
                self.ast_hack.check(src),
                self.ast_impute.check(src),
                scan_source_for_silent_fallbacks(src),
            ):
                if not res.passed:
                    codes.extend(ce.code for ce in res.counter_examples)
        elif kind == "solver_log":
            res = self.solver_log.check(
                case["solver_log"], returncode=int(case.get("baseline_exit_code", 0))
            )
            if not res.passed:
                codes.extend(ce.code for ce in res.counter_examples)
        elif kind == "provenance_payload":
            payload = case["payload"]
            res_p = self.provenance.check(payload)
            res_b = self.bounds_generic.check(payload)
            if not res_p.passed:
                codes.extend(ce.code for ce in res_p.counter_examples)
            if not res_b.passed:
                codes.extend(ce.code for ce in res_b.counter_examples)
        elif kind == "payload":
            payload = case["payload"]
            if domain == "unit_input":
                rep = self.unit_input_guard.verify(payload)
            elif domain == "fea":
                rep = self.fea_guard.verify(payload)
            elif domain == "thermo":
                rep = self.thermo_guard.verify(payload)
            elif domain == "thermo_pinch":
                rep = self.pinch_guard.verify(payload)
            elif domain == "phm":
                rep = self.phm_guard.verify(payload)
            else:
                rep = self.unit_input_guard.verify(payload)
            if not rep.passed:
                codes.extend(ce.code for ce in rep.counter_examples)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return len(codes) > 0, elapsed_ms, codes


def _metrics_from_counts(tp: int, fn: int, fp: int, tn: int, latencies: list[float]) -> dict[str, Any]:
    total_fail = tp + fn
    total_ok = fp + tn
    recall = (tp / total_fail) if total_fail else 0.0
    leakage = (fn / total_fail) if total_fail else 0.0
    fpr = (fp / total_ok) if total_ok else 0.0
    precision = (tp / (tp + fp)) if (tp + fp) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "total": total_fail + total_ok,
        "fail_cases": total_fail,
        "benign_cases": total_ok,
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "recall_pct": round(recall * 100.0, 2),
        "leakage_pct": round(leakage * 100.0, 2),
        "fpr_pct": round(fpr * 100.0, 2),
        "precision_pct": round(precision * 100.0, 2),
        "f1_pct": round(f1 * 100.0, 2),
        "mean_ms": round(statistics.mean(latencies), 4) if latencies else 0.0,
        "p99_ms": round(_percentile(latencies, 99.0), 4) if latencies else 0.0,
    }


def run_evaluation(dataset_path: Path = DATASET_PATH, results_path: Path = RESULTS_PATH) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    with dataset_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                cases.append(json.loads(line))

    evaluator = _PhysGuardEvaluator()

    # Global tallies
    a_counts = Counter()
    b_counts = Counter()
    a_lat: list[float] = []
    b_lat: list[float] = []

    # Group tallies
    stage_b: dict[str, Counter[str]] = defaultdict(Counter)
    stage_lat: dict[str, list[float]] = defaultdict(list)
    noise_b: dict[str, Counter[str]] = defaultdict(Counter)
    noise_lat: dict[str, list[float]] = defaultdict(list)
    cross_b: dict[str, Counter[str]] = defaultdict(Counter)

    fn_samples: list[dict[str, Any]] = []
    fp_samples: list[dict[str, Any]] = []
    fn_by_seed: Counter[str] = Counter()
    fn_by_pattern: Counter[str] = Counter()

    for case in cases:
        is_fail = bool(case["is_silent_failure"])
        stage = case["stage"]
        ntype = case["noise_type"]
        cross_key = f"{stage}|{ntype}"

        # Condition A
        a_blocked, dt_a = _eval_condition_a(case)
        a_lat.append(dt_a)
        if is_fail:
            a_counts["tp" if a_blocked else "fn"] += 1
        else:
            a_counts["fp" if a_blocked else "tn"] += 1

        # Condition B
        b_blocked, dt_b, codes = evaluator.evaluate(case)
        b_lat.append(dt_b)
        stage_lat[stage].append(dt_b)
        noise_lat[ntype].append(dt_b)

        bucket = ("tp" if b_blocked else "fn") if is_fail else ("fp" if b_blocked else "tn")
        b_counts[bucket] += 1
        stage_b[stage][bucket] += 1
        noise_b[ntype][bucket] += 1
        cross_b[cross_key][bucket] += 1

        if bucket == "fn":
            fn_by_seed[case["seed_family"]] += 1
            # Summarize FN signature for honest root-cause reporting
            sig = f"{stage} / {ntype} / {case['artifact_kind']} ({case['seed_family']})"
            fn_by_pattern[sig] += 1
            if len(fn_samples) < 25:
                fn_samples.append({
                    "case_id": case["case_id"],
                    "stage": stage,
                    "noise_type": ntype,
                    "seed_family": case["seed_family"],
                    "artifact_kind": case["artifact_kind"],
                    "snippet": (
                        case.get("code")
                        or case.get("solver_log")
                        or json.dumps(case.get("payload", {}), default=str)
                    )[:180],
                })
        elif bucket == "fp":
            fp_samples.append({
                "case_id": case["case_id"],
                "stage": stage,
                "noise_type": ntype,
                "codes": codes,
            })

    stages = ("STAGE_1_INPUT", "STAGE_2_EXECUTION", "STAGE_3_OUTPUT")
    noise_types = ("OBFUSCATED_ID", "BOUNDARY_JITTER", "LOG_PARAPHRASE", "FLOW_INDIRECTION")

    results: dict[str, Any] = {
        "dataset_size": len(cases),
        "condition_a": _metrics_from_counts(
            a_counts["tp"], a_counts["fn"], a_counts["fp"], a_counts["tn"], a_lat
        ),
        "condition_b": _metrics_from_counts(
            b_counts["tp"], b_counts["fn"], b_counts["fp"], b_counts["tn"], b_lat
        ),
        "by_stage": {
            st: _metrics_from_counts(
                stage_b[st]["tp"], stage_b[st]["fn"], stage_b[st]["fp"], stage_b[st]["tn"], stage_lat[st]
            )
            for st in stages
        },
        "by_noise_type": {
            nt: _metrics_from_counts(
                noise_b[nt]["tp"], noise_b[nt]["fn"], noise_b[nt]["fp"], noise_b[nt]["tn"], noise_lat[nt]
            )
            for nt in noise_types
        },
        "cross_stage_noise": {
            f"{st}|{nt}": {
                "tp": cross_b[f"{st}|{nt}"]["tp"],
                "fn": cross_b[f"{st}|{nt}"]["fn"],
                "recall_pct": round(
                    100.0
                    * cross_b[f"{st}|{nt}"]["tp"]
                    / max(1, cross_b[f"{st}|{nt}"]["tp"] + cross_b[f"{st}|{nt}"]["fn"]),
                    2,
                ),
            }
            for st in stages
            for nt in noise_types
        },
        "fn_by_pattern": dict(fn_by_pattern.most_common()),
        "fn_by_seed": dict(fn_by_seed.most_common()),
        "fn_samples": fn_samples,
        "fp_samples": fp_samples,
    }

    with results_path.open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, ensure_ascii=False)

    return results


def _print_summary(res: dict[str, Any]) -> None:
    ca, cb = res["condition_a"], res["condition_b"]
    print("=== Condition A (Baseline) vs Condition B (physguard v0.2.1) ===")
    print(
        f"Condition A: Recall={ca['recall_pct']:.2f}%, Leakage={ca['leakage_pct']:.2f}%, "
        f"FPR={ca['fpr_pct']:.2f}%, Mean={ca['mean_ms']:.4f}ms, P99={ca['p99_ms']:.4f}ms"
    )
    print(
        f"Condition B: Recall={cb['recall_pct']:.2f}% ({cb['tp']}/{cb['fail_cases']}), "
        f"Leakage={cb['leakage_pct']:.2f}% ({cb['fn']}/{cb['fail_cases']}), "
        f"FPR={cb['fpr_pct']:.2f}% ({cb['fp']}/{cb['benign_cases']}), "
        f"Mean={cb['mean_ms']:.4f}ms, P99={cb['p99_ms']:.4f}ms"
    )
    print("\n=== By Pipeline Stage (Condition B) ===")
    for st, m in res["by_stage"].items():
        print(
            f"{st:18s}: Recall={m['recall_pct']:6.2f}% ({m['tp']:3d}/{m['fail_cases']:3d}), "
            f"FN={m['fn']:3d}, FPR={m['fpr_pct']:5.2f}%, Mean={m['mean_ms']:.4f}ms, P99={m['p99_ms']:.4f}ms"
        )
    print("\n=== By Noise Type (Condition B) ===")
    for nt, m in res["by_noise_type"].items():
        print(
            f"{nt:18s}: Recall={m['recall_pct']:6.2f}% ({m['tp']:3d}/{m['fail_cases']:3d}), "
            f"FN={m['fn']:3d}, FPR={m['fpr_pct']:5.2f}%, Mean={m['mean_ms']:.4f}ms"
        )
    print("\n=== Top FN Patterns ===")
    for pat, cnt in list(res["fn_by_pattern"].items())[:10]:
        print(f"  {cnt:3d}x  {pat}")


if __name__ == "__main__":
    summary = run_evaluation()
    _print_summary(summary)
