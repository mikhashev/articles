/-
  NASA-Derived TRIZ Assurance Mechanisms & Worked Document Examples.
  Formalizes stylized state-machine models inspired by NPR 7150.2D, NHB 8040.2,
  NASA-STD-8739.8B, NASA-STD-8739.6B, NASA-STD-8739.4A, SR70-4053, and
  LMA790-3-LM, plus a constructive negative theorem demonstrating why pre-formal
  TRIZ framing errors (F12) sit outside syntactic workflow guards.

  Theorem Taxonomy (to prevent conflating concrete examples or definitional
  identities with inductive safety proofs):
    (a) Trace/state-machine induction or structural preservation theorems:
        universally quantified safety/invariant properties over the modeled
        records or unbounded finite action traces (`high_water_mark_ge_all`,
        `safety_critical_never_classE`, `class2_bugfix_preserves_part1`,
        `admitApproval_preserves_wf`, `no_self_or_common_mode_approval`,
        `audit_no_self_or_common_mode_approval`, `agc_step_preserves_wf`,
        `agc_trace_preserves_wf`, `r76_mutual_exclusion`,
        `v92_inhibited_in_flight`, `initBatchState_wf`,
        `batch_step_preserves_wf`, `batch_trace_preserves_wf`,
        `retroactive_quarantine_complete`, `icd_step_preserves_wf`,
        `icd_trace_preserves_wf`, `icd_debt_ceiling_preserved`,
        `n_minus_2_release_history_retained`).
    (b) Worked concrete `decide`/`rfl`/`simp` numerical or trace examples:
        fixed-input sanity checks illustrating specific scenarios
        (`swe021_prototype_escalation_example`, `nhb8040_class2_vs_class1_example`,
        `common_mode_identical_prompt_rejected`, `lm_v92_inhibited_after_v37_example`,
        `fc75_and_pulltest_quarantine_example`, `nhb8040_icd_rollup_and_n_minus_2_example`).
    (c) Algebraic/definitional identities & constructive model-boundary witnesses:
        properties holding by `rfl`/`simp` from record/list definitions or
        an explicit witness showing a syntactic guard's blind spot
        (`r76_verb_count`, `bailout_preserves_phase_and_sheds_ext_verb`,
        `syntactic_guard_blind_to_intent`, `framing_error_outside_tcb`).
-/

namespace LeanCore.NasaTriz

/-! ### 1. Pattern 1: Graded Assurance Classes & High-Water-Mark Escalation
    Sources: NPR 7150.2D (SWE-020, SWE-021, App. D) & NHB 8040.2 (Ex. XIX 8.3.1.2) -/

/-- Software assurance classification ordered from lowest (classE) to highest (classA). -/
inductive AssuranceClass where
  | classE
  | classD
  | classC
  | classB
  | classA
  deriving Repr, DecidableEq, BEq

namespace AssuranceClass

/-- Numeric severity rank for high-water-mark folding. -/
def rank : AssuranceClass → Nat
  | .classE => 0
  | .classD => 1
  | .classC => 2
  | .classB => 3
  | .classA => 4

/-- Pointwise maximum of two assurance classes by severity rank. -/
def maxClass (a b : AssuranceClass) : AssuranceClass :=
  if a.rank ≥ b.rank then a else b

theorem maxClass_rank_left (a b : AssuranceClass) : a.rank ≤ (maxClass a b).rank := by
  unfold maxClass
  split
  · exact Nat.le_refl _
  · next h => exact Nat.le_of_not_ge h

theorem maxClass_rank_right (a b : AssuranceClass) : b.rank ≤ (maxClass a b).rank := by
  unfold maxClass
  split
  · next h => exact h
  · exact Nat.le_refl _

theorem rank_pos_of_ne_classE {c : AssuranceClass} (h : c ≠ .classE) : 1 ≤ c.rank := by
  cases c <;> simp [rank] at h ⊢

end AssuranceClass

/-- Software component carrying an assurance class and safety-critical flag. -/
structure Component where
  name : String
  cls : AssuranceClass
  safetyCritical : Bool
  deriving Repr, DecidableEq, BEq

/-- Valid component invariant: safety-critical components cannot carry exploratory Class E. -/
def ValidComponent (c : Component) : Prop :=
  c.safetyCritical = true → c.cls ≠ .classE

private def foldMaxClass (init : AssuranceClass) (cs : List Component) : AssuranceClass :=
  cs.foldl (fun acc c => AssuranceClass.maxClass acc c.cls) init

/-- High-water-mark composite assurance class computed by folding `maxClass` from `classE`. -/
def compositeClass (cs : List Component) : AssuranceClass :=
  foldMaxClass .classE cs

private theorem foldMaxClass_ge_init (init : AssuranceClass) (cs : List Component) :
    init.rank ≤ (foldMaxClass init cs).rank := by
  induction cs generalizing init with
  | nil => exact Nat.le_refl _
  | cons x xs ih =>
    simp only [foldMaxClass, List.foldl_cons]
    exact Nat.le_trans (AssuranceClass.maxClass_rank_left init x.cls) (ih _)

private theorem foldMaxClass_ge_mem (init : AssuranceClass) (cs : List Component) :
    ∀ c ∈ cs, c.cls.rank ≤ (foldMaxClass init cs).rank := by
  induction cs generalizing init with
  | nil =>
    intro c hc
    cases hc
  | cons x xs ih =>
    intro c hc
    simp only [foldMaxClass, List.foldl_cons]
    rcases List.mem_cons.mp hc with rfl | hMem
    · exact Nat.le_trans (AssuranceClass.maxClass_rank_right init c.cls) (foldMaxClass_ge_init _ xs)
    · exact ih _ c hMem

/-- [Taxonomy (a): structural preservation] Pattern 1 (NPR 7150.2D App. D): composite assurance is at least every member's class. -/
theorem high_water_mark_ge_all (cs : List Component) :
    ∀ c ∈ cs, c.cls.rank ≤ (compositeClass cs).rank :=
  foldMaxClass_ge_mem .classE cs

/-- [Taxonomy (a): structural preservation] Pattern 1 (NPR 7150.2D App. D, Class E a.3): any safety-critical member prevents Class E. -/
theorem safety_critical_never_classE (cs : List Component)
    (hValid : ∀ c ∈ cs, ValidComponent c)
    (hCrit : ∃ c ∈ cs, c.safetyCritical = true) :
    compositeClass cs ≠ .classE := by
  rcases hCrit with ⟨c, hMem, hSc⟩
  have hNe : c.cls ≠ .classE := hValid c hMem hSc
  have hPos : 1 ≤ c.cls.rank := AssuranceClass.rank_pos_of_ne_classE hNe
  have hLe : c.cls.rank ≤ (compositeClass cs).rank := high_water_mark_ge_all cs c hMem
  intro hEq
  have hEqZero : AssuranceClass.rank .classE = 0 := rfl
  rw [hEq, hEqZero] at hLe
  omega

/-- Engineering change classification under NHB 8040.2. -/
inductive ChangeClass where
  | classI
  | classII
  deriving Repr, DecidableEq, BEq

/-- Post-baseline patch request modeled for NHB 8040.2 Class I vs Class II triage. -/
structure PatchRequest where
  oldPart1Hash : Nat
  newPart1Hash : Nat
  costImpact : Nat
  extInterfaceChanged : Bool
  declaredClass : ChangeClass
  deriving Repr, DecidableEq, BEq

/-- Fast-track Class II bugfix acceptance guard (NHB 8040.2 Ex. XIX 8.3.1.2). -/
def acceptClass2Bugfix (p : PatchRequest) : Bool :=
  decide (p.declaredClass = .classII ∧
          p.oldPart1Hash = p.newPart1Hash ∧
          p.extInterfaceChanged = false ∧
          p.costImpact = 0)

/-- Minimum required change class determined by Part I, interface, and cost invariants. -/
def requiredChangeClass (p : PatchRequest) : ChangeClass :=
  if p.oldPart1Hash = p.newPart1Hash ∧ p.extInterfaceChanged = false ∧ p.costImpact = 0 then
    .classII
  else
    .classI

/-- Patch admission enforcing Class II bugfix invariants and board approval for Class I. -/
def admitPatch (p : PatchRequest) (boardApproved : Bool) : Except String ChangeClass :=
  match p.declaredClass with
  | .classII =>
    if acceptClass2Bugfix p then
      .ok .classII
    else
      .error "Class II bugfix rejected: Part I hash, external interfaces, and cost must be invariant"
  | .classI =>
    if boardApproved then
      .ok .classI
    else
      .error "Class I change requires Change Control Board approval"

/-- [Taxonomy (a): structural preservation] Pattern 1 (NHB 8040.2 Ex. XIX 8.3.1.2): accepted Class II bugfixes preserve Part I, interfaces, and cost. -/
theorem class2_bugfix_preserves_part1 (p : PatchRequest) :
    (acceptClass2Bugfix p = true →
      p.declaredClass = .classII ∧
      p.oldPart1Hash = p.newPart1Hash ∧
      p.extInterfaceChanged = false ∧
      p.costImpact = 0) ∧
    (p.oldPart1Hash ≠ p.newPart1Hash →
      acceptClass2Bugfix p = false ∧
      requiredChangeClass p = .classI ∧
      ∀ boardApproved c, admitPatch p boardApproved = .ok c → c = .classI) := by
  constructor
  · intro hAcc
    simpa [acceptClass2Bugfix] using hAcc
  · intro hHash
    refine ⟨?_, ?_, ?_⟩
    · simp [acceptClass2Bugfix, hHash]
    · simp [requiredChangeClass, hHash]
    · intro boardApproved c hAdmit
      cases hDecl : p.declaredClass with
      | classI =>
        simp only [admitPatch, hDecl] at hAdmit
        split at hAdmit
        · simp only [Except.ok.injEq] at hAdmit
          exact hAdmit.symm
        · simp at hAdmit
      | classII =>
        have hFalse : acceptClass2Bugfix p = false := by
          simp [acceptClass2Bugfix, hHash]
        simp [admitPatch, hDecl, hFalse] at hAdmit

/-- [Taxonomy (b): worked concrete example] (NPR 7150.2D SWE-021): combining Class E prototype with Class B kernel escalates to Class B, and marking Class E safety-critical is invalid. -/
theorem swe021_prototype_escalation_example :
    let proto : Component := { name := "proto-sandbox", cls := .classE, safetyCritical := false }
    let kernel : Component := { name := "policy-kernel", cls := .classB, safetyCritical := true }
    let promotedInvalid : Component := { proto with safetyCritical := true }
    compositeClass [proto, kernel] = .classB ∧
    compositeClass [proto, kernel] ≠ .classE ∧
    ¬ ValidComponent promotedInvalid := by
  dsimp only
  refine ⟨rfl, ?_, ?_⟩
  · decide
  · intro hValid
    have hNe := hValid rfl
    exact hNe rfl

/-- [Taxonomy (b): worked concrete example] (NHB 8040.2 Ex. XIX 8.3.1.2): invariant bugfix passes as Class II without board approval; Part I hash change fails Class II and requires Class I. -/
theorem nhb8040_class2_vs_class1_example :
    let bugfix : PatchRequest := {
      oldPart1Hash := 1001
      newPart1Hash := 1001
      costImpact := 0
      extInterfaceChanged := false
      declaredClass := .classII
    }
    let part1EditAsClass2 : PatchRequest := {
      oldPart1Hash := 1001
      newPart1Hash := 1042
      costImpact := 0
      extInterfaceChanged := false
      declaredClass := .classII
    }
    let part1EditAsClass1 : PatchRequest := { part1EditAsClass2 with declaredClass := .classI }
    acceptClass2Bugfix bugfix = true ∧
    admitPatch bugfix false = .ok .classII ∧
    acceptClass2Bugfix part1EditAsClass2 = false ∧
    requiredChangeClass part1EditAsClass2 = .classI ∧
    (∀ b h, admitPatch part1EditAsClass2 b ≠ .ok h) ∧
    (∀ h, admitPatch part1EditAsClass1 false ≠ .ok h) ∧
    admitPatch part1EditAsClass1 true = .ok .classI := by
  dsimp only
  refine ⟨rfl, rfl, rfl, rfl, ?_, ?_, rfl⟩
  · intro b h hOk
    simp [admitPatch, acceptClass2Bugfix] at hOk
  · intro h hOk
    simp [admitPatch] at hOk


/-! ### 2. Pattern 2: Independent Verification & Dissimilar Redundancy
    Sources: NASA-STD-8739.6B §4.1.9 & NASA-STD-8739.8B §4.4.1.2, App. A.1.1 -/

/-- Verification/synthesis channel taxonomy enforcing dissimilar redundancy. -/
inductive Channel where
  | generatorModel
  | formalOracle
  | propertyFuzzer
  | staticAnalyzer
  deriving Repr, DecidableEq, BEq

/-- Recorded verification approval attempt in an audit log. -/
structure ApprovalRecord where
  author : String
  verifier : String
  authorChannel : Channel
  verifierChannel : Channel
  accepted : Bool
  deriving Repr, DecidableEq, BEq

/-- Candidate approval request prior to transition guarding. -/
structure ApprovalAttempt where
  author : String
  verifier : String
  authorChannel : Channel
  verifierChannel : Channel
  deriving Repr, DecidableEq, BEq

/-- Every accepted approval record must have distinct identities and dissimilar channels. -/
def ApprovalRecordValid (r : ApprovalRecord) : Prop :=
  r.accepted = true → r.author ≠ r.verifier ∧ r.authorChannel ≠ r.verifierChannel

/-- History invariant across all recorded approval entries. -/
def ApprovalHistoryWellFormed (history : List ApprovalRecord) : Prop :=
  ∀ r ∈ history, ApprovalRecordValid r

/-- Guarded approval transition prohibiting self-inspection and common-mode channels. -/
def admitApproval (history : List ApprovalRecord) (req : ApprovalAttempt) :
    Except String (List ApprovalRecord) :=
  if req.author = req.verifier then
    .error "self-inspection prohibited (NASA-STD-8739.6B §4.1.9)"
  else if req.authorChannel = req.verifierChannel then
    .error "common-mode verification channel prohibited (NASA-STD-8739.8B App. A.1.1)"
  else
    .ok (history ++ [{
      author := req.author
      verifier := req.verifier
      authorChannel := req.authorChannel
      verifierChannel := req.verifierChannel
      accepted := true
    }])

/-- Execute an unbounded sequence of strict guarded approval transitions. -/
def runApprovalTrace (history : List ApprovalRecord) :
    List ApprovalAttempt → Except String (List ApprovalRecord)
  | [] => .ok history
  | req :: rest => do
    let history' ← admitApproval history req
    runApprovalTrace history' rest

/-- Audit-logging step that records rejected attempts explicitly with `accepted = false`. -/
def auditApprovalStep (history : List ApprovalRecord) (req : ApprovalAttempt) :
    List ApprovalRecord :=
  match admitApproval history req with
  | .ok history' => history'
  | .error _ =>
    history ++ [{
      author := req.author
      verifier := req.verifier
      authorChannel := req.authorChannel
      verifierChannel := req.verifierChannel
      accepted := false
    }]

/-- Execute an unbounded audit-logged approval trace. -/
def runAuditApprovalTrace (history : List ApprovalRecord) :
    List ApprovalAttempt → List ApprovalRecord
  | [] => history
  | req :: rest => runAuditApprovalTrace (auditApprovalStep history req) rest

/-- [Taxonomy (a): step preservation] Single admission step preserves approval history well-formedness. -/
theorem admitApproval_preserves_wf {history history' : List ApprovalRecord} {req : ApprovalAttempt}
    (hWf : ApprovalHistoryWellFormed history)
    (hStep : admitApproval history req = .ok history') :
    ApprovalHistoryWellFormed history' := by
  simp only [admitApproval] at hStep
  split at hStep
  · simp at hStep
  · next hNeActor =>
    split at hStep
    · simp at hStep
    · next hNeChan =>
      simp only [Except.ok.injEq] at hStep
      subst hStep
      intro r hr
      simp only [List.mem_append, List.mem_singleton] at hr
      rcases hr with hrOld | rfl
      · exact hWf r hrOld
      · intro _
        exact ⟨hNeActor, hNeChan⟩

/-- [Taxonomy (a): trace induction] Pattern 2 (NASA-STD-8739.6B §4.1.9 & 8739.8B App. A.1.1): every accepted record over any unbounded trace has independent actor and dissimilar channel. -/
theorem no_self_or_common_mode_approval
    {history history' : List ApprovalRecord} {attempts : List ApprovalAttempt}
    (hWf : ApprovalHistoryWellFormed history)
    (hTrace : runApprovalTrace history attempts = .ok history') :
    ∀ r ∈ history', r.accepted = true →
      r.author ≠ r.verifier ∧ r.authorChannel ≠ r.verifierChannel := by
  induction attempts generalizing history with
  | nil =>
    simp only [runApprovalTrace, Except.ok.injEq] at hTrace
    subst hTrace
    intro r hr hAcc
    exact hWf r hr hAcc
  | cons req rest ih =>
    simp only [runApprovalTrace, bind, Except.bind] at hTrace
    cases hStep : admitApproval history req with
    | error e => simp [hStep] at hTrace
    | ok hMid =>
      simp only [hStep] at hTrace
      exact ih (admitApproval_preserves_wf hWf hStep) hTrace

/-- [Taxonomy (a): trace induction] Audit-logged approval trace preserves independent actor and dissimilar channel invariants. -/
theorem audit_no_self_or_common_mode_approval
    (history : List ApprovalRecord) (attempts : List ApprovalAttempt)
    (hWf : ApprovalHistoryWellFormed history) :
    ∀ r ∈ runAuditApprovalTrace history attempts, r.accepted = true →
      r.author ≠ r.verifier ∧ r.authorChannel ≠ r.verifierChannel := by
  induction attempts generalizing history with
  | nil =>
    intro r hr hAcc
    simp only [runAuditApprovalTrace] at hr
    exact hWf r hr hAcc
  | cons req rest ih =>
    simp only [runAuditApprovalTrace]
    apply ih
    simp only [auditApprovalStep]
    cases hStep : admitApproval history req with
    | ok hMid => exact admitApproval_preserves_wf hWf hStep
    | error _ =>
      intro r hr
      simp only [List.mem_append, List.mem_singleton] at hr
      rcases hr with hrOld | rfl
      · exact hWf r hrOld
      · intro hAcc
        simp at hAcc

/-- [Taxonomy (b): worked concrete example] (NASA-STD-8739.8B App. A.1.1): two distinct agent identities sharing `.generatorModel` fail common-mode rejection, while `.formalOracle` passes. -/
theorem common_mode_identical_prompt_rejected (history : List ApprovalRecord) :
    let commonModeReq : ApprovalAttempt := {
      author := "coder-agent"
      verifier := "same-prompt-reviewer"
      authorChannel := .generatorModel
      verifierChannel := .generatorModel
    }
    let dissimilarReq : ApprovalAttempt := {
      author := "coder-agent"
      verifier := "lean-oracle"
      authorChannel := .generatorModel
      verifierChannel := .formalOracle
    }
    commonModeReq.author ≠ commonModeReq.verifier ∧
    (∀ h', admitApproval history commonModeReq ≠ .ok h') ∧
    ∃ h', admitApproval history dissimilarReq = .ok h' := by
  dsimp only
  refine ⟨by decide, ?_, ?_⟩
  · intro h' hOk
    simp [admitApproval] at hOk
  · exact ⟨_, rfl⟩


/-! ### 3. Pattern 3: LM AGC Grammar & Flag Interlocks (R76, V92, Bailout)
    Source: LMA790-3-LM §4.4.1.h, §4.4.1.ao, §4.4.13 -/

/-- Exact 22 R76 extended verbs enforced for mutual exclusion in LMA790-3-LM §4.4.1.h. -/
def r76ExtendedVerbs : List Nat :=
  [41, 42, 43, 47, 48, 49, 55, 57, 63, 64, 67, 70, 71, 72, 73, 82, 83, 85, 89, 90, 91, 92]

/-- [Taxonomy (c): definitional list-length identity (`rfl`)] Exact count of modeled R76 extended verbs. -/
theorem r76_verb_count : r76ExtendedVerbs.length = 22 := rfl

/-- Lunar Module AGC state tracking active R76 verb, V92 flight inhibit, and 5 restart-protected phase flags. -/
structure AgcState where
  activeR76 : List Nat := []
  nodop07 : Bool := false
  refsm : Bool := false
  surf : Bool := false
  aps : Bool := false
  cmoon : Bool := false
  lmoon : Bool := false
  deriving Repr, DecidableEq, BEq

/-- Actions supported by the LM AGC extended-verb and restart interlock machine. -/
inductive AgcAction where
  | startR76 (verb : Nat)
  | completeR76
  | bailoutRestart
  | v37ChangeProgram (program : Nat)
  deriving Repr, DecidableEq, BEq

/-- AGC invariant: R76 mutual exclusion and in-flight V92 inhibition under `nodop07`. -/
def AgcWellFormed (s : AgcState) : Prop :=
  s.activeR76.length ≤ 1 ∧ (s.nodop07 = true → 92 ∉ s.activeR76)

/-- Start an R76 extended verb subject to R76 mutual exclusion and V92 flight inhibition. -/
def startR76 (s : AgcState) (verb : Nat) : Except String AgcState :=
  if !(verb ∈ r76ExtendedVerbs) then
    .error "verb is not in the 22-verb R76 extended set"
  else if !s.activeR76.isEmpty then
    .error "R76 mutual exclusion interlock active (LMA790-3-LM §4.4.1.h)"
  else if decide (verb = 92) && s.nodop07 then
    .error "V92 inhibited in flight by NODOP07 (LMA790-3-LM §4.4.1.ao)"
  else
    .ok { s with activeR76 := [verb] }

/-- Normal completion of the active R76 extended verb. -/
def completeR76 (s : AgcState) : AgcState :=
  { s with activeR76 := [] }

/-- Executive overflow (`3xxxx`) bailout restart: sheds active R76 extended verb while preserving all 5 phase flags. -/
def bailoutRestart (s : AgcState) : AgcState :=
  { s with activeR76 := [] }

/-- V37 major program change: program `0` (P00) enables ground routines (`nodop07 := false`), any flight program sets `nodop07 := true`. -/
def v37ChangeProgram (s : AgcState) (program : Nat) : Except String AgcState :=
  if !s.activeR76.isEmpty then
    .error "cannot change major program while R76 routine is active"
  else
    .ok { s with nodop07 := decide (program ≠ 0) }

/-- Single transition step of the AGC interlock machine. -/
def agcStep (s : AgcState) (a : AgcAction) : Except String AgcState :=
  match a with
  | .startR76 verb => startR76 s verb
  | .completeR76 => .ok (completeR76 s)
  | .bailoutRestart => .ok (bailoutRestart s)
  | .v37ChangeProgram program => v37ChangeProgram s program

/-- Execute an unbounded trace of AGC actions. -/
def runAgcTrace (s : AgcState) : List AgcAction → Except String AgcState
  | [] => .ok s
  | a :: rest => do
    let s' ← agcStep s a
    runAgcTrace s' rest

/-- [Taxonomy (a): step preservation] Single AGC action preserves `AgcWellFormed`. -/
theorem agc_step_preserves_wf {s s' : AgcState} {a : AgcAction}
    (_hWf : AgcWellFormed s) (hStep : agcStep s a = .ok s') :
    AgcWellFormed s' := by
  cases a with
  | startR76 verb =>
    simp only [agcStep, startR76] at hStep
    split at hStep
    · simp at hStep
    · split at hStep
      · simp at hStep
      · split at hStep
        · simp at hStep
        · next hNotInh =>
          simp only [Except.ok.injEq] at hStep
          subst hStep
          refine ⟨by simp, ?_⟩
          intro hNodop hMem
          simp only [List.mem_singleton] at hMem
          subst hMem
          dsimp only at hNodop
          rw [hNodop] at hNotInh
          simp at hNotInh
  | completeR76 =>
    simp only [agcStep, completeR76, Except.ok.injEq] at hStep
    subst hStep
    exact ⟨by simp, fun _ hMem => by cases hMem⟩
  | bailoutRestart =>
    simp only [agcStep, bailoutRestart, Except.ok.injEq] at hStep
    subst hStep
    exact ⟨by simp, fun _ hMem => by cases hMem⟩
  | v37ChangeProgram program =>
    simp only [agcStep, v37ChangeProgram] at hStep
    cases hEmp : s.activeR76.isEmpty with
    | false => simp [hEmp] at hStep
    | true =>
      simp only [hEmp, Bool.not_true, Bool.false_eq_true, ↓reduceIte, Except.ok.injEq] at hStep
      subst hStep
      have hNil : s.activeR76 = [] := List.isEmpty_iff.mp hEmp
      refine ⟨by simp [hNil], ?_⟩
      intro _ hMem
      rw [hNil] at hMem
      cases hMem

/-- [Taxonomy (a): trace induction] Unbounded finite AGC action trace preserves `AgcWellFormed`. -/
theorem agc_trace_preserves_wf {s s' : AgcState} {actions : List AgcAction}
    (hWf : AgcWellFormed s) (hTrace : runAgcTrace s actions = .ok s') :
    AgcWellFormed s' := by
  induction actions generalizing s with
  | nil =>
    simp only [runAgcTrace, Except.ok.injEq] at hTrace
    subst hTrace
    exact hWf
  | cons a rest ih =>
    simp only [runAgcTrace, bind, Except.bind] at hTrace
    cases hStep : agcStep s a with
    | error e => simp [hStep] at hTrace
    | ok sMid =>
      simp only [hStep] at hTrace
      exact ih (agc_step_preserves_wf hWf hStep) hTrace

/-- [Taxonomy (a): trace induction] Pattern 3 (LMA790-3-LM §4.4.1.h): at most one R76 extended verb can be active across any unbounded trace. -/
theorem r76_mutual_exclusion {s s' : AgcState} {actions : List AgcAction}
    (hWf : AgcWellFormed s) (hTrace : runAgcTrace s actions = .ok s') :
    s'.activeR76.length ≤ 1 :=
  (agc_trace_preserves_wf hWf hTrace).1

/-- [Taxonomy (a): trace induction] Pattern 3 (LMA790-3-LM §4.4.1.ao): whenever `nodop07 = true`, ground test verb V92 cannot be active. -/
theorem v92_inhibited_in_flight {s s' : AgcState} {actions : List AgcAction}
    (hWf : AgcWellFormed s) (hTrace : runAgcTrace s actions = .ok s') :
    s'.nodop07 = true → 92 ∉ s'.activeR76 :=
  (agc_trace_preserves_wf hWf hTrace).2

/-- [Taxonomy (c): definitional record-update identity (`simp`)] Pattern 3 (LMA790-3-LM §4.4.13): `3xxxx` Executive overflow bailout restart sheds `activeR76` while preserving all 5 protected phase flags. -/
theorem bailout_preserves_phase_and_sheds_ext_verb (s : AgcState) :
    let s' := bailoutRestart s
    s'.activeR76 = [] ∧
    s'.nodop07 = s.nodop07 ∧
    s'.refsm = s.refsm ∧
    s'.surf = s.surf ∧
    s'.aps = s.aps ∧
    s'.cmoon = s.cmoon ∧
    s'.lmoon = s.lmoon := by
  simp [bailoutRestart]

/-- [Taxonomy (b): worked concrete example] (LMA790-3-LM §4.4.1.h, .ao, §4.4.13): V92 is permitted in P00, inhibited after V37 flight transition, R76 blocks concurrent V42 while V41 is active, and bailout preserves all 5 phase flags while shedding V41. -/
theorem lm_v92_inhibited_after_v37_example :
    let init : AgcState := {
      activeR76 := []
      nodop07 := false
      refsm := true
      surf := false
      aps := true
      cmoon := false
      lmoon := true
    }
    (∃ sGround, runAgcTrace init [.v37ChangeProgram 0, .startR76 92] = .ok sGround ∧
      sGround.activeR76 = [92]) ∧
    (∀ sBad, runAgcTrace init [.v37ChangeProgram 63, .startR76 92] ≠ .ok sBad) ∧
    (∀ sMutex, runAgcTrace init [.v37ChangeProgram 63, .startR76 41, .startR76 42] ≠ .ok sMutex) ∧
    (∃ sAfterBail,
      runAgcTrace init [.v37ChangeProgram 63, .startR76 41, .bailoutRestart] = .ok sAfterBail ∧
      sAfterBail.activeR76 = [] ∧
      sAfterBail.nodop07 = true ∧
      sAfterBail.refsm = true ∧
      sAfterBail.surf = false ∧
      sAfterBail.aps = true ∧
      sAfterBail.cmoon = false ∧
      sAfterBail.lmoon = true) := by
  dsimp only
  refine ⟨⟨_, rfl, rfl⟩, ?_, ?_, ⟨_, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩⟩
  · intro sBad hOk
    simp [runAgcTrace, bind, Except.bind, agcStep, v37ChangeProgram, startR76, r76ExtendedVerbs] at hOk
  · intro sMutex hOk
    simp [runAgcTrace, bind, Except.bind, agcStep, v37ChangeProgram, startR76, r76ExtendedVerbs] at hOk


/-! ### 4. Pattern 4: Boundary Canary Screening & Retroactive Suspect Quarantine
    Sources: NASA-STD-8739.4A §12.3.5b(3) & SR70-4053 §5.3 -/

/-- Quarantine status of a batch-produced artifact or commit. -/
inductive ShiftStatus where
  | pending
  | cleared
  | suspect
  deriving Repr, DecidableEq, BEq

/-- Calibrated boundary canary evaluation (SR70-4053 §5.3 & 8739.4A §12.3.5b). -/
structure CanaryResult where
  posPass : Bool
  negCaught : Bool
  bidirectionalWeightOk : Bool
  deriving Repr, DecidableEq, BEq

/-- Outcome of an end-of-shift boundary canary gate. -/
inductive CanaryOutcome where
  | CanaryPass
  | CanaryFail
  deriving Repr, DecidableEq, BEq

namespace CanaryResult

def passed (c : CanaryResult) : Bool :=
  c.posPass && c.negCaught && c.bidirectionalWeightOk

def outcome (c : CanaryResult) : CanaryOutcome :=
  if c.passed then .CanaryPass else .CanaryFail

end CanaryResult

/-- Produced item tracked across shift checkpoints. -/
structure BatchItem where
  id : String
  status : ShiftStatus
  deriving Repr, DecidableEq, BEq

/-- Batch state recording item log and index of the most recent passing checkpoint. -/
structure BatchState where
  items : List BatchItem := []
  lastPassCheckpoint : Nat := 0
  deriving Repr, DecidableEq, BEq

/-- Actions on the boundary-canary batch machine. -/
inductive BatchAction where
  | emitItem (id : String)
  | closeShift (canary : CanaryResult)
  deriving Repr, DecidableEq, BEq

def initBatchState : BatchState := {}

private def clearPending (it : BatchItem) : BatchItem :=
  if it.status = .pending then { it with status := .cleared } else it

private def quarantinePending (it : BatchItem) : BatchItem :=
  if it.status = .pending then { it with status := .suspect } else it

/-- Append a newly produced item tagged `.pending`. -/
def emitBatchItem (s : BatchState) (id : String) : BatchState :=
  { s with items := s.items ++ [{ id := id, status := .pending }] }

/-- Close a shift: `CanaryPass` clears pending items and advances checkpoint; `CanaryFail` quarantines all pending items since the last passing checkpoint as `.suspect` while preserving `.cleared` items. -/
def closeShift (s : BatchState) (canary : CanaryResult) : BatchState :=
  match canary.outcome with
  | .CanaryPass =>
    { items := s.items.map clearPending
      lastPassCheckpoint := s.items.length }
  | .CanaryFail =>
    { items := s.items.map quarantinePending
      lastPassCheckpoint := s.lastPassCheckpoint }

/-- Single transition step of the batch quarantine machine. -/
def batchStep (s : BatchState) (a : BatchAction) : BatchState :=
  match a with
  | .emitItem id => emitBatchItem s id
  | .closeShift canary => closeShift s canary

/-- Execute an unbounded batch trace. -/
def runBatchTrace (s : BatchState) : List BatchAction → BatchState
  | [] => s
  | a :: rest => runBatchTrace (batchStep s a) rest

/-- Batch invariant: pre-checkpoint items are settled (`≠ .pending`), and post-checkpoint items are `.pending` or already `.suspect`. -/
def BatchWellFormed (s : BatchState) : Prop :=
  s.lastPassCheckpoint ≤ s.items.length ∧
  (∀ i, i < s.lastPassCheckpoint → ∀ it, s.items[i]? = some it → it.status ≠ .pending) ∧
  (∀ i, s.lastPassCheckpoint ≤ i → ∀ it, s.items[i]? = some it → it.status = .pending ∨ it.status = .suspect)

/-- [Taxonomy (a): initial-state invariant] Initial batch state satisfies `BatchWellFormed`. -/
theorem initBatchState_wf : BatchWellFormed initBatchState := by
  refine ⟨Nat.le_refl 0, ?_, ?_⟩
  · intro i hi
    simp [initBatchState] at hi
  · intro i _ it hGet
    simp [initBatchState] at hGet

private theorem getElem?_append_left_lt {α : Type} (xs ys : List α) {i : Nat} (hi : i < xs.length) :
    (xs ++ ys)[i]? = xs[i]? := by
  rw [List.getElem?_append_left hi]

private theorem getElem?_append_right_ge {α : Type} (xs ys : List α) {i : Nat} (hi : xs.length ≤ i) :
    (xs ++ ys)[i]? = ys[i - xs.length]? := by
  rw [List.getElem?_append_right hi]

private theorem clearPending_ne_pending (it : BatchItem) :
    (clearPending it).status ≠ .pending := by
  unfold clearPending
  cases hSt : it.status <;> simp [hSt]

private theorem quarantinePending_ne_pending (it : BatchItem) :
    (quarantinePending it).status ≠ .pending := by
  unfold quarantinePending
  cases hSt : it.status <;> simp [hSt]

private theorem quarantinePending_of_pending_or_suspect {it : BatchItem}
    (h : it.status = .pending ∨ it.status = .suspect) :
    (quarantinePending it).status = .suspect := by
  unfold quarantinePending
  rcases h with hP | hS
  · simp [hP]
  · simp [hS]

private theorem quarantinePending_preserves_cleared {it : BatchItem}
    (h : it.status = .cleared) :
    quarantinePending it = it := by
  unfold quarantinePending
  simp [h]

/-- [Taxonomy (a): step preservation] Single batch action preserves `BatchWellFormed`. -/
theorem batch_step_preserves_wf {s : BatchState} (a : BatchAction) (hWf : BatchWellFormed s) :
    BatchWellFormed (batchStep s a) := by
  rcases hWf with ⟨hLe, hPre, hPost⟩
  cases a with
  | emitItem id =>
    simp only [batchStep, emitBatchItem]
    refine ⟨by simp; omega, ?_, ?_⟩
    · intro i hi it hGet
      have hiLen : i < s.items.length := Nat.lt_of_lt_of_le hi hLe
      rw [getElem?_append_left_lt s.items _ hiLen] at hGet
      exact hPre i hi it hGet
    · intro i hi it hGet
      by_cases hLt : i < s.items.length
      · rw [getElem?_append_left_lt s.items _ hLt] at hGet
        exact hPost i hi it hGet
      · have hGe : s.items.length ≤ i := Nat.le_of_not_lt hLt
        rw [getElem?_append_right_ge s.items _ hGe] at hGet
        cases hDiff : i - s.items.length with
        | zero =>
          simp [hDiff] at hGet
          subst hGet
          exact Or.inl rfl
        | succ k =>
          simp [hDiff] at hGet
  | closeShift canary =>
    simp only [batchStep, closeShift]
    cases hOut : canary.outcome with
    | CanaryPass =>
      refine ⟨by simp, ?_, ?_⟩
      · intro i hi it hGet
        rw [List.getElem?_map] at hGet
        cases hOld : s.items[i]? with
        | none => simp [hOld] at hGet
        | some oldIt =>
          simp only [hOld, Option.map_some, Option.some.injEq] at hGet
          subst hGet
          exact clearPending_ne_pending oldIt
      · intro i hi it hGet
        rw [List.getElem?_map] at hGet
        have hNone : s.items[i]? = none := List.getElem?_eq_none (by omega)
        simp [hNone] at hGet
    | CanaryFail =>
      refine ⟨by simp [hLe], ?_, ?_⟩
      · intro i hi it hGet
        rw [List.getElem?_map] at hGet
        cases hOld : s.items[i]? with
        | none => simp [hOld] at hGet
        | some oldIt =>
          simp only [hOld, Option.map_some, Option.some.injEq] at hGet
          subst hGet
          exact quarantinePending_ne_pending oldIt
      · intro i hi it hGet
        rw [List.getElem?_map] at hGet
        cases hOld : s.items[i]? with
        | none => simp [hOld] at hGet
        | some oldIt =>
          simp only [hOld, Option.map_some, Option.some.injEq] at hGet
          subst hGet
          exact Or.inr (quarantinePending_of_pending_or_suspect (hPost i hi oldIt hOld))

/-- [Taxonomy (a): trace induction] Unbounded finite batch action trace preserves `BatchWellFormed`. -/
theorem batch_trace_preserves_wf {s : BatchState} (actions : List BatchAction)
    (hWf : BatchWellFormed s) : BatchWellFormed (runBatchTrace s actions) := by
  induction actions generalizing s with
  | nil => simpa [runBatchTrace] using hWf
  | cons a rest ih =>
    simp only [runBatchTrace]
    exact ih (batch_step_preserves_wf a hWf)

/-- [Taxonomy (a): structural/step preservation] Pattern 4 (NASA-STD-8739.4A §12.3.5b(3) & SR70-4053 §5.3): after `CanaryFail`, zero `.pending` items remain, every post-checkpoint item is `.suspect`, and every previously `.cleared` item stays `.cleared`. -/
theorem retroactive_quarantine_complete {s : BatchState} {canary : CanaryResult}
    (hWf : BatchWellFormed s) (hFail : canary.outcome = .CanaryFail) :
    let s' := closeShift s canary
    (∀ it ∈ s'.items, it.status ≠ .pending) ∧
    (∀ i, s.lastPassCheckpoint ≤ i → ∀ it, s'.items[i]? = some it → it.status = .suspect) ∧
    (∀ (i : Nat) (it : BatchItem), s.items[i]? = some it → it.status = .cleared → s'.items[i]? = some it) := by
  rcases hWf with ⟨_, _, hPost⟩
  dsimp only
  simp only [closeShift, hFail]
  refine ⟨?_, ?_, ?_⟩
  · intro it hMem
    simp only [List.mem_map] at hMem
    rcases hMem with ⟨oldIt, _, rfl⟩
    exact quarantinePending_ne_pending oldIt
  · intro i hi it hGet
    rw [List.getElem?_map] at hGet
    cases hOld : s.items[i]? with
    | none => simp [hOld] at hGet
    | some oldIt =>
      simp only [hOld, Option.map_some, Option.some.injEq] at hGet
      subst hGet
      exact quarantinePending_of_pending_or_suspect (hPost i hi oldIt hOld)
  · intro i it hGet hClr
    rw [List.getElem?_map, hGet]
    simp [quarantinePending_preserves_cleared hClr]

/-- [Taxonomy (b): worked concrete example] (SR70-4053 §5.3 & NASA-STD-8739.4A §12.3.5b(3)): shift 1 items clear on passing canary; shift 2 items quarantine on negative-canary miss (`negCaught = false`) or weight drift (`bidirectionalWeightOk = false`), leaving shift 1 cleared items untouched and zero pending items. -/
theorem fc75_and_pulltest_quarantine_example :
    let passCanary : CanaryResult := { posPass := true, negCaught := true, bidirectionalWeightOk := true }
    let missedLeakerCanary : CanaryResult := { posPass := true, negCaught := false, bidirectionalWeightOk := true }
    let weightDriftCanary : CanaryResult := { posPass := true, negCaught := true, bidirectionalWeightOk := false }
    let sEnd := runBatchTrace initBatchState [
      .emitItem "lot1-a",
      .emitItem "lot1-b",
      .closeShift passCanary,
      .emitItem "lot2-c",
      .emitItem "lot2-d",
      .closeShift missedLeakerCanary
    ]
    missedLeakerCanary.outcome = .CanaryFail ∧
    weightDriftCanary.outcome = .CanaryFail ∧
    sEnd.items = [
      { id := "lot1-a", status := .cleared },
      { id := "lot1-b", status := .cleared },
      { id := "lot2-c", status := .suspect },
      { id := "lot2-d", status := .suspect }
    ] ∧
    (∀ it ∈ sEnd.items, it.status ≠ .pending) := by
  dsimp only
  have hItems : (runBatchTrace initBatchState [
      .emitItem "lot1-a",
      .emitItem "lot1-b",
      .closeShift { posPass := true, negCaught := true, bidirectionalWeightOk := true },
      .emitItem "lot2-c",
      .emitItem "lot2-d",
      .closeShift { posPass := true, negCaught := false, bidirectionalWeightOk := true }
    ]).items = [
      { id := "lot1-a", status := .cleared },
      { id := "lot1-b", status := .cleared },
      { id := "lot2-c", status := .suspect },
      { id := "lot2-d", status := .suspect }
    ] := rfl
  refine ⟨rfl, rfl, hItems, ?_⟩
  intro it hMem
  rw [hItems] at hMem
  simp only [List.mem_cons, List.not_mem_nil, or_false] at hMem
  rcases hMem with rfl | rfl | rfl | rfl <;> decide


/-! ### 5. Pattern 6: Cross-Boundary ICD Debt Ceilings & N-2 Rollback Retention
    Sources: NHB 8040.2 Sec. 6.0, Ex. XX 6.2.6, Ex. XIX 10.2 -/

/-- Interface Control Document state tracking outstanding IRN ages (days) and retained master release versions. -/
structure IcdState where
  outstandingIrns : List Nat := []
  masterReleases : List Nat := [0]
  deriving Repr, DecidableEq, BEq

/-- Actions on the ICD governance and release-retention machine. -/
inductive IcdAction where
  | approveIrn (coChairA coChairB : Bool) (irnAge : Nat)
  | ageIrns (days : Nat)
  | publishRelease
  deriving Repr, DecidableEq, BEq

def initIcdState : IcdState := {}

/-- ICD debt ceiling invariant: at most 6 outstanding IRNs, all aged ≤ 90 days, with at least one baseline master release. -/
def IcdWellFormed (s : IcdState) : Prop :=
  s.outstandingIrns.length ≤ 6 ∧
  (∀ age ∈ s.outstandingIrns, age ≤ 90) ∧
  s.masterReleases ≠ []

/-- Guarded IRN approval: requires both co-chairs, enforces rollup before `length = 6` or any age `> 90`. -/
def approveIrn (s : IcdState) (coChairA coChairB : Bool) (irnAge : Nat) :
    Except String IcdState :=
  if !(coChairA && coChairB) then
    .error "unilateral ICD modification prohibited: both co-chairs must approve (NHB 8040.2 Sec. 6.0)"
  else if irnAge > 90 then
    .error "IRN exceeds 90-day age limit: full ICD rollup required (NHB 8040.2 Ex. XX 6.2.6)"
  else if s.outstandingIrns.length ≥ 6 then
    .error "6-IRN ceiling reached: full ICD rollup required before approving another IRN"
  else if s.outstandingIrns.any (fun a => decide (a > 90)) then
    .error "existing IRN exceeds 90 days: rollup required"
  else
    .ok { s with outstandingIrns := s.outstandingIrns ++ [irnAge] }

/-- Advance elapsed calendar days across outstanding IRNs, enforcing rollup before any IRN exceeds 90 days. -/
def ageIrns (s : IcdState) (days : Nat) : Except String IcdState :=
  let aged := s.outstandingIrns.map (· + days)
  if aged.any (fun a => decide (a > 90)) then
    .error "90-day IRN rollup deadline reached: publish clean master revision"
  else
    .ok { s with outstandingIrns := aged }

/-- Publish clean master revision (`version + 1`), rolling up outstanding IRNs and retaining prior versions for N-2 rollback. -/
def publishRelease (s : IcdState) : IcdState :=
  let nextVer := s.masterReleases.headD 0 + 1
  { outstandingIrns := []
    masterReleases := nextVer :: s.masterReleases }

/-- Single step of the ICD governance state machine. -/
def icdStep (s : IcdState) (a : IcdAction) : Except String IcdState :=
  match a with
  | .approveIrn aOk bOk age => approveIrn s aOk bOk age
  | .ageIrns days => ageIrns s days
  | .publishRelease => .ok (publishRelease s)

/-- Execute an unbounded trace of ICD actions. -/
def runIcdTrace (s : IcdState) : List IcdAction → Except String IcdState
  | [] => .ok s
  | a :: rest => do
    let s' ← icdStep s a
    runIcdTrace s' rest

/-- Count `publishRelease` transitions in a trace. -/
def publishCount : List IcdAction → Nat
  | [] => 0
  | .publishRelease :: rest => 1 + publishCount rest
  | _ :: rest => publishCount rest

private theorem forall_le_of_any_gt_false :
    ∀ (xs : List Nat), (xs.any (fun a => decide (a > 90))) = false → ∀ a ∈ xs, a ≤ 90
  | [], _ => fun _ ha => by cases ha
  | x :: xs, hAny => by
    simp only [List.any_cons, Bool.or_eq_false_iff, decide_eq_false_iff_not, Nat.not_lt] at hAny
    intro a ha
    rcases List.mem_cons.mp ha with rfl | hTail
    · exact hAny.1
    · exact forall_le_of_any_gt_false xs hAny.2 a hTail

/-- [Taxonomy (a): step preservation] Single ICD action preserves `IcdWellFormed`. -/
theorem icd_step_preserves_wf {s s' : IcdState} {a : IcdAction}
    (hWf : IcdWellFormed s) (hStep : icdStep s a = .ok s') :
    IcdWellFormed s' := by
  rcases hWf with ⟨hLen, hAges, hRel⟩
  cases a with
  | approveIrn coA coB irnAge =>
    simp only [icdStep, approveIrn] at hStep
    split at hStep
    · simp at hStep
    · split at hStep
      · simp at hStep
      · next hLe90 =>
        split at hStep
        · simp at hStep
        · next hLt6 =>
          split at hStep
          · simp at hStep
          · simp only [Except.ok.injEq] at hStep
            subst hStep
            refine ⟨by simp; omega, ?_, hRel⟩
            intro age hMem
            simp only [List.mem_append, List.mem_singleton] at hMem
            rcases hMem with hOld | rfl
            · exact hAges age hOld
            · exact Nat.le_of_not_lt hLe90
  | ageIrns days =>
    simp only [icdStep, ageIrns] at hStep
    cases hAny : (s.outstandingIrns.map (· + days)).any (fun a => decide (a > 90)) with
    | true => simp [hAny] at hStep
    | false =>
      simp only [hAny, Bool.false_eq_true, ↓reduceIte, Except.ok.injEq] at hStep
      subst hStep
      refine ⟨by simpa using hLen, ?_, hRel⟩
      exact forall_le_of_any_gt_false (s.outstandingIrns.map (· + days)) hAny
  | publishRelease =>
    simp only [icdStep, publishRelease, Except.ok.injEq] at hStep
    subst hStep
    refine ⟨by simp, ?_, by simp⟩
    intro _ hMem
    cases hMem

/-- [Taxonomy (a): trace induction] Unbounded finite ICD action trace preserves `IcdWellFormed`. -/
theorem icd_trace_preserves_wf {s s' : IcdState} {actions : List IcdAction}
    (hWf : IcdWellFormed s) (hTrace : runIcdTrace s actions = .ok s') :
    IcdWellFormed s' := by
  induction actions generalizing s with
  | nil =>
    simp only [runIcdTrace, Except.ok.injEq] at hTrace
    subst hTrace
    exact hWf
  | cons a rest ih =>
    simp only [runIcdTrace, bind, Except.bind] at hTrace
    cases hStep : icdStep s a with
    | error e => simp [hStep] at hTrace
    | ok sMid =>
      simp only [hStep] at hTrace
      exact ih (icd_step_preserves_wf hWf hStep) hTrace

/-- [Taxonomy (a): trace induction] Pattern 6 (NHB 8040.2 Sec. 6.0 & Ex. XX 6.2.6): any valid trace keeps outstanding IRNs ≤ 6 and all ages ≤ 90 days. -/
theorem icd_debt_ceiling_preserved {s s' : IcdState} {actions : List IcdAction}
    (hWf : IcdWellFormed s) (hTrace : runIcdTrace s actions = .ok s') :
    s'.outstandingIrns.length ≤ 6 ∧ ∀ age ∈ s'.outstandingIrns, age ≤ 90 :=
  let h := icd_trace_preserves_wf hWf hTrace
  ⟨h.1, h.2.1⟩

private theorem icd_step_master_length {s s' : IcdState} {a : IcdAction}
    (hStep : icdStep s a = .ok s') :
    s'.masterReleases.length =
      s.masterReleases.length + (match a with | .publishRelease => 1 | _ => 0) := by
  cases a with
  | approveIrn coA coB irnAge =>
    simp only [icdStep, approveIrn] at hStep
    split at hStep
    · simp at hStep
    · split at hStep
      · simp at hStep
      · split at hStep
        · simp at hStep
        · split at hStep
          · simp at hStep
          · simp only [Except.ok.injEq] at hStep
            subst hStep
            rfl
  | ageIrns days =>
    simp only [icdStep, ageIrns] at hStep
    split at hStep
    · simp at hStep
    · simp only [Except.ok.injEq] at hStep
      subst hStep
      rfl
  | publishRelease =>
    simp only [icdStep, publishRelease, Except.ok.injEq] at hStep
    subst hStep
    simp

private theorem icd_trace_master_length {s s' : IcdState} {actions : List IcdAction}
    (hTrace : runIcdTrace s actions = .ok s') :
    s'.masterReleases.length = s.masterReleases.length + publishCount actions := by
  induction actions generalizing s with
  | nil =>
    simp only [runIcdTrace, Except.ok.injEq] at hTrace
    subst hTrace
    simp [publishCount]
  | cons a rest ih =>
    simp only [runIcdTrace, bind, Except.bind] at hTrace
    cases hStep : icdStep s a with
    | error e => simp [hStep] at hTrace
    | ok sMid =>
      simp only [hStep] at hTrace
      have hMid := icd_step_master_length hStep
      have hRest := ih hTrace
      cases a <;> simp [publishCount] at hMid ⊢ <;> omega

/-- [Taxonomy (a): trace-length induction] Pattern 6 (NHB 8040.2 Ex. XIX 10.2): running `publishRelease` at least twice from initial retains `masterReleases.length ≥ 3` (history length only; full rollback semantics are not modeled). -/
theorem n_minus_2_release_history_retained {s' : IcdState} {actions : List IcdAction}
    (hTrace : runIcdTrace initIcdState actions = .ok s')
    (hPub : publishCount actions ≥ 2) :
    s'.masterReleases.length ≥ 3 := by
  have hLen := icd_trace_master_length hTrace
  simp [initIcdState] at hLen
  omega

/-- [Taxonomy (b): worked concrete example] (NHB 8040.2 Sec. 6.0, Ex. XX 6.2.6, Ex. XIX 10.2): unilateral IRN and 7th IRN are rejected, rollup resets debt, and two releases preserve `[2, 1, 0]`. -/
theorem nhb8040_icd_rollup_and_n_minus_2_example :
    let sixIrns := [
      IcdAction.approveIrn true true 10,
      IcdAction.approveIrn true true 20,
      IcdAction.approveIrn true true 30,
      IcdAction.approveIrn true true 40,
      IcdAction.approveIrn true true 50,
      IcdAction.approveIrn true true 60
    ]
    (∀ sBad, approveIrn initIcdState true false 5 ≠ .ok sBad) ∧
    (∀ sSeven, runIcdTrace initIcdState (sixIrns ++ [.approveIrn true true 5]) ≠ .ok sSeven) ∧
    (∀ sAged, runIcdTrace initIcdState [.approveIrn true true 85, .ageIrns 10] ≠ .ok sAged) ∧
    (∃ sRolled,
      runIcdTrace initIcdState (sixIrns ++ [.publishRelease, .approveIrn true true 5, .publishRelease]) = .ok sRolled ∧
      sRolled.outstandingIrns = [] ∧
      sRolled.masterReleases = [2, 1, 0] ∧
      sRolled.masterReleases.length ≥ 3) := by
  dsimp only
  refine ⟨?_, ?_, ?_, ⟨_, rfl, rfl, rfl, by decide⟩⟩
  · intro sBad hOk
    simp [approveIrn] at hOk
  · intro sSeven hOk
    simp [runIcdTrace, bind, Except.bind, icdStep, approveIrn, initIcdState] at hOk
  · intro sAged hOk
    simp [runIcdTrace, bind, Except.bind, icdStep, approveIrn, ageIrns, initIcdState] at hOk


/-! ### 6. Honest Negative / Out-of-TCB Theorem: Pre-Formal Parameter Framing (F12)
    Shows why syntactic TRIZ matrix coordinate guards cannot detect F12 semantic mismatches. -/

/-- Engineering failure domain intended by a TRIZ problem formulation. -/
inductive SemanticIntent where
  | physicalDynamics
  | concurrencyRaceIsolation
  | verificationIndependence
  deriving Repr, DecidableEq, BEq

/-- TRIZ contradiction pair carrying both pre-formal semantic intent and matrix coordinates. -/
structure TrizPair where
  intent : SemanticIntent
  improving : Nat
  worsening : Nat
  deriving Repr, DecidableEq, BEq

/-- Every coordinate `1..39` in Altshuller's classical matrix belongs to the physical domain (`1` = weight of moving object, `9` = speed), not software concurrency/isolation. -/
def classicalParameterDomain (_param : Nat) : SemanticIntent :=
  .physicalDynamics

/-- Syntactic matrix coordinate guard checking only `1 ≤ i ≤ 39 ∧ 1 ≤ w ≤ 39 ∧ i ≠ w`. -/
def syntacticMatrixGuard (p : TrizPair) : Prop :=
  1 ≤ p.improving ∧ p.improving ≤ 39 ∧
  1 ≤ p.worsening ∧ p.worsening ≤ 39 ∧
  p.improving ≠ p.worsening

/-- Executable boolean version of the syntactic coordinate guard. -/
def syntacticMatrixGuardB (p : TrizPair) : Bool :=
  decide (1 ≤ p.improving ∧ p.improving ≤ 39 ∧
          1 ≤ p.worsening ∧ p.worsening ≤ 39 ∧
          p.improving ≠ p.worsening)

/-- Semantic validity requires both syntactic coordinate bounds and domain fidelity. -/
def semanticallyValid (p : TrizPair) : Prop :=
  syntacticMatrixGuard p ∧
  classicalParameterDomain p.improving = p.intent ∧
  classicalParameterDomain p.worsening = p.intent

/-- [Taxonomy (c): definitional equality identity (`simp`)] Syntactic coordinate guards inspect only `(improving, worsening)` and are blind to pre-formal intent. -/
theorem syntactic_guard_blind_to_intent (p1 p2 : TrizPair)
    (hImp : p1.improving = p2.improving) (hWors : p1.worsening = p2.worsening) :
    syntacticMatrixGuardB p1 = syntacticMatrixGuardB p2 := by
  simp [syntacticMatrixGuardB, hImp, hWors]

/-- [Taxonomy (c): constructive model-boundary witness (`decide`/`simp`)] Constructive F12 out-of-TCB theorem: an explicit concurrency-race problem mapped to classical parameters `(1, 9)` satisfies the syntactic matrix guard despite failing to represent concurrency/isolation. -/
theorem framing_error_outside_tcb :
    ∃ p : TrizPair,
      p.intent = .concurrencyRaceIsolation ∧
      p.improving = 1 ∧
      p.worsening = 9 ∧
      syntacticMatrixGuard p ∧
      syntacticMatrixGuardB p = true ∧
      ¬ semanticallyValid p := by
  refine ⟨{ intent := .concurrencyRaceIsolation, improving := 1, worsening := 9 },
    rfl, rfl, rfl, ?_, rfl, ?_⟩
  · unfold syntacticMatrixGuard; decide
  · intro ⟨_, hDom, _⟩
    simp [classicalParameterDomain] at hDom

end LeanCore.NasaTriz
