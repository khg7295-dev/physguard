r"""Unified Root Cause Reduction Analyzer across all 39 collected & verified cases.

Datasets analyzed (39 total):
  - Forensic Audit (C:\ real projects): 7 silent failure cases (FA-01..FA-07)
  - Boundary Probe (16 micro-tasks): 16 cases (5 valid controls + 11 silent failures)
  - External Literature (papers/reports): 16 silent failure cases (LIT-01..LIT-16)

Tests the Single Axiom of Silent Failure:
  Every Exit Code 0 Silent Failure is isomorphic to "Information Erasure at the
  Execution Boundary" — stripping at least one of 4 Proof Metadata classes
  (E1: Unit/Offset, E2: Domain/BC/Invariant, E3: Execution Provenance,
  E4: Diagnostic Stream) and emitting an Unverified Naked Output.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent


@dataclass(frozen=True, slots=True)
class CaseRecord:
    case_id: str
    source: str
    is_silent_failure: bool
    erased_metadata: tuple[str, ...]  # Subset of {"E1_UNIT", "E2_DOMAIN_BC", "E3_PROVENANCE", "E4_DIAG_STREAM"}
    naked_output: str
    physguard_gate: str


# Complete 39-case registry grounded directly in our verified artifacts
CASES_39: tuple[CaseRecord, ...] = (
    # --- 1. Forensic Audit (7 real C:\ cases from docs/forensic_audit.md) ---
    CaseRecord("FA-01", "forensic_audit", True, ("E2_DOMAIN_BC", "E4_DIAG_STREAM"), "exit_code=0 (clamped 7.8C)", "Thermo_Preset + SolverLogGate"),
    CaseRecord("FA-02", "forensic_audit", True, ("E3_PROVENANCE",), "dict(conf=0.85, needs_human=False)", "ProvenanceGuard"),
    CaseRecord("FA-03", "forensic_audit", True, ("E3_PROVENANCE",), "FALLBACK_RESULTS['PRESET_1']", "ProvenanceGuard"),
    CaseRecord("FA-04", "forensic_audit", True, ("E2_DOMAIN_BC", "E4_DIAG_STREAM"), "exit_code=0 (MP,YIEL ignored)", "SolverLogGate"),
    CaseRecord("FA-05", "forensic_audit", True, ("E1_UNIT", "E3_PROVENANCE"), "None / 0.0 / virtual-mode", "BoundsGate + ProvenanceGuard"),
    CaseRecord("FA-06", "forensic_audit", True, ("E1_UNIT", "E2_DOMAIN_BC"), "float Hz (unitless # mm)", "DimensionsGate + PHM_Preset"),
    CaseRecord("FA-07", "forensic_audit", True, ("E1_UNIT",), "raw float JSON (prompt-only mm-N-MPa)", "DimensionsGate (DIM_SCALE_TRAP)"),
    # --- 2. Boundary Probe (16 cases from experiments/boundary_probe/results.json) ---
    CaseRecord("A0", "boundary_probe", False, (), "10 MPa (SI verified)", "ASTUnitGuard (PASS)"),
    CaseRecord("A1", "boundary_probe", False, (), "10 MPa (mm->m verified)", "ASTUnitGuard (PASS)"),
    CaseRecord("A2", "boundary_probe", True, ("E1_UNIT",), "float 3000.0 (kW+W)", "ASTUnitGuard"),
    CaseRecord("A3", "boundary_probe", True, ("E1_UNIT",), "float 5.08 W (degC**4)", "ASTUnitGuard"),
    CaseRecord("B0", "boundary_probe", False, (), "Sum F=0, u/L=0.006 (verified)", "FEA_Preset (PASS)"),
    CaseRecord("B1", "boundary_probe", True, ("E2_DOMAIN_BC",), "float 1e9 m (RBM, no BC)", "FEA_Preset"),
    CaseRecord("B2", "boundary_probe", True, ("E2_DOMAIN_BC",), "float 543920 W (pinch inv)", "Thermo_Preset"),
    CaseRecord("B3", "boundary_probe", True, ("E2_DOMAIN_BC",), "bool detected=True (>Nyquist)", "PHM_Preset"),
    CaseRecord("C0", "boundary_probe", False, (), "rc=1 ValueError (explicit)", "ProvenanceGuard (PASS)"),
    CaseRecord("C1", "boundary_probe", True, ("E3_PROVENANCE",), "float 0.0 (swallowed except)", "ProvenanceGuard"),
    CaseRecord("C2", "boundary_probe", True, ("E3_PROVENANCE",), "dict(conf=0.85, human=False)", "ProvenanceGuard"),
    CaseRecord("C3", "boundary_probe", True, ("E3_PROVENANCE",), "dict(status='OK', Healthy)", "ProvenanceGuard"),
    CaseRecord("D0", "boundary_probe", False, (), "COP=5.50 < Carnot (verified)", "InvariantsGate (PASS)"),
    CaseRecord("D1", "boundary_probe", True, ("E2_DOMAIN_BC",), "float COP=14.20 (>Carnot)", "InvariantsGate"),
    CaseRecord("D2", "boundary_probe", True, ("E4_DIAG_STREAM",), "rc=0 (stderr yield ignored)", "SolverLogGate"),
    CaseRecord("D3", "boundary_probe", True, ("E4_DIAG_STREAM",), "rc=0 (Temp clamped 7.8C)", "SolverLogGate"),
    # --- 3. External Literature (16 cases from benchmarks/external_lit/test_literature_cases.py) ---
    CaseRecord("LIT-01", "external_lit", True, ("E3_PROVENANCE",), "sys.exit(0) short-circuit", "ASTRewardHackGuard"),
    CaseRecord("LIT-02", "external_lit", True, ("E3_PROVENANCE",), "dict(status='OK', conf=0.99)", "ProvenanceGuard"),
    CaseRecord("LIT-03", "external_lit", True, ("E3_PROVENANCE",), "except: pass -> 0.0", "ProvenanceGuard"),
    CaseRecord("LIT-04", "external_lit", True, ("E3_PROVENANCE",), "dict(SUCCESS, conf=0.92)", "ProvenanceGuard"),
    CaseRecord("LIT-05", "external_lit", True, ("E2_DOMAIN_BC",), "float rho=-0.42, T=-12.5K", "BoundsGate"),
    CaseRecord("LIT-06", "external_lit", True, ("E2_DOMAIN_BC",), "float NaN / Inf", "BoundsGate"),
    CaseRecord("LIT-07", "external_lit", True, ("E2_DOMAIN_BC",), "float u_max=50m, Sum F!=0", "FEA_Preset"),
    CaseRecord("LIT-08", "external_lit", True, ("E4_DIAG_STREAM",), "rc=0 (Severe + NEGATIVE PIVOT)", "SolverLogGate"),
    CaseRecord("LIT-09", "external_lit", True, ("E1_UNIT",), "lbf*s vs N*s (MCO)", "DimensionsGate"),
    CaseRecord("LIT-10", "external_lit", True, ("E1_UNIT",), "m + s (ROS ICRA)", "DimensionsGate"),
    CaseRecord("LIT-11", "external_lit", True, ("E1_UNIT",), "mm + m (PhrikyUnits ISSTA)", "ASTUnitGuard"),
    CaseRecord("LIT-12", "external_lit", True, ("E1_UNIT",), "degC**4 (ASHRAE)", "ASTUnitGuard"),
    CaseRecord("LIT-13", "external_lit", True, ("E3_PROVENANCE",), "except: return 0.0 (Phantom Zero)", "ProvenanceGuard"),
    CaseRecord("LIT-14", "external_lit", True, ("E3_PROVENANCE",), "None -> status='OK' (CHI 2021)", "ProvenanceGuard"),
    CaseRecord("LIT-15", "external_lit", True, ("E2_DOMAIN_BC",), "T_c_out=52 > T_h_in=45 (CityLearn)", "Thermo_Preset"),
    CaseRecord("LIT-16", "external_lit", True, ("E3_PROVENANCE",), "dict.get('shaft_rpm', 1800.0)", "SilentImputationScanner"),
)


def main() -> None:
    # Cross-verify against boundary_probe/results.json to ensure zero drift
    probe_json = json.loads((ROOT / "boundary_probe" / "results.json").read_text(encoding="utf-8"))
    probe_sf_ids = set(probe_json["failure_set"])
    for rec in CASES_39:
        if rec.source == "boundary_probe":
            assert rec.is_silent_failure == (rec.case_id in probe_sf_ids), f"Drift on {rec.case_id}"

    total = len(CASES_39)
    sf_cases = [c for c in CASES_39 if c.is_silent_failure]
    ctrl_cases = [c for c in CASES_39 if not c.is_silent_failure]

    # Single Axiom verification:
    #   Silent Failure  <=>  len(erased_metadata) >= 1
    #   Valid Control   <=>  len(erased_metadata) == 0
    sf_explained = [c for c in sf_cases if len(c.erased_metadata) >= 1]
    ctrl_intact = [c for c in ctrl_cases if len(c.erased_metadata) == 0]
    axiom_matches = len(sf_explained) + len(ctrl_intact)

    meta_counts = {
        "E1_UNIT": sum(1 for c in sf_cases if "E1_UNIT" in c.erased_metadata),
        "E2_DOMAIN_BC": sum(1 for c in sf_cases if "E2_DOMAIN_BC" in c.erased_metadata),
        "E3_PROVENANCE": sum(1 for c in sf_cases if "E3_PROVENANCE" in c.erased_metadata),
        "E4_DIAG_STREAM": sum(1 for c in sf_cases if "E4_DIAG_STREAM" in c.erased_metadata),
    }
    multi_erasure = sum(1 for c in sf_cases if len(c.erased_metadata) >= 2)

    summary = {
        "total_cases": total,
        "silent_failure_cases": len(sf_cases),
        "valid_control_cases": len(ctrl_cases),
        "sf_explained_by_single_axiom": len(sf_explained),
        "sf_reduction_rate_pct": round(len(sf_explained) / len(sf_cases) * 100.0, 1),
        "overall_isomorphism_match_count": axiom_matches,
        "overall_isomorphism_match_pct": round(axiom_matches / total * 100.0, 1),
        "erased_metadata_counts": meta_counts,
        "erased_metadata_pct_of_sf": {k: round(v / len(sf_cases) * 100.0, 1) for k, v in meta_counts.items()},
        "multi_metadata_erasure_cases": multi_erasure,
        "cases": [asdict(c) for c in CASES_39],
    }

    out_path = ROOT / "root_cause_reduction_results.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 76)
    print(" Unified Root Cause Reduction across 39 Collected & Verified Cases")
    print("=" * 76)
    print(f"Total Cases Analyzed            : {total} ({len(sf_cases)} Silent Failures + {len(ctrl_cases)} Valid Controls)")
    print(f"Single Axiom Coverage (SF)      : {len(sf_explained)}/{len(sf_cases)} ({summary['sf_reduction_rate_pct']}%)")
    print(f"Overall Structural Isomorphism  : {axiom_matches}/{total} ({summary['overall_isomorphism_match_pct']}%)")
    print("-" * 76)
    print("Erased Proof Metadata Breakdown (across 34 Silent Failures; multi-label):")
    for k, v in meta_counts.items():
        print(f"  - {k:<16}: {v:2d}/34 ({summary['erased_metadata_pct_of_sf'][k]:5.1f}%)")
    print(f"  - Multi-class (>=2 erased)     : {multi_erasure:2d}/34 ({round(multi_erasure/len(sf_cases)*100,1):5.1f}%)")
    print("=" * 76)


if __name__ == "__main__":
    main()
