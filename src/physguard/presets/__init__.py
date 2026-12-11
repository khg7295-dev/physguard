"""Domain-specific engineering physics presets (FEA, Thermo/HVAC, PHM)."""

from physguard.presets.fea import (
    build_fea_guard,
    fea_bc_completeness,
    fea_rigid_body_motion,
    fea_static_equilibrium,
    fea_stress_singularity,
)
from physguard.presets.phm import (
    build_phm_guard,
    phm_bearing_frequency_bounds,
    phm_nyquist_limit,
)
from physguard.presets.thermo import (
    build_thermo_guard,
    thermo_carnot_cop_limit,
    thermo_energy_balance,
    thermo_heat_transfer_direction,
    thermo_hx_pinch_guard,
    thermo_sensible_heat_balance,
)

__all__ = [
    "fea_bc_completeness",
    "fea_static_equilibrium",
    "fea_rigid_body_motion",
    "fea_stress_singularity",
    "build_fea_guard",
    "thermo_energy_balance",
    "thermo_sensible_heat_balance",
    "thermo_hx_pinch_guard",
    "thermo_heat_transfer_direction",
    "thermo_carnot_cop_limit",
    "build_thermo_guard",
    "phm_nyquist_limit",
    "phm_bearing_frequency_bounds",
    "build_phm_guard",
]
