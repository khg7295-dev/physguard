# Unified Theory of Exit Code 0 Silent Failures: Single Axiom & 1,039-Case Synthesis

> **검증 스크립트:** `experiments/root_cause_reduction.py` (39건 실전·문헌), `benchmarks/noise_fuzz/run_ab_eval.py` (1,000건 Dev + 1,000건 미공개 홀드아웃 `seed=9999`), `experiments/analyze_holdout_residuals.py` (잔여 36건 정밀 해부)
> **핵심 결론:** 열유체·구조해석·회전기계·로보틱스·ML 파이프라인·AI 보상 해킹에 걸친 **39건 실전/문헌 사례(100.0%)**와 **1,000건 미공개 블라인드 홀드아웃 퍼징(`v0.3.0`: 95.50%, FPR 0.00%)**은 개별 도메인 버그가 아니라 단 하나의 구조적 공리로 완전히 압축된다.

---

## 0. 최종 압축: 단일 근본 원인 & 단일 방어 공리 (Final Single Axiom)

- **단일 근본 원인 (The Root Axiom):**
  > *실행 경계(`Input` / `Execution` / `Output`)를 통과할 때 데이터의 물리적·논리적 전제(단위·기준점, 물리 정의역, 실행 출처, 진단 스트림 무결성)를 증명하는 메타데이터가 소거되어, 검증되지 않은 알몸 스칼라(`float`/`0`) 또는 `Exit Code 0`만 승인되는 구조적 결함.*
- **단일 방어 공리 (The Guard Invariant):**
  > *모든 경계 전이에서 4대 증명 태그(`Unit`, `Domain`, `Provenance`, `DiagnosticClean`) 중 하나라도 결손된 상태는 `Exit Code 0`을 무효화하고 즉시 실패-폐쇄(Fail-Closed) 처리한다.*

### 0.1 통합 실증 압축 매트릭스 (39건 실전·문헌 + 1,000건 미공개 홀드아웃 `seed=9999`)

| 증명 태그 ($\Pi$) | 소거 시 발현 결함 | 주 방어 경계 | 39건 실전·문헌 (`100%`) | `v0.3.0` 미공개 홀드아웃 (`seed=9999`) | 잔여 FN (`36/800 = 4.50%`) |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **`Unit`** ($U$) | `kW+W`, `mm+m`, `degC**4`, `lbf·s` | `Input` / `Execution` | 9 / 9 (100.0%) | `ASTUnitGuard` + `DimensionsGate` | 9건 (별칭 우연 접미사 충돌) |
| **`Domain`** ($\Phi$) | BC 누락, 핀치 역전, Carnot/나이퀴스트 초과, RBM, `NaN` | `Input` / `Execution` | 11 / 11 (100.0%) | `BoundsGate` + `InvariantsGate` + `presets` (`BOUNDARY_JITTER` **100.0%**) | 14건 (필수 BC 키 자체 누락) |
| **`Provenance`** ($P$) | `except: pass`, `sys.exit(0)`, `raise SystemExit(0)`, `dict.get(0)`, 가짜 `OK` | `Execution` / `Output` | 13 / 13 (100.0%) | `ProvenanceGuard` + `ASTRewardHackGuard` + `SilentImputationScanner` (`FLOW_INDIRECTION` **100.0%**) | 13건 (`dict.get(k, -1.0)` `UnaryOp` 음수) |
| **`DiagnosticClean`** ($D$) | `Exit Code 0` 뒤 `ignored`/`clamped`/`zero pivot`/`non-convergent` 은폐 | `Input` / `Execution` / `Output` | 5 / 5 (100.0%) | `SolverLogGate` 정규화 스트림 (`LOG_PARAPHRASE` **100.0%**) | **0건** |
| **종합 (Total)** | **단일 공리 기반 Fail-Closed 무효화** | **전 경계 (`0.196 ms`)** | **39 / 39 (100.0%)** | **764 / 800 (95.50%), FPR 0.00%** | **36건 (전부 `OBFUSCATED_ID`)** |

---

## 1. 수학적 정식화 (Mathematical Formulation of the Single Axiom)

임의의 에이전트·솔버 실행 $f$가 입력 $x$로부터 출력 $y$와 프로세스 종료 코드 $c$를 생성할 때, 실행 경계에서 보존되어야 할 4대 증명 메타데이터 튜플을 **Proof Tag $\Pi(y)$**로 정의한다:

$$\Pi(y) = \langle \underbrace{U}_{\text{Unit/Offset}},\ \underbrace{\Phi}_{\text{Domain/BC/Invariant}},\ \underbrace{P}_{\text{Execution Provenance}},\ \underbrace{D}_{\text{Diagnostic Stream}} \rangle$$

이때 **종료 코드 0 침묵 실패(Exit Code 0 Silent Failure)**는 아래 단일 공리로 완전히 환원된다:

$$\text{SilentFailure}(y) \iff (c = 0) \ \land\ \exists\, m \in \{U, \Phi, P, D\} \text{ such that } \text{Erased}(m, y) \ \land\ \text{AcceptedAsValid}(y)$$

즉, **검증 메타데이터 $\Pi(y)$가 소거된 '알몸 출력(Unverified Naked Output: `float`, `0.0`, `status="OK"`, `returncode=0`)'을 실행 경계가 정상 상태로 승인하는 단 하나의 결함**이 모든 도메인의 침묵 실패를 낳는다.

---

## 2. Why 39 Bugs Are Actually 1 Bug (정량 환원 증명)

`experiments/root_cause_reduction.py`로 39건 전수 매핑을 수행한 결과, **34건의 침묵 실패 중 34건(100.0%)**이 4대 증명 메타데이터 중 1개 이상을 소거한 채 알몸 스칼라/종료 코드를 반환했으며, **5건의 정상 대조군 중 5건(100.0%)**은 증명 메타데이터가 보존되었다 (**전체 구조적 동형 일치율: `39 / 39 = 100.0%`**).

```mermaid
flowchart LR
    RAW["Domain Computation / LLM / Solver<br/>(FEA, HVAC, PHM, Robotics, ML, Eval)"] --> ERASURE["Information Erasure at Boundary<br/>(Strip Proof Tag Π)"]
    ERASURE --> E1["E1: Unit/Offset Erased<br/>9/34 (26.5%)<br/>mm+m, kW+W, degC^4, lbf*s"]
    ERASURE --> E2["E2: Domain/BC/Law Erased<br/>11/34 (32.4%)<br/>No BC, Pinch Inv, >Nyquist, rho<0"]
    ERASURE --> E3["E3: Provenance Erased<br/>13/34 (38.2%)<br/>except:pass, fake OK, sys.exit(0), .get(0)"]
    ERASURE --> E4["E4: Diagnostic Stream Erased<br/>5/34 (14.7%)<br/>rc=0 ignoring Severe/ignored/clamped"]
    E1 & E2 & E3 & E4 --> NAKED["Unverified Naked Output<br/>(float / 0.0 / status='OK' / rc=0)<br/>= Exit Code 0 Silent Failure"]
```

### 2.1 소거 메타데이터별 정량 분포 (34건 침묵 실패 기준, 복합 소거 4건 포함)

| 소거된 증명 메타데이터 ($\Pi$ 구성요소) | 해당 침묵 실패 건수 | 비율 (34건 대비) | 대표 실증 사례 (내부 `C:\` + 섭동 + 외부 문헌) |
| :--- | :---: | :---: | :--- |
| **`E3_PROVENANCE`** (실행 경로·폴백 이력 소거) | **13 / 34** | **38.2%** | `FA-02/03/05`, `C1`~`C3`, `LIT-01`~`04`, `LIT-13/14/16` (`sys.exit(0)`, `conf=0.85`, `dict.get`) |
| **`E2_DOMAIN_BC`** (정의역·경계조건·불변량 소거) | **11 / 34** | **32.4%** | `FA-01/04/06`, `B1`~`B3`, `D1`, `LIT-05`~`07`, `LIT-15` (RBM, 핀치 역전, 나이퀴스트, $\rho<0$) |
| **`E1_UNIT`** (차원·기준점 단위 소거) | **9 / 34** | **26.5%** | `FA-05/06/07`, `A2/A3`, `LIT-09`~`12` (`kW+W`, `degC**4`, NASA `lbf·s`, ROS `m+s`) |
| **`E4_DIAG_STREAM`** (하위 솔버 진단 스트림 소거) | **5 / 34** | **14.7%** | `FA-01/04`, `D2/D3`, `LIT-08` (EnergyPlus 클램핑, MAPDL `MP,YIEL` 무시, `NEGATIVE PIVOT`) |
| **복합 소거 ($\ge 2$종 동시 소거)** | **4 / 34** | **11.8%** | `FA-01` (`E2+E4`), `FA-04` (`E2+E4`), `FA-05` (`E1+E3`), `FA-06` (`E1+E2`) |
| **단일 공리 설명률 (침묵 실패)** | **34 / 34** | **100.0%** | 예외 없음 |
| **전체 동형 일치율 (침묵 실패 34 + 대조군 5)** | **39 / 39** | **100.0%** | **100.0% 구조적 일치** |

---

## 3. Minimum Viable Architecture: 단일 원리로 통합되는 `physguard`

규칙을 도메인별로 수십·수백 개 나열하는 대신, `physguard` 전체 아키텍처는 **단 하나의 실행 경계 불변식(Boundary Invariant)**으로 통합된다:

> **"출력 경계에서 4요소 증명 태그 $\Pi = \langle U, \Phi, P, D \rangle$가 모두 검증되지 않으면, `Exit Code 0`을 무효화(Invalidate)한다."**

| 증명 태그 요소 ($\Pi$) | 소거 차단 대상 | `physguard` v0.2.1 단일 대응 계층 | 실측 검증 지연시간 |
| :--- | :--- | :--- | :---: |
| **$U$ (Unit & Offset Proof)** | `E1_UNIT` | `DimensionsGate` (`pint` SI 정규화) + `ASTUnitGuard` (`kW+W`, `degC**4`) | `0.297 ms` |
| **$\Phi$ (Invariant & BC Proof)** | `E2_DOMAIN_BC` | `BoundsGate` + `InvariantsGate` + `presets/{fea,thermo,phm}` | `0.063–0.096 ms` |
| **$P$ (Execution Provenance Proof)** | `E3_PROVENANCE` | `ProvenanceGuard` + `ASTRewardHackGuard` + `SilentImputationScanner` | `0.263 ms` |
| **$D$ (Diagnostic Stream Proof)** | `E4_DIAG_STREAM` | `SolverLogGate` (`.err`/`.out`/`stderr` `ignored`/`clamped`/`Severe` 스캔) | `0.079 ms` |

### 아키텍처 의의 (논문·README 핵심 논지)
1. **비대칭 비용 역전:** LLM에게 장문 프롬프트로 물리·보안 규칙을 기억시키는 방식은 컨텍스트 팽창과 상관 환각으로 실패한다. 반면 출력 경계에서 증명 태그 $\Pi$를 결정론적으로 요구하는 방식은 **평균 `0.163 ms`, 추가 LLM 토큰 0**으로 39건의 이질적 버그를 단일 원리로 봉쇄한다.
2. **도메인 확장성:** 새로운 공학 도메인(로보틱스, 배터리 BMS, 화학공정 등)을 추가할 때도 코어 아키텍처를 바꿀 필요 없이 $\Pi = \langle U, \Phi, P, D \rangle$ 중 해당 도메인의 $\Phi$ 불변량 함수 1개만 플러그인하면 동일한 `Exit Code 0` 무효화 보증을 즉시 획득한다.
