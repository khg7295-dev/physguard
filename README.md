# `physics-invariant-guard` (`physguard`)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25079708.svg)](https://doi.org/10.5281/zenodo.25079708)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **Exit Code 0 is a Lie. / 종료 코드 0은 거짓말이다.**
> Deterministic, zero-LLM boundary verification middleware that intercepts **Exit Code 0 Silent Failures** in AI agents and numerical/solver pipelines in **~0.20–0.24 ms** (`v0.3.1`) and **0.04~0.05 ms** (`v0.4.0` structural kernel PoC).
>
> AI 에이전트와 수치·솔버 파이프라인에서 발생하는 **`Exit Code 0` 침묵 실패(Silent Failure)**를 LLM 호출 없이 결정론적으로 차단하는 경계 검증 미들웨어입니다.

---

## 1. Problem Statement: Why `Exit Code 0` Fails Silently / 문제 제기

Standard AI guardrails enforce **JSON syntax**, **type schemas**, or **prompt-injection filters**. None of them stop **Exit Code 0 Silent Failures**—executions that terminate with `returncode == 0` and valid syntax while silently violating physical or domain invariants:

기존 가드레일(Pydantic, Guardrails AI 등)은 구문·스키마·보안만 검사할 뿐, **정상 종료(`Exit Code 0`)와 합법적 구문 뒤에서 물리·도메인 불변량을 파괴하는 침묵 실패**를 막지 못합니다.

- **Boundary Metadata Erasure (경계 메타데이터 소거):** Across **1,634 empirical silent failure cases** (out of 2,039 total cases; 34 real/literature + 1,600 synthetic holdout perturbations), every silent failure strips units, domain bounds, provenance, or diagnostic status at execution boundaries (`Input → Execution → Output`), passing naked scalars (`float`, `0.0`, `status="OK"`, `returncode=0`) downstream as trusted truth.
- **Examples:** Mixing `kW + W` or `degC**4` in raw `float`; omitting FEA boundary conditions so a solver silently adds weak springs and returns `rc=0` with Rigid Body Motion; swallowing exceptions via `except: pass` or `dict.get(k, 0.0)` and returning `{"status": "OK"}`.

---

## 2. Root-of-Root Taxonomy & 4 Proof-Tag Architecture / 근본 원인 및 아키텍처

Root-cause reduction over 1,634 silent failure cases (`docs/root_of_root_analysis.md`) reveals **three structural Root-of-Root mechanisms** (multi-label; total exceeds 100% because mechanisms co-occur):

| Root Mechanism | Share (n = 1,634) | Structural Role / 구조적 역할 |
| :--- | :---: | :--- |
| **R1. Semantic-to-Scalar Dimensional Collapse** *(표현 공간의 차원 붕괴)* | **38.9%** (635) | **Generator:** Collapses 4D physical quantities `(value, unit, datum, domain)` into 1D raw `float` / `int 0`. |
| **R2. Decoupled Objective & Epistemic Blindness** *(목적 함수 분리)* | **61.3%** (1,002) | **Generator:** Optimizes syntax & `returncode == 0` instead of physical truth (`except: pass`, `.fillna(0)`, `sys.exit(0)`). |
| **R3. Stateless Boundary & Implicit Trust** *(상태 비저장 경계 전이)* | **85.1%** (1,390) | **Amplifier:** Passes unverified outputs across stateless `Input → Execution → Output` pipes, promoting them to "verified truth". |

![Root-of-Root Structural Defect Distribution (N = 1,634)](docs/figures/fig2_root_of_root_pareto.png)

### Single Axiom: 4-Tuple Proof Tag $\Pi(y) = \langle U, \Phi, P, D \rangle$

Every boundary output $y$ must carry four deterministic proof tags—**Unit ($U$)**, **Domain ($\Phi$)**, **Provenance ($P$)**, and **DiagnosticClean ($D$)**. If any tag is missing or violated, `Exit Code 0` is invalidated (**Fail-Closed**).

```mermaid
flowchart LR
    IN["Input Boundary<br/>(Prompt / Params)"] -->|"U: Unit & Datum<br/>Phi: Domain & BC"| G12["AST & Input Gates<br/>(Bounds, Dimensions, RHS Provenance)"]
    G12 --> EXEC["Execution Boundary<br/>(Agent / Solver / ETL)"]
    EXEC -->|"D: DiagnosticClean<br/>(Solver Log / Stderr)"| G3["Execution & Invariant Gates<br/>(SolverLog, Carnot, RBM, Nyquist)"]
    G3 -->|"P: Provenance<br/>(No Fallback / Sentinel)"| G4["Output & Provenance Gate<br/>(Fail-Closed + CounterExample)"]
    G4 -- "All 4 Tags Valid" --> SAFE["Verified Output<br/>Pi(y) = <U, Phi, P, D>"]
    G12 & G3 & G4 -- "Tag Missing / Violated" --> REJECT["Block Exit-0<br/>Structured Feedback / Retry"]
```

---

## 3. Empirical Benchmark Scoreboard / 실증 벤치마크 성적표

> **Strict Pairing Policy:** Holdout `seed=9999` was evaluated with **`v0.3.0`** (`ab_eval_v030_holdout.json`) and holdout `seed=7777` with **`v0.3.1`** (`ab_eval_v031_holdout7777.json`). Engine versions and seeds are always paired explicitly.

### 3.1 `physguard` Production Guard (`v0.3.0` / `v0.3.1`) & `v0.4.0` Kernel PoC

| Benchmark Suite | Engine | Recall (Blocked) | Leakage | FPR (Benign) | Latency (Mean / P99) | Artifact |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Real & Literature 39-Case** (`FA`, `A0~D3`, `LIT-01~16`) | `v0.3.1` | **100.00%** (34/34) | 0.00% | **0.00%** (0/5) | < 0.20 ms | `benchmarks/external_lit/` |
| **Unseen Holdout `seed=9999`** (1,000 cases) | **`v0.3.0`** | **95.50%** (764/800) | 4.50% | **0.00%** (0/200, 95% UB ≈1.5%) | 0.1961 / 0.7785 ms | `benchmarks/noise_fuzz/ab_eval_v030_holdout.json` |
| **Unseen Holdout `seed=7777`** (1,000 cases) | **`v0.3.1`** | **94.25%** (754/800; **`STAGE_2` 100.0%**) | 5.75% | **0.00%** (0/200, 95% UB ≈1.5%) | 0.2392 / 1.0398 ms | `benchmarks/noise_fuzz/ab_eval_v031_holdout7777.json` |
| **`v0.4.0` Structural Kernel PoC** *(4 Domains, 2,000 runs)* | `v0.4.0-poc` | **100.00%** (1,000/1,000) | 0.00% | **0.00%** (0/1,000) | **0.04~0.05 ms** | `experiments/v04_kernel_poc.py` |

- **`v0.4.0` Structural Kernel PoC** *(experimental; in `experiments/`, not yet packaged in `src/physguard/`)* directly eliminates R1–R3 by construction via three primitives: `ProofEnvelope` (R1 unit/datum sealing), `ContractCoupledExecutor` (R2 diagnostic stream coupling), and `StatefulProvenanceLedger` (R3 cross-boundary taint tracking) across CAE Thermal/Solver, Finance FX, Data Engineering ETL, and Multi-Agent Timeout domains.

![Silent Failure Recall and Observed FPR by Execution Stage](docs/figures/fig1_detection_by_stage.png)

![Verification Recall vs Runtime Latency Trade-Off (Log Scale)](docs/figures/fig3_latency_tradeoff.png)

### 3.2 Cross-Model Deterministic Gate Verification (`seed=202612`, 400 cases)

| Model | Cond 0 (No-Guard) | Cond 1 (AST-Only) | Cond 2 (Harness + `physguard v0.3.1`) | FPR | Self-Generated Pipelines (`n=6`, qualitative only) |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Gemini 4 Hydrogen (Medium)** | 0.00% | 34.67% | **100.00%** (300/300) | **0.00%** | 5/6 clean pass (trap inputs untested) |
| **Gemini 4 Carbon (Medium)** | 0.00% | 34.67% | **100.00%** (300/300) | **0.00%** | 6/6 clean pass (trap inputs untested) |
| **Claude Opus 5.5 (Medium)** | 0.00% | 34.67% | **100.00%** (300/300) | **0.00%** | 6/6 clean pass + 6/6 trap fail-closed |

- **Cond 2 demonstrates deterministic gate model-independence** (300/300 identical across all models), **not** model superiority. See Section 5 for Threats to Validity.

---

## 4. 5-Line Quickstart & 8-Line Single-Axiom Harness / 퀵스타트 및 하네스 규칙

### Installation & Full Verification (55 Tests)

```bash
pip install -e ".[dev]"
pytest -v                              # Runs all 55 tests (tests/ + benchmarks/external_lit/)
python experiments/v04_kernel_poc.py   # Reproduces v0.4.0 structural kernel PoC (2,000 runs)
```

### 5-Line Quickstart (`@physics_guard` Actual API)

```python
from physguard import BoundRule, carnot_cop_limit, physics_guard

@physics_guard(bounds=[BoundRule.absolute_temperature("T_cold_K")], invariants=[carnot_cop_limit("cop", "T_cold_K", "T_hot_K")])
def propose_cooling(T_cold_K: float, T_hot_K: float, cop: float, physics_feedback: str | None = None) -> dict:
    return {"T_cold_K": T_cold_K, "T_hot_K": T_hot_K, "cop": cop}  # Blocks T<=0 K or COP > Carnot limit
```

*(Domain presets `build_fea_guard()`, `build_thermo_guard()`, and `build_phm_guard()` are also available under `physguard.presets`.)*

### 8-Line Single-Axiom Harness Rules (`Proof-Tag Enforcement`)

1. **단일 공리 (Single Axiom):** 실행 경계(`Input`/`Execution`/`Output`)에서 4대 증명 태그(`Unit`, `Domain`, `Provenance`, `DiagnosticClean`) 중 하나라도 결손되면 `Exit Code 0`을 무효화하고 실패-폐쇄(Fail-Closed)한다.
2. **단위·기준점 보존 (`Unit`):** 원시 `float` 혼합 연산(`kW+W`, `mm+m`) 및 비절대 온도 거듭제곱(`degC**4`)을 금지하고, 대입 시 우변 전파 단위(RHS Provenance)를 변수명 접미사보다 우선한다.
3. **정의역·경계조건 선검증 (`Domain`):** 입력 경계에서 `NaN`/`Inf`, 음의 절대온도, 필수 BC(`constrained_dofs`/`bcs`), 물리 한계(Carnot, Pinch, Nyquist, RBM)를 먼저 검증한다.
4. **예외 삼키기 금지 (`Provenance`):** `except: pass`, 기본값 반환(`0.0`), 변수 경유 가짜 `status="OK"` 폴백을 금지하고 명시적 예외 전파 또는 `is_fallback=True, needs_human=True, confidence=0.0`만 허용한다.
5. **침묵 센티널 대체 금지 (`Provenance`):** `dict.get(k, <numeric>)` 및 `.fillna(0)`을 금지하고 결측 시 `KeyError` 또는 `None`/`NaN`을 명시 전파한다.
6. **제어흐름 단락 금지 (`Provenance`):** `sys.exit(0)`, `os._exit(0)`, `raise SystemExit(0)`, 항진 어서션(`assert True`)을 차단한다.
7. **진단 스트림 정규화 감사 (`DiagnosticClean`):** `returncode == 0`만으로 성공 판정하지 않고, 공백·개행 정규화 후 솔버 로그의 `ignored`, `clamped`, `overridden`, `zero/negative pivot`, `non-convergent` 경고를 차단한다.
8. **검증 완료 기준 (Completion Gate):** 모든 출력은 `from physguard import physics_guard` 후 `@physics_guard(...)` 데코레이터(`physguard v0.3.1` 게이트) 통과(FPR `0.00%`, 평균 지연 `< 2.0 ms`) 없이는 완료(`Done`)로 승인하지 않는다.

---

## 5. Limitations & Threats to Validity / 한계 및 타당성 위협

We explicitly document the methodological limitations of our current evaluation (`docs/final_project_audit.md` §3):

1. **Cross-Model Session Contamination (세션 오염):** In the `n=6` self-generated pipeline audit, Hydrogen, Carbon, and Claude ran sequentially in the same conversation session; later models could observe earlier code and Hydrogen `pipe_1`'s failure cause. Thus `6/6` is **not** evidence of clean-room independent generalization.
2. **Asymmetric Audit Intensity (비대칭 검사 강도):** Hydrogen and Carbon were checked on benign inputs only, whereas Claude was additionally tested on 6 trap inputs. Therefore, **no cross-model robustness ranking can be claimed**.
3. **Small Sample Size (`n=6`):** With 6 pipelines per model, `5/6` vs `6/6` is not statistically significant (exact binomial 95% CIs overlap widely: `[35.9%, 99.6%]` vs `[54.1%, 100%]`).
4. **Synthetic Holdout Share (합성 데이터 비중):** 1,600 of the 1,634 silent failure cases (97.9%) are generated via perturbation suites; R1–R3 percentages reflect the perturbation generator's distribution (in the 34 real/literature subset, shares are R1 55.9%, R2 52.9%, R3 64.7%). Root-cause attribution is rule-based without multi-rater $\kappa$.
5. **Version–Seed Coupling & FPR Upper Bound:** `seed=9999` (95.50%) was measured on `v0.3.0` and `seed=7777` (94.25%) on `v0.3.1` (Wilson 95% CIs overlap). Observing `0/200` false positives implies a Rule-of-Three 95% upper bound of **≈1.5%**, not mathematical zero.
6. **Experimental PoC Scope:** `v0.4.0` (`experiments/v04_kernel_poc.py`, `0.04~0.05 ms` on a single local Windows machine) is a standalone proof-of-concept and is not yet integrated into the `src/physguard/` package.

---

## Documentation & Audit Trail / 문서 색인

- **Zenodo Preprint & Artifact Archive (DOI):** [https://doi.org/10.5281/zenodo.25079708](https://doi.org/10.5281/zenodo.25079708)
- **Final Project Audit:** [docs/final_project_audit.md](docs/final_project_audit.md)
- **Unified Theory:** [docs/unified_theory.md](docs/unified_theory.md)
- **Root-of-Root Analysis:** [docs/root_of_root_analysis.md](docs/root_of_root_analysis.md)
- **Holdout Fuzz Validation & Residuals:** [docs/fuzz_validation_report.md](docs/fuzz_validation_report.md) · [docs/residual_failure_analysis.md](docs/residual_failure_analysis.md)
- **v0.4.0 Structural Kernel Architecture:** [docs/v04_structural_architecture.md](docs/v04_structural_architecture.md)
- **Cross-Model Benchmark Matrix:** [docs/cross_model_benchmark.md](docs/cross_model_benchmark.md)

## License

MIT License.
