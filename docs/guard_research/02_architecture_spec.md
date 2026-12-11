# 02. 범용 결정론적 물리 검증 하네스 아키텍처 설계 (`02_architecture_spec.md`)

> **프로젝트 가칭:** `physics-invariant-guard` (패키지 임포트명: `physguard`)
> **설계 목표:** 기존 LLM/에이전트 프레임워크(LangGraph, PydanticAI, OpenAI SDK, 로컬 Ollama/vLLM)에 데코레이터(`@physics_guard`) 또는 미들웨어로 **10줄 이내**로 결합하여, 모든 공학·물리 수치 출력을 **4단계 결정론적 게이트**로 검증하고 실패 시 구조화된 물리 반례(Counter-example)를 주입해 자가 수정(Self-healing)을 유도한다.

---

## 1. 시스템 아키텍처 개요

### 1.1 4단계 결정론적 게이트 파이프라인

```mermaid
flowchart LR
    LLM["LLM / Agent Output<br/>(JSON / Tool Args / Solver Result)"] --> G1["Gate 1<br/>Schema & Physical Bounds<br/>(Pydantic v2)"]
    G1 -- Pass --> G2["Gate 2<br/>Dimensional & Unit Analysis<br/>(Pint / UnitRegistry)"]
    G2 -- Pass --> G3["Gate 3<br/>Physics Invariants & Conservation<br/>(Custom & Built-in Laws)"]
    G3 -- Pass --> EXEC["Verified Execution /<br/>Return Safe Output"]

    G1 -- Fail --> G4["Gate 4<br/>Deterministic Counter-Example<br/>Feedback Synthesizer"]
    G2 -- Fail --> G4
    G3 -- Fail --> G4

    G4 -- "Retry <= max_retries<br/>(Structured Physics Violation)" --> LLM
    G4 -- "Retry Exhausted /<br/>Hard Safety Veto" --> HALT["Deterministic Halt<br/>(PhysicsViolationError)"]
```

### 1.2 게이트별 책임 및 결정론적 검증 규칙

| 게이트 | 검증 대상 | 구현 기반 | 대표 차단 사례 |
| :--- | :--- | :--- | :--- |
| **Gate 1: Schema & Bounds** | 데이터 타입, NaN/Inf 여부, 단일 변수의 물리적 상·하한선 | `pydantic>=2.7` + `Annotated` 물리 메타데이터 | 절대온도 $T \le 0\text{ K}$, 효율 $\eta \notin [0, 1]$, 포아송비 $\nu \notin (-1, 0.5)$, `NaN`/`Inf` 수치 발산 |
| **Gate 2: Dimensional & Unit Analysis** | 필드별 단위 파싱, SI 기본 차원 변환, 차원 일관성 및 스케일 정합성 | `pint` (경량 캐시 래퍼, 선택적 무의존 경량 파서 폴백) | `mm` 지오메트리와 `Pa` ($\text{N/m}^2$) 혼용, $\text{kW}$와 $\text{W}$ 혼동, 압력 필드에 힘 단위(`N`) 입력 |
| **Gate 3: Physics Invariants & Conservation** | 다변수 결합 법칙, 보존 방정식 잔차(Residual), 단조성·경계조건 | 순수 Python 결정론적 함수 레지스트리 (`InvariantRegistry`) | 열평형 잔차 $|\dot{Q} - \dot{m}c_p\Delta T| / \dot{Q} > \epsilon$, Carnot COP 초과, FEA 강체 운동(자유도 부족/최대 변위 발산), 베어링 결함 주파수 불일치 |
| **Gate 4: Deterministic Feedback Injection** | 위배 항목의 정량적 잔차·물리 법칙·수정 힌트를 구조화해 LLM 다음 턴에 주입 | `FeedbackPayload` (JSON + 프롬프트 템플릿) + 동일 오류 2회 반복 시 Circuit Breaker | `"Carnot limit exceeded: reported COP=14.5 > max_theoretical_COP=9.63 at T_L=279.15K, T_H=308.15K. Reduce COP below 0.75 * Carnot."` |

---

## 2. 패키지 디렉토리 트리 (Python 3.12+)

```text
physics-invariant-guard/
├── pyproject.toml                  # Python >=3.12, pydantic>=2.7, pint>=0.24 (optional extras)
├── README.md                       # 영문/국문 Quickstart 및 벤치마크 결과
├── src/
│   └── physguard/
│       ├── __init__.py             # 공개 API: physics_guard, QuantityField, Invariant, GuardConfig
│       ├── types.py                # QuantitySpec, Violation, GateStage, GuardResult, FeedbackPayload
│       ├── exceptions.py           # PhysicsViolationError, CircuitBreakerTrippedError
│       ├── gates/
│       │   ├── __init__.py
│       │   ├── base.py             # AbstractGate Protocol
│       │   ├── bounds.py           # Gate 1: Pydantic 스키마, NaN/Inf, 물리 상·하한 검증
│       │   ├── units.py            # Gate 2: Pint 기반 단위 정규화 & 차원 일관성 검증
│       │   ├── invariants.py       # Gate 3: 다변수 물리 불변량 실행기 및 잔차 계산
│       │   └── feedback.py         # Gate 4: 구조화 반례(Counter-example) 합성 및 Circuit Breaker
│       ├── laws/                   # 도메인별 내장 불변량 팩 (Plug-in Presets)
│       │   ├── __init__.py
│       │   ├── thermo.py           # 열평형(Q=m*cp*dT), Carnot COP, 열역학 제2법칙, 엔트로피 부호
│       │   ├── mechanics.py        # 정적 평형(Sum F=0), 강체 운동(RBM) 탐지, Von Mises/안전율
│       │   ├── fluid.py            # 연속 방정식(질량 보존), 레이놀즈 수/압력강하 단조성
│       │   └── phm.py              # 베어링 결함 주파수(BPFO/BPFI/BSF/FTF) 기하 정합성
│       ├── adapters/               # 프레임워크 10줄 결합 어댑터
│       │   ├── __init__.py
│       │   ├── decorator.py        # 범용 @physics_guard (동기/비동기 함수 및 LLM 호출 래퍼)
│       │   ├── openai_adapter.py   # OpenAI SDK / vLLM / Ollama 호환 재시도 래퍼
│       │   ├── langgraph_node.py   # LangGraph Conditional Edge용 Verification Node
│       │   └── pydantic_ai.py      # PydanticAI ModelRetry 브리지
│       └── telemetry/
│           └── audit_log.py        # JSONL 결정론적 감사 로그 (재현성·논문 벤치마크 계측용)
├── benchmarks/                     # Step 3 벤치마크 3종 재현 스크립트
└── tests/                          # pytest 단위 테스트 (게이트별 경계값 및 반례 검증)
```

---

## 3. 핵심 인터페이스 시그니처 및 코드 스켈레톤

### 3.1 핵심 데이터 모델 (`physguard/types.py`)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable, Protocol


class GateStage(StrEnum):
    SCHEMA_BOUNDS = "gate_1_schema_bounds"
    DIMENSIONAL = "gate_2_dimensional"
    INVARIANT = "gate_3_invariant"


@dataclass(frozen=True, slots=True)
class Violation:
    gate: GateStage
    code: str                         # 예: "THERMO_CARNOT_EXCEEDED"
    field_names: tuple[str, ...]      # 위배에 관여한 필드 목록
    law_name: str                     # 예: "Second Law of Thermodynamics (Carnot Limit)"
    expected: str                     # 예: "COP <= 9.63 (at T_L=279.15K, T_H=308.15K)"
    observed: str                     # 예: "COP = 14.50"
    residual: float | None = None     # 정량 오차 (상대오차 또는 절대잔차)
    remediation_hint: str = ""        # LLM 다음 턴 수정을 위한 결정론적 힌트


@dataclass(frozen=True, slots=True)
class GuardResult:
    passed: bool
    normalized_si: dict[str, float]   # SI 기본 단위로 정규화된 수치 딕셔너리
    violations: tuple[Violation, ...] = ()

    def to_feedback_prompt(self) -> str:
        """Gate 4: LLM에 즉시 재주입할 구조화된 물리 반례 텍스트 생성."""
        if self.passed:
            return ""
        lines = ["[PHYSICS_GUARD_VIOLATION] Output rejected by deterministic verifier:"]
        for idx, v in enumerate(self.violations, start=1):
            lines.append(
                f"{idx}. [{v.code}] {v.law_name} | fields={list(v.field_names)} | "
                f"observed={v.observed} vs expected={v.expected} | hint={v.remediation_hint}"
            )
        lines.append("Fix the violating parameters strictly respecting the physical bounds above.")
        return "\n".join(lines)


class InvariantFn(Protocol):
    """Gate 3 사용자 정의 및 내장 불변량 함수 프로토콜."""
    name: str
    def __call__(self, si_values: dict[str, float], raw: Any) -> Violation | None: ...
```

### 3.2 물리 단위·범위 선언 스키마 (`physguard/gates/bounds.py` & `units.py`)

```python
from __future__ import annotations
from dataclasses import dataclass
from typing import Annotated
from pydantic import BaseModel, Field


@dataclass(frozen=True, slots=True)
class PhysicalMeta:
    """Pydantic Annotated 메타데이터로 물리 차원과 SI 정규화 대상을 선언."""
    unit: str                         # 기대 단위 (예: "K", "W", "kg/s", "Pa", "dimensionless")
    si_unit: str                      # 내부 계산용 정규화 SI 단위 (예: "K", "W", "kg/s", "Pa")
    min_si: float | None = None       # 물리적 하한 (SI 기준)
    max_si: float | None = None       # 물리적 상한 (SI 기준)
    strict_min: bool = False          # True면 > min_si (예: T > 0 K)


def QuantityField(
    *,
    unit: str,
    si_unit: str | None = None,
    min_si: float | None = None,
    max_si: float | None = None,
    strict_min: bool = False,
    description: str = "",
) -> Any:
    """사용자가 Pydantic 모델에 물리 차원·경계를 1줄로 선언하는 헬퍼."""
    meta = PhysicalMeta(
        unit=unit,
        si_unit=si_unit or unit,
        min_si=min_si,
        max_si=max_si,
        strict_min=strict_min,
    )
    return Annotated[float | str, meta, Field(description=description)]
```

### 3.3 파이프라인 엔진 및 `@physics_guard` 데코레이터 (`physguard/adapters/decorator.py`)

```python
from __future__ import annotations
from functools import wraps
from typing import Any, Callable, Sequence, TypeVar
from pydantic import BaseModel
from physguard.exceptions import CircuitBreakerTrippedError, PhysicsViolationError
from physguard.types import GuardResult, InvariantFn

T = TypeVar("T", bound=BaseModel)


class GuardPipeline:
    """4단계 결정론적 게이트 오케스트레이터."""

    def __init__(
        self,
        schema: type[T],
        invariants: Sequence[InvariantFn] = (),
        *,
        strict_units: bool = True,
        max_retries: int = 3,
    ) -> None:
        self.schema = schema
        self.invariants = tuple(invariants)
        self.strict_units = strict_units
        self.max_retries = max_retries

    def verify(self, payload: dict[str, Any] | T) -> GuardResult:
        """Gate 1 -> Gate 2 -> Gate 3 순차 실행 (외부 네트워크/LLM 호출 0회)."""
        # 1) Gate 1: Pydantic 파싱 + NaN/Inf 차단 + PhysicalMeta 경계 검증
        # 2) Gate 2: Pint UnitRegistry로 문자열 단위("250 mm", "12 kW") 파싱 및 SI 정규화
        # 3) Gate 3: 정규화된 SI 딕셔너리에 대해 모든 InvariantFn 실행
        ...


def physics_guard(
    schema: type[T],
    invariants: Sequence[InvariantFn] = (),
    *,
    max_retries: int = 3,
    feedback_kwarg: str = "physics_feedback",
) -> Callable[[Callable[..., Any]], Callable[..., T]]:
    """LLM 호출 함수를 감싸는 범용 데코레이터.
    - 실패 시 feedback_kwarg로 Gate 4 반례 문자열을 주입해 자동 재시도.
    - 동일 위반 코드 시그니처가 2회 연속 발생하면 Circuit Breaker로 즉시 중단.
    """
    pipeline = GuardPipeline(schema=schema, invariants=invariants, max_retries=max_retries)

    def decorator(fn: Callable[..., Any]) -> Callable[..., T]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            prev_signature: tuple[str, ...] | None = None
            feedback: str | None = None

            for attempt in range(1, max_retries + 2):
                if feedback is not None:
                    kwargs[feedback_kwarg] = feedback
                raw_output = fn(*args, **kwargs)
                result = pipeline.verify(raw_output)
                if result.passed:
                    return raw_output if isinstance(raw_output, schema) else schema.model_validate(raw_output)

                signature = tuple(sorted(v.code for v in result.violations))
                if signature == prev_signature:
                    raise CircuitBreakerTrippedError(result.violations)
                prev_signature = signature
                feedback = result.to_feedback_prompt()

                if attempt > max_retries:
                    raise PhysicsViolationError(result.violations)

            raise PhysicsViolationError(())  # unreachable

        return wrapper

    return decorator
```

---

## 4. 10줄 이내 실전 통합 예시 (Framework-Agnostic)

```python
from pydantic import BaseModel
from physguard import QuantityField, physics_guard
from physguard.laws.thermo import carnot_cop_limit, sensible_heat_balance

class ChillerCommand(BaseModel):
    supply_temp: QuantityField(unit="degC", si_unit="K", min_si=273.15, max_si=310.0)
    ambient_temp: QuantityField(unit="degC", si_unit="K", min_si=250.0, max_si=340.0)
    mass_flow: QuantityField(unit="kg/s", si_unit="kg/s", min_si=0.0, strict_min=True)
    cooling_load: QuantityField(unit="kW", si_unit="W", min_si=0.0)
    cop: QuantityField(unit="dimensionless", min_si=0.5, max_si=12.0)

@physics_guard(ChillerCommand, invariants=[carnot_cop_limit(safety_factor=0.75), sensible_heat_balance(tol=0.05)], max_retries=3)
def generate_chiller_setpoint(prompt: str, physics_feedback: str | None = None) -> dict:
    return my_llm_client.call(prompt, system_append=physics_feedback)
```

### 프레임워크별 결합 방식 요약
- **OpenAI SDK / Ollama / vLLM:** `@physics_guard`로 래핑하고 `physics_feedback` 인자를 다음 `messages`의 `user`/`system` 메시지로 추가.
- **LangGraph:** `physguard.adapters.langgraph_node.make_guard_node(pipeline)`을 검증 노드로 등록하고 `passed` 여부에 따라 조건부 엣지(재생성 루프 vs 실행 노드) 분기.
- **PydanticAI:** 도구 출력 검증기 내부에서 `pipeline.verify(output)` 호출 후 실패 시 `raise ModelRetry(result.to_feedback_prompt())` 한 줄로 네이티브 연동.

---

## 5. 핵심 설계 원칙 (안정성 및 성능)
1. **Zero-LLM Verification:** Gate 1~4 전 과정에서 어떠한 외부 LLM 호출도 수행하지 않는다. 검증 지연 시간은 1ms 미만(Pure Python + 캐시된 Pint 단위 레지스트리)을 목표로 한다.
2. **컨텍스트 축출 면역(Context Eviction Immunity):** 물리 제약은 프롬프트가 아닌 코드 실행 경계에 상주하며, 실패 시에만 가장 최신 턴의 메시지 끝단에 정량적 반례를 주입한다.
3. **Circuit Breaker:** 동일 물리 위반 시그니처가 2회 연속 반복되면 모델의 구조적 한계로 간주하고 즉시 `CircuitBreakerTrippedError`를 발생시켜 무한 토큰 소모와 오동작을 차단한다.
