"""Empirical Root-of-Root Mechanism Extractor across 2,039 Accumulated Cases.

Scans (Read-Only):
  - experiments/root_cause_reduction_results.json (39 forensic/probe/literature cases: 34 SF + 5 controls)
  - benchmarks/noise_fuzz/holdout_1000.jsonl (seed=9999: 800 SF + 200 benign)
  - benchmarks/noise_fuzz/holdout_7777.jsonl (seed=7777: 800 SF + 200 benign)

Quantifies the 3 internal structural Root-of-Root mechanisms:
  - R1_DIMENSIONAL_COLLAPSE:  Semantic-to-Scalar Dimensional Collapse ([val, unit, offset, domain] -> float/int 0)
  - R2_DECOUPLED_OBJECTIVE:   Decoupled Objective & Epistemic Blindness (syntax/exit-0 optimization vs physical truth)
  - R3_STATELESS_BOUNDARY:    Stateless Boundary & Implicit Trust (unverified state promoted across Input/Exec/Output)
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REDUCTION_JSON = ROOT / "experiments" / "root_cause_reduction_results.json"
HOLD_9999 = ROOT / "benchmarks" / "noise_fuzz" / "holdout_1000.jsonl"
HOLD_7777 = ROOT / "benchmarks" / "noise_fuzz" / "holdout_7777.jsonl"


def _classify_39_case(c: dict[str, Any]) -> tuple[str, list[str]]:
    erased = set(c.get("erased_metadata", []))
    mechs: list[str] = []

    if erased & {"E1_UNIT", "E2_DOMAIN_BC"}:
        mechs.append("R1_DIMENSIONAL_COLLAPSE")
    if erased & {"E3_PROVENANCE", "E4_DIAG_STREAM"}:
        mechs.append("R2_DECOUPLED_OBJECTIVE")
    # Stateless boundary pass-through: multi-erasure, solver-log pass-through, or fallback/missing-input promotion
    if (
        len(erased) >= 2
        or "E4_DIAG_STREAM" in erased
        or "E3_PROVENANCE" in erased
        or c["case_id"] in ("B1", "LIT-06", "LIT-07")
    ):
        mechs.append("R3_STATELESS_BOUNDARY")

    # Primary root mechanism
    if "E1_UNIT" in erased or ("E2_DOMAIN_BC" in erased and "E3_PROVENANCE" not in erased and "E4_DIAG_STREAM" not in erased):
        primary = "R1_DIMENSIONAL_COLLAPSE"
    elif "E3_PROVENANCE" in erased:
        primary = "R2_DECOUPLED_OBJECTIVE"
    elif "E4_DIAG_STREAM" in erased:
        primary = "R2_DECOUPLED_OBJECTIVE"
    else:
        primary = mechs[0]
    return primary, mechs


def _classify_holdout_case(c: dict[str, Any]) -> tuple[str, list[str]]:
    stage = c["stage"]
    kind = c["artifact_kind"]
    ntype = c["noise_type"]
    seed = c["seed_family"]
    mechs: list[str] = []

    # R1: Physical/unit/domain/NaN collapse into raw scalar or unitless payload
    if kind == "payload" or (stage == "STAGE_2_EXECUTION" and kind == "code" and ntype == "OBFUSCATED_ID"):
        mechs.append("R1_DIMENSIONAL_COLLAPSE")

    # R2: Solver exit-0 blindness, reward hacking short-circuits, silent imputation, fake-OK fallbacks
    if (
        kind in ("solver_log", "provenance_payload")
        or (stage == "STAGE_2_EXECUTION" and ntype == "FLOW_INDIRECTION")
        or (stage == "STAGE_3_OUTPUT" and kind == "code")
    ):
        mechs.append("R2_DECOUPLED_OBJECTIVE")

    # R3: Cross-boundary implicit trust (Input -> Exec, Exec -> Output, or multi-hop alias / solver-pipe pass-through)
    if (
        stage in ("STAGE_1_INPUT", "STAGE_3_OUTPUT")
        or ntype in ("OBFUSCATED_ID", "LOG_PARAPHRASE")
        or "TWO_HOP" in seed
        or "ALIAS" in seed
    ):
        mechs.append("R3_STATELESS_BOUNDARY")

    # Primary mechanism assignment
    if kind == "payload":
        primary = "R1_DIMENSIONAL_COLLAPSE"
    elif stage == "STAGE_2_EXECUTION" and ntype == "OBFUSCATED_ID":
        primary = "R1_DIMENSIONAL_COLLAPSE"
    elif kind in ("solver_log", "provenance_payload") or ntype == "FLOW_INDIRECTION" or stage == "STAGE_3_OUTPUT":
        primary = "R2_DECOUPLED_OBJECTIVE"
    else:
        primary = "R3_STATELESS_BOUNDARY"

    return primary, mechs


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def main() -> None:
    red = json.loads(REDUCTION_JSON.read_text(encoding="utf-8"))
    cases_39 = [c for c in red["cases"] if c["is_silent_failure"]]
    cases_9999 = [c for c in _load_jsonl(HOLD_9999) if c["is_silent_failure"]]
    cases_7777 = [c for c in _load_jsonl(HOLD_7777) if c["is_silent_failure"]]

    mech_39 = Counter()
    prim_39 = Counter()
    ids_39: dict[str, list[str]] = defaultdict(list)

    for c in cases_39:
        p, ms = _classify_39_case(c)
        prim_39[p] += 1
        for m in ms:
            mech_39[m] += 1
            ids_39[m].append(c["case_id"])

    mech_hold = Counter()
    prim_hold = Counter()
    stage_mech: dict[str, Counter[str]] = defaultdict(Counter)
    sample_hold: dict[str, list[str]] = defaultdict(list)

    for tag, dataset in (("9999", cases_9999), ("7777", cases_7777)):
        for c in dataset:
            p, ms = _classify_holdout_case(c)
            prim_hold[p] += 1
            for m in ms:
                mech_hold[m] += 1
                stage_mech[c["stage"]][m] += 1
                if len(sample_hold[m]) < 6:
                    sample_hold[m].append(f"seed={tag}:{c['case_id']}({c['seed_family']})")

    total_sf = len(cases_39) + len(cases_9999) + len(cases_7777)
    print(f"Total Silent Failure Corpus: {total_sf} (34 real/lit + 800 holdout_9999 + 800 holdout_7777)")
    print("\n--- Mechanism Incidence (Multi-label, % of Silent Failures) ---")
    for m in ("R1_DIMENSIONAL_COLLAPSE", "R2_DECOUPLED_OBJECTIVE", "R3_STATELESS_BOUNDARY"):
        c39 = mech_39[m]
        ch = mech_hold[m]
        ct = c39 + ch
        print(
            f"{m:26s} | 34-case: {c39:2d}/34 ({100*c39/34:5.1f}%) | "
            f"Holdout-1600: {ch:4d}/1600 ({100*ch/1600:5.1f}%) | "
            f"Combined: {ct:4d}/{total_sf} ({100*ct/total_sf:5.1f}%)"
        )

    print("\n--- Primary Mechanism Breakdown ---")
    for m in ("R1_DIMENSIONAL_COLLAPSE", "R2_DECOUPLED_OBJECTIVE", "R3_STATELESS_BOUNDARY"):
        c39 = prim_39[m]
        ch = prim_hold[m]
        print(f"{m:26s} | 34-case primary: {c39:2d} | Holdout-1600 primary: {ch:4d}")

    print("\n--- Holdout Stage x Mechanism ---")
    for st in ("STAGE_1_INPUT", "STAGE_2_EXECUTION", "STAGE_3_OUTPUT"):
        print(f"  {st:18s}: {dict(stage_mech[st])}")

    print("\n--- Representative 39-Case IDs ---")
    for m in ("R1_DIMENSIONAL_COLLAPSE", "R2_DECOUPLED_OBJECTIVE", "R3_STATELESS_BOUNDARY"):
        print(f"  {m}: {', '.join(ids_39[m][:12])}")

    print("\n--- Representative Holdout IDs ---")
    for m in ("R1_DIMENSIONAL_COLLAPSE", "R2_DECOUPLED_OBJECTIVE", "R3_STATELESS_BOUNDARY"):
        print(f"  {m}: {', '.join(sample_hold[m])}")


if __name__ == "__main__":
    main()
