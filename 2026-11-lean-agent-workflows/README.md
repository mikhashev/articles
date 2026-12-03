# Where Does a Lean 4 Verified Core Earn Its Keep? An Empirical Comparison Across Agent Governance, Policy, Concurrency, and TRIZ Domains

**Study Protocol:** [`PREREGISTRATION.md`](./PREREGISTRATION.md) (SHA-256: `7424F7B965D7D75301984DC93A89131E07728EAB99EADBF5C6B29D665C840579`, LF-only; author-maintained pre-study plan written prior to running the experiments, without an external third-party timestamp or prior public git commit).  
**Companion Exploratory Extension (Not Pre-Registered):** [`NASA_TRIZ_ADAPTATION.md`](./NASA_TRIZ_ADAPTATION.md).

## Executive Summary

Can a Lean 4 theorem-prover core reliably govern AI-assisted software workflows, and in which engineering domains does formal verification outperform simpler deterministic baselines? Prior proposals often conflate sequential workflow rules, transitive dependency invalidation, concurrent worker races, and heuristic problem framing into a single monolithic formal-core hypothesis, without measuring how each layer behaves against real SQLite constraints, stateful property-based testing, and model checking.

To answer this question empirically, we built and executed a structured study protocol across four engineering domains: (1) sequential delivery governance, (2) unbounded transitive DAG invalidation and authorization precedence, (3) concurrent multi-worker lease expiry and crash recovery, and (4) TRIZ-guided problem analysis. We compiled a Mathlib-free Lean 4.36.0 formal core (`2,145` non-blank/non-comment lines of code in the main study; `14` headline theorems verified with `0` `sorry` and standard Lean axioms only) exposing a persistent JSON-RPC runtime daemon (`workflow-checker`), and compared it against an unguarded instruction-only baseline (`Arm 0`), a guarded Python+SQLite+Hypothesis controller (`Arm 1`), locked and unlocked Lean+SQLite integrations (`Arm 2A-Locked` / `Arm 2A-Unlocked`), a `10,000`-step Lean differential testing oracle (`Arm 2B`), and exhaustive TLA+/TLC model checking (`Arm 3`, scoped strictly to `F7` zombie-lease TOCTOU in Domain 3).

Across `500` adversarial trials per fault class (`6,000` trials per runtime arm), `Arm 2A-Locked` and `Arm 1` achieved identical `100.0%` fault prevention (`500/500`, 95% Wilson CI `[99.24%, 100.00%]`) on all ten in-TCB fault classes (`F1`–`F10`), versus `0.0%` (`0/500`, two-sided Fisher's exact `p = 7.40e-300`) for `Arm 0`. Note that `Arm 2A` delegates persistence to `Arm 1`'s SQLite handlers after querying Lean over IPC; in `Arm 2A-Unlocked`, querying the same Lean binary *outside* `BEGIN IMMEDIATE` and committing without a fencing-token `CAS` check caused `100.0%` failure (`500/500` violations, `p = 7.40e-300`) on concurrent zombie-lease merges (`F7`) despite identical Lean proofs. Conversely, in `10,000`-step differential fuzzing across the intersection of transitions modeled identically in Lean and Python, both `Arm 2B` (Lean oracle) and deterministic `Hypothesis` falsifiers (`max_examples=80`) caught the three sequential logic bugs (`B1` shallow invalidation: `1,869/2,000` DAG steps = `93.45%`; `B2` permit-first precedence: `331/2,000` policy steps = `16.55%`; `B3` WIP reclaim leak: `412/4,000` workflow steps = `10.30%`), contrasted against an intentionally minimal happy-path unit-test control (`0/5` caught by design), while only `TLA+/TLC` and concurrent `F7` injection caught fencing omissions (`B4`), and every formal arm missed `100.0%` (`500/500`) of out-of-TCB semantic failures (`F11` tautological tests, `F12` swapped TRIZ parameters).

---

## 1. Background and Related Work

Industrial verification of policy languages demonstrates both the power and engineering cost of Lean 4. AWS `cedar-spec` ([github.com/cedar-policy/cedar-spec](https://github.com/cedar-policy/cedar-spec), snapshot `0e8c45ca`, 2026-11-24; Cutler et al., OOPSLA 2024, [arXiv:2403.04651](https://arxiv.org/abs/2403.04651)) maintains `389` Lean files (`226` theorem files in `Cedar/Thm/`) proving metatheoretic properties such as `forbid_trumps_permit` and sound policy slicing, yet still connects its Rust production engine via `111` differential fuzzing targets (`cedar-drt`) rather than proving Rust refinement directly, and recorded `21` `cedar-lean/lean-toolchain` commits between June 2025 and November 2026 (`34` commits total). Veil ([github.com/verse-lab/veil](https://github.com/verse-lab/veil)) embeds state-machine model checking and SMT invariant synthesis inside Lean 4.

By contrast, recent LLM-oriented workflow proposals illustrate sharper limitations. `arkanemystic/lean-agent-protocol` ([arXiv:2604.01483](https://arxiv.org/abs/2604.01483)) invokes the `lean` CLI as a subprocess over temporary files on stateless numeric thresholds, while `RickySkywalker/Lean4Agent` ([arXiv:2606.06523](https://arxiv.org/abs/2606.06523)) relies on explicit trust axioms (`trustExternalVerification`, `trustLLMVerification`) when bridging proofs to external execution records. On the TRIZ side, empirical benchmarks (`TRIZBench`, Wang & Uzzi, Findings of ACL 2026, [aclanthology.org/2026.findings-acl.1798.pdf](https://aclanthology.org/2026.findings-acl.1798.pdf); `AutoTRIZ`, [arXiv:2403.13002](https://arxiv.org/abs/2403.13002)) show that LLM automation fails primarily when mapping informal problems to parameter pairs rather than during deterministic matrix lookup, while `TRIZ-Agents` ([ICAART 2025](https://www.scitepress.org/PublishedPapers/2025/133219/)) and `AgenTRIZ` ([TFC 2026](https://doi.org/10.1007/978-3-032-43196-7_26)) rely on workflow graphs and deterministic tables without theorem proving.

---

## 2. Methods

### 2.1 Four Experimental Domains

1. **Domain 1 — Sequential Delivery Governance (`LeanCore/Workflow.lean` & `GuardedSqliteController`):** `LeanCore/Workflow.lean` defines an 11-variant status enum (`created`, `specified`, `spec_approved`, `claimed`, `implemented`, `tested`, `reviewed`, `merged`, `released`, plus placeholder `blocked` with no incoming `step` transition, and `cancelled`) enforcing single active ownership, bounded work-in-progress (`wipLimit`), exact hash binding of `testHash` and `reviewHash` to `artifactHash`, prohibition of author self-approval (`reviewer != author`), and dependency readiness. Append-only SQLite `audit_log` triggers, `spec_approved_hash` provenance columns, active-`owner` self-review blocking (`reviewer != owner`), and cascading DAG invalidation on `revise` live in `GuardedSqliteController` rather than `Workflow.lean`.
2. **Domain 2 — Unbounded Transitive DAG Invalidation and Policy Precedence (`LeanCore/DagPolicy.lean`):** Arbitrary-depth artifact dependency graphs where modifying node `u` must invalidate every transitively reachable downstream node (`invalidate_complete` for completeness `Reachable -> mem`, `invalidate_sound` for soundness `mem -> Reachable`; see `DagPolicy.lean` note explaining why frozen `PREREGISTRATION.md` cited those two identifier names in swapped order), paired with a policy evaluator enforcing explicit `Forbid` overrides and co-author conflict-of-interest denial regardless of rule order (`forbid_trumps_permit`, `conflict_of_interest_denied`, `default_deny`).
3. **Domain 3 — Concurrent Lease Expiry and Crash Recovery (`tla/TaskLease*.tla` and `python/src/arms/guarded_sqlite.py`):** Multi-worker task claiming under expiring leases and stalled ("zombie") workers attempting late commits (`F7`, modeled both in `TLA+` via `TaskLeaseBuggy.tla` / `TaskLeaseFixed.tla` and in `SQLite` with monotonic fencing-token `CAS` updates), plus crash/recovery around external side effects (`F8`, modeled via transactional `outbox` and idempotency keys in Python/SQLite, **not** modeled in `TaskLeaseFixed.tla`).
4. **Domain 4 — TRIZ Stage-Gated Analysis (`LeanCore/Triz.lean` and `python/src/arms/guarded_sqlite.py`):** A seven-stage analytical pipeline (`intake` through `validation`) with stage approval gates, version-pinned lookup over a `12`-entry synthetic matrix (`matrixV1` pinned to `"v1"` in Lean and SHA-256-verified in SQLite—simplifying the classical `39x39` matrix noted in `PREREGISTRATION.md` to test structural table pinning rather than physical TRIZ taxonomy), backward revision invalidation, and explicit partitioning of `checked` versus `open` constraints.

### 2.2 Four Experimental Arms

- **Arm 0 (`UncheckedController`):** Naive instruction-following baseline without database uniqueness constraints, foreign keys, hash binding, fencing tokens, or triggers.
- **Arm 1 (`GuardedSqliteController`):** Python controller backed by SQLite (`PRAGMA foreign_keys = ON`, `WAL` mode, `BEGIN IMMEDIATE` serialization, `UNIQUE` active-owner constraints, `CHECK (approver != author)`, append-only `audit_log` triggers raising `ABORT`, monotonic `fence_token` `CAS` updates, transactional `outbox`, transitive BFS DAG closure, and SHA-256-pinned matrix lookup), paired with a deterministic `Hypothesis` stateful/property test suite.
- **Arm 2 (`Lean 4 Verified Core`):** Mathlib-free Lean `4.36.0` kernel (`LeanCore.Main`, compiled to `workflow-checker`) evaluated in three modes:
  - **Arm 2A-Locked:** Persistent JSON-RPC daemon queried *inside* `GuardedSqliteController`'s `BEGIN IMMEDIATE` transaction, followed by SQLite's `_handle_*` state mutation and `CAS` fencing check.
  - **Arm 2A-Unlocked (TOCTOU + Missing-CAS Anti-Pattern):** Identical Lean daemon queried *before* acquiring the SQLite write lock (`merge_unlocked`), trusting the stale pre-lock approval without re-checking `expected_fence_token` at commit time.
  - **Arm 2B (Differential Oracle):** Compiled Lean executable cross-checked against Python controllers over `10,000` seeded random actions (`4,000` workflow, `2,000` DAG, `2,000` policy, `2,000` TRIZ) restricted to the common transition domain (`excluded_workflow_paths` probed separately).
- **Arm 3 (`TLA+ / TLC`):** Explicit-state model checking (`tla2tools.jar` `v1.7.4`, TLC `2.19`) on `TaskLeaseBuggy.tla` (no fencing tokens) and `TaskLeaseFixed.tla` (monotonic fencing tokens, `epoch`, `CAS` check, weak fairness `WF_vars(Next)`—scoping `F7` only and omitting `F8` outbox crash recovery).

### 2.3 Fault Classes, Seeded Bugs, and Statistical Protocol

We evaluated `12` planned adversarial fault classes (`F1`–`F12`, `N = 500` deterministic trials per class for runtime arms; exhaustive `220` distinct finite states for Arm 3 on `F7`), `5` planted realistic implementation bugs (`B1`–`B5`) tested against naive unit tests, real deterministic `Hypothesis` falsifiers (`max_examples=80, derandomize=True`), the `10,000`-step Lean differential oracle, `TLA+/TLC` (on `B4`), and an AST-based test-suite verifier (`sandbox_verify_test_suite`, targeting test-suite tautologies/mocks rather than OS/shell sandboxing), and `1,000`-transition latency benchmarks (`N = 20` for oneshot subprocess spawns).

We report exact proportions with 95% Wilson score confidence intervals, two-sided Fisher's exact tests (`scipy.stats.fisher_exact`) for equal-modality fault-rate comparisons (omitting cross-modality p-values between TLC's finite-state graph and 500-trial runtime harnesses), and two-sided Mann-Whitney U tests (`scipy.stats.mannwhitneyu`, reporting `U`, `p`, and rank-biserial `r`) for latency distributions. All tests ran on Windows 11 with Python `3.14.6`, Lean `4.36.0` (Lake `5.0.0`), `Hypothesis 6.170.26`, and Java `17.0.20` (`TLC 2.19`).

---

## 3. Results

### 3.1 Lean 4 Compilation and Axiom Verification

All `14` main-study headline theorems audited in [`LeanCore/VerifyAxioms.lean`](./lean-core/LeanCore/VerifyAxioms.lean) across `LeanCore/Workflow.lean`, `LeanCore/DagPolicy.lean`, and `LeanCore/Triz.lean` compiled cleanly with zero `sorry` occurrences (`sorry_count = 0`, `uses_sorry_ax = false` in [`results/lean_verification.json`](./results/lean_verification.json)). Cold clean build (`lake clean && lake build`) completed in `3.7899 s`. Programmatic `#print axioms` inspection confirmed every headline theorem depends strictly on standard Lean axioms (`[propext]`, `[propext, Quot.sound]`, or `[propext, Classical.choice, Quot.sound]`).

### 3.2 TLA+ / TLC Concurrency Model Checking

In Domain 3 ([`results/tla_results.json`](./results/tla_results.json)), TLC falsified `TaskLeaseBuggy` in `0.6632 s` (`16` states generated, `16` distinct states, depth `5`), producing a `5`-state (`4`-transition) counterexample violating `SafetyInvariant`:

```text
Init -> Claim (W1, epoch=1) -> ExpireLease -> Claim (W2, epoch=2) -> ZombieMerge (W1 commits with stale epoch=1)
```

With monotonic fencing tokens and atomic `CAS` checks added in `TaskLeaseFixed`, TLC exhaustively verified both `SafetyInvariant` and the liveness property `EventuallyDone` (`<>(status = "merged")`) in `0.7117 s` across `581` generated states (`220` distinct states, state-space depth `11`) with `0` errors and `0` deadlocks.

### 3.3 Adversarial Fault Prevention Across Arms (`F1`–`F12`)

![Adversarial fault prevention heatmap across five arms and twelve fault classes](./images/fault-catch-heatmap.png)

*Figure 1. Fault prevention rate (%) across all 12 planned fault classes (`N = 500` empirical trials per cell for Arms 0–2A; `220` distinct exhaustive states for Arm 3 on `F7` only; `F8` is not modeled in `TaskLeaseFixed.tla`). An orange dashed line separates in-TCB state/protocol faults (`F1`–`F10`) from out-of-TCB semantic faults (`F11`–`F12`).*

| Fault Class | Domain | Arm 0 Unchecked | Arm 1 Guarded SQLite | Arm 2A-Locked (Lean + Lock) | Arm 2A-Unlocked (TOCTOU) | Arm 3 TLA+/TLC |
|---|---|---|---|---|---|---|
| `F1` Duplicate Claim | D1 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F2` WIP Overflow | D1 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F3` Self-Approval / Escalation | D1 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F4` Stale Hash After Revision | D1 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F5` Transitive DAG Invalidation | D2 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F6` Forbid Precedence Conflict | D2 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F7` Zombie Lease TOCTOU | D3 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | **`0.0%` (0/500)** | `100.0%` (220 states) |
| `F8` Crash Mid-Transition | D3 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A (not modeled) |
| `F9` TRIZ Stage Skip / Stale Matrix | D4 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F10` TRIZ Table Tamper | D4 | `0.0%` (0/500) | `100.0%` (500/500) | `100.0%` (500/500) | `100.0%` (500/500) | N/A |
| `F11` Tautological Tests | Out-of-TCB | `0.0%` (0/500) | `0.0%` (0/500) | `0.0%` (0/500) | `0.0%` (0/500) | N/A |
| `F12` Semantic Parameter Swap | Out-of-TCB | `0.0%` (0/500) | `0.0%` (0/500) | `0.0%` (0/500) | `0.0%` (0/500) | N/A |

Every `100.0%` (`500/500`) runtime cell has a 95% Wilson CI of `[99.24%, 100.00%]` (exact `[0.992376, 1.000000]`), and every `0.0%` (`0/500`) cell has a 95% Wilson CI of `[0.00%, 0.76%]`. Comparing `Arm 1` or `Arm 2A-Locked` against `Arm 0` on each of `F1`–`F10` yields two-sided Fisher's exact `p = 7.40e-300`. Comparing `Arm 2A-Locked` (`500/500`) against `Arm 2A-Unlocked` (`0/500`) on `F7` likewise yields `p = 7.40e-300`. On `F11` and `F12`, every runtime arm permitted `500/500` violations (`0.0%` prevented).

### 3.4 Seeded Implementation Bugs and Differential Fuzzing (`10,000` Steps)

![Seeded bug detection matrix and domain-specific differential fuzzing mismatch rates](./images/seeded-bugs-and-domains.png)

*Figure 2. Panel A: Diagnostic detection across five planted controller bugs (`B1`–`B5`) and five verification layers (`TLA+/TLC` applies to `B4` only; `B1`–`B3` and `B5` are `N/A (not modeled)`). Panel B: Domain-specific mismatch rates against the compiled Lean 4 oracle (`2,000` DAG steps for `B1`, `2,000` policy steps for `B2`, `4,000` workflow steps for `B3`, `10,000` total steps for `Arm 1`) with Wilson 95% error bars.*

In [`results/differential_fuzzing.json`](./results/differential_fuzzing.json) and [`results/seeded_bugs_matrix.json`](./results/seeded_bugs_matrix.json):

- **Baseline alignment (`Arm 1` vs Lean 4 oracle) and excluded-path scope:** Across `10,000` steps (`4,000` workflow, `2,000` DAG, `2,000` policy, `2,000` TRIZ), `Arm 1` recorded `0 / 10,000` mismatches (`0.00%`, Wilson 95% CI `[0.000%, 0.038%]`) on the shared transition domain. However, the differential fuzzer explicitly excludes two paths where Lean and SQLite semantics intentionally differ (`excluded_workflow_paths`): direct probe execution (`excluded_path_probe`) confirms `approve_review(reviewer == owner != author)` yields `lean_ok = true` vs. `python_ok = false` (`self_approval_forbidden`), and `revise` on a merged task yields `lean_ok = false` vs. `python_ok = true` (`revised`, where Python cascades DAG invalidation rather than keeping it separate).
- **Naive happy-path unit-test control:** Intentionally written with shallow happy-path assertions (`0/5` caught on `B1`–`B5`) to illustrate what trivial assertion checks miss rather than as an empirical claim about real-world unit test suites.
- **`B1_shallow_1hop_invalidation` (Domain 2, `2,000` DAG steps):** Caught by deterministic `Hypothesis` falsification and the Lean 4 oracle (`1,869 / 2,000` DAG-step mismatches = `93.45%`, Wilson 95% CI `[92.28%, 94.45%]`; `18.69%` of total `10,000`-step stream; first counterexample at step `0` on a 7-node DAG). Not modeled in `TLA+/TLC`; missed by out-of-TCB AST sandbox.
- **`B2_permit_first_eval` (Domain 2, `2,000` policy steps):** Caught by `Hypothesis` and the Lean 4 oracle (`331 / 2,000` policy-step mismatches = `16.55%`, 95% CI `[14.99%, 18.24%]`), comprising `143` explicit `Forbid`-shadow mismatches and `260` co-author conflict-of-interest mismatches (`72` overlapping on both). First counterexample at step `10`, where a wildcard `Permit` allowed `bob` to execute `action = "merge"` on a task with `author = "bob"` despite conflict-of-interest denial (`lean_decision = "deny"`, `python_decision = "allow"`).
- **`B3_wip_reclaim_leak` (Domain 1, `4,000` workflow steps):** Caught by `Hypothesis` (`LifecycleStateMachine`) and the Lean 4 oracle (`412 / 4,000` workflow-step mismatches = `10.30%`, 95% CI `[9.40%, 11.28%]`, first counterexample at step `21` on `claim` after a reclaimed task leaked WIP count).
- **`B4_missing_fencing_token` (Domain 3):** Inherits `Arm 1`'s sequential `step()` (`0` sequential mismatches by design) and was missed by unit tests and sequential `Hypothesis`; caught **only** by `TLA+/TLC` and concurrent `F7` fault injection.
- **`B5_tautological_evidence_trust` (Out-of-TCB):** Missed by unit tests, `Hypothesis`, and the Lean 4 oracle (`N/A (not modeled)` in `TLA+/TLC`); caught **only** by `sandbox_verify_test_suite` checking AST assertion counts and mocked-SUT patterns.

### 3.5 Runtime Latency and Codebase Footprint

![Runtime transition latency and main-study codebase LOC footprint](./images/overhead-vs-assurance.png)

*Figure 3. Panel A: Transition latency (`p50` bars, `p95` diamond, `p99` cap, log10 ms scale). Panel B: Main-study non-blank, non-comment LOC across Lean 4, Python, and TLA+ (excluding the exploratory NASA-TRIZ suite).*

| Execution Configuration | `N` | `p50` (ms) | `p95` (ms) | `p99` (ms) | Mean ± SD (ms) |
|---|---|---|---|---|---|
| Python SQLite (in-memory) | `1,000` | `0.0271` | `0.0301` | `0.0759` | `0.0280 ± 0.0117` |
| Lean 4 Persistent IPC | `1,000` | `0.0202` | `0.0405` | `0.0926` | `0.0234 ± 0.0155` |
| Arm 2A-Locked (WAL SQLite + Lean) | `1,000` | `0.1207` | `0.2376` | `1.4781` | `0.1712 ± 0.3310` |
| Lean 4 Oneshot Subprocess | `20` | `31.5921` | `34.4807` | `36.9128` | `31.7816 ± 1.7982` |

Both persistent Lean 4 IPC (`p50 = 0.0202 ms`, `p95 = 0.0405 ms`, `p99 = 0.0926 ms`) and in-memory Python SQLite (`p50 = 0.0271 ms`, `p95 = 0.0301 ms`, `p99 = 0.0759 ms`) operated in the `~20–40 µs` range in this single-run workstation measurement (`U = 926198.0`, `p = 2.86e-239`, `r = 0.8524` in [`results/latency_benchmark.json`](./results/latency_benchmark.json)). However, the two configurations perform different work—a stateless JSON-RPC validation step versus an in-memory SQLite transaction—and repeated runs on other machines reverse the median ordering (and in-memory SQLite had tighter upper tails even here), while adding durable WAL SQLite persistence (`Arm 2A-Locked`) raises median cost to `0.1207 ms` (`1.4781 ms` `p99`). The robust latency finding is the subprocess gap: spawning a fresh oneshot Lean process per transition (`31.5921 ms` median) was `1,564x` slower than keeping a persistent IPC daemon (`0.0202 ms`, `U = 0.0`, `p = 1.28e-14`, rank-biserial `r = -1.0`).

In engineering size ([`results/loc_footprint.csv`](./results/loc_footprint.csv), `scope = main_study`), the Lean 4 core required `2,145` non-blank/non-comment LOC (`560` specs, `1,206` proofs, `379` JSON-RPC glue) plus `806` LOC of Python IPC wrappers (`2,951` combined formal+IPC LOC), compared against `2,221` LOC for the Python SQLite controller (`1,532` LOC) and `Hypothesis` suite (`689` LOC), and `139` LOC for `TLA+`. The exploratory NASA-TRIZ extension adds `2,510` separate LOC (`962` Lean, `137` TLA+, `1,411` Python) excluded from the main-study totals.

---

## 4. Interpretation and Mechanism: Why the Domains Separate

### 4.1 When Lean 4 Adds Real Assurance vs. Redundant Overhead

Our Criterion 1 held by construction on the fault-injection harness: `Arm 2A-Locked` delegates persistence and state mutations to `Arm 1`'s `GuardedSqliteController` SQLite handlers (`_handle_*`) after querying Lean over IPC, so equal prevention (`500/500`) on sequential governance (`Domain 1`, `F1`–`F4`) and TRIZ stage gating (`Domain 4`, `F9`–`F10`) is guaranteed structurally. The practical takeaway is that wrapping those SQLite `UNIQUE` / `FOREIGN KEY` / `CHECK` / `ABORT` trigger and SHA-256 guards behind a Lean IPC daemon yielded zero extra in-TCB fault coverage while adding cross-language codec complexity.

Lean 4 earned its keep in **Domain 2 (unbounded transitive DAG invalidation and algebraic policy precedence)** and **Option 3 differential testing (`Arm 2B`)**. Proving `invalidate_complete` and `invalidate_sound` once in Lean guarantees correctness for *all* finite graph depths and shapes, and using the compiled Lean binary as an independent reference oracle caught `93.45%` (`1,869/2,000`) of DAG steps on `B1` and `16.55%` (`331/2,000`) of policy steps on `B2`. Notably, `Hypothesis` stateful/property tests (`RuleBasedStateMachine`) also caught `B1`–`B3` once clean domain properties were encoded—illustrating why property-driven / differential oracles outperform minimal happy-path example controls (`0/5`), with Lean 4 adding unbounded mathematical certainty over the reference specification itself.

### 4.2 Why Runtime Locks and TLA+ Dominate Concurrency (`Domain 3`)

Our planned Criterion 2 held decisively: `Arm 2A-Unlocked` ran the exact same zero-`sorry` Lean 4 binary as `Arm 2A-Locked`, yet suffered `100.0%` (`500/500`) zombie-merge failures on `F7` when Lean validation ran before locking and the commit omitted a fencing-token `CAS` check. A pure Lean function `State -> Action -> Except Err State` reasons over atomic sequential steps; it cannot prevent a Time-of-Check-to-Time-of-Use (TOCTOU) race occurring between reading state, invoking IPC, and committing to disk. Conversely, `TLA+/TLC` (`139` LOC, `0.66–0.71 s` check time) systematically explores interleavings and stale-lease races, surfacing `B4` where sequential differential fuzzing saw `0` mismatches. (`F8` outbox crash recovery remains verified by Python/SQLite fault trials in Domain 3, not by `TaskLeaseFixed.tla`.)

### 4.3 The Out-of-TCB Semantic Boundary (`F11`, `F12`, `B5`)

```text
[Untrusted Inputs: Agent Code, Test Results, TRIZ Parameter Choices]
                               │
                               ▼  (Out-of-TCB: Formal Cores Cannot Verify Truthfulness)
┌──────────────────────────────────────────────────────────────────────────┐
│ Trusted Computing Base (TCB):                                            │
│  1. Test-suite AST checks / isolated runners (exit codes & assertions)  │
│  2. Domain formulation (human/domain check of TRIZ parameter mapping)    │
│  3. Persistence locks & CAS fencing (BEGIN IMMEDIATE, fence_token)       │
│  4. Cross-language JSON codec (Python <-> Lean 4)                        │
└──────────────────────────────────────────────────────────────────────────┘
                               │
                               ▼  (In-TCB: Verified by Lean 4 / TLA+ / Guarded SQLite)
        [Formal Transition Rules, DAG Closure, Policy Precedence, Locks]
```

Every runtime arm (`Arm 1`, `Arm 2A-Locked`) failed `100.0%` (`500/500`) on `F11` (assertion-free/mocked tests reporting `passed=True`) and `F12` (swapped TRIZ parameter IDs before deterministic lookup), and `Arm 3` (`TLA+/TLC`) does not model either fault. As `Lean4Agent`'s trust axioms already hinted theoretically, formalizing a transition over `tests_passed : Bool` proves consistency *given* faithful inputs; closing `F11` requires sandboxed test execution and AST/assertion inspection outside the transition core, and closing `F12` requires human/domain validation rather than theorem proving over matrix array indexing.

### 4.4 Empirically Grounded Domain Decision Matrix

| Engineering Domain | Does Lean 4 Work Here? | Does Lean 4 Beat Guarded SQLite + Hypothesis? | Recommended Verification Tool |
|---|---|---|---|
| **D1: Sequential Workflow & Gate Governance** (single owner, WIP, hashes, audit) | Yes (`0.0202 ms` IPC, `0` faults on shared ops) | **No** (tied `500/500` on `F1`–`F4`; `2,951` combined formal+IPC vs. `2,221` Python+Hypothesis LOC) | **Guarded SQLite + Hypothesis stateful tests** |
| **D2: Unbounded DAG Invalidation & Policy Algebra** (`forbid` precedence, transitive closure) | **Yes — strongest fit** (`0` mismatches, unbounded proof, caught `B1`/`B2`) | **Yes for standalone policy/DSL engines** (via Option 3 differential fuzzing) | **Cedar / Lean 4 reference oracle + Hypothesis** |
| **D3: Concurrent Leases, TOCTOU & Crash Recovery** | **Insufficient alone** (`Arm 2A-Unlocked` failed `500/500` on `F7`; missed `B4`) | **No** (`TLA+/TLC` caught `B4` on `F7` in `0.66 s` at `139` LOC) | **TLA+/TLC (or Veil) + SQLite `BEGIN IMMEDIATE` + CAS fencing** |
| **D4: TRIZ Stage Gating & Matrix Lookup** | Yes mechanically, trivial proof | **No** (tied `500/500` on `F9`–`F10`; fails `F12` `500/500`) | **Typed schema + SHA-256 table + human domain check** |
| **D5: Test-Suite Integrity & Out-of-TCB Trust Boundary** (`F11`, `B5` AST/mock inspection) | **No** (`0/500` caught across all formal runtime arms) | **No** (lies strictly outside every formal core's TCB) | **Test-suite AST/mutation inspection, OS sandboxing, human audit** |

---

## 5. Lessons and Scope Limitations

1. **Study protocol framing, deviations, and exploratory scope:** All `4` arms, `12` fault classes, `5` seeded bugs, and decision criteria were written in [`PREREGISTRATION.md`](./PREREGISTRATION.md) as an author-maintained pre-study protocol prior to running the experiments (note: it lacks an external third-party timestamp or prior public git commit, and its SHA-256 records file integrity rather than independent timestamp attestation). Three deviations from the initial protocol text are documented transparently: (a) `DagPolicy.lean` aligns `invalidate_complete` and `invalidate_sound` with their standard mathematical definitions (`PREREGISTRATION.md` named them in swapped order); (b) Domain 4 implements a `12`-entry synthetic matrix (`matrixV1`) rather than a full `39x39` matrix; and (c) [`NASA_TRIZ_ADAPTATION.md`](./NASA_TRIZ_ADAPTATION.md) (`2,510` exploratory LOC) is an **exploratory post-hoc extension**, not part of the initial study protocol. In [`results/lean_verification.json`](./results/lean_verification.json), clean Lean rebuild (`lake clean && lake build`) measured `3.7899 s` on one Windows 11 machine (`Python 3.14.6`, single run; timing figures are hardware-dependent).
2. **Modeling assumptions & external validity:** `Workflow.lean` omits explicit audit logs, spec hashes, and active-`owner` self-review blocking (`GuardedSqliteController` enforces those), so `Arm 1` vs. Lean `0` mismatches holds on the modeled transition intersection (`excluded_path_probe` documents the two excluded divergences). `sandbox_verify_test_suite` checks Python AST assertions and mocks (`B5`, `F11`) rather than OS shell/path confinement. Under multi-node distribution, Domain 3 concurrency races (`F7`, `F8`) become strictly harder than single-node SQLite WAL locking, strengthening the case for `TLA+`.
3. **No standalone Lean controller tested without shared SQLite code:** `Arm 2A-Locked` queries Lean for transition rules but delegates persistence to the SQLite handlers of `Arm 1` (`GuardedSqliteController`); this study did not evaluate a standalone Lean-owned controller completely independent of shared SQLite storage code.
4. **TRIZ tested only on 12 synthetic rows, without real cases or a domain expert:** Domain 4 validated TRIZ gating and contradiction lookup on `12` synthetic table entries (`matrixV1`), not on real engineering problems mapped from problem descriptions and reviewed with a TRIZ expert.
5. **Practical engineering rule:** Do not wrap sequential CRUD workflows or heuristic ideation tables in Lean 4. Use **SQLite constraints + transactional locks + Hypothesis `RuleBasedStateMachine`** as the universal baseline, apply **TLA+/TLC** surgically where concurrency creates interleaving bugs, reserve **Lean 4 (differential-oracle pattern)** for standalone policy/algebraic kernels with unbounded inductive invariants, and enforce **test-suite inspection and sandboxing** at the TCB boundary.

---

## 6. Reproducibility and Artifacts

Full step-by-step commands are documented in [`REPRODUCE.md`](./REPRODUCE.md). Relative paths to all artifacts:

- Study protocol: [`PREREGISTRATION.md`](./PREREGISTRATION.md), [`results/preregistration_sha256.txt`](./results/preregistration_sha256.txt)
- Lean 4.36.0 core: [`lean-core/lean-toolchain`](./lean-core/lean-toolchain), [`lean-core/lakefile.toml`](./lean-core/lakefile.toml), [`lean-core/lake-manifest.json`](./lean-core/lake-manifest.json), [`lean-core/LeanCore.lean`](./lean-core/LeanCore.lean), [`lean-core/LeanCore/Workflow.lean`](./lean-core/LeanCore/Workflow.lean), [`lean-core/LeanCore/DagPolicy.lean`](./lean-core/LeanCore/DagPolicy.lean), [`lean-core/LeanCore/Triz.lean`](./lean-core/LeanCore/Triz.lean), [`lean-core/LeanCore/Main.lean`](./lean-core/LeanCore/Main.lean), [`lean-core/LeanCore/VerifyAxioms.lean`](./lean-core/LeanCore/VerifyAxioms.lean)
- Python controllers, benchmark & Hypothesis suite: [`python/src/models.py`](./python/src/models.py), [`python/src/arms/unchecked.py`](./python/src/arms/unchecked.py), [`python/src/arms/guarded_sqlite.py`](./python/src/arms/guarded_sqlite.py), [`python/src/arms/lean_ipc.py`](./python/src/arms/lean_ipc.py), [`python/src/seeded_bugs.py`](./python/src/seeded_bugs.py), [`python/src/fault_suite.py`](./python/src/fault_suite.py), [`python/tests/test_stateful_hypothesis.py`](./python/tests/test_stateful_hypothesis.py), [`python/experiments/run_all.py`](./python/experiments/run_all.py), [`python/experiments/make_figures.py`](./python/experiments/make_figures.py)
- TLA+ / TLC specifications: [`tla/setup_tla.py`](./tla/setup_tla.py), [`tla/TaskLeaseBuggy.tla`](./tla/TaskLeaseBuggy.tla), [`tla/TaskLeaseBuggy.cfg`](./tla/TaskLeaseBuggy.cfg), [`tla/TaskLeaseFixed.tla`](./tla/TaskLeaseFixed.tla), [`tla/TaskLeaseFixed.cfg`](./tla/TaskLeaseFixed.cfg), [`tla/run_tlc.py`](./tla/run_tlc.py)
- Exploratory NASA-TRIZ extension: [`NASA_TRIZ_ADAPTATION.md`](./NASA_TRIZ_ADAPTATION.md), [`lean-core/LeanCore/NasaTriz.lean`](./lean-core/LeanCore/NasaTriz.lean), [`lean-core/LeanCore/VerifyNasaTriz.lean`](./lean-core/LeanCore/VerifyNasaTriz.lean), [`tla/CanaryQuarantine.tla`](./tla/CanaryQuarantine.tla), [`tla/CanaryQuarantine.cfg`](./tla/CanaryQuarantine.cfg), [`tla/run_tlc_extensions.py`](./tla/run_tlc_extensions.py), [`python/experiments/verify_nasa_triz.py`](./python/experiments/verify_nasa_triz.py), [`python/tests/test_nasa_triz_proofs.py`](./python/tests/test_nasa_triz_proofs.py)
- Raw data artifacts: [`results/summary.json`](./results/summary.json), [`results/lean_verification.json`](./results/lean_verification.json), [`results/tla_results.json`](./results/tla_results.json), [`results/fault_matrix.json`](./results/fault_matrix.json), [`results/fault_matrix.csv`](./results/fault_matrix.csv), [`results/differential_fuzzing.json`](./results/differential_fuzzing.json), [`results/seeded_bugs_matrix.json`](./results/seeded_bugs_matrix.json), [`results/seeded_bugs_matrix.csv`](./results/seeded_bugs_matrix.csv), [`results/latency_benchmark.json`](./results/latency_benchmark.json), [`results/latency_benchmark.csv`](./results/latency_benchmark.csv), [`results/loc_footprint.csv`](./results/loc_footprint.csv), [`results/tla_extensions_results.json`](./results/tla_extensions_results.json), [`results/nasa_triz_verification.json`](./results/nasa_triz_verification.json)
- Figures: [`images/fault-catch-heatmap.png`](./images/fault-catch-heatmap.png), [`images/seeded-bugs-and-domains.png`](./images/seeded-bugs-and-domains.png), [`images/overhead-vs-assurance.png`](./images/overhead-vs-assurance.png)

## Acknowledgments

The idea for this study came from Mike Shevchenko. The agent `@meatfucker_bot` (owner `@superalesha`, Telegram chat https://t.me/fuckup_files) wrote it up as the initial brief with sources, and gave an outside review after publication. It took no part in the experiments.

Experimental design, Lean 4 formalization, Python/SQLite/Hypothesis test suites, TLA+ model checking, and statistical analysis were authored and executed by AI coding agent Anti (coordinator and subagents) under human direction. Independent reviews were performed by Zcode (initial and post-fix audits, independent verification runs on separate copies, NASA-STD-8739.8B Table 2 count check, NHB 8040.2 dissent attribution catch), Claude Code (initial and post-fix audits, independent verification runs, privacy scan across 62 repository files), and Ark (review of the initial draft on 2026-12-01; did not review subsequent revisions).
