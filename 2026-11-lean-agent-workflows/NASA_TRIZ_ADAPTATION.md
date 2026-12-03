# Adapting NASA Assurance and Contradiction Patterns to TRIZ for Multi-Agent Software Engineering

> **Status: Exploratory Extension (Not Pre-Registered).** Unlike the [main companion study](./README.md) anchored in [`PREREGISTRATION.md`](./PREREGISTRATION.md), these NASA-derived patterns, the `P1`–`P8` axes, and the verification suite below (`2,510` exploratory LOC) were designed and executed post-hoc and are reported as exploratory hypothesis-generation work subject to forking-path risk.

**Companion to:** [Where Does a Lean 4 Verified Core Earn Its Keep? An Empirical Comparison Across Agent Governance, Policy, Concurrency, and TRIZ Domains](./README.md)

## Executive Summary

Classical TRIZ (Theory of Inventive Problem Solving) emerged from physical-domain patent analysis and encodes 39 engineering parameters—weight, length, stress, temperature, force—grounded in conservation laws and tangible tolerances. When applied naively to AI-agent and multi-agent software development, that physical framing fails on two fronts identified in our [companion empirical benchmark](./README.md):

1. **Pre-formal framing failures (`F12`, `0 / 500` caught by all formal runtime arms):** Misstating which engineering parameters actually trade off before entering a contradiction table renders formal workflow checks moot.
2. **Boundary and independence failures (`F7` TOCTOU races at `0 / 500` when locks and CAS fencing sit outside the Lean core; `F11` tautological or mocked tests at `0 / 500` across all workflow cores):** Formal proofs inside a sequential kernel do not establish concurrency safety, test authenticity, or harness isolation.

Primary-source inspection of Apollo program engineering reports (`SR70-4053`, `NASA TN D-7287`, `LMA790-3-LM`, `NHB 8040.2`) alongside current NASA software and workmanship standards (`NPR 7150.2D`, `NASA-STD-8739.8B`, `NASA-STD-8739.4A`, `NASA-STD-8739.6B`) supplies battle-tested resolutions to those exact failure classes. Across these documents, NASA repeatedly solved the same structural dilemma modern multi-agent coding systems face: **how to extract high development and operational speed from fallible components (humans, subcontractors, auto-code generators, COTS modules, or stochastic LLMs) without allowing unverified state mutations, common-mode blind spots, or interface drift into production.**

This study replaces classical physical TRIZ dimensions with **8 AI-agent engineering parameters (`P1`–`P8`)**, extracts **6 contradiction-resolution patterns** grounded in exact NASA primary-source citations, maps each pattern to our companion study's five domains (`D1`–`D5`) and twelve adversarial fault classes (`F1`–`F12`), defines a cheap falsifier for each pattern, and states explicitly what **does not** transfer from NASA bureaucracy to small-team AI-agent workflows.

---

## 1. Primary-Source Audit Inventory

Every primary-source entry in the audit table below and reference list carries an explicit provenance tag reflecting direct verification status (inline NASA citations in Sections 2–4 trace directly back to these inventoried sources):

- `[read in primary source]` — Full official PDF or specification HTML downloaded and inspected directly.
- `[metadata/landing page]` — Official bibliographic or standards landing page read directly when full text sits behind a session wall.
- `[unavailable]` — Original URL returned HTTP 404 or HTTP 403 session gate (not bypassed); fallback archival mirror or governing baseline noted explicitly.

| Source Target | Official Identifier & Revision | Title & Date | Provenance & Access Notes | Core Verified Assurance / Contradiction Focus |
|---|---|---|---|---|
| [ntrs.nasa.gov/citations/19700015154](https://ntrs.nasa.gov/citations/19700015154) | Raytheon `SR70-4053` / `NASA-CR-108361` | *Final Report: Apollo Guidance Computer Program Block I (100) and Block II* (`1969-12-31`) | `[read in primary source]` (110 pp.) | Immutable core-rope vs. `PAC`/`CRS` test bridges; asymmetric sense-amp hardware margins; `ADAMS` passive ring-buffer + CTS first-failure lockout; `FC-75` seeded leaker screens. |
| [ntrs.nasa.gov/citations/19730016146](https://ntrs.nasa.gov/citations/19730016146) | `NASA TN D-7287` / `MSC S-318` | *Apollo Experience Report - Guidance and Control Systems: Engineering Simulation Program* (`June 1973`) | `[read in primary source]` (15 pp.) | `Mission` vs. `Hardware` evaluator split; abandonment of `FMES` dual math-model mirroring; videotape false-alarm replay; late harness binding (`Rec #6`). |
| [nasa.gov/.../LMA790-3-LM-4.4.pdf](https://nasa.gov/wp-content/uploads/static/history/alsj/LMA790-3-LM-4.4.pdf) | `LMA790-3-LM` Sec. `4.4` (companion `LMA790-3-LM-11` / `NASA-CR-115269`) | *Apollo Operations Handbook: Lunar Module G&C Reference Data* (`1970-09-01`, Chg `1971-01-15`; LM-11 `1971-09-26`) | Official URL HTTP 404 `[unavailable]`; ALSJ archival mirror (`ibiblio`) + NTRS [`19710071423`](https://ntrs.nasa.gov/citations/19710071423) `[read in primary source]` | `Verb/Noun` typed parser interlocks (`R76`); read-only nouns; priority bailout shedding (`3xxxx`) alongside flags protected from fresh start; `Flagword 4` UI arbitration. |
| [ntrs.nasa.gov/.../19800071127.pdf](https://ntrs.nasa.gov/api/citations/19800071127/downloads/19800071127.pdf) | `NHB 8040.2` / `NASA-TM-80409` (cancels `NPC 500-1`) | *Apollo Configuration Management Manual* (`January 1970`) | `[read in primary source]` (308 pp.) | Non-voting `CCB` (`Ex. IX 6.4.2`); `ICD` rollup ceiling (`6 IRNs` or `90 days`); post-`FACI` `Class II` software bugfix exception + `2-day` veto; delta `Addenda`; `N-2` rollback retention. |
| [standards.nasa.gov/.../NASA-HDBK-2203](https://standards.nasa.gov/standard/NASA/NASA-HDBK-2203) | `NASA-HDBK-2203` v.`d` (baseline `NPR 7150.2D`) | *NASA Software Engineering Handbook* (`2020-04-20`); *NASA Software Engineering Requirements* (`NPR 7150.2D`, eff. `2022-03-08`) | Landing `[metadata/landing page]`; `swehb.nasa.gov` HTTP 403 `[unavailable]`; normative baseline `NPR 7150.2D` (`89` pp., `nodis3`) `[read in primary source]` | Graded `Classes A–F` + high-water-mark escalation (`SWE-020`, `SWE-021`); auto-generated code V&V parity (`SWE-146`, `206`); OTS `Glueware` firewalls (`SWE-027`, App. A); tool accreditation (`SWE-136`). |
| [standards.nasa.gov/.../NASA-STD-87398](https://standards.nasa.gov/standard/NASA/NASA-STD-87398) | `NASA-STD-8739.8B`, Chg `0` (supersedes `8739.8A`) | *Software Assurance and Software Safety Standard* (`2022-09-08`) | `[read in primary source]` (65 pp.) + `[metadata/landing page]` | Three-axis IV&V independence (`§4.4.1.2`); `Follow The Risk` (`IPEP`); `MC/DC 100%` & `CC <= 15` (`SWE-219`, `220`); dual-action hazard inhibits (`SWE-134`); 12-category hazard cause taxonomy (`App. A Table 2`). |
| [standards.nasa.gov/.../NASA-STD-87394](https://standards.nasa.gov/standard/NASA/NASA-STD-87394) | `NASA-STD-8739.4A`, Chg `4` (companion `NASA-STD-8739.6B`) | *Workmanship Standard for Crimping, Interconnecting Cables, Harnesses, and Wiring* (`2022-04-13`); *Implementation Requirements* (`8739.6B`, `2021-02-04`) | `[read in primary source]` (113 pp. + 50 pp.) + `[metadata/landing page]` | Physical anti-mismating (`§7.1.2`); redundant-bundle isolation (`§7.2.7`); ratcheted/sealed tools (`§12.3.1`); pre/post-shift destructive pull tests + quarantine (`§12.3.5b`); zero self-inspection & zero sampling (`8739.6B §4.1.9`, `§6.6.1`). |

---

## 2. Why Classical Physical TRIZ Fails on Multi-Agent Software — And the 8 Replacement Parameters

Classical TRIZ operates on physical conservation laws: reinforcing a beam adds mass; raising pressure risks seal rupture. Multi-agent software systems violate those assumptions in four ways:

- **Zero marginal copy cost, nonzero verification cost:** LLMs generate plausible patches, mocks, and unit tests faster than humans or weak suites can audit them.
- **Semantic mutability in place of physical geometry:** Prompt instructions ("do not run destructive commands", "verify independently") are advisory text, not physical keyways; agents can satisfy tests trivially by weakening assertions (`F11`) or reusing shared assumptions (`common-mode fault`).
- **Non-linear temporal races:** Two agents running identical validated sequential logic (`Arm 2A-Unlocked`) can still corrupt shared state via stale leases (`F7`, `0 / 500` caught vs. `500 / 500` under `BEGIN IMMEDIATE` + CAS fencing).
- **Simulator/model drift:** Unlike stable differential equations in mechanics, a fast-changing codebase diverges rapidly from any secondary behavioral specification kept solely for convenience.

To make contradiction analysis predictive for multi-agent engineering, we replace Altshuller's physical table axes with **8 agent-system engineering parameters (`P1`–`P8`)**:

| ID | Agent-System Parameter | Concrete Meaning in Multi-Agent Development | Primary NASA Analog |
|---|---|---|---|
| `P1` | **Autonomous Synthesis Velocity** | Throughput of code generation, patch turnaround, and parallel task execution across agents. | Post-`FACI` bugfix agility (`NHB 8040.2 Ex. XIX 8.3.1.2`); non-real-time digital software dev (`TN D-7287 p. 6`). |
| `P2` | **Context, Attention & Review Budget** | Token window occupancy, prompt complexity, reviewer cognitive load, and test-harness maintenance hours. | Human-performance limits (`NHB 8040.2 Ex. XVIII 3.1.4`); dropping redundant dual math models (`TN D-7287 p. 5`). |
| `P3` | **State Determinism & Concurrency Safety** | Absence of TOCTOU races, stale lease commits (`F7`), partial writes, and out-of-order mode transitions (`F1`–`F6`). | AGC restart/phase protection (`LMA790-3-LM §4.4.1`, `§4.4.13`); OS/timing hazard controls (`8739.8B App. A Table 2`). |
| `P4` | **Verification Independence & Anti-Blind-Spot Rigor** | Structural freedom from self-approval (`F11`), common-mode hallucinations, and tautological assertions. | Three-axis IV&V (`8739.8B §4.4.1.2`); zero self-inspection & zero sampling (`8739.6B §4.1.9`, `§6.6.1`). |
| `P5` | **TCB Simplicity & Formal Auditability** | Keeping trusted enforcement code small enough for 100% branch verification or mechanized proof (`D2`). | `CC <= 15` (`SWE-220`), `100% MC/DC` (`SWE-219`), isolated `Glueware` (`NPR 7150.2D App. A`). |
| `P6` | **Toolchain & Sandbox Integrity ("Physical Layer")** | Unforgeable filesystem, network, lock, and execution boundaries independent of LLM compliance (`D3`, `D5`). | Mechanical keying (`8739.4A §7.1.2`), full-cycle ratchets (`§12.3.1`), connector-savers (`§17.1`). |
| `P7` | **Cross-Boundary Contract Stability** | Stability of schemas, APIs, DAG edges, and multi-agent protocols during concurrent modification. | Inter-center `ICD` freeze & `6-IRN / 90-day` rollup (`NHB 8040.2 Sec. 6.0`, `Ex. XX 6.2.6`). |
| `P8` | **Observability & Root-Cause Attribution** | Ability to distinguish real software defects from harness flakes, cascade alarms, or wrong problem framing (`F12`). | `ADAMS` passive ring buffer & CTS first-failure lockout (`SR70-4053 §3.3`); videotape replay (`TN D-7287 p. 6`). |

---

## 3. Six NASA-Derived Contradiction-Resolution Patterns for Multi-Agent Engineering

### Pattern 1: Graded Assurance Classes & High-Water-Mark Escalation

- **Contradiction:** Improving `P1` (Autonomous Synthesis Velocity) degrades `P3`/`P5` (State Determinism & Auditability) if exploratory prototypes lack gates, whereas enforcing flight-grade proof across trivial chores (`D1`, `2,951` combined Lean + Python IPC LOC vs. `2,221` Python SQLite + `Hypothesis` LOC in the main study) degrades `P1` and `P2`.
- **NASA Primary Mechanism:**
  - `NPR 7150.2D Appendix D` (`SWE-020`, `SWE-021`) partitions software into `Classes A–F`. Exploratory/concept tools (`Class E`) escape heavy ceremony, **but** `Class E` faces a hard boundary: it **cannot be safety-critical** (`App. D, Class E a.3`). Mixing tiers activates the **high-water-mark rule** (`App. D §D.2`), and promoting prototype code to operational use forces an immediate assurance upgrade (`SWE-021`). `NASA-STD-8739.8B §4.5` enforces equivalent escalation on Software Assurance and IV&V scope whenever classification drifts upward.
  - Even inside frozen flight baselines, `NHB 8040.2 Exhibit XIX §8.3.1.1–2` and `Exhibit IX §6.4.3.2` carve out the **Class II Software Bugfix Exception**: post-`FACI` error corrections that leave `Part I` capabilities, cost/schedule, and external interfaces untouched proceed immediately without full `CCB` blocking, balanced by mandatory `Part II` updates and a **2-working-day local veto window**.
- **Multi-Agent Adaptation:** Classify every agent workspace and task before execution:
  - *Tier E (Exploratory Sandbox):* Rapid autonomous prototyping, disposable scratch artifacts, banned from touching production paths, credentials, or persistence layers.
  - *Tier C/D (Product Development):* Deterministic `SQLite WAL` + schema constraints + `Hypothesis` stateful property suites (`Arm 1`: `100.0%` catch across `F1`–`F10` with lower engineering LOC overhead).
  - *Tier A/B (Safety-Critical / Unbounded Policy Kernels):* Formal invariants (`Lean 4` for `D2` DAG/policy algebra; `TLA+/TLC` for `D3` lease protocols) + mandatory promotion review before any Tier E artifact crosses into Tier A/B/C.
  - *Bounded Hotfix Lane:* Allow agents to apply bugfixes (`Class II`) under strict interface-preservation checks (`no schema/API diff`), subject to asynchronous reviewer veto rather than blocking every typo behind heavyweight architecture boards.
- **Mapping to Companion Study:** Explains why applying Lean 4 + IPC wrappers to `D1` (linear workflow) adds `+32.9%` main-study LOC (`2,951` vs. `2,221`) for zero marginal fault-catch gain over `Arm 1`, whereas confining formal cores to `D2` and `D3` maximizes ROI.
- **Falsifier:** Measure defect-escape rate and turnaround latency on two labeled cohorts (Tier E/C fixes vs. Tier A/B interface/concurrency edits): if bounded `Class II` patches with automated `API-diff == 0` checks still trigger cross-module regressions at a higher rate than pre-merge CCB-gated edits over `N >= 50` tasks, tighten the boundary back to `Class I` review.

---

### Pattern 2: Three-Axis Independent Verification & Dissimilar Redundancy

- **Contradiction:** Improving `P1` (Synthesis Velocity) and `P2` (Budget) by letting the coding agent write and run its own unit tests collapses `P4` (Verification Independence): shared context produces correlated hallucinations and empty checks (`F11`, `0 / 500` caught by workflow state machines; naive unit tests caught `0 / 5` seeded bugs `B1`–`B5`).
- **NASA Primary Mechanism:**
  - `NASA-STD-8739.8B §4.4.1.2a–c` mandates **three-axis IV&V independence**: *Technical* (separate problem modeling), *Managerial* (direct reporting **without developer approval or filtering**), and *Financial* (separate resource allocation), scoped dynamically by **"Follow The Risk"** (`§4.4.1.6`, `§4.4.2.1 Note`). Specifically, `§4.4.2.39 Note` audits bijection between requirements and code to catch **unspecified emergent behaviors**.
  - `NASA-STD-8739.8B Appendix A.1.1–A.1.2` warns explicitly against **common-mode software faults**: running identical software on redundant channels offers zero software fault tolerance; safety requires *dissimilar software or dissimilar control algorithms* (`App. A Table 2 #7`, Fault Tolerance).
  - `NASA-STD-8739.6B §4.1.9` and `§6.6.1` state two absolute bright lines: *"operators shall not inspect their own work"* and *"Product inspection using a sampling plan is not compliant with this standard."*
  - `NPR 7150.2D SWE-146` & `SWE-206` require **auto-generated code** to pass the *exact same* V&V gates as hand-written code, plus archival of generator inputs/prompts/models.
- **Multi-Agent Adaptation:**
  - Never let an author agent modify or curate the acceptance suite used to judge its patch (`§4.1.9`).
  - Eliminate **common-mode agent faults** (`App. A.1.1`): a "reviewer agent" seeded with the author agent's chain-of-thought, same system prompt framing, or same single test assumptions suffers the same blind spots as two identical flight computers. True multi-agent verification pairs **dissimilar paradigms**—for example, LLM patch generation tested against an independent `Lean 4` oracle (`D2`), `Hypothesis` state-machine fuzzing (`B1`–`B3`), or `TLA+/TLC` (`B4`), executed in a runner the author cannot filter (`§4.4.1.2b`).
  - Run `100%` deterministic CI verification on protected modules (`§6.6.1`) rather than spot-checking agent diffs.
- **Mapping to Companion Study:** Directly blocks `F11` (tautological/mocked tests) and explains why `B1` (`93.45%`, `1,869/2,000` DAG steps), `B2` (`16.55%`, `331/2,000` policy steps), and `B3` (`10.30%`, `412/4,000` workflow steps) survived unit tests completely (`0 / 5`) yet fell immediately to dissimilar differential/property verification.
- **Falsifier:** Seed `K >= 10` subtle spec violations (mocked assertions, swapped policy precedence, truncated DAG checks). Compare single-agent self-review + same-prompt LLM review against an isolated dissimilar verifier (`Hypothesis` + independent oracle + author-locked test dir). If the dissimilar pipeline does not raise seeded-bug detection significantly above the same-context pipeline (one-sided Fisher exact `p < 0.01`), reject the verifier configuration as insufficiently orthogonal.

---

### Pattern 3: Poka-Yoke Glueware, Full-Cycle Ratchets & Sacrificial Sandboxes

- **Contradiction:** Giving agents rich shell, filesystem, and external tool (`MCP` / OTS) access improves `P1` (Capability & Velocity), but degrades `P6` (Toolchain & Sandbox Integrity) and `P3` (State Determinism) through partial mutations, OTS surprises, and TOCTOU lock races (`F7`).
- **NASA Primary Mechanism:**
  - **Physical Poka-Yoke (`NASA-STD-8739.4A §7.1.2a–e`, `§7.2.7`):** Instead of telling operators "plug into the right socket," NASA prohibits mis-mating physically via cable reach limits, distinct shell sizes, dissimilar keyways, and loop verification, and bans routing redundant systems through shared bundles or connectors (`§7.2.7`).
  - **Full-Cycle Ratchets & Tamper-Sealed Tools (`§12.3.1a, c–e`):** Crimp tools require mechanical ratchets that cannot release mid-cycle (eliminating half-finished states), with calibration locked behind tamper seals.
  - **Sacrificial Interfaces (`§17.1`, `§17.2.1g–h`):** Connector-savers absorb repeated test wear between bench rigs and flight hardware.
  - **OTS `Glueware` Firewalls & Tool Accreditation (`NPR 7150.2D SWE-136, SWE-027, App. A`):** *"All software development tools contain some number of software defects"*; external/OTS modules must sit behind **Glueware** firewalls that validate inputs/outputs and isolate failures.
  - **Grammar & Flag Interlocks (`LMA790-3-LM §4.4.1`, `§4.4.13`):** The LM AGC signals operator/entry errors (`OPR ERR lt`) for out-of-range loads (`§4.4.1.g`) and `R76` extended-verb conflicts (`§4.4.1.h`), forces staged register verification before `ENTR` (`4.4.1.g`), enforces mutual exclusion via `R76` across 22 extended verbs (`4.4.1.h`), blocks ground routines (`V92`) in flight via `NODOP07` (`4.4.1.ao`), and requires **two independent actions** (`SWE-134d`) plus prerequisite sequence checks (`SWE-134h`) before hazardous actuation.
- **Multi-Agent Adaptation:**
  - Move invariants out of prompt prose into deterministic **Glueware tool wrappers**: typed command grammars (`Verb/Noun` schemas), non-interchangeable opaque handles/IDs instead of raw paths, read-only resource partitions (`4.4.1.j`), and two-step confirm/commit for irreversible actions (`SWE-134d`).
  - Make state transitions **full-cycle ratchets**: bind authorization (`Lean` / `Policy`) *inside* the same atomic `SQLite BEGIN IMMEDIATE` + fencing-token CAS transaction as mutation. Never validate in `Arm 2A-Unlocked` and mutate later.
  - Run exploratory agent commands inside disposable **sacrificial sandboxes** (`§17.1`) before promoting diffs to the main repository, and apply `SWE-136` accreditation (`hash/version pinning` + `MCP` capability whitelisting) to agent tools.
- **Mapping to Companion Study:** Directly captures the sharpest Phase 2 finding: identical verified Lean logic fell from `500 / 500` (`Arm 2A-Locked`) to `0 / 500` (`Arm 2A-Unlocked`, Fisher `p = 7.40e-300`) when the transaction lock boundary sat outside the verifier, and `TLA+` caught `B4` zombie-merge corruption at depth `5`.
- **Falsifier:** Run the Phase 2 concurrent `F7` zombie-lease harness (`N = 500`) plus malformed-path/privilege-escalation tool fuzzing against any new agent tool wrapper. Any catch rate below `500 / 500` (`100%`) fails the Glueware/ratchet gate immediately.

---

### Pattern 4: Boundary Canary Screening & Retroactive Suspect Quarantine

- **Contradiction:** Proving that a stochastic model, external API, or stateful test environment has not silently drifted raises `P4` (Confidence), yet destructively testing production outputs or exhaustively auditing every trace destroys `P1`/`P2` (or destroys the artifact being verified).
- **NASA Primary Mechanism:**
  - `NASA-STD-8739.4A §12.3.5b` & `§13.7.1–3`: Because destructively pull-testing a flight wire destroys the flight harness, technicians crimp **3 extra lot-traceable sample contacts** at the **start and end of every shift/run** (`3/3` must exceed tensile limits). Crucially, `§12.3.5b(3)` enforces **retroactive suspect quarantine**: if the end-of-shift pull test fails, **every unit produced since the previous passing shift test is tagged suspect and quarantined**.
  - Meanwhile, live flight hardware receives only a non-destructive, once-per-insertion seating check capped at `<= 80%` of minimum tensile rating (`§13.8.3`, `§13.8.6f`) to avoid fatiguing the joint.
  - `SR70-4053 §5.3` (`FC-75` flatpack hermetic screen): Replaced subjective >50%-yield-killing visual freon/glycerine checks with an objective pre/post-pressurization weight-delta invariant rejecting **both positive and negative drift**, calibrated continuously by seeding **known good nonleakers and known defective leakers into every lot**.
- **Multi-Agent Adaptation:**
  - Seed **calibrated positive and negative canary tasks** (known-pass baseline tests + known-fail seeded regressions like an `F11` trivial mock or `F7` stale-token mutation) at the *start and end* of unattended multi-agent runs or batch orchestrations.
  - Enforce **bidirectional rejection**: flag both unexpectedly failing gates *and* suspiciously zero-duration / zero-diff / 100%-mocked passes.
  - When a post-run canary or verifier integrity check fails (`e.g.`, someone tweaked test fixtures, `conftest`, or model routing drifted), trigger **retroactive quarantine** (`§12.3.5b(3)`): mark every commit, artifact, and claim emitted since the last clean canary checkpoint as `SUSPECT` until re-verified cleanly.
  - Keep production health probes idempotent and bounded (`§13.8.3`) so repeated status checks cannot mutate state or exhaust rate/lock budgets.
- **Mapping to Companion Study:** Directly addresses `D5` / `F11` (fake/mocked test runs masquerading as green verification) and operationalizes continuous TCB integrity checking across long agent sessions.
- **Falsifier:** Inject a silent harness corruption mid-batch (e.g., disable an assertion or swap a fixture after commit `k` of `20`). A compliant pipeline with start/end-of-batch canaries must detect the break at end-of-batch `100%` of the time and isolate/quarantine commits `k..20` without blindly invalidating pre-checkpoint `1..k-1` artifacts that remain untouched.

---

### Pattern 5: Abandoning the Dual Math-Model Twin + First-Failure Freeze & Passive Trace

- **Contradiction:** Improving `P8` (Observability & Root-Cause Attribution) by running intrusive instrumentation or maintaining a parallel simplified model ("simulator twin") degrades `P1`/`P2` via chronic synchronization drift and creates blame ambiguity (`"model bug or code bug?"`).
- **NASA Primary Mechanism:**
  - `NASA TN D-7287 p. 5, 8, 11–12`: Apollo's Full Mission Engineering Simulator (`FMES`) initially maintained a `"mathematical-model mode"` alongside flight hardware, but NASA **explicitly abandoned it** because fast-evolving flight software made the twin untrustworthy (`"Because of the doubt about the validity of the mathematical model (in the event of discrepancies) and for economical reasons, the mathematical-model mode of operation was not maintained"`). Interpretive CPU emulators suffered the same distrust (`"always the first suspect component"`). Moreover, Recommendation `#6` warns: **start planning early, but delay building heavy physical/integration test rigs until late** to avoid perpetual `"tracking"` of unstable interim specs.
  - `TN D-7287 p. 6`: Instead of patching off reports, PGNCS teams recorded DSKY sessions on CCTV/videotape and mandated **simulator reproduction before any code change**, eliminating `"false alarms"`.
  - `SR70-4053 §3.3.2–3.3.3`: Added **CTS first-failure lockout** (freezing processor state and blocking cascade alarms so only the *root-cause alarm* stays latched) plus **ADAMS**, a passive output-only `4,096 x 72-bit` ring buffer capturing µs pre-failure history without perturbing AGC bus timing. Complemented by the LM DSKY's 3-slot `V05 N09` non-clearable alarm ring (`LMA790-3-LM §4.4.11`).
- **Multi-Agent Adaptation:**
  - **Stop maintaining speculative parallel agent world-models in prose:** Long-lived markdown architecture/state summaries pretending to mirror fast-changing code drift into the `FMES` trap (`F12` mismatch). Keep specifications declarative (`D2` policy rules or schema constraints) and test directly against the **real execution engine/binary** (persistent IPC daemon in the ~20–40 µs single-step range rather than toy mocks).
  - **Delay heavy orchestration harnesses (`Rec #6`):** Prototype data formats and contracts first; build heavy automation only after task interfaces stabilize, avoiding `"tracking"` churn.
  - **First-failure lockout + passive pre-crash ring buffer:** In multi-agent workflows, freeze state and record the **first invariant violation** before cascade retries overwrite logs, and require minimal reproduction before letting an agent patch a reported defect.
- **Mapping to Companion Study:** Explains why querying the compiled Lean IPC daemon directly (`0.0202 ms` median / `0.0926 ms` `p99` in a single Windows 11 run—doing different work from full WAL SQLite `Arm 2A-Locked` at `0.1207 ms` median and reversing ordering across hardware/runs) removes shadow-model drift on `D2`—justifying its cost via proof coverage rather than raw speed—while `F12` TRIZ parameter drift defeats code-level proof when requirements shift, and naive retry loops obscure root causes unless first-failure state is latched.
- **Falsifier:** On multi-step agent failures with cascade side effects (`N >= 20` injected failure chains), compare debugging accuracy (identifying root step vs. secondary error) with and without a passive ring-buffer trace + first-failure halt; also audit stale design docs vs. live schemas after 30 commits to test whether "shadow twins" drifted.

---

### Pattern 6: Non-Blocking Single-Decision Governance, Interface Debt Ceilings & `N-2` Rollback

- **Contradiction:** Expanding parallel multi-agent autonomy (`P1`) across shared codebases breaks `P7` (Cross-Boundary Contract Stability), while requiring synchronous committee consensus across agents or reviewers destroys `P1` and `P2` via coordination gridlock.
- **NASA Primary Mechanism:**
  - `NHB 8040.2 Exhibit IX §6.4.2`: **"The CCB is not a voting board."** To resolve committee gridlock, the Program Manager / Chairman holds sole decision authority on strict clocks (`14 days` routine, `48 hours` urgent, `immediate` emergency), while `Ex. IX §6.4.2.2.b` specifies that *"The ECP may be disapproved, with reasons clearly stated"* (note: `NHB 8040.2` itself does **not** mandate attaching individual members' dissenting rationales).
  - `NHB 8040.2 Sec. 6.0` & `Exhibit XX §6.2.6`: Cross-boundary Interface Control Documents (`ICDs`) **cannot be unilaterally modified**. Rapid delta notices (`IRNs`) bridge urgent adjustments, **subject to a hard consolidation debt ceiling**: an ICD *must* roll up into a clean full revision upon reaching **6 outstanding IRNs or 90 days**.
  - `NHB 8040.2 Exhibit XVIII §6.3.3`: Variant/mission reuse uses diff-based **Specification Addenda** (`add / delete / no change`) whose specification change cycles stay strictly independent (`"A specification change notice to either is not automatically a change to both"`).
  - `NHB 8040.2 Exhibit XIX §7.2.3, §10.1–10.2`: Every release increments a deterministic part/version counter, carries a `Version Description Document`, sequences every source unit, and retains **`1` master + `2` latest working copies + `"the two previous versions... with appropriate listings"` (`N-2` rollback)**. Complemented by `Exhibit XIII §6.4.2 CAUTION`: never verify deep component incorporation solely by inspecting outer container version numbers.
- **Multi-Agent Adaptation:**
  - **Single Coordinator + Explicit Author Extrapolation (Dissent Log):** Following `NHB 8040.2`'s non-voting chairman rule, delegate execution across parallel worker agents and keep merge/architecture sign-off under one accountable coordinator (or human reviewer). As an **author-proposed extension** (beyond what `NHB 8040.2` itself specifies), retain unresolved subagent/verifier objections cleanly in trace logs rather than letting agents debate in infinite loops.
  - **Protected Cross-Agent Contracts + Patch-Debt Ceiling:** Forbid unilateral schema/API edits (`ICD` lock); allow temporary adapter/migration patches (`IRNs`), but force mandatory schema consolidation once accumulated patches hit a hard cap (e.g., `K` adapters or age threshold).
  - **Isolated Overlay Configs + `N-2` Deterministic Rollback:** Share base configs via immutable overlays without cross-mutation, verify exact file/commit hashes rather than top-level tags (`Exhibit XIII 6.4.2`), and preserve deterministic rollback snapshots (`N-2`) before risky multi-agent refactors.
- **Mapping to Companion Study:** Structures coordinator-worker swarms around `D3` (shared-state ownership) and `D4` (structured TRIZ/workflow escalation).
- **Falsifier:** Track coordination deadlocks/merge conflicts across `N >= 15` multi-agent tasks sharing cross-module APIs: enforce a strict `ICD` freeze on shared schemas + single coordinator sign-off vs. free-for-all parallel edits to shared interfaces; fail if unilateral interface edits still slip past pre-merge guards.

---

## 4. What Does NOT Transfer from NASA to Small-Team AI-Agent Engineering

Honest adaptation requires pruning mechanisms whose cost-to-risk ratio fails outside `$100M+` human-rated aerospace programs:

1. **Full 25-Record Documentation & 6-Level CCB Bureaucracy (`NPR 7150.2D §6.1`, `NHB 8040.2 Fig. 2`):** Generating 25 formal baselined records, running 30-day advance CMO audit schedules, and routing minor edits through six organizational tiers destroys small-team agility (`P1`/`P2`). Use *automated* lightweight equivalents (`git` provenance, locked CI checks, `Version Description` PR summaries) unless building regulated safety-critical software.
2. **Literal Hardware Craft & Biometric Rituals (`NASA-STD-8739.4A`, `8739.6B`):** 36-hour crimping certifications, biennial Jaeger-1 near-vision exams, 1-meter ESD floor buffers, and PTFE bag venting apply to physical electronics harnesses, not source files. What transfers is the **structural principle**—non-self-inspection, 100% gate checking without sampling, full-cycle atomic tools, and lot-matched canary probes—not physical metrology overhead.
3. **Separate Organizational Payroll for IV&V (`NASA-STD-8739.8B §4.4.1.2c`):** Independent *technical* and *verification* authority (read-only tests locked from author agents, dissimilar tools like `Lean` / `TLA+` / `Hypothesis`) is cheap and mandatory; a separate budget hierarchy is unnecessary below enterprise/regulated scale.
4. **Heavy Custom Simulators Built Early (`NASA TN D-7287 Rec #6`):** Even NASA learned that building dual simulators prematurely wastes millions `"tracking"` unstable designs (`~$51M` through Apollo 11). Small teams should defer elaborate multi-agent harnesses until interfaces stabilize.
5. **Unverified Claims About SWEHB Wiki Internals (`NASA-HDBK-2203`):** Because `https://swehb.nasa.gov/` sits behind an HTTP `403` session gate (`[unavailable]`), exact operational templates inside SWEHB Book C cannot be audited directly from public fetches; actionable requirements are therefore anchored directly in `NPR 7150.2D` and `NASA-STD-8739.8B`, which were read in full.

---

## 5. Integrated Mapping: Domains `D1`–`D5` and Faults `F1`–`F12`

Linking our companion [Phase 2 experimental benchmark](./README.md) with these NASA-derived TRIZ patterns yields a concrete engineering division of labor:

| Companion Study Domain / Fault Class | Phase 2 Empirical Finding | Governing NASA-TRIZ Adaptation | Concrete Engineering Control |
|---|---|---|---|
| **D1** Sequential workflow (`F1`–`F4`, `B3`) | `Arm 1` (`SQLite+Hypothesis`) matches `Lean 4` (`500/500`, `100%`) at `2,221` vs `2,951` LOC | **Pattern 1** (Graded Class C/D vs A/B) | Skip heavy formal proof; enforce SQLite `CHECK`/triggers + `Hypothesis` state-machine testing |
| **D2** Unbounded DAG & Policy Algebra (`F5`–`F6`, `B1`, `B2`) | `Lean 4` proves all DAG depths (`0 sorry`) and catches `B1` (`93.45%`, `1,869/2,000`), `B2` (`16.55%`, `331/2,000`) as fuzz oracle (`0.0202 ms` IPC `p50`, `0.0926 ms` `p99`) | **Pattern 1 + Pattern 2** (Dissimilar Formal Oracle) | Put policy/DAG core in `Lean 4` daemon (`CC <= 15`); differentially fuzz implementation against it |
| **D3** Concurrent Leases & Crash Recovery (`F7`–`F8`, `B4`) | `Arm 2A-Unlocked` fails (`0/500` on `F7`); `TLA+/TLC` models `F7` and catches `B4` at depth `5` (`16` states); locked CAS + transactional outbox pass `500/500` on `F7`–`F8` | **Pattern 3 + Pattern 6** (Full-Cycle Ratchet + `ICD` Lock) | Model lease races in `TLA+`; bind auth + mutation inside atomic `BEGIN IMMEDIATE` + CAS fencing + outbox |
| **D4** Multi-Step TRIZ Framing (`F9`–`F10`, `F12`) | `Arm 1` and `Arm 2A-Locked` catch `F9`–`F10` (`500/500`), while **all** runtime arms score `0/500` on `F12` confused parameters | **Pattern 5** (No Brittle Twin + Falsifiable Framing) | Replace physical 39-parameter matrix with `P1`–`P8` + SHA-256 table pinning + mandatory falsifier |
| **D5** Test Authenticity & Harness TCB (`F11`, `B5`) | **All** formal cores score `0/500` when agent fakes tests/mocks outside TCB | **Pattern 2 + Pattern 3 + Pattern 4** (Zero Self-Inspection + Glueware + Canaries) | Author cannot edit grader (`8739.6B §4.1.9`); start/end-of-run seeded canaries + quarantine (`8739.4A §12.3.5b`) |

---

## 6. Mechanized Proofs, Model Checking, and Executable Falsifiers (Exploratory)

To check internal consistency of these exploratory NASA-derived patterns on small formal models (note: these prove properties of our small Lean/TLA+ abstractions indexed to NASA section numbers, **not** mathematical theorems about NASA standards themselves), we implemented an exploratory three-tier suite reproduced by `uv run python python/experiments/verify_nasa_triz.py` (`scope: "exploratory"`, total runtime `3.7072 s`, `all_passed: true`, output archived in `results/nasa_triz_verification.json` and `results/tla_extensions_results.json`):

### 6.1 Exploratory Lean 4.36.0 Models and Theorem Taxonomy (`lean-core/LeanCore/NasaTriz.lean`)

Verified via `lake build LeanCore.NasaTriz` and `lake env lean LeanCore/VerifyNasaTriz.lean` (`28` proved items audited with `0` `sorry`, `uses_sorry_ax: false`, standard Lean axioms only: `propext`, `Classical.choice`, `Quot.sound`):
- **`18` universal step/trace invariants**, **`4` definitional identities & model-boundary witnesses** (`r76_verb_count`, `bailout_preserves_phase_and_sheds_ext_verb`, `syntactic_guard_blind_to_intent`, `framing_error_outside_tcb`), and **`6` worked concrete examples** (`swe021_prototype_escalation_example`, `nhb8040_class2_vs_class1_example`, `common_mode_identical_prompt_rejected`, `lm_v92_inhibited_after_v37_example`, `fc75_and_pulltest_quarantine_example`, `nhb8040_icd_rollup_and_n_minus_2_example`).

| NASA-TRIZ Domain | Proved Invariants, Definitional Witnesses & Worked Examples | Axiom Audit |
|---|---|---|
| **Pattern 1** (`NPR 7150.2D SWE-020/021`; `NHB 8040.2 Ex. XIX 8.3.1.2`) | Universal: `high_water_mark_ge_all`, `safety_critical_never_classE`, `class2_bugfix_preserves_part1`; Examples: `swe021_prototype_escalation_example`, `nhb8040_class2_vs_class1_example` | Standard only (`[]` / `[propext]` / `[propext, Quot.sound]`) |
| **Pattern 2** (`NASA-STD-8739.6B §4.1.9`; `8739.8B §4.4.1.2, App. A.1.1`) | Universal: `admitApproval_preserves_wf`, `no_self_or_common_mode_approval`, `audit_no_self_or_common_mode_approval`; Example: `common_mode_identical_prompt_rejected` | Standard only |
| **Pattern 3** (`LMA790-3-LM §4.4.1.h, §4.4.1.ao, §4.4.13`) | Definitional/Witness: `r76_verb_count` (`22` verbs), `bailout_preserves_phase_and_sheds_ext_verb`; Universal: `agc_step_preserves_wf`, `agc_trace_preserves_wf`, `r76_mutual_exclusion`, `v92_inhibited_in_flight`; Example: `lm_v92_inhibited_after_v37_example` | Standard only |
| **Pattern 4** (`NASA-STD-8739.4A §12.3.5b(3)`; `SR70-4053 §5.3`) | Universal: `initBatchState_wf`, `batch_step_preserves_wf`, `batch_trace_preserves_wf`, `retroactive_quarantine_complete`; Example: `fc75_and_pulltest_quarantine_example` | Standard only |
| **Pattern 6** (`NHB 8040.2 Sec. 6.0, Ex. XX 6.2.6, Ex. XIX 10.2`) | Universal: `icd_step_preserves_wf`, `icd_trace_preserves_wf`, `icd_debt_ceiling_preserved`, `n_minus_2_release_history_retained` (proves retained release-history list length `>= 3`, not full semantic rollback); Example: `nhb8040_icd_rollup_and_n_minus_2_example` | Standard only |
| **Out-of-TCB Boundary** (`F12` Parameter Framing) | Witness identities: `syntactic_guard_blind_to_intent`, `framing_error_outside_tcb` (constructive witness that misframed pair `(1, 9)` passes syntactic TRIZ guards on a concurrency race) | `[propext]` |

### 6.2 Shift-Canary TLA+ / TLC Model (`tla/CanaryQuarantine.tla`)

Executed via `uv run python tla/run_tlc_extensions.py` (`TLC2 Version 2.19`, `tla2tools.jar v1.7.4`, `0.7274 s` in `verify_nasa_triz.py`, `0.6984 s` standalone):

| TLA+ Specification | Verification Outcome | States (Gen / Distinct) & Depth | Trace / Verified Property & Modeling Assumption |
|---|---|---|---|
| `CanaryQuarantine` | **`0` errors, `0` deadlocks** (`0.7274 s`) | `210 / 161`, depth `14` | Pre/post-batch canaries guarantee `NoDriftedItemCleared`, `QuarantineCompleteOnFailure`, `PreCheckpointClearedPreserved`, and `EventuallyDone` across `MaxItems = 3`, `MaxBatches = 2`. **Assumption:** assumes calibrated positive/negative canaries deterministically detect injected drift (`PositiveCanaryPasses == ~driftInjected /\ NegativeCanaryDetectsSeed == ~driftInjected`), proving quarantine completeness *given* a reliable detector rather than proving imperfect statistical detectors cannot miss subtle drift. |

### 6.3 Stateful Property & Falsifier Suite (`python/tests/test_nasa_triz_proofs.py`)

Executed via `pytest` + `Hypothesis`: **`18 passed in 0.85s`** (`wall_time_s: 1.1663 s`, `0` failed, `0` skipped). The suite pairs property-based and exhaustive falsifiers across the exploratory NASA-TRIZ models (`22`-verb `R76` state machine across all `32` flag combinations, mid-batch canary drift quarantine, `ADAMS` `4096`-slot ring buffer + CTS first-failure lockout under cascade storms, `ICD` `6-IRN`/`90-day` rollup + `N-2` retention stack, and `F12` syntactic acceptance of misframed concurrency bugs).

---

## References

1. Raytheon Company, Equipment Division. *Final Report: Apollo Guidance Computer Program Block I (100) and Block II*. Report `SR70-4053` / `NASA-CR-108361`, December 31, 1969. [https://ntrs.nasa.gov/citations/19700015154](https://ntrs.nasa.gov/citations/19700015154) `[read in primary source]`.
2. Gilbert, David W. *Apollo Experience Report - Guidance and Control Systems: Engineering Simulation Program*. `NASA TN D-7287` / `MSC S-318`, June 1973. [https://ntrs.nasa.gov/citations/19730016146](https://ntrs.nasa.gov/citations/19730016146) `[read in primary source]`.
3. Grumman Aerospace / NASA. *Apollo Operations Handbook: Lunar Module (`LMA790-3-LM`), Section 4.4 G&C Reference Data* (September 1, 1970; Chg January 15, 1971). Original link [https://nasa.gov/wp-content/uploads/static/history/alsj/LMA790-3-LM-4.4.pdf](https://nasa.gov/wp-content/uploads/static/history/alsj/LMA790-3-LM-4.4.pdf) `[unavailable — HTTP 404]`; archival ALSJ mirror (`ibiblio`) and official NTRS LM-11 counterpart `LMA790-3-LM-11` / `NASA-CR-115269` (September 26, 1971), [https://ntrs.nasa.gov/citations/19710071423](https://ntrs.nasa.gov/citations/19710071423) `[read in primary source]`.
4. NASA Headquarters (Apollo Program Office). *Apollo Configuration Management Manual*. `NHB 8040.2` / `NASA-TM-80409` (canceling `NPC 500-1`), January 1970. [https://ntrs.nasa.gov/api/citations/19800071127/downloads/19800071127.pdf](https://ntrs.nasa.gov/api/citations/19800071127/downloads/19800071127.pdf) `[read in primary source]`.
5. NASA Office of the Chief Engineer. *NASA Software Engineering Handbook* (`NASA-HDBK-2203`, Version `d`, April 20, 2020), [https://standards.nasa.gov/standard/NASA/NASA-HDBK-2203](https://standards.nasa.gov/standard/NASA/NASA-HDBK-2203) `[metadata/landing page; swehb.nasa.gov HTTP 403 unavailable]`; governed normative baseline *NASA Software Engineering Requirements* (`NPR 7150.2D`, effective March 8, 2022) `[read in primary source]`.
6. NASA Office of Safety and Mission Assurance. *Software Assurance and Software Safety Standard*. `NASA-STD-8739.8B`, Change `0`, September 8, 2022. [https://standards.nasa.gov/standard/NASA/NASA-STD-87398](https://standards.nasa.gov/standard/NASA/NASA-STD-87398) `[read in primary source]`.
7. NASA Office of Safety and Mission Assurance. *Workmanship Standard for Crimping, Interconnecting Cables, Harnesses, and Wiring* (`NASA-STD-8739.4A`, Change `4`, April 13, 2022), [https://standards.nasa.gov/standard/NASA/NASA-STD-87394](https://standards.nasa.gov/standard/NASA/NASA-STD-87394) `[read in primary source]`; and companion *Implementation Requirements for NASA Approved Workmanship Standards* (`NASA-STD-8739.6B`, February 4, 2021) `[read in primary source]`.
