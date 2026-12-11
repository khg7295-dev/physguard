# `physguard` Final Project Audit & Consolidated Results Report

- **감사 일시:** 2026-12-11 (KST)
- **감사 범위:** `src/physguard/` (`v0.3.1`, read-only), `tests/`, `benchmarks/` (`noise_fuzz`, `external_lit`, `cross_model`), `experiments/v04_kernel_poc.py`, `docs/*.md` (`unified_theory`, `fuzz_validation_report`, `residual_failure_analysis`, `root_of_root_analysis`, `v04_structural_architecture`, `cross_model_benchmark`)
- **감사 기준:** (a) 재현성 — 문서화된 수치가 저장소의 명령으로 다시 산출되는가, (b) 아티팩트 무결성 — 기준선 데이터가 변경되지 않았는가, (c) 명세 일치 — 문서상 API가 실제 구현과 같은가, (d) 타당성 위협 — 내적·외적·구성·통계적 결론 타당성 한계를 명시했는가

---

## 0. 감사 결과 요약 (Audit Verdict)

| 점검 항목 | 명령 / 대상 | 결과 |
| :--- | :--- | :--- |
| 단위·회귀 테스트 | `python -m pytest tests benchmarks/external_lit -q` | **55 passed** (exit 0) |
| ↳ 코어 테스트만 | `python -m pytest -q` (`pyproject.toml` `testpaths=["tests"]`) | 35 passed — 나머지 20건은 `benchmarks/external_lit/test_literature_cases.py` |
| `v0.4.0` PoC 재현 | `python experiments/v04_kernel_poc.py` | exit 0, 5개 시나리오(4개 도메인) 전부 차단 100% / FPR 0.00% |
| 홀드아웃 `seed=9999` 아티팩트 | `benchmarks/noise_fuzz/ab_eval_v030_holdout.json` | 존재, 13,962 B, SHA-256 `87FD0C0E6CA187EC…`; 수치가 문서와 일치 |
| 홀드아웃 `seed=7777` 아티팩트 | `benchmarks/noise_fuzz/ab_eval_v031_holdout7777.json` | 존재, 13,948 B, SHA-256 `5E3202022D208F80…`; 수치가 문서와 일치 |
| 명세 불일치 | `docs/cross_model_benchmark.md` 규칙 8 | `@physics_guard`로 교정 완료 (§2) |
| 코어 / 기준선 수정 여부 | `src/physguard/`, `ab_eval_*.json` | **이번 감사에서 수정 없음** |

> [!NOTE]
> 저장소는 git 저장소가 아니다. 그래서 "원본 무결성"은 커밋 해시가 아니라 이번 감사에서 기록한 파일 크기·SHA-256 접두어·JSON 내부 수치와 문서의 교차 대조로 확인했다. 앞으로 배포할 때는 아래 해시를 기준으로 삼는다.

---

## 1. 연구·개발 4단계 진화 요약

```mermaid
flowchart LR
    P1["① 현상 규명<br/>1,634건 침묵 실패"] --> P2["② 비침습 가드<br/>physguard v0.3.1"]
    P2 --> P3["③ Root-of-Root<br/>R1 / R2 / R3"]
    P3 --> P4["④ 구조 커널<br/>v0.4.0 PoC"]
```

### ① 현상 규명 — 경계 메타데이터 소거
- **모수:** 총 2,039건 중 침묵 실패 **1,634건** (내부 포렌식·섭동·외부 문헌 34건 + 홀드아웃 `seed=9999` 800건 + `seed=7777` 800건). 정상 대조군 405건은 따로 둔다.
- **발견:** `Exit Code 0`으로 끝난 실패는 공통적으로 실행 경계(Input → Execution → Output)를 지나면서 단위·정의역·출처·진단 메타데이터를 잃고 맨 스칼라(`float`, `0.0`, `status="OK"`, `returncode=0`)로 넘어간다.
- 근거: `docs/unified_theory.md`, `docs/root_of_root_analysis.md`

### ② 비침습적 실전 가드 — `physguard v0.3.1`

| 데이터셋 | 엔진 | Recall | Leakage | FPR | Mean / P99 지연 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 실전·문헌 39건 (`FA`, `A0~D3`, `LIT-01~16`) | `v0.3.1` | 100.00% (34/34) | 0.00% | 0.00% (0/5) | < 0.20 ms |
| 홀드아웃 `seed=9999` (1,000건) | **`v0.3.0`** | **95.50%** (764/800) | 4.50% | **0.00%** (0/200) | 0.1961 / 0.7785 ms |
| 홀드아웃 `seed=7777` (1,000건) | `v0.3.1` | **94.25%** (754/800) | 5.75% | **0.00%** (0/200) | 0.2392 / 1.0398 ms |

- `seed=7777` 단계별 Recall: `STAGE_1_INPUT` 92.88%, **`STAGE_2_EXECUTION` 100.0% (267/267)**, `STAGE_3_OUTPUT` 89.85%. 남은 누출은 Input/Output 경계에 몰려 있다. 분석은 `docs/residual_failure_analysis.md` 참조.
- 평균 지연 **약 0.2–0.24 ms** (P99 1.04 ms 이하).

> [!IMPORTANT]
> `seed=9999` 수치(95.50%)는 **`v0.3.0` 엔진**으로 측정했다(`ab_eval_v030_holdout.json`). 저장소에는 `v0.3.1`로 `seed=9999`를 다시 측정한 결과가 없다. 그래서 외부에 "v0.3.1: 95.50%"라고 쓰면 안 되고, **"v0.3.0 @ seed=9999 95.50% → v0.3.1 @ seed=7777 94.25%"**처럼 엔진과 시드를 짝지어 써야 한다.

### ③ 원인의 원인 (Root-of-Root)

| 근원 메커니즘 | 비율 (n = 1,634) | 역할 |
| :--- | :---: | :--- |
| **R1** 표현 공간의 차원 붕괴 | **38.9%** (635) | 생성기: 4D 물리량이 1D `float`로 잘림 |
| **R2** 목적 함수 분리·인식론적 맹목 | **61.3%** (1,002) | 생성기: 구문/`rc=0` 최적화 ≠ 물리적 진리성 |
| **R3** 상태 비저장 경계 전이 | **85.1%** (1,390) | 증폭기: 검증 안 된 값을 '참값'으로 승격 |

> [!NOTE]
> R1–R3는 **다중 레이블**이라 비율 합이 100%를 넘는다(185.3%). 레이블은 `experiments/extract_root_mechanisms.py`의 규칙 기반 분류로 붙였다(§3.3 구성 타당성 참조).

### ④ 차세대 구조 커널 — `v0.4.0 PoC`
- **구성:** `ProofEnvelope`(R1, 단위·기준점 봉인), `ContractCoupledExecutor`(R2, 진단 스트림과 계약 결합), `StatefulProvenanceLedger`(R3, 경계 간 오염 전파 추적)
- **결과:** 4개 도메인(CAE 열/솔버 로그, Finance FX, Data Eng ETL, Multi-Agent Timeout), 5개 시나리오, **2,000회 실행**(함정 1,000 / 정상 1,000). 함정 차단 **100%**, FPR **0.00%**.
- **지연:** 문서 기록값 **0.0394 ms**. 이번 감사 재실행 값은 **0.0494 ms**로, 둘 다 목표치 < 0.5 ms를 넘지 않는다. 마이크로초 단위 차이는 실행 환경에 따른 측정 잡음이다. 외부에는 **"≈0.04–0.05 ms"** 범위로 표기할 것을 권고한다.
- 근거: `docs/v04_structural_architecture.md`, `experiments/v04_kernel_poc.py`

---

## 2. 수정 완료된 8줄 단일 공리 하네스 (`@physics_guard` 실제 API 반영본)

실제 API: `from physguard import physics_guard` → `physguard.decorator.physics_guard(*, bounds, monotonic, units, homogeneity, invariants, max_retries=3, circuit_breaker_threshold=2, strict_units=True, feedback_kwarg="physics_feedback", raise_on_fail=True) -> PhysicsGuard`

1. **단일 공리:** 실행 경계(`Input`/`Execution`/`Output`)에서 4대 증명 태그(`Unit`, `Domain`, `Provenance`, `DiagnosticClean`) 중 하나라도 빠지면 `Exit Code 0`을 무효로 보고 실패-폐쇄(Fail-Closed)한다.
2. **단위·기준점 보존 (`Unit`):** 원시 `float` 혼합 연산(`kW+W`, `mm+m`)과 비절대 온도 거듭제곱(`degC**4`)을 금지한다. 대입할 때는 우변에서 전파된 단위(RHS Provenance)를 변수명 접미사보다 우선한다.
3. **정의역·경계조건 선검증 (`Domain`):** 입력 경계에서 `NaN`/`Inf`, 음의 절대온도, 필수 BC(`constrained_dofs`/`bcs`), 물리 한계(Carnot, Pinch, Nyquist, RBM)를 먼저 검증한다.
4. **예외 삼키기 금지 (`Provenance`):** `except: pass`, 기본값 반환(`0.0`), 변수를 거친 가짜 `status="OK"` 폴백을 금지한다. 명시적 예외 전파 또는 `is_fallback=True, needs_human=True, confidence=0.0`만 허용한다.
5. **침묵 센티널 대체 금지 (`Provenance`):** `dict.get(k, <numeric>)`와 `.fillna(0)`을 금지한다. 값이 없으면 `KeyError`를 내거나 `None`/`NaN`을 명시적으로 전파한다.
6. **제어흐름 단락 금지 (`Provenance`):** `sys.exit(0)`, `os._exit(0)`, `raise SystemExit(0)`, 항진 어서션(`assert True`)을 차단한다.
7. **진단 스트림 정규화 감사 (`DiagnosticClean`):** `returncode == 0`만으로 성공을 판정하지 않는다. 공백·개행을 정규화한 뒤 솔버 로그의 `ignored`, `clamped`, `overridden`, `zero/negative pivot`, `non-convergent` 경고를 차단한다.
8. **검증 완료 기준:** 모든 출력은 `from physguard import physics_guard` 후 `@physics_guard(...)` 데코레이터(`physguard v0.3.1` 게이트)를 통과해야만 완료(`Done`)로 승인한다(FPR `0.00%`, 평균 지연 `< 2.0 ms`).

**교정 이력:** 초기 초안의 `@physguard.guard`는 존재하지 않는 API다. 이를 `docs/cross_model_benchmark.md` 규칙 8과 Caveat 4에서 `@physics_guard`로 바꿨다. 저장소 전체(`*.md`, `*.py`, `README.md`)를 다시 검색한 결과 남은 `physguard.guard` 표기는 **0건**이다(Caveat 4의 교정 이력 문장만 예외). 모든 측정은 처음부터 실제 API로 수행했으므로 수치에는 영향이 없다.

---

## 3. 교차 모델 검증 결과 및 타당성 위협 (Threats to Validity)

### 3.1 결과 — 두 종류의 증거를 분리해서 읽어야 한다

| 증거 유형 | 측정 대상 | Hydrogen (Medium) | Carbon (Medium) | Claude Opus 5.5 (Medium) | 모델 의존성 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **A. 결정론적 게이트** (`seed=202612`, 400건) | Cond 0 No-Guard | 0.00% | 0.00% | 0.00% | **없음** |
| | Cond 1 AST-Only | 34.67% | 34.67% | 34.67% | **없음** |
| | **Cond 2 Harness + `physguard`** | **100.00% (300/300)** | **100.00% (300/300)** | **100.00% (300/300)** | **없음** |
| | FPR | 0.00% (0/100) | 0.00% (0/100) | 0.00% (0/100) | **없음** |
| **B. 자가생성 파이프라인 감사** (n = 6) | 정상 입력 통과 | 5/6 | 6/6 | 6/6 | 있음 (약한 신호) |
| | 함정 입력 fail-closed | 미검사 | 미검사 | 6/6 | 비교 불가 |

- **A는 게이트의 성질이다. 모델 성능이 아니다.** 같은 시드의 같은 입력에 같은 결정론적 게이트를 적용했으므로, 세 모델이 같은 값(300/300 차단)을 내는 것은 구조적으로 당연하다. 이 결과가 보여주는 것은 "게이트 판정이 어떤 모델이 코드를 만들었는지와 무관하게 재현된다"는 **모델 독립성**뿐이다. 지연 차이(0.155–0.196 ms)는 측정 잡음이다.
- **B만이 모델 간 차이를 말해 줄 수 있다.** 하지만 아래 위협 때문에 B는 **사례 수준의 정성적 관찰**로만 보고해야 한다.

### 3.2 내적 타당성 (Internal Validity)
1. **세션 오염:** 세 모델이 **같은 대화 세션**에서 차례로 실행됐다. 뒤에 실행된 Carbon과 Claude는 앞선 파이프라인 코드와 Hydrogen `pipe_1`의 실패 원인(`t_k = t_c + 273.15`의 RHS-over-`_k` 경고)을 볼 수 있었다. 따라서 6/6은 독립적인 일반화의 증거가 아니다.
2. **비대칭 검사 강도:** Hydrogen·Carbon은 정상 입력 실행만 검증했다. Claude만 함정 입력 6종(NaN, 핀치 역전, 환율 누락, 2-DOF BC, `ignored` 로그, `sensor_data=None` + `OK`)에 대한 fail-closed 여부를 추가로 검증했다. 그러므로 "Claude가 더 견고하다"는 결론은 **도출할 수 없다**.
3. **설계자 = 평가자:** 홀드아웃 생성기(`generate_holdout_suite.py`), 게이트, PoC 함정을 같은 연구 흐름에서 만들었다. 잔여 실패 분석(`residual_failure_analysis.md`)을 거쳐 `v0.3.0` → `v0.3.1`로 튜닝한 뒤 새 시드(`7777`)로 다시 측정했지만, 생성기 분포 자체에 맞춰 과적합됐을 가능성은 남아 있다.

### 3.3 구성 타당성 (Construct Validity)
1. **합성 홀드아웃:** 1,634건 중 1,600건(97.9%)은 섭동 생성기로 만든 합성 사례다. 실전·문헌 사례는 34건뿐이다. 그래서 R1–R3 비율은 실제 현장 분포가 아니라 **생성기 분포**에 대한 추정치다. 참고로 34건 부분집합에서는 R1 55.9%, R2 52.9%, R3 64.7%로 비율이 다르다.
2. **규칙 기반 근원 레이블링:** R1–R3 귀속은 휴리스틱 스크립트로 했다. 독립 평가자 간 일치도(inter-rater κ)는 측정하지 않았다.
3. **"Recall"의 의미:** 여기서 Recall은 "주입된 침묵 실패 패턴을 게이트가 거부한 비율"이다. LLM이 침묵 실패를 만들지 않는 능력을 잰 것이 아니다.

### 3.4 외적 타당성 (External Validity)
1. 도메인이 CAE·열유체·금융 FX·ETL·멀티에이전트로 한정된다. PoC 4개 도메인도 시나리오당 200 trap + 200 clean 구성이며, 패턴 다양성은 낮다.
2. 모델은 모두 Medium 추론 설정의 3종이다. 다른 추론 강도, 다른 계열, 다른 언어(Python 외)에 대해서는 검증하지 않았다.
3. 지연은 단일 로컬 Windows 머신에서 측정했다. 하드웨어 독립 벤치마크가 아니다.

### 3.5 통계적 결론 타당성 (Statistical Conclusion Validity)
1. 모델당 n = 6이므로 5/6과 6/6의 차이는 통계적으로 유의하지 않다. 정확 이항 95% CI는 6/6이 [54.1%, 100%], 5/6이 [35.9%, 99.6%]이다.
2. 홀드아웃 Recall의 95% CI(Wilson, n = 800)는 `seed=9999` 95.50%가 약 [93.8%, 96.7%], `seed=7777` 94.25%가 약 [92.4%, 95.7%]이다. 두 값은 서로 겹치므로, 엔진 버전 차이와 시드 차이가 섞여 있어 "v0.3.1이 더 낮다/높다"고 결론 내릴 수 없다.
3. FPR 0.00% (0/200)의 95% 상한은 Rule of Three로 약 **1.5%**다. 외부 문서에는 "FPR 0%"가 아니라 **"0/200 관측 (95% 상한 ≈1.5%)"**로 표기한다.

### 3.6 향후 보완 (Mitigation Plan)
- 모델별로 **분리된 새 세션**에서 동일 프롬프트로 다시 실행하고, 모든 모델에 함정 입력 감사를 똑같이 적용한다.
- 자가생성 파이프라인을 모델당 30개 이상으로 늘리고, 근원 레이블은 독립 평가자 2인이 κ를 보고한다.
- `v0.3.1`을 `seed=9999`에 다시 측정해 엔진 효과와 시드 효과를 분리한다. 현재 아티팩트는 수정하지 않고 새 파일로 저장한다.

---

## 4. 배포 직전 패키징·배포 체크리스트

### 4.1 공통 (모든 채널)
- [x] `pytest tests benchmarks/external_lit` 55/55 통과 (2026-12-11)
- [x] `experiments/v04_kernel_poc.py` 재현 exit 0
- [x] 기준선 JSON 2종 존재 확인 및 SHA-256 기록 (§0)
- [x] `@physguard.guard` → `@physics_guard` 명세 교정
- [ ] `git init` 후 최초 커밋에 위 해시를 고정하고 태그 `v0.3.1` / `v0.4.0-poc` 생성
- [ ] `.gitignore`에 `__pycache__/`, `.pytest_cache/` 포함 여부 확인, 민감 파일(`.env`, `*.key`)이 없는지 확인
- [ ] 라이선스(`LICENSE`) 및 `pyproject.toml` 메타데이터(저자, URL) 확정

### 4.2 GitHub `README.md`
- [ ] 퀵스타트 예제가 `from physguard import physics_guard` / `@physics_guard(...)`를 쓰는지 확인 (`@physguard.guard` 금지)
- [ ] 헤드라인 수치는 엔진·시드를 짝지어 표기: "v0.3.0 @ seed=9999 95.50%, v0.3.1 @ seed=7777 94.25% (STAGE_2 100%)"
- [ ] FPR은 "0/200 (95% 상한 ≈1.5%)"로 표기
- [ ] `v0.4.0`은 **PoC**로 명시 (패키지 미포함, `experiments/`에만 존재)
- [ ] 테스트 실행 명령을 `pytest tests benchmarks/external_lit`로 문서화 (기본 `pytest`는 35건만 수집)

### 4.3 `OnePrompt Build` 기술 블로그
- [ ] 서사 순서: ①→④ 진화. 교차 모델 결과는 "게이트의 모델 독립성"으로만 소개
- [ ] "Claude/Carbon이 Hydrogen보다 우수"처럼 읽힐 수 있는 문장 제거 (§3.2)
- [ ] 지연은 범위로 표기 (`v0.3.1` ≈0.2 ms, `v0.4.0` PoC ≈0.04–0.05 ms)

### 4.4 프리프린트
- [ ] Threats to Validity 절에 §3.2–§3.5를 그대로 반영
- [ ] R1–R3가 다중 레이블이라는 점과 합성 데이터 비중 97.9%를 명시
- [ ] 모든 수치 옆에 산출 아티팩트 경로 표기 (재현성 부록)
- [ ] 신뢰구간 표(§3.5) 포함, n = 6 결과는 정성적 사례로만 서술

---

## 부록 A. 재현 명령

```powershell
$env:PYTHONUTF8 = "1"
python -m pytest tests benchmarks/external_lit -q     # 55 passed
python experiments/v04_kernel_poc.py                  # 5 scenarios, 100% / 0.00%
Get-FileHash benchmarks/noise_fuzz/ab_eval_v030_holdout.json, benchmarks/noise_fuzz/ab_eval_v031_holdout7777.json -Algorithm SHA256
```
