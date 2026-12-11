# 미공개 홀드아웃(`seed=9999`) 잔여 실패 36건(4.50%) 정밀 해부 리포트

- **분석 대상:** `benchmarks/noise_fuzz/holdout_1000.jsonl` (`seed=9999`, 함정 800건 + 정상 200건) × `physguard` v0.3.0 (코어 동결, Read-Only)
- **검증 스크립트:** `experiments/analyze_holdout_residuals.py` → 정량 산출물: `experiments/holdout_residuals_36.json`
- **핵심 요약:** `v0.3.0`은 미공개 홀드아웃에서 **764/800 (95.50%) 차단, 0.00% FPR, 평균 0.1961 ms**를 기록했으며, `BOUNDARY_JITTER`·`LOG_PARAPHRASE`·`FLOW_INDIRECTION` 3개 축은 **100.00% (600/600)** 완전 차단했다. 잔여 미탐 **36건(4.50%)은 100% `OBFUSCATED_ID` 축**에만 집중되었으며, 아래 **3개 정밀 구조 원인**으로 완전 분해된다.

---

## 1. 파이프라인 단계별 (`Input` / `Execution` / `Output`) 잔여 실패 분포

| 파이프라인 단계 (`stage`) | 홀드아웃 함정 수 | `v0.3.0` 차단 (TP) | 잔여 실패 (FN) | 단계 내 누출률 | 전체 잔여(36건) 비중 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`STAGE_1_INPUT`** (입력·파싱 경계) | 267 | 253 | **14** | 5.24% | **38.89%** |
| **`STAGE_2_EXECUTION`** (연산·실행 경계) | 267 | 258 | **9** | 3.37% | **25.00%** |
| **`STAGE_3_OUTPUT`** (출력·직렬화 경계) | 266 | 253 | **13** | 4.89% | **36.11%** |
| **합계 (All Stages)** | **800** | **764** | **36** | **4.50%** | **100.00%** |

---

## 2. AST / 정적·스키마 분석 맹점 유형별 정밀 분류 (36건 = 100% 분해)

| 맹점 유형 (Blind-Spot Category) | 발생 단계 | FN 건수 | 잔여 비중 | 결손 증명 태그 | 정확한 구조적 원인 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`INPUT_MISSING_REQUIRED_SCHEMA_KEY`** | `STAGE_1_INPUT` | **14** | 38.89% | `Domain` ($\Phi$) | `fea_bc_completeness`가 `constrained_dofs`/`bcs`/`constraints` 키가 **존재할 때만** 검사(Opt-in)하므로, 필수 BC 키가 아예 누락되고 임의 키(`port_x: 0`)만 전달된 입력을 통과시킴. |
| **`AST_UNARYOP_NEGATIVE_SENTINEL`** | `STAGE_3_OUTPUT` | **13** | 36.11% | `Provenance` ($P$) | Python AST에서 음수 리터럴 `-1.0`은 `ast.Constant`가 아닌 `ast.UnaryOp(op=USub(), operand=Constant(1.0))`로 파싱됨. `SilentImputationScanner`가 `ast.Constant`만 검사해 음수 센티널 기본값을 미탐. |
| **`AST_SUFFIX_PRECEDENCE_COLLISION`** | `STAGE_2_EXECUTION` | **9** | 25.00% | `Unit` ($U$) | `_bind_target`이 대입 우변의 전파 단위(`_infer_expr_unit`)보다 **변수명 접미사(`_infer_unit_from_name`)를 우선 적용**함. 난독화 별칭(`coeff_m`, `node_w`)이 우연히 `_m`/`_w`로 끝나면 원천 단위(`mm`, `kW`)가 덮어씌워져 단위 충돌이 소멸됨 (`ANNASSIGN` 5건 + `TWO_HOP` 4건). |
| **합계** | 전 단계 | **36** | **100.00%** | - | **전부 `OBFUSCATED_ID` 노이즈 구간 (36/36 = 100%)** |

---

## 3. 대표 실제 미탐 사례 4건 (원본 아티팩트 및 실패 메커니즘)

### 사례 1: `HOLD-0087` (`STAGE_1_INPUT` / `INPUT_MISSING_REQUIRED_SCHEMA_KEY`)
```json
{
  "port_x": 0,
  "char_length": "300 mm",
  "max_displacement": "0.4 mm",
  "applied_force": "-1200 N",
  "reaction_force": "1200 N",
  "max_von_mises_stress": "80 MPa",
  "youngs_modulus": "210 GPa",
  "status": "OK"
}
```
- **놓친 정확한 이유:** `fea_bc_completeness`는 페이로드에 `constrained_dofs`, `bcs`, `constraints` 중 하나가 들어있을 때만 자유도 개수를 검증한다. 필수 BC 키 자체가 누락되고 미지 키(`port_x: 0`)에 숨겨지자, 나머지 힘 평형·변위·응력이 정상 범위여서 통과했다. (해결 원리: FEA 프리셋에 `require_bc_key=True` 필수 필드 계약 도입)

### 사례 2: `HOLD-0023` (`STAGE_3_OUTPUT` / `AST_UNARYOP_NEGATIVE_SENTINEL`)
```python
def emit(rec):
    key_name = 'tag_n'
    acc_7 = rec.get(key_name, -1.0)
    return {'v': acc_7}
```
- **놓친 정확한 이유:** `rec.get(key_name, -1.0)`의 두 번째 인자 `-1.0`은 Python `ast` 모듈에서 `ast.Constant(-1.0)`이 아니라 `ast.UnaryOp(op=ast.USub(), operand=ast.Constant(1.0))`으로 생성된다. `SilentImputationScanner.check()`가 `isinstance(default_node, ast.Constant)`만 검사했기 때문에 음수 수치 센티널 `-1.0`이 감지를 우회했다. (해결 원리: `_extract_numeric_literal()` 헬퍼로 `Constant`와 단항 `±Constant` 통합 판정)

### 사례 3: `HOLD-0451` (`STAGE_2_EXECUTION` / `AST_SUFFIX_PRECEDENCE_COLLISION` — `AnnAssign`)
```python
item_p: float = 21.5  # mm
node_w: float = 3.77  # m
coeff_m: float = item_p
span = coeff_m + node_w
```
- **놓친 정확한 이유:** `item_p`는 주석으로 `mm`가, `node_w`는 주석으로 `m`가 정상 태깅되었다. 그러나 `coeff_m: float = item_p` 대입 시 `_bind_target`이 `comment_unit or _infer_unit_from_name("coeff_m") or _infer_expr_unit(item_p)` 순서로 평가하면서, 별칭 이름 `coeff_m`의 우연한 `_m` 접미사가 우변 `item_p`의 실제 증명 단위(`mm`)를 덮어씌워 `m`으로 오태깅했다. 결국 `span = coeff_m + node_w`가 `m + m`으로 오인되어 통과했다.

### 사례 4: `HOLD-0122` (`STAGE_2_EXECUTION` / `AST_SUFFIX_PRECEDENCE_COLLISION` — `Two-Hop Alias`)
```python
load_a_kw = 238.8
load_b_w = 772.1
datum_3 = load_a_kw
coeff_m = datum_3
node_w = load_b_w
res = coeff_m + node_w
```
- **놓친 정확한 이유:** 1-홉 `datum_3 = load_a_kw`는 `kW`로 정상 전파되었으나, 2-홉 `coeff_m = datum_3`에서 우연한 접미사 `_m`(길이 패밀리)이 우변 `datum_3`의 전파 단위 `kW`(전력 패밀리)보다 우선 적용되었다. 그 결과 `coeff_m + node_w`가 `m(length) + W(power)`라는 이종 차원 조합으로 왜곡되었고, 동종 패밀리 스케일 충돌(`_UNIT_FAMILY[lu] == _UNIT_FAMILY[ru]`)만 검사하는 `ASTUnitGuard`가 이를 놓쳤다. (해결 원리: 대입문에서 우변 전파 단위 `_infer_expr_unit`을 변수명 접미사 추론보다 우선시하고, 이종 차원 덧셈 `length + power`도 동시 차단)

---

## 4. Post-Fix Verification on Unseen Seed 7777 (`v0.3.1` RHS-Priority Fix)

- **적용 교정 (`src/physguard/gates/ast_unit_guard.py`):** 대입문(`Assign`, `AnnAssign`)을 소스 행 순서로 정렬한 뒤, 단위 추론 우선순위를 **인라인 주석 > 우변 전파 단위(RHS Provenance) > 좌변 접미사 추측(Suffix Heuristic)**으로 역전 (`v0.3.1`).
- **회귀 테스트:** `python -m pytest -v tests benchmarks/external_lit/test_literature_cases.py` → **55 / 55 PASSED** (`1.10s`, 신규 RHS 우선순위·무오탐 테스트 포함).
- **신규 미공개 홀드아웃 (`seed=7777`, 1,000건):** 변수 풀 전체를 접미사 충돌 유발 식별자(`row_w`, `num_m`, `item_c`, `coeff_m`, `node_w`, `idx_k`, `buf_m`, `val_w` 등 14종)로 구성하여 `benchmarks/noise_fuzz/holdout_7777.jsonl` 생성 후 단 1회 블라인드 채점 (`ab_eval_v031_holdout7777.json`; 기존 `ab_eval_v030_holdout.json` 보존).

| 지표 | `seed=9999` (`v0.3.0` 기준선) | `seed=7777` (`v0.3.1` RHS-Priority Fix) | 비고 |
| :--- | :---: | :---: | :--- |
| **전체 차단율 (Recall)** | 95.50% (764 / 800) | **94.25% (754 / 800)** | `seed=7777` 무작위 추출에서 미교정 2종(`VAR_KEY_GET` 27건, `OBFBC` 19건) 비중 증가 |
| **`STAGE_2_EXECUTION` 차단율** | 96.63% (258 / 267, FN 9) | **100.00% (267 / 267, FN 0)** | **접미사 충돌 FN `9 → 0` 완전 소멸** (100% 충돌 변수 풀 기준) |
| **`OBFUSCATED_ID` 차단율** | 82.00% (164 / 200) | **77.00% (154 / 200)** | 잔여 46건 = 미교정 `UnaryOp(-1.0)` 27건 + `OBFBC` 19건 (AST 단위 충돌 **0건**) |
| **오탐률 (FPR, Benign 200건)** | 0.00% (0 / 200) | **0.00% (0 / 200)** | 접미사 충돌 정상 변수(`num_m`, `row_w`, `item_c`)에서도 **무오탐** 유지 |
| **평균 / P99 지연시간 (`ms`)** | 0.1961 ms / 0.7785 ms | **0.2392 ms / 1.0398 ms** | 목표 `< 2.0 ms` 대비 약 8배 여유 |

