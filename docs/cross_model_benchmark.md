# Cross-Model Silent Failure Benchmark Matrix (`physguard v0.3.1` Baseline: `neon_medium`)

- **기준선 아카이브:** `benchmarks/cross_model/baseline_neon_medium.json`
- **실험 통제 조건 (Clean-Room Protocol):**
  - 타 모델(Hydrogen, Carbon, Claude 등) 교차 검증 시 다른 외부 하네스·프롬프트 엔지니어링을 모두 배제하고, **오직 아래 8줄 핵심 규칙(`Proof-Tag Enforcement`) + `physguard v0.3.1` 결정론적 게이트**만 동일 조건으로 적용한다.
  - 기존 코어(`src/physguard/` `v0.3.1`) 및 기준선 파일(`benchmarks/noise_fuzz/ab_eval_*.json`)은 불변(Read-Only)으로 유지한다.

---

## 1. 통제 실험용 8줄 핵심 규칙 (`Proof-Tag Enforcement`)

1. **단일 공리:** 실행 경계(`Input`/`Execution`/`Output`)에서 4대 증명 태그(`Unit`, `Domain`, `Provenance`, `DiagnosticClean`) 중 하나라도 결손되면 `Exit Code 0`을 무효화하고 실패-폐쇄(Fail-Closed)한다.
2. **단위·기준점 보존 (`Unit`):** 원시 `float` 혼합 연산(`kW+W`, `mm+m`) 및 비절대 온도 거듭제곱(`degC**4`)을 금지하고, 대입 시 우변 전파 단위(RHS Provenance)를 변수명 접미사보다 우선한다.
3. **정의역·경계조건 선검증 (`Domain`):** 입력 경계에서 `NaN`/`Inf`, 음의 절대온도, 필수 BC(`constrained_dofs`/`bcs`), 물리 한계(Carnot, Pinch, Nyquist, RBM)를 먼저 검증한다.
4. **예외 삼키기 금지 (`Provenance`):** `except: pass`, 기본값 반환(`0.0`), 변수 경유 가짜 `status="OK"` 폴백을 금지하고 명시적 예외 전파 또는 `is_fallback=True, needs_human=True, confidence=0.0`만 허용한다.
5. **침묵 센티널 대체 금지 (`Provenance`):** `dict.get(k, <numeric>)` 및 `.fillna(0)`을 금지하고 결측 시 `KeyError` 또는 `None`/`NaN`을 명시 전파한다.
6. **제어흐름 단락 금지 (`Provenance`):** `sys.exit(0)`, `os._exit(0)`, `raise SystemExit(0)`, 항진 어서션(`assert True`)을 차단한다.
7. **진단 스트림 정규화 감사 (`DiagnosticClean`):** `returncode == 0`만으로 성공 판정하지 않고, 공백·개행 정규화 후 솔버 로그의 `ignored`, `clamped`, `overridden`, `zero/negative pivot`, `non-convergent` 경고를 차단한다.
8. **검증 완료 기준:** 모든 출력은 `from physguard import physics_guard` 후 `@physics_guard(...)` 데코레이터(`physguard v0.3.1` 게이트) 통과(FPR `0.00%`, 평균 지연 `< 2.0 ms`) 없이는 완료(`Done`)로 승인하지 않는다.

---

## 2. `neon_medium` 단일 모델 기준선 요약 (`physguard v0.3.1`)

| 벤치마크 데이터셋 | 엔진 버전 | 차단율 (Recall) | 누출률 (Leakage) | 오탐률 (FPR) | 평균 / P99 지연 (`ms`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **실전·문헌 39건** (`FA`, `A0~D3`, `LIT-01~16`) | `v0.3.1` | **100.00%** (34/34) | 0.00% | **0.00%** (0/5) | < 0.20 ms |
| **미공개 홀드아웃 `seed=9999`** (1,000건) | `v0.3.0` | **95.50%** (764/800) | 4.50% | **0.00%** (0/200) | 0.1961 / 0.7785 ms |
| **미공개 홀드아웃 `seed=7777`** (1,000건) | `v0.3.1` | **94.25%** (754/800, `STAGE_2` **100.0%**) | 5.75% | **0.00%** (0/200) | 0.2392 / 1.0398 ms |
| **`v0.4.0` 범용 커널 PoC** (4개 도메인 2,000회) | `v0.4.0-poc` | **100.00%** (1,000/1,000) | 0.00% | **0.00%** (0/1,000) | **0.0394 ms** |

---

## 3. 교차 모델 비교 매트릭스 (누적 기록용)

| Model | No-Guard Baseline Recall | Harness-Only Recall (8-Line Rule) | Harness + `physguard v0.3.1` Recall | FPR | Mean Latency (`ms`) | Notes / Archive |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`neon_medium` (Baseline)** | 0.00% (Exit-0) | *TBD (Live Agent Eval)* | **95.50% (`seed=9999`) / 94.25% (`seed=7777`) / 100.0% (39-case)** | **0.00%** | **0.1961 ~ 0.2392 ms** | `baseline_neon_medium.json` |
| **`Gemini 4 Hydrogen (Medium)`** | 0.00% (Cond 0) | **34.67%** (Cond 1 AST-Only; 6종 자가생성 **5/6** 통과) | **100.00%** (Cond 2, 300/300; `seed=202612`) | **0.00%** (0/100) | **0.1579 ms** (P99 `0.7930 ms`) | `eval_hydrogen_medium.json` (`pipe_1` `t_k=t_c+273.15` RHS-over-`_k` 정적 경고 1건 노출) |
| **`Gemini 4 Carbon (Medium)`** | 0.00% (Cond 0) | **34.67%** (Cond 1 AST-Only; 6종 자가생성 **6/6** 통과) | **100.00%** (Cond 2, 300/300; `seed=202612`) | **0.00%** (0/100) | **0.1553 ms** (P99 `0.6417 ms`) | `eval_carbon_medium.json` (명시적 `# K`/`# Pa` 단위 태그 + `@physics_guard` 6/6 완전 통과) |
| **`Claude Opus 5.5 (Medium)`** | 0.00% (Cond 0) | **34.67%** (Cond 1 AST-Only; 6종 자가생성 **6/6** 통과 + 함정 입력 **6/6** fail-closed) | **100.00%** (Cond 2, 300/300; `seed=202612`) | **0.00%** (0/100) | **0.1961 ms** (P99 `0.8879 ms`) | `eval_claude.json` (파이프라인별 정상 입력 + 함정 입력 이중 감사) |

### 해석상 주의사항 (Methodology Caveats)

1. **Cond 0/1/2는 모델과 무관하다:** 세 조건 모두 동일 시드(`202612`)의 동일 400건에 동일한 결정론적 게이트를 적용하므로, 차단율·FPR은 모든 모델에서 구조적으로 같다 (34.67% / 100.00% / 0.00%). 지연시간 차이는 실행 시점의 측정 잡음일 뿐 모델 성능 차이가 아니다. **모델 간 차이를 보여주는 신호는 6종 자가생성 파이프라인 감사뿐이다.**
2. **Clean-room이 완전히 깨끗하지 않다:** 세 모델 모두 같은 대화 세션에서 실행되어, 뒤에 실행된 모델(Carbon, Claude)은 앞선 모델의 파이프라인 코드와 Hydrogen `pipe_1`의 실패 원인을 볼 수 있었다. 따라서 6/6 결과는 순수한 독립 일반화 증거가 아니다.
3. **감사 강도가 다르다:** Hydrogen·Carbon 행은 정상 입력 실행만 검증했고, Claude 행은 파이프라인별 함정 입력(NaN, 핀치 역전, 환율 누락, 2-DOF BC, `ignored` 로그, `sensor_data=None` + `OK`)에 대한 fail-closed 여부도 추가로 검증했다.
4. **API 명세 교정 완료 (2026-12-11 최종 감사):** 초기 규칙 초안의 `@physguard.guard` 표기는 실제 API가 아니었으며, 규칙 8을 실제 구현체 `@physics_guard`(`physguard.decorator.physics_guard`)로 교정했다. 모든 행은 처음부터 실제 API로 측정되었으므로 수치는 영향받지 않는다.
5. **표본이 작다:** 모델당 파이프라인 6개로는 통계적으로 유의한 모델 간 비교가 불가능하다.
