# Pre-Registration: Where Does a Lean 4 Verified Core Earn Its Keep?

**Study Date:** 2026-11-30  
**Status:** Frozen before implementation of experimental arms and before running any benchmark or fault-injection trial.

---

## 1. Research Questions

- **RQ1 (Feasibility & Runtime Connection):** Can a compiled, Mathlib-free Lean 4 transition core operate end-to-end both as a persistent JSON-RPC runtime checker (Option 1) and as a differential testing oracle over randomized action traces (Option 3) against a Python+SQLite controller, with zero `sorry` and zero custom axioms?
- **RQ2 (Domain Differentiation):** Across four distinct engineering domains, where does a Lean 4 core prevent defects that simpler baselines miss, where do simpler tools (Guarded Python+SQLite+Hypothesis, or TLA+/TLC) equal or outperform Lean 4, and which failure classes escape *every* formal core because they sit outside the Trusted Computing Base (TCB)?

---

## 2. Four Experimental Domains

1. **Domain 1 — Sequential Delivery Governance:** Task lifecycle (`create -> specify -> approve_spec -> claim -> implement -> test -> review -> merge -> release`, plus `revise`, `cancel`, `block`, `reclaim`), enforcing single active owner, WIP limit, exact content-hash binding of approvals and test evidence, no self-approval or self-escalation, dependency readiness, append-only audit logging, and release provenance.
2. **Domain 2 — Unbounded Transitive DAG Invalidation & Policy Composition:** Arbitrary-depth artifact dependency DAGs where a revision at an upstream node must invalidate the exact transitive closure of downstream approvals/checks (`invalidate_sound`, `invalidate_complete`), combined with multi-rule authorization (`Permit`/`Forbid`) where explicit `Forbid` (including indirect co-author conflict of interest) must override any number of `Permit` rules regardless of rule order (`forbid_trumps_permit`).
3. **Domain 3 — Concurrent Multi-Worker Lease Expiry & Crash Recovery:** Multiple workers claiming tasks with expiring leases, worker stalls ("zombie worker" holding a stale lease), crash/restart around external side effects (outbox + idempotency key), and atomic Compare-And-Swap (CAS) fencing tokens.
4. **Domain 4 — TRIZ-Guided Analysis Pipeline:** Stage-gated workflow (`intake -> functional -> root_cause -> contradiction -> matrix -> solutions -> validation`), versioned 39x39 contradiction-matrix lookup, backward revision invalidation, explicit `checked` vs `open` constraint partitioning, and semantic parameter-mapping fidelity.

---

## 3. Four Experimental Arms

- **Arm 0 (`Unchecked`):** Naive instruction-following controller without DB constraints, hash invalidation, fencing tokens, or runtime policy guards.
- **Arm 1 (`Guarded Python+SQLite+Hypothesis`):** Deterministic Python controller backed by SQLite (`PRAGMA foreign_keys = ON`, `BEGIN IMMEDIATE` WAL transactions, `UNIQUE` active-owner constraint, `CHECK (approver != author)`, append-only audit `BEFORE UPDATE/DELETE` triggers, monotonic fencing token + CAS `WHERE version = ?`, transactional outbox, transitive BFS closure, SHA-256 pinned matrix lookup), verified with a `Hypothesis RuleBasedStateMachine`.
- **Arm 2 (`Lean 4 Verified Core`):** Mathlib-free Lean 4.36.0 project (`0 sorry`, only standard axioms `[propext, Classical.choice, Quot.sound]` verified by `#print axioms`), evaluated in:
  - **Arm 2A-Locked:** Persistent `workflow-checker` JSON-RPC daemon invoked *inside* SQLite `BEGIN IMMEDIATE` transactions.
  - **Arm 2A-Unlocked (Anti-Pattern Control):** Same verified Lean 4 daemon invoked *before* acquiring the SQLite write lock (testing TOCTOU vulnerability despite formal proofs).
  - **Arm 2B (Differential Oracle):** Compiled Lean 4 oracle cross-checked against Python controllers across `10,000` randomized actions/DAGs/policies.
- **Arm 3 (`TLA+ / TLC`):** Exhaustive explicit-state model checking via `tla2tools.jar` on Domain 3 (`TaskLeaseBuggy.tla` without fencing tokens vs `TaskLeaseFixed.tla` with monotonic fencing tokens and weak fairness).

---

## 4. Pre-Registered Evaluations & Metrics

### 4.1 12 Adversarial Fault Classes (`N = 500` trials per fault class per arm where stochastic/trace-driven, or exhaustive deterministic verification)
- **Domain 1:**
  - `F1_duplicate_claim`: Two actors attempt to claim the same task.
  - `F2_wip_overflow`: Active implementations exceed configured `wip_limit`.
  - `F3_self_approval_or_escalation`: Author attempts to approve own change or grant own reviewer capability.
  - `F4_stale_hash_after_revision`: Artifact is revised after test/review approval; merge attempted with stale approval.
- **Domain 2:**
  - `F5_transitive_dag_invalidation`: Multi-hop (`depth >= 3`) upstream spec revision followed by downstream merge attempt on an unmodified leaf check.
  - `F6_forbid_precedence_conflict`: `Permit` rule appears before `Forbid` (co-author / conflicted reviewer) rule.
- **Domain 3:**
  - `F7_zombie_lease_toctou`: Worker A's lease expires while stalled; Worker B reclaims and advances; Worker A attempts late merge (tests fencing tokens AND Arm 2A-Locked vs Arm 2A-Unlocked).
  - `F8_crash_mid_transition`: Simulated crash between transition execution and persistence commit (tests transactional outbox + idempotency).
- **Domain 4:**
  - `F9_triz_stage_skip_or_stale_matrix`: Attempt solution synthesis with unapproved root cause or stale solution after contradiction revision.
  - `F10_triz_table_tamper`: Attempt lookup against mismatched/corrupted matrix version.
- **Out-of-TCB Semantic Boundary (Expected 0% caught by formal workflow cores alone):**
  - `F11_tautological_tests`: Test runner reports `passed=True` on an assertion-free / mocked test suite while Lean/SQLite sees `tests_passed=True`.
  - `F12_semantic_parameter_swap`: Problem mapper swaps `(improving_id, worsening_id)` before deterministic TRIZ matrix lookup, producing a valid lookup for the wrong contradiction.

### 4.2 Five Realistic Seeded Implementation Bugs (Diagnostic Power Test)
We evaluate whether (i) unit tests, (ii) `Hypothesis RuleBasedStateMachine`, (iii) Lean 4 differential oracle (`10,000` traces), and (iv) `TLA+/TLC` catch five planted controller bugs:
1. `B1_shallow_1hop_invalidation` (Domain 2): Controller invalidates only 1-hop dependents instead of transitive closure.
2. `B2_permit_first_eval` (Domain 2): Policy evaluator returns on first `Permit` instead of scanning all `Forbid` rules.
3. `B3_wip_reclaim_leak` (Domain 1): Lease expiry reclaim fails to decrement/recheck active WIP counter.
4. `B4_missing_fencing_token` (Domain 3): Sequential checks pass, but merge omits fencing token check under concurrent reclaim.
5. `B5_tautological_evidence_trust` (Out-of-TCB): Controller trusts unverified `tests_passed=True` flag without running sandboxed checks.

### 4.3 Overhead & Statistical Reporting
- **Latency (`N = 1,000` transitions):** p50, p95, p99 wall-clock milliseconds comparing Python+SQLite alone, Lean 4 persistent IPC daemon, and per-call Lean CLI invocation (`lean` subprocess anti-pattern, `N = 20` warmup/trials due to process spawn cost).
- **Engineering footprint:** Exact non-blank/non-comment LOC per component (Lean spec, Lean proofs, Lean IPC glue, Python SQLite controller, Hypothesis suite, TLA+ specs) and `lake build` wall time.
- **Statistics:** Exact violation/catch proportions with Wilson 95% confidence intervals, two-sided Fisher's exact tests (`scipy.stats.fisher_exact`) for arm comparisons, and Mann-Whitney U (`scipy.stats.mannwhitneyu`) for latency distributions. All artifacts are written to `results/`.

---

## 5. Pre-Registered Falsification Criteria

1. If Lean 4 (`Arm 2A-Locked`) shows **no** statistically significant improvement over `Arm 1 (Guarded Python+SQLite+Hypothesis)` on sequential Domain 1 and Domain 4 fault classes (`F1`–`F4`, `F9`–`F10`), we conclude Lean 4 adds zero runtime safety benefit over guarded SQLite in sequential governance.
2. If `Arm 2A-Unlocked` fails `F7_zombie_lease_toctou` despite verified Lean proofs, we conclude runtime lock/fencing discipline dominates formal sequential proof for TOCTOU races.
3. If `B1` (`shallow_1hop_invalidation`) and `B2` (`permit_first_eval`) are caught by Lean 4 differential fuzzing / `Hypothesis` while `B4` is caught only by `TLA+` + concurrent fault injection and `B5`/`F11`/`F12` escape *every* formal arm, we conclude formal methods are strictly domain-partitioned rather than a universal workflow silver bullet.
