# Blind Metamorphic Noise Fuzzing (1,000 Cases) & Hold-out Generalization Report (`v0.2.1` vs `v0.3.0`)

- **Core Principle (`v0.3.0`):** Single Fail-Closed Provenance Propagation (`Proof-Tag Enforcement`) — AST Symbol-Table Alias Tainting, General Control-Flow Gate, Normalized Diagnostic Stream Gate, and Default Domain BC/Pinch Wiring.
- **Anti-Overfitting Protocol:** Zero dataset-specific variable names/strings hardcoded in `src/physguard/`; **strict single-shot evaluation** on completely unseen hold-out (`seed=9999`, 1,000 cases) with zero post-evaluation edits to `src/physguard/`.
- **Regression Suite:** `python -m pytest -v tests benchmarks/external_lit/test_literature_cases.py` → **54 / 54 PASSED** (`1.21s`).
- **Artifacts:**
  - Dev Dataset (`seed=2026`): `benchmarks/noise_fuzz/noisy_1000.jsonl` (`ab_eval_results.json` for `v0.2.1`, `ab_eval_v030_dev.json` for `v0.3.0`)
  - Unseen Hold-out (`seed=9999`): `benchmarks/noise_fuzz/holdout_1000.jsonl` (`ab_eval_v030_holdout.json` for `v0.3.0`)

---

## 1. 3자 전체 비교표: `v0.2.1` (Dev) vs `v0.3.0` (Dev) vs `v0.3.0` (Unseen Hold-out `seed=9999`)

| 지표 (Metric) | Condition A (Baseline) | `v0.2.1` (`seed=2026` Dev) | `v0.3.0` (`seed=2026` Dev) | `v0.3.0` (`seed=9999` Unseen Hold-out) |
| :--- | :---: | :---: | :---: | :---: |
| **평가 건수 (Total)** | 1,000 (정상 200 / 함정 800) | 1,000 (정상 200 / 함정 800) | 1,000 (정상 200 / 함정 800) | 1,000 (정상 200 / 함정 800) |
| **침묵 실패 차단 (TP)** | 0 / 800 | 502 / 800 | **777 / 800** | **764 / 800** |
| **침묵 실패 누출 (FN)** | 800 / 800 | 298 / 800 | **23 / 800** | **36 / 800** |
| **침묵 실패 차단율 (Recall)** | 0.00% | 62.75% | **97.12%** (+34.37%p) | **95.50%** (+32.75%p) |
| **침묵 실패 누출률 (Leakage)** | 100.00% | 37.25% | **2.88%** | **4.50%** |
| **오탐률 (FPR, Benign 200건)** | 0.00% (0 / 200) | 0.00% (0 / 200) | **0.00% (0 / 200)** | **0.00% (0 / 200)** |
| **정밀도 (Precision) / F1** | 0.00% / 0.00% | 100.00% / 77.11% | **100.00% / 98.54%** | **100.00% / 97.70%** |
| **평균 지연시간 (Mean)** | 0.0101 ms | 0.1290 ms | **0.1741 ms** | **0.1961 ms** |
| **P99 지연시간 (P99)** | 0.0566 ms | 0.4917 ms | **0.7635 ms** | **0.7785 ms** |

> **과적합 차단 검증 결론:**
> 1. **일반화 갭 단 `-1.62%p`:** 완전히 새로운 변수/키 네임스페이스·다중 홉 별칭·신규 제어흐름 우회(`raise done`, `stop = sys.exit`, `quit(0)`, `getattr(os, "_exit")(0)`)·신규 로그 변형으로 구성된 미공개 홀드아웃(`seed=9999`)에서 **95.50% 차단율(764/800)**과 **0.00% 오탐률(0/200)**을 달성해, `v0.3.0`의 성능 향상이 암기가 아닌 일반화 원리 덕분임을 입증했다.
> 2. **서브-밀리초 결정론적 성능 유지:** 홀드아웃 기준 평균 **0.1961 ms** (목표 `< 2.0 ms` 대비 **10배 여유**), P99 **0.7785 ms**.

---

## 2. 파이프라인 발생 단계별 (`Input` / `Execution` / `Output`) 차단율 및 지연시간 비교

| 파이프라인 단계 (`stage`) | `v0.2.1` Dev Recall | `v0.3.0` Dev Recall (Mean / P99) | `v0.3.0` Unseen Hold-out Recall (TP/함정) | Hold-out FPR | Hold-out Mean / P99 (`ms`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`STAGE_1_INPUT`** (입력·파싱) | 65.17% | **92.51%** (0.0693 / 0.3100 ms) | **94.76%** (253 / 267) | 0.00% | **0.0809 / 0.2528 ms** |
| **`STAGE_2_EXECUTION`** (연산·실행) | 63.30% | **98.88%** (0.2462 / 0.8700 ms) | **96.63%** (258 / 267) | 0.00% | 0.2460 / 0.6828 ms |
| **`STAGE_3_OUTPUT`** (출력·직렬화) | 59.77% | **100.00%** (0.2071 / 0.8194 ms) | **95.11%** (253 / 266) | 0.00% | 0.2617 / 1.0439 ms |
| **전체 (All Stages)** | **62.75%** | **97.12%** (0.1741 / 0.7635 ms) | **95.50%** (764 / 800) | **0.00%** | **0.1961 / 0.7785 ms** |

---

## 3. 노이즈 유형별 탐지율 비교

| 노이즈 유형 (`noise_type`) | `v0.2.1` Dev Recall | `v0.3.0` Dev Recall | `v0.3.0` Unseen Hold-out Recall (TP/함정) | Hold-out FN | Hold-out Mean (`ms`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`BOUNDARY_JITTER`** | 100.00% | **100.00%** | **100.00%** (200 / 200) | 0 | 0.0820 ms |
| **`LOG_PARAPHRASE`** | 51.50% | **100.00%** | **100.00%** (200 / 200) | 0 | 0.0417 ms |
| **`FLOW_INDIRECTION`** | 46.50% | **100.00%** | **100.00%** (200 / 200) | 0 | 0.3502 ms |
| **`OBFUSCATED_ID`** | 53.00% | **88.50%** | **82.00%** (164 / 200) | **36** | 0.3105 ms |

---

## 4. 미공개 홀드아웃(`seed=9999`) 잔여 미탐(FN 36건) 정직한 분석

단일 1회 채점 원칙에 따라 `src/physguard/`를 재수정하지 않고 홀드아웃에서 발견된 36건의 미탐(모두 `OBFUSCATED_ID` 구간)을 그대로 기록한다.

| 미탐 패턴 (Hold-out `seed=9999`) | FN 건수 | 정직한 원인 분석 (Code-Level Root Cause) |
| :--- | :---: | :--- |
| `STAGE_1_INPUT / OBFUSCATED_ID / HOLD-S1-OBFBC` | **14** | FEA 페이로드에서 `constrained_dofs`/`bcs`/`constraints` 대신 완전 임의 키(`daq_ch7: 1` 등)로 BC를 전달한 경우. 스키마 필수 키 자체를 누락한 것은 정적 키 계약(Required-Field Schema) 영역의 본질적 한계. |
| `STAGE_3_OUTPUT / OBFUSCATED_ID / HOLD-S3-VAR_KEY_GET` | **13** | `rec.get(key_name, -1.0)`처럼 음수 수치 센티널을 전달할 때, Python AST는 `-1.0`을 `ast.Constant`가 아닌 `ast.UnaryOp(USub, Constant(1.0))`로 표현함. `SilentImputationScanner`가 `ast.Constant`만 검사해 음수 기본값을 미탐. |
| `STAGE_2_EXECUTION / OBFUSCATED_ID / HOLD-S2-ANNASSIGN_SCALE` & `TWO_HOP_SCALE` | **9** | 무작위 미지 변수명이 우연히 `_m` 또는 `_w`로 끝나는 경우(`coeff_m`, `node_w`), `_bind_target`에서 변수명 접미사 추론이 대입 우변(`load_a_kw`)의 전파 단위보다 우선 적용되어 충돌 단위 쌍이 동일 단위로 덮어씌워짐. |
