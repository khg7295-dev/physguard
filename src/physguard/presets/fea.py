"""CAE / FEA domain invariants (ANSYS MAPDL, Build123d, structural solvers)."""

from __future__ import annotations

from typing import Any, Sequence

from physguard.decorator import PhysicsGuard
from physguard.feedback import build_counter_example
from physguard.gates.bounds import BoundRule
from physguard.gates.dimensions import UnitRule
from physguard.gates.invariants import Invariant, rigid_body_motion_guard, static_force_equilibrium
from physguard.types import CounterExample, GateStage, GuardConfig


def fea_static_equilibrium(
    applied_fields: Sequence[str] = ("applied_force",),
    reaction_fields: Sequence[str] = ("reaction_force",),
    *,
    tol: float = 0.02,
    relative: bool = True,
) -> Invariant:
    """Verify |sum(F_applied) + sum(F_reaction)| <= tol."""
    return static_force_equilibrium(applied_fields, reaction_fields, tol=tol, relative=relative)


def fea_bc_completeness(
    *,
    dim: int = 3,
    bcs_field: str = "bcs",
    constraints_field: str = "constraints",
    dofs_field: str = "constrained_dofs",
) -> Invariant:
    """Pre-solve BC completeness check: 3D requires >=6 constrained DOFs, 2D requires >=3."""
    min_dofs = 6 if dim == 3 else 3

    def _check(si: dict[str, Any], raw: dict[str, Any]) -> CounterExample | None:
        has_dofs = dofs_field in si
        has_bcs = bcs_field in raw
        has_constraints = constraints_field in raw

        if has_dofs:
            dofs = int(si[dofs_field])
            if dofs < min_dofs:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="FEA_MISSING_BC",
                    law_name=f"{dim}D Static Determinacy (Pre-Solve BC Completeness)",
                    field_names=(dofs_field,),
                    expected=f"{dofs_field} >= {min_dofs} for {dim}D analysis",
                    observed=f"{dofs_field} = {dofs}",
                    residual=float(min_dofs - dofs),
                    remediation_hint=f"Specify at least {min_dofs} constrained DOFs before solving to prevent Rigid Body Motion.",
                )
            return None

        if has_bcs or has_constraints:
            field_name = bcs_field if has_bcs else constraints_field
            bcs_val = raw[field_name]
            count = len(bcs_val) if isinstance(bcs_val, (list, tuple, set, dict)) else (1 if bcs_val else 0)
            if count < min_dofs:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="FEA_MISSING_BC",
                    law_name=f"{dim}D Static Determinacy (Pre-Solve BC Completeness)",
                    field_names=(field_name,),
                    expected=f"at least {min_dofs} DOF constraints in '{field_name}'",
                    observed=f"len({field_name}) = {count}",
                    residual=float(min_dofs - count),
                    remediation_hint=f"Add missing displacement constraints to '{field_name}' before solving.",
                )
        return None

    return Invariant(name="fea_bc_completeness", check_fn=_check)


def fea_rigid_body_motion(
    max_disp_field: str = "max_displacement",
    char_length_field: str = "char_length",
    *,
    max_ratio: float = 0.1,
    min_dofs_field: str | None = "constrained_dofs",
    min_required_dofs: int = 6,
) -> Invariant:
    """Detect unconstrained Rigid Body Motion (RBM) or mesh blow-up despite Exit Code 0."""
    base_rbm = rigid_body_motion_guard(max_disp_field, char_length_field, max_ratio=max_ratio)

    def _check(si: dict[str, Any], raw: dict[str, Any]) -> CounterExample | None:
        if min_dofs_field and min_dofs_field in si:
            dofs = int(si[min_dofs_field])
            if dofs < min_required_dofs:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="FEA_INSUFFICIENT_CONSTRAINTS",
                    law_name="3D Static Determinacy (Minimum Constrained DOFs)",
                    field_names=(min_dofs_field,),
                    expected=f"{min_dofs_field} >= {min_required_dofs}",
                    observed=f"{min_dofs_field} = {dofs}",
                    residual=float(min_required_dofs - dofs),
                    remediation_hint=(
                        f"Add displacement boundary conditions (e.g., D, ALL, UX/UY/UZ, 0) so at least "
                        f"{min_required_dofs} DOFs are constrained to prevent Rigid Body Motion."
                    ),
                )
        return base_rbm(si, raw)

    return Invariant(name="fea_rigid_body_motion", check_fn=_check)


def fea_stress_singularity(
    von_mises_field: str = "max_von_mises_stress",
    youngs_modulus_field: str = "youngs_modulus",
    *,
    max_elastic_strain: float = 0.2,
    yield_strength_field: str | None = None,
    max_yield_multiple: float = 10.0,
) -> Invariant:
    """Detect unphysical stress singularities or mesh divergence in linear static FEA."""

    def _check(si: dict[str, Any], _raw: dict[str, Any]) -> CounterExample | None:
        if von_mises_field not in si:
            return None
        sigma = float(si[von_mises_field])
        if sigma < 0.0:
            return build_counter_example(
                gate=GateStage.INVARIANTS,
                code="FEA_NEGATIVE_VON_MISES",
                law_name="Von Mises Stress Non-Negativity",
                field_names=(von_mises_field,),
                expected=f"{von_mises_field} >= 0 Pa",
                observed=f"{sigma:.4g} Pa",
                residual=abs(sigma),
                remediation_hint="Von Mises equivalent stress is strictly non-negative; check post-processing sign.",
            )
        if youngs_modulus_field in si and float(si[youngs_modulus_field]) > 0.0:
            e_mod = float(si[youngs_modulus_field])
            strain_est = sigma / e_mod
            if strain_est > max_elastic_strain:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="FEA_STRESS_SINGULARITY",
                    law_name="Linear Elastic Strain Bound (Mesh Divergence / Singularity Guard)",
                    field_names=(von_mises_field, youngs_modulus_field),
                    expected=f"sigma_vm / E <= {max_elastic_strain:g}",
                    observed=f"sigma_vm/E = {strain_est:.4g} (sigma={sigma:.4g} Pa, E={e_mod:.4g} Pa)",
                    residual=strain_est - max_elastic_strain,
                    remediation_hint=(
                        "Stress indicates a mesh singularity, point-load concentration, or mm/m unit mismatch "
                        "(E in Pa vs geometry in mm). Refine mesh or unify SI units."
                    ),
                )
        if yield_strength_field and yield_strength_field in si and float(si[yield_strength_field]) > 0.0:
            sy = float(si[yield_strength_field])
            ratio = sigma / sy
            if ratio > max_yield_multiple:
                return build_counter_example(
                    gate=GateStage.INVARIANTS,
                    code="FEA_STRESS_SINGULARITY",
                    law_name="Yield Strength Singularity Bound",
                    field_names=(von_mises_field, yield_strength_field),
                    expected=f"sigma_vm / sigma_y <= {max_yield_multiple:g}",
                    observed=f"sigma_vm/sigma_y = {ratio:.4g}",
                    residual=ratio - max_yield_multiple,
                    remediation_hint="Check point loads, sharp re-entrant corners, or unit scale errors.",
                )
        return None

    return Invariant(name="fea_stress_singularity", check_fn=_check)


def build_fea_guard(
    *,
    force_tol: float = 0.02,
    max_disp_ratio: float = 0.1,
    max_elastic_strain: float = 0.2,
    config: GuardConfig | None = None,
) -> PhysicsGuard:
    """Create a pre-configured PhysicsGuard for structural FEA (ANSYS MAPDL / Build123d)."""
    return PhysicsGuard(
        bounds=(
            BoundRule.non_negative("max_von_mises_stress", "Von Mises Stress Non-Negativity"),
            BoundRule.positive("char_length", "Positive Characteristic Length"),
            BoundRule.positive("youngs_modulus", "Positive Young's Modulus"),
        ),
        units=(
            UnitRule("char_length", expected_unit="m", si_unit="m"),
            UnitRule("max_displacement", expected_unit="m", si_unit="m"),
            UnitRule("applied_force", expected_unit="N", si_unit="N"),
            UnitRule("reaction_force", expected_unit="N", si_unit="N"),
            UnitRule("max_von_mises_stress", expected_unit="Pa", si_unit="Pa"),
            UnitRule("youngs_modulus", expected_unit="Pa", si_unit="Pa"),
        ),
        invariants=(
            fea_bc_completeness(dim=3),
            fea_static_equilibrium(tol=force_tol),
            fea_rigid_body_motion(max_ratio=max_disp_ratio),
            fea_stress_singularity(max_elastic_strain=max_elastic_strain),
        ),
        config=config,
    )
