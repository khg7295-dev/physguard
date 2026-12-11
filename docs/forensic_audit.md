# `C:\` 로컬 엔지니어링·AI 프로젝트 침묵 실패(Silent Failure) 포렌식 감사 보고서

> **감사 모드:** Read-Only Static Forensic Audit (기존 프로젝트 파일 수정·삭제·실행 0건)
> **감사 목적:** 로컬 `C:\` 드라이브에 존재하는 실제 CAE·열유체·PHM·AI 에이전트 프로젝트의 코드 및 솔버 로그에서 **종료 코드 0 침묵 실패(Exit Code 0 Silent Failure)** 실증 사례를 발굴하고, `physics-invariant-guard` (`physguard`)의 Gate 1~4 및 프리셋 확장 규칙으로 연결한다.

---

## 1. Step 1: `C:\` 드라이브 엔지니어링·AI 프로젝트 매핑

시스템 폴더(`Windows`, `Program Files`, `AppData` 등)를 제외하고 식별된 주요 엔지니어링·시뮬레이션·AI 에이전트 프로젝트는 아래와 같다.

| 프로젝트 경로 | 도메인 | 핵심 기술 스택 / 산출물 | 감사 대상 파일 |
| :--- | :--- | :--- | :--- |
| `C:\AI+X` (`omnivibe`, `Bearing_agent`, `press_agent`, `firmware`) | 회전기계 PHM & 실시간 DAQ | Python, Streamlit, PySerial, FFT/베어링 진단 | `.py`, `.ino` |
| `C:\ai_energy` & `C:\temp_eplus` | 데이터센터·빌딩 열유체/에너지 | Python, EnergyPlus v26.1.0, 코시뮬레이션 | `.py`, `eplusout.err` |
| `C:\temp_ansys`, `C:\dev\ansys-v261-static-structural`, `C:\dev\benchmark_silent_failure` | CAE / 구조해석 FEA | ANSYS MAPDL 2026 R1, Build123d, JSON 벤치마크 | `.py`, `*.err`, `*.out` |
| `C:\Users\khg72\bearing-synth` | 베어링 결함 신호 합성 | Python, 기하-주파수(BPFO/BPFI/BSF/FTF) 계산 | `.py` |
| `C:\Users\khg72\press_anomaly` | 유압 프레스 이상탐지 에이전트 | Python, LangGraph, Gemini, Conformal Prediction | `.py` |
| `C:\dev\bijang` & `C:\dev\bijang-workspace` | 멀티에이전트/문서 자동화 도구 | Python, TypeScript | `.py`, `.ts` |

---

## 2. Step 2: 4대 침묵 실패 패턴 정밀 발굴 결과 (실증 7건)

### 사례 1. [경계조건·열역학 제2법칙 위배 + 솔버 자동 덮어쓰기] EnergyPlus 냉각 코일 핀치 역전 및 워밍업 미수렴
- **패턴 분류:** 경계조건·보존법칙 누락 (Missing BC / Conservation Violation)
- **위치:** `C:\temp_eplus\ai_energy_t3\out\eplusout.err` (Lines 18–27, 36–40)
- **실제 로그 발췌:**
  ```text
  18: ** Warning ** Invalid design inlet water temperature for Coil:Cooling:Water = WEST ZONE CW COOLING COIL
  19: **   ~~~   ** ...design inlet water temperature = 24.000 C
  20: **   ~~~   ** ...design outlet air temperature = 12.800 C
  21: **   ~~~   ** ...design inlet water temperature should be less than the design outlet air temperature
  22: **   ~~~   ** ...design inlet water temperature is set to the design outlet air temperature minus 5.0C
  ...
  36: ** Severe  ** CheckWarmupConvergence: Loads Initialization, Zone="WEST ZONE" did not converge after 30 warmup days.
  40: **   ~~~   ** ..Min Temp Comparison = 1.40E-002 vs Temperature Convergence Tolerance=4.00E-003 - Fail Convergence
  ```
- **침묵 실패 메커니즘:** 24.0°C 냉수로 12.8°C 공기를 냉각하는 **열역학 제2법칙(열교환기 핀치 방향성) 위배** 입력이 투입되었으나, EnergyPlus가 치명적 오류로 중단하지 않고 **내부에서 7.8°C로 조용히 덮어쓰기(Silent Override)**한 뒤, 30일 워밍업 미수렴(`Severe`) 상태에서도 시뮬레이션을 끝까지 실행하고 `Exit Code 0`으로 종료했다.

---

### 사례 2. [에이전트 가짜 성공 / 위험한 폴백] LLM 호출·파싱 실패 시 `confidence=0.85, needs_human=False` 반환
- **패턴 분류:** 에이전트 컨텍스트 유실 / 가짜 성공 (Agent Context Eviction / Fake Pass) + 예외 삼키기
- **위치:** `C:\Users\khg72\press_anomaly\src\agent_graph.py` (Lines 285–305)
- **실제 코드 스니펫:**
  ```python
  298:     except Exception as e:
  299:         print(f"[evaluate] Gemini 오류: {e} → 규칙 기반 fallback")
  300:         return {
  301:             "confidence": 0.85,
  302:             "diagnosis": f"{state['dominant_freq']} 우세, "
  303:                         f"최종 심각도 {state['final_severity']}.",
  304:             "needs_human": False,
  305:         }
  ```
- **침묵 실패 메커니즘:** Gemini API 장애나 `json.loads(text)` 파싱 오류가 발생했을 때 예외를 삼키고 **`confidence: 0.85`(고신뢰도)** 및 **`needs_human: False`(인간 검토 비활성화)**를 반환한다. 다운스트림 파이프라인과 운영자는 AI가 높은 확신으로 정상 진단했다고 오인하게 된다.

---

### 사례 3. [가짜 성공 / 사전 저장 프리셋 반환] 베어링 진단 어댑터 오류 시 고정 프리셋 결과로 위장
- **패턴 분류:** 에이전트 컨텍스트 유실 / 가짜 성공 (Fake Pass)
- **위치:** `C:\AI+X\omnivibe\adapters\bearing_adapter.py` (Lines 104–106)
- **실제 코드 스니펫:**
  ```python
  104:     except Exception as e:
  105:         print(f"[bearing_adapter] [WARN] 오류 발생 -> Fallback 전환: {e}")
  106:         return FALLBACK_RESULTS["PRESET_3"] if add_noise else FALLBACK_RESULTS["PRESET_1"]
  ```
- **침묵 실패 메커니즘:** 실제 FFT/베어링 진단 파이프라인 내부에서 예외가 발생하면, 오류 상태 플래그나 예외 전파 없이 미리 하드코딩된 `FALLBACK_RESULTS["PRESET_1"]`/`PRESET_3` 객체를 정상 진단 결과와 동일한 스키마로 반환한다. 실제 설비 진동과 무관한 가짜 진단이 UI·리포트에 정상 분석 결과로 출력된다.

---

### 사례 4. [솔버 명령 무시 / Exit Code 0 침묵 실패] ANSYS MAPDL 비선형 물성 `MP, YIEL` 무시 후 선형 해석 강행
- **패턴 분류:** 경계조건·물성 누락 / 컨텍스트 축출 (Context Eviction -> Ignored Solver Command)
- **위치:** `C:\temp_ansys\expB_200kb_T05\job0.err` (Lines 3–5)
- **실제 로그 발췌:**
  ```text
  3:  *** ERROR ***                           ELAPSED TIME =       8.497   TIME= 12:49:22
  4:  The material property with label= YIEL is not known.  For nonlinear
  5:  materials try using the TB command.  The MP command is ignored.
  ```
- **침묵 실패 메커니즘:** 200KB 컨텍스트 부하 실험(`expB_200kb_T05`)에서 LLM이 비선형 소성 물성을 `TB` 대신 잘못된 `MP, YIEL`로 생성했다. ANSYS MAPDL은 해당 명령을 무시(`The MP command is ignored`)한 채 선형 탄성 모델로 해석을 완료해버려, 소성 항복 거동이 완전히 누락된 거짓 응력 결과를 출력한다.

---

### 사례 5. [예외 삼키기 & 무단위 센서 클리핑] 실시간 DAQ 엔진의 광범위한 `except Exception: pass` 및 가상 모드 전환
- **패턴 분류:** 예외 삼키기 (Swallowed Exceptions) + 단위/스케일 미검증
- **위치:** `C:\AI+X\omnivibe\core\daq_engine.py` (Lines 111–131, 181–194, 539, 1324, 1629)
- **실제 코드 스니펫:**
  ```python
  111:     try:
  112:         val = float(candidate)
  113:     except ValueError:
  114:         return None
  115:     if not math.isfinite(val) or abs(val) > 1e4:
  116:         return None
  ...
  127:             try:
  128:                 _ACTIVE_SERIAL.close()
  129:             except Exception:
  130:                 pass
  ...
  190:                     except Exception:
  191:                         return False, f"[가상 모드] 시리얼 포트({candidate_port}) 미연결로 '{label}' 명령을 가상 모드로 처리했습니다. ({e})"
  ```
- **침묵 실패 메커니즘:** `daq_engine.py` 전반에 15건 이상의 `except Exception: pass` / `return None`이 존재하며, 센서 값 필터링도 물리 단위(`g`, `m/s²`, raw ADC) 구분 없이 `abs(val) > 1e4` 하드코딩 상한에만 의존한다. 또한 Ollama 추론 실패 시(Line 1629) 60초 쿨다운 후 `return None`으로 조용히 누락된다.

---

### 사례 6. [단위·기하 제약 미검증] 베어링 결함 주파수 계산기의 무단위 주석 의존 및 나이퀴스트 미검증
- **패턴 분류:** 단위·스케일 불일치 (Unit/Scale Mismatch) + 경계조건 누락
- **위치:** `C:\Users\khg72\bearing-synth\src\bearing_geom.py` (Lines 13–38)
- **실제 코드 스니펫:**
  ```python
  13:     ball_dia: float      # mm
  14:     pitch_dia: float     # mm
  ...
  29:     fr = rpm / 60.0
  30:     alpha = math.radians(contact_angle_deg)
  31:     ratio = (ball_dia / pitch_dia) * math.cos(alpha)
  33:     bpfo = (n_balls / 2.0) * fr * (1.0 - ratio)
  ```
- **침묵 실패 메커니즘:** `ball_dia`, `pitch_dia`가 주석(`# mm`)에만 의존해 `m`와 `mm`가 혼용되거나(예: `ball_dia=0.00794`, `pitch_dia=38.5`), `ball_dia >= pitch_dia`, `rpm <= 0`, `n_balls < 3` 같은 비물리 입력이 들어와도 예외 없이 음수·왜곡 주파수를 반환한다. 또한 생성된 고조파 주파수가 샘플링 주파수의 나이퀴스트 한계($f_s/2$)를 초과하는지 검증하지 않는다.

---

### 사례 7. [프롬프트 전용 단위 통제] `mm-N-MPa` 단위 규칙의 소프트 프롬프트 의존
- **패턴 분류:** 단위·스케일 불일치 (Unit/Scale Mismatch) + 컨텍스트 축출 취약점
- **위치:** `C:\dev\benchmark_silent_failure\benchmark_closed_loop_json.py` (Lines 44–58)
- **실제 코드 스니펫:**
  ```python
  44: "STRICT UNIT SYSTEM: mm-N-MPa (lengths in mm, forces in N, torques in N*mm, pressures and Young's modulus in MPa).\n"
  45: "Unit rules: 1 GPa = 1000 MPa; 1 kN = 1000 N; 1 N*m = 1000 N*mm; 1 m = 1000 mm.\n"
  ...
  57: "Downward force F = 1.3 kN applied at X = 160 mm on Pin C (Z = -100 mm)..."
  ```
- **침묵 실패 메커니즘:** 단위 변환 규칙이 LLM 시스템 프롬프트 텍스트에만 존재하므로, 멀티턴·장문 컨텍스트에서 단위 규칙이 축출될 경우 `1.3 kN` → `1.3 N`(1,000배 과소), `210 GPa` → `210 MPa`(1,000배 과소) 같은 스케일 침묵 실패를 코드 레벨에서 결정론적으로 차단할 수 없다.

---

## 3. Step 3: `physguard` 확장 규칙 매핑 및 개선 아이디어

발굴된 7건의 실전 침묵 실패를 `c:\Silent Failure\src\physguard`의 Gate 1~4 및 프리셋(`fea.py`, `thermo.py`, `phm.py`)에 편입하기 위한 매핑 표와 신규 확장안은 다음과 같다.

| 실증 사례 | 원인 패턴 | 현재 `physguard` 대응 모듈 | 신규 확장 규칙 제안 (`v0.2.0` 백로그) |
| :--- | :--- | :--- | :--- |
| **사례 1** (`eplusout.err` 24°C 물로 12.8°C 공기 냉각 + 미수렴) | 열역학 제2법칙 핀치 역전 + 솔버 Silent Override | `presets/thermo.py` (`thermo_heat_transfer_direction`) | **`thermo_coil_pinch_guard()`** 추가: $T_{\text{water,in}} < T_{\text{air,out}}$ 강제 + **`SolverLogGate` (Gate 3.5)** 신설해 `.err` 파일의 `Severe`, `is set to`, `ignored` 패턴을 자동 차단 |
| **사례 2 & 3** (`press_anomaly`, `bearing_adapter` 가짜 폴백) | 예외 삼키기 + `confidence=0.85, needs_human=False` 위장 | `decorator.py` (`CircuitBreakerTripped`), `exceptions.py` | **`ProvenanceGuard` (Gate 0 / Provenance Check)** 신설: 출력 메타데이터에 `is_fallback=True` 또는 예외 발생 이력이 있으면 `needs_human=False` / 고신뢰도(`confidence > 0.5`) 출력을 결정론적으로 금지 |
| **사례 4** (`job0.err` `MP, YIEL` 무시) | 컨텍스트 축출로 인한 솔버 명령 무시 | `presets/fea.py` (`build_fea_guard`) | **`fea_solver_log_integrity()`** 추가: MAPDL `.err`/`.out`에서 `command is ignored`, `NEGATIVE PIVOT`, `ERROR` 탐지 시 `Exit Code 0`이어도 `InvariantViolationError` 발생 |
| **사례 5** (`daq_engine.py` 무단위 `1e4` 클리핑) | 예외 삼키기 + 센서 단위 미검증 | `gates/bounds.py` (`BoundsGate`), `gates/dimensions.py` | **`SensorStreamGuard`** 추가: 시리얼/DAQ 프레임에 명시적 단위(`g`, `m/s^2`, `mm/s`) 및 드롭아웃 비율 상한(예: 10% 이상 `None` 시 경보) 강제 |
| **사례 6** (`bearing_geom.py` 무단위 `# mm` 주석) | 단위 혼용 + 기하·나이퀴스트 미검증 | `presets/phm.py` (`phm_nyquist_limit`, `phm_bearing_frequency_bounds`) | 기존 `build_phm_guard()`를 `bearing-synth` 입력부에 `@physics_guard`로 3줄 결합하여 `0 < B_d < P_d`, Pint `mm`↔`m` 정규화, $f < f_s/2$ 자동 강제 |
| **사례 7** (`benchmark_closed_loop_json.py` 프롬프트 단위 지시) | 1000x 스케일 트랩 (`kN`↔`N`, `GPa`↔`MPa`) | `gates/dimensions.py` (`UnitRule.expected_si_range`, `DIM_SCALE_TRAP`) | `build_fea_guard()`에 강재/알루미늄 영률 물리 범위(`expected_si_range=(50e9, 400e9) Pa`) 프리셋을 기본 활성화하여 `210 MPa` 오입력을 `DIM_SCALE_TRAP`으로 즉시 포착 |
