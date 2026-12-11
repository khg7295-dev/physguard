# 01. 기존 오픈소스 AI 가드레일 및 에이전트 검증 하네스 전수 조사 (Prior Art Audit)

> **문서 목적:** 2025~2026년 기준 공개된 주요 AI 가드레일, 구조화 출력 검증기, LLM 평가 프레임워크, 에이전트 런타임 샌드박스 생태계를 전수 조사하고, 산업용·공학 AI 에이전트의 **종료 코드 0 침묵 실패(Exit Code 0 Silent Failure)**를 막지 못하는 기술적 공백(Whitespace)을 규명한다.

---

## 1. 조사 대상 분류 및 비교 매트릭스

현재 오픈소스 생태계의 AI 검증·방어 도구는 크게 **4개 계층**으로 분화되어 있다:
1. **대화/보안 가드레일 & 방화벽:** NeMo Guardrails, Guardrails AI, LlamaFirewall, OpenGuardrails
2. **구조화 출력 & 제약 디코딩:** Instructor, Outlines, PydanticAI
3. **사후 평가 & 관측성(Eval/Observability):** TruLens, RAGAS, DeepEval
4. **2025~2026 에이전트 샌드박스 & 과학/물리 특화 에이전트:** E2B, NVIDIA OpenShell, OpenAI Agents SDK Guardrails, `psi-oss/get-physics-done`, `AndresCdo/PhysAI`

### 1.1 종합 비교표

| 프로젝트 / 프레임워크 | 주요 계층 | 검증 방식 (Probabilistic vs Deterministic) | 수치·단위·차원 검증 (Dimensional Consistency) | 도메인 물리 불변량 (보존법칙·단조성·경계조건) | 실행 전 드라이런(Dry-run) & 자가 수정 루프(Self-healing) | 핵심 한계 (산업/CAE 관점) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **NVIDIA NeMo Guardrails** | 정책/대화 가드레일 | 하이브리드 (Colang DSL 규칙 + LLM/분류기 기반 팩트체크) | 미지원 (커스텀 Python 액션 수동 작성 필요) | 미지원 | 도구 호출 전 인터셉트 가능, 물리 반례 기반 재시도 루프 없음 | 대화 흐름·RAG 안전성·API 허용 목록에 최적화. 수치 물리 정합성 판별 불가 |
| **Guardrails AI** | 입출력 스키마/검증기 | 결정론적 스키마(RAIL/Pydantic) + Hub 검증기(정규식/분류기/LLM) | 기본 미지원 (단순 `ValidRange` 수치 범위만 제공, 단위 파싱 없음) | 미지원 (단일 필드 검증 위주, 다변수 결합 불변량 부재) | `reask` 기반 재시도 루프 지원 (단, 일반 텍스트 에러 전달) | 단위 혼용(`mm` vs `m`) 및 다변수 보존법칙 위배 탐지 불가 |
| **Meta LlamaFirewall** (2025) | 에이전트 보안 방화벽 | 분류기(`PromptGuard 2`) + CoT 감사(`AlignmentCheck`) + 정적 분석(`CodeShield`) | 미지원 | 미지원 | 실시간 추론/코드 생성 인터셉트 지원 (보안 위협 차단 목적) | 프롬프트 인젝션·목표 탈취·취약 코드 방어 전용. 악의 없는 물리 환각 통과 |
| **Instructor** | 구조화 출력 추출 | 결정론적 JSON/Pydantic 파싱 + `@field_validator` | 미지원 (Pydantic 기본 타입만 검증) | 기본 미지원 (사용자 수동 코딩 필요, 표준 물리 라이브러리 부재) | Pydantic `ValidationError`를 LLM에 재주입하는 자동 재시도 지원 | 에러 메시지가 스키마 중심이며 차원 분석·물리 반례 진단 미제공 |
| **Outlines** | 토큰 레벨 제약 디코딩 | 결정론적 FSM/CFG(정규식·JSON Schema·BNF 문법) 마스킹 | 미지원 | 미지원 (문법적으로 불가능한 물리 수치 표현 불가) | 생성 단계에서 구문 오류 원천 차단 (재시도 불필요, 단 의미 검증 불가) | `efficiency: 1.45`나 `temp_kelvin: -50.0`도 합법적 `float`로 생성 |
| **PydanticAI** | 타입 안전 에이전트 프레임워크 | 결정론적 Pydantic 입출력/도구 인자 검증 | 미지원 | 미지원 | `ModelRetry` 예외를 통한 도구/출력 재시도 루프 내장 | 프레임워크 종속적이며 물리/단위 검증 엔진 내장 없음 |
| **TruLens** | 운영 트레이싱/평가 | 확률적 (LLM-as-a-Judge 기반 RAG Triad: Context/Groundedness/Answer) | 미지원 | 미지원 | 사후 모니터링/피드백 함수 (실행 전 차단 불가) | 비결정론적 LLM 심판이 공학 수치를 판정할 때 동반 환각 발생 |
| **RAGAS** | RAG 품질 평가 | 확률적 (LLM 기반 Faithfulness, Precision, Recall) | 미지원 | 미지원 | 오프라인 평가 전용 (런타임 게이트 불가) | 텍스트 문서 검색 충실도 전용, 물리/수치 시뮬레이션 무관 |
| **DeepEval** | LLM 단위 테스트 (CI/CD) | 확률적 (G-Eval, Toxicity, Bias) + 일부 규칙 기반 메트릭 | 미지원 | 미지원 | `pytest` 기반 CI/CD 검증 (런타임 드라이런 인터셉트 아님) | 에이전트 궤적(Trace) 평가에는 강하나 실시간 물리 제어 차단 불가 |
| **E2B / NVIDIA OpenShell** (2025~2026) | 에이전트 격리 샌드박스 | OS/커널/MicroVM 격리 + 네트워크/파일시스템 정책 | 미지원 | 미지원 | 격리 실행 후 결과 회수 (프로세스 종료 코드 중심) | 솔버가 물리적으로 틀린 답을 내고 `exit 0` 하면 정상 성공으로 판정 |
| **OpenGuardrails / OpenAI Agents SDK** (2025~2026) | 런타임 훅 & 프로토콜 | 정책 훅 + 병렬 가드레일(입력/출력/도구 호출 인터셉트) | 미지원 | 미지원 | 병렬 Fail-fast 및 트리거 차단 지원 | 가드레일 인터페이스만 제공, 공학/물리 검증 코어 부재 |
| **get-physics-done (`gpd`) / PhysAI** (2025~2026) | 과학/물리 특화 에이전트 | LLM 추론 + 별도 차원분석/극한검증 코드 레인 | 일부 지원 (이론 물리 수식 차원 검증) | 일부 지원 (이론 방정식 유도 검증) | 연구용 에이전트 워크플로우 내부에 강결합 | 특정 과학 에이전트 프레임워크에 종속. 범용 미들웨어(`@physics_guard`) 아님 |

---

## 2. 기술적 공백(Whitespace) 분석: 왜 기존 도구들은 "Exit Code 0 침묵 실패"를 못 막는가?

산업용 AI 에이전트(ANSYS/EnergyPlus 자동화, PLC/SCADA 제어, 예지보전 진단)에서 가장 치명적인 장애는 구문 오류나 크래시(`Exit Code != 0`)가 아니라, **문법·스키마·보안 검사를 모두 통과하고 솔버/제어기도 정상 종료(`Exit Code 0`)했으나 물리적으로 완전히 거짓인 결과**가 나오는 **침묵 실패(Silent Failure)**다.

기존 오픈소스 생태계에는 4가지 구조적 맹점이 존재한다.

### 맹점 1: 구문적 유효성(Syntactic Validity)과 물리적 타당성(Physical Plausibility)의 괴리
- **현황:** Outlines, Instructor, Guardrails AI, PydanticAI는 출력이 JSON 스키마와 Python 타입(`float`, `int`)을 만족하는지만 검증한다.
- **실패 사례:**
  - 냉동기 제어 에이전트가 `{"chiller_cop": 14.5, "supply_temp_c": 6.0, "ambient_temp_c": 35.0}`을 출력하면 스키마 100% 통과.
  - 그러나 카르노 이론 한계 $\text{COP}_{\max} = \frac{T_L}{T_H - T_L} = \frac{279.15}{308.15 - 279.15} \approx 9.63$을 명백히 위배(열역학 제2법칙 위반)한다.

### 맹점 2: 차원 및 단위 맹목성(Dimensional Blindness)
- **현황:** LLM은 텍스트 토큰을 예측할 뿐 단위의 차원 대수($[M^a L^b T^c \Theta^d]$)를 내부적으로 추적하지 않는다. 기존 가드레일은 숫자만 검증하고 단위 문자열을 무시한다.
- **실패 사례:**
  - CAD 모델은 `mm` 단위(`length = 250.0`)인데, ANSYS MAPDL 입력 스크립트에 영률 `E = 210e9` ($\text{Pa} = \text{N/m}^2$)와 하중 `F = 1000` ($\text{N}$)을 혼합 투입.
  - 결과 응력이 $10^6$배 왜곡되지만 MAPDL은 오류 없이 `Exit Code 0`으로 종료한다.

### 맹점 3: 보안 중심 위협 모델 vs 무악의 물리 환각(Benign Hallucination)
- **현황:** LlamaFirewall, NVIDIA OpenShell, E2B, OpenGuardrails는 "악의적 프롬프트 인젝션"과 "시스템 파괴 명령(`rm -rf`, 무단 네트워크 유출)"을 막는 데 집중한다.
- **실패 사례:**
  - 에이전트가 정당한 권한으로 EnergyPlus IDF 파일의 냉각수 유량과 밸브 개도를 수정할 때, 프롬프트 인젝션도 없고 허용된 파일만 건드렸으므로 보안 방화벽은 100% 허용한다.
  - 그러나 질량 보존($\sum \dot{m}_{\text{in}} \neq \sum \dot{m}_{\text{out}}$)이나 열평형($\dot{Q} \neq \dot{m} c_p \Delta T$)이 깨진 제어 명령은 실제 설비에 즉각적인 손상이나 에너지 폭증을 유발한다.

### 맹점 4: LLM-as-a-Judge의 상관 환각(Correlated Hallucination)과 비결정성
- **현황:** TruLens, RAGAS, DeepEval 등은 또 다른 LLM을 심판으로 세워 출력을 채점한다.
- **실패 사례:**
  - 생성 LLM과 심판 LLM 모두 유사한 수치 근사 오류와 부호 착각(예: 베어링 결함 주파수 BPFO vs BPFI 공식 혼동, 음의 열저항 간과)을 공유한다.
  - 안전 필수(Safety-critical) 산업 제어에서 확률적 심판은 감사(Audit)와 결정론적 보증을 제공할 수 없다.

### 맹점 5: 맥락 축출(Context Eviction) 및 비구조적 재시도
- **현황:** 긴 멀티턴 에이전트 루프에서 초기 시스템 프롬프트에 적어둔 물리 제약 조건("단위는 SI 통일", "모든 자유도 구속 확인")은 컨텍스트 윈도우가 차면서 주의력(Attention)에서 밀려나거나 요약 과정에서 축출된다.
- **필요성:** 프롬프트에 의존하는 "부드러운 가드레일(Soft Prompting)"을 폐기하고, **실행 경계(Execution Boundary)에서 코드로 강제되는 결정론적 불변량 게이트**와 **물리적 반례(Counter-example) 기반 피드백 주입**이 필요하다.

---

## 3. 신규 미들웨어의 포지셔닝 요약

| 구분 | 기존 가드레일 (NeMo / Guardrails AI / LlamaFirewall) | 제안 미들웨어 (`physics-invariant-guard`) |
| :--- | :--- | :--- |
| **핵심 방어 대상** | 독성, PII 유출, JSON 구문 오류, 프롬프트 인젝션 | **Exit Code 0 침묵 실패, 단위 혼용, 물리 법칙·보존 법칙 위배** |
| **검증 메커니즘** | 분류기, 정규식, LLM-as-a-Judge, JSON 스키마 | **결정론적 4단계 파이프라인 (Bounds → Pint 차원 분석 → 물리 불변량 → 반례 주입)** |
| **프레임워크 결합도** | 전용 DSL(Colang) 또는 무거운 플랫폼 종속 | **데코레이터(`@physics_guard`) 10줄 이내로 LangGraph/PydanticAI/OpenAI/Ollama에 즉시 결합** |
| **실패 시 동작** | 단순 차단 또는 일반 에러 문자열 반환 | **위배된 법칙·정량 오차(Residual)·허용 범위가 담긴 구조화 물리 반례 주입으로 자가 수정 유도** |
