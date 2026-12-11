# 04. 겨울방학 2주 완성 MVP 개발 로드맵 (`04_mvp_roadmap.md`)

> **문서 목적:** 기존 `ansys-slm-verifier` 프로젝트와의 명확한 아키텍처 계층 분리(상위 호환 Core Engine 포지셔닝) 전략을 수립하고, 겨울방학 기간 **2주(14일)** 안에 PyPI 배포, 벤치마크 3종 데모, 영문/국문 문서화까지 완주할 수 있는 실행 로드맵을 정의한다.

---

## 1. `ansys-slm-verifier`와의 포지셔닝 및 상위 호환 전략

두 프로젝트가 중복되거나 카니발라이제이션(Cannibalization)되지 않도록 **범용 코어 엔진(Core Engine)**과 **도메인 수직 어댑터(Domain Vertical)**로 명확히 계층화한다.

```mermaid
flowchart TB
    subgraph CORE["Core Open-Source Middleware: physics-invariant-guard (physguard)"]
        G1["Gate 1: Schema & Physical Bounds"]
        G2["Gate 2: Dimensional & Unit Analysis (Pint)"]
        G3["Gate 3: Generic Physics Invariants Registry"]
        G4["Gate 4: Counter-Example Feedback & Circuit Breaker"]
        AD["Framework Adapters: @physics_guard / LangGraph / PydanticAI / OpenAI"]
    end

    subgraph VERTICALS["Domain Verticals & Reference Applications"]
        V1["ansys-slm-verifier<br/>(MAPDL/PyMAPDL 파서, .err/.out 격리 실행,<br/>로컬 SLM 특화 FEA 검증기)"]
        V2["EnergyPlus / CDU Control Guard<br/>(열유체·데이터센터 냉각 제어 플러그인)"]
        V3["PHM / PLC Vibration Guard<br/>(회전기계 베어링 진단 플러그인)"]
    end

    CORE --> V1
    CORE --> V2
    CORE --> V3
```

### 계층 분리 원칙
| 구분 | `physics-invariant-guard` (`physguard`) | `ansys-slm-verifier` |
| :--- | :--- | :--- |
| **역할** | **범용 결정론적 물리 검증 미들웨어 (Core Engine)** | **ANSYS MAPDL + 로컬 SLM 특화 검증 하네스 (Flagship Vertical)** |
| **의존성** | 경량 순수 Python (`pydantic`, `pint`) — 솔버 무의존 | `physguard`를 코어 의존성으로 임포트 + ANSYS MAPDL/PyMAPDL 래퍼 |
| **타겟 사용자** | 산업용 AI/로보틱스/에너지/제조/과학 에이전트 개발자 전반 | CAE 엔지니어, FEA 자동화 연구자 |
| **포트폴리오 스토리** | *"특정 CAE 문제(`ansys-slm-verifier`)에서 발견한 Exit Code 0 침묵 실패 원리를 범용 오픈소스 미들웨어(`physguard`)로 추상화·일반화"* | *"범용 엔진의 가장 가혹한 실전 산업 적용 레퍼런스"* |

---

## 2. 2주 완성 MVP 개발 일정 (14-Day Sprint Plan)

### Week 1: 코어 게이트 엔진 & 단위/불변량 검증기 구현 (Day 1 ~ Day 7)

| 일차 | 마일스톤 | 핵심 구현 태스크 | 완료 기준 (Definition of Done) |
| :--- | :--- | :--- | :--- |
| **Day 1** | 프로젝트 부트스트랩 | `pyproject.toml`(uv/hatchling), `src/physguard/` 구조 생성, `types.py`, `exceptions.py`, CI(`ruff` + `mypy` + `pytest`) 설정 | `pytest` 빈 스위트 통과, `ruff check` & `mypy --strict` 0 에러 |
| **Day 2** | Gate 1 구현 | `gates/bounds.py`: Pydantic v2 `Annotated` 기반 `QuantityField`, `NaN/Inf` 차단, `min_si`/`max_si`/`strict_min` 검증 | 경계값(0 K, 음수 질량, NaN, 효율>1) 단위 테스트 15건 통과 |
| **Day 3** | Gate 2 구현 | `gates/units.py`: 싱글톤 캐시 `pint.UnitRegistry` 래퍼, 문자열 단위(`"250 mm"`, `"12 kW"`, `"35 degC"`) 파싱 및 SI 정규화, 차원 불일치 예외 매핑 | 차원 불일치(`N` vs `Pa`), 스케일 변환(`mm`→`m`, `RT`→`W`, `RPM`→`Hz`) 테스트 20건 통과 |
| **Day 4** | Gate 3 구현 | `gates/invariants.py` + `laws/` 내장 팩 3종(`thermo.py`, `mechanics.py`, `phm.py`): Carnot COP, 열평형, 강체 운동(RBM), 정적 평형, 베어링 BPFO/BPFI, Nyquist | 도메인별 정상/위반 시나리오 단위 테스트 30건 통과 (FPR 0%, SFCR 100%) |
| **Day 5** | Gate 4 & 파이프라인 통합 | `gates/feedback.py`: 구조화 반례(`to_feedback_prompt()`) 생성기, 동일 위반 2회 연속 차단 Circuit Breaker, `GuardPipeline` 통합 | 전체 파이프라인 end-to-end 검증 latency p99 < 2ms 달성 |
| **Day 6** | 프레임워크 어댑터 | `adapters/decorator.py`(`@physics_guard` sync/async), `openai_adapter.py`, `langgraph_node.py`, `pydantic_ai.py` 브리지 구현 | 10줄 이내 통합 예제 코드 4종(Mock LLM 기반) 전부 통과 |
| **Day 7** | 감사 로그 & Week 1 안정화 | `telemetry/audit_log.py`(JSONL 감사 로그), 코드 커버리지 90%+ 확보, `ansys-slm-verifier` 연동 인터페이스 검토 | `pytest --cov=physguard` ≥ 90%, Week 1 태그(`v0.1.0-alpha`) 릴리스 |

### Week 2: 벤치마크 3종 데모 + PyPI 배포 + 영문/국문 문서화 (Day 8 ~ Day 14)

| 일차 | 마일스톤 | 핵심 구현 태스크 | 완료 기준 (Definition of Done) |
| :--- | :--- | :--- | :--- |
| **Day 8** | Benchmark 1 & 2 구현 | `benchmarks/cae_fea_rbm.py` (50건), `benchmarks/datacenter_thermo.py` (50건) 합성 픽스처 및 평가 하네스 작성 | `No Guard` vs `Pydantic Only` vs `physguard` 정량 비교 JSON 리포트 자동 생성 |
| **Day 9** | Benchmark 3 & 리포트 생성 | `benchmarks/phm_bearing.py` (50건) 구현 + 전체 150건 통합 러너(`benchmarks/run_all.py`) 및 Markdown 요약표/차트 자동 생성 | 외부 솔버 없이 10초 내 150건 벤치마크 100% 재현 가능 |
| **Day 10** | 로컬 SLM 실측 검증 | Ollama 로컬 모델(예: Qwen2.5-7B / Llama-3.1-8B)로 Self-Healing Recovery Rate(SHRR) 실측 및 3턴 수렴 로그 수집 | 실제 LLM 대상 Gate 4 반례 주입 전/후 복구율 실측 데이터 확보 |
| **Day 11** | 패키징 & TestPyPI 검증 | `pyproject.toml` 메타데이터·라이선스(Apache-2.0 또는 MIT)·선택적 extras(`[langgraph]`, `[pydantic-ai]`) 정리, TestPyPI 배포 및 클린 가상환경 설치 테스트 | 클린 환경 `pip install physics-invariant-guard` 임포트 및 예제 정상 동작 |
| **Day 12** | README (영문/국문) 작성 | `README.md`(영문 메인, 아키텍처 Mermaid, 10줄 Quickstart, 벤치마크 대조표) + `README.ko.md`(국문) + `CONTRIBUTING.md` | 영문/국문 문서 내 모든 코드 스니펫 실행 검증 완료 |
| **Day 13** | PyPI 정식 배포 (`v0.1.0`) | GitHub Actions Trusted Publisher 기반 PyPI `v0.1.0` 자동 배포, GitHub Release 노트 작성 | PyPI 패키지 페이지 공개 및 설치 배지 정상 표시 |
| **Day 14** | 커뮤니티 공개 & 후속 연결 | GitHub Topics 설정(`ai-agents`, `guardrails`, `physics`, `cae`, `pydantic`), Show HN / Reddit(`r/LocalLLaMA`, `r/MachineLearning`) / LinkedIn 공개 초안 준비, `ansys-slm-verifier` 코어 마이그레이션 이슈 등록 | `v0.1.0` 공개 완료 및 차기 마일스톤(`v0.2.0`: SymPy 수식 파서, MCP 툴 가드) 백로그 확정 |

---

## 3. MVP 스코프 방어선 (Non-Goals for v0.1.0)
2주 일정을 지키기 위해 아래 항목은 의도적으로 `v0.1.0`에서 제외하고 `v0.2.0+`로 이월한다.
- **제외 1:** SymPy 기반 임의 자연어 미분방정식 자동 파싱 (초기엔 결정론적 Python 불변량 함수 + 내장 팩 3종에 집중).
- **제외 2:** 웹 대시보드 UI / 클라우드 SaaS 서버 (로컬 JSONL 감사 로그로 대체).
- **제외 3:** 실제 상용 CAE/BMS 바이너리 내장 번들링 (어댑터 프로토콜과 합성 픽스처만 포함).
