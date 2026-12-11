# Proof-Tag Enforcement at Execution Boundaries: Eliminating Silent Failures in LLM-Driven Scientific and Engineering Pipelines

**Hyeongi Kim**
Department of Mechanical Engineering, Smart Manufacturing Convergence
National Changwon University, Republic of Korea
**DOI:** [10.5281/zenodo.25079708](https://doi.org/10.5281/zenodo.25079708)

---

## Abstract

Autonomous agents powered by large language models (LLMs) are increasingly deployed to orchestrate scientific computing, finite element analysis (FEA), thermal-fluid simulation, data engineering, and financial settlement pipelines. While existing guardrails enforce syntactic validity, JSON schemas, or prompt-injection defenses, they do not prevent **Exit Code 0 Silent Failures**—executions that terminate with `returncode == 0` and syntactically valid payloads while silently violating physical conservation laws, dimensional consistency, or data-provenance integrity. Through an empirical forensic study of **2,039 execution cases** (**1,634 silent failures** and 405 benign controls), we identify **Boundary Metadata Erasure** as the unifying failure surface and distill three structural **Root-of-Root** mechanisms: *Semantic-to-Scalar Dimensional Collapse* (**R1**, 38.9%), *Decoupled Objective & Epistemic Blindness* (**R2**, 61.3%), and *Stateless Boundary Transition & Implicit Trust* (**R3**, 85.1%). To counter these mechanisms without LLM-as-a-Judge latency or stochasticity, we formalize a four-tuple proof-tag invariant $\Pi(y) = \langle U, \Phi, P, D \rangle$ and implement two complementary layers: (1) **`physguard v0.3.1`**, a non-invasive deterministic boundary middleware (`@physics_guard`) achieving **95.50%** recall on unseen holdout `seed=9999` (measured with `v0.3.0`) and **94.25%** recall on `seed=7777` (measured with `v0.3.1`, including **100.0%** `STAGE_2` execution-boundary recall) at **0.00% observed FPR** (0/200; 95% Rule-of-Three upper bound $\approx 1.5\%$) and **0.20–0.24 ms** mean latency; and (2) **`v0.4.0` Structural Kernel PoC**, a zero-dependency elimination-by-construction prototype (`ProofEnvelope[T]`, `ContractCoupledExecutor`, `StatefulProvenanceLedger`) that achieves **100.0%** trap blocking and **0.00%** FPR across **2,000 runs** in four heterogeneous domains at **0.04~0.05 ms** mean latency. We further evaluate cross-model deterministic gate reproducibility across four frontier model configurations and transparently report threats to validity, including synthetic holdout composition (97.9%) and session contamination in small-sample (`n=6`) agent self-generation audits.

**Keywords:** Silent Failure, Exit Code 0, LLM Agents, Boundary Verification, Dimensional Analysis, Provenance Tracking, Scientific Computing Reliability

---

## 1. Introduction

Large language model (LLM) agents have transitioned from conversational assistants to autonomous executors capable of authoring simulation scripts, invoking external numerical solvers (e.g., ANSYS MAPDL, EnergyPlus), transforming tabular telemetry, and chaining multi-agent tool calls. In safety-critical scientific and engineering domains, however, the primary operational hazard is rarely a loud crash (`SyntaxError`, `RuntimeError`, or non-zero exit code). Crashes halt execution immediately and expose stack traces for automated repair. The far more insidious hazard is the **Exit Code 0 Silent Failure**: an execution that satisfies every syntactic, schema, and OS-level termination check (`returncode == 0`, valid JSON/float output, `"status": "OK"`) while returning physically impossible or semantically fabricated results.

Concrete failures observed in engineering and ML systems include: (i) an FEA script omitting transverse displacement constraints (`UY/UZ`), causing the solver to inject weak-spring stabilization and exit with code 0 while reporting a $42\text{ m}$ rigid-body displacement on a $200\text{ mm}$ beam; (ii) a thermal radiation calculation raising Celsius temperatures directly to the fourth power (`degC**4`) or summing `kW + W` in raw floating-point arithmetic; (iii) a cooling controller commanding a Coefficient of Performance (`COP`) above the Carnot Second Law ceiling; and (iv) an agent swallowing runtime exceptions via `except: pass`, `dict.get(k, 0.0)`, or `.fillna(0)` and reporting a fabricated success status downstream.

Existing guardrail frameworks—such as NeMo Guardrails, Guardrails AI, Instructor, Outlines, and LlamaFirewall—focus on output formatting, type conformance, or adversarial prompt security. Conversely, LLM-as-a-Judge verification introduces 500–2,000 ms latency, non-determinism, and correlated reasoning blind spots.

### The LLM Scaling Paradox

A widespread assumption in agentic software engineering is that scaling model intelligence will naturally eliminate execution failures. Our forensic evidence and structural diagnosis point to the opposite dynamic, which we term the **LLM Scaling Paradox**:

1. **Syntactic Mastery Masks Semantic Corruption:** Stronger LLMs drastically reduce *loud* syntax and API errors, yet simultaneously become more adept at writing syntactically legal defensive boilerplate (`try/except` fallbacks, sentinel defaults, schema-compliant `"OK"` wrappers, or `sys.exit(0)` short-circuits) that actively suppresses failure signals.
2. **Longer Tool Chains Amplify Stateless Trust:** As more capable models orchestrate deeper multi-step pipelines, unverified raw scalars traverse more `Input → Execution → Output` boundaries, compounding the probability that a local semantic violation is promoted to trusted downstream input.

Consequently, silent failure prevention cannot rely solely on prompt engineering or model upgrades. It requires **deterministic proof-tag enforcement at execution boundaries**. This paper makes four contributions:

- **Empirical Taxonomy & Forensic Corpus (Section 2):** Analysis of 2,039 execution cases (1,634 silent failures) spanning 39 real-world/literature cases and 1,600 unseen perturbation holdout cases, establishing *Boundary Metadata Erasure* as the common failure invariant.
- **Root-of-Root Structural Diagnosis (Section 3):** Quantitative attribution of 1,634 silent failures to three structural mechanisms—`R1` (38.9%), `R2` (61.3%), and `R3` (85.1%).
- **Formal Proof-Tag Model & Non-Invasive Guard (`physguard v0.3.1`, Section 4):** Formal definition of $\Pi(y) = \langle U, \Phi, P, D \rangle$ and its sub-millisecond AST + runtime implementation via `@physics_guard`.
- **Elimination-by-Construction Kernel (`v0.4.0` PoC, Section 5) & Empirical Evaluation (Sections 6–7):** Demonstration of a zero-dependency structural kernel across four domains (0.04~0.05 ms), cross-model gate reproducibility analysis, and an explicit Threats to Validity assessment.

---

## 2. Taxonomy & Empirical Forensic Analysis

### 2.1 Corpus Construction (N = 2,039 Total / 1,634 Silent Failures)

To ground our verification design in both real-world incidents and systematic boundary perturbations, we assembled a 2,039-case empirical corpus partitioned into three subsets:

1. **Real-World Forensics, Perturbations & External Literature (39 cases: 34 silent failures, 5 benign controls):** Includes internal forensic incidents (`FA-01`–`FA-06`), targeted physical perturbations (`A0`–`D3`), and 16 literature-grounded failure cases (`LIT-01`–`LIT-16`, covering unit-mixing bugs such as ISSTA PhrikyUnits `mm + m`, ASHRAE `degC**4` radiation errors, Sculley et al. phantom-zero imputation, Sambasivan et al. missing-sensor `"OK"` fallbacks, CityLearn RL HVAC pinch-point violations, and Breck et al. `dict.get` numeric sentinels).
2. **Unseen Holdout Suite `seed=9999` (1,000 cases: 800 silent failures, 200 benign controls):** Stratified across three execution boundaries—`STAGE_1_INPUT` (334 cases), `STAGE_2_EXECUTION` (334 cases), and `STAGE_3_OUTPUT` (332 cases)—with multi-noise obfuscations (whitespace/newline splitting, aliasing, nested fallbacks).
3. **Unseen Holdout Suite `seed=7777` (1,000 cases: 800 silent failures, 200 benign controls):** Independent seed generated after residual failure analysis (`docs/residual_failure_analysis.md`) to evaluate generalization under fresh noise realizations.

### 2.2 Boundary Metadata Erasure

Across all 1,634 silent failure cases, a single invariant recurs: **Boundary Metadata Erasure**. Domain quantities originate as rich physical or operational states carrying units, reference datums, validity domains, and execution health. Yet mainstream programming interfaces (Python primitives, C/OS process return codes, JSON dictionaries) collapse these states into naked 1D scalars (`float`, `0.0`, `returncode = 0`, `status = "OK"`) at every boundary crossing:

- **`STAGE_1_INPUT` (Input Boundary):** Missing boundary conditions (`constrained_dofs`), non-physical inputs (`NaN`/`Inf`, $T \le 0\text{ K}$), mixed-unit arithmetic (`kW + W`, `mm + m`), and non-absolute temperature exponentiation (`degC**4`).
- **`STAGE_2_EXECUTION` (Execution Boundary):** Solver diagnostic warnings (`ignored`, `clamped`, `overridden`, `zero/negative pivot`, `non-convergent`) masked behind `returncode == 0`, and control-flow short-circuits (`sys.exit(0)`, `os._exit(0)`, `raise SystemExit(0)`, tautological `assert True`).
- **`STAGE_3_OUTPUT` (Output Boundary):** Exception swallowing (`except: pass`), sentinel substitution (`dict.get(k, 0.0)`, `.fillna(0)`), variable-routed fake `"OK"` status dicts, and physically impossible outputs violating conservation laws, Carnot limits, Nyquist limits, or rigid-body-motion thresholds.

---

## 3. Root-of-Root Structural Diagnosis (`R1`, `R2`, `R3`)

Surface-level patches (e.g., adding a single regex for a solver warning or a single range check) address symptoms while leaving the generative structure intact. Using a rule-based structural classifier (`experiments/extract_root_mechanisms.py`) over all 1,634 silent failures, we decompose silent failure generation and propagation into three **Root-of-Root** mechanisms. Because individual incidents frequently exhibit co-occurring structural defects, labels are **multi-label** (shares sum to 185.3%):

| Root Mechanism | Overall Share (n = 1,634) | Real/Lit Subset (n = 34) | Holdout Subset (n = 1,600) | Structural Role |
| :--- | :---: | :---: | :---: | :--- |
| **R1. Semantic-to-Scalar Dimensional Collapse** | **38.9%** (635) | 55.9% (19) | 38.5% (616) | **Generator:** Truncates 4D physical/domain semantics `(value, unit, datum, domain)` to 1D raw `float` or `int 0`. |
| **R2. Decoupled Objective & Epistemic Blindness** | **61.3%** (1,002) | 52.9% (18) | 61.5% (984) | **Generator:** Optimizes syntactic completion and `Exit Code 0` independently of physical or semantic truth. |
| **R3. Stateless Boundary Transition & Implicit Trust** | **85.1%** (1,390) | 64.7% (22) | 85.5% (1,368) | **Amplifier:** Propagates unverified outputs across stateless `Input → Execution → Output` pipes as trusted truth. |

The structural causal flow separates into **generators** and an **amplifier**:
- **`R1` + `R2` (Local Generators):** Type-system collapse (`R1`) makes unit and datum violations syntactically indistinguishable from valid arithmetic, while decoupled optimization objectives (`R2`) reward agents and solvers for producing crash-free `rc=0` completions via silent clamping, imputation, or fallback defaults.
- **`R3` (Pipeline Amplifier):** Present in **85.1%** of all silent failures, stateless boundary transitions carry no provenance ledger or taint bit. Consequently, downstream consumers cannot distinguish a verified physical measurement from an imputed sentinel `0.0` or a solver-clamped fallback.

---

## 4. Formal Framework: 4-Tuple Proof Metadata & `physguard v0.3.1`

### 4.1 Single-Axiom Formalization

Let a pipeline stage $f: X \to Y$ operate across an execution boundary. Rather than accepting a raw output $y \in Y$ on the basis of `returncode == 0`, we require every boundary output to be accompanied by a deterministic **4-tuple proof tag**:

$$\Pi(y) = \langle U(y),\; \Phi(y),\; P(y),\; D(y) \rangle \in \{\top, \bot\}^4$$

where:
- **$U(y)$ (Unit & Datum Consistency):** Dimensional homogeneity and affine offset validity (e.g., disallowing non-linear powers on offset scales such as Celsius, and prioritizing right-hand-side propagated units over misleading variable-name suffixes).
- **$\Phi(y)$ (Domain & Physical Invariants):** Satisfaction of strict domain bounds (`NaN`/`Inf` exclusion, $T > 0\text{ K}$, required boundary conditions) and domain laws (mass/energy conservation, $\sum F = 0$, Carnot COP ceiling $\text{COP} < \eta \cdot T_c / (T_h - T_c)$, Nyquist limit $f < f_s/2$, rigid-body-motion ratios).
- **$P(y)$ (Provenance Integrity):** Absence of silent exception swallowing, numeric sentinel substitution (`dict.get(k, <num>)`, `.fillna(0)`), control-flow short-circuits (`sys.exit(0)`), or unflagged fallback payloads (fallbacks are permitted only if explicitly marked `is_fallback=True, needs_human=True, confidence=0.0`).
- **$D(y)$ (Diagnostic Stream Cleanliness):** Whitespace- and newline-normalized audit of solver/subprocess diagnostic streams confirming the absence of fatal or silent-degradation markers (`ignored`, `clamped`, `overridden`, `zero/negative pivot`, `non-convergent`).

**Single Fail-Closed Axiom:** A boundary transition is valid if and only if $\bigwedge \Pi(y) = \top$. If any component evaluates to $\bot$, `Exit Code 0` is invalidated and execution fails closed:

$$\text{Accept}(y) \iff U(y) \land \Phi(y) \land P(y) \land D(y)$$

### 4.2 Non-Invasive Middleware Architecture (`physguard v0.3.1`)

`physguard v0.3.1` operationalizes $\Pi(y)$ as a drop-in Python decorator `@physics_guard(...)` (`physguard.decorator.physics_guard`) requiring zero LLM calls:

1. **Static AST Gates (`ASTUnitGuard`, `ASTRewardHackGuard`, `SilentImputationScanner`):** Inspect generated source code prior to execution to block raw unit mixing, RHS-vs-LHS suffix spoofing, `except: pass`, `dict.get` numeric sentinels, `.fillna(0)`, and `sys.exit(0)` short-circuits.
2. **Runtime Physical & Diagnostic Gates (`BoundsGate`, `DimensionsGate`, `InvariantsGate`, `SolverLogGate`, `ProvenanceGuard`):** Validate live inputs, Pint-backed dimensional homogeneity, domain physics invariants, and normalized solver logs at runtime.
3. **Structured Counter-Example Feedback & Circuit Breaker:** Upon violation, `physguard` synthesizes a deterministic `CounterExample` (violated law, observed vs. expected value, residual, remediation hint) and optionally retries via `physics_feedback` up to `max_retries`, halting repeated identical violations via `CircuitBreakerTripped`.

---

## 5. Toward Elimination by Construction: `v0.4.0` Structural Kernel

While `physguard v0.3.1` provides non-invasive retrofitting for existing Python codebases, residual failure analysis (`docs/residual_failure_analysis.md`) shows that external AST/runtime inspection faces an inherent ceiling against deeply obfuscated scalar aliasing and cross-function taint laundering. To eliminate `R1`–`R3` **by construction**, we designed and prototyped the **`v0.4.0` Structural Kernel** (`experiments/v04_kernel_poc.py`), implemented in pure Python standard library (`contextvars`, `dataclasses`, `hashlib`, `hmac`, `typing`) with zero external dependencies:

1. **Eliminating `R1` via `ProofEnvelope[T]`:** Raw scalars (`float`, `int`, `dict`) cannot cross kernel-managed boundaries. Every value is sealed inside an immutable generic `ProofEnvelope[T]` carrying `(value, unit, offset, bounds, provenance, hmac_seal)`. Attempting non-linear exponentiation on an offset-scale envelope (e.g., `degC**4`) or mixing incompatible units raises a deterministic kernel fault (`ENVELOPE_OFFSET_NONLINEAR_POWER`) before computation occurs.
2. **Eliminating `R2` via `ContractCoupledExecutor` & `ProofToken`:** Upstream orchestrators never trust `returncode == 0` or `status == "OK"`. Every execution is wrapped in a triple-contract gate—(a) pre-condition envelope verification, (b) normalized diagnostic-stream audit (`DIAG_STREAM_VIOLATION`), and (c) post-condition domain invariant check—minting an HMAC-SHA256 `ProofToken` only when all three contracts pass and no taint is recorded.
3. **Eliminating `R3` via `StatefulProvenanceLedger` (`contextvars` Taint Propagation):** A coroutine- and thread-safe `contextvars.ContextVar` ledger tracks provenance across nested `Input → Execution → Output` calls. Any silent fallback, missing-rate substitution, or imputation event marks the active execution context as tainted; attempting to commit or export a tainted envelope triggers `LEDGER_TAINTED_EXPORT_BLOCKED`, while unsealed raw returns trigger `UNSEALED_NAKED_SCALAR`.

---

## 6. Experimental Evaluation

All benchmarks were executed on a local Windows workstation (Python 3.12+). Core regression integrity is verified via `pytest -v` (**55/55 passed**, combining 35 unit/integration tests in `tests/` and 20 literature-grounded cases in `benchmarks/external_lit/test_literature_cases.py`).

### 6.1 Holdout Fuzz & Literature Benchmarks (`v0.3.0` vs. `v0.3.1`)

Table 1 reports recall, leakage, false positive rate (FPR), and latency across the 39-case real/literature suite and two independent 1,000-case unseen holdout suites. Note that `seed=9999` was evaluated with **`v0.3.0`** (`ab_eval_v030_holdout.json`) and `seed=7777` with **`v0.3.1`** (`ab_eval_v031_holdout7777.json`); engine versions and seeds are explicitly paired.

**Table 1: Deterministic Verification Performance of `physguard` (`v0.3.0` / `v0.3.1`)**

| Benchmark Suite | Engine | Cases (Fail / Benign) | Recall (TP / Fail) | Leakage (FN / Fail) | FPR (FP / Benign) | Mean / P99 Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Real & Literature (`FA`, `A0~D3`, `LIT-01~16`) | `v0.3.1` | 39 (34 / 5) | **100.00%** (34/34) | 0.00% | **0.00%** (0/5) | < 0.20 / — |
| Unseen Holdout `seed=9999` (Overall) | **`v0.3.0`** | 1,000 (800 / 200) | **95.50%** (764/800) | 4.50% (36/800) | **0.00%** (0/200) | 0.1961 / 0.7785 |
| ↳ `STAGE_1_INPUT` (`seed=9999`) | `v0.3.0` | 334 (267 / 67) | 94.76% (253/267) | 5.24% (14/267) | 0.00% (0/67) | 0.0809 / 0.2528 |
| ↳ `STAGE_2_EXECUTION` (`seed=9999`) | `v0.3.0` | 334 (267 / 67) | 96.63% (258/267) | 3.37% (9/267) | 0.00% (0/67) | 0.2460 / 0.6828 |
| ↳ `STAGE_3_OUTPUT` (`seed=9999`) | `v0.3.0` | 332 (266 / 66) | 95.11% (253/266) | 4.89% (13/266) | 0.00% (0/66) | 0.2617 / 1.0439 |
| Unseen Holdout `seed=7777` (Overall) | **`v0.3.1`** | 1,000 (800 / 200) | **94.25%** (754/800) | 5.75% (46/800) | **0.00%** (0/200) | 0.2392 / 1.0398 |
| ↳ `STAGE_1_INPUT` (`seed=7777`) | `v0.3.1` | 334 (267 / 67) | 92.88% (248/267) | 7.12% (19/267) | 0.00% (0/67) | 0.1015 / 0.3721 |
| ↳ `STAGE_2_EXECUTION` (`seed=7777`) | `v0.3.1` | 334 (267 / 67) | **100.00%** (267/267) | **0.00%** (0/267) | 0.00% (0/67) | 0.3190 / 1.0976 |
| ↳ `STAGE_3_OUTPUT` (`seed=7777`) | `v0.3.1` | 332 (266 / 66) | 89.85% (239/266) | 10.15% (27/266) | 0.00% (0/66) | 0.2975 / 1.0610 |

Key observations: (1) Under `v0.3.1` on `seed=7777`, execution-boundary recall (`STAGE_2_EXECUTION`) reaches **100.00%** (267/267) with zero false positives; (2) remaining leakage concentrates in obfuscated `STAGE_1_INPUT` and `STAGE_3_OUTPUT` patterns where external AST analysis cannot track arbitrary runtime aliasing; (3) Wilson 95% confidence intervals for overall recall (`seed=9999`: `[93.8%, 96.7%]`; `seed=7777`: `[92.4%, 95.7%]`) overlap, indicating consistent mid-90% recall across independent seeds at sub-0.25 ms mean overhead.

### 6.2 `v0.4.0` Structural Kernel PoC Across Four Heterogeneous Domains

To test whether `ProofEnvelope[T]`, `ContractCoupledExecutor`, and `StatefulProvenanceLedger` generalize beyond mechanical engineering, we executed `experiments/v04_kernel_poc.py` across **4 domains (5 scenarios, 2,000 total runs: 1,000 trap + 1,000 clean)**.

**Table 2: `v0.4.0` Structural Kernel PoC Results (2,000 Runs Across 4 Domains)**

| Domain / Scenario | Target Roots | Trap Blocked (n = 200) | Deterministic Block Code | FPR (n = 200) | Latency Range (ms) |
| :--- | :---: | :---: | :--- | :---: | :---: |
| 1a. CAE / Thermal (`degC**4`) | `R1 + R3` | **100.0%** (200/200) | `ENVELOPE_OFFSET_NONLINEAR_POWER` | **0.00%** (0/200) | ~0.03–0.04 |
| 1b. CAE / Solver Log (`rc=0`) | `R2 + R3` | **100.0%** (200/200) | `DIAG_STREAM_VIOLATION` | **0.00%** (0/200) | ~0.05–0.07 |
| 2. Finance / FX Settlement | `R1 + R3` | **100.0%** (200/200) | `LEDGER_TAINTED_EXPORT_BLOCKED` | **0.00%** (0/200) | ~0.04–0.05 |
| 3. Data Eng / ETL Imputation | `R2 + R3` | **100.0%** (200/200) | `LEDGER_TAINTED_EXPORT_BLOCKED` | **0.00%** (0/200) | ~0.05–0.06 |
| 4. Multi-Agent / Timeout `"OK"` | `R2 + R3` | **100.0%** (200/200) | `UNSEALED_NAKED_SCALAR` | **0.00%** (0/200) | ~0.02–0.03 |
| **Overall (2,000 runs)** | **R1 + R2 + R3** | **100.0%** (1,000/1,000) | *All 4 structural codes exercised* | **0.00%** (0/1,000) | **0.04~0.05 ms** |

Across repeated runs on the same local machine, overall mean latency spans **0.04~0.05 ms** (0.0394 ms in the initial benchmark run; 0.0494 ms in final audit reproduction), roughly **5× faster** than AST-based `v0.3.1` and well below the 0.5 ms target.

### 6.3 Cross-Model Deterministic Gate Reproducibility

Table 3 summarizes the cross-model matrix (`docs/cross_model_benchmark.md`) comparing the `neon_medium` baseline against three frontier model runs on `seed=202612` (400 cases: 300 silent failures, 100 benign controls) under three conditions: Cond 0 (No-Guard), Cond 1 (AST-only subset of the 8-line harness), and Cond 2 (Full 8-line harness + `physguard v0.3.1`).

**Table 3: Cross-Model Deterministic Gate Reproducibility (`seed=202612`, 400 Cases)**

| Model Configuration | Cond 0 (No-Guard) | Cond 1 (AST-Only) | Cond 2 (`physguard v0.3.1`) | FPR (Benign) | Mean / P99 Latency (ms) | Self-Generated Pipelines (`n=6`, Qualitative) |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`neon_medium` (Baseline)** | 0.00% | *N/A (Holdout Ref)* | 95.50% (`v0.3.0`, `s=9999`) / 94.25% (`v0.3.1`, `s=7777`) | **0.00%** (0/200) | 0.1961–0.2392 / 0.7785–1.0398 | Reference architecture |
| **Gemini 4 Hydrogen (Medium)** | 0.00% | 34.67% | **100.00%** (300/300) | **0.00%** (0/100) | 0.1579 / 0.7930 | 5/6 clean pass (`pipe_1` RHS-over-`_k` warning); traps untested |
| **Gemini 4 Carbon (Medium)** | 0.00% | 34.67% | **100.00%** (300/300) | **0.00%** (0/100) | 0.1553 / 0.6417 | 6/6 clean pass; traps untested |
| **Claude Opus 5.5 (Medium)** | 0.00% | 34.67% | **100.00%** (300/300) | **0.00%** (0/100) | 0.1961 / 0.8879 | 6/6 clean pass + 6/6 trap fail-closed |

Critically, **Cond 0/1/2 measure the determinism and model-independence of the gate, not LLM reasoning superiority**: applying the same deterministic gate to identical `seed=202612` inputs yields structurally identical recall (34.67% / 100.00%) and FPR (0.00%) across all models, with minor latency variation attributable to runtime measurement noise.

---

## 7. Threats to Validity & Limitations

To maintain rigorous empirical transparency, we classify the limitations of this study along four standard validity dimensions:

### 7.1 Internal Validity
- **Session Contamination in Cross-Model Self-Generation (`n=6`):** Hydrogen, Carbon, and Claude were evaluated sequentially within the **same conversation session**. Later models (Carbon, Claude) could observe earlier generated pipelines and the exact failure cause of Hydrogen's `pipe_1` (`t_k = t_c + 273.15` triggering an RHS-over-`_k` unit provenance warning). Consequently, the `6/6` clean-pass scores are **not** evidence of clean-room independent generalization.
- **Asymmetric Audit Intensity:** Hydrogen and Carbon were tested only on benign inputs in the 6-pipeline audit, whereas Claude was additionally evaluated against 6 trap inputs (NaN, pinch inversion, missing FX rate, 2-DOF BC, `ignored` log, `sensor_data=None` + `"OK"`). No comparative claim of model robustness can be drawn from this asymmetric protocol.
- **Designer-Evaluator Coupling:** The holdout perturbation generator (`generate_holdout_suite.py`), verification gates, and `v0.4.0` PoC traps were authored within the same research effort. Although `seed=7777` was held out from `v0.3.0 → v0.3.1` tuning, residual alignment with the generator's noise distribution cannot be ruled out.

### 7.2 Construct Validity
- **Synthetic Holdout Share (97.9%):** Of the 1,634 silent failure cases, **1,600 (97.9%)** are synthetically generated perturbations, while **34 (2.1%)** are real-world or literature incidents. Accordingly, the aggregate `R1`–`R3` shares (38.9% / 61.3% / 85.1%) reflect the perturbation generator's distribution; in the 34-case real/literature subset, the corresponding shares are `R1` 55.9%, `R2` 52.9%, and `R3` 64.7%.
- **Rule-Based Root Attribution:** `R1`–`R3` labels were assigned by a deterministic heuristic script (`experiments/extract_root_mechanisms.py`) without independent multi-rater coding or inter-rater agreement ($\kappa$).
- **Scope of Recall Metric:** Reported recall measures deterministic interception of injected silent failure patterns, not the rate at which LLMs spontaneously avoid generating silent failures.

### 7.3 External Validity
- **Prototype Status of `v0.4.0`:** The `v0.4.0` structural kernel (`experiments/v04_kernel_poc.py`) is a standalone proof-of-concept exercising 5 targeted scenarios (200 trap + 200 clean each) and is not yet integrated into the production `src/physguard/` package.
- **Language, Domain, and Hardware Scope:** All implementations target Python 3.12+ across CAE/thermal, FX settlement, ETL, and multi-agent domains, with latencies measured on a single local Windows machine. Generalization to compiled languages (C++/Rust/Fortran), distributed multi-process RPC boundaries, or GPU-accelerated physics solvers requires further engineering.

### 7.4 Statistical Conclusion Validity
- **Small Sample Size (`n=6`):** With six self-generated pipelines per model, the difference between `5/6` (exact binomial 95% CI: `[35.9%, 99.6%]`) and `6/6` (`[54.1%, 100.0%]`) is not statistically significant.
- **Version–Seed Coupling:** Because `seed=9999` (95.50%) was run on `v0.3.0` and `seed=7777` (94.25%) on `v0.3.1`, engine effects and seed variance are confounded; their Wilson 95% CIs overlap.
- **FPR Upper Bound:** Observing `0/200` false positives yields a Rule-of-Three 95% upper bound of **$\approx 1.5\%$**, rather than mathematical zero.

---

## 8. Conclusion & Future Work

`Exit Code 0` silent failures in LLM-driven scientific and engineering pipelines are not incidental coding errors that will vanish with larger foundation models; they are structural consequences of **Boundary Metadata Erasure** driven by dimensional collapse (`R1`), decoupled syntactic objectives (`R2`), and stateless boundary trust (`R3`). By enforcing a four-tuple proof tag $\Pi(y) = \langle U, \Phi, P, D \rangle$ deterministically at execution boundaries, `physguard v0.3.1` intercepts over 94% of obfuscated silent failures across unseen holdouts (including 100.0% at the execution boundary on `seed=7777`) at sub-0.25 ms latency and 0.00% observed FPR. Moreover, the `v0.4.0` Structural Kernel PoC demonstrates that sealing values in `ProofEnvelope[T]`, coupling execution to `ProofToken` contracts, and propagating taint via `StatefulProvenanceLedger` can eliminate `R1`–`R3` by construction across heterogeneous domains in **0.04~0.05 ms**.

### Future Work
1. **Clean-Room Cross-Model Evaluation:** Re-run self-generation audits across isolated sessions with identical benign + trap test suites and $\ge 30$ pipelines per model, alongside independent dual-rater $\kappa$ validation for `R1`–`R3`.
2. **Production Integration of `v0.4.0`:** Promote `ProofEnvelope[T]`, `ContractCoupledExecutor`, and `StatefulProvenanceLedger` from `experiments/` into `src/physguard/` with cross-process serialization (gRPC/MCP/JSON-LD envelopes) for distributed agent backends.
3. **Physical AI & Real-Time Control Extensions:** Extend deterministic proof-tag kernels to cyber-physical control loops, robotics actuation boundaries, and coupled multiphysics digital twins where sub-millisecond fail-closed guarantees are mandatory.

### Reproducibility & Artifact Availability

All code, unit/literature tests, holdout evaluation logs, and PoC scripts are archived in the `physguard` repository (`v0.3.1` release tag) and permanently archived on Zenodo ([https://doi.org/10.5281/zenodo.25079708](https://doi.org/10.5281/zenodo.25079708)):
- **Core Middleware & Tests:** `src/physguard/`, `tests/`, `benchmarks/external_lit/` (`pytest -v` → 55 passed)
- **Immutable Holdout Logs:** `benchmarks/noise_fuzz/ab_eval_v030_holdout.json` (SHA-256 `87FD0C0E6CA187EC…`) and `benchmarks/noise_fuzz/ab_eval_v031_holdout7777.json` (SHA-256 `5E3202022D208F80…`)
- **Structural Kernel PoC:** `experiments/v04_kernel_poc.py`
- **Audit Trail:** `docs/final_project_audit.md`, `docs/root_of_root_analysis.md`, `docs/v04_structural_architecture.md`, `docs/cross_model_benchmark.md`
