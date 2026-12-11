# `physguard` v0.4.0 Structural Kernel Architecture: Eliminating `R1~R3` by Construction

- **설계 목표:** `docs/root_of_root_analysis.md`에서 규명한 3대 내부 구조 원인(`R1` 표현 공간 차원 붕괴, `R2` 목적 함수 분리·인식론적 맹목, `R3` 상태 비저장 경계 전이)을 사후 AST/정규식 추측이 아닌 **실행 커널의 타입·계약·컨텍스트 원장 구조 자체**로 원천 차단한다.
- **구현 제약:** 외부 패키지 0개(순수 Python 표준 라이브러리: `contextvars`, `dataclasses`, `hashlib`, `hmac`, `typing`), 목표 평균 지연시간 **`< 0.5 ms`**, 정상 대조군 **FPR `0.00%`**.
- **PoC 실증 코드:** `experiments/v04_kernel_poc.py`

---

## 1. 3대 구조적 해결 모듈 및 실패-폐쇄(Fail-Closed) 전이 규칙

```mermaid
flowchart LR
    subgraph S1["STAGE_1_INPUT (R1 봉쇄)"]
        RAW["Raw Input / Scalar"] --> ENV["ProofEnvelope[T]<br/>(value, unit, offset, bounds,<br/>provenance, HMAC seal)"]
        ENV -->|Unsealed Scalar / NaN /<br/>Out-of-Bounds| REJ1["FAIL-CLOSED<br/>BoundaryViolation"]
    end

    subgraph S2["STAGE_2_EXECUTION (R2 봉쇄)"]
        ENV --> PRE["1. Pre-Condition"]
        PRE --> EXEC["Domain Compute / Solver / Agent"]
        EXEC --> DIAG["2. Diagnostic Stream Audit<br/>(Normalized Log Scan)"]
        DIAG --> POST["3. Post-Condition Invariant"]
        POST -->|All Pass & Untainted| TOK["Mint ProofToken<br/>(HMAC-SHA256)"]
        DIAG -->|Warning / Clamped / Timeout| TAINT["Latch Ledger<br/>tainted = True"]
    end

    subgraph S3["STAGE_3_OUTPUT (R3 봉쇄)"]
        TOK --> COMMIT["Orchestrator Commit Gate<br/>(Verify ProofToken + Ledger)"]
        TAINT -.->|contextvars Propagation| COMMIT
        COMMIT -->|Untainted + Valid Token| OUT["Verified Done / Export"]
        COMMIT -->|Tainted or Missing Token| REJ3["FAIL-CLOSED<br/>TaintedLedger / InvalidToken"]
    end
```

---

## 2. 모듈별 인터페이스 명세

### 2.1 `R1` 해결 — `ProofEnvelope[T]` (알몸 스칼라 퇴출 및 4D 메타데이터 캡슐화)
- **핵심 원리:** 물리량·금융량·센서값은 원시 `float`/`int`/`dict`로 경계를 통과할 수 없다. 반드시 불변 제네릭 캡슐 `ProofEnvelope[T]`로 봉인되어야 하며, 커널 런타임 비밀키 기반 HMAC 서명(`seal`)으로 위변조를 차단한다.
- **필드 구조:**
  - `value: T` (유한 수치 또는 검증된 페이로드)
  - `unit: str` (예: `"K"`, `"degC"`, `"W"`, `"USD"`, `"KRW"`, `"m/s2"`)
  - `offset: float` (절대 기준점 오프셋: Kelvin=`0.0`, Celsius=`273.15` — 비선형 거듭제곱 연산 시 `offset != 0.0`이면 타입 연산 단계에서 즉시 거부)
  - `domain_bounds: tuple[float | None, float | None]` (정의역 하한/상한)
  - `provenance: str` (`"VERIFIED"`, `"COMPUTED"`, `"FALLBACK"`, `"IMPUTED"`)
  - `diag_clean: bool` (생성 단계 진단 스트림 청정 여부)
- **실패-폐쇄 전이 규칙:**
  1. `require_envelope(x)` 경계 입구에서 미봉인 원시 `float`/`int`/`dict` 유입 시 즉시 `BoundaryViolationError(UNSEALED_NAKED_SCALAR)`.
  2. `a + b` / `a - b` 연산 시 `a.unit != b.unit`이면 즉시 `UnitMismatchError` (예: `KRW + USD`, `kW + W`).
  3. `a.pow_absolute(exp)` 호출 시 `a.offset != 0.0`이면 즉시 `OffsetScaleError` (예: `degC ** 4` 원천 차단).

### 2.2 `R2` 해결 — `ContractCoupledExecutor` & `ProofToken` (3중 계약 결합 실행)
- **핵심 원리:** 상위 오케스트레이터는 하위 솔버·함수·서브에이전트의 `Exit Code 0`이나 `status="OK"` 문자열을 절대 신뢰하지 않는다. 오직 3중 계약을 통과해 커널이 발급한 `ProofToken`만 완료(`Done`) 증거로 인정한다.
- **3중 실행 계약:**
  1. **Pre-Condition:** 입력 `ProofEnvelope` 무결성·서명·필수 경계조건 검증.
  2. **Diagnostic Stream Audit:** 하위 솔버/서브에이전트 로그·stderr 스트림을 공백/개행 정규화 후 스캔(`ignored`, `clamped`, `overridden`, `zero/negative pivot`, `non-convergent`, `timeout`, `fallback`). 위반 감지 시 `Exit Code 0`이어도 즉시 원장에 `taint` 각인 후 실패 처리.
  3. **Post-Condition Invariant:** 출력 `ProofEnvelope`에 도메인 불변식(에너지 보존, 환율 일관성, 결측률 0%, 응답 스키마) 적용.
- **승인 규칙:** `commit_output(envelope, token)`은 `token.verify()`와 `envelope.verify_seal()`을 모두 통과해야만 최종 출력 반출을 허용한다.

### 2.3 `R3` 해결 — `StatefulProvenanceLedger` (`contextvars` 기반 경계 간 혈통 원장)
- **핵심 원리:** Python 표준 라이브러리 `contextvars.ContextVar`를 이용해 `Input → Execution → Output` 전 경계와 중첩 호출을 관통하는 스레드/코루틴 안전 상태 원장을 유지한다.
- **단조 오염 래치(Monotonic Taint Latch):**
  - 파이프라인 어느 지점에서든 1회라도 폴백(`safe_get` 기본값 대체), 결측 대체(`0.0` imputation), 솔버 경고, 타임아웃이 발생하면 `ledger.latch_taint(stage, code, detail)`가 `tainted = True`를 **영구 각인(비가역)**한다.
  - 뒷단 함수가 예외를 삼키고 `status="OK"`를 반환하더라도 최종 직렬화 관문(`export_verified`)이 `ledger.is_tainted`를 검사해 외부 반출을 원천 차단한다(`TaintedLedgerError`).

---

## 3. 기존 `v0.3.1` 휴리스틱 대비 구조적 도약

| 차원 | `v0.3.1` (사후 정적/런타임 게이트) | `v0.4.0` Kernel (구조적 원천 봉쇄) |
| :--- | :--- | :--- |
| **`R1` 대응** | AST 변수명·대입문 오염 추적 (난독화/접미사 우회 가능) | `ProofEnvelope[T]` 타입 캡슐 강제 (알몸 스칼라 자체 불가) |
| **`R2` 대응** | `status="OK"` / `exit(0)` 패턴 사후 탐지 | `ProofToken` 미발급 시 오케스트레이터 `Done` 승인 자체 거부 |
| **`R3` 대응** | 단계별 독립 게이트 호출 (앞단 상태 손실 가능) | `contextvars` 단조 오염 원장 (앞단 1회 오염 → 최종 반출 영구 차단) |
| **적용 범위** | 공학(FEA/HVAC/PHM) 중심 | CAE·금융 정산·데이터 ETL·멀티에이전트 범용 적용 |
