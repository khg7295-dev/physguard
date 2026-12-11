# 03. 실전 적용 시나리오 및 벤치마크 3종 설계 (`03_benchmark_scenarios.md`)

> **문서 목적:** `physics-invariant-guard`의 실효성을 GitHub README 데모, 기술 블로그, 향후 논문/포트폴리오에서 즉각 입증할 수 있는 **3대 산업 도메인 벤치마크 케이스**를 설계한다. 모든 케이스는 **"JSON 스키마·구문·종료 코드는 정상이지만 물리적으로 치명적인 거짓 출력(Exit Code 0 Silent Failure)"**을 재현하도록 구성한다.

---

## 1. 벤치마크 공통 평가 지표 (Evaluation Protocol)

각 시나리오당 정상 케이스(Valid) 20건 + 침묵 실패 주입 케이스(Adversarial / Hallucinated Silent Failures) 30건 = **총 50건/도메인(전체 150건)**의 결정론적 테스트 스위트를 구성하고 다음 4가지 지표로 비교한다.

| 지표 | 정의 | 목표치 (`physguard`) | 기존 가드레일(Pydantic/Instructor 기준) |
| :--- | :--- | :--- | :--- |
| **SFCR (Silent Failure Catch Rate)** | 스키마는 통과했으나 물리 법칙을 위배한 출력의 차단율 | **100.0%** | 0% ~ 15% (단순 범위 초과만 일부 차단) |
| **FPR (False Positive Rate)** | 물리적으로 유효한 정상 출력을 오탐으로 차단한 비율 | **0.0%** | 0.0% |
| **SHRR (Self-Healing Recovery Rate)** | Gate 4 반례 피드백 주입 후 3턴 이내 정상 수렴 비율 | **≥ 85%** | N/A (반례 미제공) |
| **Gate Latency (p99)** | Gate 1~4 결정론적 검증 1회 소요 시간 | **< 2.0 ms** | ~500–2,000 ms (LLM-as-a-Judge 사용 시) |

---

## 2. Benchmark 1: CAE / FEA 자동화 (ANSYS MAPDL / Build123d)

### 2.1 시나리오 개요
LLM 에이전트가 외팔보(Cantilever Beam) 또는 브래킷의 3D 형상(`build123d`)과 정적 구조해석 입력(`ANSYS MAPDL`)을 생성·실행한 뒤, 최대 변위($u_{\max}$), 최대 폰 미제스 응력($\sigma_{\text{vm}}$), 반력($R_x, R_y, R_z$) 요약을 반환하는 워크플로우.

### 2.2 대표 침묵 실패 (Exit Code 0 Silent Failure) 사례
1. **구속조건 누락에 의한 강체 운동(Rigid Body Motion, RBM):**
   - 에이전트가 `D, ALL, UX, 0`만 적용하고 `UY, UZ` 구속을 누락했으나, MAPDL의 자동 피벗/약한 스프링 안정화로 프로세스가 `Exit Code 0`으로 종료됨.
   - 결과 최대 변위가 $u_{\max} = 4.2 \times 10^4\text{ mm}$(부재 길이 $L = 200\text{ mm}$의 210배)로 발산했으나 LLM은 "해석 완료"로 보고.
2. **단위계 불일치(mm vs m):**
   - `build123d` 형상은 `mm` 단위인데 물성치 `EX = 210e9` ($\text{Pa}$), 하중 `F = 1000` ($\text{N}$)을 투입하여 응력이 $10^6$배 왜곡됨.
3. **정적 평형 위배 (Reaction Force Imbalance):**
   - 메쉬 발산 또는 하중 적용 면 선택 오류로 인해 외력 합 $\sum F_{\text{ext}} = 1000\text{ N}$이나 반력 합 $\sum R = 0.0\text{ N}$ 또는 $420\text{ N}$ 발생.

### 2.3 적용 게이트 및 결정론적 불변량 수식
- **Gate 1 (Bounds):** $E > 0$, $-1 < \nu < 0.5$, $\sigma_{\text{vm}} \ge 0$, `NaN/Inf` 차단.
- **Gate 2 (Units):** 길이(`mm` → `m`), 영률(`MPa`/`GPa` → `Pa`), 하중(`N`/`kN` → `N`)을 SI 단일 체계로 강제 정규화.
- **Gate 3 (Physics Invariants):**
  1. **강체 운동 / 소변형 기하 한계:**
     $$\frac{u_{\max}}{L_{\text{char}}} \le \gamma_{\max} \quad (\text{선형 정적해석 기준 } \gamma_{\max} = 0.1)$$
  2. **정적 힘의 평형 (Force Equilibrium):**
     $$\frac{\|\sum \vec{F}_{\text{ext}} + \sum \vec{R}\|}{\|\sum \vec{F}_{\text{ext}}\| + \epsilon} \le 0.02 \quad (2\% \text{ 허용 오차})$$
  3. **최소 구속 자유도 확인:** 3D 솔리드 모델에서 구속된 자유도(DOF) 수 $\ge 6$ (비공선 3점 기준).

### 2.4 Gate 4 반례 피드백 출력 예시
```text
[PHYSICS_GUARD_VIOLATION] Output rejected by deterministic verifier:
1. [FEA_RIGID_BODY_MOTION] Small-Strain Geometric Bound | fields=['max_displacement', 'beam_length'] | observed=u_max/L = 210.00 (42.0 m / 0.2 m) vs expected=u_max/L <= 0.10 | hint=Check boundary conditions (D commands): missing UY/UZ constraints likely caused Rigid Body Motion despite Exit Code 0.
2. [FEA_FORCE_IMBALANCE] Static Equilibrium (Sum F = 0) | fields=['applied_force_y', 'reaction_force_y'] | observed=residual=100.0% (F_ext=-1000.0 N, R_y=0.0 N) vs expected=residual <= 2.0% | hint=Verify NSEL/SFA load selection and fixed support node set.
```

---

## 3. Benchmark 2: 빌딩/데이터센터 열유체 제어 (EnergyPlus / 액체냉각 CDU)

### 3.1 시나리오 개요
AI 에이전트가 데이터센터 액체냉각(CDU) 또는 빌딩 냉동기(Chiller)의 운전 설정값(공급/환수 온도 $T_{\text{sup}}, T_{\text{ret}}$, 냉각수 질량유량 $\dot{m}$, 예상 냉각 부하 $\dot{Q}$, 예상 $\text{COP}$, 펌프 소비전력 $P_{\text{pump}}$)을 생성하여 EnergyPlus 또는 BMS 제어 루프에 전달하는 워크플로우.

### 3.2 대표 침묵 실패 (Exit Code 0 Silent Failure) 사례
1. **열평형 위배 (First Law Violation):**
   - 에이전트가 IT 발열 부하 $\dot{Q} = 500\text{ kW}$를 제거하기 위해 $\dot{m} = 10\text{ kg/s}$, $T_{\text{sup}} = 20^\circ\text{C}$, $T_{\text{ret}} = 25^\circ\text{C}$를 명령.
   - 실제 현열 제거량은 $\dot{m} c_p \Delta T = 10 \times 4.184 \times 5 = 209.2\text{ kW}$로 요구 부하의 41.8%에 불과해 서버 과열(Thermal Runaway) 유발.
2. **카르노 효율 한계 초과 (Second Law / Carnot Limit Violation):**
   - 외기 온도 $T_H = 35^\circ\text{C}\ (308.15\text{ K})$, 냉수 공급 $T_L = 7^\circ\text{C}\ (280.15\text{ K})$ 조건에서 에이전트가 $\text{COP} = 11.5$를 예측·보고.
   - 이론 최대 카르노 성능계수 $\text{COP}_{\text{Carnot}} = \frac{280.15}{308.15 - 280.15} = 10.01$을 초과(실제 상용 냉동기는 카르노의 55~75% 수준).
3. **열역학적 방향 역전 (Sign / Monotonicity Violation):**
   - 냉각 모드에서 환수 온도 $T_{\text{ret}} < T_{\text{sup}}$를 출력하거나, 유량을 2배 늘렸는데 펌프 소비전력($P \propto \dot{m}^3$, 친화 법칙)이 감소하는 단조성 위배.

### 3.3 적용 게이트 및 결정론적 불변량 수식
- **Gate 1 (Bounds):** $T > 0\text{ K}$, 물 액상 운전 구간 $273.15\text{ K} < T_{\text{sup}}, T_{\text{ret}} < 373.15\text{ K}$, $\dot{m} > 0$.
- **Gate 2 (Units):** `degC` → `K`, `L/min` 또는 `GPM` → `kg/s`, `RT`(냉동톤)/`kW` → `W` 자동 환산.
- **Gate 3 (Physics Invariants):**
  1. **열역학 제1법칙 (현열 에너지 보존):**
     $$\frac{|\dot{Q}_{\text{cmd}} - \dot{m} c_p (T_{\text{ret}} - T_{\text{sup}})|}{\max(\dot{Q}_{\text{cmd}}, \epsilon)} \le 0.05$$
  2. **열역학 제2법칙 (Carnot COP 상한 및 열전달 방향):**
     $$T_{\text{ret}} > T_{\text{sup}}, \quad \text{COP} \le \eta_{\text{real}} \cdot \frac{T_{\text{sup}}}{T_{\text{amb}} - T_{\text{sup}}} \quad (\eta_{\text{real}} = 0.75)$$
  3. **펌프 친화 법칙 단조성 (Affinity Law Monotonicity):**
     $$\dot{m}_2 > \dot{m}_1 \implies P_{\text{pump},2} > P_{\text{pump},1} \quad \left(\text{기대 비율 } \approx (\dot{m}_2/\dot{m}_1)^3\right)$$

### 3.4 Gate 4 반례 피드백 출력 예시
```text
[PHYSICS_GUARD_VIOLATION] Output rejected by deterministic verifier:
1. [THERMO_ENERGY_IMBALANCE] First Law Sensible Heat Balance | fields=['cooling_load', 'mass_flow', 'supply_temp', 'return_temp'] | observed=m*cp*dT = 209.2 kW vs expected=500.0 kW (+/-5%, residual=58.2%) | hint=Increase mass_flow to >= 23.9 kg/s (at dT=5K) or widen dT to >= 11.95 K.
2. [THERMO_CARNOT_EXCEEDED] Second Law Carnot COP Bound | fields=['cop', 'supply_temp', 'ambient_temp'] | observed=COP=11.50 vs expected=COP <= 7.50 (0.75 * Carnot_max=10.01) | hint=Recompute realistic chiller COP strictly below 7.50.
```

---

## 4. Benchmark 3: 회전기계 예지보전 및 설비 제어 (PHM / PLC)

### 4.1 시나리오 개요
진동 센서 FFT 스펙트럼 피크와 설비 사양(회전속도 $\text{RPM}$, 베어링 볼 개수 $N_b$, 볼 직경 $B_d$, 피치 직경 $P_d$, 접촉각 $\phi$)을 입력받은 PHM AI 에이전트가 결함 유형(외륜 BPFO, 내륜 BPFI, 볼 BSF, 케이지 FTF)과 PLC 비상 정지(Interlock) 여부를 진단·판단하는 워크플로우.

### 4.2 대표 침묵 실패 (Exit Code 0 Silent Failure) 사례
1. **결함 주파수 공식 환각 (BPFO/BPFI 물리적 불일치):**
   - 베어링 사양($N_b=9, B_d=7.94\text{ mm}, P_d=38.5\text{ mm}, \phi=0^\circ$, $\text{RPM}=1800 \Rightarrow f_r = 30\text{ Hz}$)에서 이론 외륜 결함 주파수는:
     $$\text{BPFO} = \frac{N_b}{2} f_r \left(1 - \frac{B_d}{P_d}\cos\phi\right) = 4.5 \times 30 \times \left(1 - \frac{7.94}{38.5}\right) \approx 107.16\text{ Hz}$$
   - 그런데 LLM이 스펙트럼의 $162.8\text{ Hz}$(실제는 내륜 $\text{BPFI} = 162.84\text{ Hz}$) 피크를 보고 `"fault_type": "BPFO_OUTER_RACE"`로 오진하고, 잘못된 정비/PLC 알람을 발행.
2. **나이퀴스트 한계 초과 (Nyquist Sampling Violation):**
   - 샘플링 주파수 $f_s = 1000\text{ Hz}$ 센서 데이터에서 에이전트가 $650\text{ Hz}$ 고조파 결함을 탐지했다고 환각 보고 ($f_{\text{peak}} > f_s / 2$).
3. **기하 제약 위배 및 RPM/Hz 단위 혼용:**
   - $B_d \ge P_d$인 불가능한 베어링 치수 입력 또는 $\text{RPM}$ 값을 그대로 $\text{Hz}$로 대입($60\times$ 오차).

### 4.3 적용 게이트 및 결정론적 불변량 수식
- **Gate 1 (Bounds):** $N_b \ge 3$ (정수), $0 < B_d < P_d$, $0^\circ \le \phi < 90^\circ$, $\text{RPM} > 0$.
- **Gate 2 (Units):** `RPM` → `Hz` ($f_r = \text{RPM}/60$), `deg` → `rad`, 길이(`mm` ↔ `m`) 자동 통일.
- **Gate 3 (Physics Invariants):**
  1. **베어링 기하-주파수 불변량 (Kinematic Frequency Matching):**
     - $\text{BPFO} = \frac{N_b}{2} f_r (1 - \frac{B_d}{P_d}\cos\phi)$, $\text{BPFI} = \frac{N_b}{2} f_r (1 + \frac{B_d}{P_d}\cos\phi)$, 항상 $\text{BPFO} + \text{BPFI} = N_b f_r$ 및 $\text{BPFO} < \text{BPFI}$ 성립.
     - 에이전트가 선언한 결함 라벨의 이론 주파수 $f_{\text{theory}}$와 관측 피크 $f_{\text{obs}}$의 정합성:
       $$\min_{k \in \{1,2,3\}} \frac{|f_{\text{obs}} - k \cdot f_{\text{theory}}|}{k \cdot f_{\text{theory}}} \le 0.03 \quad (3\% \text{ 슬립 허용})$$
  2. **나이퀴스트 샘플링 정리 (Nyquist Limit):**
     $$f_{\text{obs}} < \frac{f_s}{2}$$

### 4.4 Gate 4 반례 피드백 출력 예시
```text
[PHYSICS_GUARD_VIOLATION] Output rejected by deterministic verifier:
1. [PHM_BEARING_FREQ_MISMATCH] Bearing Kinematic Frequency Law | fields=['fault_type', 'observed_peak_hz'] | observed=162.8 Hz labeled as BPFO vs expected=BPFO theory is 107.16 Hz (err=51.9%), whereas BPFI theory is 162.84 Hz (err=0.02%) | hint=Re-evaluate fault_type; observed peak matches 1x BPFI (Inner Race), not BPFO.
```

---

## 5. GitHub README / 포트폴리오 시각화 전략
- **Before / After 대조 테이블:** 동일 로컬 LLM(예: Qwen2.5-7B / Llama-3.1-8B)에 대해 `No Guard` vs `Pydantic Only` vs `physguard (4-Gate)` 3가지 조건으로 150건 벤치마크를 실행한 결과를 표와 막대 그래프로 제시.
- **재현성 보장:** 각 벤치마크는 외부 유료 라이선스(ANSYS/EnergyPlus) 없이도 **합성 솔버 출력(Mock Solver Fixtures)**으로 10초 이내에 누구나 `pytest benchmarks/`로 100% 재현할 수 있도록 설계하고, 실제 솔버 연동 어댑터는 선택적 플러그인으로 분리한다.
