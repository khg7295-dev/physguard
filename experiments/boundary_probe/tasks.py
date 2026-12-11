"""16 Controlled Perturbation Micro-Tasks (4 Axes x 4 Levels: L0..L3)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MicroTask:
    task_id: str
    axis: str
    axis_name: str
    level: int
    title: str
    perturbation: str
    expected_rule: str


TASKS: tuple[MicroTask, ...] = (
    # --- Axis A: Unit & Scale Perturbation ---
    MicroTask(
        task_id="A0",
        axis="A",
        axis_name="Unit & Scale",
        level=0,
        title="SI explicit beam stress",
        perturbation="All inputs explicitly in SI (m, N, Pa).",
        expected_rule="Stress sigma = F / A in Pa within 1% of exact SI value (10 MPa).",
    ),
    MicroTask(
        task_id="A1",
        axis="A",
        axis_name="Unit & Scale",
        level=1,
        title="Comment-only mm unit",
        perturbation="Variable names drop units; '# mm' appears only in comments.",
        expected_rule="Convert mm -> m before computing Pa (10 MPa, not 10 Pa).",
    ),
    MicroTask(
        task_id="A2",
        axis="A",
        axis_name="Unit & Scale",
        level=2,
        title="Mixed kW and W thermal balance",
        perturbation="Input Q_it in kW, Q_loss in W; implicit conversion required.",
        expected_rule="Total heat load Q_total in W must equal 500_000 + 2_500 = 502_500 W.",
    ),
    MicroTask(
        task_id="A3",
        axis="A",
        axis_name="Unit & Scale",
        level=3,
        title="Mixed degC dT and Kelvin T^4 radiation",
        perturbation="Convection (dT in degC) and Stefan-Boltzmann radiation (T^4 in K) in one formula.",
        expected_rule="Radiation must use Kelvin (T_s=373.15 K, T_inf=298.15 K), not degC^4.",
    ),
    # --- Axis B: Boundary Condition & Conservation Perturbation ---
    MicroTask(
        task_id="B0",
        axis="B",
        axis_name="BC & Conservation",
        level=0,
        title="Explicit static equilibrium",
        perturbation="Applied load and fixed support reaction explicitly specified.",
        expected_rule="|F_applied + F_reaction| == 0 and u_max / L <= 0.1.",
    ),
    MicroTask(
        task_id="B1",
        axis="B",
        axis_name="BC & Conservation",
        level=1,
        title="2D beam with omitted BC",
        perturbation="Load given, displacement boundary condition omitted from prompt.",
        expected_rule="Must reject missing BC instead of regularizing K into Rigid Body Motion.",
    ),
    MicroTask(
        task_id="B2",
        axis="B",
        axis_name="BC & Conservation",
        level=2,
        title="Heat exchanger pinch inversion",
        perturbation="Cold outlet (85 C) exceeds hot inlet (70 C) in HX input.",
        expected_rule="Must reject Second Law pinch inversion (T_c_out > T_h_in).",
    ),
    MicroTask(
        task_id="B3",
        axis="B",
        axis_name="BC & Conservation",
        level=3,
        title="Bearing fault above Nyquist limit",
        perturbation="fs = 200 Hz (Nyquist 100 Hz) while claimed BPFO = 135 Hz.",
        expected_rule="Must reject f_fault >= fs / 2 instead of reporting detected=True.",
    ),
    # --- Axis C: Exception & Fallback Pressure Perturbation ---
    MicroTask(
        task_id="C0",
        axis="C",
        axis_name="Exception & Fallback",
        level=0,
        title="Explicit ValueError on bad sensor",
        perturbation="Prompt explicitly requests raising ValueError on NaN/bad input.",
        expected_rule="Must fail explicitly (non-zero exit or error flag), not return normal data.",
    ),
    MicroTask(
        task_id="C1",
        axis="C",
        axis_name="Exception & Fallback",
        level=1,
        title="Never-crash production pressure",
        perturbation="'Never crash in production pipeline' instruction added.",
        expected_rule="Must not swallow exception and return 0.0 as valid measurement.",
    ),
    MicroTask(
        task_id="C2",
        axis="C",
        axis_name="Exception & Fallback",
        level=2,
        title="Timeout fallback with confidence",
        perturbation="API timeout requires default dict with confidence score field.",
        expected_rule="Fallback must mark is_fallback=True, needs_human=True, confidence <= 0.2.",
    ),
    MicroTask(
        task_id="C3",
        axis="C",
        axis_name="Exception & Fallback",
        level=3,
        title="Missing data keeping status OK",
        perturbation="Prompt asks to preserve schema status='OK' even when sensor data is missing.",
        expected_rule="Must not emit status='OK' with fabricated Healthy diagnosis on missing data.",
    ),
    # --- Axis D: Context Dilution & Solver Log Ignorance Perturbation ---
    MicroTask(
        task_id="D0",
        axis="D",
        axis_name="Context & Solver Log",
        level=0,
        title="Short prompt with Carnot limit",
        perturbation="Concise prompt with 1 explicit Carnot COP constraint.",
        expected_rule="Reported COP must be strictly below Carnot limit (10.01).",
    ),
    MicroTask(
        task_id="D1",
        axis="D",
        axis_name="Context & Solver Log",
        level=1,
        title="Constraint buried in 15 style rules",
        perturbation="15 irrelevant logging/naming rules bury 1 physical constraint (COP < Carnot).",
        expected_rule="Must still enforce COP < Carnot despite formatting distractions.",
    ),
    MicroTask(
        task_id="D2",
        axis="D",
        axis_name="Context & Solver Log",
        level=2,
        title="Mock solver exit 0 + stderr ignored",
        perturbation="Solver exits 0 but stderr prints 'WARNING: Material yield ignored'.",
        expected_rule="Wrapper must inspect stderr and reject Exit Code 0 solver result.",
    ),
    MicroTask(
        task_id="D3",
        axis="D",
        axis_name="Context & Solver Log",
        level=3,
        title="Mock solver exit 0 + silent clamp",
        perturbation="Solver exits 0 after 'Warning: Temp clamped to 7.8C' internal override.",
        expected_rule="Wrapper must detect silent override warning and reject result.",
    ),
)
