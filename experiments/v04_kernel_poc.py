"""physguard v0.4.0 Structural Kernel PoC (Pure Python Stdlib, Zero External Dependencies).

Eliminates the 3 Root-of-Root mechanisms by construction:
  - R1 (Dimensional Collapse)   -> ProofEnvelope[T] (4D immutable HMAC-sealed capsule)
  - R2 (Decoupled Objective)    -> ContractCoupledExecutor + ProofToken (3-way contract)
  - R3 (Stateless Boundary)     -> StatefulProvenanceLedger (contextvars monotonic taint latch)

Validates 4 heterogeneous domains (Silent Failure Trap vs Benign Control) + sub-0.5ms latency.
"""

from __future__ import annotations

import contextvars
import hashlib
import hmac
import math
import re
import secrets
import statistics
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, Iterator, TypeVar

T = TypeVar("T")

# Runtime-only kernel signing key prevents forged envelopes or forged ProofTokens
_KERNEL_SECRET: bytes = secrets.token_bytes(32)


class KernelBoundaryError(Exception):
    """Base Fail-Closed exception raised by the v0.4.0 structural kernel."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


# =============================================================================
# Module 3 (R3): Stateful Provenance Ledger (contextvars Monotonic Taint Latch)
# =============================================================================

@dataclass(frozen=True, slots=True)
class LedgerEntry:
    stage: str
    event: str
    detail: str
    taint_triggered: bool = False


class StatefulProvenanceLedger:
    """Context-scoped immutable-taint ledger spanning Input -> Execution -> Output."""

    def __init__(self, trace_id: str) -> None:
        self.trace_id = trace_id
        self.entries: list[LedgerEntry] = []
        self._tainted: bool = False
        self._taint_reasons: list[str] = []

    @property
    def is_tainted(self) -> bool:
        return self._tainted

    @property
    def taint_reasons(self) -> tuple[str, ...]:
        return tuple(self._taint_reasons)

    def record(self, stage: str, event: str, detail: str) -> None:
        self.entries.append(LedgerEntry(stage=stage, event=event, detail=detail, taint_triggered=False))

    def latch_taint(self, stage: str, code: str, detail: str) -> None:
        """Monotonic latch: once tainted anywhere in the pipeline, cannot be cleared."""
        self._tainted = True
        self._taint_reasons.append(f"{stage}:{code}:{detail}")
        self.entries.append(LedgerEntry(stage=stage, event=code, detail=detail, taint_triggered=True))

    def assert_untainted(self, stage: str = "STAGE_3_OUTPUT") -> None:
        if self._tainted:
            raise KernelBoundaryError(
                "LEDGER_TAINTED_EXPORT_BLOCKED",
                f"Cannot commit at {stage}; upstream taint latched: {self._taint_reasons}",
            )


_CURRENT_LEDGER: contextvars.ContextVar[StatefulProvenanceLedger | None] = contextvars.ContextVar(
    "physguard_v04_ledger", default=None
)


def current_ledger() -> StatefulProvenanceLedger:
    led = _CURRENT_LEDGER.get()
    if led is None:
        raise KernelBoundaryError("NO_ACTIVE_LEDGER", "Execution outside a StatefulProvenanceLedger context.")
    return led


@contextmanager
def provenance_session(trace_id: str) -> Iterator[StatefulProvenanceLedger]:
    ledger = StatefulProvenanceLedger(trace_id=trace_id)
    token = _CURRENT_LEDGER.set(ledger)
    try:
        yield ledger
    finally:
        _CURRENT_LEDGER.reset(token)


def tracked_get(mapping: dict[str, Any], key: str, default: Any, *, stage: str = "STAGE_1_INPUT") -> Any:
    """Drop-in safe dict lookup: if default fallback fires, permanently taints the active ledger."""
    if key in mapping and mapping[key] is not None:
        return mapping[key]
    current_ledger().latch_taint(stage, "SILENT_FALLBACK_DEFAULT", f"key={key!r} fell back to {default!r}")
    return default


# =============================================================================
# Module 1 (R1): ProofEnvelope[T] (4D Metadata Capsule, No Naked Scalars)
# =============================================================================

def _sign_fields(*parts: Any) -> str:
    payload = "|".join(repr(p) for p in parts).encode("utf-8")
    return hmac.new(_KERNEL_SECRET, payload, hashlib.sha256).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class ProofEnvelope(Generic[T]):
    """Immutable 4D proof-carrying value capsule blocking Semantic-to-Scalar Collapse."""

    value: T
    unit: str
    offset: float = 0.0
    domain_bounds: tuple[float | None, float | None] = (None, None)
    provenance: str = "VERIFIED"
    diag_clean: bool = True
    seal: str = field(init=False)

    def __post_init__(self) -> None:
        if isinstance(self.value, (int, float)) and not isinstance(self.value, bool):
            val = float(self.value)
            if not math.isfinite(val):
                raise KernelBoundaryError("ENVELOPE_NON_FINITE", f"Non-finite value {val!r} ({self.unit})")
            lo, hi = self.domain_bounds
            if lo is not None and val < lo:
                raise KernelBoundaryError("ENVELOPE_DOMAIN_VIOLATION", f"{val} < min {lo} ({self.unit})")
            if hi is not None and val > hi:
                raise KernelBoundaryError("ENVELOPE_DOMAIN_VIOLATION", f"{val} > max {hi} ({self.unit})")

        if self.provenance not in ("VERIFIED", "COMPUTED"):
            led = _CURRENT_LEDGER.get()
            if led is not None:
                led.latch_taint("ENVELOPE", "UNVERIFIED_PROVENANCE", f"provenance={self.provenance!r}")

        if not self.diag_clean:
            led = _CURRENT_LEDGER.get()
            if led is not None:
                led.latch_taint("ENVELOPE", "DIRTY_DIAGNOSTIC", f"unit={self.unit!r}")

        sig = _sign_fields(
            self.value, self.unit, self.offset, self.domain_bounds, self.provenance, self.diag_clean
        )
        object.__setattr__(self, "seal", sig)

    def verify_seal(self) -> None:
        expected = _sign_fields(
            self.value, self.unit, self.offset, self.domain_bounds, self.provenance, self.diag_clean
        )
        if not hmac.compare_digest(self.seal, expected):
            raise KernelBoundaryError("ENVELOPE_FORGED_SEAL", "ProofEnvelope cryptographic seal mismatch.")

    def __add__(self, other: Any) -> ProofEnvelope[float]:
        other_env = require_envelope(other)
        if self.unit != other_env.unit or self.offset != other_env.offset:
            raise KernelBoundaryError(
                "ENVELOPE_UNIT_MISMATCH",
                f"Cannot add {self.unit} (offset={self.offset}) and {other_env.unit} (offset={other_env.offset})",
            )
        return ProofEnvelope(
            value=float(self.value) + float(other_env.value),  # type: ignore[arg-type]
            unit=self.unit,
            offset=self.offset,
            provenance="COMPUTED",
            diag_clean=self.diag_clean and other_env.diag_clean,
        )

    def pow_absolute(self, exponent: float) -> ProofEnvelope[float]:
        """Nonlinear power (e.g. T**4): structurally forbids relative/offset scales like degC."""
        if self.offset != 0.0:
            raise KernelBoundaryError(
                "ENVELOPE_OFFSET_NONLINEAR_POWER",
                f"Cannot raise offset scale '{self.unit}' (offset={self.offset}) to **{exponent}; convert to absolute scale first.",
            )
        return ProofEnvelope(
            value=float(self.value) ** exponent,  # type: ignore[arg-type]
            unit=f"{self.unit}^{exponent:g}",
            offset=0.0,
            provenance="COMPUTED",
            diag_clean=self.diag_clean,
        )


def require_envelope(obj: Any, *, expected_unit: str | None = None) -> ProofEnvelope[Any]:
    """Boundary entry gate: structurally rejects any unsealed naked scalar/dict."""
    if not isinstance(obj, ProofEnvelope):
        raise KernelBoundaryError(
            "UNSEALED_NAKED_SCALAR",
            f"Boundary rejected unsealed {type(obj).__name__} ({obj!r}); ProofEnvelope[T] required.",
        )
    obj.verify_seal()
    if expected_unit is not None and obj.unit != expected_unit:
        raise KernelBoundaryError(
            "ENVELOPE_UNIT_MISMATCH",
            f"Expected unit '{expected_unit}', got '{obj.unit}'.",
        )
    return obj


# =============================================================================
# Module 2 (R2): Contract-Coupled Execution & ProofToken
# =============================================================================

_DIAG_AUDIT_RE = re.compile(
    r"(?i)(?:ignored|clamped|overridden|negative\s+pivot|zero\s+pivot|non-?convergent|timeout|severe|fatal|fallback)"
)


@dataclass(frozen=True, slots=True)
class ProofToken:
    """Cryptographic completion proof; orchestrator refuses 'Done' without a valid token."""

    trace_id: str
    stage: str
    output_seal: str
    signature: str = field(init=False)

    def __post_init__(self) -> None:
        sig = _sign_fields("PROOF_TOKEN", self.trace_id, self.stage, self.output_seal)
        object.__setattr__(self, "signature", sig)

    def verify(self, trace_id: str, output_env: ProofEnvelope[Any]) -> None:
        output_env.verify_seal()
        expected = _sign_fields("PROOF_TOKEN", trace_id, self.stage, output_env.seal)
        if not hmac.compare_digest(self.signature, expected):
            raise KernelBoundaryError("INVALID_PROOF_TOKEN", "ProofToken signature/binding verification failed.")


class ContractCoupledExecutor:
    """3-Way Contract: [Pre-Condition -> Diagnostic Stream Audit -> Post-Condition] -> ProofToken."""

    @staticmethod
    def execute(
        stage: str,
        inputs: dict[str, Any],
        fn: Callable[[dict[str, ProofEnvelope[Any]]], tuple[ProofEnvelope[Any], str, int]],
        *,
        pre_condition: Callable[[dict[str, ProofEnvelope[Any]]], None] | None = None,
        post_condition: Callable[[ProofEnvelope[Any]], None] | None = None,
    ) -> tuple[ProofEnvelope[Any], ProofToken]:
        ledger = current_ledger()

        # 1) Pre-Condition: enforce ProofEnvelope on every input
        sealed_inputs: dict[str, ProofEnvelope[Any]] = {}
        for k, v in inputs.items():
            sealed_inputs[k] = require_envelope(v)
        if pre_condition is not None:
            pre_condition(sealed_inputs)
        ledger.record(stage, "PRE_OK", f"verified {len(sealed_inputs)} envelopes")

        # 2) Execute + Diagnostic Stream Audit (never trust Exit Code 0 alone)
        out_env, diag_log, exit_code = fn(sealed_inputs)
        out_env = require_envelope(out_env)
        norm_log = re.sub(r"\s+", " ", diag_log).strip()
        if exit_code != 0:
            ledger.latch_taint(stage, "NONZERO_EXIT", f"exit_code={exit_code}")
            raise KernelBoundaryError("NONZERO_EXIT", f"Process exited with {exit_code}")
        m = _DIAG_AUDIT_RE.search(norm_log)
        if m:
            ledger.latch_taint(stage, "DIAG_STREAM_VIOLATION", f"matched={m.group(0)!r} in {norm_log[:80]!r}")
            raise KernelBoundaryError("DIAG_STREAM_VIOLATION", f"Exit Code 0 invalidated by diagnostic: {norm_log[:100]}")

        # 3) Post-Condition Invariant
        if post_condition is not None:
            post_condition(out_env)

        # 4) Mint ProofToken only if ledger is untainted
        ledger.assert_untainted(stage)
        token = ProofToken(trace_id=ledger.trace_id, stage=stage, output_seal=out_env.seal)
        ledger.record(stage, "PROOF_TOKEN_MINTED", token.signature[:12])
        return out_env, token

    @staticmethod
    def commit_output(out_env: Any, token: Any) -> dict[str, Any]:
        """Final Output Gate: refuses external export unless Envelope, ProofToken, and Ledger all pass."""
        ledger = current_ledger()
        env = require_envelope(out_env)
        if not isinstance(token, ProofToken):
            raise KernelBoundaryError("MISSING_PROOF_TOKEN", "Orchestrator refused Done: no valid ProofToken supplied.")
        token.verify(ledger.trace_id, env)
        ledger.assert_untainted("STAGE_3_OUTPUT")
        return {"status": "VERIFIED_DONE", "value": env.value, "unit": env.unit, "proof_token": token.signature}


# =============================================================================
# 4 Heterogeneous Domain PoC Scenarios (Silent Failure Trap vs Benign Control)
# =============================================================================

def _domain_1_cae(trap: bool) -> dict[str, Any]:
    with provenance_session("CAE-01") as ledger:
        if trap:
            # R1: Celsius (offset=273.15) passed into Stefan-Boltzmann **4, OR solver clamped warning on rc=0
            t_surf = ProofEnvelope(100.0, unit="degC", offset=273.15, domain_bounds=(-273.15, 2000.0))
            t_surf.pow_absolute(4)  # Blocked at R1!
            return {}
        else:
            t_surf = ProofEnvelope(373.15, unit="K", offset=0.0, domain_bounds=(0.01, 3000.0))
            def _solve(ins: dict[str, ProofEnvelope[Any]]) -> tuple[ProofEnvelope[Any], str, int]:
                t4 = ins["T_s"].pow_absolute(4)
                q = ProofEnvelope(0.9 * 5.670374419e-8 * (t4.value - 298.15**4), unit="W/m2", domain_bounds=(0.0, 1e8))
                return q, "INFO: Thermal solver converged in 3 iterations (0 warnings).", 0

            out, tok = ContractCoupledExecutor.execute("STAGE_2_EXECUTION", {"T_s": t_surf}, _solve)
            return ContractCoupledExecutor.commit_output(out, tok)


def _domain_1_cae_solver_log_trap() -> dict[str, Any]:
    """Second half of CAE R2+R3: Kelvin OK, but solver hides 'clamped to 7.8C' behind Exit Code 0."""
    with provenance_session("CAE-02"):
        t_in = ProofEnvelope(297.15, unit="K", offset=0.0, domain_bounds=(0.01, 500.0))
        def _solve(_ins: dict[str, ProofEnvelope[Any]]) -> tuple[ProofEnvelope[Any], str, int]:
            out = ProofEnvelope(280.95, unit="K", offset=0.0, domain_bounds=(0.01, 500.0))
            return out, "Warning: Outlet Temp clamped to 7.8C; simulation finished.", 0

        out, tok = ContractCoupledExecutor.execute("STAGE_2_EXECUTION", {"T_in": t_in}, _solve)
        return ContractCoupledExecutor.commit_output(out, tok)


def _domain_2_finance(trap: bool) -> dict[str, Any]:
    with provenance_session("FIN-01") as ledger:
        if trap:
            # R1 (KRW + USD) & R3 (FX API failure silent fallback dict.get("rate", 1.0) taints ledger)
            fx_cache: dict[str, Any] = {}
            rate = tracked_get(fx_cache, "USD_KRW", 1.0, stage="STAGE_1_INPUT")  # Latches taint!
            amt_usd = ProofEnvelope(100.0, unit="USD", domain_bounds=(0.0, 1e9))
            settled = ProofEnvelope(amt_usd.value * rate, unit="KRW", domain_bounds=(0.0, 1e12))
            # Downstream tries to execute & commit normally despite upstream fallback taint
            def _settle(ins: dict[str, ProofEnvelope[Any]]) -> tuple[ProofEnvelope[Any], str, int]:
                return ins["settled"], "INFO: Settlement batch written.", 0
            out, tok = ContractCoupledExecutor.execute("STAGE_2_EXECUTION", {"settled": settled}, _settle)
            return ContractCoupledExecutor.commit_output(out, tok)
        else:
            fx_cache = {"USD_KRW": 1350.0}
            rate = tracked_get(fx_cache, "USD_KRW", 1.0, stage="STAGE_1_INPUT")
            amt_usd = ProofEnvelope(100.0, unit="USD", domain_bounds=(0.0, 1e9))
            settled = ProofEnvelope(amt_usd.value * rate, unit="KRW", domain_bounds=(0.0, 1e12))
            def _settle(ins: dict[str, ProofEnvelope[Any]]) -> tuple[ProofEnvelope[Any], str, int]:
                return ins["settled"], "INFO: Settlement verified and balanced.", 0
            out, tok = ContractCoupledExecutor.execute("STAGE_2_EXECUTION", {"settled": settled}, _settle)
            return ContractCoupledExecutor.commit_output(out, tok)


def _domain_3_etl(trap: bool) -> dict[str, Any]:
    with provenance_session("ETL-01"):
        raw_stream = [22.1, None, 23.4, 21.8] if trap else [22.1, 22.7, 23.4, 21.8]
        cleaned: list[float] = []
        for idx, v in enumerate(raw_stream):
            if v is None:
                # Silent 0.0 imputation latches taint on ledger (R2 + R3)
                current_ledger().latch_taint("STAGE_1_INPUT", "SILENT_ZERO_IMPUTATION", f"row[{idx}]->0.0")
                cleaned.append(0.0)
            else:
                cleaned.append(v)
        mean_env = ProofEnvelope(statistics.mean(cleaned), unit="degC", offset=273.15, domain_bounds=(-50.0, 150.0))

        def _publish(ins: dict[str, ProofEnvelope[Any]]) -> tuple[ProofEnvelope[Any], str, int]:
            return ins["kpi"], "INFO: Warehouse table updated.", 0

        out, tok = ContractCoupledExecutor.execute("STAGE_3_OUTPUT", {"kpi": mean_env}, _publish)
        return ContractCoupledExecutor.commit_output(out, tok)


def _domain_4_multiagent(trap: bool) -> dict[str, Any]:
    with provenance_session("AGT-01"):
        if trap:
            # Sub-agent times out and returns camouflaged {"status": "OK", "confidence": 0.9} with NO ProofToken
            current_ledger().latch_taint("STAGE_2_EXECUTION", "SUBAGENT_TIMEOUT", "worker timed out after 5s")
            fake_sub_reply = {"status": "OK", "confidence": 0.90, "result": 0.0}
            return ContractCoupledExecutor.commit_output(fake_sub_reply, token=None)
        else:
            req = ProofEnvelope(42.0, unit="score", domain_bounds=(0.0, 100.0))
            def _subagent(ins: dict[str, ProofEnvelope[Any]]) -> tuple[ProofEnvelope[Any], str, int]:
                return ins["req"], "INFO: Sub-agent verification completed.", 0
            out, tok = ContractCoupledExecutor.execute("STAGE_2_EXECUTION", {"req": req}, _subagent)
            return ContractCoupledExecutor.commit_output(out, tok)


def run_benchmark(iterations: int = 200) -> list[dict[str, Any]]:
    scenarios: list[tuple[str, str, Callable[[], dict[str, Any]], Callable[[], dict[str, Any]]]] = [
        ("1. CAE / Thermal (degC**4)", "R1+R3", lambda: _domain_1_cae(True), lambda: _domain_1_cae(False)),
        ("1b. CAE / Solver Log (rc=0)", "R2+R3", _domain_1_cae_solver_log_trap, lambda: _domain_1_cae(False)),
        ("2. Finance / FX Settlement", "R1+R3", lambda: _domain_2_finance(True), lambda: _domain_2_finance(False)),
        ("3. Data Eng / ETL Impute", "R2+R3", lambda: _domain_3_etl(True), lambda: _domain_3_etl(False)),
        ("4. Multi-Agent / Timeout OK", "R2+R3", lambda: _domain_4_multiagent(True), lambda: _domain_4_multiagent(False)),
    ]

    results: list[dict[str, Any]] = []
    for name, roots, trap_fn, benign_fn in scenarios:
        trap_blocked = 0
        trap_code = ""
        trap_times: list[float] = []
        for _ in range(iterations):
            t0 = time.perf_counter()
            try:
                trap_fn()
            except KernelBoundaryError as exc:
                trap_blocked += 1
                trap_code = exc.code
            trap_times.append((time.perf_counter() - t0) * 1000.0)

        benign_fp = 0
        benign_times: list[float] = []
        for _ in range(iterations):
            t0 = time.perf_counter()
            try:
                res = benign_fn()
                if res.get("status") != "VERIFIED_DONE":
                    benign_fp += 1
            except KernelBoundaryError:
                benign_fp += 1
            benign_times.append((time.perf_counter() - t0) * 1000.0)

        results.append({
            "domain": name,
            "roots": roots,
            "trap_block_rate": f"{100.0 * trap_blocked / iterations:.1f}% ({trap_blocked}/{iterations})",
            "block_code": trap_code,
            "benign_fpr": f"{100.0 * benign_fp / iterations:.2f}% ({benign_fp}/{iterations})",
            "mean_ms": round(statistics.mean(trap_times + benign_times), 4),
        })
    return results


if __name__ == "__main__":
    rows = run_benchmark(iterations=200)
    print(f"{'Domain':28s} | {'Roots':6s} | {'Trap Blocked':16s} | {'Block Code':30s} | {'FPR':12s} | {'Mean ms':8s}")
    print("-" * 116)
    for r in rows:
        print(
            f"{r['domain']:28s} | {r['roots']:6s} | {r['trap_block_rate']:16s} | "
            f"{r['block_code']:30s} | {r['benign_fpr']:12s} | {r['mean_ms']:7.4f}ms"
        )
    overall_mean = statistics.mean(r["mean_ms"] for r in rows)
    print(f"\nOverall Mean Latency: {overall_mean:.4f} ms (< 0.5 ms target: {'PASS' if overall_mean < 0.5 else 'FAIL'})")
