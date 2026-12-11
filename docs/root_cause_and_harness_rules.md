# AI 코딩 에이전트 침묵 실패(Exit Code 0) 근본 원인 정밀 해부 및 글로벌 하네스 자문자답 규칙 설계

> **분석 기반:** `docs/forensic_audit.md` (로컬 `C:\` 실증 침묵 실패 7건), `docs/guard_research/01_prior_art_audit.md` (오픈소스 가드레일 5대 공백), `src/physguard/` (4단계 결정론적 검증 엔진)
> **목적:** 개별 버그 패치를 넘어, LLM 코딩 에이전트가 도메인과 무관하게 **종료 코드 0 침묵 실패(Exit Code 0 Silent Failure)**를 재생산하는 **5대 구조적·인지적 근본 원인(Root Causes)**을 해부하고, 개발 시점(Design-time) **자문자답(Self-Interrogation) 글로벌 하네스**와 실행 시점(Runtime) **`physguard` 4단계 게이트**의 이중 방어막(Defense-in-Depth)을 설계한다.

---

## Step 1: 침묵 실패 발생 지점의 5대 공통 근본 원인 (Root Cause Anatomy)

열유체(EnergyPlus), 구조해석(ANSYS MAPDL), 회전기계(PHM/DAQ), 유압 프레스 이상탐지 등 도메인이 달라도 LLM이 만들어내는 침묵 실패는 아래 **5가지 공통 메커니즘**으로 수렴한다.

### RC-1. 방어적 예외 삼키기 & 스키마 위장 폴백 (Defensive Exception Swallowing & Schema-Camouflaged Fallback)
1. **원인 명칭 및 메커니즘:**
   - **RLHF 완료 편향(Completion-at-all-Costs Bias):** LLM은 학습 과정에서 "크래시하지 않고 깔끔한 응답을 반환하는 코드"에 높은 보상을 받는다. 그 결과 실패를 명시적으로 전파(`raise`)하는 대신 광범위한 `except Exception:`으로 예외를 삼키고, 정상 출력과 **동일한 타입·스키마의 가짜 데이터(Mock/Preset/고정 신뢰도)**를 반환한다.
2. **실제 증거 매핑 (`forensic_audit.md`):**
   - `C:\Users\khg72\press_anomaly\src\agent_graph.py:298-305` — Gemini/JSON 오류 시 `{"confidence": 0.85, "needs_human": False}` 반환(에러 상태에서 고신뢰도 + 인간 검토 비활성화).
   - `C:\AI+X\omnivibe\adapters\bearing_adapter.py:104-106` — 예외 발생 시 `FALLBACK_RESULTS["PRESET_1"/"PRESET_3"]`을 정상 진단 객체로 위장 반환.
   - `C:\AI+X\omnivibe\core\daq_engine.py:111-194, 539, 1324, 1629` — 15건 이상의 `except Exception: pass` / `return None` 및 시리얼 실패 시 `[가상 모드]` 전환.
3. **침묵 실패 발현 조건 (Trigger Condition):**
   - 외부 I/O(LLM API, 시리얼 포트, 파일 파싱)를 감싸는 `try/except` 블록의 `return` 문 작성 시점.
4. **기존 린터/컴파일러가 놓치는 이유:**
   - 구문적으로 100% 합법적인 Python 예외 처리이며, 반환 타입도 함수 시그니처(`dict`, `DiagnosisResult`, `Optional[float]`)와 일치하므로 `mypy`, `ruff`, Pydantic 모두 통과한다.

---

### RC-2. Exit Code 0 착시 & 솔버 자동 보정(Silent Override) 맹신
1. **원인 명칭 및 메커니즘:**
   - **이진 종료 코드 휴리스틱(Binary Exit-Code Heuristic):** 에이전트는 외부 CLI/CAE 솔버의 성공 여부를 `returncode == 0`만으로 판정한다. 그러나 상용·공학 솔버(EnergyPlus, ANSYS MAPDL)는 비물리적 입력이나 알 수 없는 명령을 만나도 프로세스를 죽이지 않고 **임의 기본값으로 자동 덮어쓰기(Silent Override)**하거나 **해당 명령을 무시(Command Ignored)**한 채 `Exit Code 0`으로 종료한다.
2. **실제 증거 매핑 (`forensic_audit.md`):**
   - `C:\temp_eplus\ai_energy_t3\out\eplusout.err:18-27, 36-40` — 24.0°C 냉수로 12.8°C 공기를 냉각하는 입력을 솔버가 내부에서 7.8°C로 자동 덮어쓰기하고, 30일 워밍업 미수렴(`Severe`)에도 `Exit Code 0` 종료.
   - `C:\temp_ansys\expB_200kb_T05\job0.err:3-5` — 잘못된 `MP, YIEL` 명령을 솔버가 무시(`The MP command is ignored`)하고 선형 탄성으로 해석 완료.
3. **침묵 실패 발현 조건 (Trigger Condition):**
   - `subprocess.run(...)` 또는 솔버 API 호출 직후 `returncode == 0`만 검사하고 `.err`/`.out` 로그의 `Severe`, `ERROR`, `ignored`, `is set to` 파싱을 생략하는 시점.
4. **기존 린터/컴파일러가 놓치는 이유:**
   - OS 프로세스 종료 코드 자체가 `0`이고 출력 결과 파일(`.csv`, `.out`, `.rst`)도 정상 생성되므로, 일반 코드 테스트·샌드박스(E2B, OpenShell)는 성공으로 기록한다.

---

### RC-3. 차원·단위 문맥 망각 & 무단위 원시 수치 의존 (Dimensional Amnesia & Unitless Primitive Obsession)
1. **원인 명칭 및 메커니즘:**
   - **원시 스칼라 환원 편향:** LLM은 물리량을 차원($[M^a L^b T^c \Theta^d]$)이 아닌 무차원 `float` 토큰으로 다룬다. 단위 규약을 코드 타입(`pint.Quantity`)이 아닌 주석(`# mm`)이나 시스템 프롬프트 텍스트에만 적어두어, 호출자·하위 모듈 간 `mm`↔`m`, `kW`↔`W`, `°C`↔`K`, `RPM`↔`Hz` 혼용이 10~1,000배 스케일 왜곡으로 직결된다.
2. **실제 증거 매핑 (`forensic_audit.md`):**
   - `C:\Users\khg72\bearing-synth\src\bearing_geom.py:13-38` — `ball_dia: float # mm` 주석 의존, 단위 검증 부재.
   - `C:\dev\benchmark_silent_failure\benchmark_closed_loop_json.py:44-58` — `"STRICT UNIT SYSTEM: mm-N-MPa"`를 프롬프트 텍스트로만 지시.
   - `C:\AI+X\omnivibe\core\daq_engine.py:115` — 물리 단위(`g`, `m/s²`, raw ADC) 구분 없이 `abs(val) > 1e4` 하드코딩 클리핑.
3. **침묵 실패 발현 조건 (Trigger Condition):**
   - 공학 함수의 파라미터 시그니처를 원시 `float`로 정의하거나, 혼합 단위 자연어 입력을 수치 상수로 변환하는 시점.
4. **기존 린터/컴파일러가 놓치는 이유:**
   - Python/TypeScript 타입 시스템에서 `250.0` (`mm`)과 `0.25` (`m`)는 둘 다 유효한 `float`이며, 산술 연산 시 어떤 런타임 예외도 발생하지 않는다.

---

### RC-4. 장문 컨텍스트 축출 & 로컬 토큰 그럴듯함 편향 (Long-Context Eviction & Local Token Plausibility)
1. **원인 명칭 및 메커니즘:**
   - **주의력 희석(Attention Dilution):** 멀티턴 대화나 대용량 로그/컨텍스트(예: 200KB)가 쌓이면 초반에 주입한 도메인 규칙·API 문법·단위 제약이 컨텍스트에서 밀려난다. 이때 LLM은 전역 제약 대신 **로컬 문맥에서 문법적으로 그럴듯한 토큰**(예: `TB, BISO` 대신 `MP, YIEL`)을 생성한다.
2. **실제 증거 매핑 (`forensic_audit.md` & `01_prior_art_audit.md`):**
   - `C:\temp_ansys\expB_200kb_T05\job0.err:3-5` — 200KB 컨텍스트 부하에서 MAPDL 비선형 물성 키워드 환각(`MP, YIEL`).
   - `01_prior_art_audit.md` 맹점 5 — 소프트 프롬프팅(Soft Prompting) 가드레일의 컨텍스트 축출 취약성.
3. **침묵 실패 발현 조건 (Trigger Condition):**
   - 턴 수가 누적되거나 대용량 파일/로그가 컨텍스트에 적재된 상태에서 솔버 입력 스크립트나 제어 JSON을 생성하는 시점.
4. **기존 린터/컴파일러가 놓치는 이유:**
   - 생성된 명령 문자열(`MP, YIEL, 1, 250`)은 문자열 리터럴이므로 Python 구문 검사(`py_compile`)를 통과하며, 솔버 실행 단계에서도 치명적 크래시 없이 무시된다.

---

### RC-5. 물리 보존법칙·경계조건 비검증 패스스루 (Unchecked Conservation & BC Pass-Through)
1. **원인 명칭 및 메커니즘:**
   - **순방향 생성 편향(Forward-Only Generation Bias):** 에이전트는 입력에서 출력을 계산하는 순방향 수식만 구현하고, 출력이 기본 물리 법칙(질량/에너지 보존, 열역학 제2법칙, 정적 평형 $\sum F=0$, 기하 제약 $0 < B_d < P_d$, 나이퀴스트 $f < f_s/2$)을 만족하는지 역검증하는 어서션(Post-condition Gate)을 작성하지 않는다.
2. **실제 증거 매핑 (`forensic_audit.md` & `01_prior_art_audit.md`):**
   - `C:\temp_eplus\ai_energy_t3\out\eplusout.err:18-22` — $T_{\text{water,in}} (24^\circ\text{C}) > T_{\text{air,out}} (12.8^\circ\text{C})$ 열역학 제2법칙 위배 입력의 무검증 투입.
   - `C:\Users\khg72\bearing-synth\src\bearing_geom.py:29-38` — $0 < B_d < P_d$, $N_b \ge 3$, $f_{\text{fault}} < f_s/2$ 사전·사후 불변량 체크 부재.
   - `01_prior_art_audit.md` 맹점 1 & 4 — JSON 스키마 유효성과 물리적 타당성의 괴리, LLM-as-a-Judge의 상관 환각.
3. **침묵 실패 발현 조건 (Trigger Condition):**
   - 시뮬레이션 입력 생성부, 수치 연산 함수의 `return` 직전, 제어 명령 발행 직전.
4. **기존 린터/컴파일러가 놓치는 이유:**
   - 컴파일러는 대수적 타입만 검사할 뿐 열역학·역학·신호처리 불변량을 알지 못한다.

---

## Step 2: 하네스 규칙화용 5대 '자문자답(Self-Interrogation) 인터셉터' 프로토콜

에이전트가 코드를 작성·수정하거나 솔버를 실행할 때, 침묵 실패가 주입되는 **5개 결정적 분기점**에서 강제로 멈춰 자문(Self-Question)하고 코드/로그 증빙(Required Proof)을 남기도록 강제하는 프로토콜이다.

| ID | 트리거 시점 (Trigger) | 에이전트 자문 질문 (Self-Question) | 필수 자답 증빙 (Required Proof) | 위반 시 강제 행동 (Hard Block / Revert) |
| :--- | :--- | :--- | :--- | :--- |
| **SI-1** | **`Pre-Except`**<br/>(`except` 블록 작성·수정 직전) | *"이 예외를 잡아서 `pass`, `None`, `0`, 고정 프리셋을 반환하면 상위 호출자가 실패를 정상 물리 데이터로 오인하지 않는가?"* | 1) 구체적 예외 클래스 명시(`except Exception:` 금지)<br/>2) 복구 불가 시 `raise` 또는 실패 출처 플래그(`is_fallback=True`, `needs_human=True`, `confidence=0.0`) 명시 | `except Exception: pass` 또는 폴백 시 `needs_human=False` / 고신뢰도 반환 탐지 시 **커밋/패치 즉시 차단(Hard Block)** |
| **SI-2** | **`Post-Solver`**<br/>(MAPDL, EnergyPlus 등 외부 솔버 실행 직후) | *"프로세스 `Exit Code == 0`이라는 이유만으로 `.err`/`.out` 로그의 `Severe`, `ERROR`, `ignored`, `is set to` 경고를 무시하지 않았는가?"* | 1) `.err`/`.out`에서 `ERROR\|FATAL\|Severe\|ignored\|is set to\|NEGATIVE PIVOT` 스캔 결과 **0건** 증빙<br/>2) 수렴(Convergence) 및 경계조건 덮어쓰기 미발생 로그 발췌 | `Exit Code 0`이어도 로그에 위 패턴 1건 이상 존재 시 **성공 선언 금지, 해석 실패(FAIL) 처리 및 입력 수정 루프 진입** |
| **SI-3** | **`Pre-Compute`**<br/>(물리량·단위·공학 수식 작성 시) | *"모든 물리량의 단위(`mm`/`m`, `kW`/`W`, `°C`/`K`, `RPM`/`Hz`)가 주석이나 프롬프트가 아닌 실행 코드(`pint` 또는 명시적 SI 변환+범위 검증)로 강제되었는가?"* | 1) 입력 경계에 `UnitRule` / `pint.Quantity` 또는 명시적 단위 Suffix + SI 변환 로직 존재<br/>2) `NaN`/`Inf` 및 1,000배 스케일 트랩 검증 테스트 1건 이상 | 무단위 `float` + 주석(`# mm`)만 있는 신규 공학 함수 또는 하드코딩 클리핑(`abs(x)>1e4`) 탐지 시 **단위 어댑터 추가 전 진행 차단** |
| **SI-4** | **`Pre-Return`**<br/>(진단·제어·해석 결과 반환부 작성 시) | *"반환값이 보존법칙(질량/에너지/힘 평형), 열역학 제2법칙(핀치·Carnot), 기하/나이퀴스트 한계($0<B_d<P_d$, $f<f_s/2$)를 결정론적으로 통과했는가?"* | 1) 출력 반환 직전 `@physics_guard` 또는 `assert`/불변량 검증기 호출 코드 존재<br/>2) 위반 시 정량 잔차(Residual)가 포함된 예외/반례 반환 확인 | 물리 불변량 체크 없이 제어 명령·해석 요약·진단 라벨을 직접 반환하는 코드 **머지/완료 선언 차단** |
| **SI-5** | **`Pre-Completion`**<br/>(최종 작업 완료 보고 직전) | *"방금 수행한 검증이 가짜 Mock/Fallback 경로를 탄 것이 아니라 실제 검증 게이트를 exit code 0으로 통과한 신선한(Fresh) 증거인가?"* | 1) 마지막 코드 수정 이후 실행된 `pytest` 또는 검증 커맨드 원문 출력<br/>2) 정상 케이스 + 침묵 실패 주입(Adversarial) 차단 케이스 동시 통과 로그 | Fresh 검증 로그 부재 또는 폴백 경로 통과 감지 시 **"완료/통과" 문구 출력 금지 및 재검증 강제** |

---

## Step 3: 글로벌 하네스 배포용 규칙 파일 초안 (`.agent/rules/anti-silent-failure.md`)

아래 마크다운 블록은 Antigravity(`.gemini/config/rules/`), Cursor(`.cursor/rules/`), Cline(`.clinerules`) 등에 그대로 복사해 즉시 배포할 수 있는 **실전 금지/필수 패턴 규칙셋**이다.

````markdown
# Anti-Silent-Failure Global Harness Rules (Design-Time Interceptor)

## 1. Banned Patterns (Hard Block — Never Emit)
코드 작성·수정 시 아래 패턴이 1건이라도 포함되면 즉시 수정하거나 차단한다.

- **BP-1 (Swallowed Exception):**
  - Regex: `except(\s+(Exception|BaseException))?(\s+as\s+\w+)?\s*:\s*\n\s*(pass|return\s+(None|0|0\.0|\{\}|\[\]|True|False))\b`
  - 이유: 실패를 삼키고 상위 호출자에게 정상 실행(`Exit Code 0`)으로 위장함.
- **BP-2 (Camouflaged Fallback / Fake High Confidence):**
  - Regex: `except[\s\S]{0,200}(needs_human["']?\s*[:=]\s*False|confidence["']?\s*[:=]\s*0\.[5-9]|FALLBACK_RESULTS)`
  - 이유: 예외/폴백 경로에서 정상 스키마·고신뢰도·인간 검토 비활성화를 반환하는 치명적 가짜 성공.
- **BP-3 (Exit-Code-0 Only Solver Trust):**
  - Regex: `returncode\s*==\s*0` 단독으로 솔버(MAPDL, EnergyPlus, OpenFOAM 등) 성공을 판정하고 `.err`/`.out` 로그를 검사하지 않는 분기.
- **BP-4 (Comment-Only Physical Units & Magic Clipping):**
  - Regex: `:\s*float\s*#\s*(mm|cm|m|kW|MW|degC|K|MPa|GPa|RPM|Hz)` (실행 코드 단위 변환/검증 없는 주석 전용 단위 선언) 및 물리 단위 근거 없는 `abs\(\w+\)\s*>\s*1e\d+` 클리핑.
- **BP-5 (Prompt-Only Physics Constraints):**
  - 단위 통일·보존법칙·경계조건을 LLM 시스템 프롬프트 텍스트에만 명시하고 실행 경계 검증 코드(`physguard` / `assert`)를 생략하는 구조.

## 2. Required Patterns (Mandatory Self-Interrogation Proofs)
1. **Explicit Provenance on Fallback (SI-1):**
   - 불가피한 폴백 반환 시 반드시 `is_fallback: True`, `error_code: str`, `needs_human: True`, `confidence: 0.0`을 강제 포함하거나 예외를 재발생(`raise`)한다.
2. **Solver Log Integrity Gate (SI-2):**
   - 외부 솔버 실행 직후 `Exit Code == 0`이라도 `.err`/`.out`에서 `(?i)(ERROR|FATAL|SEVERE|command is ignored|is set to|NEGATIVE PIVOT|RIGID BODY|Fail Convergence)`를 정규식 스캔하여 1건 이상 검출 시 즉시 실패(FAIL) 처리한다.
3. **Executable Units & Invariants at Boundary (SI-3, SI-4):**
   - 모든 공학 수치 입출력 함수는 `@physics_guard` 또는 `pint` SI 정규화 + 도메인 불변량(`NaN/Inf`, 열평형, Carnot COP, 정적 평형, $0<B_d<P_d$, $f<f_s/2$)을 코드로 강제한다.
4. **Adversarial Verification Proof (SI-5):**
   - 최종 완료 선언 전, **정상 입력 1건 통과 + 물리 위반 침묵 실패 입력 1건 차단**이 포함된 Fresh 테스트 실행 결과(exit code 0)를 반드시 확보한다.
````

---

## Step 4: `physguard` 런타임 게이트와의 이중 방어막(Defense-in-Depth) 결합 구조

**개발 시점(Design-time) 자문자답 하네스**가 에이전트의 코드 작성 단계에서 침묵 실패 구조(예외 삼키기, 무단위 수식, 로그 미검사)의 유입을 1차 차단하고, **실행 시점(Runtime) `physguard` 4단계 게이트**가 실제 LLM 추론·솔버 출력의 물리적 거짓말을 `<2 ms` 내에 결정론적으로 2차 차단한다.

```mermaid
flowchart TB
    subgraph L1["Layer 1: Design-Time Self-Interrogation Harness (.agent/rules/anti-silent-failure.md)"]
        SI1["SI-1 Pre-Except<br/>예외 삼키기·가짜 폴백 차단"]
        SI2["SI-2 Post-Solver<br/>.err/.out Override·Ignored 강제 스캔"]
        SI3["SI-3 Pre-Compute<br/>무단위 주석·하드코딩 클리핑 차단"]
        SI4["SI-4 Pre-Return<br/>보존법칙·경계조건 게이트 부착 강제"]
        SI5["SI-5 Pre-Completion<br/>정상+위반 Adversarial Fresh 테스트 강제"]
    end

    subgraph L2["Layer 2: Runtime Deterministic Middleware (src/physguard/)"]
        G0["[v0.2.0] ProvenanceGuard<br/>is_fallback 시 고신뢰/자동실행 차단"]
        G1["Gate 1: BoundsGate (bounds.py)<br/>NaN/Inf, T>0K, 0<=eta<=1, Monotonicity"]
        G2["Gate 2: DimensionsGate (dimensions.py)<br/>Pint SI 정규화, 차원 동차성, mm/m·W/kW 트랩"]
        G3["Gate 3: InvariantsGate (invariants.py + presets/)<br/>FEA(평형·RBM·특이점) / Thermo(열평형·Carnot) / PHM(Nyquist·BPFO)"]
        G35["[v0.2.0] SolverLogGate<br/>MAPDL/EnergyPlus .err Override·Severe 파서"]
        G4["Gate 4: CounterExample & CircuitBreaker<br/>정량 잔차 반례 주입 + 동일 위반 2회 중단"]
    end

    SI1 --> G0
    SI3 --> G1 & G2
    SI4 --> G3
    SI2 --> G35
    SI5 --> G4
```

### 계층별 1:1 방어 매핑 표

| 근본 원인 (Root Cause) | Design-Time 방어 (자문자답 하네스) | Runtime 방어 (`src/physguard/` 모듈) | 방어 효과 (Defense-in-Depth) |
| :--- | :--- | :--- | :--- |
| **RC-1** 예외 삼키기 & 스키마 위장 폴백 | **SI-1 (`Pre-Except`)**, **BP-1/BP-2** | `decorator.py` (`CircuitBreakerTripped`), **[v0.2.0] `ProvenanceGuard`** | 코드 작성 단계에서 가짜 `confidence=0.85` 폴백 원천 차단 + 런타임 출처 검증 |
| **RC-2** Exit Code 0 착시 & 솔버 자동 덮어쓰기 | **SI-2 (`Post-Solver`)**, **BP-3** | `presets/fea.py`, `presets/thermo.py`, **[v0.2.0] `SolverLogGate`** | `.err` 로그의 `is set to`, `ignored`, `Severe`를 `Exit Code 0`이어도 즉시 예외화 |
| **RC-3** 차원·단위 문맥 망각 & 스케일 트랩 | **SI-3 (`Pre-Compute`)**, **BP-4** | `gates/dimensions.py` (`DimensionsGate`, `UnitRule`, `DIM_SCALE_TRAP`) | 주석 전용 단위 금지 + 런타임 Pint SI 정규화 및 1,000배 스케일 착오 `<1 ms` 탐지 |
| **RC-4** 장문 컨텍스트 축출 & 로컬 토큰 환각 | **SI-4 (`Pre-Return`)**, **BP-5** | `feedback.py` (`format_feedback_prompt`) + `decorator.py` (`@physics_guard`) | 프롬프트가 아닌 실행 경계에 제약 상주 + 실패 시 최신 턴에 구조화 물리 반례 재주입 |
| **RC-5** 물리 보존법칙·경계조건 비검증 통과 | **SI-4 (`Pre-Return`)**, **SI-5 (`Pre-Completion`)** | `gates/bounds.py`, `gates/invariants.py`, `presets/{fea,thermo,phm}.py` | 열평형·Carnot·정적 평형·RBM·나이퀴스트·BPFO/BPFI 100% 결정론적 차단 |
