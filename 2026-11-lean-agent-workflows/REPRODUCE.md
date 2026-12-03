# Reproducing the Study

Theorem/axiom audits, TLC state counts and traces, fault-injection counts, differential-fuzzing mismatch counts, and pytest/Hypothesis suites in this directory are deterministic; wall-clock build times and microbenchmark latency distributions (`lake build`, TLC runtimes, `latency_benchmark.{json,csv}`) vary with hardware and system load.

## Prerequisites

1. **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/)
2. **Lean 4.36.0** via [`elan`](https://github.com/leanprover/elan) (matching `lean-core/lean-toolchain`)
3. **Java 17+** (for TLA+ TLC model checker; `tla/setup_tla.py` downloads `tla2tools.jar` `v1.7.4` and verifies its SHA-256 checksum automatically)
4. **Git line endings on `PREREGISTRATION.md`:** Repository root `.gitattributes` sets `PREREGISTRATION.md -text` so LF line endings and the frozen SHA-256 (`7424F7B965D7D75301984DC93A89131E07728EAB99EADBF5C6B29D665C840579`) are preserved on Windows.

## Step-by-Step Verification

From inside `2026-11-lean-agent-workflows/` (set `CUDA_VISIBLE_DEVICES=-1` if running on a GPU workstation where Torch/other tools might otherwise probe CUDA):

### 1. Install Python Dependencies

```bash
uv sync
```

### 2. Verify Main-Study Lean 4 Theorems and Axioms (Zero `sorry`, Zero Custom Axioms)

```bash
cd lean-core
lake clean && lake build
lake env lean LeanCore/VerifyAxioms.lean
cd ..
```

Expected: `lake clean && lake build` exits `0` compiling `workflow-checker`, and `VerifyAxioms.lean` prints only standard Lean axioms (`propext`, `Classical.choice`, `Quot.sound`) across all 14 main-study theorems.

### 3. Run Main-Study TLA+ / TLC Concurrency Model Checks

```bash
uv run python tla/run_tlc.py
```

Expected:
- `TaskLeaseBuggy` violates `SafetyInvariant` at depth `5` (`16` generated / `16` distinct states, `Init -> Claim -> ExpireLease -> Claim -> ZombieMerge`).
- `TaskLeaseFixed` passes `SafetyInvariant` and `EventuallyDone` with `0` errors and `0` deadlocks (`581` generated states, `220` distinct states, depth `11`).
- Writes `results/tla_results.json`.

### 4. Run Full Main-Study Benchmark, Fault-Injection, and Differential-Fuzzing Pipeline

```bash
uv run python python/experiments/run_all.py --trials 500 --fuzz-steps 10000 --latency-n 1000 --oneshot-n 20
```

Runs clean `lake build`, checks axioms, runs `F1`–`F12` fault injection (`500` trials per runtime cell), measures `10,000`-step differential fuzzing (including domain-specific `relevant_steps` denominators and excluded-path divergence probes), evaluates real deterministic `Hypothesis` falsifiers for `B1`–`B5`, benchmarks transition latency (`N=1,000` / `N=20` oneshot) with two-sided Mann-Whitney U (`u_stat`, `p`, `rank_biserial_r`), and collects scoped `main_study` vs. `exploratory` LOC in `results/loc_footprint.csv`.

Writes `results/fault_matrix.{json,csv}`, `results/differential_fuzzing.json`, `results/seeded_bugs_matrix.{json,csv}`, `results/latency_benchmark.{json,csv}`, `results/lean_verification.json`, `results/loc_footprint.csv`, `results/preregistration_sha256.txt`, and `results/summary.json`.

### 5. Run Exploratory NASA-TRIZ Extension Checks (Not Pre-Registered)

```bash
cd lean-core
lake build LeanCore.NasaTriz
lake env lean LeanCore/VerifyNasaTriz.lean
cd ..
uv run python tla/run_tlc_extensions.py
uv run python python/experiments/verify_nasa_triz.py
```

Expected:
- `VerifyNasaTriz.lean` audits all `28` exploratory NASA-TRIZ theorems/examples (`18` universal step/trace invariants, `4` definitional identities & model-boundary witnesses, `6` worked examples) with `0` `sorry` and standard axioms only.
- `run_tlc_extensions.py` verifies `CanaryQuarantine` (`210` generated / `161` distinct states, depth `14`, `0` errors, `0` deadlocks), writing `results/tla_extensions_results.json`.
- `verify_nasa_triz.py` orchestrates all three exploratory tiers and writes `results/nasa_triz_verification.json` (`all_passed: true`).

### 6. Run Both Pytest + Hypothesis Test Suites

```bash
uv run pytest python/tests/test_stateful_hypothesis.py python/tests/test_nasa_triz_proofs.py -v
```

Expected: `34 passed` (`16` main-study tests + `18` exploratory NASA-TRIZ tests).

### 7. Regenerate Figures

```bash
uv run python python/experiments/make_figures.py
```

Writes `images/fault-catch-heatmap.png`, `images/seeded-bugs-and-domains.png`, and `images/overhead-vs-assurance.png`.
